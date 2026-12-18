---
level: Intermediate
priority: critical
summary: Linked list techniques, the dummy head, iterative reversal, fast and slow pointers for the middle and for cycle detection with Floyd's algorithm, the gap technique for nth from the end, and merging, with runnable solutions.
objectives:
  - Manipulate pointers safely with a dummy head
  - Use fast and slow pointers for middles and cycles
  - Combine reversal, splitting and merging into larger solutions
related: [dsa/03-two-pointers-and-sliding-window.md, lld/02-problems/02-lru-cache.md, core-java/07-collections/arraylist-linkedlist.md]
refs: [algs4, cp-algorithms]
---
# Linked lists

## Signals and techniques

| Signal | Technique |
|---|---|
| the head may change (insert or delete at the front) | **dummy head** node |
| reverse all or part of a list | three pointers: `prev`, `cur`, `next` |
| middle, "is there a cycle", where does it start | **fast and slow pointers** |
| nth node from the end in one pass | two pointers with a **gap of n** |
| merge sorted lists, sort a list | merge with a dummy tail; merge sort |
| palindrome, reorder | find middle, reverse second half, compare or weave |

Linked lists in interviews are mostly about **pointer discipline**: draw the nodes, change one link at a time, and keep a reference to anything you still need before overwriting `next`.

## Floyd's cycle detection

Move `slow` one step and `fast` two steps. If there is a cycle they meet inside it. Then move one pointer back to the head and advance both one step at a time: they meet at the **start of the cycle**. (If the distance from head to the cycle start is `a`, and they met `b` steps into a cycle of length `c`, then `2(a + b) = a + b + kc`, so `a = kc − b`: walking `a` steps from the meeting point reaches the start.)

```java title="LinkedLists.java"
import java.util.*;

public class LinkedLists {
    static final class Node {
        int val; Node next;
        Node(int val) { this.val = val; }
    }

    static Node of(int... values) {
        Node dummy = new Node(0), tail = dummy;
        for (int v : values) { tail.next = new Node(v); tail = tail.next; }
        return dummy.next;
    }

    static String str(Node head) {
        StringJoiner sj = new StringJoiner(" -> ", "[", "]");
        for (Node n = head; n != null; n = n.next) sj.add(String.valueOf(n.val));
        return sj.toString();
    }

    static Node reverse(Node head) {
        Node prev = null, cur = head;
        while (cur != null) { Node next = cur.next; cur.next = prev; prev = cur; cur = next; }
        return prev;
    }

    static Node middle(Node head) {                         // second middle for even lengths
        Node slow = head, fast = head;
        while (fast != null && fast.next != null) { slow = slow.next; fast = fast.next.next; }
        return slow;
    }

    static Node merge(Node a, Node b) {
        Node dummy = new Node(0), tail = dummy;
        while (a != null && b != null) {
            if (a.val <= b.val) { tail.next = a; a = a.next; } else { tail.next = b; b = b.next; }
            tail = tail.next;
        }
        tail.next = a != null ? a : b;
        return dummy.next;
    }

    static Node removeNthFromEnd(Node head, int n) {
        Node dummy = new Node(0); dummy.next = head;
        Node lead = dummy, trail = dummy;
        for (int i = 0; i <= n; i++) lead = lead.next;      // gap of n + 1
        while (lead != null) { lead = lead.next; trail = trail.next; }
        trail.next = trail.next.next;
        return dummy.next;
    }

    static Node cycleStart(Node head) {
        Node slow = head, fast = head;
        while (fast != null && fast.next != null) {
            slow = slow.next; fast = fast.next.next;
            if (slow == fast) {
                for (slow = head; slow != fast; slow = slow.next, fast = fast.next) { }
                return slow;
            }
        }
        return null;
    }

    static boolean isPalindrome(Node head) {
        Node second = reverse(middle(head));
        for (Node a = head, b = second; b != null; a = a.next, b = b.next) if (a.val != b.val) return false;
        return true;
    }

    public static void main(String[] args) {
        System.out.println("reverse " + str(of(1, 2, 3, 4, 5)) + " = " + str(reverse(of(1, 2, 3, 4, 5))));
        System.out.println("middle of [1..5] = " + middle(of(1, 2, 3, 4, 5)).val + ", middle of [1..6] = " + middle(of(1, 2, 3, 4, 5, 6)).val);
        System.out.println("merge [1,3,5] and [2,3,6] = " + str(merge(of(1, 3, 5), of(2, 3, 6))));
        System.out.println("remove 2nd from end of [1..5] = " + str(removeNthFromEnd(of(1, 2, 3, 4, 5), 2)));
        System.out.println("remove 1st from end of [7] = " + str(removeNthFromEnd(of(7), 1)) + " (the dummy head handles it)");

        Node list = of(3, 2, 0, -4);
        list.next.next.next.next = list.next;               // -4 points back to 2
        System.out.println("cycle 3 -> 2 -> 0 -> -4 -> (back to 2): starts at " + cycleStart(list).val);
        System.out.println("cycle in [1,2,3]: " + cycleStart(of(1, 2, 3)));
        System.out.println("isPalindrome [1,2,3,2,1] = " + isPalindrome(of(1, 2, 3, 2, 1)) + ", [1,2,2,3] = " + isPalindrome(of(1, 2, 2, 3)));
    }
}
```

```text title="Output"
reverse [1 -> 2 -> 3 -> 4 -> 5] = [5 -> 4 -> 3 -> 2 -> 1]
middle of [1..5] = 3, middle of [1..6] = 4
merge [1,3,5] and [2,3,6] = [1 -> 2 -> 3 -> 3 -> 5 -> 6]
remove 2nd from end of [1..5] = [1 -> 2 -> 3 -> 5]
remove 1st from end of [7] = [] (the dummy head handles it)
cycle 3 -> 2 -> 0 -> -4 -> (back to 2): starts at 2
cycle in [1,2,3]: null
isPalindrome [1,2,3,2,1] = true, [1,2,2,3] = false
```

Note that `isPalindrome` reverses the second half **in place**; a production version would reverse it back to leave the input unchanged.

## Complexity

All operations are `O(n)` time and `O(1)` extra space (iterative). A recursive reversal uses `O(n)` stack.

## Common mistakes

- Losing the rest of the list by overwriting `next` before saving it.
- Special-casing deletion of the head instead of using a dummy node.
- `fast.next.next` without checking `fast.next != null`.
- Using a `HashSet` of visited nodes for cycles when `O(1)` space is asked.
- Comparing node values instead of node identity for cycle meeting points.

## Interview questions

??? question "How do you find the start of a cycle in O(1) space?"
    Floyd's algorithm: slow and fast pointers meet inside the cycle; then restart one from the head and move both one step at a time; they meet at the cycle start.

??? question "Why use a dummy head?"
    It gives every real node a predecessor, so inserting or deleting at the front needs no special case, and the answer is `dummy.next`.

## Exercises

1. Reverse nodes in groups of `k`, leaving a final shorter group unchanged.
2. Sort a linked list in `O(n log n)` time using merge sort (find middle, split, sort, merge).

## Summary

Linked list problems are pointer discipline: dummy heads remove front special cases, three pointers reverse, fast and slow pointers find middles and cycles (Floyd), a gap of n finds the nth from the end, and merge with a dummy tail combines sorted lists. Bigger problems compose these: find middle, reverse half, compare or merge.
