---
level: Senior
priority: critical
summary: Two-dimensional dynamic programming on strings and grids, longest common subsequence, edit distance with operations, grid paths with obstacles and minimum path sums, longest increasing subsequence in O(n log n) with patience sorting, and reconstructing answers, with runnable solutions.
objectives:
  - Build 2-D DP tables over two strings or a grid
  - Reconstruct the solution, not only its value
  - Solve LIS in O(n log n)
related: [dsa/12-dynamic-programming-foundations.md, dsa/04-binary-search.md]
refs: [cp-algorithms, cses-book]
---
# Dynamic programming on strings and grids

## Two strings: dp[i][j] over prefixes

For two strings, the state is almost always "the answer for the first `i` characters of `a` and the first `j` of `b`", with an extra row and column for empty prefixes.

| Problem | Transition |
|---|---|
| **Longest common subsequence** | if `a[i−1] == b[j−1]`: `dp[i−1][j−1] + 1`, else `max(dp[i−1][j], dp[i][j−1])` |
| **Edit distance** (insert, delete, replace) | if equal: `dp[i−1][j−1]`, else `1 + min(dp[i−1][j] delete, dp[i][j−1] insert, dp[i−1][j−1] replace)` |
| Longest common substring | if equal: `dp[i−1][j−1] + 1`, else `0`; answer is the maximum cell |

Edit distance underlies spell checkers, diff tools and fuzzy matching.

## Grids

`dp[r][c]` = answer for reaching cell `(r, c)`: number of paths from the top and left (`dp[r−1][c] + dp[r][c−1]`), or minimum path sum (`grid[r][c] + min(top, left)`). Obstacles set a cell to 0 paths.

## Longest increasing subsequence

`O(n²)` DP: `dp[i]` = longest increasing subsequence ending at `i`. The `O(n log n)` method keeps `tails[k]` = the smallest possible tail of an increasing subsequence of length `k+1`; for each number, binary search the first tail ≥ it and replace it (or append). The length of `tails` is the answer.

```java title="StringGridDp.java"
import java.util.*;

public class StringGridDp {
    static String lcs(String a, String b) {
        int[][] dp = new int[a.length() + 1][b.length() + 1];
        for (int i = 1; i <= a.length(); i++)
            for (int j = 1; j <= b.length(); j++)
                dp[i][j] = a.charAt(i - 1) == b.charAt(j - 1) ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);
        StringBuilder sb = new StringBuilder();                      // walk back to reconstruct
        for (int i = a.length(), j = b.length(); i > 0 && j > 0; ) {
            if (a.charAt(i - 1) == b.charAt(j - 1)) { sb.append(a.charAt(i - 1)); i--; j--; }
            else if (dp[i - 1][j] >= dp[i][j - 1]) i--; else j--;
        }
        return sb.reverse().toString();
    }

    static List<String> editDistance(String a, String b) {
        int n = a.length(), m = b.length();
        int[][] dp = new int[n + 1][m + 1];
        for (int i = 0; i <= n; i++) dp[i][0] = i;
        for (int j = 0; j <= m; j++) dp[0][j] = j;
        for (int i = 1; i <= n; i++)
            for (int j = 1; j <= m; j++)
                dp[i][j] = a.charAt(i - 1) == b.charAt(j - 1) ? dp[i - 1][j - 1]
                        : 1 + Math.min(dp[i - 1][j - 1], Math.min(dp[i - 1][j], dp[i][j - 1]));
        LinkedList<String> ops = new LinkedList<>();
        for (int i = n, j = m; i > 0 || j > 0; ) {
            if (i > 0 && j > 0 && a.charAt(i - 1) == b.charAt(j - 1)) { i--; j--; }
            else if (i > 0 && j > 0 && dp[i][j] == dp[i - 1][j - 1] + 1) { ops.addFirst("replace " + a.charAt(i - 1) + "->" + b.charAt(j - 1)); i--; j--; }
            else if (i > 0 && dp[i][j] == dp[i - 1][j] + 1) { ops.addFirst("delete " + a.charAt(i - 1)); i--; }
            else { ops.addFirst("insert " + b.charAt(j - 1)); j--; }
        }
        ops.addFirst(String.valueOf(dp[n][m]));
        return ops;
    }

    static long uniquePaths(int[][] grid) {                          // 1 = obstacle
        int rows = grid.length, cols = grid[0].length;
        long[] dp = new long[cols];
        dp[0] = grid[0][0] == 1 ? 0 : 1;
        for (int[] row : grid)
            for (int c = 0; c < cols; c++)
                if (row[c] == 1) dp[c] = 0;
                else if (c > 0) dp[c] += dp[c - 1];                  // dp[c] already holds the value from above
        return dp[cols - 1];
    }

    static int minPathSum(int[][] g) {
        int rows = g.length, cols = g[0].length;
        int[][] dp = new int[rows][cols];
        for (int r = 0; r < rows; r++)
            for (int c = 0; c < cols; c++) {
                int best = r == 0 && c == 0 ? 0 : Math.min(r > 0 ? dp[r - 1][c] : Integer.MAX_VALUE, c > 0 ? dp[r][c - 1] : Integer.MAX_VALUE);
                dp[r][c] = g[r][c] + best;
            }
        return dp[rows - 1][cols - 1];
    }

    static int lis(int[] nums) {
        List<Integer> tails = new ArrayList<>();
        for (int x : nums) {
            int i = Collections.binarySearch(tails, x);
            if (i < 0) i = -(i + 1);                                 // insertion point = first tail >= x
            if (i == tails.size()) tails.add(x); else tails.set(i, x);
        }
        return tails.size();
    }

    public static void main(String[] args) {
        System.out.println("LCS(\"ABCBDAB\", \"BDCABA\") = \"" + lcs("ABCBDAB", "BDCABA") + "\" (length 4; several answers exist)");
        List<String> ed = editDistance("horse", "ros");
        System.out.println("editDistance(horse, ros) = " + ed.get(0) + ": " + ed.subList(1, ed.size()));
        ed = editDistance("intention", "execution");
        System.out.println("editDistance(intention, execution) = " + ed.get(0));
        System.out.println("unique paths in a 3x7 grid = " + uniquePaths(new int[3][7]) + ", 3x3 with a centre obstacle = " + uniquePaths(new int[][]{{0, 0, 0}, {0, 1, 0}, {0, 0, 0}}));
        System.out.println("minPathSum([[1,3,1],[1,5,1],[4,2,1]]) = " + minPathSum(new int[][]{{1, 3, 1}, {1, 5, 1}, {4, 2, 1}}));
        System.out.println("LIS([10,9,2,5,3,7,101,18]) = " + lis(new int[]{10, 9, 2, 5, 3, 7, 101, 18}));
    }
}
```

```text title="Output"
LCS("ABCBDAB", "BDCABA") = "BCBA" (length 4; several answers exist)
editDistance(horse, ros) = 3: [replace h->r, delete r, delete e]
editDistance(intention, execution) = 5
unique paths in a 3x7 grid = 28, 3x3 with a centre obstacle = 2
minPathSum([[1,3,1],[1,5,1],[4,2,1]]) = 7
LIS([10,9,2,5,3,7,101,18]) = 4
```

`tails` is **not** itself an increasing subsequence of the input; it only has the right length. To reconstruct the subsequence, also store each element's predecessor index.

## Complexity

| Problem | Time | Space |
|---|---|---|
| LCS, edit distance | `O(n·m)` | `O(n·m)`, or `O(min(n, m))` for the value only |
| Grid paths | `O(rows·cols)` | `O(cols)` |
| LIS | `O(n log n)` | `O(n)` |

## Common mistakes

- Off-by-one between string indexes and table indexes (table has length + 1).
- Forgetting first-row and first-column base cases (edit distance to an empty string).
- Compressing to one row before getting the 2-D version right.
- Treating `tails` as the LIS itself.

## Interview questions

??? question "Explain the edit distance recurrence."
    For prefixes a[0..i) and b[0..j): if the last characters match, no operation is needed, dp[i−1][j−1]. Otherwise take 1 plus the cheapest of replacing (dp[i−1][j−1]), deleting from a (dp[i−1][j]) or inserting into a (dp[i][j−1]).

??? question "How does the O(n log n) LIS work?"
    It keeps the smallest tail value for increasing subsequences of each length; each new number replaces the first tail ≥ it (binary search) or extends the list. Small tails leave the most room for future elements.

## Exercises

1. Longest palindromic subsequence (hint: LCS of the string and its reverse, or interval DP).
2. Count distinct subsequences of `s` that equal `t`.

## Summary

Two-string DP uses a table over prefixes with an extra empty row and column; LCS and edit distance differ only in their transitions. Grid DP accumulates from top and left and compresses to one row. LIS runs in `O(n log n)` by binary searching smallest tails. Reconstruct answers by walking back through the table.
