---
level: Senior
priority: critical
objectives:
  - Recite HashMap internals with exact thresholds
  - Choose the right collection by access pattern
  - Pick a thread-safe collection and explain its guarantees
related: [core-java/07-collections/hashmap.md, core-java/07-collections/index.md, core-java/07-collections/iteration-and-concurrent.md, core-java/07-collections/arraylist-linkedlist.md]
refs: [api-hashmap, hashmap-src, jep180, api-chm, api-arraylist, jep431]
---
# Collections in twelve minutes

## HashMap on one screen

```mermaid
flowchart LR
    K["key.hashCode()"] --> S["spread: h ^ (h >>> 16)"] --> I["index = hash & (n - 1)"]
    I --> B{"bin"}
    B -- "empty" --> N["new node"]
    B -- "list, under 8" --> L["append, equals check"]
    B -- "list reaches 8 and table at least 64" --> T["treeify to red-black tree"]
    B -- "list reaches 8, table under 64" --> R["resize instead"]
```

| Fact | Value |
|---|---|
| Default capacity | 16, table allocated lazily on first put |
| Load factor | 0.75; resize when size exceeds capacity × 0.75 |
| Capacity | always a power of two, so `& (n - 1)` replaces `%` |
| Resize | doubles; each bin splits into "stays" and "moves by old capacity", order preserved |
| Treeify | bin length 8 **and** table ≥ 64 (`MIN_TREEIFY_CAPACITY`) |
| Untreeify | bin shrinks to 6 on resize split |
| Null | one null key allowed (bin 0), null values allowed |
| Iteration | fail-fast via `modCount`, best effort |

The tree turns worst-case lookups from O(n) to O(log n) when many keys collide (JEP 180). Keys should be `Comparable` to order well in a tree bin.

## A trap you can show

```java title="MutableKey.java"
import java.util.*;

public class MutableKey {
    public static void main(String[] args) {
        List<Integer> key = new ArrayList<>(List.of(1));
        Map<List<Integer>, String> map = new HashMap<>();
        map.put(key, "v");
        key.add(2);                                    // hash changes after insertion
        System.out.println(map.get(key) + " " + map.containsKey(List.of(1)) + " " + map.size());

        List<Integer> list = new ArrayList<>(List.of(1, 2, 3));
        for (Integer i : list) if (i == 2) list.remove(i);   // removes the second-to-last element
        System.out.println(list);                              // no exception: hasNext() sees cursor == size
    }
}
```

```text title="Output"
null false 1
[1, 3]
```

The entry is still in the map, but unreachable: the stored hash no longer matches the key, and the old equal key no longer equals the mutated one. And the loop's "removal without `ConcurrentModificationException`" works only because the iterator stops before checking; remove any other element and it throws.

## Choosing

| Need | Choose | Why |
|---|---|---|
| Index access, append | `ArrayList` | contiguous, cache-friendly, grows by 1.5× |
| Queue or stack | `ArrayDeque` | faster than `LinkedList` and `Stack` |
| Key lookup | `HashMap` | O(1) average |
| Insertion or access order | `LinkedHashMap` | `accessOrder = true` plus `removeEldestEntry` = LRU |
| Sorted, range queries | `TreeMap` | red-black tree, O(log n), `floorKey`, `subMap` |
| Priority | `PriorityQueue` | binary heap; iteration order is **not** sorted |
| Enum keys | `EnumMap`, `EnumSet` | arrays and bit vectors |
| Unmodifiable | `List.of`, `Map.of`, `copyOf` | no nulls; `Map.of` iteration order unspecified |
| First and last uniformly | `SequencedCollection` (JDK 21) | `getFirst`, `reversed` |

`LinkedList` is almost never the answer: each node is an object, traversal misses caches, and `get(i)` is O(n).

## Concurrency

| Collection | Guarantee | Use |
|---|---|---|
| `Collections.synchronizedMap` | one lock; iterate inside `synchronized` | legacy |
| `ConcurrentHashMap` | CAS for empty bins, lock per bin head; no nulls; weakly consistent iterators; `compute` atomic per key | shared maps, caches |
| `CopyOnWriteArrayList` | copy on each write; snapshot iterators | listeners, read-mostly |
| `ConcurrentSkipListMap` | lock-free sorted map | concurrent sorted data |
| `BlockingQueue` implementations | producer-consumer with blocking | work hand-off |

`ConcurrentHashMap.size()` is an estimate under concurrent updates; `get` then `put` is not atomic, use `computeIfAbsent` or `merge`. Avoid long work inside `compute`: it blocks the bin.

## Rapid-fire questions

??? question "Why is HashMap capacity a power of two?"
    So `hash & (n - 1)` selects the bin cheaply and resizing can split each bin into exactly two. The spread step mixes high bits in, since the mask only uses low bits.

??? question "Why doesn't ConcurrentHashMap allow null?"
    `get` returning null would be ambiguous between "absent" and "mapped to null", and in a concurrent map you cannot resolve that with a second call.

??? question "HashMap or TreeMap for 1 million entries with range queries?"
    TreeMap: ranges and ordered navigation are O(log n). HashMap cannot do ranges at all.

??? question "What is fail-fast?"
    Iterators check a modification count and throw `ConcurrentModificationException` when the collection changed structurally outside the iterator. It is a best-effort bug detector, not a concurrency guarantee.

## Say it in an interview

"HashMap spreads the hash, masks into a power-of-two table, chains collisions and turns long bins into trees once the table has 64 buckets; it doubles at 75% load. For concurrency I use ConcurrentHashMap with atomic `compute` and `merge`, and I never mutate a key after inserting it."
