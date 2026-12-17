---
level: Intermediate
objectives:
  - Generate short unique keys without a central bottleneck
  - Serve very read-heavy traffic with low latency
  - Choose redirect semantics consciously
prereqs: [hld/01-system-design-fundamentals/estimation.md, hld/05-caching/index.md]
related: [hld/07-distributed-systems/clocks.md, hld/06-databases/dynamodb.md, hld/14-famous-system-designs/rate-limiter.md]
refs: [rfc9110, ddb-core, rfc9111, owasp-ssrf]
---
# URL shortener

## Problem statement

Turn long URLs into short ones and redirect visitors quickly and reliably. The difficulty lies not in the mapping, but in **key generation without coordination** and in redirects that must hardly ever fail: links are printed on paper.

## Functional requirements

- Create a short link, optionally with own alias and expiry
- Redirect
- Click statistics, possibly delayed

Left out: user interface, A/B targets, link bundles.

## Non-functional requirements

- Redirects: 99.99%, p99 below 50 ms at the edge region
- Creation: 99.9%, p99 below 300 ms
- Links never change their target by accident, and are durable

## Assumptions

100 million new links per month, read:write 100:1, 500 bytes per record, retention 5 years, peak three times average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Writes | 100M / (30 × 86,400) | 39/s, peak 116 |
| Reads | 39 × 100 | 3,900/s, peak 11,600 |
| Records | 100M × 60 | 6 billion |
| Storage | 6B × 500 B | 3 TB, 9 TB with three replicas |
| Key length | 62^7 = 3.5 × 10^12 | **7 characters** suffice, 0.17% used |
| Hot cache | 20% of 10M links active daily × 500 B | 1 GB |

**Conclusion**: writes are trivial, reads are moderate, and the cache is small. The challenge is availability, not throughput.

## API design

```text
POST /v1/links            Idempotency-Key: ...
{ "url": "https://...", "alias": "sale26", "expiresAt": "2027-01-01T00:00:00Z" }
201 { "shortUrl": "https://sho.rt/aZ3kP9q" }      409 alias taken

GET /aZ3kP9q              302 Location: https://...     404 unknown     410 expired
```

**301 or 302?** 301 may be cached permanently by browsers: less load, but no statistics and no subsequent change. Choose **302** (or 307) with a short `Cache-Control` time.

## Data model

| Table | Key | Attributes |
|---|---|---|
| `links` | `code` (partition) | `url`, `owner_id`, `created_at`, `expires_at`, `status` |
| `links_by_owner` | `owner_id`, `created_at` | `code` |
| `clicks` (column store) | `code`, `hour` | `count`, country, referrer |

## High-level architecture

```mermaid
flowchart LR
    U["visitor"] --> CDN["edge cache, TTL 60 s"] --> R["redirect service"]
    R --> C["Redis"]
    R --> D[("key-value store, replicated")]
    R -. "click event, asynchronous" .-> K["Kafka"] --> AG["aggregator"] --> CH[("column store")]
    A["author"] --> W["link service"] --> D
    W --> KG["ID range allocator"]
    W --> AB["abuse check"]
```

## Component details

### Key generation

| Method | Advantage | Problem |
|---|---|---|
| Hash of the URL, first 7 characters | same URL gives same key | collisions: check and repeat; two owners share a link |
| Random, insert if absent | cannot be guessed, simple | rare collision, one retry |
| Counter in base 62 | no collision | guessable; counter is central |
| **Ranges**: each instance takes 100,000 numbers | no coordination per request | gaps on restart are harmless |

**Proposal**: ranges plus a reversible permutation (a small Feistel network over 41 bits), so that neighbouring numbers do not give neighbouring codes. Random with conditional insert is equally defensible at 39 writes/s: with 6 billion of 3.5 trillion used, the collision probability is 0.17% per attempt. *Mention that the simple variant suffices here.*

### Redirect

Edge → Redis → database. Store the **absence** of codes briefly, too, against scanning. Statistics never block the redirect: buffer events locally and send them in batches; if Kafka is down, discard.

## Database selection

Access only by key, no joins, high availability: a key-value store such as DynamoDB or Cassandra. PostgreSQL would also manage 3 TB and 11,600 reads/s with cache and replicas. Choose it if the team already operates it.

## Caching strategy

Cache-aside with TTL 24 h and jitter; deletion on change or block; edge TTL 60 s as a limit for blocks to take effect. A viral link is served by the edge and a local cache.

## Messaging strategy

Kafka only for clicks, partitioned by `code`. At-least-once is adequate, since statistics tolerate tiny duplicates; for billing, deduplicate by event ID.

## Scalability

Stateless services in several regions. The table is partitioned by `code`, which is evenly distributed. Ranges are allocated from a small, strongly consistent table.

## Consistency

New links must be usable at once by their author: on a miss in the local replica, read from the home region before responding 404. Alias uniqueness needs a conditional insert in one leader region.

## Failure scenarios

| Failure | Effect | Reaction |
|---|---|---|
| Redis fails | higher latency | limited reads directly from the database |
| Range allocator fails | running instances continue with their stock | refill at 20% remaining |
| Region fails | redirects from another region | global table, DNS or anycast |
| Kafka fails | statistics missing | redirects unaffected |

## Security

Check targets against malware lists on creation **and** periodically, since targets change. Permit only `http` and `https`. If you load previews, protect against SSRF. Limit creation per account. Sequential codes reveal private links, hence the permutation; codes are still no access protection.

## Monitoring

Redirect success rate and p99 by region, cache hit ratio, 404 rate (a jump suggests scanning or data loss), remaining range, consumer lag.

## Bottlenecks

One viral link (edge), analytics queries over large ranges (pre-aggregation), abuse checks by external services (asynchronous, with a preliminary status).

## Trade-offs

302 gives statistics and control, and costs load. Ranges give speed, and lose gap-free numbering. Edge caching delays blocks by up to a minute.

## Possible improvements

Custom domains per customer, targets by country or device, links created offline, moving cold links to cheaper storage.

## Interview follow-up questions

??? question "The same URL is shortened twice. Same code?"
    Usually not: owners want separate statistics and lifetimes. If desired, use an index on `hash(url) + owner`, and accept that this is an additional read.

??? question "How do you delete expired links?"
    Check on read and respond 410. Delete in the background by store TTL. Do not reuse codes, or old printed links will lead to foreign targets.

??? question "A link gets one million clicks per minute. What changes?"
    17,000/s for one key: the edge answers nearly everything. The click stream needs `code#shard` as key, otherwise one partition becomes hot.
