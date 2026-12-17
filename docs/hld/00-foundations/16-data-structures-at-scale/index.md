---
level: Senior
summary: The data structures behind large-scale systems, HyperLogLog, count-min sketch and top-K, geohashes and quadtrees, tries and inverted indexes.
objectives:
  - Navigate the data-structures-at-scale topics
---
# Data structures at scale

Many system design questions reduce to choosing the right data structure: counting unique visitors without storing them, finding trending hashtags in a stream, finding drivers near a rider, suggesting completions as the user types, searching billions of documents. Each page here builds the structure in a short, runnable Java program and connects it to the systems that use it. [Bloom filters](../06-storage-engines/05-bloom-filters.md), [skip lists](../06-storage-engines/04-skip-lists.md) and [Merkle trees](../06-storage-engines/03-merkle-trees.md) live in the storage engines group.

| Question | Structure | Trade |
|---|---|---|
| How many distinct? | HyperLogLog | about 1% error for kilobytes of memory |
| How often, and which are most frequent? | Count-min sketch, top-K | overestimates, never underestimates |
| What is near this point? | Geohash, quadtree, S2, H3 | cell edges need neighbour searches |
| Which strings start with this prefix? | Trie | memory for speed; precomputed top completions |
| Which documents contain these words? | Inverted index | write amplification for fast search |

<!-- topic-map -->
