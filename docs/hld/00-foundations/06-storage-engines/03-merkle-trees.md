---
level: Senior
summary: Hash trees that find differences between large data sets by comparing a few hashes, with anti-entropy repair code.
objectives:
  - Build a Merkle tree and explain why the root hash summarises all data
  - Use Merkle trees to find divergent ranges between replicas with few comparisons
  - Name systems that rely on Merkle trees and what they use them for
related: [hld/00-foundations/07-replication/05-leaderless-quorums-and-partial-writes.md, hld/14-famous-system-designs/dropbox.md, hld/00-foundations/06-storage-engines/05-bloom-filters.md]
refs: [dynamo, cassandra-repair, ddia]
---
# Merkle trees

## The problem

Two replicas each hold 500 GB. Some writes reached one and not the other. How do you find the differences without sending 500 GB over the network? Comparing a single hash of everything tells you *whether* they differ, not *where*.

## The structure

A **Merkle tree** (Ralph Merkle, 1979) is a tree of hashes:

- Each **leaf** is the hash of one block of data (a key range, a file chunk, a transaction).
- Each **inner node** is the hash of its children's hashes concatenated.
- The **root hash** therefore depends on every byte of data. Change one byte and the leaf, every ancestor and the root change.

```mermaid
flowchart TB
    R["root = H(H01 + H23)"] --> H01["H01 = H(H0 + H1)"]
    R --> H23["H23 = H(H2 + H3)"]
    H01 --> H0["H0 = H(block 0)"]
    H01 --> H1["H1 = H(block 1)"]
    H23 --> H2["H2 = H(block 2)"]
    H23 --> H3["H3 = H(block 3): differs"]
    style H3 stroke:#ff6b81
    style H23 stroke:#ff6b81
    style R stroke:#ff6b81
```

**Finding differences**: compare roots. If equal, the replicas are identical. If not, compare the two children and descend only into the subtrees whose hashes differ. With B blocks and d differing blocks, you compare roughly d × log₂(B) hashes instead of B blocks.

**Proving membership**: to prove that block 3 belongs to a tree with a known root, you only need the hashes of its siblings on the path (H2 and H01): log₂(B) hashes. This **Merkle proof** is how Bitcoin light clients verify transactions and how Certificate Transparency logs prove a certificate is included.

## Where it is used

| System | Use |
|---|---|
| Dynamo, Cassandra, Riak | **anti-entropy repair**: replicas exchange Merkle trees per key range and stream only differing ranges |
| Git | commits, trees and blobs are addressed by hash; equal subtrees are shared, `git fetch` transfers only missing objects |
| ZFS, Btrfs | checksums in parent pointers detect silent corruption on read |
| Bitcoin, Ethereum | block headers carry a Merkle root of transactions |
| Certificate Transparency | append-only, publicly auditable logs with inclusion and consistency proofs |
| IPFS, content-addressed storage | data addressed by hash; deduplication and integrity checking |

## Anti-entropy repair in code

```java title="MerkleSync.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

public class MerkleSync {
    static byte[] sha256(byte[]... parts) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            for (byte[] p : parts) md.update(p);
            return md.digest();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /** levels.get(0) holds the leaf hashes, the last level holds the root. */
    static List<byte[][]> build(List<String> blocks) {
        byte[][] level = blocks.stream().map(b -> sha256(b.getBytes(StandardCharsets.UTF_8))).toArray(byte[][]::new);
        List<byte[][]> levels = new ArrayList<>();
        levels.add(level);
        while (level.length > 1) {
            byte[][] up = new byte[(level.length + 1) / 2][];
            for (int i = 0; i < up.length; i++)
                up[i] = sha256(level[2 * i], level[Math.min(2 * i + 1, level.length - 1)]);
            levels.add(up);
            level = up;
        }
        return levels;
    }

    static int compared = 0;

    static void diff(List<byte[][]> a, List<byte[][]> b, int depth, int index, List<Integer> out) {
        compared++;
        if (Arrays.equals(a.get(depth)[index], b.get(depth)[index])) return;   // identical subtree: skip it
        if (depth == 0) { out.add(index); return; }
        diff(a, b, depth - 1, 2 * index, out);
        if (2 * index + 1 < a.get(depth - 1).length) diff(a, b, depth - 1, 2 * index + 1, out);
    }

    static String hex(byte[] h) { return HexFormat.of().formatHex(h).substring(0, 12); }

    public static void main(String[] args) {
        List<String> replicaA = new ArrayList<>();
        for (int i = 0; i < 8; i++) replicaA.add("rows " + i * 1000 + ".." + (i * 1000 + 999) + " v1");
        List<String> replicaB = new ArrayList<>(replicaA);
        replicaB.set(5, "rows 5000..5999 v2");                 // a write replica A missed

        List<byte[][]> a = build(replicaA), b = build(replicaB);
        int top = a.size() - 1;
        System.out.println("root A " + hex(a.get(top)[0]) + "  root B " + hex(b.get(top)[0]));
        List<Integer> ranges = new ArrayList<>();
        diff(a, b, top, 0, ranges);
        int total = a.stream().mapToInt(l -> l.length).sum();
        System.out.println("hashes compared: " + compared + " of " + total + ", ranges to repair: " + ranges);
    }
}
```

```text title="Output"
root A 9f61ed2352aa  root B 0d4449f0ae66
hashes compared: 7 of 15, ranges to repair: [5]
```

Only one range in eight is transferred. With 2^20 ranges and one difference, the walk compares about 41 hashes instead of a million.

## Design issues

- **Leaf granularity** trades tree size against repair precision: large leaves mean a single changed key forces a whole range to be streamed (Cassandra's over-streaming problem).
- **Building the tree** requires reading all data (a validation compaction in Cassandra), which is expensive; incremental repair limits it to data written since the last repair.
- Both sides must use the **same partitioning** of the key space, or hashes are not comparable.
- A tree must be **rebuilt or updated** as data changes; comparing a stale tree finds stale differences.

## Common mistakes

- Running anti-entropy repair too rarely in a leaderless store, so deleted data comes back after tombstones expire.
- Using a non-cryptographic hash where an adversary could forge collisions (blockchains, transparency logs).
- Very coarse leaves on large tables, which turns small differences into huge transfers.

## Interview questions

??? question "How does a Merkle tree find the differences between two replicas efficiently?"
    Compare root hashes; if they differ, recursively compare children and descend only into differing subtrees. With d differences among B blocks, this is about d × log B hash comparisons, and only the differing blocks are transferred. **Follow-up:** "Where is this used?" Dynamo, Cassandra and Riak anti-entropy repair.

??? question "What is a Merkle proof?"
    The sibling hashes along the path from a leaf to the root. With them, anyone who trusts the root can verify that a block is in the tree using log B hashes, without the rest of the data.

## Exercises

1. Change `MerkleSync` so that replica B differs in ranges 1 and 5. How many hashes are compared?
2. Implement a Merkle proof: return the sibling hashes for leaf 5 and verify them against the root.

## Summary

A Merkle tree hashes blocks and then hashes of hashes up to a root that fingerprints all data. Comparing trees top-down locates differences with a logarithmic number of comparisons, which makes replica repair, sync and integrity proofs cheap.
