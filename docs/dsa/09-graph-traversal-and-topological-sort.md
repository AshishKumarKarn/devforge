---
level: Intermediate
priority: critical
summary: Graph representations, depth-first and breadth-first search on adjacency lists and grids, counting components and islands, shortest paths in unweighted graphs, bipartite checks, and topological sorting with Kahn's algorithm and cycle detection, with runnable solutions.
objectives:
  - Model problems as graphs and choose a representation
  - Apply BFS and DFS to grids and adjacency lists
  - Order tasks with topological sort and detect cycles
related: [dsa/10-shortest-paths-union-find-and-mst.md, dsa/07-trees-and-binary-search-trees.md, dsa/05-stacks-queues-and-monotonic-structures.md]
refs: [algs4, cp-algorithms]
---
# Graph traversal and topological sort

## Recognising graphs

Many problems are graphs in disguise: cells in a grid (neighbours up, down, left, right), courses and prerequisites, words differing by one letter, accounts sharing an e-mail, states of a puzzle.

| Representation | Space | Use |
|---|---|---|
| **adjacency list** `List<List<Integer>>` | `O(V + E)` | the default |
| adjacency matrix | `O(V²)` | dense graphs, constant-time edge checks |
| edge list | `O(E)` | Kruskal, Bellman-Ford |
| implicit (grid, generated states) | none | compute neighbours on the fly |

## BFS and DFS

| | BFS (queue) | DFS (recursion or stack) |
|---|---|---|
| explores | level by level | one path deep, then backtracks |
| gives | **shortest path in unweighted graphs** | connectivity, cycles, ordering |
| memory | the frontier (wide) | the depth (deep) |

Both are `O(V + E)`. Mark nodes **visited when you enqueue or push them**, not when you pop, or nodes get added many times.

## Topological sort

A **directed acyclic graph** (DAG) of dependencies can be ordered so every edge goes forward. **Kahn's algorithm**: count incoming edges; start with nodes of in-degree 0; repeatedly remove one, append it, and decrement its neighbours' in-degrees. If fewer than V nodes come out, there is a **cycle**.

```java title="GraphTraversal.java"
import java.util.*;

public class GraphTraversal {
    static final int[][] DIRS = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};

    static int countIslands(char[][] grid) {
        int count = 0;
        for (int r = 0; r < grid.length; r++)
            for (int c = 0; c < grid[0].length; c++)
                if (grid[r][c] == '1') { count++; sink(grid, r, c); }
        return count;
    }

    static void sink(char[][] g, int r, int c) {                       // iterative DFS: no stack overflow on big grids
        Deque<int[]> stack = new ArrayDeque<>();
        stack.push(new int[]{r, c}); g[r][c] = '0';
        while (!stack.isEmpty()) {
            int[] cell = stack.pop();
            for (int[] d : DIRS) {
                int nr = cell[0] + d[0], nc = cell[1] + d[1];
                if (nr >= 0 && nr < g.length && nc >= 0 && nc < g[0].length && g[nr][nc] == '1') {
                    g[nr][nc] = '0';                                    // mark when pushing
                    stack.push(new int[]{nr, nc});
                }
            }
        }
    }

    /** Fewest steps from top-left to bottom-right through open cells (0), or -1. */
    static int shortestPath(int[][] grid) {
        int rows = grid.length, cols = grid[0].length;
        if (grid[0][0] == 1) return -1;
        int[][] dist = new int[rows][cols];
        for (int[] row : dist) Arrays.fill(row, -1);
        Deque<int[]> q = new ArrayDeque<>();
        q.add(new int[]{0, 0}); dist[0][0] = 0;
        while (!q.isEmpty()) {
            int[] cell = q.poll();
            if (cell[0] == rows - 1 && cell[1] == cols - 1) return dist[cell[0]][cell[1]];
            for (int[] d : DIRS) {
                int nr = cell[0] + d[0], nc = cell[1] + d[1];
                if (nr >= 0 && nr < rows && nc >= 0 && nc < cols && grid[nr][nc] == 0 && dist[nr][nc] == -1) {
                    dist[nr][nc] = dist[cell[0]][cell[1]] + 1;
                    q.add(new int[]{nr, nc});
                }
            }
        }
        return -1;
    }

    /** Kahn's algorithm; the priority queue makes the order deterministic (smallest available first). */
    static List<Integer> courseOrder(int n, int[][] prerequisites) {
        List<List<Integer>> adj = new ArrayList<>();
        for (int i = 0; i < n; i++) adj.add(new ArrayList<>());
        int[] indegree = new int[n];
        for (int[] p : prerequisites) { adj.get(p[1]).add(p[0]); indegree[p[0]]++; }   // p[1] before p[0]
        PriorityQueue<Integer> ready = new PriorityQueue<>();
        for (int i = 0; i < n; i++) if (indegree[i] == 0) ready.add(i);
        List<Integer> order = new ArrayList<>();
        while (!ready.isEmpty()) {
            int course = ready.poll();
            order.add(course);
            for (int next : adj.get(course)) if (--indegree[next] == 0) ready.add(next);
        }
        return order.size() == n ? order : List.of();                 // empty: there is a cycle
    }

    static boolean isBipartite(int[][] graph) {
        int[] color = new int[graph.length];                           // 0 = unseen, 1 / -1 = sides
        for (int start = 0; start < graph.length; start++) {
            if (color[start] != 0) continue;
            Deque<Integer> q = new ArrayDeque<>(List.of(start));
            color[start] = 1;
            while (!q.isEmpty()) {
                int u = q.poll();
                for (int v : graph[u]) {
                    if (color[v] == color[u]) return false;
                    if (color[v] == 0) { color[v] = -color[u]; q.add(v); }
                }
            }
        }
        return true;
    }

    public static void main(String[] args) {
        char[][] grid = {
            "11000".toCharArray(),
            "11000".toCharArray(),
            "00100".toCharArray(),
            "00011".toCharArray()};
        System.out.println("islands = " + countIslands(grid));
        int[][] maze = {{0, 0, 0, 0}, {1, 1, 0, 1}, {0, 0, 0, 0}, {0, 1, 1, 0}};
        System.out.println("shortest path through the maze = " + shortestPath(maze) + " steps");
        System.out.println("course order (6 courses) = " + courseOrder(6, new int[][]{{1, 0}, {2, 0}, {3, 1}, {3, 2}, {4, 3}, {5, 4}}));
        System.out.println("course order with a cycle 0 -> 1 -> 2 -> 0 = " + courseOrder(3, new int[][]{{1, 0}, {2, 1}, {0, 2}}));
        System.out.println("square 0-1-2-3 bipartite: " + isBipartite(new int[][]{{1, 3}, {0, 2}, {1, 3}, {0, 2}})
                + ", triangle bipartite: " + isBipartite(new int[][]{{1, 2}, {0, 2}, {0, 1}}));
    }
}
```

```text title="Output"
islands = 3
shortest path through the maze = 6 steps
course order (6 courses) = [0, 1, 2, 3, 4, 5]
course order with a cycle 0 -> 1 -> 2 -> 0 = []
square 0-1-2-3 bipartite: true, triangle bipartite: false
```

## DFS cycle detection with colours

An alternative to Kahn's for directed graphs: mark nodes **white** (unvisited), **grey** (on the current DFS path) and **black** (finished). Reaching a grey node means a back edge, which means a cycle. Reverse post-order of the DFS is a topological order.

## Complexity

All algorithms here are `O(V + E)` (for grids, `V = rows × cols`, `E ≈ 4V`). The priority queue in `courseOrder` adds a `log V` factor, used only to make the output deterministic.

## Common mistakes

- Marking visited when popping instead of when pushing (duplicates, blow-ups).
- Recursive DFS on large grids (stack overflow).
- Reversing edge direction in prerequisite problems: "a requires b" is an edge b → a.
- Using DFS for shortest paths in unweighted graphs.
- Forgetting disconnected components (loop over all start nodes).

## Interview questions

??? question "Why does BFS find shortest paths in unweighted graphs?"
    It visits nodes in order of distance: all nodes at distance d are dequeued before any at d + 1, so the first time a node is reached is via a shortest path.

??? question "How do you detect a cycle in a directed graph?"
    Kahn's algorithm leaves nodes unprocessed if there is a cycle; or DFS with three colours finds a back edge to a node still on the stack.

## Exercises

1. Rotting oranges: multi-source BFS from all rotten cells at once; return the minutes until all are rotten or -1.
2. Word ladder: fewest one-letter changes from one word to another using a dictionary (BFS over words).

## Summary

Model the problem as nodes and edges, usually with adjacency lists or an implicit grid. BFS gives shortest paths in unweighted graphs; DFS explores connectivity and structure; both are `O(V + E)` and must mark nodes when discovered. Topological sort with Kahn's algorithm orders dependencies and detects cycles.
