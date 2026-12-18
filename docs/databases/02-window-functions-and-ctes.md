---
level: Intermediate
priority: critical
summary: Window functions and common table expressions, ROW_NUMBER, RANK and DENSE_RANK, top-N per group, running totals and moving averages with frames, LAG and LEAD, the window-after-WHERE trap, recursive CTEs for hierarchies, and gaps-and-islands for streaks, all verified on MySQL.
objectives:
  - Use ranking, aggregate and offset window functions with partitions and frames
  - Solve top-N per group, running totals and streak problems
  - Traverse hierarchies with recursive CTEs
related: [databases/01-sql-fundamentals-that-interviews-test.md, databases/11-sql-interview-questions.md]
refs: [pg-window-tutorial, pg-with]
---
# Window functions and CTEs

## Window functions

A window function computes a value **for each row** from a set of related rows, without collapsing them like `GROUP BY`:

```sql
function(...) OVER (PARTITION BY ... ORDER BY ... [frame])
```

- `PARTITION BY` splits rows into independent groups.
- `ORDER BY` orders rows inside each partition.
- the **frame** (`ROWS BETWEEN 2 PRECEDING AND CURRENT ROW`) chooses which rows an aggregate sees. With `ORDER BY` and no frame, the default is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` (a running total; ties are included together).

## Ranking

```sql
SELECT name, salary,
       ROW_NUMBER() OVER w AS rn, RANK() OVER w AS rnk, DENSE_RANK() OVER w AS drnk
FROM employees WHERE dept_id = 1
WINDOW w AS (ORDER BY salary DESC)
ORDER BY rn;
```

```text title="Result (MySQL 9.3)"
name  salary  rn  rnk  drnk
Asha  250000  1   1    1
Ben   180000  2   2    2
Chen  180000  3   2    2
Dina  120000  4   4    3
```

`ROW_NUMBER` breaks ties arbitrarily (add a tiebreaker column to make it deterministic), `RANK` leaves gaps after ties, `DENSE_RANK` does not.

**Top 2 salaries per department**, keeping ties:

```sql
SELECT dept, name, salary FROM (
  SELECT d.name AS dept, e.name, e.salary,
         DENSE_RANK() OVER (PARTITION BY e.dept_id ORDER BY e.salary DESC) AS r
  FROM employees e JOIN departments d ON d.id = e.dept_id) t
WHERE r <= 2
ORDER BY dept, salary DESC, name;
```

```text title="Result (MySQL 9.3)"
dept         name  salary
Engineering  Asha  250000
Engineering  Ben   180000
Engineering  Chen  180000
Sales        Eli   150000
Sales        Fay    95000
Sales        Gus    95000
Support      Hana   90000
```

The filter on `r` must be in an **outer** query: window functions are computed after `WHERE` (PostgreSQL 19 and some other engines also offer `QUALIFY`-style shortcuts only in specific forms; the subquery works everywhere).

## Running totals, LAG and moving averages

```sql
SELECT ordered_on, customer, amount,
       SUM(amount) OVER (ORDER BY ordered_on, id)                       AS running,
       SUM(amount) OVER (PARTITION BY customer ORDER BY ordered_on, id) AS per_customer
FROM orders ORDER BY ordered_on, id;
```

```text title="Result (MySQL 9.3)"
ordered_on  customer  amount  running  per_customer
2026-01-03  acme      120.00  120.00   120.00
2026-01-03  globex     80.00  200.00    80.00
2026-01-05  acme      200.00  400.00   320.00
2026-01-09  acme       50.00  450.00   370.00
2026-01-10  globex    300.00  750.00   380.00
2026-01-10  initech    40.00  790.00    40.00
2026-01-12  acme       75.00  865.00   445.00
```

Including `id` in the `ORDER BY` matters: with only `ordered_on`, the two orders on 2026-01-03 are **peers** under the default `RANGE` frame and would both show 200.00.

`LAG(amount) OVER (PARTITION BY customer ORDER BY ordered_on)` gives the previous row's value: acme's changes are `NULL, 80.00, -150.00, 25.00`. A 3-order moving average uses an explicit frame, `AVG(amount) OVER (ORDER BY ordered_on, id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`, giving `120.00, 100.00, 133.33, 110.00, 183.33, 130.00, 138.33`.

## The window-after-WHERE trap

"Show employees earning above their department average, with that average":

```sql
SELECT name, salary, ROUND(AVG(salary) OVER (PARTITION BY dept_id)) AS dept_avg
FROM employees
WHERE dept_id IS NOT NULL
  AND salary > (SELECT AVG(salary) FROM employees e2 WHERE e2.dept_id = employees.dept_id)
ORDER BY name;
```

```text title="Result (MySQL 9.3)"
name  salary  dept_avg
Asha  250000  250000
Eli   150000  150000
```

The employees are right, but `dept_avg` is wrong: the window averaged only the rows that **survived the WHERE**. Compute the window in a subquery first, then filter outside:

```sql
SELECT name, salary, dept_avg FROM (
  SELECT name, salary, ROUND(AVG(salary) OVER (PARTITION BY dept_id)) AS dept_avg
  FROM employees WHERE dept_id IS NOT NULL) t
WHERE salary > dept_avg ORDER BY name;
```

This returns Asha with 182500 and Eli with 113333, the real averages.

## Common table expressions

A CTE (`WITH name AS (...)`) names a subquery so a query reads top to bottom. Both PostgreSQL (since 12) and MySQL may inline it like a subquery; PostgreSQL's `AS MATERIALIZED` forces it to be computed once.

**Recursive CTEs** walk hierarchies and graphs: an anchor query, `UNION ALL`, and a recursive part that joins to the CTE itself.

```sql
WITH RECURSIVE chain AS (
  SELECT id, name, manager_id, 0 AS depth, CAST(name AS CHAR(200)) AS path
  FROM employees WHERE manager_id IS NULL
  UNION ALL
  SELECT e.id, e.name, e.manager_id, c.depth + 1, CONCAT(c.path, ' > ', e.name)
  FROM employees e JOIN chain c ON e.manager_id = c.id)
SELECT depth, path FROM chain ORDER BY path;
```

```text title="Result (MySQL 9.3)"
depth  path
0      Asha
1      Asha > Ben
1      Asha > Chen
1      Asha > Eli
2      Asha > Eli > Fay
3      Asha > Eli > Fay > Dina
2      Asha > Eli > Gus
1      Asha > Hana
1      Asha > Ivo
```

Guard against cycles in real data: limit depth, or track the path and stop when a node repeats (PostgreSQL 14+ has a `CYCLE` clause). MySQL stops runaway recursion at `cte_max_recursion_depth` (1000 by default).

## Gaps and islands: streaks

"Longest run of consecutive login days per user". Trick: within a streak, `login_day − ROW_NUMBER()` is **constant**, so it can be grouped on.

```sql
SELECT user_name, MIN(login_day) AS streak_start, MAX(login_day) AS streak_end, COUNT(*) AS days
FROM (SELECT user_name, login_day,
             ROW_NUMBER() OVER (PARTITION BY user_name ORDER BY login_day) AS rn
      FROM logins) t
GROUP BY user_name, DATE_SUB(login_day, INTERVAL rn DAY)     -- PostgreSQL: login_day - rn::int
ORDER BY user_name, streak_start;
```

```text title="Result (MySQL 9.3)"
user_name  streak_start  streak_end  days
ana        2026-03-01    2026-03-03  3
ana        2026-03-05    2026-03-06  2
raj        2026-03-02    2026-03-02  1
raj        2026-03-04    2026-03-07  4
```

Wrap it once more with `MAX(days)` per user for the longest streak: ana 3, raj 4.

## Common mistakes

- Filtering on a window result in the same query's `WHERE`.
- Running totals without a unique tiebreaker in `ORDER BY` (peers share a value).
- `ROW_NUMBER` for "top N" when ties should be kept (use `DENSE_RANK`).
- Recursive CTEs without a cycle guard.

## Interview questions

??? question "RANK versus DENSE_RANK versus ROW_NUMBER?"
    ROW_NUMBER gives unique numbers (ties broken arbitrarily), RANK gives ties the same rank and skips the following ranks, DENSE_RANK gives ties the same rank without gaps.

??? question "How do you get the top 3 products per category?"
    Compute DENSE_RANK (or ROW_NUMBER) partitioned by category and ordered by the metric in a subquery or CTE, then filter rank ≤ 3 in the outer query.

??? question "How do you find consecutive-day streaks?"
    Gaps and islands: subtract ROW_NUMBER (in days) from the date; consecutive dates share the same result, so group by it.

## Exercises

1. For each customer, show each order and the number of days since their previous order.
2. Find the first date on which cumulative revenue exceeded 500.

## Summary

Window functions compute per-row values over partitions with optional frames: ranking, running aggregates and offsets. They run after WHERE, so filter on them in an outer query and compute them before filtering when they must see all rows. CTEs structure queries, and recursive CTEs walk hierarchies with cycle guards. Gaps and islands turns streak problems into grouping.
