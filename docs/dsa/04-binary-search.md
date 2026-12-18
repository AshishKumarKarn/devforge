---
level: Intermediate
priority: critical
summary: Binary search beyond finding a value, an invariant-based template for lower and upper bounds, searching rotated arrays, and binary search on the answer for minimising or maximising a feasible value, with runnable solutions and overflow-safe midpoints.
objectives:
  - Write bug-free binary search using a clear invariant
  - Find first and last positions and insertion points
  - Recognise "binary search on the answer" problems
related: [dsa/01-complexity-and-problem-solving.md, dsa/03-two-pointers-and-sliding-window.md]
refs: [cp-algorithms, api-arrays]
---
# Binary search

## Signals

| Signal | Pattern |
|---|---|
| sorted array, find a value or insertion point | classic binary search / lower bound |
| "first / last position", "count occurrences" | lower and upper bound |
| sorted but rotated | binary search, deciding which half is sorted |
| "minimum capacity / speed / time such that it is possible" | **binary search on the answer** |
| answer range is huge (10⁹) and a check is cheap | binary search on the answer |

## One template: the first index where a condition becomes true

Most off-by-one bugs disappear if you search for **the first index where a monotonic predicate is true** (false, false, ..., true, true), with a half-open range:

```java
int lo = 0, hi = n;                 // answer is in [lo, hi]; hi = n means "none"
while (lo < hi) {
    int mid = lo + (hi - lo) / 2;   // never (lo + hi) / 2: it can overflow
    if (predicate(mid)) hi = mid;   // mid could be the answer
    else lo = mid + 1;              // answer is to the right
}
return lo;
```

- **lower bound** (first index with `a[i] >= x`): predicate `a[mid] >= x`.
- **upper bound** (first index with `a[i] > x`): predicate `a[mid] > x`.
- count of `x` = upper − lower.

## Rotated sorted array

At each step, at least one half of `[lo, hi]` is sorted. Check whether the target lies within the sorted half's range; if so search there, otherwise search the other half.

## Binary search on the answer

When the question is "the smallest value `v` such that `feasible(v)`", and feasibility is monotonic (if speed 5 works, speed 6 works), binary search over **values**, not indexes. Cost: `O(log(range) × cost of feasible)`.

```java title="BinarySearch.java"
import java.util.*;

public class BinarySearch {
    static int lowerBound(int[] a, int x) {
        int lo = 0, hi = a.length;
        while (lo < hi) { int mid = lo + (hi - lo) / 2; if (a[mid] >= x) hi = mid; else lo = mid + 1; }
        return lo;
    }

    static int upperBound(int[] a, int x) {
        int lo = 0, hi = a.length;
        while (lo < hi) { int mid = lo + (hi - lo) / 2; if (a[mid] > x) hi = mid; else lo = mid + 1; }
        return lo;
    }

    static int searchRotated(int[] a, int target) {
        int lo = 0, hi = a.length - 1;
        while (lo <= hi) {
            int mid = lo + (hi - lo) / 2;
            if (a[mid] == target) return mid;
            if (a[lo] <= a[mid]) {                                       // left half sorted
                if (a[lo] <= target && target < a[mid]) hi = mid - 1; else lo = mid + 1;
            } else {                                                     // right half sorted
                if (a[mid] < target && target <= a[hi]) lo = mid + 1; else hi = mid - 1;
            }
        }
        return -1;
    }

    /** Smallest eating speed to finish all piles within h hours (one pile per hour at most). */
    static int minEatingSpeed(int[] piles, int h) {
        int lo = 1, hi = Arrays.stream(piles).max().orElse(1);
        while (lo < hi) {
            int speed = lo + (hi - lo) / 2;
            long hours = 0;
            for (int p : piles) hours += (p + speed - 1) / speed;      // ceiling division
            if (hours <= h) hi = speed; else lo = speed + 1;
        }
        return lo;
    }

    /** Smallest ship capacity to ship packages in order within the given days. */
    static int shipWithinDays(int[] weights, int days) {
        int lo = Arrays.stream(weights).max().orElse(0), hi = Arrays.stream(weights).sum();
        while (lo < hi) {
            int cap = lo + (hi - lo) / 2, needed = 1, load = 0;
            for (int w : weights) { if (load + w > cap) { needed++; load = 0; } load += w; }
            if (needed <= days) hi = cap; else lo = cap + 1;
        }
        return lo;
    }

    static int floorSqrt(int x) {                                        // last v with v*v <= x
        long lo = 0, hi = x;
        while (lo < hi) { long mid = lo + (hi - lo + 1) / 2; if (mid * mid <= x) lo = mid; else hi = mid - 1; }
        return (int) lo;
    }

    public static void main(String[] args) {
        int[] a = {1, 2, 2, 2, 5, 7};
        System.out.println("a = " + Arrays.toString(a));
        System.out.println("lowerBound(2) = " + lowerBound(a, 2) + ", upperBound(2) = " + upperBound(a, 2) + ", count(2) = " + (upperBound(a, 2) - lowerBound(a, 2)));
        System.out.println("lowerBound(6) = " + lowerBound(a, 6) + " (insertion point), lowerBound(9) = " + lowerBound(a, 9) + " (none)");
        int[] rotated = {4, 5, 6, 7, 0, 1, 2};
        System.out.println("searchRotated([4,5,6,7,0,1,2], 0) = " + searchRotated(rotated, 0) + ", target 3 -> " + searchRotated(rotated, 3));
        System.out.println("minEatingSpeed([3,6,7,11], h=8) = " + minEatingSpeed(new int[]{3, 6, 7, 11}, 8));
        System.out.println("shipWithinDays([1..10], days=5) = " + shipWithinDays(new int[]{1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, 5));
        System.out.println("floorSqrt(2147395599) = " + floorSqrt(2147395599) + " (mid*mid in long: no overflow)");
        int lo = 2_000_000_000, hi = 2_100_000_000;
        System.out.println("(lo + hi) / 2 = " + (lo + hi) / 2 + "  vs  lo + (hi - lo) / 2 = " + (lo + (hi - lo) / 2));
    }
}
```

```text title="Output"
a = [1, 2, 2, 2, 5, 7]
lowerBound(2) = 1, upperBound(2) = 4, count(2) = 3
lowerBound(6) = 5 (insertion point), lowerBound(9) = 6 (none)
searchRotated([4,5,6,7,0,1,2], 0) = 4, target 3 -> -1
minEatingSpeed([3,6,7,11], h=8) = 4
shipWithinDays([1..10], days=5) = 15
floorSqrt(2147395599) = 46339 (mid*mid in long: no overflow)
(lo + hi) / 2 = -97483648  vs  lo + (hi - lo) / 2 = 2050000000
```

The last line shows the classic overflow: `lo + hi` exceeds `Integer.MAX_VALUE` and wraps to a negative number.

`floorSqrt` searches for the **last** true value, so its midpoint rounds **up** (`lo + (hi - lo + 1) / 2`); rounding down there would loop forever when `hi = lo + 1`.

## Complexity

All searches are `O(log n)`; binary search on the answer is `O(n log(range))` for these feasibility checks.

## Common mistakes

- `(lo + hi) / 2` overflow.
- Mixing closed and half-open ranges in one loop.
- Infinite loops when `lo = mid` with a midpoint that rounds down.
- Using binary search on the answer when feasibility is not monotonic.
- `Arrays.binarySearch` on duplicates: it returns **some** matching index, not the first.

## Interview questions

??? question "How do you find the first and last position of a value in a sorted array?"
    Lower bound gives the first index with a value ≥ x; upper bound gives the first index > x. If lower bound is in range and equals x, the range is [lower, upper − 1].

??? question "What makes a problem suitable for binary search on the answer?"
    A monotonic feasibility check over an ordered answer space: if v works, every larger (or smaller) value works too, and checking one value is reasonably cheap.

## Exercises

1. Find the minimum in a rotated sorted array without duplicates.
2. Split an array into `m` contiguous parts minimising the largest part sum (binary search on the answer).

## Summary

Write binary search as "find the first index where a monotonic predicate is true" with a half-open range and an overflow-safe midpoint; lower and upper bounds follow directly. Rotated arrays need one sorted half per step. When the answer is a value with a monotonic feasibility check, binary search the value itself.
