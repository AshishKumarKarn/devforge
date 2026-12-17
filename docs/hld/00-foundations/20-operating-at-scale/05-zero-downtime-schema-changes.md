---
level: Senior
priority: critical
summary: Changing schemas under live traffic with expand and contract, which DDL locks tables, online schema change tools, safe backfills in batches, and renaming or splitting columns and tables.
objectives:
  - Sequence a schema change so every deployment and rollback stays compatible
  - Recognise DDL operations that block traffic and run them safely
  - Backfill large tables without overloading the database
related: [hld/00-foundations/18-microservice-data-patterns/03-strangler-fig-and-migrations.md, hld/00-foundations/18-microservice-data-patterns/05-deployment-strategies.md, hld/00-foundations/13-data-models-and-encoding/index.md]
refs: [pg-lock, gh-ost, mysql-online-ddl, fowler-parallel]
---
# Zero-downtime schema changes

## Why it matters

During a rolling deployment, old and new versions of the code run **at the same time** against the **same database**, and a rollback brings the old version back. Every schema state must therefore work with two code versions. On top of that, some DDL statements lock a busy table for minutes.

## Expand and contract

Split one breaking change into backward-compatible steps, each deployed separately. Renaming `users.fullname` to `display_name`:

```mermaid
flowchart LR
    E["1 expand: add display_name (nullable)"] --> W["2 code writes both columns"]
    W --> B["3 backfill old rows in batches"]
    B --> R["4 code reads display_name"]
    R --> S["5 stop writing fullname"]
    S --> C["6 contract: drop fullname"]
```

| Step | Old code still works? | Rollback safe? |
|---|---|---|
| 1 add column | yes, ignores it | yes |
| 2 write both | yes | yes, old code reads `fullname`, still written |
| 3 backfill | yes | yes |
| 4 read new | yes | yes, both columns are complete |
| 5 stop writing old | old code would read stale `fullname`, so only after no old version runs | to step 4 only |
| 6 drop column | no; only once no code references it | needs a restore; wait a release or two |

The same shape works for splitting a table, changing a type (add a new column of the new type), or moving data to another service (dual write or change data capture, then switch reads).

## DDL that hurts

| Operation | PostgreSQL | MySQL (InnoDB) |
|---|---|---|
| Add nullable column, no default | instant (metadata) | instant in 8.0+ |
| Add column with a constant default | instant (11+) | instant in 8.0+ |
| Add `NOT NULL` constraint | full scan under lock; add as `CHECK ... NOT VALID`, then `VALIDATE` | table rebuild online, can be slow |
| Create index | blocks writes; use `CREATE INDEX CONCURRENTLY` | online (`ALGORITHM=INPLACE, LOCK=NONE`) |
| Change column type | usually a rewrite with an exclusive lock | table copy; use an online tool |
| Add foreign key | add `NOT VALID`, then `VALIDATE CONSTRAINT` | locks referenced tables briefly |

Two traps catch everyone:

- **The lock queue**: in PostgreSQL even an instant `ALTER TABLE` needs a brief exclusive lock. If a long transaction holds a conflicting lock, the `ALTER` waits, and **every query behind it waits too**. Always set `lock_timeout` (for example 2 seconds) and retry.
- **Online schema change tools** for MySQL (gh-ost, pt-online-schema-change) copy the table in the background, apply ongoing changes from the binlog or triggers, then swap names atomically. Use them for large rewrites.

```sql
SET lock_timeout = '2s';
ALTER TABLE orders ADD COLUMN channel text;                     -- instant
CREATE INDEX CONCURRENTLY idx_orders_channel ON orders(channel);  -- no write lock
ALTER TABLE orders ADD CONSTRAINT channel_not_null CHECK (channel IS NOT NULL) NOT VALID;
ALTER TABLE orders VALIDATE CONSTRAINT channel_not_null;          -- scans without blocking writes
```

## Backfills

Updating a billion rows in one statement creates a huge transaction, replication lag and lock contention. Instead:

- Batch by primary key range (`WHERE id > ? ORDER BY id LIMIT 5000`), committing each batch.
- Throttle on replication lag and database load; pause automatically when they rise.
- Make it **idempotent and resumable** (store the last processed id).
- Run it as a background job with progress metrics, not from a laptop.
- Verify afterwards: counts and checksums of old versus new columns.

## Common mistakes

- Renaming a column in one migration deployed with the code.
- Dropping a column the previous release still reads, so rollback fails.
- `CREATE INDEX` without `CONCURRENTLY` on a hot table.
- No `lock_timeout`, so a waiting `ALTER` stalls the whole application.
- ORM migrations that auto-run on startup across many instances at once.

## Interview questions

??? question "How do you rename a column with no downtime?"
    Expand and contract: add the new column, deploy code that writes both, backfill in batches, switch reads to the new column, stop writing the old one, and drop it a release later. Each step is compatible with the previous code version, so rollbacks work. **Follow-up:** "What about a table with 2 billion rows?" The backfill runs in throttled, resumable batches watching replication lag; index creation is concurrent or done by an online schema change tool.

??? question "Why did an instant ALTER TABLE take the site down?"
    It queued behind a long-running transaction for its exclusive lock, and every subsequent query on that table queued behind the `ALTER`. A `lock_timeout` with retries prevents it.

## Summary

Every schema state must work with the current and previous code. Use expand and contract, know which DDL locks or rewrites tables and use concurrent or online alternatives, always set a lock timeout, and backfill in throttled, resumable, verified batches.
