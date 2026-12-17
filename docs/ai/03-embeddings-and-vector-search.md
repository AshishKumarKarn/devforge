---
level: Intermediate
priority: critical
summary: What embeddings are, cosine similarity (with a runnable search), approximate nearest-neighbour indexes (HNSW, IVF, product quantization), filtering, and choosing a vector store.
objectives:
  - Explain embeddings and similarity metrics
  - Compare exact search with HNSW and IVF indexes on recall, speed and memory
  - Design vector search with metadata filters and updates
related: [ai/04-retrieval-augmented-generation.md, hld/00-foundations/16-data-structures-at-scale/index.md, hld/14-famous-system-designs/search-engine.md]
refs: [hnsw-paper, faiss, pgvector]
---
# Embeddings and vector search

## Embeddings

An **embedding model** maps a piece of text (or an image) to a vector of a few hundred to a few thousand numbers, such that texts with similar **meaning** get nearby vectors. "How do I reset my password?" and "I forgot my login credentials" end up close although they share almost no words; that is what keyword search misses.

Uses: semantic search, retrieval for RAG, deduplication, clustering, recommendations, classification with few labels.

## Similarity

| Metric | Formula | Notes |
|---|---|---|
| Cosine similarity | `a·b / (|a| |b|)` | angle only; the usual choice for text |
| Dot product | `a·b` | equals cosine when vectors are normalised to length 1 |
| Euclidean distance | `|a − b|` | equivalent ranking to cosine for normalised vectors |

Normalise vectors once at write time, then use the dot product: it is the cheapest.

Exact search compares the query with every vector. Real embeddings come from a model; this program uses tiny hand-made 4-dimensional vectors to show the mechanics:

```java title="VectorSearch.java"
import java.util.*;

public class VectorSearch {
    record Doc(String text, double[] v) {}

    static double[] normalise(double... v) {
        double n = Math.sqrt(Arrays.stream(v).map(x -> x * x).sum());
        return Arrays.stream(v).map(x -> x / n).toArray();
    }
    static double dot(double[] a, double[] b) { double s = 0; for (int i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

    public static void main(String[] args) {
        // dimensions, loosely: [account access, payments, shipping, food]
        List<Doc> docs = List.of(
                new Doc("Reset your password from the login page", normalise(0.9, 0.1, 0.0, 0.0)),
                new Doc("Two-factor codes are sent by SMS",       normalise(0.8, 0.0, 0.1, 0.0)),
                new Doc("Refunds take 5 business days",           normalise(0.1, 0.9, 0.2, 0.0)),
                new Doc("Track your parcel with the order id",    normalise(0.0, 0.2, 0.9, 0.0)),
                new Doc("Our cafe serves vegan lunch",            normalise(0.0, 0.0, 0.0, 1.0)));

        Map<String, double[]> queries = new LinkedHashMap<>();
        queries.put("I forgot my login credentials", normalise(0.95, 0.05, 0.0, 0.0));
        queries.put("where is my money back?",       normalise(0.05, 0.85, 0.3, 0.0));

        queries.forEach((q, qv) -> {
            System.out.println("query: " + q);
            docs.stream().sorted(Comparator.comparingDouble((Doc d) -> -dot(qv, d.v()))).limit(2)
                .forEach(d -> System.out.printf("  %.3f  %s%n", dot(qv, d.v()), d.text()));
        });
    }
}
```

```text title="Output"
query: I forgot my login credentials
  0.998  Reset your password from the login page
  0.991  Two-factor codes are sent by SMS
query: where is my money back?
  0.991  Refunds take 5 business days
  0.529  Track your parcel with the order id
```

## Approximate nearest neighbours (ANN)

Exact search over 100 million 1,024-dimensional vectors means 100 billion multiplications per query. ANN indexes trade a little **recall** (sometimes missing a true neighbour) for orders of magnitude in speed.

| Index | Idea | Strengths | Costs |
|---|---|---|---|
| **HNSW** | multi-layer proximity graph; greedy walk from a coarse top layer down to the dense bottom layer | high recall, fast queries, incremental inserts | memory heavy (vectors plus graph links), slow to build |
| **IVF** | cluster vectors with k-means; search only the `nprobe` nearest clusters | smaller, fast to build | recall depends on `nprobe`; clusters need retraining as data drifts |
| **PQ** (product quantization) | compress each vector into short codes per sub-vector | 10 to 50x less memory | lower precision; often rerank top results with full vectors |
| **DiskANN** and similar | graph index on SSD | billions of vectors per machine | more complex |

```mermaid
flowchart TB
    subgraph L2["layer 2: few nodes, long links"]
        A2["entry"] --> B2["node"]
    end
    subgraph L1["layer 1: more nodes"]
        B1["node"] --> C1["node"] --> D1["node"]
    end
    subgraph L0["layer 0: all vectors, short links"]
        D0["node"] --> E0["closest found"]
    end
    B2 --> B1
    D1 --> D0
```

HNSW parameters: `M` (links per node: memory and recall), `efConstruction` (build quality) and `efSearch` (query-time breadth: recall versus latency). Tune `efSearch` against a measured **recall@k** compared with exact search on a sample.

## Filtering

Real queries combine meaning with constraints: "documents similar to X **for tenant 42, in English, updated this year**".

- **Pre-filtering** (restrict candidates, then search) is exact for the filter but can break graph traversal when the filter is very selective.
- **Post-filtering** (search, then drop) may return too few results.
- Good engines integrate filters into the traversal, or partition by the most common filter (per tenant indexes). For multi-tenant systems, the tenant filter is a **security** boundary, not just relevance.

## Choosing a store

| Option | Fits |
|---|---|
| `pgvector` in PostgreSQL | up to tens of millions of vectors, transactional updates with your data, one less system |
| Search engines with vector support (OpenSearch, Elasticsearch, Vespa) | hybrid keyword plus vector search at scale |
| Dedicated vector databases | very large collections, managed scaling |
| In-process libraries (FAISS, hnswlib) | batch jobs, embedded use |

Re-embedding everything is required when you change embedding models (vectors from different models are not comparable), so store the source text and model version with each vector.

## Interview questions

??? question "Why not just use keyword search?"
    Keyword search misses synonyms and paraphrases; vector search matches meaning. But vector search misses exact identifiers, product codes and rare names that keywords catch, so production systems combine both (hybrid search). **Follow-up:** "How do you combine the rankings?" Reciprocal rank fusion or a learned reranker ([RAG](04-retrieval-augmented-generation.md)).

??? question "HNSW or IVF?"
    HNSW for high recall and low latency when the index fits in memory and data changes incrementally; IVF (often with PQ) when memory is the constraint or the collection is huge, accepting tuning of `nprobe` and periodic retraining.

## Summary

Embeddings place similar meanings near each other; cosine or dot product on normalised vectors measures similarity. ANN indexes such as HNSW and IVF with PQ make search fast at the cost of some recall, which you measure and tune. Integrate metadata filters carefully (they may be security boundaries), and store text and model versions so you can re-embed.
