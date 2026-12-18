---
level: Intermediate
priority: critical
objectives:
  - Recall DSA patterns, templates and complexities quickly
  - Avoid the common Java traps in coding rounds
related: [dsa/index.md, dsa/16-interview-strategy-and-mocks.md]
refs: [cp-algorithms]
---
# DSA in ten minutes

## Signal → pattern

| Signal | Pattern |
|---|---|
| sorted / boundary / min feasible value | binary search (on index or answer) |
| pair sum, in place | two pointers |
| longest/shortest contiguous | sliding window |
| subarray sum = k with negatives | prefix sum + map `{0:1}` |
| next greater, histogram | monotonic stack |
| window max | monotonic deque |
| top k / kth / merge k / median | heap (size k; two heaps) |
| levels, fewest steps | BFS |
| dependencies | topological sort (Kahn) |
| weighted shortest path | Dijkstra (no negatives) |
| connectivity, merging groups | union-find |
| all combinations, n ≤ 20 | backtracking |
| count ways, min/max with overlap | DP |
| intervals | sort by start (merge, rooms) or end (max non-overlap) |
| prefixes | trie |

## Templates

- **Binary search**: `lo=0, hi=n; while (lo<hi) { mid=lo+(hi-lo)/2; if (p(mid)) hi=mid; else lo=mid+1; }`
- **Sliding window**: expand right; `while (!valid) shrink left`; record (longest after, shortest during).
- **Monotonic stack**: `while (!st.isEmpty() && a[st.peek()] < a[i]) answer[st.pop()] = a[i]; st.push(i);`
- **BFS**: mark visited on enqueue; level loop with `q.size()`.
- **Backtracking**: choose → recurse → un-choose; copy the path into results.
- **DP**: state in one sentence → transition → base → order → answer.
- **Union-find**: path compression + union by size.

## Complexities

| | Time |
|---|---|
| sort | `O(n log n)` |
| heap push/pop | `O(log n)` |
| BFS/DFS | `O(V+E)` |
| Dijkstra | `O((V+E) log V)` |
| knapsack | `O(n·W)` |
| LCS / edit distance | `O(n·m)` |
| LIS | `O(n log n)` |
| subsets / permutations | `O(2ⁿ)` / `O(n!)` |

Constraints: n ≤ 20 → 2ⁿ; ≤ 500 → n³; ≤ 5,000 → n²; ≤ 10⁶ → n log n.

## Java traps

`Integer == Integer` outside −128..127 · int overflow (`(long) a * b`) · `lo + (hi - lo) / 2` · `-7 % 2 == -1` (`floorMod`) · `list.remove(int)` vs `remove(Object)` · comparator `a - b` overflow → `Integer.compare` · `ArrayDeque`, not `Stack` · `Arrays.toString(arr)` · `PriorityQueue` iteration is not sorted.

## Rapid-fire questions

??? question "Subarray sum equals k with negatives?"
    Prefix sums with a hash map of counts, starting with {0: 1}.

??? question "Kth largest of a stream?"
    Min-heap of size k; the root is the answer.

??? question "Shortest path, weights 1?"
    BFS.

??? question "0/1 knapsack in one row: which direction?"
    Capacity downwards.

??? question "Max non-overlapping intervals: sort by?"
    End time.

Full course: [Data Structures and Algorithms](../../dsa/index.md).
