---
level: Senior
summary: A probabilistic ordered structure with O(log n) search, simple concurrent variants, and why LSM memtables use it.
objectives:
  - Explain how a skip list's levels give O(log n) expected search and insert
  - Implement insert, search and delete
  - Explain why skip lists are popular for memtables and concurrent sorted maps
related: [hld/00-foundations/06-storage-engines/02-sstables-and-lsm-trees.md, core-java/07-collections/sorted-and-heaps.md, hld/05-caching/redis.md]
refs: [skiplist, rocksdb, redis-zset]
---
# Skip lists

## The idea

A sorted linked list has O(n) search: you must walk node by node. William Pugh's **skip list** (1990) adds **express lanes**: extra levels of linked lists that skip over many nodes. Each node is on level 0; with probability p (usually 1/2 or 1/4) it is also on level 1; with probability p² on level 2, and so on.

```mermaid
flowchart LR
    subgraph L2["level 2"]
        a2["head"] --> b2["9"] --> c2["21"] --> d2["nil"]
    end
    subgraph L1["level 1"]
        a1["head"] --> b1["6"] --> c1["9"] --> e1["17"] --> f1["21"] --> d1["nil"]
    end
    subgraph L0["level 0"]
        a0["head"] --> g0["3"] --> b0["6"] --> h0["7"] --> c0["9"] --> i0["12"] --> e0["17"] --> j0["19"] --> f0["21"] --> d0["nil"]
    end
```

**Search** starts at the top level of the head, moves right while the next key is smaller than the target, then drops down a level, and repeats. Each level roughly halves the remaining distance, so the expected cost is **O(log n)**, like a balanced tree, but no rebalancing is ever needed.

**Insert**: search, remembering the last node visited on each level; pick a random level for the new node; splice it into each level up to that height. **Delete**: the same search, then unlink at each level.

## Implementation

```java title="SkipListDemo.java"
import java.util.*;

public class SkipListDemo {
    static final int MAX_LEVEL = 4;

    static final class Node {
        final int key;
        final Node[] next;
        Node(int key, int levels) { this.key = key; next = new Node[levels]; }
    }

    private final Node head = new Node(Integer.MIN_VALUE, MAX_LEVEL);
    private final Random random = new Random(7);          // fixed seed: same shape every run
    private int level = 1;

    private int randomLevel() {
        int l = 1;
        while (l < MAX_LEVEL && random.nextBoolean()) l++;  // promote with p = 1/2
        return l;
    }

    void insert(int key) {
        Node[] update = new Node[MAX_LEVEL];
        Node x = head;
        for (int i = level - 1; i >= 0; i--) {
            while (x.next[i] != null && x.next[i].key < key) x = x.next[i];
            update[i] = x;                                  // last node before key on level i
        }
        if (x.next[0] != null && x.next[0].key == key) return;
        int l = randomLevel();
        for (int i = level; i < l; i++) update[i] = head;
        level = Math.max(level, l);
        Node n = new Node(key, l);
        for (int i = 0; i < l; i++) { n.next[i] = update[i].next[i]; update[i].next[i] = n; }
    }

    boolean contains(int key, List<String> path) {
        Node x = head;
        for (int i = level - 1; i >= 0; i--) {
            while (x.next[i] != null && x.next[i].key < key) {
                x = x.next[i];
                path.add("L" + i + ":" + x.key);
            }
        }
        x = x.next[0];
        return x != null && x.key == key;
    }

    boolean delete(int key) {
        Node[] update = new Node[MAX_LEVEL];
        Node x = head;
        for (int i = level - 1; i >= 0; i--) {
            while (x.next[i] != null && x.next[i].key < key) x = x.next[i];
            update[i] = x;
        }
        Node target = x.next[0];
        if (target == null || target.key != key) return false;
        for (int i = 0; i < target.next.length; i++) update[i].next[i] = target.next[i];
        while (level > 1 && head.next[level - 1] == null) level--;
        return true;
    }

    void print() {
        for (int i = level - 1; i >= 0; i--) {
            StringBuilder sb = new StringBuilder("L" + i + ": head");
            for (Node x = head.next[i]; x != null; x = x.next[i]) sb.append(" -> ").append(x.key);
            System.out.println(sb);
        }
    }

    public static void main(String[] args) {
        SkipListDemo list = new SkipListDemo();
        for (int k : new int[] {3, 6, 7, 9, 12, 17, 19, 21, 25, 26}) list.insert(k);
        list.print();
        List<String> path = new ArrayList<>();
        System.out.println("contains(19) = " + list.contains(19, path) + ", nodes visited " + path);
        list.delete(12);                                   // 12 is on every level
        System.out.println("after delete(12):");
        list.print();
    }
}
```

```text title="Output"
L3: head -> 3 -> 12
L2: head -> 3 -> 12 -> 25 -> 26
L1: head -> 3 -> 12 -> 17 -> 19 -> 25 -> 26
L0: head -> 3 -> 6 -> 7 -> 9 -> 12 -> 17 -> 19 -> 21 -> 25 -> 26
contains(19) = true, nodes visited [L3:3, L3:12, L1:17]
after delete(12):
L3: head -> 3
L2: head -> 3 -> 25 -> 26
L1: head -> 3 -> 17 -> 19 -> 25 -> 26
L0: head -> 3 -> 6 -> 7 -> 9 -> 17 -> 19 -> 21 -> 25 -> 26
```

The search for 19 took three steps: two along the express lane at level 3 and one at level 1, instead of six steps along level 0. Deleting 12, which was on all four levels, unlinks it from each.

## Why storage engines and caches like skip lists

| Reason | Detail |
|---|---|
| **Simple concurrency** | inserts only change a few pointers, bottom level first; lock-free versions are much simpler than lock-free balanced trees. Java's `ConcurrentSkipListMap` is one. |
| **No rebalancing** | no rotations that touch many nodes, so no long pauses and easy reasoning |
| **Ordered iteration** | level 0 is a sorted linked list: range scans and in-order flushes are trivial |
| **Good fit for append-heavy memtables** | LevelDB and RocksDB use a skip list as the default memtable; flushing writes level 0 in order into an SSTable |
| **Rank operations** | Redis sorted sets use a skip list (plus a hash table) and store span widths to answer rank queries such as `ZRANK` in O(log n) |

**Costs**: extra pointers (on average 1/(1−p) per node: 2 for p = 1/2, 1.33 for p = 1/4), poorer cache locality than B-trees or arrays, and O(log n) is only expected, not guaranteed (a bad sequence of random levels is possible but very unlikely).

## Common mistakes

- Generating levels with a weak or shared random source under concurrency.
- Choosing a maximum level too small for the data size: use about log₁/ₚ(n).
- Assuming worst-case O(log n); it is expected.

## Interview questions

??? question "How does a skip list achieve O(log n) search?"
    Nodes are promoted to higher levels with probability p, so level i has about n·pⁱ nodes. A search moves right on a high level and drops down, covering about 1/p nodes per level over log₁/ₚ(n) levels. **Follow-up:** "Why not a red-black tree?" Skip lists are simpler to make concurrent and need no rebalancing.

??? question "Why do LSM memtables often use skip lists?"
    They support fast concurrent inserts and ordered iteration for flushing to sorted SSTables, without rebalancing.

## Exercises

1. Add `rangeScan(from, to)` to `SkipListDemo`.
2. Measure the average search path length for 1 million keys with p = 1/2 and p = 1/4.

## Summary

A skip list is a sorted linked list with random express lanes. It gives expected O(log n) search, insert and delete, ordered iteration and simple concurrency, which is why memtables, Redis sorted sets and `ConcurrentSkipListMap` use it.
