---
level: Senior
priority: critical
summary: How B+tree indexes are used in practice, height and fan-out, composite indexes and the leftmost-prefix rule, covering indexes and index-only scans, selectivity, when the optimiser ignores an index, functions, implicit casts and leading wildcards, partial and expression indexes, and the write cost of indexes, with real MySQL EXPLAIN output.
objectives:
  - Design composite and covering indexes for specific queries
  - Predict when an index can and cannot be used
  - Balance read speed against write and storage cost
related: [hld/00-foundations/06-storage-engines/06-b-trees.md, databases/05-query-plans-and-optimisation.md, databases/09-mysql-innodb-internals.md]
refs: [use-the-index-luke, pg-index, pg-index-only, mysql-explain]
---
# Indexing in practice

## Why B+trees are shallow

A B+tree index keeps keys sorted in pages linked from a root. Each internal page holds hundreds of keys, so even billions of rows need only a few levels; the top levels stay in memory, so a lookup costs one or two disk reads at most. (The structure itself is covered in [B-trees](../hld/00-foundations/06-storage-engines/06-b-trees.md).)

```java title="IndexMath.java"
public class IndexMath {
    static int height(long rows, int leafEntries, int fanout) {
        long pages = (rows + leafEntries - 1) / leafEntries;           // leaf pages
        int levels = 1;
        while (pages > 1) { pages = (pages + fanout - 1) / fanout; levels++; }
        return levels;
    }

    public static void main(String[] args) {
        int page = 16 * 1024;                                          // InnoDB default page size
        int keyPlusPointer = 8 + 6;                                    // BIGINT key + child page pointer (approx.)
        int fanout = (int) (page * 0.9 / keyPlusPointer);              // pages are rarely 100% full
        int secondaryLeaf = (int) (page * 0.9 / (8 + 8 + 5));           // (indexed BIGINT, primary key, overhead)
        int clusteredLeaf = (int) (page * 0.9 / 200);                   // whole 200-byte rows in the leaves
        System.out.printf("fan-out per internal page: about %d%n", fanout);
        System.out.printf("%15s %12s %12s%n", "rows", "secondary", "clustered");
        for (long rows : new long[]{1_000_000L, 100_000_000L, 1_000_000_000L, 10_000_000_000L})
            System.out.printf("%,15d %9d lv %9d lv%n", rows, height(rows, secondaryLeaf, fanout), height(rows, clusteredLeaf, fanout));

        long rows = 200_000;
        for (int distinct : new int[]{2, 4, 5_000, 200_000})
            System.out.printf("column with %,7d distinct values: an equality match returns about %,d row(s) (%.4f%% of the table)%n",
                    distinct, rows / distinct, 100.0 / distinct);
    }
}
```

```text title="Output"
fan-out per internal page: about 1053
           rows    secondary    clustered
      1,000,000         3 lv         3 lv
    100,000,000         3 lv         4 lv
  1,000,000,000         4 lv         4 lv
 10,000,000,000         4 lv         4 lv
column with       2 distinct values: an equality match returns about 100,000 row(s) (50.0000% of the table)
column with       4 distinct values: an equality match returns about 50,000 row(s) (25.0000% of the table)
column with   5,000 distinct values: an equality match returns about 40 row(s) (0.0200% of the table)
column with 200,000 distinct values: an equality match returns about 1 row(s) (0.0005% of the table)
```

The selectivity lines matter as much as the height: an index on a column with four values (`status`) still returns a quarter of the table per lookup, and following a quarter of the table through an index is slower than reading the table sequentially.

## Composite indexes and the leftmost prefix

An index on `(customer_id, created_at)` is sorted by `customer_id`, then by `created_at` within each customer, like a phone book sorted by surname then first name. It can serve:

| Query | Uses the index? |
|---|---|
| `WHERE customer_id = ?` | yes |
| `WHERE customer_id = ? AND created_at >= ?` | yes, both columns |
| `WHERE customer_id = ? ORDER BY created_at DESC LIMIT 5` | yes, and no sort needed |
| `WHERE created_at >= ?` | **no** (not the leftmost column); PostgreSQL 18+ can sometimes use a **skip scan** when the first column has few distinct values |
| `WHERE customer_id > ? AND created_at = ?` | only the first column narrows the range |

Column order rule of thumb: **equality columns first, then range or sort columns**. Selectivity matters less than how queries use the columns.

The following plans are from MySQL 9.3 on a 200,000-row `orders_big` table with indexes `idx_cust_created (customer_id, created_at)`, `idx_created (created_at)`, `idx_ref (ref_code)` and `idx_email (email)`:

```sql
EXPLAIN SELECT * FROM orders_big WHERE customer_id = 42;
EXPLAIN SELECT * FROM orders_big WHERE customer_id = 42 AND created_at >= '2026-01-01';
EXPLAIN SELECT customer_id, created_at FROM orders_big WHERE customer_id = 42;
EXPLAIN SELECT id, created_at FROM orders_big WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 5;
```

```text title="EXPLAIN (MySQL 9.3), abridged"
type   key               rows  Extra
ref    idx_cust_created    40  NULL
range  idx_cust_created     4  Using index condition
ref    idx_cust_created    40  Using index
ref    idx_cust_created    40  Backward index scan; Using index
```

## Covering indexes

`Using index` means the query was answered **from the index alone** (an index-only scan): no visit to the table rows. In InnoDB, every secondary index entry also contains the **primary key**, which is why `SELECT id, created_at` is covered by `(customer_id, created_at)`. PostgreSQL can add non-key payload columns with `INCLUDE`:

```sql
CREATE INDEX idx_orders_customer ON orders (customer_id, created_at) INCLUDE (status, amount);   -- PostgreSQL
```

PostgreSQL index-only scans also depend on the **visibility map**: pages recently modified must still be checked in the heap until vacuum marks them all-visible.

## When an index is not used

All from the same table:

```sql
EXPLAIN SELECT * FROM orders_big WHERE DATE(created_at) = '2026-01-05';                          -- function on the column
EXPLAIN SELECT * FROM orders_big WHERE created_at >= '2026-01-05' AND created_at < '2026-01-06';  -- rewritten as a range
EXPLAIN SELECT * FROM orders_big WHERE ref_code = 123;          -- VARCHAR column compared with a number
EXPLAIN SELECT * FROM orders_big WHERE ref_code = '00000123';   -- same type
EXPLAIN SELECT * FROM orders_big WHERE email LIKE '%42@example.com';   -- leading wildcard
EXPLAIN SELECT * FROM orders_big WHERE email LIKE 'user42@%';          -- prefix
EXPLAIN SELECT * FROM orders_big WHERE created_at >= '2025-02-01';     -- matches most of the table
EXPLAIN SELECT * FROM orders_big WHERE created_at >= '2026-02-01';     -- matches about 9%
```

```text title="EXPLAIN (MySQL 9.3), abridged"
query                              type   key          rows
DATE(created_at) = ...             ALL    NULL         199251
created_at range (one day)         range  idx_created     480
ref_code = 123 (number)            ALL    NULL         199251
ref_code = '00000123' (string)     ref    idx_ref           1
email LIKE '%42@...'               ALL    NULL         199251
email LIKE 'user42@%'              range  idx_email        40
created_at >= '2025-02-01'         ALL    NULL         199251   (possible_keys: idx_created)
created_at >= '2026-02-01'         range  idx_created   18084
```

| Cause | Why | Fix |
|---|---|---|
| function or arithmetic on the column | the index stores `created_at`, not `DATE(created_at)` | rewrite as a range on the raw column, or an **expression index** (PostgreSQL; MySQL functional key parts) |
| implicit type conversion | comparing a string column with a number converts every row's value | compare like types; fix ORM parameter types |
| leading wildcard | the index is sorted by prefix | full-text or trigram indexes (`pg_trgm`), or reverse the string |
| low selectivity | random lookups for most of the table cost more than a sequential scan | expected; the optimiser is right |
| `OR` across different columns | one index cannot serve both | `UNION`, or rely on index merge / bitmap OR |
| stale statistics | the optimiser misestimates | `ANALYZE` |

## Partial and expression indexes (PostgreSQL)

```sql
CREATE INDEX idx_open_orders ON orders (created_at) WHERE status = 'OPEN';      -- small, only hot rows
CREATE UNIQUE INDEX uq_active_email ON users (lower(email)) WHERE deleted_at IS NULL;
```

Partial indexes keep only the rows queries care about; expression indexes match `WHERE lower(email) = ?`. MySQL 8 supports functional key parts (`INDEX ((lower(email)))`) but not partial indexes.

## The cost of indexes

Every index slows every insert, every delete, and every update of its columns; it uses memory and disk, and it adds work to vacuum or purge. Audit regularly: PostgreSQL `pg_stat_user_indexes.idx_scan = 0` and MySQL `sys.schema_unused_indexes` list indexes nobody uses. Remove duplicates: `(a)` is redundant when `(a, b)` exists.

## Engineering scenario

An order search page took 4 seconds at month end. `EXPLAIN` showed a full scan: the query used `WHERE DATE(created_at) = ?` and an ORM passed the merchant reference as a number against a `VARCHAR` column. Rewriting the date as a half-open range and fixing the parameter type turned both lookups into index range scans; adding `(merchant_id, created_at)` covered the listing query, which dropped to 12 ms.

## Common mistakes

- One index per column instead of composite indexes matching queries.
- Wrong column order in composite indexes.
- Functions and type mismatches on indexed columns.
- Indexing low-selectivity columns alone.
- Never removing unused indexes.

## Interview questions

??? question "What is the leftmost-prefix rule?"
    A composite index sorted by (a, b, c) can be searched by a, by a and b, or by a, b and c, because those form prefixes of its sort order. A condition on b alone cannot seek into it (except with skip scans, when a has few values).

??? question "What is a covering index?"
    An index containing every column the query needs, so the database answers from the index without reading table rows (an index-only scan). In InnoDB, secondary indexes implicitly include the primary key.

??? question "Why might the database ignore an index on created_at?"
    A function on the column, a type mismatch, a condition matching a large share of rows (a sequential scan is cheaper), or stale statistics.

## Exercises

1. Design indexes for: `WHERE tenant_id = ? AND status = ? ORDER BY created_at DESC LIMIT 20`.
2. Using `IndexMath`, how many levels does a secondary index on 50 billion rows need?

## Summary

B+trees stay shallow thanks to large fan-out, so lookups are cheap; the question is whether a query can use the index. Order composite columns as equality first, then range or sort; cover hot queries; keep columns raw (no functions or type conversions) and prefixes anchored. Low-selectivity conditions rightly use scans. Every index has a write cost, so remove unused ones.
