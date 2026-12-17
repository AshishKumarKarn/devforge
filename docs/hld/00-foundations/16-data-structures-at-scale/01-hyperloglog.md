---
level: Senior
summary: Estimating distinct counts in kilobytes, how leading zeros of hashes reveal cardinality, registers and harmonic means, merging, and a working implementation.
objectives:
  - Explain the intuition behind HyperLogLog and its error formula
  - Implement HyperLogLog with registers, bias correction and small-range correction
  - Use HyperLogLog merges for distributed and time-bucketed counts
related: [hld/00-foundations/16-data-structures-at-scale/02-count-min-sketch-and-top-k.md, hld/14-famous-system-designs/realtime-analytics.md, hld/00-foundations/06-storage-engines/05-bloom-filters.md]
refs: [hll, hll-google, redis-persist]
---
# HyperLogLog

## The problem

"How many unique users visited today?" An exact answer requires remembering every ID seen: a set of 100 million 16-byte IDs is over 1.6 GB, per counter, per day, per page. Dashboards want thousands of such counters. **HyperLogLog** (Flajolet and others, 2007) estimates the distinct count in a **fixed few kilobytes** with about 1% error. Redis's implementation uses up to 12 KB per key with a standard error of 0.81%.

## The intuition

Hash each item to a uniformly random bit string. Half of all hashes start with `1`, a quarter with `01`, an eighth with `001`. Seeing a hash that starts with **k zeros** is a 1 in 2^(k+1) event, so if the longest run of leading zeros you have seen is k, you have probably seen about 2^(k+1) distinct items. Duplicates hash identically, so they do not change anything: that is why it counts **distinct** values.

One maximum is very noisy (a single lucky hash ruins it). HyperLogLog therefore:

1. splits the hash: the first **p bits** choose one of **m = 2^p registers**; the rest is used for counting zeros;
2. each register keeps the **maximum** leading-zero count (plus one) for the items routed to it;
3. combines registers with a **harmonic mean**, which resists outliers, times a bias-correction constant;
4. switches to **linear counting** (based on the number of empty registers) when the count is small.

```mermaid
flowchart LR
    X["item"] --> H["64-bit hash"]
    H --> I["first p bits: register index"]
    H --> Z["remaining bits: position of first 1"]
    I --> R["register j = max(register j, position)"]
    Z --> R
    R --> E["estimate = alpha · m² / Σ 2^(-register)"]
```

**Standard error ≈ 1.04 / √m.** With p = 14, m = 16,384 registers: 1.04 / 128 ≈ 0.81%, and with 6 bits per register, 12 KB. That is the configuration Redis uses.

```java title="HyperLogLogDemo.java"
import java.util.*;

public class HyperLogLogDemo {
    final int p, m;
    final byte[] registers;

    HyperLogLogDemo(int p) { this.p = p; this.m = 1 << p; this.registers = new byte[m]; }

    static long hash(long x) {                       // SplitMix64 finaliser: well-mixed 64-bit hash
        x += 0x9E3779B97F4A7C15L;
        x = (x ^ (x >>> 30)) * 0xBF58476D1CE4E5B9L;
        x = (x ^ (x >>> 27)) * 0x94D049BB133111EBL;
        return x ^ (x >>> 31);
    }

    void add(long item) {
        long h = hash(item);
        int index = (int) (h >>> (64 - p));
        long rest = h << p;                            // remaining 64 - p bits, left aligned
        int rank = Math.min(Long.numberOfLeadingZeros(rest), 64 - p) + 1;
        if (rank > registers[index]) registers[index] = (byte) rank;
    }

    double estimate() {
        double sum = 0;
        int zeros = 0;
        for (byte r : registers) { sum += Math.pow(2, -r); if (r == 0) zeros++; }
        double alpha = 0.7213 / (1 + 1.079 / m);
        double raw = alpha * m * m / sum;
        if (raw <= 2.5 * m && zeros > 0) return m * Math.log((double) m / zeros);   // linear counting
        return raw;
    }

    void merge(HyperLogLogDemo other) {
        for (int i = 0; i < m; i++) registers[i] = (byte) Math.max(registers[i], other.registers[i]);
    }

    public static void main(String[] args) {
        System.out.printf("p=14: %d registers, standard error %.2f%%%n", 1 << 14, 104.0 / Math.sqrt(1 << 14));
        for (long n : new long[] {1_000, 100_000, 10_000_000}) {
            HyperLogLogDemo hll = new HyperLogLogDemo(14);
            for (long i = 0; i < n; i++) { hll.add(i); hll.add(i); }      // every item twice: duplicates are free
            double est = hll.estimate();
            System.out.printf("distinct %,12d  estimate %,14.0f  error %+.2f%%%n", n, est, 100 * (est - n) / n);
        }
        HyperLogLogDemo monday = new HyperLogLogDemo(14), tuesday = new HyperLogLogDemo(14);
        for (long i = 0; i < 600_000; i++) monday.add(i);
        for (long i = 400_000; i < 1_000_000; i++) tuesday.add(i);
        monday.merge(tuesday);
        System.out.printf("union of two days (true 1,000,000): %,.0f%n", monday.estimate());
    }
}
```

```text title="Output"
p=14: 16384 registers, standard error 0.81%
distinct        1,000  estimate            995  error -0.54%
distinct      100,000  estimate        101,347  error +1.35%
distinct   10,000,000  estimate      9,973,671  error -0.26%
union of two days (true 1,000,000): 1,022,694
```

The same 16,384 registers estimate a thousand and ten million distinct items alike, with errors of a few tenths of a percent to about 2%, which is within two or three standard errors of 0.81%. Any single estimate can land anywhere in that range; production implementations such as HyperLogLog++ add empirical bias correction for the mid-range. (Registers are stored here in one byte each for simplicity; 6 bits suffice.)

## Merging: the killer feature

Two HyperLogLogs with the same parameters merge by taking the **register-wise maximum**, and the result estimates the size of the **union**. So you can:

- count per shard or per server and merge centrally;
- keep one HLL per hour and answer "unique users in any time range" by merging the hours;
- roll up per-page counters into per-site counters.

You **cannot** subtract or reliably intersect (intersections via inclusion-exclusion have large errors when the overlap is small), and you cannot list the members.

## In practice

| System | Use |
|---|---|
| Redis | `PFADD`, `PFCOUNT`, `PFMERGE` |
| BigQuery, Snowflake, Spark, Presto/Trino, ClickHouse | `APPROX_COUNT_DISTINCT` and `uniq`-style functions, HLL sketches you can store and merge |
| Google's HyperLogLog++ | 64-bit hashes, empirical bias correction, sparse representation for small counts |

## Engineering scenario

An ad platform reported "unique reach" per campaign per hour and per day. Exact counting with per-campaign sets needed 400 GB of memory and could not answer arbitrary date ranges. Storing one HLL (p = 14, 12 KB) per campaign per hour, about 1 GB in total, answered any range by merging hourly sketches in milliseconds, within 1% error, which advertisers accepted when it was disclosed in the report.

## Common mistakes

- Using it where exact counts are required (billing).
- Merging sketches with different precision or hash functions.
- Expecting intersections to be accurate.
- A poor hash function: the analysis assumes uniform bits.

## Interview questions

??? question "How would you count unique visitors per page per day at large scale?"
    One HyperLogLog per page per day (or per hour, merged for ranges), updated in the stream; about 12 KB each for 0.81% error. Merge across servers by register-wise maximum. **Follow-up:** "Why does it count distinct values?" Duplicates produce the same hash, so they cannot increase any register.

??? question "Explain the intuition of HyperLogLog."
    In uniformly random hashes, a run of k leading zeros appears about once per 2^(k+1) items, so the longest run estimates the count. Splitting hashes over many registers and combining them with a harmonic mean reduces the variance.

## Exercises

1. Run the demo with p = 10 and p = 16. Compare the errors with 1.04 / √m.
2. Design weekly active users for 10,000 features with daily HLLs. How much storage per year?

## Summary

HyperLogLog estimates distinct counts in fixed memory, with standard error 1.04 / √m, by tracking leading-zero runs of hashes in m registers. Sketches merge by register-wise maximum, which makes distributed and time-range counting cheap. Use it when about 1% error is acceptable.
