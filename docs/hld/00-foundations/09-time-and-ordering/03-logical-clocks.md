---
level: Senior
priority: critical
summary: Happens-before, Lamport clocks, vector clocks, version vectors and hybrid logical clocks, with runnable code.
objectives:
  - Define the happens-before relation and concurrency
  - Implement Lamport and vector clocks and explain what each can and cannot tell you
  - Explain version vectors for detecting concurrent writes to replicated data
prereqs: [hld/00-foundations/09-time-and-ordering/01-physical-clocks.md]
related: [hld/00-foundations/09-time-and-ordering/04-event-ordering.md, hld/00-foundations/07-replication/06-multi-leader-and-conflicts.md, hld/07-distributed-systems/clocks.md]
refs: [lamport, dynamo, ddia]
---
# Logical clocks: Lamport, vector clocks and version vectors

## Happens-before

Leslie Lamport's 1978 paper "Time, Clocks, and the Ordering of Events in a Distributed System" defined the relation that matters: **a → b** (a *happened before* b) if:

1. a and b are on the same process and a comes first; or
2. a is the sending of a message and b is its receipt; or
3. there is c with a → c and c → b (transitivity).

If neither a → b nor b → a, the events are **concurrent** (a ∥ b): neither could have influenced the other. Concurrency is about **information flow**, not about wall-clock time.

## Lamport clocks

Each process keeps a counter L:

- before each local event or send: `L = L + 1`; a message carries L;
- on receive: `L = max(L, received L) + 1`.

**Guarantee**: if a → b, then L(a) < L(b). Ties are broken by process ID to get a **total order** consistent with causality, which is enough for things like mutual exclusion and totally ordered logs.

**Limit**: the converse is false. L(a) < L(b) does **not** mean a → b; they may be concurrent. A Lamport clock cannot detect concurrency.

## Vector clocks

Each of n processes keeps a vector V of n counters:

- before each local event or send: `V[self] += 1`; a message carries V;
- on receive: `V[i] = max(V[i], received[i])` for every i, then `V[self] += 1`.

Compare two vectors: **a → b** if V(a) ≤ V(b) in every position and differs in at least one; **concurrent** if each is greater in some position. Vector clocks capture happens-before **exactly**, at the cost of n counters per event.

```mermaid
sequenceDiagram
    participant P0
    participant P1
    participant P2
    Note over P0: a [1,0,0]
    Note over P1: c [0,1,0]
    Note over P2: f [0,0,1]
    P0->>P1: b [2,0,0] sends m1
    Note over P1: d [2,2,0] receives m1
    P1->>P2: e [2,3,0] sends m2
    Note over P2: g [2,3,2] receives m2
```

## Both clocks in code

```java title="LogicalClocks.java"
import java.util.*;

public class LogicalClocks {
    static final int N = 3;
    record Event(String name, int process, int lamport, int[] vector) {}

    static final int[] lamport = new int[N];
    static final int[][] vector = new int[N][N];
    static final Map<String, Event> events = new LinkedHashMap<>();

    static Event record(String name, int p) {
        Event e = new Event(name, p, lamport[p], vector[p].clone());
        events.put(name, e);
        return e;
    }

    /** A local event or a send: tick both clocks. A sent message carries the event's timestamps. */
    static Event tick(String name, int p) {
        lamport[p]++;
        vector[p][p]++;
        return record(name, p);
    }

    static Event receive(String name, int p, Event message) {
        lamport[p] = Math.max(lamport[p], message.lamport()) + 1;
        for (int i = 0; i < N; i++) vector[p][i] = Math.max(vector[p][i], message.vector()[i]);
        vector[p][p]++;
        return record(name, p);
    }

    static String relation(int[] a, int[] b) {
        boolean aLeB = true, bLeA = true;
        for (int i = 0; i < N; i++) {
            if (a[i] > b[i]) aLeB = false;
            if (b[i] > a[i]) bLeA = false;
        }
        if (aLeB && !bLeA) return "happened before";
        if (bLeA && !aLeB) return "happened after";
        return aLeB ? "same event" : "concurrent";
    }

    public static void main(String[] args) {
        tick("a", 0);
        Event m1 = tick("b", 0);          // P0 sends m1 to P1
        tick("c", 1);
        receive("d", 1, m1);
        Event m2 = tick("e", 1);          // P1 sends m2 to P2
        tick("f", 2);
        receive("g", 2, m2);

        events.values().forEach(e -> System.out.printf("%s on P%d  Lamport=%d  vector=%s%n",
                e.name(), e.process(), e.lamport(), Arrays.toString(e.vector())));
        for (String[] pair : new String[][] {{"a", "g"}, {"c", "f"}, {"f", "e"}, {"c", "d"}}) {
            Event x = events.get(pair[0]), y = events.get(pair[1]);
            System.out.printf("%s vs %s: Lamport %d vs %d | vector clocks: %s %s%n",
                    x.name(), y.name(), x.lamport(), y.lamport(), x.name() + " " + relation(x.vector(), y.vector()), y.name());
        }
    }
}
```

```text title="Output"
a on P0  Lamport=1  vector=[1, 0, 0]
b on P0  Lamport=2  vector=[2, 0, 0]
c on P1  Lamport=1  vector=[0, 1, 0]
d on P1  Lamport=3  vector=[2, 2, 0]
e on P1  Lamport=4  vector=[2, 3, 0]
f on P2  Lamport=1  vector=[0, 0, 1]
g on P2  Lamport=5  vector=[2, 3, 2]
a vs g: Lamport 1 vs 5 | vector clocks: a happened before g
c vs f: Lamport 1 vs 1 | vector clocks: c concurrent f
f vs e: Lamport 1 vs 4 | vector clocks: f concurrent e
c vs d: Lamport 1 vs 3 | vector clocks: c happened before d
```

Look at `f vs e`: Lamport says 1 < 4, which might suggest f came first, but the vector clocks show they are concurrent: no message connects them. Only vector clocks reveal this.

## Version vectors

A **version vector** applies the same idea to **replicated data** rather than to processes' events. Each value stored in a replicated database carries a vector with one counter **per replica** (not per client), counting the updates each replica has coordinated for that key.

| Comparison of two versions | Meaning | Action |
|---|---|---|
| A ≤ B everywhere | B is a newer version that already includes A | keep B, discard A |
| B ≤ A everywhere | A is newer | keep A |
| neither | **concurrent writes** (a conflict) | keep both as siblings, or merge |

Example, a shopping cart with replicas X and Y:

| Step | Event | Version vector | Stored versions |
|---|---|---|---|
| 1 | add "book" on X | {X:1} | [book] |
| 2 | add "pen" on X, client had seen {X:1} | {X:2} | [book, pen] (replaces step 1) |
| 3 | add "lamp" on Y, client had seen {X:1} only | {X:1, Y:1} | concurrent with {X:2}: keep both siblings |
| 4 | client reads both, merges, writes on X | {X:3, Y:1} | [book, pen, lamp] supersedes both |

Amazon's Dynamo paper describes using vector clocks this way for its shopping cart, with the application merging siblings. Riak uses **dotted version vectors**, a refinement that avoids false conflicts when many clients write through the same replica.

**Version vector versus vector clock**: a vector clock orders *events* across processes; a version vector tracks *versions of a data item* across replicas. The mechanics are similar; the use and the size (number of replicas versus number of processes) differ.

## Hybrid logical clocks

**HLC** (Kulkarni and others, 2014) combines a physical timestamp with a logical counter. It stays close to wall-clock time (useful for humans and for snapshot reads "as of time T") while preserving Lamport's guarantee that causally later events have larger timestamps. CockroachDB and YugabyteDB use hybrid logical clocks.

## Common mistakes

- Using Lamport timestamps to detect conflicts: they cannot identify concurrency.
- Vector clocks with an entry per client, which grow without bound; use per-replica version vectors and prune carefully.
- Treating concurrency as "at the same time": concurrency means no causal link, even if seconds apart.

## Interview questions

??? question "What is the difference between Lamport clocks and vector clocks?"
    Lamport clocks are a single counter: if a → b then L(a) < L(b), but not the reverse, so they cannot detect concurrency. They give a total order consistent with causality. Vector clocks keep one counter per process and characterise happens-before exactly, including concurrency, at the cost of size. **Follow-up:** "When is a Lamport clock enough?" When you only need a total order consistent with causality, for example in a replicated log or mutual exclusion.

??? question "What is a version vector, and how does it detect conflicts?"
    A per-replica counter vector attached to each version of a value. If one vector dominates the other, that version supersedes it; if neither dominates, the writes were concurrent and must be merged or kept as siblings.

??? question "Why not use wall-clock timestamps to order events?"
    Clocks are skewed and can jump; a causally later event can get an earlier timestamp, and concurrent events get an arbitrary order. Last-write-wins on such timestamps silently loses writes.

## Exercises

1. Extend `LogicalClocks` with a message from P2 to P0 after g. Which earlier events now happen before the receipt?
2. Implement version-vector comparison and replay the shopping-cart table.

## Summary

Happens-before is the causal order. Lamport clocks give a total order consistent with it but cannot detect concurrency; vector clocks capture it exactly; version vectors apply it to replicated data to detect conflicting writes; hybrid logical clocks keep timestamps close to real time while respecting causality.
