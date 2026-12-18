---
level: Senior
priority: critical
summary: One-page revision of SQL and database engineering, query order, joins and NULL traps, window functions, schema design and keys, indexing rules, query plans and joins, isolation in PostgreSQL and MySQL, locking and deadlocks, internals, pools and operations.
related: [databases/index.md, databases/11-sql-interview-questions.md]
refs: [use-the-index-luke, pg-iso, mysql-isolation]
---
# Databases revision sheet

## SQL

- Logical order: FROM/JOIN → WHERE → GROUP BY → HAVING → window → SELECT → DISTINCT → ORDER BY → LIMIT.
- `NOT IN` with a NULL in the subquery returns no rows: use `NOT EXISTS`.
- Filter on the right side of a LEFT JOIN in `ON`, not `WHERE`; count `COUNT(right.id)`.
- `ROW_NUMBER` unique, `RANK` gaps, `DENSE_RANK` no gaps. Filter window results in an outer query.
- Running totals need a unique tiebreaker; moving averages need `ROWS BETWEEN n PRECEDING AND CURRENT ROW`.
- Gaps and islands: `date − ROW_NUMBER()` is constant within a streak.

## Design and indexes

- 3NF by default, denormalise deliberately. `DECIMAL` for money, UTC instants, `utf8mb4`.
- Keys: BIGINT identity or UUIDv7 (binary); random UUIDs hurt clustered InnoDB tables.
- Uniqueness under concurrency needs a unique constraint.
- Composite index: equality columns first, then range/sort. Leftmost prefix (skip scan in PostgreSQL 18+).
- Index killers: functions on columns, implicit casts, leading `%`, low selectivity, stale statistics.
- Covering index → index-only scan; InnoDB secondary entries include the primary key.

## Plans

- Compare estimated versus actual rows in `EXPLAIN ANALYZE`.
- Nested loop: small outer + indexed inner. Hash: large equality joins. Merge: sorted inputs (not in MySQL).
- Keyset pagination: `WHERE id > last` (9 rows read versus 150,009 for OFFSET 150000 in the MySQL test).
- Kill N+1 with joins or batch loading.

## Transactions

| | PostgreSQL | MySQL InnoDB |
|---|---|---|
| default | Read Committed | Repeatable Read |
| Repeatable Read | snapshot isolation, aborts on concurrent update | snapshot reads, but writes see latest data (lost update observed) |
| Serializable | SSI, retry on 40001 | locking reads |
| phantoms in locking reads | n/a (no gap locks) | gap and next-key locks |

- Lost update fixes: atomic UPDATE, FOR UPDATE, version column, Serializable.
- Write skew: Serializable, lock a shared row, or a constraint.

## Locking

- FOR UPDATE / FOR SHARE / NOWAIT / SKIP LOCKED (job queues).
- Deadlocks: consistent lock order, short transactions, indexes, retry (MySQL 1213, PostgreSQL 40P01).
- DDL takes strong locks: always set `lock_timeout`.

## Internals and operations

- PostgreSQL: process per connection (pool), tuples in heap, vacuum and autovacuum, HOT and fillfactor, wraparound, WAL and slots; 19 adds `REPACK (CONCURRENTLY)`.
- InnoDB: clustered primary key, buffer pool, redo, undo and history list, doublewrite, binlog; flush settings 1 and 1; 8.4 disabled change buffer and adaptive hash index.
- Pools: Little's law, about 2 × cores + disks for the server, sum across instances.
- Expand and contract migrations, `CREATE INDEX CONCURRENTLY`, PITR backups with tested restores.
