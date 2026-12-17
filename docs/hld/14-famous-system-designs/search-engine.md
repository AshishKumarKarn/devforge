---
level: Staff
objectives:
  - Build and shard an inverted index
  - Serve queries with scatter-gather and tiered ranking
  - Keep the index fresh while serving
prereqs: [hld/06-databases/storage-indexing.md]
related: [hld/14-famous-system-designs/web-crawler.md, hld/02-scalability-reliability/index.md]
refs: [es-docs, google-crawl, tail, bloom]
---
# Search engine

## Problem statement

Given billions of documents, return the ten most relevant for a query within a few hundred milliseconds. The difficulty is answering over **thousands of shards** fast enough that the slowest one does not decide the latency.

## Functional requirements

- Keyword search with ranking, snippets, pagination
- Spelling correction, autocomplete
- Freshness: new pages appear within hours, news within minutes

## Non-functional requirements

- p99 below 300 ms
- 99.99% available; partial results acceptable under failure
- Index billions of documents

## Assumptions

10 billion documents, 20 KB of text each, 100,000 queries/s at peak, index compressed to 15% of text.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Text | 10B × 20 KB | 200 TB |
| Index | 15% | 30 TB |
| Shards | 30 TB / 50 GB per shard | 600 shards |
| Replicas for throughput | 100,000 qps / 2,000 qps per replica | **50 replicas of the full index** |
| Machines | 600 × 50 | 30,000 shard copies |

**Conclusion**: a query touches all 600 shards; with that fan-out, the tail of each shard dominates. Tiering and hedging are necessary.

## API design

```text
GET /v1/search?q=distributed+consensus&lang=en&page=1
-> { results: [ { url, title, snippet } ], correctedQuery, nextPage }
GET /v1/suggest?prefix=distr
```

## Data model

**Inverted index**: term → posting list of (doc ID, positions, field), sorted by doc ID and compressed (delta plus variable-length encoding). Plus a document store for titles and snippets, and per-document signals (quality, freshness, links).

## High-level architecture

```mermaid
flowchart LR
    Q["user query"] --> FE["frontend: parse, spell, cache"]
    FE --> RT["root: scatter-gather"]
    RT --> T1["tier 1: best 10% of documents"]
    RT -. "if too few results" .-> T2["tier 2: the rest"]
    T1 --> S1["shard 1 replica"]
    T1 --> S2["shard 2 replica"]
    T1 --> SN["shard n replica"]
    RT --> RR["re-ranking of top candidates"]
    RR --> DS["doc store: snippets"]
    CR["crawler"] --> IB["indexer"] --> NEW["fresh index, small"]
    IB --> BASE["base index rebuilt periodically"]
    RT --> NEW
```

## Component details

### Document partitioning

Shard by document (each shard has a complete index for its documents) rather than by term. A query goes to every shard, each returns its top k, and the root merges. Term partitioning would send fewer requests, but posting lists of common terms become hot and multi-term queries need cross-shard intersection.

### Query processing on a shard

Intersect posting lists for the terms (start with the rarest), score candidates with a cheap function (BM25 plus static quality), keep the top k with a heap. Early termination: if lists are ordered by quality, stop when no remaining document can beat the current k-th.

### Tail latency

Each shard request has a deadline. Hedged requests to a second replica after the 95th percentile. Return results without the slowest few shards if needed, as relevance barely changes.

### Freshness

The large base index is rebuilt in batches; a small, frequently updated index holds recent documents; queries ask both. Deletions as tombstones until the next rebuild.

!!! info "Documented fact"
    Google's public guide on how Search works describes three stages: crawling, indexing (including canonicalisation of duplicate pages) and serving results.

## Database selection

Custom index files on local SSD in memory-mapped form; Elasticsearch or OpenSearch for smaller scales. Document store: key-value. Signals: column store.

## Caching strategy

Result cache for popular queries (a large share of traffic is repeated), posting list cache in memory, snippet cache.

## Messaging strategy

Crawler → indexer via queues or Kafka. Index builds are batch pipelines; new segments are distributed to replicas.

## Scalability

Shards for size, replicas for throughput, tiers to avoid scanning everything, regional serving copies.

## Consistency

Eventual: the index is a snapshot. Segments are swapped atomically per replica.

## Failure scenarios

| Failure | Reaction |
|---|---|
| A shard's replicas fail | partial results; alert |
| Bad index build | canary on a few replicas, compare quality metrics, roll back |
| Query of death | per-query CPU limit, block pattern |

## Security

Spam and manipulation detection, safe search, query logs as personal data with retention, protection against scraping.

## Monitoring

Latency per stage and shard, share of partial results, cache hit ratio, index freshness, quality metrics from human ratings and click models.

## Bottlenecks

Fan-out tail, long posting lists of common terms, index rebuild time.

## Trade-offs

Document partitioning: simple, large fan-out. Tiering: faster, risk of missing results in tier 2. Partial results: speed against completeness.

## Possible improvements

Semantic retrieval with embeddings combined with keywords, learning to rank, query understanding.

## Interview follow-up questions

??? question "Why not use a relational database with LIKE?"
    `LIKE '%term%'` scans everything. An inverted index jumps straight to documents with the term, and stores positions for phrase queries.

??? question "How does autocomplete work?"
    A separate structure: prefix → top completions, precomputed from query logs (a trie or sorted list), served from memory with a few ms latency.

??? question "How do you make page 2 consistent with page 1?"
    Fetch e.g. the top 100 for the query once and cache for minutes, paging within that list.
