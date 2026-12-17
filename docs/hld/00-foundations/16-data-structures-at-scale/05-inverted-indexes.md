---
level: Senior
priority: critical
summary: Tokenisation, postings lists, boolean queries by merging sorted lists, TF-IDF and BM25 ranking, segments and near-real-time search, and sharding.
objectives:
  - Build an inverted index and answer AND queries by intersecting postings lists
  - Explain TF-IDF and BM25 ranking at a high level
  - Explain segments, near-real-time refresh and document versus term partitioning of a search index
related: [hld/14-famous-system-designs/search-engine.md, hld/00-foundations/12-partitioning/02-secondary-indexes.md, hld/00-foundations/06-storage-engines/02-sstables-and-lsm-trees.md]
refs: [lucene, es-docs, es-nrt, ddia]
---
# Inverted indexes

## The idea

A book's index maps each word to the pages where it appears. An **inverted index** does the same for documents: it maps each **term** to a **postings list**, the sorted IDs of documents containing it (often with positions and frequencies). It is the core of Lucene, Elasticsearch, OpenSearch, Solr and web search engines.

```mermaid
flowchart LR
    D1["doc 1: Kafka stores logs"] --> T["analyse: lowercase, tokenise, stem, drop stop words"]
    D2["doc 2: Raft replicates logs"] --> T
    D3["doc 3: Kafka uses Raft"] --> T
    T --> I["kafka → 1, 3<br/>log → 1, 2<br/>raft → 2, 3<br/>replicat → 2<br/>store → 1<br/>use → 3"]
```

## Analysis

Text is **analysed** the same way at index time and at query time: tokenise, lowercase, remove stop words, stem ("replicates" → "replicat"), handle synonyms and language-specific rules. If indexing and querying disagree, matches are missed.

## Answering queries

- **AND**: intersect postings lists. Both are sorted, so walk them together in O(a + b), starting with the shortest list; skip pointers or block indexes jump over long runs.
- **OR**: merge (union).
- **Phrase**: intersect, then check that positions are adjacent.

```java title="InvertedIndexDemo.java"
import java.util.*;
import java.util.stream.*;

public class InvertedIndexDemo {
    static final Set<String> STOP = Set.of("a", "the", "of", "and", "to", "in", "is", "for");
    final Map<String, TreeMap<Integer, Integer>> postings = new TreeMap<>();   // term -> (doc -> term frequency)
    final Map<Integer, Integer> docLength = new HashMap<>();

    static List<String> analyse(String text) {
        return Arrays.stream(text.toLowerCase().split("[^a-z0-9]+"))
                .filter(t -> !t.isBlank() && !STOP.contains(t))
                .map(t -> t.endsWith("s") && t.length() > 3 ? t.substring(0, t.length() - 1) : t)  // crude stemming
                .toList();
    }

    void index(int doc, String text) {
        List<String> terms = analyse(text);
        docLength.put(doc, terms.size());
        for (String t : terms) postings.computeIfAbsent(t, x -> new TreeMap<>()).merge(doc, 1, Integer::sum);
    }

    static List<Integer> intersect(List<Integer> a, List<Integer> b) {
        List<Integer> out = new ArrayList<>();
        int i = 0, j = 0;
        while (i < a.size() && j < b.size()) {
            int cmp = Integer.compare(a.get(i), b.get(j));
            if (cmp == 0) { out.add(a.get(i)); i++; j++; } else if (cmp < 0) i++; else j++;
        }
        return out;
    }

    List<Integer> and(String query) {
        List<List<Integer>> lists = analyse(query).stream()
                .map(t -> List.copyOf(postings.getOrDefault(t, new TreeMap<>()).keySet()))
                .sorted(Comparator.comparingInt(List::size)).toList();     // shortest first
        List<Integer> result = lists.get(0);
        for (List<Integer> l : lists.subList(1, lists.size())) result = intersect(result, l);
        return result;
    }

    Map<Integer, Double> rankTfIdf(String query) {
        int n = docLength.size();
        Map<Integer, Double> scores = new TreeMap<>();
        for (String t : analyse(query)) {
            Map<Integer, Integer> p = postings.getOrDefault(t, new TreeMap<>());
            if (p.isEmpty()) continue;
            double idf = Math.log((double) n / p.size());
            p.forEach((doc, tf) -> scores.merge(doc, (double) tf / docLength.get(doc) * idf, Double::sum));
        }
        return scores;
    }

    public static void main(String[] args) {
        InvertedIndexDemo idx = new InvertedIndexDemo();
        String[] docs = {
            "Kafka stores logs in partitions",
            "Raft replicates logs to followers",
            "Kafka uses Raft for metadata in KRaft mode",
            "Cassandra replicates partitions with gossip and hinted handoff",
            "Partitions and replicas of Kafka topics"};
        for (int i = 0; i < docs.length; i++) idx.index(i + 1, docs[i]);
        System.out.println("kafka     -> " + idx.postings.get("kafka"));
        System.out.println("partition -> " + idx.postings.get("partition"));
        System.out.println("AND(kafka partitions) = " + idx.and("kafka partitions"));
        System.out.println("AND(replicates logs)  = " + idx.and("replicates logs"));
        System.out.println("ranked(raft logs):");
        idx.rankTfIdf("raft logs").entrySet().stream()
                .sorted(Map.Entry.<Integer, Double>comparingByValue().reversed())
                .forEach(e -> System.out.printf("  doc %d  score %.3f  %s%n", e.getKey(), e.getValue(), docs[e.getKey() - 1]));
    }
}
```

```text title="Output"
kafka     -> {1=1, 3=1, 5=1}
partition -> {1=1, 4=1, 5=1}
AND(kafka partitions) = [1, 5]
AND(replicates logs)  = [2]
ranked(raft logs):
  doc 2  score 0.458  Raft replicates logs to followers
  doc 1  score 0.229  Kafka stores logs in partitions
  doc 3  score 0.153  Kafka uses Raft for metadata in KRaft mode
```

## Ranking

- **TF-IDF**: a term counts more if it is frequent **in this document** (term frequency) and rare **across documents** (inverse document frequency). "Raft" matters more than "logs" in the example because fewer documents contain it.
- **BM25**, the default in Lucene and Elasticsearch, refines this: term frequency saturates (the tenth occurrence adds little), and long documents are normalised.
- Production search adds business signals (popularity, freshness, personalisation) and often a second-stage reranker (learning to rank, or a neural model on the top few hundred results).

## How Lucene stores and updates it

The index is written in immutable **segments**, much like [SSTables](../06-storage-engines/02-sstables-and-lsm-trees.md): new documents are buffered in memory and flushed as a new segment; deletes are marked in a bitmap; background merges combine small segments and purge deleted documents. An update is a delete plus an insert.

In Elasticsearch, a **refresh** (by default every second for indices that receive searches) makes newly buffered documents searchable: **near-real-time**, not immediate. A separate **flush** with the translog provides durability.

## Distributing a search index

| | Document-partitioned (common) | Term-partitioned |
|---|---|---|
| Each shard holds | a subset of documents, with its own full index of them | the postings of a subset of terms for all documents |
| Query | scatter to all shards, gather and merge top results | only the shards for the query's terms |
| Indexing | one shard per document | many shards per document |
| Used by | Elasticsearch, Solr, most systems | some web-scale engines |

This is the same local-versus-global choice as [secondary indexes](../12-partitioning/02-secondary-indexes.md). Replicas of each shard add read throughput.

## Engineering scenario

A support tool searched tickets with SQL `LIKE '%term%'`, a full scan of 40 million rows taking up to 20 seconds. Indexing tickets into Elasticsearch through CDC, with an analyser for the product's languages, made searches take 50 to 200 ms with relevance ranking. Agents sometimes did not find a ticket they had created a moment earlier: the 1-second refresh. The UI now shows a newly created ticket from the database directly until the index catches up.

## Common mistakes

- `LIKE '%term%'` on large tables as search.
- Different analysers at index and query time.
- Treating the search index as the system of record.
- Too many tiny shards, or a few huge ones.

## Interview questions

??? question "How does an inverted index answer a multi-word query?"
    Analyse the query into terms, fetch each term's sorted postings list, intersect (AND) or merge (OR) them starting with the shortest, then score the candidates with BM25 and other signals and return the top results. **Follow-up:** "Why is search near-real-time?" Documents become searchable when the in-memory buffer is refreshed into a segment, about once a second by default.

??? question "How would you shard a search index for billions of documents?"
    Partition by document with replicas per shard; each query scatters to all shards and merges the top results. Use routing keys to keep tenant-specific queries on one shard, and tiered indices (hot, warm) for time-based data.

## Exercises

1. Add phrase queries to `InvertedIndexDemo` by storing positions.
2. Explain how you would reindex 2 billion documents into a new mapping without downtime.

## Summary

An inverted index maps analysed terms to sorted postings lists; boolean queries merge lists and ranking (TF-IDF, BM25) orders results. Lucene stores it in immutable segments with near-real-time refresh, and distributed search usually partitions by document and scatters queries.
