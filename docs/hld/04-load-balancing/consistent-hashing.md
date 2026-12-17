---
level: Senior
priority: critical
objectives:
  - Quantify what modulo hashing costs when nodes change
  - Implement a hash ring with virtual nodes
  - Compare rings, hash slots and rendezvous hashing
prereqs: [hld/04-load-balancing/index.md]
related: [hld/06-databases/replication-sharding.md, hld/05-caching/redis.md, core-java/07-collections/sorted-and-heaps.md]
refs: [dynamo, redis-clusterspec, maglev, envoy-lb]
---
# Consistent hashing

## The problem

Ten cache nodes, key on node `hash(key) % 10`. One fails. Now it is `% 9`, and a key stays in place only if both remainders agree, which is about **10%** of keys. So 90% of the cache is suddenly useless, and the database receives everything at once. The failure of one node becomes the failure of the system.

**Goal**: when a node joins or leaves, only about 1/n of the keys should move.

## The ring

Place nodes *and* keys on a circle of hash values. A key belongs to the first node clockwise.

![Consistent hash ring with three nodes and keys moving only from the failed node](../../assets/diagrams/hash-ring.svg)

If node B disappears, only keys between A and B move, and they go to C. All others stay.

Two weaknesses of the simple ring: with few nodes the arcs are very uneven, and a failed node's entire load falls on **one** neighbour, which may then fail as well.

**Virtual nodes** solve both: each server occupies 100 to 200 positions. Arcs even out, and a failure spreads over all others. Different capacities are expressed by different numbers of positions.

```java title="HashRing.java"
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;

public class HashRing {
    private final NavigableMap<Long, String> ring = new TreeMap<>();
    private final int vnodes;
    public HashRing(int vnodes) { this.vnodes = vnodes; }

    public void add(String node) { for (int i = 0; i < vnodes; i++) ring.put(hash(node + "#" + i), node); }
    public void remove(String node) { for (int i = 0; i < vnodes; i++) ring.remove(hash(node + "#" + i)); }
    public String locate(String key) {
        var e = ring.ceilingEntry(hash(key));
        return (e != null ? e : ring.firstEntry()).getValue();          // wrap around
    }
    static long hash(String s) {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
            return java.nio.ByteBuffer.wrap(d).getLong();
        } catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    public static void main(String[] args) {
        for (int v : new int[] {1, 200}) {
            var ring = new HashRing(v);
            for (int n = 0; n < 10; n++) ring.add("node" + n);
            int keys = 100_000, moved = 0, movedMod = 0;
            var load = new TreeMap<String, Integer>();
            String[] before = new String[keys];
            for (int k = 0; k < keys; k++) load.merge(before[k] = ring.locate("k" + k), 1, Integer::sum);
            ring.remove("node3");
            for (int k = 0; k < keys; k++) {
                if (!ring.locate("k" + k).equals(before[k])) moved++;
                long h = hash("k" + k);
                if (Math.floorMod(h, 10) != Math.floorMod(h, 9)) movedMod++;
            }
            System.out.printf("vnodes=%d max/avg load=%.2f moved=%.1f%% (modulo: %.1f%%)%n", v,
                Collections.max(load.values()) / (keys / 10.0), 100.0 * moved / keys, 100.0 * movedMod / keys);
        }
    }
}
```

```text title="Output"
vnodes=1 max/avg load=2.44 moved=0.4% (modulo: 89.9%)
vnodes=200 max/avg load=1.12 moved=9.8% (modulo: 89.9%)
```

Read both lines. With a single position per node, one server carried 2.44 times the average, and `node3` happened to own only 0.4% of the keys. With 200 positions, the maximum is 12% above average, and removing one of ten nodes moved about a tenth of the keys. Modulo moved nearly everything.

## Alternatives

| Method | Idea | Advantage | Used by, for example |
|---|---|---|---|
| **Hash slots** | fixed number of slots, table slot → node | explicit control, simple moves | Redis Cluster with 16,384 slots |
| Fixed partitions | many partitions from the start, assign whole ones | simple rebalancing | Kafka, Elasticsearch |
| Rendezvous (HRW) | highest `hash(key, node)` wins | no structure, good for replicas | small node counts, O(n) per lookup |
| Jump hash | computed, no memory | perfect balance | only adding or removing at the end |
| Maglev | lookup table | O(1), very even | load balancers |

The practical lesson: **add a level of indirection**. `key → partition` never changes; `partition → node` changes when needed. Most modern databases use that rather than a pure ring.

## Hot keys remain

Consistent hashing distributes *keys*, not *load*. If one key gets 30% of traffic, its node is overloaded, whatever the ring looks like. Solutions: local cache in the application, replicate the key under `key#1..key#n` and read at random, or **bounded loads**: when a node reaches c times the average, pass on to the next.

## Interview questions

??? question "How many keys move when an eleventh node joins ten?"
    About 1/11, or 9%. They all go to the new node, a little from each existing one if you use virtual nodes. With modulo it would be about 91%.

??? question "How are replicas placed on a ring?"
    On the next N *different physical* nodes clockwise, skipping virtual nodes of the same server, ideally in different zones. That list is the preference list in the Dynamo paper.

??? question "Why does Redis Cluster use slots and not a ring?"
    An explicit table can be moved in small portions, inspected and weighted by hand. Each node knows the complete map and redirects clients. A ring derives ownership from hash values, which offers less control.

## Exercises

1. Give one node double weight in the program and check its share.
2. Extend `locate` to return three replicas in different zones.

## Summary

Modulo moves almost everything, a ring moves 1/n. Virtual nodes even out and spread failures. Fixed partitions with an assignment table are the most practical variant. Hot keys need separate treatment.
