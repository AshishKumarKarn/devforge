---
level: Intermediate
priority: critical
summary: How to pass coding interviews, a pattern recognition table from problem signals to techniques, communicating while solving, testing and complexity statements, Java essentials and traps for interviews, a 4-week practice plan, and three timed mock problems with a scoring rubric and a runnable Java traps program.
objectives:
  - Map problem signals to patterns quickly
  - Communicate, code and test within interview time
  - Avoid Java-specific mistakes under pressure
related: [dsa/01-complexity-and-problem-solving.md, quick-revision/dsa/dsa.md, core-java/14-interview-preparation/index.md]
refs: [cses-problemset, api-collections]
---
# Interview strategy and mocks

## Pattern recognition

| If the problem says... | Think |
|---|---|
| sorted array, find a value or boundary | [binary search](04-binary-search.md) |
| minimise the maximum / smallest feasible value | binary search on the answer |
| pair or triplet with a sum, in-place rewrite | [two pointers](03-two-pointers-and-sliding-window.md) |
| longest or shortest contiguous subarray or substring | sliding window |
| subarray sum equals k (negatives allowed), range sums | [prefix sums + hash map](02-arrays-hashing-and-prefix-sums.md) |
| seen before, count, group | hash map or set |
| next greater or smaller, histogram | [monotonic stack](05-stacks-queues-and-monotonic-structures.md) |
| top k, kth, merge k, running median | [heap](08-heaps-and-top-k.md) |
| tree height, paths, validity | [DFS returning values](07-trees-and-binary-search-trees.md) |
| levels, nearest, fewest steps (unweighted) | [BFS](09-graph-traversal-and-topological-sort.md) |
| dependencies, ordering, prerequisites | topological sort |
| weighted shortest path | [Dijkstra](10-shortest-paths-union-find-and-mst.md) |
| groups merging, connectivity, redundant edge | union-find |
| all combinations or arrangements, n ≤ 20 | [backtracking](11-backtracking.md) |
| count ways, min or max cost, overlapping choices | [dynamic programming](12-dynamic-programming-foundations.md) |
| two strings, edits, common subsequence | [2-D DP](13-dynamic-programming-on-strings-and-grids.md) |
| intervals, scheduling, earliest end | [greedy + sort](14-greedy-and-intervals.md) |
| prefixes, autocomplete, many words | [trie](15-tries-bits-and-range-queries.md) |
| pairs cancel, subsets of ≤ 20 items | bits and masks |

## Running the 45 minutes

| Minutes | Do |
|---|---|
| 0–5 | restate, ask about sizes and edge cases, write one example |
| 5–10 | brute force and its complexity; then the better idea and **its** complexity; get agreement |
| 10–30 | code in clean, small functions; narrate decisions, not keystrokes |
| 30–38 | test: trace the example, then edge cases; fix calmly |
| 38–45 | complexity, trade-offs, follow-ups (streaming input, huge data, concurrency) |

Talk while thinking: interviewers grade your reasoning, and they can only help with what they hear. If stuck, say what you have ruled out and why; try a smaller example or a different pattern from the table.

## Java essentials and traps

```java title="JavaTraps.java"
import java.util.*;

public class JavaTraps {
    public static void main(String[] args) {
        Integer a = 127, b = 127, c = 128, d = 128;
        System.out.println("Integer 127 == 127: " + (a == b) + ", 128 == 128: " + (c == d) + ", 128 equals 128: " + c.equals(d));

        int big = 50_000;
        System.out.println("50,000 * 50,000 as int = " + big * big + ", as long = " + (long) big * big);
        System.out.println("Math.abs(Integer.MIN_VALUE) = " + Math.abs(Integer.MIN_VALUE));

        System.out.println("-7 / 2 = " + (-7 / 2) + ", -7 % 2 = " + (-7 % 2) + ", Math.floorMod(-7, 2) = " + Math.floorMod(-7, 2));

        char ch = 'a';
        System.out.println("'a' + 1 = " + (ch + 1) + ", (char) ('a' + 1) = " + (char) (ch + 1) + ", 'c' - 'a' = " + ('c' - 'a'));

        List<Integer> list = new ArrayList<>(List.of(10, 20, 30));
        list.remove(1);                                              // removes INDEX 1
        System.out.println("list.remove(1) on [10,20,30] -> " + list);
        list.remove(Integer.valueOf(10));                            // removes the VALUE 10
        System.out.println("list.remove(Integer.valueOf(10)) -> " + list);

        String s = "abc";
        System.out.println("\"abc\" == new String(\"abc\"): " + (s == new String("abc")) + ", equals: " + s.equals(new String("abc")));

        int[] arr = {3, 1, 2};
        System.out.println("int[] toString: " + (arr.toString().startsWith("[I@") ? "[I@... (identity hash)" : arr.toString()) + ", Arrays.toString: " + Arrays.toString(arr));

        PriorityQueue<Integer> maxHeap = new PriorityQueue<>(Comparator.reverseOrder());
        maxHeap.addAll(List.of(3, 9, 1));
        System.out.println("max-heap poll: " + maxHeap.poll());

        Map<String, Integer> counts = new HashMap<>();
        for (String w : "to be or not to be".split(" ")) counts.merge(w, 1, Integer::sum);
        System.out.println("word counts (sorted) = " + new TreeMap<>(counts));

        Integer[] boxed = {5, 3, 8};
        Arrays.sort(boxed, Collections.reverseOrder());              // comparator sorts need objects, not int[]
        System.out.println("descending sort of Integer[] = " + Arrays.toString(boxed));
    }
}
```

```text title="Output"
Integer 127 == 127: true, 128 == 128: false, 128 equals 128: true
50,000 * 50,000 as int = -1794967296, as long = 2500000000
Math.abs(Integer.MIN_VALUE) = -2147483648
-7 / 2 = -3, -7 % 2 = -1, Math.floorMod(-7, 2) = 1
'a' + 1 = 98, (char) ('a' + 1) = b, 'c' - 'a' = 2
list.remove(1) on [10,20,30] -> [10, 30]
list.remove(Integer.valueOf(10)) -> [30]
"abc" == new String("abc"): false, equals: true
int[] toString: [I@... (identity hash), Arrays.toString: [3, 1, 2]
max-heap poll: 9
word counts (sorted) = {be=2, not=1, or=1, to=2}
descending sort of Integer[] = [8, 5, 3]
```

Remember also: `ArrayDeque` for stacks and queues; `Arrays.sort(int[])` is a dual-pivot quicksort (not stable, worst case rare), `Arrays.sort(Object[])` and `List.sort` are a stable TimSort; `StringBuilder` for building strings; `Map.getOrDefault`, `merge` and `computeIfAbsent` keep counting and grouping to one line.

## Contest technique (when speed of input matters)

For online judges with large input, `Scanner` is slow: read with `BufferedReader` and `StringTokenizer` (or `StreamTokenizer`), and write with a `StringBuilder` or `PrintWriter`, flushing once. Avoid recursion depth beyond about 10⁴ frames on default stacks; convert to iteration or run in a `Thread` with a larger stack.

## A 4-week practice plan

| Week | Focus | Daily |
|---|---|---|
| 1 | arrays, hashing, two pointers, sliding window, binary search | 3 problems, one timed |
| 2 | stacks, linked lists, trees, heaps | 3 problems, one explained aloud |
| 3 | graphs, union-find, backtracking | 2 problems + one review of an old mistake |
| 4 | DP, greedy, intervals, mixed mocks | 1 full 45-minute mock + review |

Keep a **mistake log**: the problem, the pattern you missed, and the signal you should have seen. Re-solve logged problems after a week without looking.

## Mocks

Solve each in 45 minutes, speaking aloud, then compare with the hints.

??? question "Mock 1: Given a list of transactions (account, timestamp, amount) and a window W, return accounts whose total amount in any window of W seconds exceeds a limit."
    Group by account (hash map), sort each account's transactions by time, slide a window with two pointers keeping a running sum. O(n log n) for sorting. Follow-ups: streaming input (per-account deque), out-of-order events, memory bounds.

??? question "Mock 2: A build system has modules with dependencies and build times. Compute the minimum total time if independent modules build in parallel, or report a cycle."
    Topological order with Kahn's algorithm; the finish time of each module is its build time plus the maximum finish time of its dependencies (longest path in a DAG). Cycle if not all modules are processed. O(V + E).

??? question "Mock 3: Given words and a board of letters, return all words that can be formed by adjacent cells without reusing a cell."
    Build a trie of the words; DFS from every cell following trie children, marking cells on the path; record words at terminal nodes and remove found words to prune. Much faster than searching each word separately.

| Area | 1: weak | 4: strong |
|---|---|---|
| Problem solving | jumps to code; wrong pattern | brute force, then the right pattern with justification |
| Code | messy, off-by-one bugs | clean, small functions, correct first or nearly |
| Testing | none | traces example and edge cases, finds own bugs |
| Communication | silent | explains trade-offs, takes hints well |
| Complexity | wrong or missing | precise time and space, including recursion |

## Summary

Map signals to patterns with the table, run the interview in phases (clarify, plan, code, test, analyse), and talk throughout. Know Java's traps: boxing equality, overflow, negative modulo, `remove(int)` versus `remove(Object)`, subtraction comparators. Practise with a plan and a mistake log, and finish with timed mocks.
