---
level: Intermediate
priority: critical
summary: Heaps and priority queues in interviews, how a binary heap works, Java's PriorityQueue and comparators, top-k with a bounded min-heap, kth largest, merging k sorted lists, running median with two heaps, and k closest points, with runnable solutions.
objectives:
  - Use a size-k heap for top-k and kth problems
  - Merge k sorted sources with a heap
  - Maintain a running median with two heaps
related: [core-java/07-collections/sorted-and-heaps.md, dsa/14-greedy-and-intervals.md, dsa/10-shortest-paths-union-find-and-mst.md]
refs: [api-priorityqueue, algs4]
---
# Heaps and top-k

## How a binary heap works

A binary heap is a complete binary tree stored in an array, where each parent is ≤ its children (min-heap). For index `i`, children are at `2i+1` and `2i+2`, the parent at `(i−1)/2`.

| Operation | Cost | How |
|---|---|---|
| peek min | `O(1)` | element 0 |
| push | `O(log n)` | append, sift up |
| pop min | `O(log n)` | move last to root, sift down |
| build from n items | `O(n)` | sift down from the middle |
| remove arbitrary / contains | `O(n)` | linear search |

Java's `PriorityQueue` is a **min-heap** by default. For a max-heap use `new PriorityQueue<>(Comparator.reverseOrder())`. Never write comparators as `(a, b) -> b - a`: subtraction overflows for large values. Use `Integer.compare(b, a)` or `Comparator.comparingInt(...)`.

## Signals

| Signal | Pattern |
|---|---|
| "top k", "k largest / most frequent" | **min-heap of size k** (evict the smallest) |
| "kth largest" | min-heap of size k; the root is the answer |
| merge k sorted lists / streams | heap of the current head of each |
| "median of a stream" | **two heaps**: max-heap for the lower half, min-heap for the upper |
| repeatedly take the best next option | heap (also Dijkstra, scheduling) |

A size-k heap makes top-k `O(n log k)` instead of `O(n log n)` for sorting, and works on **streams** you cannot store.

```java title="Heaps.java"
import java.util.*;

public class Heaps {
    static List<Integer> topKFrequent(int[] nums, int k) {
        Map<Integer, Integer> freq = new HashMap<>();
        for (int n : nums) freq.merge(n, 1, Integer::sum);
        PriorityQueue<Map.Entry<Integer, Integer>> heap = new PriorityQueue<>(Map.Entry.comparingByValue());  // min by count
        for (Map.Entry<Integer, Integer> e : freq.entrySet()) {
            heap.offer(e);
            if (heap.size() > k) heap.poll();                       // evict the least frequent
        }
        List<Integer> out = new ArrayList<>();
        while (!heap.isEmpty()) out.add(heap.poll().getKey());
        Collections.reverse(out);                                    // most frequent first
        return out;
    }

    static int kthLargest(int[] nums, int k) {
        PriorityQueue<Integer> heap = new PriorityQueue<>();
        for (int n : nums) { heap.offer(n); if (heap.size() > k) heap.poll(); }
        return heap.peek();
    }

    static List<Integer> mergeKSorted(int[][] lists) {
        PriorityQueue<int[]> heap = new PriorityQueue<>(Comparator.comparingInt((int[] e) -> lists[e[0]][e[1]]));  // {list, index}
        for (int i = 0; i < lists.length; i++) if (lists[i].length > 0) heap.offer(new int[]{i, 0});
        List<Integer> out = new ArrayList<>();
        while (!heap.isEmpty()) {
            int[] e = heap.poll();
            out.add(lists[e[0]][e[1]]);
            if (e[1] + 1 < lists[e[0]].length) heap.offer(new int[]{e[0], e[1] + 1});
        }
        return out;
    }

    static final class MedianFinder {
        private final PriorityQueue<Integer> low = new PriorityQueue<>(Comparator.reverseOrder());   // max-heap
        private final PriorityQueue<Integer> high = new PriorityQueue<>();                          // min-heap
        void add(int x) {
            low.offer(x);
            high.offer(low.poll());                                  // move the largest of low to high
            if (high.size() > low.size()) low.offer(high.poll());   // keep low the same size or one bigger
        }
        double median() { return low.size() > high.size() ? low.peek() : (low.peek() + high.peek()) / 2.0; }
    }

    static List<String> kClosest(int[][] points, int k) {
        PriorityQueue<int[]> heap = new PriorityQueue<>(Comparator.comparingInt((int[] p) -> -(p[0] * p[0] + p[1] * p[1])));  // max-heap by distance
        for (int[] p : points) { heap.offer(p); if (heap.size() > k) heap.poll(); }
        List<int[]> result = new ArrayList<>(heap);
        result.sort(Comparator.comparingInt(p -> p[0] * p[0] + p[1] * p[1]));
        return result.stream().map(Arrays::toString).toList();
    }

    public static void main(String[] args) {
        System.out.println("topKFrequent([1,1,1,2,2,3], 2) = " + topKFrequent(new int[]{1, 1, 1, 2, 2, 3}, 2));
        System.out.println("kthLargest([3,2,1,5,6,4], 2)   = " + kthLargest(new int[]{3, 2, 1, 5, 6, 4}, 2));
        System.out.println("mergeKSorted([1,4,5],[1,3,4],[2,6]) = " + mergeKSorted(new int[][]{{1, 4, 5}, {1, 3, 4}, {2, 6}}));
        MedianFinder mf = new MedianFinder();
        StringBuilder sb = new StringBuilder("running median of 5, 15, 1, 3:");
        for (int x : new int[]{5, 15, 1, 3}) { mf.add(x); sb.append(' ').append(mf.median()); }
        System.out.println(sb);
        System.out.println("kClosest([1,3],[-2,2],[5,8],[0,1]; k=2) = " + kClosest(new int[][]{{1, 3}, {-2, 2}, {5, 8}, {0, 1}}, 2));
        int a = Integer.MIN_VALUE, b = 1;
        System.out.println("comparator (a, b) -> a - b with MIN_VALUE and 1 says a " + ((a - b) > 0 ? ">" : "<") + " b; Integer.compare says a " + (Integer.compare(a, b) > 0 ? ">" : "<") + " b");
    }
}
```

```text title="Output"
topKFrequent([1,1,1,2,2,3], 2) = [1, 2]
kthLargest([3,2,1,5,6,4], 2)   = 5
mergeKSorted([1,4,5],[1,3,4],[2,6]) = [1, 1, 2, 3, 4, 4, 5, 6]
running median of 5, 15, 1, 3: 5.0 10.0 5.0 4.0
kClosest([1,3],[-2,2],[5,8],[0,1]; k=2) = [[0, 1], [-2, 2]]
comparator (a, b) -> a - b with MIN_VALUE and 1 says a > b; Integer.compare says a < b
```

The last line is the comparator bug: `Integer.MIN_VALUE - 1` overflows to a large positive number, so subtraction-based comparison gets the order wrong.

## Complexity

| Problem | Time | Space |
|---|---|---|
| Top-k frequent | `O(n log k)` | `O(n)` for counts |
| Kth largest | `O(n log k)` | `O(k)` |
| Merge k sorted (N items total) | `O(N log k)` | `O(k)` |
| Running median | `O(log n)` per add, `O(1)` median | `O(n)` |

Quickselect finds the kth largest in average `O(n)`, worst `O(n²)`; mention it as an alternative.

## Common mistakes

- Using a max-heap of all n items for top-k (`O(n log n)`, all memory).
- Subtraction comparators.
- Assuming `PriorityQueue` iteration is sorted (only `poll` order is).
- Forgetting to rebalance the two heaps.

## Interview questions

??? question "Why a min-heap for the k largest elements?"
    The heap keeps the k largest seen so far; its root is the smallest of them, which is exactly the one to evict when a larger element arrives. Cost O(n log k).

??? question "How do you maintain a running median?"
    A max-heap for the lower half and a min-heap for the upper half, balanced to equal sizes or one extra in the lower; the median is the lower root or the average of both roots.

## Exercises

1. Find the k pairs with the smallest sums from two sorted arrays.
2. Reorganise a string so no two adjacent characters are equal (greedy with a max-heap of counts).

## Summary

Heaps give `O(log n)` insert and remove-min. Use a size-k heap for top-k and kth problems, a heap of list heads to merge k sorted sources, and two balanced heaps for running medians. In Java, `PriorityQueue` is a min-heap; build comparators with `Integer.compare` or `Comparator` helpers, never subtraction.
