---
level: Senior
objectives:
  - Build a ranked feed within a latency budget
  - Separate candidate generation, ranking and policy
  - Provide stable pagination for a changing list
prereqs: [hld/14-famous-system-designs/twitter.md]
related: [hld/14-famous-system-designs/instagram.md, hld/05-caching/index.md]
refs: [tail, tao, kafka, flink]
---
# Ranked news feed

## Problem statement

Show each user a personal, **ranked** selection of posts from friends, groups and recommendations. While [Twitter](twitter.md) focuses on distributing, this design focuses on **selecting**: from thousands of candidates to 20 good ones in 300 ms.

## Functional requirements

- Personalised feed, endless scrolling
- Mix of sources and types, no repetition
- Feedback: like, hide, "show less"
- Chronological alternative

## Non-functional requirements

- p99 below 400 ms server side
- 99.95% available, reduced quality permitted
- New posts appear within 1 minute
- A hidden or blocked person never appears

## Assumptions

500 million DAU, 8 feed sessions per day with 3 pages of 20 posts. 500 candidates ranked per request. Peak 2.5 × average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Feed requests | 500M × 8 × 3 / 86,400 | 139,000/s, peak **347,000/s** |
| Ranked items | 347,000 × 500 | **174 million scores/s** |
| Feature reads | 347,000 requests, in batches | 347,000 multi-gets with 500 keys |
| Events (shown, clicked) | 500M × 480 posts | 240B per day, 2.8M/s |

**Conclusion**: scoring is the largest cost. So use a cheap first stage, rank in batches, and store the ranked list for further pages instead of recalculating.

## API design

```text
GET /v1/feed?cursor=eyJzIjoi...&limit=20
200 { "items": [ { "postId", "reason": "friend", "trackingToken" } ], "nextCursor": "..." }
POST /v1/feed/events   [ { "trackingToken", "type": "VIEW", "dwellMs": 2300 } ]
```

## Data model

- `inbox:{userId}` candidate IDs with source and time (Redis, limited to 1,000)
- `session:{id}` ranked list of 200 IDs, TTL 30 min
- Feature store: `user:{id}`, `post:{id}`, `user×author`, each a vector of numbers
- `seen:{userId}` Bloom filter or recent IDs
- Social graph: edges with type and time

## High-level architecture

```mermaid
flowchart LR
    U["client"] --> F["feed service"]
    F --> CG["candidate generation"]
    CG --> I["inbox, friends"]
    CG --> PG["groups and pages, pulled"]
    CG --> RE["recommendations, vector index"]
    F --> L1["light ranking: 2000 to 500"]
    L1 --> L2["heavy ranking: 500 to 100"]
    L2 --> FS["feature store"]
    L2 --> PO["policy: blocks, diversity, ads"]
    PO --> H["hydration: text, media, counts"]
    U -. "events" .-> K["Kafka"] --> ST["stream features"] --> FS
    K --> TR["training data"] --> MR["model registry"] --> L2
```

## Component details

### Funnel

| Stage | Number | Cost per item | Budget |
|---|---|---|---|
| Candidates | 2,000 | a lookup | 60 ms, parallel |
| Light model | → 500 | microseconds | 20 ms |
| Features and heavy model | → 100 | tens of µs, batched | 120 ms |
| Rules, diversity | → 20 | trivial | 10 ms |
| Hydration | 20 | multi-get | 40 ms |

### Goal

Score = Σ weight × P(action), e.g. `P(comment) × 10 + P(like) × 1 − P(hide) × 50`. Weights are a *product decision* and should include long-term satisfaction. Optimizing only clicks produces clickbait.

### Stable pagination

The ranking changes constantly. So the first page stores the ranked list as a session, and the cursor contains session and position. Later pages read from it and check only blocks again. New content appears on pull-to-refresh.

### Training and serving

Features must be calculated equally in training and production. Log the features *at the time of serving*. Recalculating them later brings knowledge of the future into training (*leakage*).

## Database selection

Posts and users: sharded relational or key-value. Graph: key-value with adjacency lists and cache. Features: low-latency key-value store. Events: object storage in columnar format.

!!! info "Documented fact"
    Facebook's TAO paper (USENIX ATC 2013) describes a geographically distributed store for the social graph with a simple objects-and-associations API on top of cached MySQL, processing a billion reads and millions of writes per second.

## Caching strategy

Post content and counts in Redis with short TTL; session lists; user features in process for the duration of the request. The finished feed is not cached across users.

## Messaging strategy

Kafka for posts (fan-out), interactions (features, training) and deletions. Partitioned by `user_id` or `post_id`, depending on the purpose.

## Scalability

Ranking on separate hardware (CPU with vector instructions or GPU) with batching. Candidate sources are queried in parallel, each with its own deadline; missing sources are left out.

## Consistency

Eventual, with two exceptions: own new posts are inserted directly, and **blocks and privacy are checked at read time** against the current state, as the last step.

## Failure scenarios

| Failure | Degradation |
|---|---|
| Heavy model too slow | use the light model's order |
| Feature store fails | default values, popular and recent |
| Recommendations missing | friends only |
| Everything fails | last session from cache |

## Security

Visibility before delivery, tracking tokens signed (against manipulation of training data), detection of artificial interactions, data minimization in events.

## Monitoring

Latency by stage, share of degraded responses, feature freshness, distribution of scores (model drift), business metrics by experiment, share of hidden posts.

## Bottlenecks

Feature reads (500 keys per request: group by shard and compress), tail latency of sources, events at 2.8 million/s.

## Trade-offs

Pre-rank (fast, stale) or rank on request (fresh, expensive). Proposal: candidates ahead, ranking on request. Quality against cost: each additional candidate costs computing time with decreasing benefit.

## Possible improvements

Session-aware re-ranking on the device, exploration of new authors, user-controlled weights.

## Interview follow-up questions

??? question "How do you test a new ranking model?"
    Offline on logged data; shadow mode for latency and score distribution; A/B test by user with guard metrics (hide rate, latency, return after 7 days); long-term holdout group.

??? question "A new user has no friends. What do they see?"
    Cold start: popular content by region and language, selected topics from sign-up, high exploration share, and quick learning from the first interactions via stream features.

??? question "How do you avoid showing the same post twice?"
    A set of recent IDs per user, plus a Bloom filter for longer periods. A false positive hides an unseen post, which is acceptable at 1%.
