---
level: Intermediate
priority: critical
summary: Two pointers on sorted arrays and from both ends, fast and slow pointers, and fixed and variable sliding windows with the expand-and-shrink template, with runnable solutions to pair sum, three sum, container with most water, longest substring without repeats, minimum window substring and maximum window sum.
objectives:
  - Recognise when two pointers or a sliding window replaces nested loops
  - Apply the variable window template with a valid-window condition
  - Handle duplicates and edge cases correctly
related: [dsa/02-arrays-hashing-and-prefix-sums.md, dsa/06-linked-lists.md]
refs: [cp-algorithms, cses-book]
---
# Two pointers and sliding window

## Signals

| Signal | Pattern |
|---|---|
| sorted array, find a pair or triplet with a sum | two pointers from both ends |
| "in place", remove duplicates, partition | slow/fast pointers (read and write indexes) |
| "longest / shortest **contiguous** subarray or substring such that..." | **variable sliding window** |
| "every window of size k" | fixed sliding window |
| maximise area or width between two lines | two pointers, move the smaller side |

## Two pointers

On a **sorted** array, put `left` at the start and `right` at the end. If the sum is too small, only moving `left` right can increase it; if too large, only moving `right` left can decrease it. Each step discards one candidate forever: `O(n)`.

**Three sum**: sort, fix each `i`, then two-pointer the rest for `-nums[i]`; skip equal values to avoid duplicate triplets. `O(n²)`.

**Container with most water**: the area is limited by the **shorter** line, so moving the taller one inward can never help; always move the shorter.

## Sliding window

A window `[left, right]` moves over the input. The **variable window** template:

```java
int left = 0, best = 0;
for (int right = 0; right < n; right++) {
    add(input[right]);                       // expand
    while (!valid()) remove(input[left++]);  // shrink until valid again
    best = Math.max(best, right - left + 1); // record (for "longest")
}
```

For "shortest window that is valid", record **inside** the shrinking loop instead. Each element enters and leaves the window once: `O(n)`.

The window works only when validity is **monotonic**: if a window is invalid, every larger window containing it is invalid too (or vice versa). Sums with negative numbers break that; see [prefix sums](02-arrays-hashing-and-prefix-sums.md).

```java title="SlidingWindow.java"
import java.util.*;

public class SlidingWindow {
    static int[] pairSumSorted(int[] a, int target) {
        int l = 0, r = a.length - 1;
        while (l < r) {
            int sum = a[l] + a[r];
            if (sum == target) return new int[]{l, r};
            if (sum < target) l++; else r--;
        }
        return new int[0];
    }

    static List<List<Integer>> threeSum(int[] nums) {
        int[] a = nums.clone();
        Arrays.sort(a);
        List<List<Integer>> out = new ArrayList<>();
        for (int i = 0; i < a.length - 2; i++) {
            if (i > 0 && a[i] == a[i - 1]) continue;                    // skip duplicate first values
            int l = i + 1, r = a.length - 1;
            while (l < r) {
                int sum = a[i] + a[l] + a[r];
                if (sum < 0) l++;
                else if (sum > 0) r--;
                else {
                    out.add(List.of(a[i], a[l], a[r]));
                    while (l < r && a[l] == a[l + 1]) l++;              // skip duplicates
                    while (l < r && a[r] == a[r - 1]) r--;
                    l++; r--;
                }
            }
        }
        return out;
    }

    static int maxArea(int[] h) {
        int l = 0, r = h.length - 1, best = 0;
        while (l < r) {
            best = Math.max(best, Math.min(h[l], h[r]) * (r - l));
            if (h[l] < h[r]) l++; else r--;
        }
        return best;
    }

    static String longestUnique(String s) {
        Map<Character, Integer> lastSeen = new HashMap<>();
        int left = 0, bestStart = 0, bestLen = 0;
        for (int right = 0; right < s.length(); right++) {
            Integer prev = lastSeen.put(s.charAt(right), right);
            if (prev != null && prev >= left) left = prev + 1;            // jump past the repeat
            if (right - left + 1 > bestLen) { bestLen = right - left + 1; bestStart = left; }
        }
        return s.substring(bestStart, bestStart + bestLen);
    }

    static String minWindow(String s, String t) {
        int[] need = new int[128];
        for (char c : t.toCharArray()) need[c]++;
        int missing = t.length(), left = 0, bestStart = 0, bestLen = Integer.MAX_VALUE;
        for (int right = 0; right < s.length(); right++) {
            if (need[s.charAt(right)]-- > 0) missing--;                  // a needed character arrived
            while (missing == 0) {                                       // valid: try to shrink
                if (right - left + 1 < bestLen) { bestLen = right - left + 1; bestStart = left; }
                if (++need[s.charAt(left++)] > 0) missing++;             // removed a needed character
            }
        }
        return bestLen == Integer.MAX_VALUE ? "" : s.substring(bestStart, bestStart + bestLen);
    }

    static int maxSumWindow(int[] a, int k) {
        int sum = 0;
        for (int i = 0; i < k; i++) sum += a[i];
        int best = sum;
        for (int i = k; i < a.length; i++) { sum += a[i] - a[i - k]; best = Math.max(best, sum); }
        return best;
    }

    public static void main(String[] args) {
        System.out.println("pairSumSorted([1,3,4,6,8,11], 10) = " + Arrays.toString(pairSumSorted(new int[]{1, 3, 4, 6, 8, 11}, 10)));
        System.out.println("threeSum([-1,0,1,2,-1,-4])        = " + threeSum(new int[]{-1, 0, 1, 2, -1, -4}));
        System.out.println("maxArea([1,8,6,2,5,4,8,3,7])      = " + maxArea(new int[]{1, 8, 6, 2, 5, 4, 8, 3, 7}));
        for (String s : List.of("abcabcbb", "pwwkew", "bbbb"))
            System.out.println("longestUnique(\"" + s + "\")" + " ".repeat(14 - s.length()) + "= \"" + longestUnique(s) + "\"");
        System.out.println("minWindow(\"ADOBECODEBANC\", \"ABC\") = \"" + minWindow("ADOBECODEBANC", "ABC") + "\"");
        System.out.println("maxSumWindow([2,1,5,1,3,2], k=3)  = " + maxSumWindow(new int[]{2, 1, 5, 1, 3, 2}, 3));
    }
}
```

```text title="Output"
pairSumSorted([1,3,4,6,8,11], 10) = [2, 3]
threeSum([-1,0,1,2,-1,-4])        = [[-1, -1, 2], [-1, 0, 1]]
maxArea([1,8,6,2,5,4,8,3,7])      = 49
longestUnique("abcabcbb")      = "abc"
longestUnique("pwwkew")        = "wke"
longestUnique("bbbb")          = "b"
minWindow("ADOBECODEBANC", "ABC") = "BANC"
maxSumWindow([2,1,5,1,3,2], k=3)  = 9
```

## Complexity

| Problem | Time | Space |
|---|---|---|
| Pair sum (sorted) | `O(n)` | `O(1)` |
| Three sum | `O(n²)` | `O(1)` besides output and sort |
| Container with most water | `O(n)` | `O(1)` |
| Longest substring without repeats | `O(n)` | `O(alphabet)` |
| Minimum window substring | `O(|s| + |t|)` | `O(alphabet)` |

## Common mistakes

- Using two pointers on unsorted input without sorting (or when sorting loses needed indexes).
- Three sum duplicates: forgetting to skip equal values at all three positions.
- In "longest substring", moving `left` **backwards** when the repeated character's last position is before the window (check `prev >= left`).
- Recording the answer at the wrong place: longest after shrinking, shortest while shrinking.

## Interview questions

??? question "Why does moving the shorter line in 'container with most water' never miss the optimum?"
    Any container using the shorter line with a line further in is narrower and still limited by that shorter height, so it cannot be larger. Discarding the shorter line is safe.

??? question "When can't you use a sliding window?"
    When validity is not monotonic as the window grows or shrinks, for example sums with negative numbers, or when the answer is not contiguous.

## Exercises

1. Longest substring with at most `k` distinct characters.
2. Remove duplicates from a sorted array in place and return the new length (slow/fast pointers).

## Summary

Two pointers exploit order: from both ends for sums on sorted data, slow and fast for in-place rewrites. Sliding windows handle contiguous ranges in `O(n)` by expanding on the right and shrinking on the left while a monotonic validity condition fails; record longest after shrinking and shortest during it.
