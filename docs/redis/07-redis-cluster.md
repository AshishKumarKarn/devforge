---
level: Senior
summary: Redis Cluster's 16,384 hash slots with CRC16, implemented and checked against CLUSTER KEYSLOT on Redis 8.8, hash tags for multi-key operations, MOVED and ASK redirections in a commented diagram, resharding and failover, the gossip bus, and the limits of cluster mode.
objectives:
  - Map keys to slots and design keys for multi-key operations
  - Explain how clients route requests and handle redirections
  - Describe resharding and failover in a cluster
related: [redis/06-replication-and-sentinel.md, hld/04-load-balancing/consistent-hashing.md, hld/00-foundations/05-distributed-fundamentals/03-gossip-protocol.md]
refs: [redis-clusterspec, redis-cluster]
---
# Redis Cluster

Redis Cluster shards data across several primaries, each with replicas, without a proxy. Clients talk directly to the node that owns a key.

## Hash slots

Every key maps to one of **16,384 slots**: `CRC16(key) mod 16384`. Each primary owns ranges of slots. If the key contains a **hash tag**, a non-empty `{...}`, only the tag is hashed, so related keys land in the same slot.

```java title="KeySlot.java"
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Redis Cluster key to slot: CRC16 (XMODEM) of the key, or of its hash tag, modulo 16384. */
public class KeySlot {
    static int crc16(byte[] bytes) {
        int crc = 0;
        for (byte b : bytes) {
            crc ^= (b & 0xFF) << 8;
            for (int i = 0; i < 8; i++)
                crc = (crc & 0x8000) != 0 ? ((crc << 1) ^ 0x1021) & 0xFFFF : (crc << 1) & 0xFFFF;
        }
        return crc;
    }

    static int slot(String key) {
        int open = key.indexOf('{');
        if (open >= 0) {
            int close = key.indexOf('}', open + 1);
            if (close > open + 1) key = key.substring(open + 1, close);   // non-empty tag: hash only the tag
        }
        return crc16(key.getBytes(StandardCharsets.UTF_8)) % 16384;
    }

    public static void main(String[] args) {
        // Expected values were printed by CLUSTER KEYSLOT on Redis 8.8.0.
        Map<String, Integer> observed = new LinkedHashMap<>();
        observed.put("user:1000", 1649); observed.put("user:1001", 5712);
        observed.put("{user:1000}:cart", 1649); observed.put("{user:1000}:orders", 1649);
        observed.put("order:42", 8691); observed.put("foo", 12182);
        observed.put("{}x", 10595); observed.put("a{}b{c}", 7353);
        observed.forEach((k, v) -> System.out.printf("%-20s slot %5d  redis %5d  %s%n", k, slot(k), v, slot(k) == v ? "match" : "MISMATCH"));

        // Three masters with the default even split: 0-5460, 5461-10922, 10923-16383.
        int[] perNode = new int[3];
        for (int i = 0; i < 300_000; i++) { int s = slot("session:" + i); perNode[s <= 5460 ? 0 : s <= 10922 ? 1 : 2]++; }
        System.out.println("300,000 keys over 3 masters: " + Arrays.toString(perNode));
    }
}
```

```text title="Output"
user:1000            slot  1649  redis  1649  match
user:1001            slot  5712  redis  5712  match
{user:1000}:cart     slot  1649  redis  1649  match
{user:1000}:orders   slot  1649  redis  1649  match
order:42             slot  8691  redis  8691  match
foo                  slot 12182  redis 12182  match
{}x                  slot 10595  redis 10595  match
a{}b{c}              slot  7353  redis  7353  match
300,000 keys over 3 masters: [100012, 99977, 100011]
```

- `{user:1000}:cart` and `{user:1000}:orders` share slot 1649 with the plain key `user:1000`, because only the tag text `user:1000` is hashed. `{}x` has an empty tag, so the whole key is hashed; in `a{}b{c}` only the first `{` counts, and it is empty.
- Multi-key commands (`MGET`, `SINTER`, `MULTI` over several keys, Lua scripts with several keys) work only when all keys are in one slot. Otherwise: `CROSSSLOT Keys in request don't hash to the same slot`.
- Use tags per **entity**, not per type: a tag like `{users}` puts every user in one slot and defeats sharding.

## Routing and redirections

```mermaid
sequenceDiagram
    autonumber
    participant C as Client with slot map
    participant A as Node A, slots 0 to 5460
    participant B as Node B, slots 5461 to 10922
    C->>A: GET user:1001, slot 5712
    A-->>C: MOVED 5712 address of B
    Note over C: MOVED is permanent, the client updates its slot map
    C->>B: GET user:1001
    B-->>C: value
    Note over A,B: later, during resharding, slot 5712 migrates from B to node D, keys move one by one
    C->>B: GET user:1001
    B-->>C: ASK 5712 address of D, the key already moved
    C->>C: send ASKING then the command to D, without updating the map
```

- **MOVED** means the slot has a new owner: refresh the map. **ASK** means one key of a slot being migrated is already on the target: retry this command there, once, preceded by `ASKING`.
- Smart clients (Lettuce, Jedis) load the slot map with `CLUSTER SHARDS` and refresh it on MOVED. Spring Boot enables Lettuce's adaptive refresh on MOVED and reconnects by default (`dynamic-refresh-sources` true); enable periodic refresh in production too.

## Failover and the cluster bus

Nodes gossip over a second port (data port + 10000), exchanging pings with slot ownership and failure reports. When a majority of primaries flag a primary as failing for `cluster-node-timeout` (**15 s** by default), one of its replicas wins an election among primaries and takes over its slots. By default the cluster stops accepting writes for a slot range with no available primary (`cluster-require-full-coverage yes`).

## Limits

- One database (no `SELECT`), multi-key operations only within a slot, a key is never split: a huge key stays on one node.
- Pub/sub messages are broadcast to every node; use **sharded pub/sub** (`SSUBSCRIBE`, `SPUBLISH`) in clusters.
- Consistency is the same as replication: asynchronous, so acknowledged writes can be lost on failover.

## Engineering scenario

A team migrated to Redis Cluster and saw `CROSSSLOT` errors from a Lua script that updated `cart:{id}` and `inventory:{sku}` together. Those keys can never share a slot in general. They split the operation: cart updates stayed atomic within `{cart:id}`-tagged keys, and inventory reservation moved to the database, which already owned that invariant.

## Common mistakes

- Hash tags that send everything to one slot.
- Lua scripts or transactions spanning entities.
- Clients without cluster support behind a "cluster" endpoint.
- Plain pub/sub at scale in a cluster.

## Interview questions

??? question "How does Redis Cluster decide where a key lives?"
    CRC16 of the key (or of its first non-empty hash tag) modulo 16,384 gives the slot; each primary owns slot ranges; clients cache the slot map and follow MOVED redirections when it changes.

??? question "Why 16,384 slots and not consistent hashing?"
    A fixed number of slots makes ownership explicit and cheap to gossip (a 2 KB bitmap per node), lets resharding move whole slots, and is enough for up to around 1,000 nodes. Consistent hashing achieves a similar effect with ring positions.

??? question "What is the difference between MOVED and ASK?"
    MOVED: the slot now belongs to another node permanently, update the routing table. ASK: the slot is being migrated and this key is already on the target, retry once there with ASKING, without updating the table.

## Exercises

1. Extend `KeySlot` to simulate moving 1,000 slots from 3 nodes to a 4th. How many of 300,000 keys move?
2. Design keys for a chat service so that a room's messages, members and metadata can be updated atomically.

## Summary

Redis Cluster hashes keys with CRC16 into 16,384 slots owned by primaries; hash tags co-locate related keys; clients route with a slot map and MOVED or ASK redirections. Failover is by election among primaries, consistency is asynchronous, and multi-key operations work only within one slot.
