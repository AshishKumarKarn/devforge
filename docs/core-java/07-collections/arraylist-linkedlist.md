---
level: Intermediate
priority: critical
objectives:
  - Derive amortized O(1) append from the growth factor
  - Explain removal, subList and toArray pitfalls
  - Say precisely when LinkedList would win, and why it rarely does
prereqs: [core-java/07-collections/index.md]
related: [core-java/07-collections/iteration-and-concurrent.md, core-java/02-fundamentals/control-arrays-methods.md]
refs: [api-arraylist, api-linkedlist, api-arraydeque, arraylist-src]
---
# ArrayList, LinkedList and ArrayDeque

## ArrayList internals

```java
transient Object[] elementData;   // capacity = elementData.length
private int size;                 // elements in use
protected transient int modCount; // structural changes, for fail-fast iteration
```

- `new ArrayList<>()` allocates **no** array until the first add, then capacity 10.
- When full it grows to `old + old / 2` (1.5 times) and copies with `Arrays.copyOf`.
- It never shrinks by itself. `clear()` nulls the slots but keeps the array. `trimToSize()` releases it.

```mermaid
flowchart LR
    A["add(e)"] --> B{"size == capacity?"}
    B -- no --> C["elementData at size = e, size++"]
    B -- yes --> D["allocate 1.5x, copy all"] --> C
```

**Why amortized O(1)?** With growth factor g, the copies before reaching n sum to a geometric series, about n / (g - 1), which for 1.5 is 2n. So n appends cost O(n) in total. If the list grew by a fixed 10 instead, the series would be arithmetic and n appends would cost O(n^2).

**Why 1.5 and not 2?** It wastes less memory, and freed blocks can eventually be reused for a later array. The cost is more copies. Presize with `new ArrayList<>(n)` when the size is known; a single `addAll` also grows only once.

### Removal

`remove(i)` shifts everything to the right of `i` with `System.arraycopy`. One removal is fast. Removing many, one by one, is O(n^2). `removeIf` makes one compacting pass: O(n).

```java title="RemovePitfalls.java"
import java.util.*;

public class RemovePitfalls {
    public static void main(String[] args) {
        List<String> list = new ArrayList<>(List.of("a", "b", "b", "c"));
        for (int i = 0; i < list.size(); i++) if (list.get(i).equals("b")) list.remove(i);
        System.out.println(list);                     // skipped one

        List<String> two = new ArrayList<>(List.of("x", "y"));
        for (String s : two) if (s.equals("x")) two.remove(s);
        System.out.println(two);                      // no exception, by accident

        List<Integer> nums = new ArrayList<>(List.of(5, 6, 7, 8));
        nums.removeIf(n -> n % 2 == 0);
        System.out.println(nums);

        List<Integer> base = new ArrayList<>(List.of(1, 2, 3, 4));
        List<Integer> view = base.subList(1, 3);
        view.set(0, 99);
        base.add(5);
        try { System.out.println(view.size()); }
        catch (ConcurrentModificationException e) { System.out.println("view is invalid: " + base); }
    }
}
```

```text title="Output"
[a, b, c]
[y]
[5, 7]
view is invalid: [1, 99, 3, 4, 5]
```

The second case is the classic trap. After removing `x`, size is 1 and the cursor is 1, so `hasNext()` returns false and the loop ends before the check in `next()` can throw. Code that "works" this way fails with a third element.

`subList` is a **view**: writes pass through, and it keeps the whole parent reachable. To keep a small slice of a large list, copy it.

## LinkedList internals

Each element lives in a `Node` with `item`, `next` and `prev`: 24 bytes plus the reference to it, against one 4-byte slot in an `ArrayList`. `get(i)` walks from the nearer end. Iterating with `get(i)` in a loop is O(n^2).

**"Insertion in the middle is O(1)" is half true.** Linking is O(1), but *reaching* the position is O(n) with a cache miss per step. `ArrayList` also needs O(n), but as one `memmove` over contiguous memory, which is dramatically faster per element. `LinkedList` wins only when you already hold a `ListIterator` at the position and insert or remove repeatedly there in a long list.

## ArrayDeque internals

A circular array with `head` and `tail` indices that wrap around. Adding at either end is O(1) with no shifting and no node. It rejects null, because `poll()` uses null to mean empty.

```mermaid
flowchart LR
    subgraph arr["capacity 8"]
        direction LR
        s0["0: E"] --- s1["1: F"] --- s2["2: free"] --- s3["3: free"] --- s4["4: A, head"] --- s5["5: B"] --- s6["6: C"] --- s7["7: D"]
    end
```

## Engineering scenario: the 4 GB list that held 40 MB

A batch job loaded 100 million IDs into one reused `ArrayList`, called `clear()`, and processed small batches for the rest of the day. Heap use stayed high: `clear` keeps capacity. A heap dump showed one `Object[]` of 100 million null slots. Create a new list per batch instead of reusing one, or trim after the peak.

## Common mistakes

- `list.remove(i)` on `List<Integer>` removing by index where you meant by value.
- Using `contains` on a list inside a loop. Build a `HashSet` first.
- Presizing `new ArrayList<>(n)` and then calling `set(i, x)`. Capacity is not size, so this throws.

## Interview questions

??? question "Estimate how many copies happen when adding one million elements to a default ArrayList."
    Growth 10 × 1.5^k reaches 10^6 at k of about 28.4, so 29 resizes, copying on the order of 2 to 3 million references altogether. Peak memory during the last resize is about 2.5 times the old array, because both exist at once. That spike matters for very large lists.

??? question "Is ArrayList.add thread-safe if I only ever append?"
    No. `elementData[size++] = e` is several steps. Two threads can write the same slot (lost element), leave a null gap, or go out of bounds when one sees a stale array. Synchronize, confine the list to a thread, or collect per thread and merge.

??? question "toArray(new String[0]) or toArray(new String[list.size()])?"
    The empty array. HotSpot skips zeroing for the array it allocates and fills itself, and for concurrent lists it avoids the race between `size()` and the copy.

## Exercises

1. Implement a minimal `ArrayList` with growth, `removeIf` in one pass and a fail-fast iterator.
2. Benchmark middle insertion for 10,000 elements in both lists with JMH, and explain the result.

## Summary

`ArrayList` is a growing array with geometric growth. `LinkedList` pays a cache miss per step and wins almost nowhere. `ArrayDeque` is the right stack and queue. Views share storage, and removing while iterating needs `removeIf` or the iterator.
