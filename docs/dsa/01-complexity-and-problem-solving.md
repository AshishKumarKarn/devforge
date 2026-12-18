---
level: Intermediate
priority: critical
summary: Big-O, Omega and Theta, analysing loops and recursion, the master theorem, amortised analysis, space complexity, which complexity fits an input size, and a repeatable method for solving problems in interviews, with a runnable operation counter.
objectives:
  - State and justify the time and space complexity of a solution
  - Pick a target complexity from the input constraints
  - Follow a repeatable method from problem statement to tested code
related: [dsa/16-interview-strategy-and-mocks.md, core-java/07-collections/arraylist-linkedlist.md]
refs: [algs4, master-theorem]
---
# Complexity and problem solving

## Big-O in one page

Big-O describes how cost **grows** with input size `n`, ignoring constants and lower-order terms: `3n² + 10n + 7` is `O(n²)`. Strictly, `O` is an upper bound, `Ω` a lower bound and `Θ` a tight bound; in interviews "Big-O" usually means the tight worst case.

| Complexity | Name | Typical source |
|---|---|---|
| `O(1)` | constant | array index, hash lookup (average) |
| `O(log n)` | logarithmic | binary search, balanced tree operation, heap push |
| `O(n)` | linear | one pass |
| `O(n log n)` | linearithmic | sorting, n heap operations |
| `O(n²)` | quadratic | all pairs, nested loops |
| `O(2ⁿ)` | exponential | all subsets |
| `O(n!)` | factorial | all permutations |

Rules: sequential steps **add** (keep the largest); nested loops **multiply**; a loop that halves its range is `log n`; recursion costs (number of calls) × (work per call).

## Recursion and the master theorem

Divide-and-conquer recurrences `T(n) = a·T(n/b) + O(nᵈ)`:

| Case | Result | Example |
|---|---|---|
| `d > log_b a` | `O(nᵈ)` | `T(n) = 2T(n/2) + O(n²)` → `O(n²)` |
| `d = log_b a` | `O(nᵈ log n)` | merge sort `2T(n/2) + O(n)` → `O(n log n)`; binary search `T(n/2) + O(1)` → `O(log n)` |
| `d < log_b a` | `O(n^(log_b a))` | `T(n) = 4T(n/2) + O(n)` → `O(n²)` |

Recursion without memoisation that branches twice per level, like naive Fibonacci, is `O(2ⁿ)`.

## Amortised analysis

An operation can be expensive occasionally but cheap on average. `ArrayList.add` copies the whole array when it is full, but because capacity **grows by a factor** (1.5× in OpenJDK), the total copying over `n` appends is `O(n)`: **amortised `O(1)`** per append. Growing by a constant amount instead would make it `O(n)` per append.

## Space complexity

Count extra memory: auxiliary arrays and maps, and the **recursion stack** (depth `d` costs `O(d)`). A recursive DFS on a path-shaped tree of a million nodes uses a million stack frames and may throw `StackOverflowError`: use an explicit stack.

## A runnable operation counter

```java title="Complexity.java"
public class Complexity {
    static long ops;

    static int linearSearch(int[] a, int target) {
        for (int i = 0; i < a.length; i++) { ops++; if (a[i] == target) return i; }
        return -1;
    }

    static int binarySearch(int[] a, int target) {
        int lo = 0, hi = a.length - 1;
        while (lo <= hi) {
            ops++;
            int mid = lo + (hi - lo) / 2;
            if (a[mid] == target) return mid;
            if (a[mid] < target) lo = mid + 1; else hi = mid - 1;
        }
        return -1;
    }

    static void mergeSort(int[] a, int[] tmp, int lo, int hi) {
        if (hi - lo < 2) return;
        int mid = (lo + hi) >>> 1;
        mergeSort(a, tmp, lo, mid);
        mergeSort(a, tmp, mid, hi);
        int i = lo, j = mid, k = lo;
        while (i < mid && j < hi) { ops++; tmp[k++] = a[i] <= a[j] ? a[i++] : a[j++]; }
        while (i < mid) tmp[k++] = a[i++];
        while (j < hi) tmp[k++] = a[j++];
        System.arraycopy(tmp, lo, a, lo, hi - lo);
    }

    static long copiesWhenAppending(int n, boolean multiplicative) {
        long copies = 0; int capacity = 10;
        for (int size = 0; size < n; size++) {
            if (size == capacity) { copies += size; capacity = multiplicative ? capacity + (capacity >> 1) : capacity + 10; }
        }
        return copies;
    }

    public static void main(String[] args) {
        for (int n : new int[]{1_000, 1_000_000}) {
            int[] a = new int[n];
            for (int i = 0; i < n; i++) a[i] = i;
            ops = 0; linearSearch(a, n - 1); long lin = ops;
            ops = 0; binarySearch(a, n - 1); long bin = ops;
            System.out.printf("n=%,d: linear search %,d steps, binary search %d steps%n", n, lin, bin);
        }
        long pairs = 0;
        for (int i = 0; i < 1_000; i++) for (int j = i + 1; j < 1_000; j++) pairs++;
        System.out.printf("all pairs of 1,000 items: %,d = n(n-1)/2%n", pairs);

        int n = 1 << 16;
        int[] desc = new int[n];
        for (int i = 0; i < n; i++) desc[i] = n - i;
        ops = 0; mergeSort(desc, new int[n], 0, n);
        System.out.printf("merge sort of %,d items: %,d comparisons; n log2 n = %,d%n", n, ops, (long) n * 16);

        int m = 1_000_000;
        System.out.printf("appending %,d items, growth x1.5: %,d copies (%.2f per append)%n", m, copiesWhenAppending(m, true), copiesWhenAppending(m, true) / (double) m);
        System.out.printf("appending %,d items, growth +10:  %,d copies (%,.0f per append)%n", m, copiesWhenAppending(m, false), copiesWhenAppending(m, false) / (double) m);
    }
}
```

```text title="Output"
n=1,000: linear search 1,000 steps, binary search 10 steps
n=1,000,000: linear search 1,000,000 steps, binary search 20 steps
all pairs of 1,000 items: 499,500 = n(n-1)/2
merge sort of 65,536 items: 524,288 comparisons; n log2 n = 1,048,576
appending 1,000,000 items, growth x1.5: 2,430,972 copies (2.43 per append)
appending 1,000,000 items, growth +10:  49,999,500,000 copies (50,000 per append)
```

## Pick the target from the constraints

A rough budget is about 10⁸ simple operations per second. Constraints tell you what the interviewer expects:

| Input size `n` | Feasible | Hints at |
|---|---|---|
| ≤ 10 | `O(n!)` | permutations, brute force |
| ≤ 20 | `O(2ⁿ)` | subsets, bitmask DP |
| ≤ 500 | `O(n³)` | triple loops, interval DP |
| ≤ 5,000 | `O(n²)` | DP on pairs |
| ≤ 10⁶ | `O(n log n)` or `O(n)` | sorting, heaps, two pointers, hashing |
| ≥ 10⁹ (a value, not a length) | `O(log n)` or `O(1)` | binary search on the answer, maths |

## A repeatable method

1. **Understand**: restate the problem; ask about input sizes, ranges, duplicates, negatives, empty input, sorted or not, and what to return when there is no answer.
2. **Examples**: work one normal and one edge case by hand.
3. **Brute force**: state it and its complexity in one sentence. It proves you understood and gives a baseline.
4. **Optimise**: find the repeated work. Ask: can sorting, hashing, two pointers, a heap, or remembering results remove it? Match the constraints table.
5. **Plan, then code**: say the approach and complexity **before** typing; write clean code with good names.
6. **Test**: trace your examples through the code, then edge cases (empty, one element, duplicates, extremes, overflow).
7. **Analyse**: final time and space, and trade-offs.

## Common mistakes

- Coding before agreeing on the approach.
- Forgetting the recursion stack in space complexity.
- Calling `O(1)` amortised operations "always constant".
- Ignoring hidden costs: `String` concatenation in a loop (`O(n²)`), `list.remove(0)` on an `ArrayList` (`O(n)`), `contains` on a list (`O(n)`).
- Integer overflow in sums and in `(lo + hi) / 2`.

## Interview questions

??? question "What is the complexity of building a string by concatenation in a loop?"
    `O(n²)` total characters copied, because each `+=` creates a new string. Use `StringBuilder` for `O(n)`.

??? question "Why is ArrayList.add amortised O(1)?"
    Capacity grows by a constant factor, so each element is copied a constant number of times on average across all resizes; total copying over n appends is O(n).

??? question "What does the master theorem give for T(n) = 2T(n/2) + O(n)?"
    `O(n log n)`, the merge sort case where the work is equal at every level.

## Exercises

1. What is the complexity of `for (i = 1; i < n; i *= 2) for (j = 0; j < i; j++)`? (Hint: sum the inner loop.)
2. In `Complexity.java`, why does merge sort of a descending array use fewer comparisons than `n log₂ n`?

## Summary

Complexity measures growth: add sequential costs, multiply nested ones, use the master theorem for divide and conquer, and count the recursion stack as space. Amortised costs average expensive operations over many cheap ones. Read the constraints to choose a target complexity, and follow a fixed method: understand, examples, brute force, optimise, plan, code, test, analyse.
