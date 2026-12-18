---
level: Intermediate
priority: critical
summary: Backtracking as depth-first search over choices, the choose, explore, un-choose template, subsets, permutations, combination sum with reuse, handling duplicates, pruning, N-Queens and word search, with runnable solutions and complexity.
objectives:
  - Apply the choose-explore-unchoose template to generate candidates
  - Avoid duplicate results and prune early
  - Estimate the exponential cost and when it is acceptable
related: [dsa/12-dynamic-programming-foundations.md, dsa/09-graph-traversal-and-topological-sort.md]
refs: [cp-algorithms, cses-book]
---
# Backtracking

## Signals

"All combinations", "all permutations", "every way to...", "place N items so that...", or small constraints (n ≤ 20) that allow exponential time. If the question asks only for a **count** or an **optimum** and subproblems repeat, consider [dynamic programming](12-dynamic-programming-foundations.md) instead.

## The template

```java
void backtrack(State state, List<Choice> path) {
    if (isComplete(state)) { results.add(List.copyOf(path)); return; }
    for (Choice c : choices(state)) {
        if (!isValid(state, c)) continue;     // prune
        path.add(c);                          // choose
        backtrack(next(state, c), path);      // explore
        path.remove(path.size() - 1);         // un-choose
    }
}
```

Three decisions define each problem: **what is a choice**, **when is a candidate complete**, and **how to avoid repeats** (a start index for combinations, a `used[]` array for permutations, skipping equal neighbours after sorting for duplicates).

```java title="Backtracking.java"
import java.util.*;

public class Backtracking {
    static List<List<Integer>> subsets(int[] nums) {
        List<List<Integer>> out = new ArrayList<>();
        subsets(nums, 0, new ArrayList<>(), out);
        return out;
    }
    static void subsets(int[] nums, int start, List<Integer> path, List<List<Integer>> out) {
        out.add(List.copyOf(path));                                    // every node is a subset
        for (int i = start; i < nums.length; i++) {
            path.add(nums[i]); subsets(nums, i + 1, path, out); path.remove(path.size() - 1);
        }
    }

    static List<List<Integer>> subsetsWithDup(int[] nums) {
        int[] a = nums.clone(); Arrays.sort(a);
        List<List<Integer>> out = new ArrayList<>();
        dup(a, 0, new ArrayList<>(), out);
        return out;
    }
    static void dup(int[] a, int start, List<Integer> path, List<List<Integer>> out) {
        out.add(List.copyOf(path));
        for (int i = start; i < a.length; i++) {
            if (i > start && a[i] == a[i - 1]) continue;               // same value at the same depth: skip
            path.add(a[i]); dup(a, i + 1, path, out); path.remove(path.size() - 1);
        }
    }

    static List<List<Integer>> permutations(int[] nums) {
        List<List<Integer>> out = new ArrayList<>();
        permute(nums, new boolean[nums.length], new ArrayList<>(), out);
        return out;
    }
    static void permute(int[] nums, boolean[] used, List<Integer> path, List<List<Integer>> out) {
        if (path.size() == nums.length) { out.add(List.copyOf(path)); return; }
        for (int i = 0; i < nums.length; i++) {
            if (used[i]) continue;
            used[i] = true; path.add(nums[i]);
            permute(nums, used, path, out);
            used[i] = false; path.remove(path.size() - 1);
        }
    }

    static List<List<Integer>> combinationSum(int[] candidates, int target) {
        int[] c = candidates.clone(); Arrays.sort(c);
        List<List<Integer>> out = new ArrayList<>();
        combo(c, target, 0, new ArrayList<>(), out);
        return out;
    }
    static void combo(int[] c, int remaining, int start, List<Integer> path, List<List<Integer>> out) {
        if (remaining == 0) { out.add(List.copyOf(path)); return; }
        for (int i = start; i < c.length && c[i] <= remaining; i++) {  // sorted: prune when too big
            path.add(c[i]); combo(c, remaining - c[i], i, path, out); path.remove(path.size() - 1);   // i, not i + 1: reuse allowed
        }
    }

    static int nQueens(int n, int row, boolean[] cols, boolean[] diag, boolean[] anti) {
        if (row == n) return 1;
        int count = 0;
        for (int c = 0; c < n; c++) {
            if (cols[c] || diag[row - c + n - 1] || anti[row + c]) continue;
            cols[c] = diag[row - c + n - 1] = anti[row + c] = true;
            count += nQueens(n, row + 1, cols, diag, anti);
            cols[c] = diag[row - c + n - 1] = anti[row + c] = false;
        }
        return count;
    }

    static boolean wordSearch(char[][] board, String word) {
        for (int r = 0; r < board.length; r++)
            for (int c = 0; c < board[0].length; c++)
                if (dfs(board, word, 0, r, c)) return true;
        return false;
    }
    static boolean dfs(char[][] b, String w, int i, int r, int c) {
        if (i == w.length()) return true;
        if (r < 0 || c < 0 || r >= b.length || c >= b[0].length || b[r][c] != w.charAt(i)) return false;
        char saved = b[r][c]; b[r][c] = '#';                           // mark as used on this path
        boolean found = dfs(b, w, i + 1, r + 1, c) || dfs(b, w, i + 1, r - 1, c) || dfs(b, w, i + 1, r, c + 1) || dfs(b, w, i + 1, r, c - 1);
        b[r][c] = saved;                                               // un-choose
        return found;
    }

    public static void main(String[] args) {
        System.out.println("subsets([1,2,3])        = " + subsets(new int[]{1, 2, 3}));
        System.out.println("subsetsWithDup([1,2,2]) = " + subsetsWithDup(new int[]{1, 2, 2}));
        System.out.println("permutations([1,2,3])   = " + permutations(new int[]{1, 2, 3}));
        System.out.println("combinationSum([2,3,6,7], 7) = " + combinationSum(new int[]{2, 3, 6, 7}, 7));
        for (int n : new int[]{4, 6, 8})
            System.out.println("N-Queens solutions for n=" + n + ": " + nQueens(n, 0, new boolean[n], new boolean[2 * n - 1], new boolean[2 * n - 1]));
        char[][] board = {"ABCE".toCharArray(), "SFCS".toCharArray(), "ADEE".toCharArray()};
        System.out.println("word search ABCCED: " + wordSearch(board, "ABCCED") + ", SEE: " + wordSearch(board, "SEE") + ", ABCB: " + wordSearch(board, "ABCB"));
    }
}
```

```text title="Output"
subsets([1,2,3])        = [[], [1], [1, 2], [1, 2, 3], [1, 3], [2], [2, 3], [3]]
subsetsWithDup([1,2,2]) = [[], [1], [1, 2], [1, 2, 2], [2], [2, 2]]
permutations([1,2,3])   = [[1, 2, 3], [1, 3, 2], [2, 1, 3], [2, 3, 1], [3, 1, 2], [3, 2, 1]]
combinationSum([2,3,6,7], 7) = [[2, 2, 3], [7]]
N-Queens solutions for n=4: 2
N-Queens solutions for n=6: 4
N-Queens solutions for n=8: 92
word search ABCCED: true, SEE: true, ABCB: false
```

## Complexity

| Problem | Results | Time |
|---|---|---|
| Subsets | 2ⁿ | `O(n · 2ⁿ)` (copying each) |
| Permutations | n! | `O(n · n!)` |
| Combination sum | depends on target | exponential, pruned by sorting |
| N-Queens | — | below `O(n!)` thanks to pruning |
| Word search | — | `O(cells · 4 · 3^(L−1))` for word length L |

Space is the recursion depth plus the path, `O(n)`, excluding output.

## Common mistakes

- Adding `path` itself instead of a **copy** (every result ends up the same list).
- Forgetting to undo the choice (`remove`, `used[i] = false`, restoring the board).
- Duplicate results: not sorting, or skipping with `i > 0` instead of `i > start`.
- Reusing elements by accident (`i` vs `i + 1`).

## Interview questions

??? question "How do you avoid duplicate subsets when the input has duplicates?"
    Sort, and at each recursion level skip an element equal to the previous one at the same level (`i > start && a[i] == a[i-1]`). Different levels may still use equal values.

??? question "Backtracking or dynamic programming?"
    Backtracking when you must list all solutions or constraints are small; DP when you need a count or optimum and subproblems overlap.

## Exercises

1. Generate all valid combinations of `n` pairs of parentheses.
2. Partition a string into palindromic substrings in all possible ways.

## Summary

Backtracking explores a tree of choices: choose, explore, un-choose. Control repeats with start indexes (combinations), `used` flags (permutations) and sorting plus same-level skipping (duplicates), and prune as early as possible. Costs are exponential, so it suits small inputs or listing all answers.
