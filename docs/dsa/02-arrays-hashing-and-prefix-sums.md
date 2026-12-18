---
level: Intermediate
priority: critical
summary: The most common interview pattern family, hash maps and sets for lookups and counting, grouping by a canonical key, prefix sums for range and subarray questions, and prefix and suffix products, with runnable solutions to two sum, group anagrams, longest consecutive sequence, subarray sum equals k and product except self.
objectives:
  - Replace nested loops with hash lookups
  - Use prefix sums for subarray and range questions
  - Group items by a canonical key
related: [core-java/07-collections/hashmap.md, dsa/03-two-pointers-and-sliding-window.md]
refs: [api-arrays, cp-algorithms]
---
# Arrays, hashing and prefix sums

## Signals

| Signal in the problem | Pattern |
|---|---|
| "find a pair / complement", "seen before?" | hash map of value → index |
| "how many times", "most frequent" | frequency map |
| "group items that are equivalent" | map from a **canonical key** to a list |
| "sum of a subarray / range", "subarray with sum k" | **prefix sums** (+ hash map of prefix counts) |
| "product of all others", "left and right information" | prefix and suffix arrays |
| "longest run of consecutive values" in unsorted data | hash set, start only at run beginnings |

## Hashing

A hash map trades `O(n)` memory for `O(1)` average lookups, turning "for each element, search for its partner" (`O(n²)`) into one pass (`O(n)`). In Java, `HashMap` and `HashSet` give average `O(1)`; see [how HashMap works](../core-java/07-collections/hashmap.md).

**Two sum**: for each number, check whether `target - number` was seen; store number → index.

**Group anagrams**: anagrams share the same **sorted letters**; use that as the key. (For lowercase letters only, a 26-count signature avoids sorting.)

**Longest consecutive sequence**: put all numbers in a set; start counting only from numbers whose predecessor is **not** in the set, so each run is walked once: `O(n)`.

## Prefix sums

`prefix[i]` = sum of the first `i` elements; the sum of `a[l..r]` is `prefix[r+1] - prefix[l]`, in `O(1)` after `O(n)` preparation.

**Subarray sum equals k** (with negative numbers, so a sliding window does not work): a subarray ending at `i` sums to `k` exactly when an earlier prefix equals `prefix_i - k`. Keep a map from prefix sum to how many times it occurred, starting with `{0: 1}`.

**Product of array except self** without division: answer[i] = (product of everything to the left) × (product of everything to the right), built in two passes.

```java title="ArraysAndHashing.java"
import java.util.*;

public class ArraysAndHashing {
    static int[] twoSum(int[] nums, int target) {
        Map<Integer, Integer> seen = new HashMap<>();
        for (int i = 0; i < nums.length; i++) {
            Integer j = seen.get(target - nums[i]);
            if (j != null) return new int[]{j, i};
            seen.put(nums[i], i);
        }
        return new int[0];
    }

    static Collection<List<String>> groupAnagrams(String[] words) {
        Map<String, List<String>> groups = new TreeMap<>();          // TreeMap only to print in a stable order
        for (String w : words) {
            char[] c = w.toCharArray();
            Arrays.sort(c);
            groups.computeIfAbsent(new String(c), k -> new ArrayList<>()).add(w);
        }
        return groups.values();
    }

    static int longestConsecutive(int[] nums) {
        Set<Integer> set = new HashSet<>();
        for (int n : nums) set.add(n);
        int best = 0;
        for (int n : set) {
            if (set.contains(n - 1)) continue;                      // not the start of a run
            int length = 1;
            while (set.contains(n + length)) length++;
            best = Math.max(best, length);
        }
        return best;
    }

    static int subarraySum(int[] nums, int k) {
        Map<Integer, Integer> prefixCount = new HashMap<>(Map.of(0, 1));
        int prefix = 0, count = 0;
        for (int n : nums) {
            prefix += n;
            count += prefixCount.getOrDefault(prefix - k, 0);
            prefixCount.merge(prefix, 1, Integer::sum);
        }
        return count;
    }

    static int[] productExceptSelf(int[] nums) {
        int n = nums.length;
        int[] out = new int[n];
        out[0] = 1;
        for (int i = 1; i < n; i++) out[i] = out[i - 1] * nums[i - 1];   // products to the left
        int right = 1;
        for (int i = n - 1; i >= 0; i--) { out[i] *= right; right *= nums[i]; }   // times products to the right
        return out;
    }

    static long[] prefixSums(int[] a) {
        long[] p = new long[a.length + 1];
        for (int i = 0; i < a.length; i++) p[i + 1] = p[i] + a[i];
        return p;
    }

    public static void main(String[] args) {
        System.out.println("twoSum([2,7,11,15], 9)            = " + Arrays.toString(twoSum(new int[]{2, 7, 11, 15}, 9)));
        System.out.println("groupAnagrams(eat tea tan ate nat bat) = " + groupAnagrams(new String[]{"eat", "tea", "tan", "ate", "nat", "bat"}));
        System.out.println("longestConsecutive([100,4,200,1,3,2]) = " + longestConsecutive(new int[]{100, 4, 200, 1, 3, 2}));
        System.out.println("subarraySum([1,2,3,-2,2,1], k=3)  = " + subarraySum(new int[]{1, 2, 3, -2, 2, 1}, 3));
        System.out.println("productExceptSelf([1,2,3,4])      = " + Arrays.toString(productExceptSelf(new int[]{1, 2, 3, 4})));
        long[] p = prefixSums(new int[]{3, 1, 4, 1, 5, 9, 2, 6});
        System.out.println("sum of [3,1,4,1,5,9,2,6] from index 2 to 5 = p[6] - p[2] = " + (p[6] - p[2]));
    }
}
```

```text title="Output"
twoSum([2,7,11,15], 9)            = [0, 1]
groupAnagrams(eat tea tan ate nat bat) = [[bat], [eat, tea, ate], [tan, nat]]
longestConsecutive([100,4,200,1,3,2]) = 4
subarraySum([1,2,3,-2,2,1], k=3)  = 5
productExceptSelf([1,2,3,4])      = [24, 12, 8, 6]
sum of [3,1,4,1,5,9,2,6] from index 2 to 5 = p[6] - p[2] = 19
```

The five subarrays of `[1,2,3,-2,2,1]` that sum to 3 are `[1,2]`, `[3]`, `[2,3,-2]`, `[3,-2,2]` and `[2,1]`. Trace the prefix sums (0, 1, 3, 6, 4, 6, 7) by hand and find each pair that differs by 3: it is the best way to convince yourself the map counts correctly.

## Complexity

| Problem | Time | Space |
|---|---|---|
| Two sum | `O(n)` | `O(n)` |
| Group anagrams | `O(n · k log k)` for words of length k | `O(nk)` |
| Longest consecutive | `O(n)` | `O(n)` |
| Subarray sum equals k | `O(n)` | `O(n)` |
| Product except self | `O(n)` | `O(1)` extra besides the output |

## Common mistakes

- Two sum: inserting before checking, which pairs an element with itself.
- Subarray sum: forgetting the initial `{0: 1}` (subarrays starting at index 0).
- Using a sliding window when numbers can be negative.
- `int` overflow in sums: use `long`.
- Using `List.contains` (`O(n)`) instead of a set.

## Interview questions

??? question "Why does the sliding window not work for 'subarray sum equals k' with negative numbers?"
    The window logic assumes that extending increases the sum and shrinking decreases it. Negative numbers break that monotonicity, so use prefix sums with a hash map.

??? question "How would you find two numbers summing to a target in a sorted array with O(1) extra space?"
    Two pointers from both ends: move the left pointer right if the sum is too small, the right pointer left if too large.

## Exercises

1. Return the `k` most frequent elements (hint: frequency map, then a heap or bucket sort; see [heaps](08-heaps-and-top-k.md)).
2. Count subarrays whose sum is divisible by `k` (hint: prefix sums modulo k; handle negative remainders).

## Summary

Hash maps and sets turn searches into constant-time lookups, frequency maps count, and canonical keys group equivalent items. Prefix sums answer range sums in `O(1)` and, with a map of prefix counts, count subarrays with a given sum even with negative numbers. Prefix and suffix passes combine left and right information without division.
