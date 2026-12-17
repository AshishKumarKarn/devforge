---
level: Intermediate
objectives:
  - Describe String's internal representation since compact strings
  - Explain the string pool, interning and where it lives
  - Choose correctly between concatenation, StringBuilder and StringBuffer
related: [core-java/04-strings/immutability.md, core-java/12-garbage-collection/troubleshooting.md]
refs: [api-string, jls15, jep254, jep280, jep378]
---
# String internals

## Why strings get special treatment

Strings often make up a quarter or more of the live heap in business applications: JSON, SQL, headers, map keys. The JDK therefore optimizes them in ways no user class gets: literals are shared, the hash is cached, the storage is compact, and the JIT has hand-written intrinsics for `equals`, `indexOf` and others.

## Representation

```java
public final class String {
    @Stable private final byte[] value;   // was char[] until Java 8
    private final byte coder;             // LATIN1 = 0, UTF16 = 1
    private int hash;                     // cached, computed lazily
    private boolean hashIsZero;           // distinguishes "not computed" from "is zero"
}
```

Compact strings (JEP 254, Java 9) store one byte per character when every character fits in Latin-1, else two. One non-Latin-1 character makes the whole string UTF-16. The API still speaks UTF-16, so `length()` counts `char` units:

```java title="Units.java"
public class Units {
    public static void main(String[] args) {
        String s = "a\uD83D\uDE80";        // "a" followed by the rocket emoji
        System.out.println(s.length() + " " + s.codePointCount(0, s.length()));
        System.out.println(s.getBytes(java.nio.charset.StandardCharsets.UTF_8).length);
        System.out.println("Stra\u00dfe".toUpperCase().length());
    }
}
```

```text title="Output"
3 2
5
7
```

The sharp s upper-cases to `SS`, so case conversion can change length. Also pass `Locale.ROOT` when upper-casing identifiers: in a Turkish locale, `"id".toUpperCase()` yields a dotted capital I and breaks key lookups.

## The string pool

The pool is a hash table of references inside the JVM. Literals and constant expressions are interned when first resolved. The pooled strings are ordinary **heap** objects (since Java 7; earlier they were in PermGen) and are collectable when unreferenced.

```java title="Pool.java"
public class Pool {
    public static void main(String[] args) {
        String a = "java";
        String b = "ja" + "va";              // constant folded by javac
        String part = "ja";
        String c = part + "va";              // computed at run time
        final String fixed = "ja";
        String d = fixed + "va";             // constant variable, folded
        String e = new String("java");
        System.out.println((a == b) + " " + (a == c) + " " + (a == d) + " " + (a == e));
        System.out.println((a == c.intern()) + " " + a.equals(e));
    }
}
```

```text title="Output"
true false true false
true true
```

```mermaid
flowchart LR
    A["a"] --> P["pooled 'java'"]
    B["b"] --> P
    D["d"] --> P
    T["StringTable entry"] -.-> P
    C["c"] --> X["heap 'java' no. 2"]
    E["e"] --> Y["heap 'java' no. 3"]
    Y --> V["shared byte array"]
    P --> V
```

`new String("java")` creates one object, plus the literal if it was not already pooled. The copy shares the backing array.

!!! tip "Saving memory on duplicates"
    Prefer **string deduplication**, `-XX:+UseStringDeduplication`, over manual `intern()`. It shares the backing arrays in the background without any code change. Interning unbounded user input fills a fixed-size native table and makes every lookup slower.

## Concatenation

| Situation | Use |
|---|---|
| A few parts in one expression | `+`. It compiles to `invokedynamic`, sized exactly |
| In a loop | One `StringBuilder` outside the loop, pre-sized if known |
| Joining a collection | `String.join` or `Collectors.joining` |
| Multi-line literal | Text block |
| Shared between threads | Reconsider. `StringBuffer` synchronizes each call, not your sequence of calls |

`s += x` in a loop is O(n^2): each pass copies everything so far. `invokedynamic` optimizes one expression, not the loop. `StringBuilder` grows its array to about twice the size plus 2 when full, so appends are amortized O(1).

## Comparison

`equals` for content; `equalsIgnoreCase` for simple case-insensitive matches; `compareTo` for UTF-16 code unit order; `Collator` for human ordering; `contentEquals` against any `CharSequence`. To compare secrets use `MessageDigest.isEqual`, because `equals` may return earlier on mismatch and leak timing.

## Engineering scenario: substring and retained memory

Before Java 7u6, `substring` shared the parent's `char[]`. Keeping a 10-character token from a 5 MB document retained the 5 MB. Since then `substring` copies: O(n), but no hidden retention. The old trade-off is a favourite interview question, because it shows how an optimization becomes a leak.

## Interview questions

??? question "How many objects does `String s = new String(\"abc\")` create?"
    One or two. The literal is created and pooled if this constant has not been resolved before. `new` always creates another `String`. The backing array is shared.

??? question "Why is String's hash cached, and is that thread-safe?"
    Strings are the most common map keys. The cache is written without synchronization, which is a *benign data race*: the computation is idempotent, an `int` write is atomic, and the code reads the field once into a local. Thread A may recompute but never sees a wrong value. Before JDK 13 a string whose hash was really zero was recomputed every time; the `hashIsZero` flag fixed that.

??? question "Should passwords be char[] or String?"
    `char[]` can be wiped, while a string lives until collected and may appear in a heap dump. In practice most frameworks turn it into a `String` anyway, so this is defence in depth. Short retention, no logging and controlled heap dumps matter more.

## Exercises

1. Use JOL to compare the footprint of `"hello"` with the same text plus one CJK character.
2. Benchmark `+=` in a loop against `StringBuilder` for 10, 1,000 and 100,000 iterations.

## Summary

A `String` is a final byte array with a coder flag and cached hash. Literals are pooled on the heap. Use `+` for expressions, a builder for loops, and deduplication rather than interning for memory.
