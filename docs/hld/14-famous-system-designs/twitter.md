---
level: Senior
priority: critical
objectives:
  - Compare fan-out on write and on read with numbers
  - Design a hybrid for extreme follower counts
  - Handle deletion, blocks and ordering
prereqs: [hld/05-caching/redis.md, hld/08-messaging/kafka.md]
related: [hld/14-famous-system-designs/news-feed.md, hld/14-famous-system-designs/instagram.md, hld/07-distributed-systems/clocks.md]
refs: [tw-timeline, redis-zset, kafka, hll]
---
# Twitter-like timeline

## Problem statement

Users publish short posts and read the posts of everyone they follow. The core difficulty is the **asymmetric graph**: most users have few followers, and a few have 100 million.

## Functional requirements

- Post, delete, follow, unfollow
- Home timeline (followed accounts), profile timeline
- Like, repost, counters

Left out: search, trends, messages, ads.

## Non-functional requirements

- Home timeline p99 below 200 ms
- New posts visible within 5 s for most followers
- 99.99% for reading; posts are never lost
- Own posts visible at once

## Assumptions

200 million DAU, 2 posts and 20 timeline requests per day each. Average 200 followers. Peak 3 × average. 300 bytes per post without media.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Posts | 400M / 86,400 | 4,600/s, peak 14,000 |
| Timeline reads | 4B / 86,400 | 46,000/s, peak 139,000 |
| Fan-out on write | 4,600 × 200 | **926,000 inserts/s**, peak 2.8M |
| Fan-out on read | 46,000 × 200 followed | 9.3M lookups/s, peak 28M |
| Text storage | 400M × 300 B | 120 GB per day, 44 TB per year |
| Timeline cache | 200M × 800 IDs × 20 B | 3.2 TB, × 2 replicas = 6.4 TB |

**Conclusion**: writing in advance is 10 times cheaper than collecting on read, and makes reading fast. But one post by an account with 100 million followers means 100 million inserts, which take **100 s** at 1 million per second and block all others.

## API design

```text
POST   /v1/posts            Idempotency-Key   { "text", "mediaIds": [], "replyTo": null }
GET    /v1/timeline/home?cursor=...&limit=50
GET    /v1/users/{id}/posts?cursor=...
DELETE /v1/posts/{id}
PUT    /v1/users/{id}/following/{target}
```

## Data model

| Store | Key | Value |
|---|---|---|
| `posts` | `post_id` (time-ordered, 64 bit) | author, text, media, state |
| `posts_by_author` | `author_id`, `post_id` desc | |
| `followers` | `user_id`, `follower_id` | split for large accounts |
| `following` | `user_id`, `target_id` | is the target "large"? |
| `home:{userId}` | Redis list or sorted set | up to 800 post IDs |

Only IDs in the timeline: deletions and edits then take effect without visiting every list.

## High-level architecture

```mermaid
flowchart LR
    W["author"] --> PS["post service"] --> PDB[("posts")]
    PS -->|"outbox"| K["Kafka: posts"]
    K --> FO["fan-out workers"]
    FO --> G["graph service"]
    FO -->|"normal authors"| TC[("home timelines, Redis")]
    R["reader"] --> TS["timeline service"]
    TS --> TC
    TS -->|"large accounts: pull"| AC[("recent posts by author, cache")]
    TS --> HY["hydration: posts, users, counters"]
    TS --> VF["visibility filter"]
```

## Component details

### Hybrid fan-out

| Author | Method |
|---|---|
| Normal | insert into active followers' lists |
| Large (above a threshold such as 100,000 followers) | no fan-out; merged on reading |
| Inactive followers (30 days) | not served; list is created at the next login |

On reading, the service takes the list and the latest posts of the *few* large accounts the user follows and merges them by ID. Cost per read: 1 list plus perhaps 10 cache reads that are extremely hot and therefore well cached.

Leaving out inactive followers often saves the majority of writes.

!!! info "Documented fact"
    In the QCon talk "Timelines at Scale" (recorded 2012), Raffi Krikorian of Twitter explained the timeline architecture of that time. Secondary summaries report push into Redis timelines with special treatment of very large accounts. The system has changed since, and the thresholds above are our assumption.

### Order

Time-ordered IDs (Snowflake style) sort without a second field. Precision within milliseconds between machines does not matter.

### Counters

Likes as events, aggregated in the stream every second and written in batches. Display rounded. Who liked what is stored separately, with a unique key.

## Database selection

Posts: sharded by `post_id`, with a second table by author. Wide column or sharded MySQL/PostgreSQL both fit. Graph: two tables, one per direction, since each is queried.

## Caching strategy

Home timelines in Redis as a **rebuildable** view. Post contents as cache-aside. The posts of large accounts additionally in the process cache for a few seconds.

## Messaging strategy

Kafka partitioned by `author_id`. For the fan-out, a first stage splits into tasks of 5,000 followers each, so that one post does not block a partition.

## Scalability

Timelines sharded by `user_id`, fan-out workers scale by lag. Separate pools for small and medium-sized accounts.

## Consistency

Eventual between followers. The author's own view: add own posts directly from `posts_by_author`. Replies may arrive before the original; hydration loads the original.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Redis shard lost | replica; otherwise rebuild the list from `following` and `posts_by_author`, limited in rate |
| Fan-out backlog | reading also pulls from authors with whom the user interacts often |
| Kafka unavailable | the outbox keeps posts; only distribution is delayed |
| Hydration partially missing | leave out the affected posts |

## Security

Visibility (blocks, private accounts) when reading, not only when distributing. Rate limits for posts and follows. Detection of bots. Legal removal within a defined time by state in `posts`.

## Monitoring

Time from post to appearance in followers' lists (p50, p99), fan-out lag, timeline latency, share of rebuilt lists, hit ratio.

## Bottlenecks

Authors just below the threshold, hot posts during hydration, mass unfollow or blocks (filter when reading and clean up lazily).

## Trade-offs

Push: fast reads, expensive writes, storage for lists. Pull: cheap writes, slow reads. The hybrid has two code paths, and is thereby the most complex solution, but the only one that covers both extremes.

## Possible improvements

Ranking (see [news feed](news-feed.md)), dynamic threshold by load, regional timelines.

## Interview follow-up questions

??? question "A user follows 5,000 accounts and logs in after a year. What happens?"
    No list exists. Build it: read recent posts of the accounts with the latest activity in parallel, limited to e.g. 500 ms, show the result, complete in the background.

??? question "How does a deletion take effect immediately?"
    State in `posts` changes, and the cache entry is deleted. Timelines contain only IDs, hydration leaves out deleted posts. Lists are cleaned up lazily.

??? question "Why not store whole posts in the timelines?"
    300 bytes × 200 copies instead of 20: 15 times as much memory, and every edit or deletion would have to reach all copies.

??? question "An account rises from 90,000 to 110,000 followers. Does anything break?"
    The reader must see neither gaps nor duplicates. Merging by ID removes duplicates. Change the flag first, and only then stop the fan-out, so that posts are temporarily in both paths rather than in neither.
