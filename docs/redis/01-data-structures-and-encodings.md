---
level: Intermediate
summary: Redis data types and the encodings behind them, as observed on Redis 8.8, from int and embstr strings to listpack, intset, hashtable, quicklist and skiplist, the thresholds that switch them, memory measured for strings versus small hashes, and a runnable skip list with rank.
objectives:
  - Choose the right Redis type for an access pattern
  - Predict when an encoding switches and what that costs in memory
  - Explain how sorted sets give O(log n) rank and range queries
related: [redis/02-the-event-loop-and-pipelining.md, hld/05-caching/redis.md, dsa/index.md]
refs: [redis-types, redis-hashes, redis-zset, redis-memopt]
---
# Data structures and encodings

Redis is a server of data structures, not of strings. Picking the right type usually matters more than any tuning.

| Type | Use it for | Key commands | Cost |
|---|---|---|---|
| String | cached values, counters, flags, locks | `GET` `SET` `INCR` `SETNX` | O(1) |
| Hash | an object's fields, many small values grouped | `HSET` `HGET` `HINCRBY` | O(1) per field |
| List | queues, recent items | `LPUSH` `RPOP` `LRANGE` `BLMOVE` | O(1) at the ends |
| Set | membership, tags, unique visitors | `SADD` `SISMEMBER` `SINTER` | O(1) membership |
| Sorted set | leaderboards, time-ordered indexes, delay queues | `ZADD` `ZRANGE` `ZRANK` | O(log n) |
| Stream | append-only event log with consumer groups | `XADD` `XREADGROUP` `XACK` | O(1) append |
| Others | HyperLogLog, bitmaps, geo, JSON, probabilistic, vector sets | | |

## Encodings change under your feet

Each type has a compact encoding for small values and a general one for large values. Observed with `OBJECT ENCODING` on Redis 8.8.0 with default settings:

```text title="Observed: OBJECT ENCODING and MEMORY USAGE, Redis 8.8.0"
string 12345                  int
string "hello"                embstr
string of 50 characters       raw            (embstr holds up to 44 bytes)
hash with 1 small field       listpack       47 bytes
hash with a 65-byte value     hashtable      253 bytes
hash with 512 fields          listpack       4,412 bytes
hash with 513 fields          hashtable      27,045 bytes
set of integers               intset
set of 2 strings              listpack
set of 129 strings            hashtable
sorted set, 2 members         listpack
sorted set, 129 members       skiplist
list of 3                     listpack
list of 2,000                 quicklist
```

```text title="Observed: encoding thresholds, CONFIG GET, Redis 8.8.0"
hash-max-listpack-entries   512     hash-max-listpack-value   64
set-max-intset-entries      512     set-max-listpack-entries  128
zset-max-listpack-entries   128     zset-max-listpack-value   64
list-max-listpack-size      -2      (8 KiB per quicklist node)
```

- A **listpack** is one contiguous block of memory searched linearly. For a few hundred small entries that is faster and far smaller than a hash table, because it avoids pointers and per-entry allocations.
- Crossing a threshold converts the whole key, once, and the conversion is one way. One 65-byte value made a 1-field hash five times larger; the 513th field made a hash six times larger.
- Small hashes are a classic memory saving. Storing 100,000 small values as 100,000 string keys took **6,230 KiB**; the same values grouped into 1,000 hashes of 100 fields took **2,044 KiB**, about a third, because each top-level key carries its own overhead.

## Sorted sets: a skip list plus a hash

A large sorted set keeps a hash table (member → score) for O(1) `ZSCORE` and a **skip list** ordered by score for ranges and ranks. Each skip list link stores a **span**, the number of elements it jumps over, so the rank of a member is the sum of spans on the way down.

```java title="SkipListZSet.java"
import java.util.*;

/** The core of a Redis sorted set: a skip list ordered by (score, member) with span counts for O(log n) rank. */
public class SkipListZSet {
    static final int MAX_LEVEL = 32;
    static final class Node {
        final String member; final double score;
        final Node[] next; final int[] span;            // span[i]: how many level-0 steps next[i] skips
        Node(String m, double s, int level) { member = m; score = s; next = new Node[level]; span = new int[level]; }
    }

    final Node head = new Node(null, 0, MAX_LEVEL);
    final Random random = new Random(7);
    int level = 1, size = 0;
    long visited = 0;                                   // nodes touched, to show the cost

    int randomLevel() { int l = 1; while (l < MAX_LEVEL && random.nextInt(4) == 0) l++; return l; }   // p = 1/4, as in Redis

    static boolean less(Node n, double score, String member) {
        return n.score < score || (n.score == score && n.member.compareTo(member) < 0);
    }

    void add(String member, double score) {
        Node[] update = new Node[MAX_LEVEL]; int[] rank = new int[MAX_LEVEL];
        Node x = head;
        for (int i = level - 1; i >= 0; i--) {
            rank[i] = i == level - 1 ? 0 : rank[i + 1];
            while (x.next[i] != null && less(x.next[i], score, member)) { rank[i] += x.span[i]; x = x.next[i]; }
            update[i] = x;
        }
        int l = randomLevel();
        if (l > level) { for (int i = level; i < l; i++) { rank[i] = 0; update[i] = head; head.span[i] = size; } level = l; }
        Node n = new Node(member, score, l);
        for (int i = 0; i < l; i++) {
            n.next[i] = update[i].next[i]; update[i].next[i] = n;
            n.span[i] = update[i].span[i] - (rank[0] - rank[i]);
            update[i].span[i] = rank[0] - rank[i] + 1;
        }
        for (int i = l; i < level; i++) update[i].span[i]++;
        size++;
    }

    /** ZRANK: 0-based rank by ascending score, found by summing spans on the way down. */
    int rank(String member, double score) {
        int r = 0; Node x = head;
        for (int i = level - 1; i >= 0; i--) {
            while (x.next[i] != null && (less(x.next[i], score, member) || x.next[i].member.equals(member))) {
                r += x.span[i]; x = x.next[i]; visited++;
                if (x.member.equals(member)) return r - 1;
            }
        }
        return -1;
    }

    List<String> rangeByScore(double min, double max) {
        Node x = head;
        for (int i = level - 1; i >= 0; i--) while (x.next[i] != null && x.next[i].score < min) { x = x.next[i]; visited++; }
        List<String> out = new ArrayList<>();
        for (x = x.next[0]; x != null && x.score <= max; x = x.next[0]) out.add(x.member + "=" + (long) x.score);
        return out;
    }

    public static void main(String[] args) {
        SkipListZSet z = new SkipListZSet();
        Random r = new Random(1);
        double[] scores = new double[1_000_000];
        for (int i = 0; i < scores.length; i++) { scores[i] = r.nextInt(10_000_000); z.add("player" + i, scores[i]); }
        System.out.println("players: " + z.size + ", levels used: " + z.level);

        z.visited = 0;
        int rk = z.rank("player4242", scores[4242]);
        long better = Arrays.stream(scores).filter(s -> s < scores[4242]).count();
        System.out.printf("rank of player4242 (score %d): %d, brute-force count of lower scores: %d, nodes visited: %d%n",
            (long) scores[4242], rk, better, z.visited);

        z.visited = 0;
        List<String> band = z.rangeByScore(5_000_000, 5_000_150);
        System.out.println("scores 5,000,000..5,000,150: " + band + ", nodes visited to find the start: " + z.visited);
    }
}
```

```text title="Output"
players: 1000000, levels used: 10
rank of player4242 (score 8337146): 834165, brute-force count of lower scores: 834165, nodes visited: 44
scores 5,000,000..5,000,150: [player71102=5000010, player233346=5000054, player427571=5000064, player656583=5000082, player544769=5000121, player15645=5000127, player658705=5000127, player838715=5000132, player99649=5000142, player55242=5000148, player803755=5000149], nodes visited to find the start: 19
```

Finding the rank among a million players touched 44 nodes, and the brute-force count agreed. That is why `ZRANK`, `ZRANGEBYSCORE` and `ZADD` stay fast on leaderboards with millions of members.

## Choosing a type

- An object you read whole and write whole: a string with JSON. An object whose fields you update separately: a hash.
- "Top N", "rank of X", "items due before time T": a sorted set (score = points or a timestamp).
- A work queue where each item is processed once: a stream with a consumer group, or a list with `BLMOVE` for simple cases ([streams lesson](10-streams-and-pub-sub.md)).
- Counting distinct items approximately in 12 KB: HyperLogLog.

## Engineering scenario

A session store kept each session as a hash with about 20 fields. Memory jumped 4x after a release added a `userAgent` field: user agent strings are often longer than 64 bytes, so almost every session hash converted from listpack to hashtable. Moving the user agent into its own string key (or raising `hash-max-listpack-value` after measuring) brought memory back.

## Common mistakes

- One string key per tiny value, by the million.
- Unbounded lists, sets or hashes that become "big keys" ([operations lesson](12-operating-redis.md)).
- Storing large JSON blobs and rewriting them for every field change.
- Assuming encodings are fixed; one large value converts the whole key.

## Interview questions

??? question "How is a sorted set implemented?"
    Small ones as a listpack. Larger ones (over 128 members or a member over 64 bytes, by default) as a hash table for member to score plus a skip list ordered by score, with spans for O(log n) rank.

??? question "Why can storing data in hashes save memory?"
    Every top-level key has fixed overhead (the key object, dictionary entry, expiry metadata). Small hashes are stored as compact listpacks, so grouping many small values in hashes avoids most per-key overhead, often a 2x to 3x saving.

## Exercises

1. Add `ZRANGE` by rank to `SkipListZSet`, using spans to jump to the start rank in O(log n).
2. Estimate the memory of 10 million user profiles with 15 fields each, as strings per field versus one hash per user.

## Summary

Redis types have compact encodings (int, embstr, listpack, intset) for small data and general ones (raw, hashtable, quicklist, skiplist) for large data, switched by thresholds you can see with `CONFIG GET`. Choose the type by access pattern, group small values in hashes, and keep values small enough to stay compact.
