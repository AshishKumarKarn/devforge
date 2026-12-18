---
level: Intermediate
priority: critical
summary: Binary trees and BSTs for interviews, recursive thinking with return values, depth-first traversals recursive and iterative, breadth-first level order, validating a BST with bounds, lowest common ancestor, diameter, right side view and kth smallest, with runnable solutions.
objectives:
  - Solve tree problems by defining what each recursive call returns
  - Choose DFS or BFS traversal for a question
  - Use BST ordering with bounds and in-order traversal
related: [dsa/08-heaps-and-top-k.md, dsa/09-graph-traversal-and-topological-sort.md, core-java/07-collections/sorted-and-heaps.md]
refs: [algs4, api-treemap]
---
# Trees and binary search trees

## How to think about tree problems

Most tree solutions are one recursive function. Decide:

1. **What does the call return for a subtree?** (its height, whether it is valid, the best path inside it...)
2. **Base case**: what does an empty subtree return?
3. **Combine**: how do the left and right answers make this node's answer?
4. Is there a **global** answer updated along the way (like the diameter)?

| Signal | Approach |
|---|---|
| height, balance, path sums, subtree properties | post-order DFS returning a value |
| "level by level", "right side view", minimum depth | BFS with a queue, level size |
| BST: sorted order, kth smallest | in-order traversal |
| BST: validate, search, insert | carry **bounds** (min, max) down |
| ancestor questions | DFS returning "found" information upward |

## Traversals

- **Pre-order** (node, left, right): copy or serialise a tree.
- **In-order** (left, node, right): a BST in sorted order.
- **Post-order** (left, right, node): compute from children (height, sizes, deletion).
- **Level order**: BFS; process `queue.size()` nodes per level.

Iterative in-order uses an explicit stack: go left as far as possible, pop, visit, go right. Use iteration when trees may be very deep (stack overflow).

## BSTs

Every node's left subtree holds smaller keys and right subtree larger. Validating needs **bounds**, not just comparing with children: in `[5, 1, 4, null, null, 3, 6]`, node 3 is under 4 (fine locally) but in 5's right subtree, so it must be greater than 5. Balanced BSTs (Java's `TreeMap`, a red-black tree) give `O(log n)` operations; an unbalanced BST degrades to `O(n)`.

```java title="Trees.java"
import java.util.*;

public class Trees {
    static final class TreeNode { int val; TreeNode left, right; TreeNode(int v) { val = v; } }

    /** Builds a tree from level-order values, null meaning no node (the usual interview notation). */
    static TreeNode build(Integer... values) {
        if (values.length == 0 || values[0] == null) return null;
        TreeNode root = new TreeNode(values[0]);
        Deque<TreeNode> queue = new ArrayDeque<>(List.of(root));
        for (int i = 1; i < values.length; ) {
            TreeNode node = queue.poll();
            if (i < values.length && values[i] != null) queue.add(node.left = new TreeNode(values[i])); i++;
            if (i < values.length && values[i] != null) queue.add(node.right = new TreeNode(values[i])); i++;
        }
        return root;
    }

    static int maxDepth(TreeNode n) { return n == null ? 0 : 1 + Math.max(maxDepth(n.left), maxDepth(n.right)); }

    static List<List<Integer>> levelOrder(TreeNode root) {
        List<List<Integer>> levels = new ArrayList<>();
        Deque<TreeNode> q = new ArrayDeque<>();
        if (root != null) q.add(root);
        while (!q.isEmpty()) {
            List<Integer> level = new ArrayList<>();
            for (int size = q.size(); size > 0; size--) {
                TreeNode n = q.poll();
                level.add(n.val);
                if (n.left != null) q.add(n.left);
                if (n.right != null) q.add(n.right);
            }
            levels.add(level);
        }
        return levels;
    }

    static List<Integer> rightSideView(TreeNode root) {
        List<Integer> view = new ArrayList<>();
        for (List<Integer> level : levelOrder(root)) view.add(level.get(level.size() - 1));
        return view;
    }

    static List<Integer> inorderIterative(TreeNode root) {
        List<Integer> out = new ArrayList<>();
        Deque<TreeNode> stack = new ArrayDeque<>();
        TreeNode cur = root;
        while (cur != null || !stack.isEmpty()) {
            while (cur != null) { stack.push(cur); cur = cur.left; }
            cur = stack.pop();
            out.add(cur.val);
            cur = cur.right;
        }
        return out;
    }

    static boolean isValidBst(TreeNode n, long min, long max) {
        if (n == null) return true;
        if (n.val <= min || n.val >= max) return false;
        return isValidBst(n.left, min, n.val) && isValidBst(n.right, n.val, max);
    }

    static TreeNode lca(TreeNode n, int p, int q) {
        if (n == null || n.val == p || n.val == q) return n;
        TreeNode l = lca(n.left, p, q), r = lca(n.right, p, q);
        return l != null && r != null ? n : (l != null ? l : r);   // split here, or pass up what was found
    }

    static int diameter;
    static int height(TreeNode n) {                                 // returns height, updates the global diameter
        if (n == null) return 0;
        int l = height(n.left), r = height(n.right);
        diameter = Math.max(diameter, l + r);                       // longest path through n, in edges
        return 1 + Math.max(l, r);
    }

    static int kthSmallest(TreeNode root, int k) { return inorderIterative(root).get(k - 1); }

    public static void main(String[] args) {
        TreeNode t = build(3, 9, 20, null, null, 15, 7);
        System.out.println("tree [3,9,20,null,null,15,7]: depth " + maxDepth(t) + ", levels " + levelOrder(t));
        System.out.println("right side view of [1,2,3,null,5,null,4] = " + rightSideView(build(1, 2, 3, null, 5, null, 4)));
        TreeNode bst = build(5, 3, 8, 2, 4, 7, 9);
        System.out.println("in-order of BST [5,3,8,2,4,7,9] = " + inorderIterative(bst) + ", 3rd smallest = " + kthSmallest(bst, 3));
        System.out.println("valid BST [5,3,8,2,4,7,9]: " + isValidBst(bst, Long.MIN_VALUE, Long.MAX_VALUE)
                + ", [5,1,4,null,null,3,6]: " + isValidBst(build(5, 1, 4, null, null, 3, 6), Long.MIN_VALUE, Long.MAX_VALUE));
        TreeNode bt = build(3, 5, 1, 6, 2, 0, 8, null, null, 7, 4);
        System.out.println("LCA(5, 1) = " + lca(bt, 5, 1).val + ", LCA(5, 4) = " + lca(bt, 5, 4).val + ", LCA(7, 8) = " + lca(bt, 7, 8).val);
        diameter = 0; height(build(1, 2, 3, 4, 5));
        System.out.println("diameter of [1,2,3,4,5] = " + diameter + " edges (4 -> 2 -> 1 -> 3)");
    }
}
```

```text title="Output"
tree [3,9,20,null,null,15,7]: depth 3, levels [[3], [9, 20], [15, 7]]
right side view of [1,2,3,null,5,null,4] = [1, 3, 4]
in-order of BST [5,3,8,2,4,7,9] = [2, 3, 4, 5, 7, 8, 9], 3rd smallest = 4
valid BST [5,3,8,2,4,7,9]: true, [5,1,4,null,null,3,6]: false
LCA(5, 1) = 3, LCA(5, 4) = 5, LCA(7, 8) = 3
diameter of [1,2,3,4,5] = 3 edges (4 -> 2 -> 1 -> 3)
```

The BST check uses `long` bounds so that nodes with `Integer.MIN_VALUE` or `Integer.MAX_VALUE` are handled.

## Complexity

Every traversal visits each node once: `O(n)` time. Space is `O(h)` for DFS (h = height: `log n` if balanced, `n` if skewed) and `O(w)` for BFS (w = maximum width, up to n/2).

## Common mistakes

- Validating a BST by comparing only with direct children.
- Forgetting that recursion depth equals tree height (skewed trees overflow).
- Mixing up "depth in nodes" and "diameter in edges".
- Not capturing `queue.size()` before the level loop.
- Returning the wrong value from the recursion when a global answer is also needed.

## Interview questions

??? question "How do you validate a BST?"
    Recurse with an allowed range (min, max): each node must lie strictly inside it; the left child gets (min, node) and the right child (node, max). Or check that the in-order traversal is strictly increasing.

??? question "How does the LCA recursion work?"
    Return the node if it is null or matches p or q. If both subtrees return non-null, this node is where p and q split, so it is the LCA; otherwise pass up whichever side found something.

??? question "DFS or BFS for minimum depth?"
    BFS: it stops at the first leaf found level by level, without exploring deep branches.

## Exercises

1. Maximum path sum between any two nodes (values may be negative): return the best downward path, update a global best through each node.
2. Serialise and deserialise a binary tree with pre-order and null markers.

## Summary

Define what each recursive call returns, its base case and how children combine, and use a global answer when the best result passes through a node. Use BFS with level sizes for level questions, in-order traversal for BST order, and bounds for BST validation. Mind recursion depth on skewed trees.
