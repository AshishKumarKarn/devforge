---
level: Senior
objectives:
  - Design a URL frontier with priority and politeness
  - Deduplicate URLs and content at scale
  - Respect robots rules and avoid traps
prereqs: [hld/08-messaging/index.md]
related: [hld/14-famous-system-designs/search-engine.md, hld/05-caching/failure-modes.md]
refs: [rfc9309, google-crawl, bloom, rfc9110]
---
# Web crawler

## Problem statement

Download billions of web pages and keep them fresh, without overloading any site and without getting stuck in infinite URL spaces. The core is the **frontier**: which URL next, from which host, and when.

## Functional requirements

- Start from seed URLs, extract links, download pages
- Re-crawl by change rate and importance
- Store raw pages for the indexer

## Non-functional requirements

- Politeness: at most one connection per host, with a delay, respecting robots.txt
- Throughput: 1 billion pages per day
- Robust against traps, malformed content and slow servers

## Assumptions

1 billion pages per day, 100 KB average, 100 links per page, 10% of hosts serve 90% of pages.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Fetches | 1B / 86,400 | 11,600/s |
| Bandwidth | 11,600 × 100 KB | 1.2 GB/s = 9.3 Gbit/s |
| Storage | 1B × 100 KB × 0.25 compressed | 25 TB per day |
| Discovered links | 100B per day | must be deduplicated |
| Seen-URL set | 50B URLs × 8 B fingerprint | 400 GB |

**Conclusion**: deduplicating 100 billion links per day is the heaviest operation. Fetching is I/O-bound: many concurrent connections per machine.

## API design

Internal components only:

```text
frontier.enqueue(url, priority, discoveredFrom)
frontier.next(workerId) -> { url, host, earliestFetchTime }
store.put(urlHash, fetchTime, status, headers, body)
```

## Data model

- Seen set: 64-bit URL fingerprints in a sharded key-value store or Bloom filter
- `pages(url_hash, last_fetch, etag, last_modified, content_hash, change_rate, priority)`
- `hosts(host, robots_rules, robots_fetched_at, crawl_delay, error_rate)`
- Raw pages in object storage (WARC-like files)

## High-level architecture

```mermaid
flowchart LR
    SEED["seeds, sitemaps"] --> F["URL frontier"]
    F --> FQ["front queues by priority"] --> BQ["back queues: one per host, with next allowed time"]
    BQ --> W["fetchers: async I/O, DNS cache"]
    W --> RB["robots cache"]
    W --> ST[("raw page store")]
    W --> P["parser: links, canonical, content hash"]
    P --> DU["URL dedup: normalise, fingerprint, seen set"]
    DU --> F
    P --> CD["content dedup"]
    ST --> IX["indexer"]
```

## Component details

### Frontier

Two stages: **front queues** by priority (importance, change rate), **back queues** one per host with a timestamp when the host may be fetched next. A heap over back queues gives the next ready host. This structure separates *what* is important from *when* it is polite.

### Politeness and robots.txt

Fetch `robots.txt` per host, cache it, obey `Disallow` and the crawl delay if used. RFC 9309 says crawlers should not use a cached robots.txt for more than 24 hours unless it is unreachable, and if robots.txt is unreachable because of server errors, crawlers must assume complete disallow. Back off on 429 and 503 per host.

### Deduplication

URLs: normalise (lower-case host, remove default port and fragment, sort query parameters, remove known tracking parameters), then fingerprint and check the seen set. Content: hash of normalised text for exact duplicates, SimHash for near duplicates. Honour `rel=canonical`.

### Traps

Calendars with infinite "next month", session IDs in URLs, generated paths. Limits per host on pages and depth, detection of repetitive path patterns, low priority for URLs with many parameters.

### Re-crawl

Conditional requests with `If-None-Match` and `If-Modified-Since` (304 costs nothing). Estimate change rate per page and schedule accordingly.

## Database selection

Seen set: sharded key-value or in-memory Bloom filters per shard (false positives mean a few URLs are never crawled, which is acceptable). Page metadata: wide column. Raw pages: object storage.

## Caching strategy

DNS cache (resolution is a hidden bottleneck), robots cache, host metadata in memory of the frontier shard.

## Messaging strategy

Discovered URLs go to the frontier shard owning their host (partition by host), so politeness is enforced locally without coordination.

## Scalability

Partition everything by host hash: frontier, back queues, robots cache. Fetchers are stateless with async I/O (thousands of connections each).

## Consistency

Approximate is fine. The only hard rule is politeness, enforced by the host's single owner.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Host slow or erroring | back off exponentially, reduce priority |
| Frontier shard fails | replay its URLs from the durable queue |
| Huge or binary responses | size and type limits, abort the download |
| Parser crash on a page | isolate, skip, record |

## Security

Do not fetch internal addresses (SSRF protection for a crawler inside your network), identify with a clear user agent and contact page, sandbox parsing, handle legal removal requests.

## Monitoring

Fetches per second, errors by type, politeness violations (should be 0), frontier size and age by priority, duplicate rate, freshness of important pages.

## Bottlenecks

URL dedup, DNS, hosts with millions of pages (crawl delay limits throughput: depth over time).

## Trade-offs

Freshness against coverage: crawl capacity is finite. Bloom filters save memory and occasionally skip new URLs.

## Possible improvements

Rendering JavaScript for pages that need it (expensive, so selective), sitemaps and push notification protocols from sites, learned priority.

## Interview follow-up questions

??? question "How do you avoid hitting one site with 100 machines?"
    All URLs of a host belong to one frontier shard, which hands out at most one fetch at a time per host with a delay.

??? question "How do you detect that two URLs are the same page?"
    Normalisation, canonical links, redirects, and content hashes after fetching.

??? question "How do you prioritise the first billion pages?"
    By importance signals: links from important pages (PageRank-like), sitemaps, domain quality, user demand from search logs.
