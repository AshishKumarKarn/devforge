---
level: Senior
priority: critical
summary: Reading query plans in PostgreSQL and MySQL, EXPLAIN and EXPLAIN ANALYZE, scan types, cost and cardinality estimates and statistics, join algorithms (nested loop, hash join, merge join) with when each wins, keyset versus offset pagination measured, the N+1 problem, and a repeatable tuning method.
objectives:
  - Read EXPLAIN and EXPLAIN ANALYZE output and spot the expensive step
  - Explain nested loop, hash and merge joins and when each wins
  - Fix common performance problems such as deep pagination and N+1 queries
related: [databases/04-indexing-in-practice.md, databases/10-scaling-and-operations.md, spring-boot/06-transactions-and-data-access.md]
refs: [pg-explain, mysql-explain, mysql-hash-join]
---
# Query plans and optimisation

## How the planner decides

The optimiser turns SQL into a **plan**: a tree of operators (scans, joins, sorts, aggregates). It estimates the **cost** of alternatives from **statistics** (row counts, distinct values, histograms, most common values) and picks the cheapest. Most bad plans come from **wrong row estimates**, so the first thing to compare in `EXPLAIN ANALYZE` is **estimated versus actual rows**.

| | PostgreSQL | MySQL |
|---|---|---|
| show the plan | `EXPLAIN` | `EXPLAIN`, `EXPLAIN FORMAT=TREE` |
| run it and show actual times and rows | `EXPLAIN (ANALYZE, BUFFERS)` | `EXPLAIN ANALYZE` (tree format) |
| refresh statistics | `ANALYZE table` (autovacuum does it too) | `ANALYZE TABLE` |
| find slow queries | `pg_stat_statements` | slow query log, `performance_schema` / `sys` |

`EXPLAIN ANALYZE` **executes** the query: wrap data-changing statements in a transaction you roll back.

## Scan types

| PostgreSQL | MySQL `type` | Meaning |
|---|---|---|
| Seq Scan | `ALL` | read the whole table |
| Index Scan | `ref`, `range`, `eq_ref` | walk the index, fetch rows |
| Index Only Scan | `Extra: Using index` | answer from the index |
| Bitmap Index + Heap Scan | (index merge) | collect matching row locations, then read pages in order |
| — | `const` / `eq_ref` | at most one row via a unique key |

A MySQL `EXPLAIN ANALYZE` of the "latest 5 orders of a customer" query from the [indexing lesson](04-indexing-in-practice.md):

```text title="EXPLAIN ANALYZE (MySQL 9.3)"
-> Limit: 5 row(s)  (cost=14 rows=5) (actual time=0.0496..0.0513 rows=5 loops=1)
    -> Index lookup on orders_big using idx_cust_created (customer_id = 42) (reverse)
       (cost=14 rows=40) (actual time=0.0492..0.0507 rows=5 loops=1)
```

Reading it: the index is walked backwards (newest first) and stops after 5 rows; no sort; about 50 microseconds.

## Join algorithms

| Algorithm | How | Cost | Wins when |
|---|---|---|---|
| **Nested loop** | for each outer row, look up matches in the inner input | `outer × inner lookup` | the outer side is small and the inner side has an index on the join key |
| **Hash join** | build a hash table on the smaller input, probe with the other | `build + probe`, linear | large inputs, equality joins, no useful index |
| **Merge join** | walk two inputs sorted on the join key | `sort costs + linear merge` | both inputs already sorted (indexes) or huge |

```java title="JoinAlgorithms.java"
import java.util.*;

public class JoinAlgorithms {
    record Order(int id, int customerId) {}
    record Customer(int id, String segment) {}

    public static void main(String[] args) {
        List<Customer> customers = new ArrayList<>();
        for (int i = 0; i < 5_000; i++) customers.add(new Customer(i, List.of("retail", "sme", "enterprise").get(i % 3)));
        List<Order> orders = new ArrayList<>();
        for (int i = 1; i <= 200_000; i++) orders.add(new Order(i, i % 5_000));

        long naive = (long) orders.size() * customers.size();          // nested loop without an index

        Map<Integer, Customer> hash = new HashMap<>();                  // hash join: build on the small side
        for (Customer c : customers) hash.put(c.id(), c);
        Map<String, Integer> bySegment = new TreeMap<>();
        long probes = 0;
        for (Order o : orders) { probes++; bySegment.merge(hash.get(o.customerId()).segment(), 1, Integer::sum); }
        long hashWork = customers.size() + probes;

        int depth = 32 - Integer.numberOfLeadingZeros(customers.size());   // index nested loop: B-tree probe per row
        long indexNl = (long) orders.size() * depth;

        List<Order> sortedOrders = new ArrayList<>(orders);             // merge join: sort both, then one pass
        sortedOrders.sort(Comparator.comparingInt(Order::customerId));
        int i = 0, j = 0; long mergeSteps = 0, matches = 0;
        while (i < sortedOrders.size() && j < customers.size()) {
            mergeSteps++;
            int a = sortedOrders.get(i).customerId(), b = customers.get(j).id();
            if (a == b) { matches++; i++; } else if (a < b) i++; else j++;
        }

        System.out.printf("orders %,d x customers %,d%n", orders.size(), customers.size());
        System.out.printf("nested loop, no index:      %,15d comparisons%n", naive);
        System.out.printf("index nested loop:          %,15d key comparisons (%d per probe)%n", indexNl, depth);
        System.out.printf("hash join:                  %,15d build + probe steps%n", hashWork);
        System.out.printf("merge join (after sorting): %,15d merge steps, %,d matches%n", mergeSteps, matches);
        System.out.println("orders per segment (all algorithms agree): " + bySegment);
    }
}
```

```text title="Output"
orders 200,000 x customers 5,000
nested loop, no index:        1,000,000,000 comparisons
index nested loop:                2,600,000 key comparisons (13 per probe)
hash join:                          205,000 build + probe steps
merge join (after sorting):         204,999 merge steps, 200,000 matches
orders per segment (all algorithms agree): {enterprise=66640, retail=66680, sme=66680}
```

MySQL 9.3 chose exactly these strategies on the real tables. With an index on the join key (`customers_big.id` is the primary key), a **nested loop** with a single-row lookup per order; joining on an **unindexed** column, a **hash join** building on the smaller table:

```text title="EXPLAIN FORMAT=TREE (MySQL 9.3), abridged"
-- JOIN customers_big c ON c.id = o.customer_id WHERE o.status = 'PAID'
-> Nested loop inner join  (cost=27164 rows=19925)
    -> Filter: (o.status = 'PAID')  -> Table scan on o (rows=199251)
    -> Single-row index lookup on c using PRIMARY (id = o.customer_id)

-- JOIN customers_big c ON c.segment = o.status        (no index on either column)
-> Inner hash join (o.status = c.segment)
    -> Table scan on o (rows=199251)
    -> Hash
        -> Table scan on c (rows=5000)
```

MySQL implements hash joins since 8.0.18 and has no merge join; PostgreSQL implements all three.

## Pagination: OFFSET versus keyset

`LIMIT 10 OFFSET 150000` must read and discard 150,000 rows. **Keyset** (seek) pagination remembers the last key and continues from it. Measured with MySQL's handler counters (rows read via the index):

```sql
SELECT id FROM orders_big ORDER BY id LIMIT 10 OFFSET 150000;   -- Handler_read_next = 150,009
SELECT id FROM orders_big WHERE id > 150000 ORDER BY id LIMIT 10; -- Handler_read_next = 9
```

Both return ids 150001 to 150010; one reads 15,000 times more rows. For non-unique sort keys, page on a tuple: `WHERE (created_at, id) < (?, ?) ORDER BY created_at DESC, id DESC`. The trade-off: no "jump to page 750", which users rarely need.

## The N+1 problem

Loading 50 orders and then each order's lines separately runs 51 queries. In an ORM it hides behind lazy loading. Fix with a join, `IN (...)` batch loading, or entity graphs; detect it by counting statements per request in tests and logs. See [Spring data access](../spring-boot/06-transactions-and-data-access.md).

## A tuning method

1. **Find** the queries that matter: highest total time (`pg_stat_statements`, slow log), not the single slowest.
2. **Explain with ANALYZE**; compare estimated and actual rows; find the step with the largest time or rows.
3. **Fix the cause**: missing or wrong index, non-sargable predicate, stale statistics, deep offset, N+1, returning too many columns or rows.
4. **Verify** with the same plan and realistic data and parameters (plans differ by value).
5. **Prevent**: plan regression checks for key queries, slow-query alerts.

## Common mistakes

- Tuning from `EXPLAIN` without `ANALYZE` (estimates can be far off).
- Testing on tiny development data where every plan is a full scan.
- `SELECT *` defeating covering indexes.
- Deep `OFFSET` pagination on large tables.
- Forgetting that `EXPLAIN ANALYZE` runs `UPDATE` and `DELETE` for real.

## Interview questions

??? question "Nested loop, hash join or merge join: when does each win?"
    Nested loop when one side is small and the other has an index on the join key; hash join for large unsorted equality joins; merge join when both inputs are already sorted on the key or too large for memory.

??? question "Why is OFFSET pagination slow for deep pages?"
    The database must produce and discard all skipped rows. Keyset pagination seeks directly to the last seen key using the index, so each page costs the same.

??? question "The plan estimates 10 rows but 2 million come back. What now?"
    Statistics are stale or inadequate (correlated columns, skew): run ANALYZE, raise the statistics target or add extended statistics (PostgreSQL), and check for predicates the planner cannot estimate.

## Exercises

1. In `JoinAlgorithms`, make customers 200,000 and orders 5,000. Which algorithm's cost changes most?
2. Write keyset pagination for `ORDER BY created_at DESC` where `created_at` is not unique.

## Summary

The planner chooses plans from cost estimates built on statistics; compare estimated and actual rows to find bad plans. Nested loops suit small outer inputs with indexed lookups, hash joins large equality joins, merge joins sorted inputs. Replace deep offsets with keyset pagination, eliminate N+1 queries, and tune by total time with EXPLAIN ANALYZE and realistic data.
