---
level: Senior
summary: How Redis survives restarts, RDB snapshots with fork and copy-on-write, the append-only file with its fsync policies and rewrite, the hybrid format, observed defaults on Redis 8.8, a runnable model of how many acknowledged writes each setting loses in a power failure, and when Redis should not be your system of record.
objectives:
  - Explain RDB and AOF and the trade-offs between them
  - Choose persistence settings from the data loss you can accept
  - Size memory for fork during snapshots and rewrites
related: [redis/04-expiry-and-eviction.md, redis/06-replication-and-sentinel.md, databases/index.md]
refs: [redis-persist]
---
# Persistence: RDB and AOF

Redis keeps the dataset in memory. Persistence writes it to disk so a restart does not start empty.

## RDB snapshots

`BGSAVE` (or the `save` schedule) **forks** the process. The child writes a compact binary snapshot of memory while the parent keeps serving. Thanks to **copy-on-write**, parent and child share memory pages until the parent modifies one; each modified page is copied.

```mermaid
sequenceDiagram
    autonumber
    participant P as Redis parent
    participant C as Forked child
    participant D as Disk
    P->>C: fork, sharing every memory page
    Note over P: fork itself pauses the parent, roughly 10 to 20 ms per GB on Linux
    C->>D: write dump.rdb.tmp from the frozen view
    P->>P: keep serving, each modified page is copied first
    Note over P,C: write-heavy load can copy most pages, up to double the memory
    C->>D: fsync, rename to dump.rdb
    C-->>P: exit, snapshot complete
```

```text title="Observed: persistence defaults, Redis 8.8.0 compiled defaults"
save                         3600 1 300 100 60 10000   (after 1 h if 1 change, 5 min if 100, 1 min if 10,000)
appendonly                   no
appendfsync                  everysec
aof-use-rdb-preamble         yes
auto-aof-rewrite-percentage  100
auto-aof-rewrite-min-size    64 MB
```

After a manual `BGSAVE` the server reported `rdb_last_bgsave_status:ok` and `rdb_last_cow_size`, which tells you how much memory copy-on-write used. Watch that number under production load.

## The append-only file

With `appendonly yes`, every write command is appended to a log, replayed on restart. `appendfsync` decides when the log is forced to disk: `always` (before replying), `everysec` (default, a background fsync each second), or `no` (when the OS decides). The log grows, so Redis periodically **rewrites** it (again by forking) into a minimal form; with `aof-use-rdb-preamble` the rewritten base is an RDB snapshot followed by the newer commands, so loading is fast.

## How much can you lose?

```java title="DurabilityWindow.java"
import java.util.*;

/** Writes acknowledged before a crash, and how many survive under each persistence setting. */
public class DurabilityWindow {
    public static void main(String[] args) {
        int rate = 5_000;                         // writes per second, acknowledged to clients
        double crashAt = 3_723.4;                 // seconds after start
        long acked = (long) (crashAt * rate);

        // RDB: snapshot "save 300 100" style, every 300 s. Everything after the last completed snapshot is lost.
        double lastSnapshot = Math.floor(crashAt / 300) * 300;
        long rdbLost = (long) ((crashAt - lastSnapshot) * rate);

        // AOF appendfsync everysec: a background fsync each second, so up to about 1 s (2 s worst case) is lost.
        double lastFsync = Math.floor(crashAt);
        long everysecLost = (long) ((crashAt - lastFsync) * rate);

        // AOF appendfsync always: fsync before replying, nothing acknowledged is lost, at a large latency cost.
        long alwaysLost = 0;

        // AOF appendfsync no: the OS flushes when it likes, typically within about 30 s on Linux.
        double osFlush = Math.floor(crashAt / 30) * 30;
        long noLost = (long) ((crashAt - osFlush) * rate);

        System.out.printf("acknowledged writes before the crash: %,d%n", acked);
        System.out.printf("%-34s lost %,9d  (%.1f s of writes)%n", "RDB only, snapshot every 300 s", rdbLost, crashAt - lastSnapshot);
        System.out.printf("%-34s lost %,9d  (%.1f s)%n", "AOF appendfsync no (OS, ~30 s)", noLost, crashAt - osFlush);
        System.out.printf("%-34s lost %,9d  (%.1f s)%n", "AOF appendfsync everysec (default)", everysecLost, crashAt - lastFsync);
        System.out.printf("%-34s lost %,9d%n", "AOF appendfsync always", alwaysLost);
        System.out.println("note: the AOF windows apply when the machine loses power or the kernel panics. If only the");
        System.out.println("      Redis process dies, AOF data already handed to the OS survives; RDB still loses everything since the snapshot.");
    }
}
```

```text title="Output"
acknowledged writes before the crash: 18,617,000
RDB only, snapshot every 300 s     lost   617,000  (123.4 s of writes)
AOF appendfsync no (OS, ~30 s)     lost    17,000  (3.4 s)
AOF appendfsync everysec (default) lost     2,000  (0.4 s)
AOF appendfsync always             lost         0
note: the AOF windows apply when the machine loses power or the kernel panics. If only the
      Redis process dies, AOF data already handed to the OS survives; RDB still loses everything since the snapshot.
```

| Setting | Loss on power failure | Cost |
|---|---|---|
| no persistence | everything | none |
| RDB only | since the last snapshot, minutes | fork and copy-on-write spikes |
| AOF `everysec` + RDB preamble | about 1 second | modest; the usual choice when persistence matters |
| AOF `always` | nothing acknowledged | an fsync per write: much lower throughput |

Replication is the other half of durability: a replica in another zone holds the data if the machine is lost ([next lesson](06-replication-and-sentinel.md)). It is asynchronous, so it does not remove the window either.

## Memory for forks

Leave headroom: a write-heavy instance can need close to **twice** its dataset during a snapshot or rewrite. On Linux, enable memory overcommit (`vm.overcommit_memory = 1`) so the fork does not fail, and disable transparent huge pages, which make copy-on-write copy 2 MB pages instead of 4 KB ones.

## Should Redis be the system of record?

For a cache, persistence mainly shortens warm-up after a restart. For data that exists only in Redis (sessions, counters, queues, leaderboards), decide explicitly what loss is acceptable. Money, orders and anything audited belong in a database with synchronous durability; Redis can hold a fast copy.

## Engineering scenario

A 25 GB Redis on a 32 GB host ran RDB snapshots every 5 minutes under heavy writes. Copy-on-write pushed the host into swap during each snapshot, and latency spiked to seconds every 5 minutes. The fix: `maxmemory` 14 GB on a 32 GB host for headroom, transparent huge pages off, and snapshots moved to a replica that serves no traffic.

## Common mistakes

- No memory headroom for fork.
- Treating `everysec` as "no data loss".
- Persistence disabled on an instance whose data exists nowhere else.
- Running `appendfsync always` without measuring throughput.

## Interview questions

??? question "What is the difference between RDB and AOF?"
    RDB is a periodic point-in-time snapshot written by a forked child: compact and fast to load, but loses everything since the last snapshot. AOF logs every write, fsynced every second by default: loses about a second, at the cost of a larger file and periodic rewrites. Most production setups use AOF with an RDB preamble.

??? question "Why can a snapshot double memory usage?"
    BGSAVE forks; parent and child share pages copy-on-write, and every page the parent modifies during the snapshot is copied. Under heavy writes, most pages may be copied.

## Exercises

1. Change `DurabilityWindow` to a 2-second worst case for `everysec` (fsync behind a slow disk). What is lost?
2. A queue in Redis must lose at most 100 ms of writes on a crash. What settings, and at what throughput cost?

## Summary

RDB snapshots are compact and lose minutes; AOF with `everysec` loses about a second; `always` loses nothing at a large throughput cost. Both fork, so leave memory headroom. Decide durability per dataset, and keep records you cannot lose in a database.
