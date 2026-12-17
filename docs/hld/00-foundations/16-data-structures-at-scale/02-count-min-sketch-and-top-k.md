---
level: Senior
summary: Frequency estimation in a stream with a count-min sketch, its error bounds, heavy hitters and top-K, and a trending-topics design.
objectives:
  - Explain how a count-min sketch estimates frequencies and why it only overestimates
  - Size a sketch from an error target and a confidence
  - Combine a sketch with a heap to track the top K items in a stream
prereqs: [hld/00-foundations/16-data-structures-at-scale/01-hyperloglog.md]
related: [hld/00-foundations/14-batch-and-stream-processing/02-stream-processing.md, hld/14-famous-system-designs/twitter.md, hld/00-foundations/06-storage-engines/05-bloom-filters.md]
refs: [count-min, redis-cms, redis-topk]
---
# Count-min sketch and top-K

## The problem

"How many times was this hashtag used in the last hour?" "Which 10 products are viewed most?" "Which client IPs send the most requests?" Counting every distinct key exactly in a high-volume stream needs memory proportional to the number of keys. A **count-min sketch** (Cormode and Muthukrishnan, 2005) answers frequency questions in fixed memory with a bounded **overestimate**.

## How it works

A table of **d rows** and **w columns** of counters, and d independent hash functions, one per row.

- **Add x**: in each row i, increment the counter at column `h_i(x)`.
- **Estimate x**: read the d counters for x and return the **minimum**.

```mermaid
flowchart LR
    X["#javaone"] --> H1["h1 → column 3"]
    X --> H2["h2 → column 7"]
    X --> H3["h3 → column 1"]
    H1 --> R1["row 1: counter 3 += 1"]
    H2 --> R2["row 2: counter 7 += 1"]
    H3 --> R3["row 3: counter 1 += 1"]
    R1 & R2 & R3 --> M["estimate = min of the three counters"]
```

Each counter holds the true count of x **plus** the counts of other keys that collide with it in that row, so every counter is ≥ the true count; the minimum is the least contaminated. **It never underestimates.**

**Error bound**: with `w = ⌈e / ε⌉` and `d = ⌈ln(1/δ)⌉`, the estimate exceeds the true count by more than **ε × N** (N = total of all counts) with probability at most δ. For ε = 0.1% and δ = 1%: w = 2,719, d = 5, about 13,600 counters, whatever the number of distinct keys.

The error is relative to **N**, so estimates are good for **frequent** items and meaningless for rare ones: exactly what heavy-hitter questions need.

## Top-K: heavy hitters

A sketch answers "how often is x?", but not "which items are most frequent?", since it does not store keys. Add a **min-heap of size K** of candidate keys: after each update, if the item's estimate exceeds the smallest in the heap, it enters (or its count is updated).

```java title="TopKDemo.java"
import java.util.*;

public class TopKDemo {
    final int width, depth;
    final long[][] table;
    final long[] seeds;

    TopKDemo(int width, int depth) {
        this.width = width; this.depth = depth;
        table = new long[depth][width];
        seeds = new Random(99).longs(depth).toArray();
    }

    int column(String key, int row) {
        long h = key.hashCode() * 0x9E3779B97F4A7C15L ^ seeds[row];
        h ^= h >>> 29; h *= 0xBF58476D1CE4E5B9L; h ^= h >>> 32;
        return (int) Math.floorMod(h, (long) width);
    }

    long add(String key) {
        long min = Long.MAX_VALUE;
        for (int r = 0; r < depth; r++) min = Math.min(min, ++table[r][column(key, r)]);
        return min;
    }

    long estimate(String key) {
        long min = Long.MAX_VALUE;
        for (int r = 0; r < depth; r++) min = Math.min(min, table[r][column(key, r)]);
        return min;
    }

    public static void main(String[] args) {
        int distinct = 50_000, k = 5;
        double[] cumulative = new double[distinct];             // Zipf-like popularity: item i has weight 1/(i+1)
        double total = 0;
        for (int i = 0; i < distinct; i++) { total += 1.0 / (i + 1); cumulative[i] = total; }

        TopKDemo sketch = new TopKDemo(2_719, 5);              // epsilon 0.1%, delta about 1%
        Map<String, Long> exact = new HashMap<>();
        Map<String, Long> candidates = new HashMap<>();
        PriorityQueue<String> heap = new PriorityQueue<>(Comparator.comparingLong(candidates::get));
        Random rnd = new Random(1);
        int n = 1_000_000;
        for (int e = 0; e < n; e++) {
            int idx = Arrays.binarySearch(cumulative, rnd.nextDouble() * total);
            String key = "#tag" + (idx < 0 ? -idx - 1 : idx);
            exact.merge(key, 1L, Long::sum);
            long est = sketch.add(key);
            if (candidates.containsKey(key)) { heap.remove(key); candidates.put(key, est); heap.add(key); }
            else if (heap.size() < k) { candidates.put(key, est); heap.add(key); }
            else if (est > candidates.get(heap.peek())) {
                candidates.remove(heap.poll());
                candidates.put(key, est); heap.add(key);
            }
        }
        System.out.printf("%d events, %d distinct keys, sketch of %d counters%n", n, exact.size(), 2_719 * 5);
        List<String> top = new ArrayList<>(candidates.keySet());
        top.sort(Comparator.comparingLong(candidates::get).reversed());
        for (String key : top) System.out.printf("%-9s estimate %,7d  exact %,7d%n", key, sketch.estimate(key), exact.get(key));
        for (String key : List.of("#tag5000", "#tag40000"))
            System.out.printf("rare %-9s estimate %,5d  exact %,5d  (bound: +%,d)%n", key, sketch.estimate(key), exact.getOrDefault(key, 0L), n / 1000);
    }
}
```

```text title="Output"
1000000 events, 47399 distinct keys, sketch of 13595 counters
#tag0     estimate  87,725  exact  87,680
#tag1     estimate  44,180  exact  44,075
#tag2     estimate  29,468  exact  29,330
#tag3     estimate  21,901  exact  21,858
#tag4     estimate  17,565  exact  17,507
rare #tag5000  estimate   109  exact    11  (bound: +1,000)
rare #tag40000 estimate    94  exact     2  (bound: +1,000)
```

The top five are found with almost exact counts; for rare keys, the overestimate is within the ε × N bound but large relative to their true count.

Redis's Top-K uses a related algorithm, **HeavyKeeper**, which decays counters of colliding items so that heavy hitters keep their buckets. Other classics: Misra-Gries and Space-Saving, which keep a fixed number of key-counter pairs.

## Designing "trending now"

```mermaid
flowchart LR
    E["tweet events"] --> P["stream processor, partitioned by hashtag"]
    P --> W["per-minute sketch + top-K per partition"]
    W --> MG["merge partitions: sum sketches, union candidates"]
    MG --> T["trending list per region, refreshed every minute"]
```

- Time windows: one sketch per minute, combine the last N minutes (count-min sketches with the same parameters **merge by adding counters**), or decay old counts exponentially.
- "Trending" means **growth**, not volume: compare the current window with a baseline for each candidate.
- Partition the stream by key so each key's counts live in one place, or merge sketches centrally.

## Engineering scenario

An API gateway needed to find the top abusive client IPs among 30 million per day without per-IP counters. A count-min sketch per node (ε = 0.01%, about 135,000 counters) plus a top-100 heap, merged every 10 seconds, identified heavy hitters; the gateway then applied exact rate limits only to those few hundred IPs.

## Common mistakes

- Using sketch estimates for rare items.
- Forgetting that the error grows with total volume N: use windows.
- Merging sketches built with different hash seeds or sizes.

## Interview questions

??? question "How does a count-min sketch work, and what is its error?"
    d rows of w counters, one hash per row; increment one counter per row and estimate with the minimum. Collisions only add, so it overestimates by at most ε × N with probability 1 − δ, for w = e/ε and d = ln(1/δ). **Follow-up:** "Why the minimum?" Each counter is the true count plus collisions; the minimum has the fewest.

??? question "Design top-K trending hashtags."
    Partition the event stream by hashtag, keep per-window sketches and a top-K heap per partition, merge across partitions, rank by growth relative to a baseline, and refresh per region every minute.

## Exercises

1. Size a count-min sketch for ε = 0.01% and δ = 0.1%.
2. Change `TopKDemo` to report the top 5 per window of 200,000 events.

## Summary

Count-min sketches estimate frequencies in fixed memory, never underestimating, with error ε × N. Combined with a heap, they find heavy hitters in a stream; windows or decay keep the error and the results current.
