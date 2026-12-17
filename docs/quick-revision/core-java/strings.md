---
level: Intermediate
objectives:
  - Predict string identity results with the pool and constants
  - Know how strings are stored and concatenated in modern JDKs
related: [core-java/04-strings/index.md, core-java/04-strings/immutability.md]
refs: [api-string, jep254, jep280, jep378, jls15]
---
# Strings in six minutes

## In one minute

- `String` is immutable and final. That makes it safe to share, cache its hash, and use as a map key.
- Literals and compile-time constants are interned in the **string pool**. `new String("x")` always creates a new object.
- Since JDK 9, **compact strings** (JEP 254) store Latin-1 text in one byte per character and other text in UTF-16.
- Since JDK 9, `+` concatenation compiles to `invokedynamic` (JEP 280), not to explicit `StringBuilder` chains. In loops, still use a `StringBuilder`.
- Text blocks (`"""`) are standard since JDK 15 (JEP 378). String templates were previewed in JDK 21 and 22 and then withdrawn.

## Identity in one program

```java title="Pool.java"
public class Pool {
    public static void main(String[] args) {
        String a = "hello";
        String b = "hel" + "lo";                  // constant, folded at compile time
        String c = new String("hello");
        String d = c.intern();
        final String h = "hel";
        String e = h + "lo";                      // still a constant expression
        String lo = "lo";
        String f = "hel" + lo;                    // computed at run time
        System.out.println((a == b) + " " + (a == c) + " " + (a == d) + " " + (a == e) + " " + (a == f));
    }
}
```

```text title="Output"
true false true true false
```

## Must-know facts

| Topic | Fact |
|---|---|
| Length | `length()` counts UTF-16 code units; emoji take two. Use `codePointCount` for characters. |
| `substring` | copies since JDK 7u6 (no shared array, no leak) |
| `hashCode` | cached after first computation; `s[0]*31^(n-1) + ...` |
| `equals` vs `==` | always `equals` for content |
| `StringBuilder` | not synchronized; `StringBuffer` is, and is rarely needed |
| Passwords | `char[]` can be cleared; a `String` stays until collected |
| G1 | `-XX:+UseStringDeduplication` deduplicates backing arrays of long-lived strings |

## Rapid-fire questions

??? question "Why is String immutable?"
    Security (paths, class names, URLs cannot change after checks), thread safety without locks, hash caching, and safe sharing in the pool.

??? question "How many objects does `new String(\"a\")` create?"
    One new `String` on the heap at run time; the literal `"a"` is in the pool already (created when the class constant is resolved).

??? question "`split` with a dot does not work. Why?"
    The argument is a regular expression; `.` matches any character. Use `"\\."` or `Pattern.quote(".")`.

## Say it in an interview

"Strings are immutable value objects. Literals and constant expressions are pooled, so `==` can appear to work, but I always use `equals`. Modern JDKs store Latin-1 strings compactly and optimise `+` with invokedynamic, but repeated concatenation in a loop still wants a `StringBuilder`."
