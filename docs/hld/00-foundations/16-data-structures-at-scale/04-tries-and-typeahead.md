---
level: Senior
summary: Tries for prefix lookup, caching the top completions at each node, and the architecture of a typeahead service.
objectives:
  - Implement a trie with precomputed top-K completions per node
  - Design a typeahead service with offline aggregation, sharding and caching
  - Explain memory trade-offs and compressed alternatives
related: [hld/00-foundations/16-data-structures-at-scale/05-inverted-indexes.md, hld/14-famous-system-designs/search-engine.md]
refs: [es-suggest, lucene]
---
# Tries and typeahead

## The problem

As the user types "sys", show the most popular queries that start with it, within about 100 ms of the keystroke including the network, so the lookup itself must take a few milliseconds. With hundreds of millions of distinct past queries, scanning or sorting at request time is out of the question.

## Trie

A **trie** (prefix tree) stores strings character by character: each edge is a character and each path from the root spells a prefix. All strings with a given prefix are in the subtree under that prefix's node, found in **O(length of prefix)** steps, regardless of how many strings are stored.

```mermaid
flowchart TB
    R(("root")) --> S(("s"))
    S --> SY(("sy"))
    SY --> SYS(("sys"))
    SYS --> SYST(("syst ..."))
    SYST --> A["system design"]
    SYST --> B["systemd"]
    SY --> SYN(("syn ..."))
    SYN --> C["sync"]
```

**Finding the top completions** naively means traversing the whole subtree under "s", which may hold millions of entries. The standard fix is to **store the top K completions at each node**, computed when the trie is built. A lookup is then: walk the prefix, return the stored list.

```java title="TypeaheadDemo.java"
import java.util.*;

public class TypeaheadDemo {
    static final int K = 3;

    static final class Node {
        final Map<Character, Node> children = new TreeMap<>();
        List<Map.Entry<String, Long>> top = new ArrayList<>();   // precomputed best K completions
    }

    final Node root = new Node();

    void insert(String query, long count) {
        Node node = root;
        offer(node, query, count);
        for (char c : query.toCharArray()) {
            node = node.children.computeIfAbsent(c, x -> new Node());
            offer(node, query, count);
        }
    }

    private static void offer(Node node, String query, long count) {
        node.top.removeIf(e -> e.getKey().equals(query));
        node.top.add(Map.entry(query, count));
        node.top.sort(Map.Entry.<String, Long>comparingByValue().reversed().thenComparing(Map.Entry.comparingByKey()));
        if (node.top.size() > K) node.top.remove(K);
    }

    List<String> suggest(String prefix) {
        Node node = root;
        for (char c : prefix.toLowerCase().toCharArray()) {
            node = node.children.get(c);
            if (node == null) return List.of();
        }
        return node.top.stream().map(Map.Entry::getKey).toList();
    }

    public static void main(String[] args) {
        TypeaheadDemo t = new TypeaheadDemo();
        Map<String, Long> counts = new LinkedHashMap<>();
        counts.put("system design", 9_200L);
        counts.put("system design interview", 7_400L);
        counts.put("systemd", 3_100L);
        counts.put("sync vs async", 2_600L);
        counts.put("synchronized java", 4_800L);
        counts.put("syntax error", 1_900L);
        counts.put("spring boot", 12_000L);
        counts.forEach(t::insert);
        for (String prefix : List.of("s", "sy", "syn", "systemd", "kafka"))
            System.out.printf("%-8s -> %s%n", "\"" + prefix + "\"", t.suggest(prefix));
    }
}
```

```text title="Output"
"s"      -> [spring boot, system design, system design interview]
"sy"     -> [system design, system design interview, synchronized java]
"syn"    -> [synchronized java, sync vs async, syntax error]
"systemd" -> [systemd]
"kafka"  -> []
```

## Typeahead architecture

```mermaid
flowchart LR
    Q["search logs"] --> A["batch or streaming aggregation: counts per query, decay, filters"]
    A --> B["build tries with top-K per node, sharded by prefix"]
    B --> S["suggestion servers: tries in memory"]
    U["browser: debounce, cache"] --> CDN["CDN or edge cache for short prefixes"]
    CDN --> S
```

| Concern | Approach |
|---|---|
| Freshness | rebuild hourly or daily from aggregated logs; a small real-time layer for trending queries |
| Ranking | frequency with time decay, personalisation and location as a second stage |
| Sharding | by first characters, adjusting ranges for skew (many queries start with "s", few with "x"); or replicate the whole trie if it fits in memory |
| Caching | one- and two-character prefixes are few and hot: cache at the edge and in the browser |
| Client | debounce keystrokes (around 100 to 200 ms), cancel stale requests |
| Safety | filter offensive and private queries before they enter the index |

**Memory**: plain tries waste space on single-child chains. **Radix trees** (Patricia tries) merge them into single edges with multi-character labels, and **finite state transducers** (used by Lucene, and therefore Elasticsearch's completion suggester) share both prefixes and suffixes, compressing millions of terms into a compact in-memory automaton.

## Engineering scenario

A retailer's typeahead queried Elasticsearch with a prefix query on every keystroke: about 6,000 requests per second at peak and p99 of 400 ms. The team built a nightly trie of the top 2 million queries with top-10 completions per node, served from memory in each search pod (about 1.5 GB), cached one- and two-letter prefixes in the CDN for 5 minutes, and added 150 ms debouncing in the client. p99 dropped to 25 ms and search-cluster load to a fraction.

## Common mistakes

- Traversing subtrees at request time instead of precomputing top-K.
- Updating counts in the serving trie on every search.
- Ignoring skew when sharding by first letter.
- Suggesting queries that should be filtered.

## Interview questions

??? question "Design search autocomplete."
    Aggregate query logs offline with decay, build tries with top-K completions stored at each node, shard or replicate them in memory, cache short prefixes at the edge, debounce in the client, and add a small real-time layer for trending terms. **Follow-up:** "How do you update counts?" Rebuild periodically and swap atomically; do not mutate the serving structure per request.

??? question "Why store the top K at every node?"
    It makes a lookup O(prefix length) instead of a traversal of a subtree that can contain millions of entries, at the cost of memory and build time.

## Exercises

1. Add a weight for recency to `TypeaheadDemo`: counts decay by half every week.
2. Estimate the memory for 10 million queries averaging 20 characters with top-10 lists of references.

## Summary

Tries find all strings with a prefix in prefix-length time; precomputing the top completions at each node makes typeahead lookups constant per keystroke. Build offline from aggregated logs, serve from memory, shard by prefix with skew in mind, and cache and debounce aggressively.
