---
level: Senior
priority: critical
summary: Locking in relational databases, row locks and locking reads, FOR UPDATE and FOR SHARE, InnoDB record, gap and next-key locks observed blocking an insert under Repeatable Read but not Read Committed, SKIP LOCKED job queues, deadlocks reproduced and handled, table-level locks from DDL, and optimistic versus pessimistic control.
objectives:
  - Choose pessimistic or optimistic concurrency control for a workload
  - Explain InnoDB gap and next-key locks and their effect on inserts
  - Prevent, detect and handle deadlocks and lock waits
related: [databases/06-transactions-isolation-and-mvcc.md, databases/10-scaling-and-operations.md, java-concurrency/04-concurrency-design-patterns.md]
refs: [pg-explicit-locking, mysql-locking, mysql-locking-reads, mysql-deadlocks, pg-select]
---
# Locking and concurrency control

## Row locks and locking reads

Plain `SELECT` under MVCC takes no row locks. Writes lock the rows they change until commit. To lock rows you only read:

| Statement | Lock | Blocks |
|---|---|---|
| `SELECT ... FOR UPDATE` | exclusive row lock | other `FOR UPDATE`, `FOR SHARE`, writers |
| `SELECT ... FOR SHARE` | shared row lock | writers |
| `... NOWAIT` | fail immediately if locked | — |
| `... SKIP LOCKED` | skip locked rows | — |
| PostgreSQL `FOR NO KEY UPDATE` / `FOR KEY SHARE` | weaker variants used by foreign-key checks | fewer conflicts |

Locks are held to the **end of the transaction**, so keep locking transactions short and never wait for a user or a remote call while holding them.

## InnoDB gap and next-key locks

Under Repeatable Read, InnoDB locks not only matching index records but the **gaps** between them, so other transactions cannot insert rows that would appear in a repeated locking read (phantoms). A **next-key lock** is a record lock plus the gap before it.

Observed on MySQL 9.3 with `t(id, v)` holding `v` = 10, 20, 30 and an index on `v`:

```text title="Two sessions (MySQL 9.3)"
REPEATABLE READ
A: START TRANSACTION; SELECT id, v FROM t WHERE v BETWEEN 10 AND 20 FOR UPDATE   -> rows 10, 20
B: INSERT INTO t VALUES (4, 15)
B: ERROR 1205 (HY000): Lock wait timeout exceeded; try restarting transaction

READ COMMITTED (same steps)
B: INSERT INTO t VALUES (4, 15)    -> ok, no gap locks
```

Consequences:

- Range locking reads and updates under Repeatable Read can **block inserts** into the range, and range scans without a good index lock far more than intended (a full scan locks every gap).
- Many high-write MySQL deployments run **Read Committed** with row-based binary logging to reduce gap locking and deadlocks, accepting the weaker guarantee.
- PostgreSQL has no gap locks; its Serializable level uses non-blocking predicate tracking (SIRead locks) instead.

## SKIP LOCKED: a job queue in a table

Workers claim jobs without blocking each other:

```sql
START TRANSACTION;
SELECT id FROM jobs WHERE status = 'ready' ORDER BY id LIMIT 2 FOR UPDATE SKIP LOCKED;
-- process, then UPDATE jobs SET status = 'done' WHERE id IN (...)
COMMIT;
```

```text title="Two workers at once (MySQL 9.3)"
worker A claims: 1, 2
worker B claims: 3, 4      (skipped A's locked rows instead of waiting)
```

Works on PostgreSQL and MySQL 8+; it is the basis of the transactional outbox and many queue libraries. Index the `status` (plus ordering) columns, and keep claiming transactions short or switch to a lease column for long jobs.

## Deadlocks

Two transactions each hold a lock the other needs. Reproduced on MySQL by two transfers locking accounts in opposite orders:

```text title="Two sessions (MySQL 9.3)"
A: UPDATE accounts ... WHERE id = 1     (locks 1)
B: UPDATE accounts ... WHERE id = 2     (locks 2)
A: UPDATE accounts ... WHERE id = 2     (waits for B)
B: UPDATE accounts ... WHERE id = 1     (waits for A: cycle)
B: ERROR 1213 (40001): Deadlock found when trying to get lock; try restarting transaction
A: committed
```

The database detects the cycle and rolls back one **victim** (InnoDB chooses the smaller transaction; PostgreSQL checks after `deadlock_timeout`, 1 second by default). Prevention and handling:

- **Lock in a consistent order** (always lower account id first). This removes the cycle in the transfer example.
- **Keep transactions short** and touch fewer rows; use good indexes so scans do not lock extra rows and gaps.
- **Retry** the whole transaction on deadlock (`40001`, MySQL error 1213; PostgreSQL `40P01`).
- **Investigate**: MySQL `SHOW ENGINE INNODB STATUS` (latest deadlock), `performance_schema.data_locks`; PostgreSQL `log_lock_waits`, `pg_locks` joined with `pg_stat_activity`.
- Set timeouts: MySQL `innodb_lock_wait_timeout` (50 s default), PostgreSQL `lock_timeout`.

## Table-level locks from schema changes

DDL needs strong locks. In PostgreSQL, `ALTER TABLE` usually takes `ACCESS EXCLUSIVE`; while it **waits** behind a long-running query, every new query on the table queues behind it, so a "fast" migration can take the site down. Always set `lock_timeout` (for example 2 to 5 seconds) on migrations and retry. MySQL's metadata locks behave the same way. See [scaling and operations](10-scaling-and-operations.md) for online schema changes.

## Optimistic or pessimistic?

| | Pessimistic (`FOR UPDATE`) | Optimistic (version column) |
|---|---|---|
| conflicts | prevented by waiting | detected at write, then retried |
| best when | contention is high, retries are expensive | contention is low, requests are short, or the "transaction" spans user think time |
| risk | lock waits, deadlocks | retry storms under contention |
| examples | seat or inventory decrement, account transfer | editing a profile or document, JPA `@Version` |

Often the best answer is neither: a single atomic statement (`UPDATE stock SET qty = qty - 1 WHERE id = ? AND qty > 0`) checks and changes in one step.

## Engineering scenario

Checkout deadlocked a few times an hour. `SHOW ENGINE INNODB STATUS` showed two transactions updating the same cart's items in different orders and gap locks from a range `UPDATE` on an unindexed column. Sorting item ids before updating, adding the missing index and retrying on 1213 reduced deadlocks to zero, without changing the isolation level.

## Common mistakes

- Holding row locks across network calls or user input.
- Inconsistent lock order across code paths.
- No retry on deadlock or serialization failure.
- Migrations without `lock_timeout`.
- Unindexed locking reads under InnoDB Repeatable Read, which lock whole ranges.

## Interview questions

??? question "What is a gap lock and why does InnoDB use it?"
    A lock on the interval between index records, taken by locking reads and writes under Repeatable Read, so no other transaction can insert into the range and create phantoms. It can block inserts unexpectedly and contribute to deadlocks; Read Committed disables most gap locking.

??? question "How would you build a job queue on a relational database?"
    A jobs table with status and ordering columns indexed; workers claim with SELECT ... FOR UPDATE SKIP LOCKED LIMIT n in a short transaction, or set a lease column, and mark done or failed. Retry failed jobs with backoff.

??? question "How do you prevent deadlocks?"
    Acquire locks in a consistent order, keep transactions short and small, index the columns used in locking statements, and still retry the victim transaction, because deadlocks cannot be eliminated entirely.

## Exercises

1. Rewrite the transfer to lock the lower id first and argue why it cannot deadlock with another transfer.
2. Design a job claim using a `locked_until` lease column instead of a held row lock.

## Summary

Locking reads (FOR UPDATE, FOR SHARE, with NOWAIT or SKIP LOCKED) lock rows until commit. InnoDB's Repeatable Read adds gap and next-key locks that block inserts, which Read Committed avoids. Deadlocks come from inconsistent lock order; prevent them with ordering, short transactions and indexes, and always retry. DDL locks need lock timeouts. Choose pessimistic locking under contention, optimistic versions otherwise, and atomic statements whenever possible.
