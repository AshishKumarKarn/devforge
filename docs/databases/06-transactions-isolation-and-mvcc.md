---
level: Senior
priority: critical
summary: Transactions as PostgreSQL and MySQL really implement them, ACID in practice, MVCC and snapshot visibility, Read Committed versus Repeatable Read in each engine, the lost update observed on MySQL and prevented by PostgreSQL, InnoDB current reads inside a snapshot, write skew and Serializable, with a runnable MVCC model.
objectives:
  - Explain MVCC visibility and how snapshots implement isolation levels
  - Predict which anomalies each engine allows at each level
  - Choose the isolation level and pattern for a given race
related: [hld/00-foundations/11-transactions/02-weak-isolation-levels.md, databases/07-locking-and-concurrency-control.md, spring-boot/06-transactions-and-data-access.md]
refs: [pg-iso, mysql-isolation, mysql-consistent-read, critique-isolation, ddia]
---
# Transactions, isolation and MVCC

The theory of anomalies is in [weak isolation levels](../hld/00-foundations/11-transactions/02-weak-isolation-levels.md). This lesson is about what the two most common databases **actually do**, which differs more than the SQL standard's level names suggest.

## Defaults differ

| | PostgreSQL | MySQL InnoDB |
|---|---|---|
| default level | **Read Committed** | **Repeatable Read** |
| Read Uncommitted | behaves as Read Committed | dirty reads possible |
| Repeatable Read | **snapshot isolation**; aborts on concurrent update of the same row | snapshot for plain `SELECT`, but writes and locking reads use the **latest committed** version |
| Serializable | **SSI**: optimistic, aborts transactions that could form an anomaly | plain `SELECT` becomes `SELECT ... FOR SHARE` (locking) |

## MVCC: how snapshots work

Neither engine blocks readers with writers. Each row has versions tagged with the transaction that created it (and, in PostgreSQL, the one that deleted it); a **snapshot** says which transactions count as committed for this reader. A version is visible if its creator committed before the snapshot and its deleter did not.

- **Read Committed** takes a new snapshot for **every statement**.
- **Repeatable Read** takes one snapshot at the first statement and keeps it for the **whole transaction**.

Where old versions live is the big internal difference: PostgreSQL keeps them **in the table** (cleaned up by vacuum, see [PostgreSQL internals](08-postgresql-internals.md)); InnoDB keeps the latest version in place and reconstructs older ones from the **undo log** (see [InnoDB internals](09-mysql-innodb-internals.md)).

```java title="MvccModel.java"
import java.util.*;

public class MvccModel {
    // A row version: created by xmin, deleted (superseded) by xmax, 0 = not deleted
    record Version(String key, int value, long xmin, long xmax) {}

    static final List<Version> heap = new ArrayList<>();
    static final Set<Long> committed = new HashSet<>();
    static long nextXid = 100;

    // A snapshot: transactions committed when it was taken are visible, nothing else
    record Snapshot(Set<Long> visible, long self) {
        boolean sees(long xid) { return xid == self || visible.contains(xid); }
    }
    static Snapshot snapshot(long self) { return new Snapshot(Set.copyOf(committed), self); }

    static Integer read(String key, Snapshot s) {
        for (Version v : heap)
            if (v.key().equals(key) && s.sees(v.xmin()) && (v.xmax() == 0 || !s.sees(v.xmax()))) return v.value();
        return null;
    }

    static void update(String key, int newValue, long xid, Snapshot s) {
        for (int i = 0; i < heap.size(); i++) {
            Version v = heap.get(i);
            if (v.key().equals(key) && v.xmax() == 0) {
                heap.set(i, new Version(key, v.value(), v.xmin(), xid));      // old version: marked deleted
                heap.add(new Version(key, newValue, xid, 0));                  // new version appended
                return;
            }
        }
    }

    public static void main(String[] args) {
        long setup = nextXid++;
        heap.add(new Version("balance", 100, setup, 0));
        committed.add(setup);

        long reader = nextXid++;
        Snapshot rr = snapshot(reader);                       // Repeatable Read: one snapshot for the transaction
        System.out.println("reader, first read:            " + read("balance", rr));

        long writer = nextXid++;
        update("balance", 200, writer, snapshot(writer));
        System.out.println("writer, own uncommitted write: " + read("balance", snapshot(writer)));
        System.out.println("reader before writer commits:  " + read("balance", rr));
        committed.add(writer);

        System.out.println("reader, Repeatable Read:       " + read("balance", rr) + "   (same snapshot)");
        System.out.println("reader, Read Committed:        " + read("balance", snapshot(reader)) + "   (new snapshot per statement)");

        long alive = heap.stream().filter(v -> v.xmax() == 0).count();
        System.out.println("versions stored: " + heap.size() + ", current: " + alive + ", dead (vacuum or purge reclaims): " + (heap.size() - alive));

        // Write skew: rule "at least one doctor on call". Both check under snapshots, then each updates a DIFFERENT row.
        heap.clear(); committed.clear();
        long init = nextXid++;
        heap.add(new Version("alice", 1, init, 0));
        heap.add(new Version("bob", 1, init, 0));
        committed.add(init);
        long t1 = nextXid++, t2 = nextXid++;
        Snapshot s1 = snapshot(t1), s2 = snapshot(t2);
        int onCall1 = read("alice", s1) + read("bob", s1);
        int onCall2 = read("alice", s2) + read("bob", s2);
        if (onCall1 >= 2) update("alice", 0, t1, s1);
        if (onCall2 >= 2) update("bob", 0, t2, s2);
        committed.add(t1); committed.add(t2);                  // no row was written by both: snapshot isolation allows it
        Snapshot after = snapshot(nextXid++);
        System.out.println("write skew: each saw " + onCall1 + " on call, after both commit: "
                + (read("alice", after) + read("bob", after)) + " on call");
    }
}
```

```text title="Output"
reader, first read:            100
writer, own uncommitted write: 200
reader before writer commits:  100
reader, Repeatable Read:       100   (same snapshot)
reader, Read Committed:        200   (new snapshot per statement)
versions stored: 2, current: 1, dead (vacuum or purge reclaims): 1
write skew: each saw 2 on call, after both commit: 0 on call
```

## Observed on MySQL: Repeatable Read keeps the snapshot

Two real sessions on MySQL 9.3. Session A reads twice inside one transaction; session B adds 100 between the reads:

```text title="Two sessions (MySQL 9.3, REPEATABLE READ)"
A: START TRANSACTION; SELECT balance  -> 100
B: UPDATE accounts SET balance = balance + 100 WHERE id = 1   (autocommit)
A: SELECT balance                     -> 100      same snapshot
A: COMMIT; SELECT balance             -> 200
```

## The lost update: one engine allows it, the other refuses

The classic read-modify-write bug: read a value into the application, compute, write it back.

```mermaid
sequenceDiagram
    participant A as Session A
    participant DB as accounts (balance 100)
    participant B as Session B
    A->>DB: SELECT balance (reads 100)
    B->>DB: SELECT balance (reads 100)
    B->>DB: UPDATE balance = 100 + 50, COMMIT
    A->>DB: UPDATE balance = 100 + 50, COMMIT
    Note over DB: two deposits of 50 but the balance is 150
```

On MySQL at the default **Repeatable Read** the final balance was **150**: B's deposit was lost, with no error. PostgreSQL at Repeatable Read would instead fail session A's `UPDATE` with `could not serialize access due to concurrent update`, because the row changed after A's snapshot; the application must retry. At Read Committed both engines lose the update.

Fixes that work everywhere:

| Fix | How |
|---|---|
| **atomic update** | `UPDATE accounts SET balance = balance + 50 WHERE id = 1` (the database reads the current value) |
| **pessimistic lock** | `SELECT ... FOR UPDATE` first; on MySQL the balance became **200** with this change |
| **optimistic check** | a version column: `UPDATE ... SET balance = ?, version = version + 1 WHERE id = ? AND version = ?`, retry if 0 rows |
| **Serializable** | let the database detect it; retry on serialization failure |

## An InnoDB surprise: current reads inside a snapshot

In InnoDB, `UPDATE`, `DELETE` and locking reads always act on the **latest committed** rows, even in a Repeatable Read transaction whose plain `SELECT`s see an old snapshot:

```text title="Two sessions (MySQL 9.3, REPEATABLE READ), table t had 3 rows"
A: START TRANSACTION; SELECT COUNT(*) FROM t      -> 3
B: INSERT INTO t VALUES (4, 40)                   (autocommit)
A: SELECT COUNT(*) FROM t                         -> 3     snapshot
A: UPDATE t SET v = v + 1 WHERE v >= 0            -> 4 rows updated, including B's row
A: SELECT COUNT(*) FROM t                         -> 4     own change makes the new row visible
```

PostgreSQL's Repeatable Read would update only the 3 rows in its snapshot. Code that reads, decides, then writes under MySQL Repeatable Read may therefore act on rows it never saw.

## Write skew and Serializable

Write skew (the doctors example in `MvccModel`): two transactions read overlapping data, then update **different** rows, so no write-write conflict is detected and an invariant across rows breaks. Snapshot isolation in both engines allows it. Remedies:

- **Serializable**: PostgreSQL's SSI detects the dangerous read-write dependency and aborts one transaction; MySQL's Serializable uses shared locks so one transaction blocks or deadlocks.
- **Materialise the conflict**: lock a common row (`SELECT ... FROM shifts WHERE id = ? FOR UPDATE`) both transactions must touch.
- **Constraints**: where the invariant can be expressed as a unique or exclusion constraint.

Serializable means **retries are part of the design**: catch serialization failures (SQLSTATE `40001`) and deadlocks, and rerun the whole transaction, not one statement.

## Common mistakes

- Assuming the same level name gives the same behaviour on PostgreSQL and MySQL.
- Read-modify-write in application code without a lock, version or atomic update.
- Long transactions: they hold snapshots, which block vacuum (PostgreSQL) or grow undo history (InnoDB).
- Using Serializable without retry logic.

## Interview questions

??? question "What is MVCC?"
    Multi-version concurrency control keeps several versions of a row so readers see a consistent snapshot without blocking writers. Each version carries the transaction that created it; a snapshot decides which versions are visible.

??? question "How does Repeatable Read differ between PostgreSQL and MySQL?"
    PostgreSQL implements snapshot isolation and aborts a transaction that tries to update a row changed after its snapshot. InnoDB keeps a snapshot for plain reads but performs updates and locking reads on the latest committed data, so lost updates and phantom-like effects in writes can happen without errors.

??? question "How do you prevent a lost update?"
    An atomic UPDATE expression, SELECT FOR UPDATE, an optimistic version check, or Serializable isolation with retries.

??? question "What is write skew?"
    Two transactions read the same condition and update different rows, together violating an invariant. Snapshot isolation allows it; prevent it with Serializable, explicit locks on a shared row, or constraints.

## Exercises

1. In `MvccModel`, give the reader a Read Committed snapshot per statement and show a non-repeatable read.
2. Implement the optimistic version-column update and show the second writer gets 0 rows.

## Summary

MVCC keeps row versions so readers and writers do not block each other; snapshots per statement give Read Committed and per transaction give Repeatable Read. PostgreSQL's Repeatable Read is snapshot isolation with first-updater-wins, while InnoDB's writes use the latest data, which allowed a lost update in a real test. Fix read-modify-write races with atomic updates, locks or versions, and use Serializable with retries for write skew.
