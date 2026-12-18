---
level: Senior
summary: Specialised structures and techniques that appear in interviews, tries for prefix search and autocomplete, bit manipulation tricks and bitmask subsets, and range queries with Fenwick (binary indexed) trees, with a note on segment trees and runnable solutions.
objectives:
  - Implement a trie for word and prefix queries
  - Use common bit manipulation identities and bitmasks
  - Answer prefix-sum queries with updates using a Fenwick tree
related: [dsa/02-arrays-hashing-and-prefix-sums.md, dsa/11-backtracking.md, core-java/02-fundamentals/index.md]
refs: [cp-algorithms, api-bitset]
---
# Tries, bits and range queries

## Tries

A trie stores strings character by character: each node has children per character and a flag for "a word ends here". Insert and search take `O(L)` for a word of length L, independent of how many words are stored, and all words with a given prefix sit under one node: autocomplete, spell checking, IP routing (binary tries), and word search on boards with many words.

## Bit manipulation

| Identity | Meaning |
|---|---|
| `x & (x - 1)` | clears the lowest set bit; `== 0` means x is a power of two (x > 0) |
| `x & -x` | isolates the lowest set bit |
| `a ^ a == 0`, `a ^ 0 == a` | XOR cancels pairs: find the single non-duplicated number |
| `(mask >> i) & 1` | is bit i set? |
| `mask | (1 << i)`, `mask & ~(1 << i)` | set, clear bit i |
| `Integer.bitCount(x)` | number of set bits (hardware popcount) |
| `>>` vs `>>>` | arithmetic (sign-extending) vs logical right shift |

A **bitmask** of n bits represents a subset of n items: iterate `mask` from 0 to `2ⁿ − 1` for all subsets; bitmask DP (`dp[mask]`) solves problems like travelling salesman for n ≤ 20.

## Range queries

Prefix sums answer range sums in `O(1)` but an update costs `O(n)`. A **Fenwick tree** (binary indexed tree) supports both **point update and prefix sum in `O(log n)`**, in a single array: index `i` stores the sum of a block whose size is the lowest set bit of `i`. A **segment tree** generalises to any associative operation (min, max, gcd) and range updates with lazy propagation, at more code.

```java title="TriesBitsRanges.java"
import java.util.*;

public class TriesBitsRanges {
    static final class Trie {
        private static final class Node { final Node[] next = new Node[26]; boolean word; int prefixCount; }
        private final Node root = new Node();
        void insert(String w) {
            Node n = root;
            for (char c : w.toCharArray()) { n = n.next[c - 'a'] == null ? (n.next[c - 'a'] = new Node()) : n.next[c - 'a']; n.prefixCount++; }
            n.word = true;
        }
        private Node walk(String s) {
            Node n = root;
            for (char c : s.toCharArray()) { n = n.next[c - 'a']; if (n == null) return null; }
            return n;
        }
        boolean contains(String w) { Node n = walk(w); return n != null && n.word; }
        int countPrefix(String p) { Node n = walk(p); return n == null ? 0 : n.prefixCount; }
        List<String> complete(String p) {
            List<String> out = new ArrayList<>();
            Node n = walk(p);
            if (n != null) collect(n, new StringBuilder(p), out);
            return out;
        }
        private void collect(Node n, StringBuilder sb, List<String> out) {
            if (n.word) out.add(sb.toString());
            for (int i = 0; i < 26; i++)
                if (n.next[i] != null) { sb.append((char) ('a' + i)); collect(n.next[i], sb, out); sb.deleteCharAt(sb.length() - 1); }
        }
    }

    static final class Fenwick {
        private final long[] tree;
        Fenwick(int n) { tree = new long[n + 1]; }
        void add(int i, long delta) { for (i++; i < tree.length; i += i & -i) tree[i] += delta; }   // 0-based index in
        long prefix(int i) { long s = 0; for (i++; i > 0; i -= i & -i) s += tree[i]; return s; }     // sum of [0..i]
        long range(int l, int r) { return prefix(r) - (l > 0 ? prefix(l - 1) : 0); }
    }

    public static void main(String[] args) {
        Trie t = new Trie();
        for (String w : List.of("car", "card", "care", "cart", "cat", "dog")) t.insert(w);
        System.out.println("trie contains car: " + t.contains("car") + ", ca: " + t.contains("ca") + "; words with prefix 'car': " + t.countPrefix("car"));
        System.out.println("autocomplete 'car' -> " + t.complete("car") + ", 'do' -> " + t.complete("do") + ", 'x' -> " + t.complete("x"));

        int single = 0;
        for (int x : new int[]{4, 1, 2, 1, 2}) single ^= x;
        System.out.println("single number in [4,1,2,1,2] via XOR = " + single);
        for (int x : new int[]{16, 18}) System.out.println(x + " is a power of two: " + (x > 0 && (x & (x - 1)) == 0) + ", set bits: " + Integer.bitCount(x) + ", lowest set bit: " + (x & -x));
        System.out.println("-16 >> 2 = " + (-16 >> 2) + ", -16 >>> 28 = " + (-16 >>> 28));
        String[] items = {"a", "b", "c"};
        List<String> subsets = new ArrayList<>();
        for (int mask = 0; mask < 1 << items.length; mask++) {
            StringBuilder sb = new StringBuilder("{");
            for (int i = 0; i < items.length; i++) if ((mask >> i & 1) == 1) sb.append(items[i]);
            subsets.add(sb.append('}').toString());
        }
        System.out.println("bitmask subsets of abc = " + subsets);

        int[] data = {5, 2, 9, -3, 7, 4};
        Fenwick f = new Fenwick(data.length);
        for (int i = 0; i < data.length; i++) f.add(i, data[i]);
        System.out.println("Fenwick over " + Arrays.toString(data) + ": sum[1..4] = " + f.range(1, 4));
        f.add(3, 10);                                                  // data[3] becomes 7
        System.out.println("after data[3] += 10: sum[1..4] = " + f.range(1, 4) + ", total = " + f.prefix(data.length - 1));
    }
}
```

```text title="Output"
trie contains car: true, ca: false; words with prefix 'car': 4
autocomplete 'car' -> [car, card, care, cart], 'do' -> [dog], 'x' -> []
single number in [4,1,2,1,2] via XOR = 4
16 is a power of two: true, set bits: 1, lowest set bit: 16
18 is a power of two: false, set bits: 2, lowest set bit: 2
-16 >> 2 = -4, -16 >>> 28 = 15
bitmask subsets of abc = [{}, {a}, {b}, {ab}, {c}, {ac}, {bc}, {abc}]
Fenwick over [5, 2, 9, -3, 7, 4]: sum[1..4] = 15
after data[3] += 10: sum[1..4] = 25, total = 34
```

## Complexity

| Structure | Operation | Cost |
|---|---|---|
| Trie | insert, search, prefix count | `O(L)` |
| Trie | memory | up to `O(total characters × alphabet)` with arrays; use maps for large alphabets |
| Fenwick tree | update, prefix sum | `O(log n)` |
| Segment tree | update, range query (any associative op) | `O(log n)` |

## Common mistakes

- `1 << 31` is negative in `int`; use `1L << i` for 64-bit masks.
- Using `>>` on negative numbers when you meant `>>>`.
- Off-by-one with Fenwick trees (they are 1-based internally).
- Trie nodes with `HashMap` children when the alphabet is tiny (slower), or 26-arrays for Unicode (huge).

## Interview questions

??? question "Trie or hash set for a dictionary?"
    A hash set answers exact lookups in O(L) too, but a trie also answers prefix queries, ordered enumeration and shared-prefix searches (autocomplete, word search with many words) efficiently.

??? question "How do you find the one number that appears once when every other appears twice?"
    XOR all numbers: pairs cancel to 0 and the remaining value is the single number. O(n) time, O(1) space.

## Exercises

1. Count the number of 1 bits for every number from 0 to n in `O(n)` (hint: `bits[i] = bits[i >> 1] + (i & 1)`).
2. Count inversions in an array with a Fenwick tree over value ranks.

## Summary

Tries make prefix queries proportional to the prefix length. Bit tricks (`x & (x−1)`, `x & −x`, XOR cancellation, masks) give compact, fast solutions and bitmask enumeration covers subsets for small n. Fenwick trees support point updates with prefix sums in `O(log n)`; segment trees generalise to any associative range query.
