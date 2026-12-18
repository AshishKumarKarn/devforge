---
level: Senior
priority: critical
summary: Weighted shortest paths with Dijkstra, when to use Bellman-Ford, 0-1 BFS or Floyd-Warshall, union-find with path compression and union by size for connectivity and redundant edges, and minimum spanning trees with Kruskal, with runnable solutions.
objectives:
  - Implement Dijkstra with a priority queue and reconstruct the path
  - Choose the right shortest-path algorithm for weights and graph size
  - Use union-find for dynamic connectivity and Kruskal's MST
related: [dsa/09-graph-traversal-and-topological-sort.md, dsa/08-heaps-and-top-k.md, hld/00-foundations/index.md]
refs: [algs4, cp-algorithms]
---
# Shortest paths, union-find and minimum spanning trees

## Choosing a shortest-path algorithm

| Graph | Algorithm | Time |
|---|---|---|
| unweighted | BFS | `O(V + E)` |
| weights 0 or 1 | 0-1 BFS (deque: 0-edges to the front) | `O(V + E)` |
| non-negative weights | **Dijkstra** with a heap | `O((V + E) log V)` |
| negative weights, no negative cycles | Bellman-Ford (also detects negative cycles) | `O(V · E)` |
| all pairs, small V (≤ ~400) | Floyd-Warshall | `O(V³)` |
| DAG | relax edges in topological order | `O(V + E)` |

## Dijkstra

Keep tentative distances; repeatedly take the unvisited node with the smallest distance from a priority queue and **relax** its edges (`dist[v] = min(dist[v], dist[u] + w)`). With non-negative weights, a node's distance is final when it is popped. Java's `PriorityQueue` has no decrease-key, so push a new entry and **skip stale entries** when popped.

Dijkstra fails with negative edges: a node popped as "final" could later be reached more cheaply.

## Union-find (disjoint set union)

Tracks which elements are in the same group, with two operations: `find(x)` (the group's representative) and `union(a, b)`. With **path compression** and **union by size**, both are effectively constant time (inverse Ackermann). Use it for: connected components as edges arrive, detecting a cycle in an undirected graph (an edge whose ends are already connected), grouping accounts, and Kruskal.

## Minimum spanning tree

The cheapest set of edges connecting all nodes of an undirected weighted graph. **Kruskal**: sort edges by weight and add each one that does not create a cycle (union-find). **Prim**: grow from a node with a heap of crossing edges. Both `O(E log E)`.

```java title="ShortestPaths.java"
import java.util.*;

public class ShortestPaths {
    record Edge(int from, int to, int weight) {}

    static final String NAMES = "ABCDE";

    static void dijkstra(int n, List<Edge> edges, int source) {
        List<List<Edge>> adj = new ArrayList<>();
        for (int i = 0; i < n; i++) adj.add(new ArrayList<>());
        for (Edge e : edges) { adj.get(e.from()).add(e); adj.get(e.to()).add(new Edge(e.to(), e.from(), e.weight())); }  // undirected

        int[] dist = new int[n], prev = new int[n];
        Arrays.fill(dist, Integer.MAX_VALUE); Arrays.fill(prev, -1);
        dist[source] = 0;
        PriorityQueue<int[]> pq = new PriorityQueue<>(Comparator.comparingInt((int[] a) -> a[1]));   // {node, dist}
        pq.add(new int[]{source, 0});
        while (!pq.isEmpty()) {
            int[] top = pq.poll();
            int u = top[0];
            if (top[1] > dist[u]) continue;                              // stale entry
            for (Edge e : adj.get(u)) {
                int nd = dist[u] + e.weight();
                if (nd < dist[e.to()]) { dist[e.to()] = nd; prev[e.to()] = u; pq.add(new int[]{e.to(), nd}); }
            }
        }
        for (int v = 0; v < n; v++) {
            Deque<Character> path = new ArrayDeque<>();
            for (int x = v; x != -1; x = prev[x]) path.push(NAMES.charAt(x));
            System.out.println("  " + NAMES.charAt(source) + " -> " + NAMES.charAt(v) + ": " + dist[v] + "  via " + path);
        }
    }

    static final class UnionFind {
        final int[] parent, size; int components;
        UnionFind(int n) { parent = new int[n]; size = new int[n]; components = n; for (int i = 0; i < n; i++) { parent[i] = i; size[i] = 1; } }
        int find(int x) { while (parent[x] != x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; }   // path halving
        boolean union(int a, int b) {
            int ra = find(a), rb = find(b);
            if (ra == rb) return false;                                  // already connected
            if (size[ra] < size[rb]) { int t = ra; ra = rb; rb = t; }
            parent[rb] = ra; size[ra] += size[rb]; components--;
            return true;
        }
    }

    static int[] redundantConnection(int[][] edges) {
        UnionFind uf = new UnionFind(edges.length + 1);
        for (int[] e : edges) if (!uf.union(e[0], e[1])) return e;
        return new int[0];
    }

    static int kruskal(int n, List<Edge> edges, List<String> chosen) {
        List<Edge> sorted = new ArrayList<>(edges);
        sorted.sort(Comparator.comparingInt(Edge::weight));
        UnionFind uf = new UnionFind(n);
        int total = 0;
        for (Edge e : sorted)
            if (uf.union(e.from(), e.to())) { total += e.weight(); chosen.add("" + NAMES.charAt(e.from()) + NAMES.charAt(e.to()) + "(" + e.weight() + ")"); }
        return total;
    }

    public static void main(String[] args) {
        int A = 0, B = 1, C = 2, D = 3, E = 4;
        List<Edge> edges = List.of(new Edge(A, B, 4), new Edge(A, C, 2), new Edge(C, B, 1), new Edge(B, D, 5),
                                   new Edge(C, D, 8), new Edge(C, E, 10), new Edge(D, E, 2));
        System.out.println("Dijkstra from A:");
        dijkstra(5, edges, A);

        System.out.println("redundant connection in [[1,2],[1,3],[2,3]] = " + Arrays.toString(redundantConnection(new int[][]{{1, 2}, {1, 3}, {2, 3}})));
        UnionFind uf = new UnionFind(6);
        uf.union(0, 1); uf.union(1, 2); uf.union(3, 4);
        System.out.println("components after unions 0-1, 1-2, 3-4 among 6 nodes = " + uf.components + "; 0 and 2 connected: " + (uf.find(0) == uf.find(2)));

        List<String> chosen = new ArrayList<>();
        System.out.println("Kruskal MST weight = " + kruskal(5, edges, chosen) + " using " + chosen);
    }
}
```

```text title="Output"
Dijkstra from A:
  A -> A: 0  via [A]
  A -> B: 3  via [A, C, B]
  A -> C: 2  via [A, C]
  A -> D: 8  via [A, C, B, D]
  A -> E: 10  via [A, C, B, D, E]
redundant connection in [[1,2],[1,3],[2,3]] = [2, 3]
components after unions 0-1, 1-2, 3-4 among 6 nodes = 3; 0 and 2 connected: true
Kruskal MST weight = 10 using [CB(1), AC(2), DE(2), BD(5)]
```

Note how Dijkstra reaches B through C (2 + 1 = 3) rather than directly (4), and the MST skips the A-B edge because A and B are already connected when it comes up.

## Common mistakes

- Dijkstra with negative weights.
- Not skipping stale heap entries (correct but slow) or marking nodes final when pushed (wrong).
- `dist[u] + w` overflow when `dist[u]` is `Integer.MAX_VALUE`: check reachability or use `long`.
- Union-find without path compression or union by size: chains make operations `O(n)`.
- Using union-find for directed graph cycles (it only works for undirected connectivity).

## Interview questions

??? question "Why does Dijkstra fail with negative edge weights?"
    It finalises a node when popped, assuming no later path can be cheaper. A negative edge discovered later can make a cheaper path to an already-finalised node.

??? question "What makes union-find nearly constant time?"
    Path compression flattens trees during find, and union by size or rank keeps trees shallow; together the amortised cost is the inverse Ackermann function, below 5 for any practical n.

??? question "Kruskal or Prim?"
    Kruskal for sparse graphs given as edge lists (sort plus union-find); Prim with a heap for dense graphs or adjacency lists. Both O(E log E).

## Exercises

1. Network delay time: given directed weighted edges and a start node, return the time for a signal to reach all nodes, or -1 (Dijkstra, then the maximum distance).
2. Cheapest flight within k stops (Bellman-Ford limited to k + 1 rounds, or BFS by stops).

## Summary

Pick the shortest-path algorithm by weights: BFS for none, 0-1 BFS for 0/1, Dijkstra for non-negative, Bellman-Ford for negative, Floyd-Warshall for all pairs on small graphs. Implement Dijkstra with a heap and stale-entry skipping. Union-find with path compression and union by size answers connectivity in near-constant time and powers Kruskal's minimum spanning tree.
