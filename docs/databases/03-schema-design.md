---
level: Senior
priority: critical
summary: Relational schema design for backend systems, normalisation to third normal form and when to denormalise, choosing primary keys (auto-increment, UUIDv4, UUIDv7) with their index effects, data types for money and time, constraints, soft deletes, auditing, JSON columns and multi-tenancy patterns.
objectives:
  - Normalise a schema and justify deliberate denormalisation
  - Choose keys and data types that age well
  - Use constraints to protect data integrity
related: [databases/04-indexing-in-practice.md, databases/09-mysql-innodb-internals.md, lld/01-foundations/02-object-modelling.md]
refs: [pg-excl, mysql-innodb]
---
# Schema design

## Normalisation in one table

| Form | Rule | Violation example |
|---|---|---|
| 1NF | atomic values, no repeating groups | `phones = '555-1, 555-2'` |
| 2NF | no column depends on **part** of a composite key | `order_lines(order_id, product_id, product_name)`: name depends on product only |
| 3NF | no column depends on another non-key column | `employees(dept_id, dept_name)`: name depends on dept_id |
| BCNF | every determinant is a candidate key | rare in practice beyond 3NF |

Normalise by default: each fact in one place, so updates cannot disagree. **Denormalise deliberately** for read performance, with a mechanism to keep copies consistent: a stored total updated in the same transaction, a materialised view, or an event-driven read model. Write the reason down.

## Primary keys

| Key | Pros | Cons |
|---|---|---|
| `BIGINT` auto-increment / identity | small, ordered, fast inserts | guessable, leaks volume; needs coordination across shards |
| UUIDv4 (random) | generated anywhere, not guessable | 16 bytes; random inserts scatter across the B-tree (page splits, poor cache locality), worst in InnoDB where the table **is** the primary key index |
| **UUIDv7** (time-ordered, RFC 9562) | generated anywhere, roughly ordered, inserts append | 16 bytes; reveals creation time |
| natural key (email, ISBN) | meaningful | changes in the real world; long keys copied into every secondary index (InnoDB) |

Common choice today: `BIGINT` identity internally, or **UUIDv7** when IDs are created by clients or across services. PostgreSQL 18 added a built-in `uuidv7()` function. Store UUIDs as `uuid` (PostgreSQL) or `BINARY(16)` (MySQL), never as 36-character strings.

## Data types that age well

- **Money**: `DECIMAL(p, s)` / `NUMERIC`, never floating point (`0.1 + 0.2` is not `0.3`). Store the currency alongside, or integer minor units.
- **Time**: store instants as `timestamptz` (PostgreSQL, stored in UTC) or `DATETIME`/`TIMESTAMP` in UTC with the application converting (MySQL `TIMESTAMP` ends in 2038; prefer `DATETIME`). Keep the user's time zone separately when local time matters.
- **Text**: `TEXT`/`VARCHAR(n)`; in MySQL use `utf8mb4` (the legacy `utf8` cannot store emoji).
- **Enumerations**: a lookup table or a `CHECK` constraint; native `ENUM` types are awkward to change.
- **Booleans and flags**: real booleans; avoid many nullable flag columns that encode a state machine (use a `status` column).

## Constraints are free tests

```sql
CREATE TABLE accounts (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,   -- PostgreSQL; MySQL: BIGINT AUTO_INCREMENT
  tenant_id   BIGINT NOT NULL REFERENCES tenants(id),
  email       VARCHAR(254) NOT NULL,
  balance     NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
  status      VARCHAR(12) NOT NULL CHECK (status IN ('ACTIVE','FROZEN','CLOSED')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, email)
);
```

`NOT NULL`, `UNIQUE`, `CHECK` and foreign keys stop bad data at the door, including data written by scripts, other services and future bugs. Application validation is not a substitute: two concurrent requests can both pass an "email not taken" check; only a unique constraint stops the second insert. Index foreign key columns used in joins and deletes (PostgreSQL does not create these indexes automatically; InnoDB does).

## Recurring design patterns

| Need | Pattern | Watch out |
|---|---|---|
| keep deleted rows | soft delete (`deleted_at`) | every query and unique constraint must account for it: partial unique index `WHERE deleted_at IS NULL` (PostgreSQL) |
| history and audit | append-only history table or temporal columns (`valid_from`, `valid_to`) | volume; partition by time |
| flexible attributes | `jsonb` (PostgreSQL) / `JSON` (MySQL) column | no constraints or types inside; index specific paths; promote stable fields to columns |
| many tenants | tenant id on every row + composite keys and indexes starting with tenant id; or schema / database per tenant | noisy neighbours; enforce with row-level security (PostgreSQL) or a query layer |
| state machine | `status` + `CHECK`, transitions in one `UPDATE ... WHERE status = 'expected'` | optimistic transitions prevent races |
| ordered lists | position column with gaps, or fractional ranks | renumbering under concurrency |

## Engineering scenario

A payments table used random UUIDv4 strings (`CHAR(36)`) as the InnoDB primary key. At 300 million rows, insert latency climbed and the buffer pool hit ratio fell: each insert touched a random leaf page, and every secondary index stored the 36-byte key. Migrating new rows to `BINARY(16)` UUIDv7 keys made inserts append to the right edge of the index, cut secondary index size by more than half, and restored insert throughput.

## Common mistakes

- Floating point for money.
- Local times without time zones.
- Relying on application checks instead of unique constraints.
- Random UUID strings as clustered primary keys.
- JSON columns for data that has a fixed shape and needs constraints.
- Soft deletes without adjusting unique constraints.

## Interview questions

??? question "Why is a random UUID a poor primary key in InnoDB?"
    InnoDB stores rows in primary key order (clustered index). Random keys insert into random pages, causing page splits, fragmentation and poor cache use, and every secondary index stores the 16-byte (or 36-character) key. Time-ordered UUIDv7 or BIGINT keys append instead.

??? question "When would you denormalise?"
    When a measured read path needs it and you can keep the copy consistent: totals maintained in the same transaction, materialised views refreshed on a schedule, or read models updated from events, with the trade-off documented.

??? question "Why enforce uniqueness in the database if the application checks it?"
    Concurrent requests can both pass the application check before either inserts; only a unique index makes the second insert fail atomically.

## Exercises

1. Normalise `orders(order_id, customer_name, customer_email, product_ids, product_names, total)` to 3NF.
2. Design tables for a multi-tenant SaaS invoice system with soft deletes and unique invoice numbers per tenant.

## Summary

Normalise to 3NF by default and denormalise deliberately with a consistency mechanism. Prefer BIGINT identity or UUIDv7 keys stored compactly, DECIMAL for money and UTC instants for time. Let constraints enforce integrity, especially uniqueness under concurrency, and adapt soft deletes, JSON columns and multi-tenancy patterns with their pitfalls in mind.
