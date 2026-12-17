---
level: Intermediate
priority: critical
objectives:
  - Navigate the hierarchy and choose a collection from access patterns
  - Compare complexity and memory cost, not only big-O
  - Use sequenced, immutable and specialised collections
related: [core-java/07-collections/arraylist-linkedlist.md, core-java/07-collections/hashmap.md, core-java/07-collections/sorted-and-heaps.md, core-java/07-collections/iteration-and-concurrent.md]
refs: [api-hashmap, api-arraylist, jep269, jep431, api-linkedhashmap]
---
# Collections framework overview

## Why a framework

Before Java 1.2, `Vector`, `Hashtable` and arrays had unrelated APIs. The framework separated **interfaces** (what you can do) from **implementations** (how, at what cost) and **algorithms** (`sort`, `binarySearch`). Declaring `List<Order>` instead of `ArrayList<Order>` is that idea applied.

## Hierarchy

```mermaid
flowchart TB
    Iterable --> Collection
    Collection --> SequencedCollection
    Collection --> Set
    Collection --> Queue
    SequencedCollection --> List
    SequencedCollection --> Deque
    SequencedCollection --> SequencedSet
    Set --> SequencedSet
    SequencedSet --> LinkedHashSet
    SequencedSet --> SortedSet --> NavigableSet --> TreeSet
    Set --> HashSet
    Queue --> Deque
    Queue --> PriorityQueue
    Deque --> ArrayDeque
    List --> ArrayList
    List --> LinkedList
    Deque --> LinkedList
    Map --> SequencedMap
    SequencedMap --> LinkedHashMap
    SequencedMap --> SortedMap --> NavigableMap --> TreeMap
    Map --> HashMap
    Map --> ConcurrentMap --> ConcurrentHashMap
```

`Map` is not a `Collection`: it holds pairs, and "add one element" has no meaning for it. **Sequenced** interfaces (JEP 431, Java 21) gave ordered collections a common `getFirst`, `getLast` and `reversed`. Earlier, reading the last element meant `list.get(list.size() - 1)`, `deque.getLast()` or, for a `LinkedHashSet`, iterating to the end.

## Complexity

| Structure | Get / contains | Insert | Remove | Order | Nulls |
|---|---|---|---|---|---|
| `ArrayList` | index O(1), contains O(n) | end amortized O(1), middle O(n) | O(n) | insertion | yes |
| `LinkedList` | O(n) | O(1) at the ends or at an iterator | O(1) at ends or iterator | insertion | yes |
| `ArrayDeque` | ends O(1) | ends amortized O(1) | ends O(1) | insertion | **no** |
| `HashMap` / `HashSet` | O(1) expected, O(log n) worst with comparable keys | same | same | none | one null key |
| `LinkedHashMap` | as `HashMap` | as `HashMap` | as `HashMap` | insertion or access | one null key |
| `TreeMap` / `TreeSet` | O(log n) | O(log n) | O(log n) | sorted | no null key with natural order |
| `PriorityQueue` | peek O(1), contains O(n) | O(log n) | poll O(log n), arbitrary O(n) | heap order only | **no** |
| `ConcurrentHashMap` | O(1) expected | O(1) expected | O(1) expected | none | **no** keys or values |
| `EnumMap` / `EnumSet` | O(1), array or bit vector | O(1) | O(1) | declaration | no null key |

Big-O hides constants that decide real performance. A cache miss costs on the order of 100 ns while a sequential read costs well under 1 ns, so `ArrayList` beats `LinkedList` even for many operations that look better on paper.

## Choosing

```mermaid
flowchart TD
    A{"Key to value?"} -- yes --> B{"Shared between threads?"}
    B -- yes --> CHM["ConcurrentHashMap"]
    B -- no --> C{"Order needed?"}
    C -- none --> HM["HashMap"]
    C -- "insertion or LRU" --> LHM["LinkedHashMap"]
    C -- "sorted or range" --> TM["TreeMap"]
    A -- no --> D{"Unique?"}
    D -- yes --> HS["HashSet, LinkedHashSet, TreeSet"]
    D -- no --> E{"Access"}
    E -- "by index or scan" --> AL["ArrayList"]
    E -- "stack or queue" --> AD["ArrayDeque"]
    E -- "by priority" --> PQ["PriorityQueue"]
```

## Immutable factories

`List.of`, `Set.of` and `Map.of` (Java 9) reject nulls, reject duplicate keys at creation, and store elements in compact field-based or array-based classes. `Set.of` and `Map.of` deliberately **randomize iteration order per JVM run**, so nobody can depend on it. A test that passes locally and fails in CI with `Map.of` often has this cause.

## Memory cost

A `HashMap` entry is a node (header, hash, key, value, next: 32 bytes with compressed references, 24 with the compact object headers that JDK 27 enables by default) plus a table slot, plus the key and value objects. A million `Integer` to `Integer` entries need roughly 65 to 72 MB; two `int[]` arrays need 8 MB. Measure with JOL before choosing a map of boxed numbers for a large in-memory index.

## Engineering scenario: LRU in a few lines

```java title="Lru.java"
import java.util.*;

public class Lru<K, V> extends LinkedHashMap<K, V> {
    private final int capacity;
    public Lru(int capacity) { super(16, 0.75f, true); this.capacity = capacity; }   // access order
    @Override protected boolean removeEldestEntry(Map.Entry<K, V> e) { return size() > capacity; }

    public static void main(String[] args) {
        var cache = new Lru<String, Integer>(2);
        cache.put("a", 1); cache.put("b", 2);
        cache.get("a");
        cache.put("c", 3);
        System.out.println(cache.keySet());
    }
}
```

```text title="Output"
[a, c]
```

In access-order mode **`get` modifies the structure**. Concurrent reads under a read lock corrupt it. Use a full lock, or a real cache such as Caffeine.

## Interview questions

??? question "Why does ArrayDeque beat Stack and LinkedList?"
    `Stack` extends `Vector`: synchronized, and it exposes index operations. `LinkedList` allocates a node per element. `ArrayDeque` is a circular array, compact and cache-friendly, with no per-element allocation.

??? question "Why does ConcurrentHashMap forbid null when HashMap allows it?"
    `get` returning null would be ambiguous: absent, or mapped to null? In `HashMap` you can follow with `containsKey`. In a concurrent map another thread may change it between the two calls, so the ambiguity cannot be resolved.

??? question "When would you choose TreeMap over HashMap with millions of entries?"
    When you need order-based queries: floor and ceiling, ranges, first and last, sorted iteration. Examples are an order book by price, time-window lookup and consistent-hash rings. If you need sorting only once at the end, collecting and sorting is cheaper.

## Exercises

1. Pick structures for: recent searches per user, a leaderboard with rank queries, feature flags keyed by enum, and an in-flight request registry. Justify memory as well as time.
2. Measure a `HashMap<Integer,Integer>` of one million entries with JOL and check the estimate above.

## Summary

Choose by access pattern, ordering and sharing, in that order. Prefer array-backed structures. Know the null rules, the cost of boxing and the surprising mutability of access-ordered maps.
