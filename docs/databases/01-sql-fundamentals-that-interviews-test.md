---
level: Intermediate
priority: critical
summary: The SQL fundamentals that interviews probe, logical query processing order, inner, left and anti joins, the NOT IN with NULL trap, three-valued logic, COUNT variants, GROUP BY and HAVING, and why a filter in WHERE turns a left join into an inner join, all verified on MySQL.
objectives:
  - Predict query results including NULLs and outer joins
  - Choose between joins, EXISTS and IN correctly
  - Write aggregations with GROUP BY and HAVING
related: [databases/02-window-functions-and-ctes.md, databases/11-sql-interview-questions.md]
refs: [pg-select, use-the-index-luke]
---
# SQL fundamentals that interviews test

## Logical processing order

SQL is written `SELECT ... FROM ... WHERE ... GROUP BY ... HAVING ... ORDER BY`, but it is **evaluated** in a different logical order. Knowing it answers most "why does this fail" questions:

| Step | Clause | Consequence |
|---|---|---|
| 1 | `FROM` and `JOIN ... ON` | rows are combined first |
| 2 | `WHERE` | filters **rows**; cannot use aggregates or column aliases from SELECT |
| 3 | `GROUP BY` | forms groups |
| 4 | `HAVING` | filters **groups**; can use aggregates |
| 5 | window functions | computed over the rows that survived steps 1 to 4 |
| 6 | `SELECT` | expressions and aliases |
| 7 | `DISTINCT` | removes duplicates |
| 8 | `ORDER BY` | can use aliases |
| 9 | `LIMIT` / `OFFSET` / `FETCH` | last |

The optimiser may execute in any order that gives the same result; this is the **meaning**, not the execution plan.

## Joins

| Join | Returns |
|---|---|
| `INNER JOIN` | only matching pairs |
| `LEFT JOIN` | every left row; right columns `NULL` when nothing matches |
| `FULL OUTER JOIN` | both sides, `NULL`-padded (PostgreSQL; MySQL lacks it, emulate with `UNION` of two left joins) |
| `CROSS JOIN` | every combination |
| **anti-join** | left rows with **no** match: `LEFT JOIN ... WHERE right.key IS NULL` or `NOT EXISTS` |
| **semi-join** | left rows with **at least one** match, each once: `EXISTS` or `IN` |

```sql
SELECT e.name, d.name AS dept FROM employees e LEFT JOIN departments d ON d.id = e.dept_id ORDER BY e.id;
```

```text title="Result (MySQL 9.3)"
name  dept
Asha  Engineering
Ben   Engineering
Chen  Engineering
Dina  Engineering
Eli   Sales
Fay   Sales
Gus   Sales
Hana  Support
Ivo   NULL
```

An inner join would drop Ivo silently, the most common source of "the report is missing people".

## The NOT IN trap

Which departments have no employees? Three ways to ask, and one gives the wrong answer:

```sql
-- 1. anti-join
SELECT d.name FROM departments d LEFT JOIN employees e ON e.dept_id = d.id WHERE e.id IS NULL;
-- 2. NOT EXISTS
SELECT name FROM departments d WHERE NOT EXISTS (SELECT 1 FROM employees e WHERE e.dept_id = d.id);
-- 3. NOT IN
SELECT name FROM departments WHERE id NOT IN (SELECT dept_id FROM employees);
```

```text title="Result (MySQL 9.3)"
1. anti-join:  Legal
2. NOT EXISTS: Legal
3. NOT IN:     (no rows)
```

`NOT IN` returns **nothing** because Ivo's `dept_id` is `NULL`. `4 NOT IN (1, 2, 3, NULL)` means `4 <> 1 AND 4 <> 2 AND 4 <> 3 AND 4 <> NULL`, and `4 <> NULL` is **unknown**, so the whole condition is never true. Prefer `NOT EXISTS`, or filter `WHERE dept_id IS NOT NULL` in the subquery.

## Three-valued logic

Comparisons with `NULL` are `UNKNOWN`, and `WHERE` keeps only `TRUE`:

- `NULL = NULL` is unknown: use `IS NULL`, `IS NOT DISTINCT FROM` (PostgreSQL) or `<=>` (MySQL).
- `UNKNOWN AND FALSE` is false; `UNKNOWN OR TRUE` is true; otherwise unknown propagates.
- Aggregates ignore `NULL`s, except `COUNT(*)`.

```sql
SELECT COUNT(*), COUNT(dept_id), COUNT(DISTINCT dept_id) FROM employees;
```

```text title="Result (MySQL 9.3)"
COUNT(*)  COUNT(dept_id)  COUNT(DISTINCT dept_id)
9         8               3
```

## GROUP BY and HAVING

```sql
SELECT d.name, COUNT(*) AS staff, ROUND(AVG(e.salary)) AS avg_salary
FROM employees e JOIN departments d ON d.id = e.dept_id
GROUP BY d.name
HAVING AVG(e.salary) > 100000
ORDER BY avg_salary DESC;
```

```text title="Result (MySQL 9.3)"
name         staff  avg_salary
Engineering  4      182500
Sales        3      113333
```

Every selected column must be grouped or aggregated (PostgreSQL enforces it; MySQL enforces it by default with `ONLY_FULL_GROUP_BY`).

## WHERE versus ON in a left join

Count each department's employees earning over 100,000, **including** departments with none:

```sql
-- condition in ON: filters the right side, keeps every department
SELECT d.name, COUNT(e.id) FROM departments d
LEFT JOIN employees e ON e.dept_id = d.id AND e.salary > 100000
GROUP BY d.name ORDER BY d.name;

-- condition in WHERE: removes the NULL-padded rows, so it behaves like an inner join
SELECT d.name, COUNT(e.id) FROM departments d
LEFT JOIN employees e ON e.dept_id = d.id
WHERE e.salary > 100000
GROUP BY d.name ORDER BY d.name;
```

```text title="Result (MySQL 9.3)"
ON version            WHERE version
Engineering  4        Engineering  4
Legal        0        Sales        1
Sales        1
Support      0
```

Use `COUNT(e.id)`, not `COUNT(*)`, so unmatched departments count 0, not 1.

## Common mistakes

- `NOT IN` against a nullable column.
- `= NULL` instead of `IS NULL`.
- Filtering the right table of a `LEFT JOIN` in `WHERE`.
- `COUNT(*)` after a left join (counts the padding row).
- Using `WHERE` for aggregate conditions instead of `HAVING`, or `HAVING` for row filters (slower: rows are grouped first).

## Interview questions

??? question "What is the difference between WHERE and HAVING?"
    WHERE filters rows before grouping and cannot use aggregates; HAVING filters groups after aggregation. Put row conditions in WHERE so fewer rows are grouped.

??? question "Why can NOT IN return no rows?"
    If the subquery returns a NULL, every NOT IN comparison is unknown rather than true, so no row qualifies. NOT EXISTS does not have this problem.

??? question "EXISTS or IN?"
    Semantically equivalent for semi-joins without NULL issues; modern optimisers usually produce the same plan. Prefer NOT EXISTS over NOT IN for anti-joins because of NULLs.

## Exercises

1. List employees whose department has more than two people, using a subquery and then a join.
2. Rewrite the anti-join with `EXCEPT` (PostgreSQL; MySQL supports `EXCEPT` since 8.0.31) and compare.

## Summary

Think in logical order: FROM and joins, WHERE, GROUP BY, HAVING, windows, SELECT, ORDER BY, LIMIT. Outer joins pad with NULLs, and filters on the padded side belong in ON. NULL makes comparisons unknown, which breaks NOT IN; use NOT EXISTS. Count columns, not stars, after outer joins.
