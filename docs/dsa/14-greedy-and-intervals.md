---
level: Intermediate
priority: critical
summary: Greedy algorithms and how to justify them with exchange arguments, interval problems, merging, inserting, removing overlaps by end time, minimum meeting rooms with a heap or sweep line, jump game and gas station, with runnable solutions.
objectives:
  - Recognise when a greedy choice is safe and justify it
  - Solve interval problems by sorting on the right key
  - Use sweep lines and heaps for overlapping resources
related: [dsa/08-heaps-and-top-k.md, dsa/12-dynamic-programming-foundations.md]
refs: [cp-algorithms, cses-book]
---
# Greedy algorithms and intervals

## Greedy, carefully

A greedy algorithm makes the locally best choice and never reconsiders. It is correct only when you can argue that some optimal solution makes the same choice, usually with an **exchange argument**: take any optimal solution, swap its first choice for the greedy one, and show it is no worse.

Greedy is tempting and often wrong: coin change with coins `[1, 3, 4]` and amount 6 gives `4+1+1` greedily but `3+3` optimally. When you cannot justify greedy, use [DP](12-dynamic-programming-foundations.md).

## Interval patterns

| Problem | Sort by | Idea |
|---|---|---|
| merge overlapping intervals | **start** | extend the last merged interval or start a new one |
| maximum non-overlapping (or minimum removals) | **end** | keep the interval that ends earliest: it leaves the most room |
| minimum meeting rooms | start | min-heap of end times; or a sweep over +1/−1 events |
| minimum arrows to burst balloons | end | shoot at the earliest end, skip all it covers |
| insert an interval | already sorted | add those before, merge overlapping, add those after |

```java title="Greedy.java"
import java.util.*;

public class Greedy {
    static List<int[]> merge(int[][] intervals) {
        int[][] a = intervals.clone();
        Arrays.sort(a, Comparator.comparingInt(x -> x[0]));
        List<int[]> out = new ArrayList<>();
        for (int[] iv : a) {
            if (!out.isEmpty() && iv[0] <= out.get(out.size() - 1)[1])
                out.get(out.size() - 1)[1] = Math.max(out.get(out.size() - 1)[1], iv[1]);
            else out.add(new int[]{iv[0], iv[1]});
        }
        return out;
    }

    static int minRemovalsForNoOverlap(int[][] intervals) {
        int[][] a = intervals.clone();
        Arrays.sort(a, Comparator.comparingInt(x -> x[1]));             // earliest end first
        int kept = 0, end = Integer.MIN_VALUE;
        for (int[] iv : a) if (iv[0] >= end) { kept++; end = iv[1]; }
        return a.length - kept;
    }

    static int meetingRooms(int[][] meetings) {
        int[][] a = meetings.clone();
        Arrays.sort(a, Comparator.comparingInt(x -> x[0]));
        PriorityQueue<Integer> ends = new PriorityQueue<>();
        for (int[] m : a) {
            if (!ends.isEmpty() && ends.peek() <= m[0]) ends.poll();    // reuse the room that frees first
            ends.add(m[1]);
        }
        return ends.size();
    }

    static int meetingRoomsSweep(int[][] meetings) {
        TreeMap<Integer, Integer> delta = new TreeMap<>();
        for (int[] m : meetings) { delta.merge(m[0], 1, Integer::sum); delta.merge(m[1], -1, Integer::sum); }
        int cur = 0, best = 0;
        for (int d : delta.values()) { cur += d; best = Math.max(best, cur); }
        return best;
    }

    static boolean canJump(int[] nums) {
        int reach = 0;
        for (int i = 0; i < nums.length; i++) { if (i > reach) return false; reach = Math.max(reach, i + nums[i]); }
        return true;
    }

    static int minJumps(int[] nums) {                                   // BFS by levels, greedily
        int jumps = 0, end = 0, farthest = 0;
        for (int i = 0; i < nums.length - 1; i++) {
            farthest = Math.max(farthest, i + nums[i]);
            if (i == end) { jumps++; end = farthest; }
        }
        return jumps;
    }

    static int gasStation(int[] gas, int[] cost) {
        int total = 0, tank = 0, start = 0;
        for (int i = 0; i < gas.length; i++) {
            total += gas[i] - cost[i];
            tank += gas[i] - cost[i];
            if (tank < 0) { start = i + 1; tank = 0; }                 // cannot start at or before i
        }
        return total >= 0 ? start : -1;
    }

    static String str(List<int[]> l) { return l.stream().map(Arrays::toString).toList().toString(); }

    public static void main(String[] args) {
        System.out.println("merge [[1,3],[8,10],[2,6],[15,18]] = " + str(merge(new int[][]{{1, 3}, {8, 10}, {2, 6}, {15, 18}})));
        System.out.println("min removals for [[1,2],[2,3],[3,4],[1,3]] = " + minRemovalsForNoOverlap(new int[][]{{1, 2}, {2, 3}, {3, 4}, {1, 3}}));
        int[][] meetings = {{0, 30}, {5, 10}, {15, 20}, {10, 15}, {25, 35}};
        System.out.println("meeting rooms (heap) = " + meetingRooms(meetings) + ", (sweep line) = " + meetingRoomsSweep(meetings));
        System.out.println("canJump([2,3,1,1,4]) = " + canJump(new int[]{2, 3, 1, 1, 4}) + ", canJump([3,2,1,0,4]) = " + canJump(new int[]{3, 2, 1, 0, 4}));
        System.out.println("minJumps([2,3,1,1,4]) = " + minJumps(new int[]{2, 3, 1, 1, 4}));
        System.out.println("gasStation(gas [1,2,3,4,5], cost [3,4,5,1,2]) = start at " + gasStation(new int[]{1, 2, 3, 4, 5}, new int[]{3, 4, 5, 1, 2}));
        int[] coins = {4, 3, 1}; int amount = 6, greedyCount = 0;
        for (int c : coins) { greedyCount += amount / c; amount %= c; }
        System.out.println("greedy coins [4,3,1] for 6 uses " + greedyCount + " coins; the optimum 3+3 uses 2");
    }
}
```

```text title="Output"
merge [[1,3],[8,10],[2,6],[15,18]] = [[1, 6], [8, 10], [15, 18]]
min removals for [[1,2],[2,3],[3,4],[1,3]] = 1
meeting rooms (heap) = 2, (sweep line) = 2
canJump([2,3,1,1,4]) = true, canJump([3,2,1,0,4]) = false
minJumps([2,3,1,1,4]) = 2
gasStation(gas [1,2,3,4,5], cost [3,4,5,1,2]) = start at 3
greedy coins [4,3,1] for 6 uses 3 coins; the optimum 3+3 uses 2
```

Meetings that end exactly when another starts can share a room here (`ends.peek() <= start`); clarify that rule in the interview. In the sweep line, the `TreeMap` processes a time's end (−1) and start (+1) together, which gives the same result.

## Complexity

Interval problems are `O(n log n)` for sorting; jump game and gas station are `O(n)`.

## Common mistakes

- Sorting by start when the problem needs end (maximum non-overlapping).
- Mutating the input's arrays while merging (copy the interval).
- Assuming greedy works without an argument (coin change).
- Off-by-one on touching intervals: is `[1,2]` overlapping `[2,3]`? Ask.

## Interview questions

??? question "Why sort by end time to keep the most non-overlapping intervals?"
    The interval that ends first leaves the most room for the rest; exchanging the first interval of any optimal solution for it never reduces the count.

??? question "Why does the gas station greedy work?"
    If the tank goes negative at i starting from s, no station between s and i can be a valid start either, so the next candidate is i + 1. If the total gas is at least the total cost, the last candidate succeeds.

## Exercises

1. Insert a new interval into a sorted, non-overlapping list and merge as needed.
2. Partition labels: split a string into as many parts as possible so each letter appears in at most one part.

## Summary

Greedy algorithms commit to locally best choices and need an exchange argument to be trusted. Interval problems hinge on the sort key: start for merging and rooms, end for maximum non-overlapping sets. Use a min-heap of end times or a sweep line for concurrent resources, and fall back to DP when greedy cannot be justified.
