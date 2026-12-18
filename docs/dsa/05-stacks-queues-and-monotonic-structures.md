---
level: Intermediate
priority: critical
summary: Stacks for matching and nested structure, monotonic stacks for next-greater and histogram problems, deques for sliding window maximum, queues for breadth-first processing, and a min stack, with runnable solutions and Java's ArrayDeque.
objectives:
  - Use stacks for matching, evaluation and nested structure
  - Apply monotonic stacks and deques to "next greater" and window extremes
  - Choose the right Java types (ArrayDeque, not Stack)
related: [dsa/09-graph-traversal-and-topological-sort.md, core-java/07-collections/arraylist-linkedlist.md]
refs: [api-arraydeque, algs4]
---
# Stacks, queues and monotonic structures

## Signals

| Signal | Pattern |
|---|---|
| matching brackets, nested structure, undo | stack |
| evaluate an expression | stack (operands, maybe operators) |
| "next greater / smaller element", "days until warmer" | **monotonic stack** |
| largest rectangle, trapping water | monotonic stack |
| maximum or minimum of every window of size k | **monotonic deque** |
| process level by level, shortest steps | queue (BFS) |

In Java use **`ArrayDeque`** as both stack (`push`, `pop`, `peek`) and queue (`offer`, `poll`). Avoid the legacy `Stack` class (synchronized, extends `Vector`) and `LinkedList` (more memory, poorer locality).

## Monotonic stack

Keep a stack of indexes whose values are **decreasing**. When a new value is larger than the top, the top has found its **next greater element**: pop it and record the answer. Each index is pushed and popped once: `O(n)`.

**Largest rectangle in a histogram**: keep indexes of **increasing** heights. When a lower bar arrives, each popped bar's rectangle extends from the new top (exclusive) to the current index (exclusive): width = `i - stack.peek() - 1`.

## Monotonic deque

For the maximum of each window of size `k`: keep a deque of indexes with **decreasing** values. Remove from the back those smaller than the new value (they can never be a maximum again), remove from the front the index that left the window, and the front is the maximum. `O(n)`.

```java title="Stacks.java"
import java.util.*;

public class Stacks {
    static boolean isValid(String s) {
        Deque<Character> stack = new ArrayDeque<>();
        for (char c : s.toCharArray()) {
            switch (c) {
                case '(' -> stack.push(')');
                case '[' -> stack.push(']');
                case '{' -> stack.push('}');
                default -> { if (stack.isEmpty() || stack.pop() != c) return false; }
            }
        }
        return stack.isEmpty();
    }

    static int[] nextGreater(int[] a) {
        int[] out = new int[a.length];
        Arrays.fill(out, -1);
        Deque<Integer> stack = new ArrayDeque<>();                       // indexes, values decreasing
        for (int i = 0; i < a.length; i++) {
            while (!stack.isEmpty() && a[stack.peek()] < a[i]) out[stack.pop()] = a[i];
            stack.push(i);
        }
        return out;
    }

    static int[] dailyTemperatures(int[] t) {
        int[] out = new int[t.length];
        Deque<Integer> stack = new ArrayDeque<>();
        for (int i = 0; i < t.length; i++) {
            while (!stack.isEmpty() && t[stack.peek()] < t[i]) { int j = stack.pop(); out[j] = i - j; }
            stack.push(i);
        }
        return out;
    }

    static int largestRectangle(int[] h) {
        Deque<Integer> stack = new ArrayDeque<>();                       // indexes, heights increasing
        int best = 0;
        for (int i = 0; i <= h.length; i++) {
            int height = i == h.length ? 0 : h[i];                       // sentinel 0 flushes the stack
            while (!stack.isEmpty() && h[stack.peek()] >= height) {
                int top = h[stack.pop()];
                int width = stack.isEmpty() ? i : i - stack.peek() - 1;
                best = Math.max(best, top * width);
            }
            stack.push(i);
        }
        return best;
    }

    static int[] maxSlidingWindow(int[] a, int k) {
        int[] out = new int[a.length - k + 1];
        Deque<Integer> dq = new ArrayDeque<>();                          // indexes, values decreasing
        for (int i = 0; i < a.length; i++) {
            if (!dq.isEmpty() && dq.peekFirst() <= i - k) dq.pollFirst();              // left the window
            while (!dq.isEmpty() && a[dq.peekLast()] <= a[i]) dq.pollLast();          // can never be max
            dq.offerLast(i);
            if (i >= k - 1) out[i - k + 1] = a[dq.peekFirst()];
        }
        return out;
    }

    static int evalRpn(String... tokens) {
        Deque<Integer> stack = new ArrayDeque<>();
        for (String t : tokens) {
            switch (t) {
                case "+" -> stack.push(stack.pop() + stack.pop());
                case "*" -> stack.push(stack.pop() * stack.pop());
                case "-" -> { int b = stack.pop(), a = stack.pop(); stack.push(a - b); }
                case "/" -> { int b = stack.pop(), a = stack.pop(); stack.push(a / b); }
                default -> stack.push(Integer.parseInt(t));
            }
        }
        return stack.pop();
    }

    /** Stack with O(1) min: each entry remembers the minimum at the time it was pushed. */
    static final class MinStack {
        private final Deque<int[]> stack = new ArrayDeque<>();
        void push(int x) { stack.push(new int[]{x, stack.isEmpty() ? x : Math.min(x, stack.peek()[1])}); }
        int pop() { return stack.pop()[0]; }
        int min() { return stack.peek()[1]; }
    }

    public static void main(String[] args) {
        System.out.println("isValid(\"({[]})\") = " + isValid("({[]})") + ", isValid(\"([)]\") = " + isValid("([)]") + ", isValid(\"((\") = " + isValid("(("));
        System.out.println("nextGreater([2,1,2,4,3])          = " + Arrays.toString(nextGreater(new int[]{2, 1, 2, 4, 3})));
        System.out.println("dailyTemperatures([73,74,75,71,69,72,76,73]) = " + Arrays.toString(dailyTemperatures(new int[]{73, 74, 75, 71, 69, 72, 76, 73})));
        System.out.println("largestRectangle([2,1,5,6,2,3])   = " + largestRectangle(new int[]{2, 1, 5, 6, 2, 3}));
        System.out.println("maxSlidingWindow([1,3,-1,-3,5,3,6,7], 3) = " + Arrays.toString(maxSlidingWindow(new int[]{1, 3, -1, -3, 5, 3, 6, 7}, 3)));
        System.out.println("evalRpn(2 1 + 3 *)                = " + evalRpn("2", "1", "+", "3", "*"));
        MinStack ms = new MinStack();
        ms.push(5); ms.push(3); ms.push(7); ms.push(2);
        StringBuilder sb = new StringBuilder("MinStack push 5,3,7,2: min=" + ms.min());
        ms.pop(); sb.append(", pop -> min=").append(ms.min());
        ms.pop(); ms.pop(); sb.append(", pop twice -> min=").append(ms.min());
        System.out.println(sb);
    }
}
```

```text title="Output"
isValid("({[]})") = true, isValid("([)]") = false, isValid("((") = false
nextGreater([2,1,2,4,3])          = [4, 2, 4, -1, -1]
dailyTemperatures([73,74,75,71,69,72,76,73]) = [1, 1, 4, 2, 1, 1, 0, 0]
largestRectangle([2,1,5,6,2,3])   = 10
maxSlidingWindow([1,3,-1,-3,5,3,6,7], 3) = [3, 3, 5, 5, 6, 7]
evalRpn(2 1 + 3 *)                = 9
MinStack push 5,3,7,2: min=2, pop -> min=3, pop twice -> min=5
```

## Complexity

All of the above are `O(n)` time: every index is pushed and popped at most once, even though there are nested loops. Space is `O(n)` in the worst case for the stack or deque.

## Common mistakes

- Using `Stack` or `LinkedList` instead of `ArrayDeque`.
- Storing values instead of **indexes** in monotonic structures (you need positions for distances and window expiry).
- Forgetting the sentinel or final flush in histogram problems.
- `ArrayDeque` does not accept `null`.
- Popping from an empty stack: check `isEmpty()` first.

## Interview questions

??? question "Why is the monotonic stack solution O(n) despite the nested while loop?"
    Each index is pushed once and popped at most once, so the total work across all iterations of the inner loop is at most n.

??? question "How do you get the minimum of a stack in O(1)?"
    Store, with each element, the minimum of the stack at the time it was pushed (or keep a second stack of minimums).

## Exercises

1. Trapping rain water with a monotonic stack, then with two pointers.
2. Implement a queue using two stacks with amortised `O(1)` operations.

## Summary

Stacks handle nested and matching structure; monotonic stacks answer "next greater or smaller" and histogram questions in linear time; monotonic deques give window maximums. Store indexes, flush with sentinels, and use `ArrayDeque` in Java.
