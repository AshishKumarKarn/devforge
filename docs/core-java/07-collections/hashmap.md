---
level: Senior
priority: critical
objectives:
  - Walk through put, get and resize from the OpenJDK implementation
  - Explain hash spreading, power-of-two tables, load factor and treeification
  - Reason about concurrent misuse and choose sizes correctly
  - Explain HashSet and LinkedHashMap as variations of HashMap
prereqs: [core-java/03-oop/object-contracts.md, core-java/07-collections/index.md]
related: [core-java/07-collections/iteration-and-concurrent.md, core-java/07-collections/sorted-and-heaps.md, hld/04-load-balancing/consistent-hashing.md]
refs: [api-hashmap, hashmap-src, jep180, api-linkedhashmap]
---
# HashMap internals

## Why hashing

A sorted structure finds a key in O(log n) comparisons. Hashing computes *where the key should be* and goes there, for O(1) expected time. Everything below exists to keep that expectation true: spreading the hash, limiting the load, and damage control when keys collide anyway.

## Structure

```java
transient Node<K,V>[] table;      // length is always a power of two
int threshold;                    // capacity * loadFactor
final float loadFactor;           // 0.75 by default

static class Node<K,V> { final int hash; final K key; V value; Node<K,V> next; }
```

![HashMap table with a linked bucket and a treeified bucket](../../assets/diagrams/hashmap-structure.svg)

## From key to bucket

```java
static final int hash(Object key) {
    int h;
    return (key == null) ? 0 : (h = key.hashCode()) ^ (h >>> 16);
}
// bucket index
int i = (table.length - 1) & hash;
```

**Why a power-of-two table?** Then `hash % n` equals `hash & (n - 1)`, a single cheap instruction, and resizing becomes elegant, as shown below.

**Why XOR with the upper half?** The mask keeps only the low bits. With 16 buckets, only 4 bits of the hash matter. Keys that differ only in high bits, such as `Float` values of consecutive integers, would all collide. Folding the upper 16 bits into the lower 16 lets them contribute at almost no cost. It need not be a strong hash, because trees handle the worst case.

## put, step by step

```mermaid
flowchart TD
    A["put(k, v)"] --> B["h = spread(k.hashCode())"]
    B --> C{"table null?"}
    C -- yes --> D["allocate, default 16"]
    C -- no --> E{"bucket empty?"}
    D --> E
    E -- yes --> F["place new Node"]
    E -- no --> G{"first node matches?"}
    G -- yes --> U["replace value, return old"]
    G -- no --> H{"bucket is a tree?"}
    H -- yes --> T["insert into red-black tree"]
    H -- no --> L["walk list, compare hash then equals"]
    L -- found --> U
    L -- "not found" --> M["append at tail"]
    M --> N{"list now longer than 8?"}
    N -- "yes, table at least 64" --> O["treeify bucket"]
    N -- "yes, table under 64" --> R["resize instead"]
    F --> S{"size above threshold?"}
    O --> S
    T --> S
    N -- no --> S
    S -- yes --> Z["double the table"]
```

The match test is `node.hash == hash && (node.key == key || key.equals(node.key))`. The stored hash filters out nearly all false candidates before the potentially slow `equals`.

## resize

Capacity doubles when `size > capacity * 0.75`. Doubling adds exactly **one bit** to the mask, so each entry either stays at index `i` or moves to `i + oldCapacity`, depending on that bit:

```java title="SplitBucket.java"
public class SplitBucket {
    public static void main(String[] args) {
        int oldCap = 16;
        for (int hash : new int[] {5, 21, 37, 53}) {
            int before = hash & (oldCap - 1), after = hash & (2 * oldCap - 1);
            System.out.println(hash + ": " + before + " -> " + after + ((hash & oldCap) == 0 ? " stays" : " moves by 16"));
        }
    }
}
```

```text title="Output"
5: 5 -> 5 stays
21: 5 -> 21 moves by 16
37: 5 -> 5 stays
53: 5 -> 21 moves by 16
```

No hash is recomputed and relative order is preserved. Resizing is O(n), done in one go by the unlucky caller, so presize large maps.

**Presizing correctly.** `new HashMap<>(1000)` gives capacity 1024 and threshold 768, so it *will* resize on the way to 1000 entries. Use `HashMap.newHashMap(1000)` (Java 19), which accounts for the load factor.

**Why 0.75?** Under random hashing, bucket sizes follow a Poisson distribution with mean about 0.5 averaged over resizing. The source comments put the probability of a bucket reaching 8 entries at about 6 in 100 million. A higher load factor saves memory and lengthens chains; a lower one wastes cache.

## Treeification (Java 8, JEP 180)

- List to tree when a bucket exceeds **8** nodes **and** the table has at least **64** slots. A smaller table resizes instead, because the likely cause is a lack of buckets.
- Tree back to list during resize or removal when a bucket shrinks to about **6**. The gap between 8 and 6 prevents flapping.
- Trees are ordered by hash, then by `compareTo` when the key class is `Comparable`, then by class name and identity hash.

**Why it was added.** Attackers could send thousands of form parameters whose names share one hash, turning a request into O(n^2) work. Trees cap lookups at O(log n). A `TreeNode` is roughly twice the size of a `Node`, so trees are used only when needed.

## Concurrent use

`HashMap` is not thread-safe, and the failure modes are worth naming:

- **Lost updates**: two threads see an empty bucket and both write it.
- **Wrong size**, because `++size` is not atomic.
- **Missed reads** during a resize, when a reader sees the new, still empty table.
- **Infinite loop** in Java 7 and earlier: resize inserted at the head, reversed the list, and two resizing threads could create a cycle. Java 8 appends at the tail and preserves order, which removes that cycle. The map is still unsafe, and tree rebalancing races can also loop.

## HashSet and LinkedHashMap

`HashSet<E>` is a `HashMap<E, Object>` with one shared dummy value. `add` returns `map.put(e, PRESENT) == null`.

`LinkedHashMap` extends the node with `before` and `after`, threading all entries on a doubly linked list. Iteration is therefore O(size), while a plain `HashMap` iterates over **capacity plus size**. Iterating a map that once held a million entries and now holds ten is slow.

## Engineering scenario: the key that never hit

A cache keyed by a class with a mutable `status` field showed a 2% hit rate and steadily growing memory. `status` was part of `hashCode` and changed after insertion, so entries could be neither found nor evicted by key. In the heap dump, one `HashMap` dominated the heap and contained many *equal* keys. Duplicate equal keys in a map always mean mutation after insertion, or a broken contract.

## Interview questions

??? question "Explain what happens, in detail, when you call map.get(key)."
    Compute the spread hash and mask it to an index. If the bucket is empty, return null. Check the first node by hash, then reference or `equals`. If not matched and the bucket is a tree, do a tree search; otherwise walk the list. Return the value, or null. A null result does not distinguish absence from a null value.

    **Follow-up: what if hashCode is slow?** It runs on every operation, since only entries store it. Cache it in an immutable key, as `String` does.

??? question "Can a HashMap bucket have more than 8 entries without being a tree?"
    Yes. If the table has fewer than 64 slots, exceeding 8 triggers a resize instead of treeification. Keys with identical hashes stay together after each resize, so the chain can grow to 9 and 10 while the table goes 16, 32, 64, after which it treeifies.

??? question "Why not use a prime table size, as Hashtable does?"
    Primes forgive weak hash functions but need a slow integer division and recomputation of every index on resize. `HashMap` trades that for a mask plus a spreading step plus trees. `Hashtable` starts at 11 and grows to 2n + 1 for the older reasoning.

??? question "Two keys have the same hashCode but are not equal. And the reverse?"
    Same hash, not equal: an ordinary collision, both stored in one bucket. Equal with different hashes: contract violation. They may land in different buckets, so the map can hold both and lookups fail unpredictably.

??? question "When does HashMap perform worse than O(1) even with good hashes?"
    During a resize; when iterating with a large empty capacity; and when the map is bigger than the CPU caches, where each `get` costs several cache misses: table slot, node, key, value. Open-addressing primitive maps avoid most of those.

## Exercises

1. Implement a `HashMap` with chaining, power-of-two resize and the split trick. Compare results with the JDK's under random operations.
2. Generate 10,000 strings with the same hash (`"Aa"` and `"BB"` collide, so combine them). Time insertion on JDK 8 or later, with the strings wrapped in a class that is and is not `Comparable`.

## Summary

Spread the hash, mask to a power-of-two index, chain collisions, treeify past 8 when the table has 64 slots, double at 75% load with a one-bit split. Keys must be immutable with honest contracts, and concurrent use needs a different class.
