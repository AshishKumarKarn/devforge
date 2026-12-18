---
level: Intermediate
priority: critical
summary: Dynamic programming from first principles, overlapping subproblems and optimal substructure, from recursion to memoisation to bottom-up tables, defining state and transitions, one-dimensional problems, coin change, and 0/1 and unbounded knapsack with space optimisation, with runnable solutions.
objectives:
  - Turn a recursive solution into memoised and bottom-up DP
  - Define DP state, transition, base cases and order
  - Solve knapsack-style and counting problems
related: [dsa/13-dynamic-programming-on-strings-and-grids.md, dsa/11-backtracking.md]
refs: [cp-algorithms, cses-book]
---
# Dynamic programming foundations

## When DP applies

1. **Overlapping subproblems**: the same subproblem is solved many times by naive recursion.
2. **Optimal substructure**: the best answer is built from best answers to subproblems.

Signals: "number of ways", "minimum / maximum cost", "is it possible", with choices at each step and constraints too large for backtracking.

## The four steps

1. **State**: what does `dp[i]` (or `dp[i][j]`) mean, in one sentence? ("the minimum coins to make amount i")
2. **Transition**: how does a state follow from smaller ones? (`dp[i] = min over coins c of dp[i − c] + 1`)
3. **Base cases**: the smallest states (`dp[0] = 0`).
4. **Order and answer**: fill so dependencies are ready; which state is the answer?

Start with a recursive solution, add a **memo** (top-down), then convert to a **table** (bottom-up) and shrink space if each row depends only on the previous one.

```java title="DpFoundations.java"
import java.util.*;

public class DpFoundations {
    static long calls;
    static long fibNaive(int n) { calls++; return n < 2 ? n : fibNaive(n - 1) + fibNaive(n - 2); }
    static long fibMemo(int n, long[] memo) {
        calls++;
        if (n < 2) return n;
        if (memo[n] != 0) return memo[n];
        return memo[n] = fibMemo(n - 1, memo) + fibMemo(n - 2, memo);
    }

    /** Maximum loot without robbing two adjacent houses: dp[i] = max(dp[i-1], dp[i-2] + houses[i]). */
    static int houseRobber(int[] houses) {
        int prev2 = 0, prev1 = 0;
        for (int h : houses) { int cur = Math.max(prev1, prev2 + h); prev2 = prev1; prev1 = cur; }
        return prev1;
    }

    static int minCoins(int[] coins, int amount) {
        int[] dp = new int[amount + 1];
        Arrays.fill(dp, Integer.MAX_VALUE); dp[0] = 0;
        for (int a = 1; a <= amount; a++)
            for (int c : coins)
                if (c <= a && dp[a - c] != Integer.MAX_VALUE) dp[a] = Math.min(dp[a], dp[a - c] + 1);
        return dp[amount] == Integer.MAX_VALUE ? -1 : dp[amount];
    }

    /** Number of combinations (order does not matter): coins in the OUTER loop. */
    static long coinWays(int[] coins, int amount) {
        long[] dp = new long[amount + 1]; dp[0] = 1;
        for (int c : coins) for (int a = c; a <= amount; a++) dp[a] += dp[a - c];
        return dp[amount];
    }

    /** Number of sequences (order matters): amounts in the OUTER loop. */
    static long coinSequences(int[] coins, int amount) {
        long[] dp = new long[amount + 1]; dp[0] = 1;
        for (int a = 1; a <= amount; a++) for (int c : coins) if (c <= a) dp[a] += dp[a - c];
        return dp[amount];
    }

    /** 0/1 knapsack, one row: iterate capacity DOWNWARDS so each item is used at most once. */
    static int knapsack01(int[] weight, int[] value, int capacity) {
        int[] dp = new int[capacity + 1];
        for (int i = 0; i < weight.length; i++)
            for (int w = capacity; w >= weight[i]; w--) dp[w] = Math.max(dp[w], dp[w - weight[i]] + value[i]);
        return dp[capacity];
    }

    /** Unbounded knapsack: iterate capacity UPWARDS so items can be reused. */
    static int knapsackUnbounded(int[] weight, int[] value, int capacity) {
        int[] dp = new int[capacity + 1];
        for (int i = 0; i < weight.length; i++)
            for (int w = weight[i]; w <= capacity; w++) dp[w] = Math.max(dp[w], dp[w - weight[i]] + value[i]);
        return dp[capacity];
    }

    static boolean canPartition(int[] nums) {                          // subset sum = total / 2
        int total = Arrays.stream(nums).sum();
        if (total % 2 != 0) return false;
        boolean[] dp = new boolean[total / 2 + 1]; dp[0] = true;
        for (int n : nums) for (int s = total / 2; s >= n; s--) dp[s] |= dp[s - n];
        return dp[total / 2];
    }

    public static void main(String[] args) {
        calls = 0; long f = fibNaive(30); long naiveCalls = calls;
        calls = 0; fibMemo(30, new long[31]); long memoCalls = calls;
        System.out.printf("fib(30) = %d: naive recursion %,d calls, memoised %d calls%n", f, naiveCalls, memoCalls);
        System.out.println("houseRobber([2,7,9,3,1])      = " + houseRobber(new int[]{2, 7, 9, 3, 1}));
        System.out.println("minCoins([1,2,5], 11)         = " + minCoins(new int[]{1, 2, 5}, 11) + ", minCoins([2], 3) = " + minCoins(new int[]{2}, 3));
        System.out.println("coin combinations [1,2,5] -> 5 = " + coinWays(new int[]{1, 2, 5}, 5) + ", ordered sequences = " + coinSequences(new int[]{1, 2, 5}, 5));
        int[] w = {2, 3, 4, 5}, v = {3, 4, 5, 6};
        System.out.println("knapsack weights [2,3,4,5] values [3,4,5,6], capacity 8: 0/1 = " + knapsack01(w, v, 8) + ", unbounded = " + knapsackUnbounded(w, v, 8));
        System.out.println("canPartition([1,5,11,5]) = " + canPartition(new int[]{1, 5, 11, 5}) + ", [1,2,3,5] = " + canPartition(new int[]{1, 2, 3, 5}));
    }
}
```

```text title="Output"
fib(30) = 832040: naive recursion 2,692,537 calls, memoised 59 calls
houseRobber([2,7,9,3,1])      = 12
minCoins([1,2,5], 11)         = 3, minCoins([2], 3) = -1
coin combinations [1,2,5] -> 5 = 4, ordered sequences = 9
knapsack weights [2,3,4,5] values [3,4,5,6], capacity 8: 0/1 = 10, unbounded = 12
canPartition([1,5,11,5]) = true, [1,2,3,5] = false
```

Two details decide many DP answers:

- **Loop order for counting**: coins outside counts **combinations** (1+2+2 once); amounts outside counts **sequences** (1+2+2, 2+1+2, 2+2+1 separately).
- **Direction for one-row knapsack**: downwards for 0/1 (each item once), upwards for unbounded (reuse allowed).

## Complexity

| Problem | Time | Space |
|---|---|---|
| Fibonacci, house robber | `O(n)` | `O(1)` |
| Coin change (amount A, k coins) | `O(A·k)` | `O(A)` |
| Knapsack (n items, capacity W) | `O(n·W)` | `O(W)` |

Knapsack is **pseudo-polynomial**: polynomial in the capacity value, exponential in its number of bits.

## Common mistakes

- Starting to code before writing the state's meaning in one sentence.
- Wrong base case (`dp[0] = 1` for counting ways, `0` for minimum cost).
- Iterating knapsack capacity in the wrong direction.
- Using `Integer.MAX_VALUE` as infinity and then adding 1 (overflow).
- Counting with `int` when answers grow large (use `long` or a modulus).

## Interview questions

??? question "What is the difference between memoisation and tabulation?"
    Memoisation is top-down recursion that caches results, computing only needed states; tabulation is bottom-up iteration over all states in dependency order, avoiding recursion depth and enabling space optimisation.

??? question "Why iterate capacity downwards in 0/1 knapsack with a 1-D array?"
    So that `dp[w − weight]` still refers to the previous item's row; iterating upwards would let the same item be added again (unbounded knapsack).

## Exercises

1. Climbing stairs with steps of 1, 2 or 3; then with a cost per step.
2. Decode ways: count the decodings of a digit string where A=1 ... Z=26.

## Summary

DP solves problems with overlapping subproblems and optimal substructure: define the state in one sentence, write the transition, set base cases and fill in dependency order. Go from recursion to memoisation to tables, then compress space. Loop order distinguishes combinations from sequences, and loop direction distinguishes 0/1 from unbounded knapsack.
