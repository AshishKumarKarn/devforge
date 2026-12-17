---
level: Senior
priority: critical
objectives:
  - Explain red-black tree guarantees and TreeMap navigation
  - Explain binary heap layout, sift operations and heapify cost
  - Write correct comparators and recognise contract violations
prereqs: [core-java/07-collections/index.md]
related: [core-java/07-collections/hashmap.md, core-java/03-oop/object-contracts.md]
refs: [api-treemap, api-priorityqueue, api-comparator]
---
# TreeMap, PriorityQueue and ordering

## TreeMap: why a red-black tree

Hashing answers "is this key here?" but not "what is the nearest key below 42?". A binary search tree answers both, if it stays balanced. A red-black tree keeps itself *approximately* balanced with cheap local repairs:

1. Nodes are red or black; the root is black.
2. A red node has no red child.
3. Every path from a node down to null has the same number of black nodes.

Together these mean the longest path is at most twice the shortest, so height is at most 2 log2(n + 1). An AVL tree is more strictly balanced and slightly faster to search, but rotates more on updates. Red-black needs at most two rotations per insert and three per delete.

```java title="Navigation.java"
import java.util.*;

public class Navigation {
    public static void main(String[] args) {
        NavigableMap<Integer, String> tax = new TreeMap<>(Map.of(0, "0%", 10_000, "10%", 50_000, "20%", 100_000, "30%"));
        System.out.println(tax.floorEntry(72_000));
        System.out.println(tax.higherKey(50_000) + " " + tax.ceilingKey(50_000));
        System.out.println(tax.subMap(10_000, true, 100_000, false));
        System.out.println(tax.descendingMap().firstEntry().getValue());
    }
}
```

```text title="Output"
50000=20%
100000 50000
{10000=10%, 50000=20%}
30%
```

`floorEntry` is the idiomatic answer for tariff bands, effective-dated prices and consistent-hash rings. `subMap`, `headMap` and `tailMap` are live views, so `map.headMap(cutoff).clear()` expires old entries in a time index.

## PriorityQueue: a binary heap in an array

The heap has one rule: a parent is not greater than its children. Node `k` has children at `2k + 1` and `2k + 2` and its parent at `(k - 1) / 2`, so no pointers are needed.

```mermaid
flowchart TB
    A["0: value 2"] --> B["1: value 5"]
    A --> C["2: value 3"]
    B --> D["3: value 9"]
    B --> E["4: value 6"]
    C --> F["5: value 8"]
```

- `offer`: put at the end, **sift up**. O(log n), O(1) on average for random input.
- `poll`: take the root, move the last element to the top, **sift down**. O(log n).
- `remove(Object)` and `contains`: linear search first.
- Building from a collection (heapify) is **O(n)**, not O(n log n): half the nodes are leaves and do nothing, a quarter sink at most one level, and that series converges.

!!! warning "Iteration is not sorted"
    `for (T t : queue)`, `toString` and `stream()` show array order. Only repeated `poll()` yields sorted output. Also, changing the priority of an element inside the heap silently breaks it: remove it, change it, and insert it again, or insert a new version and skip stale ones when polled, as Dijkstra implementations do.

### Top K

```java title="TopK.java"
import java.util.*;

public class TopK {
    static List<Integer> topK(Iterable<Integer> stream, int k) {
        var heap = new PriorityQueue<Integer>(k);          // min-heap of the best k so far
        for (int x : stream) {
            if (heap.size() < k) heap.offer(x);
            else if (x > heap.peek()) { heap.poll(); heap.offer(x); }
        }
        return heap.stream().sorted(Comparator.reverseOrder()).toList();
    }
    public static void main(String[] args) {
        System.out.println(topK(List.of(5, 1, 9, 3, 14, 7, 2), 3));
    }
}
```

```text title="Output"
[14, 9, 7]
```

O(n log k) time and O(k) memory, which works on streams that do not fit in memory. Note the inversion: a **min**-heap finds the **largest** k, because its root is the weakest candidate to replace.

## Comparable and Comparator

`Comparable` is the single *natural* order, defined by the class. `Comparator` is any other order, defined outside.

```java
Comparator<Employee> order = Comparator
    .comparing(Employee::department)
    .thenComparing(Employee::salary, Comparator.reverseOrder())
    .thenComparing(Employee::id);                         // unique tie-breaker
```

The contract: `sgn(compare(a,b)) == -sgn(compare(b,a))`, transitivity, and consistent treatment of ties.

- `(a, b) -> a.score - b.score` overflows for large differences.
- `(a, b) -> a > b ? 1 : -1` never returns 0. TimSort may throw `IllegalArgumentException: Comparison method violates its general contract!`, but only for some inputs of 32 or more elements, so it hides in tests and appears in production.
- In a `TreeSet`, elements that compare as 0 are **the same element**. Sorting employees by salary in a `TreeSet` drops colleagues with equal pay. Always add a unique tie-breaker.

`List.sort` on objects is TimSort: stable, O(n log n) worst case, close to O(n) on partly sorted data. Primitive arrays use a dual-pivot quicksort variant, where stability has no meaning.

## Interview questions

??? question "Why does HashMap use red-black trees in buckets and not AVL trees?"
    Buckets change often, and red-black trees bound rotations per update while keeping lookups logarithmic. For trees of a dozen nodes, the height difference is irrelevant.

??? question "Find the running median of a stream."
    Keep a max-heap for the lower half and a min-heap for the upper half, with sizes differing by at most one. Insert into the proper heap and move one root if unbalanced. The median is one root or the mean of both. O(log n) insert, O(1) query.

    **Follow-up: for a sliding window?** Removing from a heap is O(n). Use two `TreeMap` counters, or lazy deletion with counts.

??? question "Can a TreeMap contain a key for which containsKey returns false?"
    Yes, if a key was mutated or the comparator is inconsistent. The search turns left where the key sits to the right.

## Exercises

1. Build an event calendar with `TreeMap` that rejects overlapping bookings in O(log n).
2. Write a comparator that violates transitivity and find an input for which TimSort reports it.

## Summary

Use `TreeMap` for order queries with height bounded by 2 log n, and `PriorityQueue` for the next-best element. Comparators must be overflow-free, return 0 for ties and end in a unique tie-breaker when used in sorted sets.
