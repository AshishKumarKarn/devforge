---
level: Foundation
objectives:
  - State precisely what a variable holds for primitive and reference types
  - Predict numeric promotion, overflow and narrowing
  - Explain wrapper caching, boxing cost and the traps of floating point
related: [core-java/02-fundamentals/control-arrays-methods.md, core-java/11-jvm/memory.md]
refs: [jls4, jls5, jls15, jep401]
---
# Types, variables and operators

## Two kinds of value

Java has exactly two kinds of value: **primitives** and **references**. There is no such thing as a variable that holds an object. `Order o` holds a reference, or `null`. Almost every confusion about assignment, `==` and parameter passing disappears once that sentence is taken literally.

```mermaid
flowchart LR
    subgraph F["Stack frame"]
        A["int qty = 5"]
        B["Order a"]
        C["Order b = a"]
    end
    subgraph H["Heap"]
        O["Order object: header, id, total"]
    end
    B --> O
    C --> O
```

| Type | Bits | Range or precision | Field default |
|---|---|---|---|
| `boolean` | JVM-dependent, one byte per array element in HotSpot | true / false | false |
| `byte` / `short` | 8 / 16 | signed two's complement | 0 |
| `char` | 16 | unsigned UTF-16 code unit, not a character | `\u0000` |
| `int` / `long` | 32 / 64 | signed two's complement | 0 |
| `float` / `double` | 32 / 64 | about 7 / 15 to 17 significant decimal digits | 0.0 |
| reference | 32 with compressed oops, otherwise 64 | any object of the type, or null | null |

Defaults apply to fields and array elements. **Local variables have no default**; the compiler demands definite assignment, because a forgotten local is nearly always a bug and flow analysis can prove it.

## Promotion, casting and overflow

Arithmetic on `byte`, `short` and `char` happens in `int`. Mixed operands widen to the larger type. Integer overflow wraps silently.

```java title="Promotion.java"
public class Promotion {
    public static void main(String[] args) {
        byte b = 10;
        b += 300;                       // compound assignment hides a narrowing cast
        System.out.println(b);
        System.out.println((byte) 200);
        System.out.println(Integer.MAX_VALUE + 1);
        System.out.println(Math.abs(Integer.MIN_VALUE));
        long micros = 24 * 60 * 60 * 1000 * 1000;      // overflows before widening
        System.out.println(micros);
        System.out.println((int) 3.99e20);             // saturates, does not wrap
        System.out.println((int) Double.NaN);
        System.out.println('a' + 1);
        System.out.println((char) ('a' + 1));
        System.out.println(-7 / 2 + " " + -7 % 2 + " " + Math.floorMod(-7, 2));
    }
}
```

```text title="Output"
54
-56
-2147483648
-2147483648
500654080
2147483647
0
98
b
-3 -1 1
```

Work through the surprising ones:

- `b += 300` means `b = (byte) (b + 300)`. 310 does not fit, so the low 8 bits give 54. `b = b + 300` would not compile.
- `Math.abs(Integer.MIN_VALUE)` stays negative because +2147483648 is not representable. This matters when you write `Math.abs(hash) % buckets`; use `Math.floorMod(hash, buckets)`.
- `24 * 60 * 60 * 1000 * 1000` is computed entirely in `int` and only then widened. Write `24L * ...`, or use `Math.multiplyExact`, or better, `Duration`.
- Floating point to integral casts **saturate**, and NaN becomes 0. Integral narrowing **wraps**.

## Floating point

`0.1 + 0.2 != 0.3` because none of those values has a finite binary expansion. Rules that follow:

- Never use `double` for money. Use `BigDecimal` built from a **string** (`new BigDecimal("0.1")`), or a `long` of minor units.
- `BigDecimal.equals` compares scale too: `2.0` and `2.00` are not equal. Use `compareTo() == 0`, and beware of `BigDecimal` keys in hash maps.
- `NaN != NaN`, so test with `Double.isNaN`. `Double.equals` and `Double.compare` deliberately differ from `==`: they treat NaN as equal to itself and `0.0` as different from `-0.0`, so doubles behave sanely as keys.

## Wrappers and boxing

Generics work only with references, so `int` becomes `Integer` at that boundary.

```java title="Boxing.java"
import java.util.*;

public class Boxing {
    public static void main(String[] args) {
        Integer a = 127, b = 127, c = 128, d = 128;
        System.out.println((a == b) + " " + (c == d) + " " + c.equals(d));
        Long l = 128L;
        System.out.println(l.equals(128) + " " + (l == 128));
        List<Integer> list = new ArrayList<>(List.of(10, 20, 30));
        list.remove(1);
        list.remove(Integer.valueOf(10));
        System.out.println(list);
        Object o = true ? 1 : 2.0;
        System.out.println(o);
    }
}
```

```text title="Output"
true false true
false true
[30]
1.0
```

- `Integer.valueOf` must cache -128 to 127. `==` on wrappers therefore passes unit tests with small numbers and fails in production with large ones.
- `Long.equals(Integer)` is false because the types differ, while `l == 128` unboxes and compares numerically.
- The conditional expression unified `int` and `double` to `double` before boxing.

**Cost.** An `Integer` takes 16 bytes on 64-bit HotSpot, plus the reference to it, against 4 bytes for an `int`. It also destroys locality. In hot paths use `IntStream`, primitive arrays or primitive collections.

!!! info "Where this is heading"
    JEP 401 (Value Objects, a preview feature targeted at JDK 28) makes wrappers such as `Integer` identity-free when preview features are on, so `==` would compare their contents. Do not rely on identity of value-like objects today.

## Operators worth a second look

- `&&` and `||` short-circuit; `&` and `|` on booleans evaluate both sides.
- `>>` copies the sign bit, `>>>` shifts in zeros. Shift distance is masked: `1 << 32` equals `1`, because only the low 5 bits count for `int`.
- Operands are evaluated **left to right**, always. `i = i++` leaves `i` unchanged: the old value is pushed, `i` is incremented, then the old value is stored back.

## Engineering scenario: the counter that went negative

A metrics agent reported negative request counts after about 25 days. The total latency was kept in an `int` of milliseconds: 2^31 ms is 24.8 days. Overflow raises nothing, so the dashboard was simply wrong. The fix was `long` (or `LongAdder` under contention). The lesson is to use `Math.addExact` wherever a wrapped value would be a correctness bug and not just a glitch.

## Common mistakes

- Comparing wrappers or strings with `==`.
- Auto-unboxing a `null` from `map.get(key)` into an `int`, producing a `NullPointerException` on a line with no visible dereference.
- Treating `char` as a character. Emoji need two `char` values; use code points.

## Interview questions

??? question "Is Java pass-by-reference for objects?"
    No. Java always passes by value, and for objects the value is a reference. The callee can mutate the shared object but cannot make the caller's variable point elsewhere. The [next lesson](control-arrays-methods.md#pass-by-value-precisely) demonstrates it with a failed swap.

??? question "Why does `short s = 1; s = s + 1;` fail while `s += 1` compiles?"
    `s + 1` has type `int` after binary numeric promotion and assigning it needs an explicit narrowing cast. Compound assignment includes an implicit cast to the left-hand type (JLS 15.26.2). `final short x = 1; short y = x + 1;` does compile, because the constant expression is known to fit.

??? question "What does `Integer i = 1000; int j = 1000; i == j` evaluate to, and why?"
    True. When one operand is primitive, the wrapper is unboxed and a numeric comparison happens. Identity comparison occurs only when both operands are references.

## Exercises

1. Predict, then run: `System.out.println(1.0 / 0 + " " + 0.0 / 0 + " " + (0.0 == -0.0));`
2. Write a midpoint method for binary search that cannot overflow, in two different ways.
3. Find a place in your codebase where `map.get()` is unboxed without a null check.

## Summary

Variables hold primitives or references, nothing else. Integer arithmetic wraps, floating-to-integer casts saturate, wrappers cache a small range, and arithmetic happens in `int` or wider. Most fundamentals bugs come from forgetting one of these four facts.
