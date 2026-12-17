---
level: Senior
priority: critical
summary: A compact probabilistic set with no false negatives, its sizing formulas, measured false positive rate and uses in databases.
objectives:
  - Explain how a Bloom filter answers "definitely not" or "maybe" membership queries
  - Size a Bloom filter for a target false positive rate
  - Identify uses and limits, including deletion and saturation
related: [hld/00-foundations/06-storage-engines/02-sstables-and-lsm-trees.md, hld/05-caching/failure-modes.md, hld/14-famous-system-designs/web-crawler.md]
refs: [bloom, bigtable, rocksdb]
---
# Bloom filters

## What it does

A **Bloom filter** (Burton Bloom, 1970) is a compact data structure that answers "is x in the set?" with one of two answers:

- **"Definitely not"**: always correct. There are **no false negatives**.
- **"Maybe"**: usually correct, but sometimes the element was never added. There are **false positives**, at a rate you choose when sizing it.

In exchange, it uses only a few bits per element, regardless of how large the elements are: about 9.6 bits per element for a 1% false positive rate.

## How it works

A bit array of m bits, all 0, and k independent hash functions.

- **Add(x)**: compute the k hashes, set those k bits to 1.
- **Query(x)**: compute the k hashes; if any of those bits is 0, x was **never** added. If all are 1, x is **probably** present (the bits may have been set by other elements).

```mermaid
flowchart LR
    X["add 'cat'"] --> H1["h1 = 2"] & H2["h2 = 7"] & H3["h3 = 11"]
    Q["query 'dog'"] --> Q1["h1 = 2: 1"] & Q2["h2 = 5: 0"]
    Q2 --> N["a bit is 0: definitely not present"]
```

Elements cannot be removed: clearing a bit could remove other elements too. **Counting Bloom filters** (small counters instead of bits) and **cuckoo filters** support deletion at a higher memory cost.

## Sizing

For n elements and a target false positive rate p:

```text
m = −n · ln(p) / (ln 2)²        bits
k = (m / n) · ln 2              hash functions
p ≈ (1 − e^(−k·n/m))^k          the resulting false positive rate
```

| Target p | Bits per element | k |
|---|---|---|
| 10% | 4.8 | 3 |
| 1% | 9.6 | 7 |
| 0.1% | 14.4 | 10 |
| 0.01% | 19.2 | 13 |

Each tenfold reduction of p costs about 4.8 more bits per element. In practice, k hash functions are derived from two (`h1 + i·h2`, Kirsch and Mitzenmacher, 2006).

## Measured

```java title="BloomFilterDemo.java"
import java.nio.charset.StandardCharsets;
import java.util.BitSet;

public class BloomFilterDemo {
    static final class BloomFilter {
        final int m, k;
        private final BitSet bits;

        BloomFilter(int expected, double fpRate) {
            m = (int) Math.ceil(-expected * Math.log(fpRate) / (Math.log(2) * Math.log(2)));
            k = Math.max(1, (int) Math.round((double) m / expected * Math.log(2)));
            bits = new BitSet(m);
        }

        private static long fnv1a(String s) {               // 64-bit FNV-1a
            long h = 0xcbf29ce484222325L;
            for (byte b : s.getBytes(StandardCharsets.UTF_8)) { h ^= b & 0xff; h *= 0x100000001b3L; }
            return h;
        }
        private static long mix(long z) {                   // MurmurHash3 finaliser
            z = (z ^ (z >>> 33)) * 0xff51afd7ed558ccdL;
            z = (z ^ (z >>> 33)) * 0xc4ceb9fe1a85ec53L;
            return z ^ (z >>> 33);
        }
        private int index(long h1, long h2, int i) { return (int) Math.floorMod(h1 + i * h2, (long) m); }

        void add(String s) {
            long h1 = mix(fnv1a(s)), h2 = mix(h1 ^ 0x9E3779B97F4A7C15L);
            for (int i = 0; i < k; i++) bits.set(index(h1, h2, i));
        }
        boolean mightContain(String s) {
            long h1 = mix(fnv1a(s)), h2 = mix(h1 ^ 0x9E3779B97F4A7C15L);
            for (int i = 0; i < k; i++) if (!bits.get(index(h1, h2, i))) return false;
            return true;
        }
        double theoretical(int n) { return Math.pow(1 - Math.exp(-(double) k * n / m), k); }
    }

    static double measure(BloomFilter f) {
        int falsePositives = 0, trials = 200_000;
        for (int i = 0; i < trials; i++) if (f.mightContain("visitor-" + i)) falsePositives++;
        return 100.0 * falsePositives / trials;
    }

    public static void main(String[] args) {
        int n = 10_000;
        BloomFilter f = new BloomFilter(n, 0.01);
        for (int i = 0; i < n; i++) f.add("user-" + i);
        int falseNegatives = 0;
        for (int i = 0; i < n; i++) if (!f.mightContain("user-" + i)) falseNegatives++;
        System.out.printf("m = %d bits (%.1f KB, %.1f bits/element), k = %d%n", f.m, f.m / 8192.0, (double) f.m / n, f.k);
        System.out.println("false negatives: " + falseNegatives);
        System.out.printf("false positives at %,d elements: measured %.2f%%, formula %.2f%%%n", n, measure(f), 100 * f.theoretical(n));
        for (int i = n; i < 3 * n; i++) f.add("user-" + i);       // overfill: 3x the planned size
        System.out.printf("false positives at %,d elements: measured %.2f%%, formula %.2f%%%n", 3 * n, measure(f), 100 * f.theoretical(3 * n));
    }
}
```

```text title="Output"
m = 95851 bits (11.7 KB, 9.6 bits/element), k = 7
false negatives: 0
false positives at 10,000 elements: measured 1.02%, formula 1.00%
false positives at 30,000 elements: measured 43.83%, formula 43.60%
```

Ten thousand keys of any length fit in about 12 KB at a 1% false positive rate. Overfilling a filter does not break it, but its false positive rate climbs quickly, so size it for the expected maximum.

## Where Bloom filters are used

| Use | How it helps |
|---|---|
| **LSM-tree SSTables** (Bigtable, Cassandra, RocksDB, LevelDB, HBase) | skip files that cannot contain the key; a missing-key lookup costs almost no disk reads |
| **Cache filtering** | do not cache objects seen only once (an approach Akamai described for its CDN) |
| **Web crawlers** | "have I already queued this URL?" for billions of URLs in memory |
| **Distributed joins** | send a filter of one side's keys to drop non-matching rows before shipping them |
| **Security** | check a password against a large list of breached passwords without storing the list |
| **Redis** | the Bloom filter data type (`BF.ADD`, `BF.EXISTS`) |

## Common mistakes

- Using a Bloom filter where a false positive is unacceptable without a second, exact check.
- Sizing for today's data, then adding 5× more elements.
- Trying to delete from a plain Bloom filter.
- Weak or correlated hash functions, which make the real rate much worse than the formula.

## Interview questions

??? question "What can a Bloom filter tell you, and what can it not?"
    It can say an element is definitely not in the set (no false negatives), or that it may be (false positives at a tunable rate). It cannot list elements, count them exactly or delete them. **Follow-up:** "How many bits for a 1% false positive rate?" About 9.6 bits per element with 7 hash functions.

??? question "Why do LSM-tree databases use Bloom filters?"
    A read for a key may need to check many SSTables. The filter in each file rules out most of them in memory, so reads of absent keys, and reads that hit only one file, avoid unnecessary disk I/O.

??? question "How would you avoid recrawling URLs with limited memory?"
    A Bloom filter over seen URLs (or their normalised hashes): a few bytes per URL. False positives mean a few pages are skipped, which a crawler can accept; false negatives, which would cause duplicate crawling, cannot occur.

## Exercises

1. Size a filter for 1 billion URLs at 0.1%. How much memory?
2. Change `BloomFilterDemo` to use only `String.hashCode()` for both hashes and compare the false positive rate.

??? success "Solution to exercise 1"
    14.4 bits × 10⁹ ≈ 1.8 GB with k = 10.

## Summary

A Bloom filter is a bit array plus k hashes: no false negatives, a tunable false positive rate, about 9.6 bits per element for 1%. It saves disk reads in LSM trees, memory in crawlers and caches, and network in joins.
