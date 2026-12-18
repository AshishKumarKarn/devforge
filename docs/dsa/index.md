---
level: Intermediate
priority: critical
summary: Pattern-driven data structures and algorithms for coding interviews in Java, complexity, arrays and hashing, two pointers and sliding windows, binary search, stacks, linked lists, trees, heaps, graphs, backtracking, dynamic programming, greedy and intervals, tries and bits, with every solution runnable and verified.
objectives:
  - Recognise which pattern a problem needs from its signals
  - Write correct, idiomatic Java solutions and state their complexity
  - Practise under interview conditions with a repeatable method
related: [core-java/07-collections/index.md, lld/02-problems/02-lru-cache.md, core-java/14-interview-preparation/index.md]
refs: [algs4, cp-algorithms, cses-book]
---
# Data Structures and Algorithms

Coding rounds reward **pattern recognition** more than memorised solutions: a few dozen patterns cover the large majority of interview problems. This course teaches each pattern with its **signals** (how to spot it), a **template**, worked problems and the traps that cost points.

Every lesson has one Java program that solves its problems and prints the answers. The site's checker compiles and runs each program on every build, so every solution here is verified, not just plausible.

```mermaid
flowchart TD
    C["01 complexity and method"] --> A["02 arrays, hashing, prefix sums"]
    A --> TP["03 two pointers, sliding window"]
    TP --> BS["04 binary search"]
    BS --> ST["05 stacks, queues, monotonic"]
    ST --> LL["06 linked lists"]
    LL --> TR["07 trees and BSTs"]
    TR --> H["08 heaps and top-k"]
    H --> G["09 graph traversal, topological sort"]
    G --> SP["10 shortest paths, union-find, MST"]
    SP --> BT["11 backtracking"]
    BT --> DP["12 dynamic programming I"]
    DP --> DP2["13 dynamic programming II"]
    DP2 --> GR["14 greedy and intervals"]
    GR --> AD["15 tries, bits, Fenwick trees"]
    AD --> M["16 strategy and mock interviews"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Interview in a week** | [Strategy and mocks](16-interview-strategy-and-mocks.md) → [Revision sheet](../quick-revision/dsa/dsa.md) → lessons 02, 03, 07, 09, 12 |
| **Rebuilding fundamentals** | lessons in order, one per day, doing the exercises |
| **Senior engineer, rusty on coding** | [Complexity and method](01-complexity-and-problem-solving.md), then the pattern table in [strategy](16-interview-strategy-and-mocks.md), then the weakest patterns |

Practice problems: the exercises at the end of each lesson, and the [CSES problem set](https://cses.fi/problemset/) for more. For the Java collections underneath, see [Core Java collections](../core-java/07-collections/index.md).

## Topic map

<!-- topic-map -->
