---
level: Senior
priority: critical
summary: Why modulo hashing fails, the hash ring with virtual nodes, rendezvous (highest random weight) hashing, with code and measurements.
objectives:
  - Explain why hash mod N reshuffles almost every key when N changes
  - Implement consistent hashing with virtual nodes and rendezvous hashing
  - Compare the two on balance, movement, lookup cost and replication
related: [hld/04-load-balancing/consistent-hashing.md, hld/06-databases/replication-sharding.md, hld/00-foundations/07-replication/01-replication-overview.md]
refs: [dynamo, maglev, rendezvous, ddia]
---
# Consistent hashing and rendezvous hashing

## The problem

We have K keys (cache entries, user records) and N nodes. The obvious assignment is `node = hash(key) mod N`. It balances well, but when N changes (a node is added, removes or fails), almost every key moves: going from 4 to 5 nodes keeps a key in place only if `h mod 4 = h mod 5`, which is true for about 1 in 5 keys. **Around 80% of keys move.** For a cache that means a sudden wave of misses; for a database, moving most of the data.

**Goal**: when a node is added or removed, only about **K / N** keys should move, the minimum possible, and only to or from the changed node.

## Consistent hashing: the ring

Introduced by Karger and others (1997) for web caching, and made famous by Amazon's Dynamo (2007).

1. Hash both **nodes** and **keys** onto the same circular space, for example 0 to 2^64 − 1.
2. A key belongs to the **first node clockwise** from its position.
3. Adding a node takes over only the keys between it and its predecessor; removing one gives its keys to its successor.

![Hash ring with nodes and virtual nodes](../../../assets/diagrams/hash-ring.svg)

**Virtual nodes.** With one position per node, the arcs are uneven: one node may own 40% of the ring and another 10%. Giving each physical node many positions (virtual nodes, typically 100 to 256) evens out the load, lets stronger machines take more vnodes, and spreads a failed node's keys over many survivors instead of one.

**Replication on the ring.** For replication factor 3, store the key on the first three **distinct physical** nodes clockwise (Dynamo's "preference list"), skipping vnodes belonging to a node already chosen. Ideally, also choose nodes in different zones.

**Lookup** is a binary search in a sorted array or tree of positions: O(log(N × vnodes)).

## Rendezvous hashing (highest random weight)

Introduced by Thaler and Ravishankar (1996). For each key, compute a score for **every** node, `score = hash(node, key)`, and choose the node with the **highest** score.

```mermaid
flowchart LR
    K["key user:42"] --> A["hash(A, key) = 0.31"]
    K --> B["hash(B, key) = 0.87: highest, wins"]
    K --> C["hash(C, key) = 0.55"]
    K --> D["hash(D, key) = 0.12"]
```

- **Adding a node**: the new node wins only for the keys where its score is the new maximum, about K / (N + 1) of them, taken evenly from all nodes.
- **Removing a node**: only its keys move, each to the node with its *second* highest score, which is effectively random, so the load spreads evenly without virtual nodes.
- **Replication**: take the top R scores. That gives R distinct nodes with no extra logic.
- **Weights**: weighted variants exist (for example scoring with `−weight / ln(hash)`).
- **Cost**: O(N) hashes per lookup. Fine for tens to hundreds of nodes; for thousands, use a hierarchy (pick a group, then a node) or a ring.

## Measured comparison

The program below assigns 100,000 keys to 4 nodes with modulo hashing, a ring with 1 vnode per node, a ring with 200 vnodes per node, and rendezvous hashing. It then adds a fifth node and counts how many keys moved.

```java title="HashingDemo.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.function.BiFunction;

public class HashingDemo {
    static long hash(String s) {
        try {
            byte[] d = MessageDigest.getInstance("MD5").digest(s.getBytes(StandardCharsets.UTF_8));
            long h = 0;
            for (int i = 0; i < 8; i++) h = (h << 8) | (d[i] & 0xff);
            return h;
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /** Consistent hashing: nodes own the arc ending at each of their virtual-node positions. */
    static final class Ring {
        private final TreeMap<Long, String> ring = new TreeMap<>();
        Ring(List<String> nodes, int vnodes) {
            for (String n : nodes)
                for (int i = 0; i < vnodes; i++) ring.put(hash(n + "#" + i), n);
        }
        String nodeFor(String key) {
            Map.Entry<Long, String> e = ring.ceilingEntry(hash(key));
            return (e != null ? e : ring.firstEntry()).getValue();      // wrap around the ring
        }
    }

    /** Rendezvous hashing: every node gets a score for the key, the highest wins. */
    static String rendezvous(String key, List<String> nodes) {
        String best = null;
        long bestScore = 0;
        for (String n : nodes) {
            long score = hash(n + "|" + key);
            if (best == null || Long.compareUnsigned(score, bestScore) > 0) { best = n; bestScore = score; }
        }
        return best;
    }

    static String modulo(String key, List<String> nodes) {
        return nodes.get((int) Long.remainderUnsigned(hash(key), nodes.size()));
    }

    static void report(String name, BiFunction<String, List<String>, String> place) {
        List<String> four = List.of("A", "B", "C", "D");
        List<String> five = List.of("A", "B", "C", "D", "E");
        Map<String, Integer> load = new TreeMap<>();
        int moved = 0, keys = 100_000;
        for (int i = 0; i < keys; i++) {
            String key = "key-" + i;
            String before = place.apply(key, four);
            load.merge(before, 1, Integer::sum);
            if (!before.equals(place.apply(key, five))) moved++;
        }
        StringBuilder sb = new StringBuilder();
        load.forEach((n, c) -> sb.append(String.format(" %s=%4.1f%%", n, 100.0 * c / keys)));
        System.out.printf("%-22s load:%s | moved when E added: %4.1f%%%n", name, sb, 100.0 * moved / keys);
    }

    public static void main(String[] args) {
        report("modulo N", HashingDemo::modulo);
        report("ring, 1 vnode/node", (k, nodes) -> new Ring(nodes, 1).nodeFor(k));
        Map<List<String>, Ring> cache = new HashMap<>();
        report("ring, 200 vnodes/node", (k, nodes) -> cache.computeIfAbsent(nodes, n -> new Ring(n, 200)).nodeFor(k));
        report("rendezvous", HashingDemo::rendezvous);
        System.out.println("ideal movement when going from 4 to 5 nodes: 20.0%");
    }
}
```

```text title="Output"
modulo N               load: A=24.7% B=25.2% C=25.0% D=25.1% | moved when E added: 80.2%
ring, 1 vnode/node     load: A= 3.1% B= 1.4% C=40.0% D=55.5% | moved when E added: 17.3%
ring, 200 vnodes/node  load: A=26.6% B=26.9% C=26.2% D=20.3% | moved when E added: 18.6%
rendezvous             load: A=24.8% B=25.1% C=25.2% D=24.9% | moved when E added: 20.0%
ideal movement when going from 4 to 5 nodes: 20.0%
```

Read the output: modulo hashing moves about 80% of keys. Both consistent schemes move close to the ideal 20%. The ring with one position per node is badly unbalanced (one node owns over half the keys); 200 virtual nodes bring every node to within a few points of 25%, and rendezvous hashing is almost perfectly balanced without any virtual nodes. (The 1-vnode ring is rebuilt per key in this demo for brevity; real code builds it once.)

## Comparison

| | Modulo | Ring with virtual nodes | Rendezvous (HRW) |
|---|---|---|---|
| Keys moved on change | almost all | ≈ K / N | ≈ K / N |
| Balance | good | good with enough vnodes | good by construction |
| Lookup cost | O(1) | O(log(N·V)) | O(N) |
| Memory | none | N × V positions | node list only |
| Replica choice | awkward | walk clockwise, skip duplicate physical nodes | top R scores |
| Failed node's load | n/a | spread over many nodes with vnodes | spread evenly |
| Used by | simple sharding | Dynamo, Cassandra, Riak, many caches | some CDNs and caches, Kafka-style assignment tools, load balancers |

Google's **Maglev** load balancer uses a different technique, a lookup table filled from per-backend permutations, which gives O(1) lookups, near-perfect balance and small disruption. **Jump consistent hashing** (Lamping and Veach, 2014) needs no memory and is O(log N), but only supports adding or removing nodes at the end of a numbered list.

## Engineering scenario

A cache tier of 12 memcached nodes used `hash mod 12`. Adding a 13th node during a traffic peak invalidated about 92% of the cache in an instant, and the database behind it fell over. The client library was switched to a ring with 160 vnodes per node. The next expansion moved about 7% of keys (1/13) and the hit rate dipped by a few points for a minute.

## Common mistakes

- Too few virtual nodes, then wondering why one node is hot.
- Hot **keys** are not fixed by any hashing scheme; a celebrity key needs replication or splitting.
- Choosing replicas as "next three vnodes" without skipping vnodes of the same physical node or zone.
- Changing the hash function or vnode naming during a rollout, which moves everything.

## Interview questions

??? question "Why is consistent hashing better than hash mod N?"
    With mod N, changing N moves almost every key. With consistent hashing only the keys in the arc gained or lost by the changed node move, about K/N. **Follow-up:** "Why virtual nodes?" To even out arc sizes, weight nodes by capacity and spread a failed node's load across many nodes.

??? question "What is rendezvous hashing, and when would you prefer it?"
    Each key picks the node with the highest hash(node, key). It moves the minimum number of keys, balances without vnodes and gives replicas as the top R scores. Its cost is O(N) per lookup, so it suits tens to hundreds of nodes, or a two-level hierarchy.

??? question "How does Dynamo place replicas on the ring?"
    A key's coordinator is the first node clockwise; the key is replicated to the next N − 1 distinct physical nodes clockwise, forming the preference list.

## Exercises

1. Extend `HashingDemo` to remove node B instead of adding E. Which nodes receive B's keys under each scheme?
2. Add weights: node A has twice the capacity. Implement it for the ring (more vnodes) and for rendezvous.

## Summary

Modulo hashing moves almost everything when the node count changes. The ring with virtual nodes and rendezvous hashing both move only about K/N keys. The ring gives O(log n) lookups and needs vnodes for balance; rendezvous is balanced and replica-friendly but costs O(N) per lookup.
