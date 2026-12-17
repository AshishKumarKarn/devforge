---
level: Senior
summary: OLTP versus OLAP, row versus column storage, bitmap and run-length compression, vectorised execution, sort orders, and materialised aggregates.
objectives:
  - Distinguish OLTP and OLAP workloads and why analytics moved to separate systems
  - Explain column storage, bitmap and run-length encoding with a working example
  - Explain how column stores handle sort orders, writes and pre-computed aggregates
related: [hld/14-famous-system-designs/realtime-analytics.md, hld/00-foundations/06-storage-engines/06-b-trees.md]
refs: [ddia, parquet, clickhouse]
---
# Column-oriented storage and analytics

## OLTP versus OLAP

| | OLTP (transaction processing) | OLAP (analytics) |
|---|---|---|
| Typical query | fetch or update a few rows by key | aggregate millions or billions of rows |
| Writes | small, random, low-latency, from users | bulk loads (ETL) or event streams |
| Users | customers through an application | analysts, dashboards, data scientists |
| Data | current state | history of events |
| Size | gigabytes to terabytes | terabytes to petabytes |
| Bottleneck | disk seeks, locking | disk and memory **bandwidth** |
| Storage layout | row-oriented (B-trees, LSM) | **column-oriented** |

Running large analytic scans on the OLTP database hurts its latency, so analytics usually lives in a separate **data warehouse** (or lakehouse) fed by ETL or CDC: Snowflake, BigQuery, Redshift, ClickHouse, Druid, or Parquet files queried by Spark and Trino. Warehouse schemas are typically **star schemas**: a large **fact table** of events with foreign keys to smaller **dimension tables** (product, date, store, customer).

## Row versus column layout

A fact table may have 100 or more columns, but a typical query touches four or five. A row store must read every column of every row; a **column store** keeps each column in its own file (or block), all in the same row order, and reads **only the columns the query uses**.

```mermaid
flowchart LR
    subgraph row["Row-oriented: one row together"]
        R1["2026-12-01 | IN | phone | 3 | 899 | ..."]
        R2["2026-12-01 | US | case | 1 | 19 | ..."]
    end
    subgraph col["Column-oriented: one column together"]
        C1["date: 2026-12-01, 2026-12-01, ..."]
        C2["country: IN, US, ..."]
        C3["amount: 899, 19, ..."]
    end
```

Column storage is not only for SQL: **Parquet** is a columnar file format for nested documents, based on Google's Dremel. (Note that the "column families" of Cassandra and HBase are not column-oriented in this sense: they store a row's columns together.)

## Compression: bitmaps and run-length encoding

A column contains many repeated values, so it compresses very well. For a column with few distinct values, store one **bitmap** per value (bit i set if row i has that value), and **run-length encode** the bitmaps, which are mostly zeros. Filters become bitwise operations.

```java title="ColumnStoreDemo.java"
import java.util.*;

public class ColumnStoreDemo {
    /** Alternating run lengths: zeros, ones, zeros, ... (a bitmap that starts with a 1 begins with a run of 0 zeros). */
    static List<Integer> runLengths(BitSet bits, int n) {
        List<Integer> runs = new ArrayList<>();
        boolean current = false;
        int length = 0;
        for (int i = 0; i < n; i++) {
            if (bits.get(i) == current) length++;
            else { runs.add(length); current = !current; length = 1; }
        }
        runs.add(length);
        return runs;
    }

    static String show(BitSet b, int n) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) sb.append(b.get(i) ? '1' : '0');
        return sb.toString();
    }

    static Map<String, BitSet> bitmaps(String[] column) {
        Map<String, BitSet> maps = new TreeMap<>();
        for (int i = 0; i < column.length; i++) maps.computeIfAbsent(column[i], k -> new BitSet()).set(i);
        return maps;
    }

    public static void main(String[] args) {
        String[] country = {"IN", "IN", "US", "DE", "IN", "US", "US", "IN", "DE", "DE",
                            "IN", "US", "IN", "IN", "FR", "US", "IN", "DE", "US", "IN"};
        int[] amount = {899, 120, 19, 450, 75, 300, 60, 999, 35, 80, 15, 220, 640, 10, 500, 45, 330, 90, 70, 25};
        int n = country.length;

        Map<String, BitSet> maps = bitmaps(country);
        maps.forEach((value, bits) -> System.out.printf("%s  %s  runs %s%n", value, show(bits, n), runLengths(bits, n)));

        BitSet match = (BitSet) maps.get("DE").clone();
        match.or(maps.get("FR"));                               // WHERE country IN ('DE', 'FR')
        int total = match.stream().map(i -> amount[i]).sum();   // read the amount column only for matching rows
        System.out.println("WHERE country IN ('DE','FR'): rows " + match + ", SUM(amount) = " + total);

        String[] sorted = country.clone();
        Arrays.sort(sorted);                                    // sorting the table by country
        System.out.println("sorted by country, IN runs " + runLengths(bitmaps(sorted).get("IN"), n)
                + ", US runs " + runLengths(bitmaps(sorted).get("US"), n));
    }
}
```

```text title="Output"
DE  00010000110000000100  runs [3, 1, 4, 2, 7, 1, 2]
FR  00000000000000100000  runs [14, 1, 5]
IN  11001001001011001001  runs [0, 2, 2, 1, 2, 1, 2, 1, 1, 2, 2, 1, 2, 1]
US  00100110000100010010  runs [2, 1, 2, 2, 4, 1, 3, 1, 2, 1, 1]
WHERE country IN ('DE','FR'): rows {3, 8, 9, 14, 17}, SUM(amount) = 1155
sorted by country, IN runs [5, 9, 6], US runs [14, 6]
```

Unsorted, each bitmap has many short runs. After sorting by country, each value becomes **one run** (`[skip, length, rest]`), which compresses to a few numbers however many rows there are.

## Sort order

Rows can be stored sorted by chosen columns (for example date, then product). The first sort column compresses extremely well and queries filtering on it read a contiguous range. Some systems (C-Store and its commercial successor Vertica) store the same data **in several sort orders** on different replicas and pick the best one per query. ClickHouse's `ORDER BY` key on MergeTree tables plays this role.

## Vectorised execution

Besides disk bandwidth, moving data from memory into the CPU is a bottleneck. Column engines process **batches of compressed column values** in tight loops that fit in the CPU cache and use SIMD instructions, instead of interpreting one row at a time: **vectorised execution** (ClickHouse, DuckDB, Snowflake, Spark's columnar engine).

## Writes

Inserting a row into the middle of sorted, compressed column files is impractical. Column stores use the [LSM](02-sstables-and-lsm-trees.md) idea: writes go to an in-memory (row-oriented) store, are periodically merged into column files in bulk, and queries combine both. This is why column stores like large batched inserts and dislike single-row updates.

## Materialised aggregates

When the same aggregates are queried repeatedly, compute them in advance:

- **Materialised views**: stored query results kept up to date as data changes.
- **Data cubes (OLAP cubes)**: aggregates grouped by several dimensions at once (sales by date × product × store), so many queries become lookups. They are fast but inflexible: a question along a dimension that is not in the cube needs the raw data.

## Engineering scenario

Product analytics ran on a PostgreSQL replica: a dashboard of daily revenue by country scanned a 1.2 billion-row events table (60 columns) and took 9 minutes. The same data in ClickHouse, ordered by `(event_date, country)` and compressed about tenfold, answered the query in under a second, reading three columns of one date range. The replica was freed for operational reporting.

## Common mistakes

- Analytics on the OLTP primary.
- Row-by-row inserts and updates into a column store.
- Choosing a sort key that does not match the common filters.
- Confusing wide-column stores (Cassandra) with column-oriented analytics engines.

## Interview questions

??? question "Why are column stores faster for analytics?"
    Queries read only the columns they need; columns of similar values compress well (bitmaps, run-length, dictionaries), reducing I/O further; vectorised execution processes compressed batches efficiently in the CPU; sort orders let range filters skip most data. **Follow-up:** "What is the downside?" Writes are expensive, so they are batched through an in-memory buffer and merged.

??? question "What is a star schema?"
    A central fact table of events with foreign keys to dimension tables describing who, what, where and when. Queries join facts with a few dimensions and aggregate.

## Exercises

1. Add a second filter to `ColumnStoreDemo` (amount > 100 as a bitmap) and combine it with `AND`.
2. Choose sort keys for a ClickHouse table of web requests queried mostly by date and service, sometimes by status code.

## Summary

OLTP reads few rows by key; OLAP scans many rows and few columns, so analytics moves to column stores. Columns compress with bitmaps and run-length encoding, especially when sorted; vectorised execution makes scans fast; writes go through an LSM-style buffer; materialised views and cubes precompute frequent aggregates.
