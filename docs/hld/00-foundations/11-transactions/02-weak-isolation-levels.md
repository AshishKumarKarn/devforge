---
level: Senior
summary: How read committed and snapshot isolation work internally with row locks and MVCC visibility rules, with a runnable simulation.
objectives:
  - Explain how read committed prevents dirty reads without read locks
  - Explain MVCC snapshot visibility rules and why readers never block writers
  - Show which anomalies remain at each level, using a working MVCC model
prereqs: [hld/00-foundations/11-transactions/01-isolation-anomalies.md]
related: [hld/00-foundations/11-transactions/03-serializability.md, hld/00-foundations/03-data-guarantees/02-durability-and-wal.md]
refs: [ddia, pg-mvcc, pg-iso]
---
# Read committed and snapshot isolation

## Read committed

Two guarantees: **no dirty reads** and **no dirty writes**. It is the default in PostgreSQL, Oracle and SQL Server.

| Guarantee | Mechanism |
|---|---|
| No dirty writes | a **row-level write lock**, held until the transaction commits or aborts; a second writer waits |
| No dirty reads | **no read locks**: the database keeps the old committed value and the new uncommitted value, and gives readers the committed one until the writer commits |

Read locks would let one long write transaction block every reader, so databases avoid them.

## Snapshot isolation

Each transaction reads from a **consistent snapshot**: everything committed **before it started**, and nothing committed later. It fixes read skew, which makes it the right choice for backups, long reports and integrity checks. PostgreSQL and MySQL call it *repeatable read*, Oracle calls it *serializable*; the SQL standard's level names predate snapshot isolation and do not describe it well.

### MVCC: multi-version concurrency control

The database keeps **several committed versions** of each row.

```mermaid
flowchart LR
    subgraph row["account 7: versions"]
        V1["balance 500, created by tx 3, deleted by tx 12"]
        V2["balance 400, created by tx 12"]
    end
    T10["tx 10, started before 12 committed"] -->|"sees"| V1
    T15["tx 15, started after 12 committed"] -->|"sees"| V2
```

- Every transaction gets an increasing **transaction ID**.
- Each row version records the transaction that **created** it and the one that **deleted** it (an update is a delete plus a create).
- **Visibility rule**: a version is visible to transaction T if its creator had committed when T started, and it was not deleted by a transaction that had committed when T started. Writes by transactions that were in progress, aborted or started later are ignored.
- **Readers never block writers, and writers never block readers.** Writers still take write locks against each other.
- Old versions are removed by garbage collection once no transaction can see them (PostgreSQL's `VACUUM`). Long-running transactions prevent cleanup and make tables grow.

Indexes either point to all versions and filter by visibility, or use copy-on-write B-trees in which each commit creates a new root (LMDB, CouchDB).

### What snapshot isolation does not prevent

It prevents dirty reads, dirty writes and read skew. **Write skew** is still possible, because two transactions with overlapping snapshots can both pass a check and write different rows. **Lost updates** are prevented only if the database checks, at write time, whether the row was changed by a transaction committed after the snapshot ("first committer wins"); PostgreSQL does, MySQL InnoDB repeatable read does not.

## A working model

The program below implements MVCC with snapshot visibility, first-committer-wins detection, and a read-committed mode for comparison. It replays the three classic scenarios.

```java title="MvccDemo.java"
import java.util.*;

public class MvccDemo {
    enum Level { READ_COMMITTED, SNAPSHOT }
    record Version(Object value, long createdBy) {}

    private final Map<String, List<Version>> data = new HashMap<>();
    private final Set<Long> committed = new HashSet<>();
    private long nextTx = 1;

    final class Tx {
        final long id = nextTx++;
        final Set<Long> snapshot = new HashSet<>(committed);     // what was committed when I started
        final Level level;
        final Map<String, Object> writes = new LinkedHashMap<>(); // invisible to others until commit

        Tx(Level level) { this.level = level; }

        Object read(String key) {
            if (writes.containsKey(key)) return writes.get(key);   // a transaction sees its own writes
            List<Version> versions = data.getOrDefault(key, List.of());
            for (int i = versions.size() - 1; i >= 0; i--) {
                Version v = versions.get(i);
                boolean visible = level == Level.SNAPSHOT ? snapshot.contains(v.createdBy()) : committed.contains(v.createdBy());
                if (visible) return v.value();
            }
            return null;
        }

        void write(String key, Object value) { writes.put(key, value); }

        String commit() {
            if (level == Level.SNAPSHOT) {                          // first committer wins
                for (String key : writes.keySet())
                    for (Version v : data.getOrDefault(key, List.of()))
                        if (!snapshot.contains(v.createdBy()))
                            return "T" + id + " aborted: " + key + " changed since its snapshot";
            }
            writes.forEach((k, v) -> data.computeIfAbsent(k, x -> new ArrayList<>()).add(new Version(v, id)));
            committed.add(id);
            return "T" + id + " committed";
        }
    }

    static MvccDemo seeded(Level level, Object... keyValues) {
        MvccDemo db = new MvccDemo();
        Tx setup = db.new Tx(level);
        for (int i = 0; i < keyValues.length; i += 2) setup.write((String) keyValues[i], keyValues[i + 1]);
        setup.commit();
        return db;
    }

    public static void main(String[] args) {
        for (Level level : Level.values()) {
            System.out.println("== " + level);

            MvccDemo db = seeded(level, "A", 500, "B", 500);
            Tx report = db.new Tx(level);
            int a = (int) report.read("A");
            Tx transfer = db.new Tx(level);
            transfer.write("A", (int) transfer.read("A") - 100);
            transfer.write("B", (int) transfer.read("B") + 100);
            transfer.commit();
            int b = (int) report.read("B");
            System.out.println("read skew:   report sees A=" + a + " B=" + b + " total=" + (a + b));

            db = seeded(level, "counter", 42);
            Tx t1 = db.new Tx(level), t2 = db.new Tx(level);
            int v1 = (int) t1.read("counter"), v2 = (int) t2.read("counter");
            t1.write("counter", v1 + 1);
            t2.write("counter", v2 + 1);
            String r1 = t1.commit(), r2 = t2.commit();
            System.out.println("lost update: " + r1 + "; " + r2 + "; counter=" + db.new Tx(level).read("counter"));

            db = seeded(level, "alice", true, "bob", true);
            Tx alice = db.new Tx(level), bob = db.new Tx(level);
            if (onCall(alice) >= 2) alice.write("alice", false);
            if (onCall(bob) >= 2) bob.write("bob", false);
            String ra = alice.commit(), rb = bob.commit();
            System.out.println("write skew:  " + ra + "; " + rb + "; doctors on call=" + onCall(db.new Tx(level)));
        }
    }

    static int onCall(Tx tx) {
        int n = 0;
        for (String doctor : List.of("alice", "bob")) if (Boolean.TRUE.equals(tx.read(doctor))) n++;
        return n;
    }
}
```

```text title="Output"
== READ_COMMITTED
read skew:   report sees A=500 B=600 total=1100
lost update: T2 committed; T3 committed; counter=43
write skew:  T2 committed; T3 committed; doctors on call=0
== SNAPSHOT
read skew:   report sees A=500 B=500 total=1000
lost update: T2 committed; T3 aborted: counter changed since its snapshot; counter=43
write skew:  T2 committed; T3 committed; doctors on call=0
```

Read committed shows an inconsistent total of 1,100 and loses an increment. Snapshot isolation gives the report a consistent total and aborts the second writer of the counter, but **both doctors still go off call**: write skew needs [serializability](03-serializability.md).

## Engineering scenario

A nightly export at read committed took 40 minutes; customers occasionally found orders in the export without their line items, because rows changed during the run. Running the export in a single repeatable-read (snapshot) transaction made every export consistent. A month later, the primary's table bloat grew: the 40-minute snapshot prevented `VACUUM` from cleaning up old versions on busy tables. The export moved to a replica, where long snapshots do not hold back cleanup on the primary (with `hot_standby_feedback` off, at the cost of possible query cancellation).

## Common mistakes

- Thinking "repeatable read" means the same thing in every database.
- Long-running snapshot transactions on a busy primary.
- Believing snapshot isolation prevents all anomalies.

## Interview questions

??? question "How does a database prevent dirty reads without read locks?"
    It keeps the last committed value alongside the uncommitted one and serves the committed value to other transactions until the writer commits. Read locks would let one long writer block all readers.

??? question "Explain MVCC and snapshot isolation."
    Each write creates a new row version tagged with the creating transaction; deletes tag the version with the deleting transaction. A reader sees versions whose creator committed before the reader started and that were not deleted by such a transaction. Readers and writers do not block each other. **Follow-up:** "What does it not prevent?" Write skew, and lost updates unless the database detects them.

## Exercises

1. Extend `MvccDemo` with a garbage collector that removes versions no active transaction can see.
2. Add a `SERIALIZABLE` level that aborts a transaction if any key it **read** was changed by a transaction committed after its snapshot. Does it fix write skew?

## Summary

Read committed uses row write locks and serves the last committed value to readers. Snapshot isolation uses MVCC: versions tagged by transaction, visibility by snapshot, no reader-writer blocking. It fixes read skew and sometimes lost updates, but not write skew.
