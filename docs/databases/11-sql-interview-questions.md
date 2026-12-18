---
level: Senior
priority: critical
summary: SQL and database interview preparation, ten classic SQL problems with verified answers (second highest salary, earning more than the manager, duplicates, pivots, medians, deduplication, moving averages), a list of conceptual questions with short answers, and a database design mock interview.
objectives:
  - Solve classic SQL interview problems fluently
  - Answer conceptual database questions concisely
  - Run a database design discussion with clear trade-offs
related: [databases/01-sql-fundamentals-that-interviews-test.md, databases/02-window-functions-and-ctes.md, quick-revision/databases/databases.md]
refs: [use-the-index-luke, pg-iso]
---
# SQL interview questions

All queries use the [sample data](index.md#the-sample-data); results are from MySQL 9.3.

## Ten classic SQL problems

**1. Second (or Nth) highest salary.** Use `DENSE_RANK` so ties do not shift the answer; return nothing (not an error) if it does not exist.

```sql
SELECT DISTINCT salary FROM (
  SELECT salary, DENSE_RANK() OVER (ORDER BY salary DESC) AS r FROM employees) t
WHERE r = 2;                                                   -- 180000
-- Without windows, Nth distinct: SELECT DISTINCT salary FROM employees ORDER BY salary DESC LIMIT 1 OFFSET 2;  -- 3rd: 150000
```

**2. Employees earning more than their manager** (self-join):

```sql
SELECT e.name, e.salary, m.name AS manager, m.salary AS manager_salary
FROM employees e JOIN employees m ON m.id = e.manager_id
WHERE e.salary > m.salary;                                     -- Dina 120000, manager Fay 95000
```

**3. Duplicates**:

```sql
SELECT salary, COUNT(*) AS n, GROUP_CONCAT(name ORDER BY name) AS who   -- PostgreSQL: string_agg(name, ',' ORDER BY name)
FROM employees GROUP BY salary HAVING COUNT(*) > 1 ORDER BY salary DESC;
-- 180000  2  Ben,Chen
--  95000  2  Fay,Gus
```

**4. Departments with no employees**: anti-join or `NOT EXISTS`, never `NOT IN` on a nullable column ([why](01-sql-fundamentals-that-interviews-test.md#the-not-in-trap)). Headcount including empty departments uses `LEFT JOIN` and `COUNT(e.id)`: Engineering 4, Sales 3, Support 1, Legal 0.

**5. Top N per group**: `DENSE_RANK() OVER (PARTITION BY ... ORDER BY ...)` in a subquery ([window functions](02-window-functions-and-ctes.md#ranking)).

**6. Pivot rows into columns** with conditional aggregation:

```sql
SELECT customer,
       SUM(CASE WHEN ordered_on <  '2026-01-08' THEN amount ELSE 0 END) AS first_week,
       SUM(CASE WHEN ordered_on >= '2026-01-08' THEN amount ELSE 0 END) AS later,
       SUM(amount) AS total
FROM orders GROUP BY customer ORDER BY total DESC;
```

```text title="Result (MySQL 9.3)"
customer  first_week  later   total
acme      320.00      125.00  445.00
globex     80.00      300.00  380.00
initech     0.00       40.00   40.00
```

**7. Percentage of total**: an aggregate inside a window, `SUM(SUM(amount)) OVER ()`:

```sql
SELECT customer, SUM(amount) AS total,
       ROUND(100 * SUM(amount) / SUM(SUM(amount)) OVER (), 1) AS pct
FROM orders GROUP BY customer ORDER BY total DESC;            -- acme 51.4, globex 43.9, initech 4.6
```

**8. Median** without a built-in (PostgreSQL has `percentile_cont(0.5) WITHIN GROUP (ORDER BY salary)`):

```sql
SELECT AVG(salary) AS median FROM (
  SELECT salary, ROW_NUMBER() OVER (ORDER BY salary) AS rn, COUNT(*) OVER () AS n FROM employees) t
WHERE rn IN (FLOOR((n + 1) / 2), FLOOR((n + 2) / 2));          -- 120000 (9 rows: the 5th value)
```

**9. Delete duplicates, keep the lowest id**:

```sql
DELETE c FROM contacts c JOIN contacts k ON k.email = c.email AND k.id < c.id;     -- MySQL
-- PostgreSQL: DELETE FROM contacts c USING contacts k WHERE k.email = c.email AND k.id < c.id;
-- before: 1 a, 2 b, 3 a, 4 c, 5 b, 6 a     after: 1 a, 2 b, 4 c
```

Then add a unique constraint so it cannot happen again.

**10. Streaks and moving averages**: gaps and islands ([streaks](02-window-functions-and-ctes.md#gaps-and-islands-streaks)) and frames, `AVG(amount) OVER (ORDER BY ordered_on, id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`.

## Conceptual questions, short answers

??? question "What happens when you run a SELECT?"
    Parse, rewrite (views), plan using statistics and cost, execute the plan tree reading pages through the buffer cache, and return rows; in MVCC engines the snapshot decides visible versions.

??? question "Clustered versus non-clustered index?"
    A clustered index stores rows in key order (InnoDB primary key, SQL Server clustered index); a non-clustered index stores keys with pointers (or the primary key) to rows. PostgreSQL tables are heaps; all indexes are secondary.

??? question "Why not index every column?"
    Each index slows writes, uses memory and storage, adds vacuum or purge work, and may never be used; composite indexes matching real queries beat many single-column ones.

??? question "What is a phantom read?"
    A repeated query returns new rows inserted by another committed transaction. Snapshots prevent it for plain reads; InnoDB uses gap locks for locking reads; Serializable prevents it in general.

??? question "Optimistic versus pessimistic locking?"
    Optimistic detects conflicts at write time with a version and retries, good for low contention; pessimistic locks rows up front, good for high contention.

??? question "How do you speed up a slow query?"
    EXPLAIN ANALYZE it, compare estimated and actual rows, then fix the cause: index, sargable predicate, statistics, pagination, N+1, or fewer columns and rows.

??? question "SQL or NoSQL for a new service?"
    Default to relational for transactional data with relationships and evolving queries; choose a key-value or wide-column store for huge scale with known access patterns, or a document store for self-contained aggregates. See [choosing a database](../hld/06-databases/index.md).

??? question "What is the difference between DELETE, TRUNCATE and DROP?"
    DELETE removes rows one by one with full logging and triggers and can use WHERE; TRUNCATE removes all rows quickly by deallocating storage (transactional in PostgreSQL, implicit commit in MySQL); DROP removes the table itself.

## Mock interview: design the schema for a ticket booking system

**Prompt (45 minutes):** events with seats; users hold seats for 10 minutes and then pay; no seat may be sold twice.

Strong answer outline:

1. **Tables**: `events`, `seats(event_id, seat_no, PRIMARY KEY (event_id, seat_no))`, `holds(event_id, seat_no, user_id, expires_at)`, `bookings(event_id, seat_no UNIQUE per event, user_id, payment_id)`.
2. **No double sale**: a unique constraint on `(event_id, seat_no)` in `bookings` is the final guard; holds use either a unique key on the seat plus expiry cleanup, or `UPDATE seats SET held_by = ?, held_until = now() + interval '10 minutes' WHERE event_id = ? AND seat_no = ? AND (held_until IS NULL OR held_until < now())`, which checks and claims atomically.
3. **Contention**: hot events mean many users race for seats; single-statement claims avoid long locks; `SKIP LOCKED` for "give me any 2 adjacent seats".
4. **Payments**: book in one transaction after payment authorisation, with an idempotency key; expired holds released by a job or by the conditional update.
5. **Scale**: index `(event_id, held_until)`; partition bookings by event date; read seat maps from a cache with short TTL, but always claim on the primary.
6. **Failure cases**: payment succeeds after hold expiry (refund or honour if still free), duplicate submissions (idempotency), and clock skew (use database time).

## Summary

Practise the ten classic problems until window functions, self-joins, anti-joins and conditional aggregation come naturally, and answer conceptual questions in two sentences with a trade-off. In design rounds, let constraints guarantee correctness, use atomic conditional updates for contention, and explain indexes, partitioning and failure handling.
