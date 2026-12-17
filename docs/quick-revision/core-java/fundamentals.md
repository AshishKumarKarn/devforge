---
level: Foundation
objectives:
  - Recall the numeric and boxing rules that produce surprising output
  - Explain pass-by-value precisely
related: [core-java/02-fundamentals/index.md, core-java/02-fundamentals/control-arrays-methods.md, quick-revision/core-java/oop.md]
refs: [jls4, jls5, jls15]
---
# Fundamentals in eight minutes

## In one minute

- Eight primitives; everything else is a reference. **Java passes everything by value**: for objects, the value is the reference.
- Arithmetic on `byte`, `short`, `char` is done in `int`. Integer overflow wraps silently.
- `==` compares values for primitives and identities for references.
- Floating point is binary: `0.1 + 0.2 != 0.3`. Money uses `long` minor units or `BigDecimal`.
- Wrappers are cached from -128 to 127 by `valueOf`, so `==` on boxed values works only by accident.

## Must-know facts

| Type | Bits | Range or note |
|---|---|---|
| `byte` | 8 | -128 to 127 |
| `short` | 16 | -32,768 to 32,767 |
| `char` | 16 | unsigned, 0 to 65,535, a UTF-16 code unit |
| `int` | 32 | about ±2.1 billion |
| `long` | 64 | about ±9.2 × 10^18 |
| `float` | 32 | about 7 decimal digits |
| `double` | 64 | about 15 to 16 decimal digits |
| `boolean` | unspecified | not convertible to numbers |

- Division by zero: `int` throws `ArithmeticException`; `double` gives `Infinity` or `NaN`. `NaN != NaN`.
- `%` takes the sign of the dividend; use `Math.floorMod` for a non-negative result.
- Compound assignment casts implicitly: `byte b = 10; b += 300;` compiles, `b = b + 300;` does not.
- Unboxing `null` throws `NullPointerException`, including in a ternary that mixes `Integer` and `int`.
- Switch on strings uses `hashCode` then `equals`.

## Traps in one program

```java title="Traps.java"
public class Traps {
    public static void main(String[] args) {
        Integer a = 127, b = 127, c = 128, d = 128;
        System.out.println((a == b) + " " + (c == d));
        System.out.println(0.1 + 0.2 == 0.3);
        System.out.println((byte) 200);
        System.out.println(Integer.MAX_VALUE + 1);
        System.out.println('a' + 'b');
        System.out.println("" + 'a' + 'b');
        System.out.println(Math.abs(Integer.MIN_VALUE));
        System.out.println(-7 / 2 + " " + -7 % 2 + " " + Math.floorMod(-7, 2));
    }
}
```

```text title="Output"
true false
false
-56
-2147483648
195
ab
-2147483648
-3 -1 1
```

## Pass by value, once and for all

```java
void reassign(StringBuilder sb) { sb = new StringBuilder("new"); }   // caller sees no change
void mutate(StringBuilder sb)   { sb.append("!"); }                  // caller sees the change
```

The method receives a copy of the reference. Changing the object through it is visible; changing the copy is not.

## Rapid-fire questions

??? question "Why does `Math.abs(Integer.MIN_VALUE)` return a negative number?"
    Its magnitude, 2^31, does not fit in an `int`, so negation overflows back to itself. Use `Math.absExact` to get an exception instead.

??? question "Is `char` signed?"
    No. It is the only unsigned integral primitive, 16 bits.

??? question "What does `final` on a local reference guarantee?"
    The variable cannot be reassigned. The object it points to can still change.

??? question "Why can `Integer x = cond ? 1 : null;` throw?"
    If the other operand is an `int`, the expression's type is `int`, and `null` is unboxed. Here both are fine; with `cond ? 1 : map.get(k)` where `get` returns `null`, unboxing throws.

## Say it in an interview

"Java is strictly pass-by-value; for objects, the value copied is the reference. Primitive arithmetic happens in `int` or wider and overflows silently, so I use `Math.addExact` where overflow matters, and integer minor units or `BigDecimal` for money."
