---
level: Intermediate
priority: critical
summary: An O(1) least-recently-used cache from a hash map and a doubly linked list, the LinkedHashMap shortcut, thread safety options, and TTL and LFU variations.
objectives:
  - Implement get and put in O(1) with a hash map and doubly linked list
  - Explain the LinkedHashMap access-order shortcut
  - Make the cache thread-safe and discuss the trade-offs
related: [core-java/07-collections/hashmap.md, hld/00-foundations/04-building-blocks/02-cache-patterns.md, hld/05-caching/index.md]
refs: [api-linkedhashmap, caffeine]
---
# LRU cache

## Requirements

- `get(key)` returns the value or nothing, and marks the key as most recently used.
- `put(key, value)` inserts or updates; when over capacity, evict the **least recently used** key.
- Both in **O(1)**.

## Design

A hash map gives O(1) lookup; a **doubly linked list** keeps recency order and allows O(1) removal of any node given a reference. The map stores key to node.

```mermaid
flowchart LR
    H["head (sentinel)"] <--> A["most recent: k3"] <--> B["k1"] <--> C["least recent: k2"] <--> T["tail (sentinel)"]
    M["HashMap: k1, k2, k3 -> nodes"] -.-> A
    M -.-> B
    M -.-> C
```

- `get`: look up the node, unlink it, insert after head.
- `put`: update and move to front, or create a node at the front; if size exceeds capacity, remove the node before tail and its map entry.
- Sentinel head and tail nodes remove all null checks at the ends.

## Code

```java title="LruCache.java"
import java.util.*;

public class LruCache<K, V> {
    private static final class Node<K, V> {
        K key; V value; Node<K, V> prev, next;
        Node(K k, V v) { key = k; value = v; }
    }

    private final int capacity;
    private final Map<K, Node<K, V>> map = new HashMap<>();
    private final Node<K, V> head = new Node<>(null, null), tail = new Node<>(null, null);
    private long hits, misses;

    public LruCache(int capacity) {
        if (capacity <= 0) throw new IllegalArgumentException("capacity must be positive");
        this.capacity = capacity;
        head.next = tail; tail.prev = head;
    }

    public synchronized Optional<V> get(K key) {
        Node<K, V> n = map.get(key);
        if (n == null) { misses++; return Optional.empty(); }
        hits++;
        moveToFront(n);
        return Optional.of(n.value);
    }

    public synchronized void put(K key, V value) {
        Node<K, V> n = map.get(key);
        if (n != null) { n.value = value; moveToFront(n); return; }
        n = new Node<>(key, value);
        map.put(key, n);
        addFront(n);
        if (map.size() > capacity) {
            Node<K, V> lru = tail.prev;
            unlink(lru);
            map.remove(lru.key);
            System.out.println("  evicted " + lru.key);
        }
    }

    private void moveToFront(Node<K, V> n) { unlink(n); addFront(n); }
    private void addFront(Node<K, V> n) { n.next = head.next; n.prev = head; head.next.prev = n; head.next = n; }
    private void unlink(Node<K, V> n) { n.prev.next = n.next; n.next.prev = n.prev; }

    public synchronized List<K> order() {
        List<K> keys = new ArrayList<>();
        for (Node<K, V> n = head.next; n != tail; n = n.next) keys.add(n.key);
        return keys;
    }

    public static void main(String[] args) {
        LruCache<String, Integer> cache = new LruCache<>(3);
        cache.put("a", 1); cache.put("b", 2); cache.put("c", 3);
        System.out.println("order (MRU first): " + cache.order());
        System.out.println("get a -> " + cache.get("a").orElse(null) + ", order " + cache.order());
        System.out.println("put d:");
        cache.put("d", 4);
        System.out.println("order: " + cache.order());
        System.out.println("get b -> " + cache.get("b").map(String::valueOf).orElse("miss"));
        cache.put("c", 30);
        System.out.println("update c, order: " + cache.order());
        System.out.printf("hits %d, misses %d%n", cache.hits, cache.misses);

        // The JDK shortcut: LinkedHashMap in access order with removeEldestEntry
        Map<String, Integer> lhm = new LinkedHashMap<>(16, 0.75f, true) {
            protected boolean removeEldestEntry(Map.Entry<String, Integer> e) { return size() > 3; }
        };
        lhm.put("a", 1); lhm.put("b", 2); lhm.put("c", 3); lhm.get("a"); lhm.put("d", 4);
        System.out.println("LinkedHashMap keys (LRU first): " + lhm.keySet());
    }
}
```

```text title="Output"
order (MRU first): [c, b, a]
get a -> 1, order [a, c, b]
put d:
  evicted b
order: [d, a, c]
get b -> miss
update c, order: [c, d, a]
hits 1, misses 1
LinkedHashMap keys (LRU first): [c, a, d]
```

## Thread safety

| Option | Pros | Cons |
|---|---|---|
| `synchronized` methods (above) | simple, correct | every `get` is a write (it reorders), so all calls serialise |
| Lock striping (several LRU segments by key hash) | parallelism | LRU is per segment, approximate overall |
| Buffered reordering (Caffeine) | reads record access in a buffer, drained in batches | complex; use the library |

In production, use **Caffeine**: near-optimal hit rates with its Window TinyLFU policy, concurrent, with size, time and weight-based eviction.

## Variations

- **TTL**: store `expiresAt` per node; treat expired entries as misses on `get`, and evict them first.
- **LFU**: evict the least frequently used; O(1) with a map of frequency to a linked list of nodes and a `minFrequency` pointer.
- **Size by weight**: evict until total bytes fit, not entry count.

## Interview questions

??? question "Why a doubly linked list and not a singly linked one?"
    Removing an arbitrary node in O(1) needs its predecessor; with a singly linked list you would have to search for it. **Follow-up:** "Why store the key in the node?" On eviction you have the tail node and must remove its map entry, which needs the key.

??? question "Why does LRU get need a write lock?"
    Every hit changes the recency order, so reads mutate shared structure. That is why high-performance caches record accesses in buffers and apply them asynchronously.

## Summary

A hash map plus a doubly linked list with sentinels gives O(1) LRU get and put. `LinkedHashMap` with access order is the JDK shortcut. Thread safety is easy with one lock but limits concurrency; production code uses Caffeine.
