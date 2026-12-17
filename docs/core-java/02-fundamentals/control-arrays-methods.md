---
level: Foundation
objectives:
  - Prove with code that Java passes everything by value
  - Use modern switch and labelled control flow without surprises
  - Explain array covariance, layout and why arrays and generics clash
  - Predict overload resolution in the presence of boxing and varargs
prereqs: [core-java/02-fundamentals/index.md]
related: [core-java/06-generics/wildcards-erasure.md, core-java/10-modern-java/index.md]
refs: [jls14, jls15, jep361]
---
# Control flow, arrays and methods

## Control flow

The classic `switch` statement falls through. `switch` **expressions** (standard since Java 14) with `->` do not, must be exhaustive, and return a value.

```java title="Shipping.java"
public class Shipping {
    enum Tier { FREE, PLUS, PRIME }

    static int days(Tier tier, boolean remote) {
        return switch (tier) {
            case PRIME -> 1;
            case PLUS, FREE -> {
                int base = tier == Tier.PLUS ? 3 : 6;
                yield remote ? base + 2 : base;
            }
        };
    }

    public static void main(String[] args) {
        System.out.println(days(Tier.PRIME, true) + " " + days(Tier.FREE, true));
        outer:
        for (int i = 2; ; i++) {
            for (int d = 2; d * d <= i; d++) if (i % d == 0) continue outer;
            if (i > 20) { System.out.println("first prime above 20: " + i); break; }
        }
    }
}
```

```text title="Output"
1 8
first prime above 20: 23
```

Leave out `default` when switching over an enum or sealed type in an expression. The compiler then **fails the build** when someone adds a constant, which is better than discovering it through a default branch at run time.

## Arrays

An array is an object: header, 32-bit length, then contiguous elements. Two consequences matter in practice.

**Locality.** `int[]` is one block of memory, so sequential scans are prefetched by the CPU. `Integer[]` is a block of references to objects that may be anywhere. `int[1000][1000]` is an array of 1000 references to row arrays, so iterate row by row.

**Covariance.** `String[]` is a subtype of `Object[]`. That was needed before generics, so that `Arrays.sort(Object[])` could accept any array. The price is a run-time check on every reference store:

```java title="Covariance.java"
public class Covariance {
    public static void main(String[] args) {
        Object[] objects = new String[1];
        try {
            objects[0] = 42;
        } catch (ArrayStoreException e) {
            System.out.println("rejected at run time: " + e.getMessage());
        }
    }
}
```

```text title="Output"
rejected at run time: java.lang.Integer
```

Arrays know their element type at run time (*reified*); generics do not (*erased*). That mismatch is why `new List<String>[10]` is illegal.

## Methods

### Pass-by-value, precisely

```java title="PassByValue.java"
public class PassByValue {
    static class Account { int balance; Account(int b) { balance = b; } }

    static void swap(Account x, Account y) { Account t = x; x = y; y = t; }
    static void deposit(Account x) { x.balance += 50; }

    public static void main(String[] args) {
        Account a = new Account(1), b = new Account(2);
        swap(a, b);
        System.out.println(a.balance + " " + b.balance);
        deposit(a);
        System.out.println(a.balance);
    }
}
```

```text title="Output"
1 2
51
```

`swap` received copies of two references and exchanged the copies. In a true pass-by-reference language such as C++ with `Account&`, the caller's variables would have been swapped. Mutation through a copied reference is visible; reassignment is not.

### Overload resolution

Overloads are selected **at compile time** from static types, in three phases. The first phase that finds an applicable method wins:

1. No boxing, no varargs: exact match, widening or subtyping
2. Boxing and unboxing allowed
3. Varargs allowed

```java title="Overloads.java"
public class Overloads {
    static String f(long x) { return "long"; }
    static String f(Integer x) { return "Integer"; }
    static String f(Object x) { return "Object"; }
    static String f(int... x) { return "varargs"; }
    static String g(Object o) { return "Object"; }
    static String g(String s) { return "String"; }

    public static void main(String[] args) {
        System.out.println(f(1));
        System.out.println(f((short) 1));
        System.out.println(f('a', 'b'));
        System.out.println(g(null));
        Object o = "text";
        System.out.println(g(o));
    }
}
```

```text title="Output"
long
long
varargs
String
Object
```

`f(1)` picks `long`, not `Integer`, because widening is phase 1 and boxing is phase 2. This keeps code written before Java 5 behaving the same way. `g(null)` picks the most specific applicable type. `g(o)` uses the static type `Object`, even though the object is a `String`.

## Memory basics

Locals and references live in stack frames; objects live on the heap. "Primitives live on the stack" is wrong in general: a primitive *field* lives inside its heap object. And the JIT may never allocate an object that does not escape, keeping its fields in registers. See [JVM memory](../11-jvm/memory.md).

## Common mistakes

- Returning a mutable internal array from a getter. Array contents cannot be made read-only; return a copy or an unmodifiable list.
- `Arrays.asList(intArray)` gives a `List<int[]>` with one element.
- Adding a more specific overload to a published API, which silently changes which method callers bind to when they recompile.

## Interview questions

??? question "Why is there no StackOverflowError for a deeply nested loop but there is for deep recursion?"
    A loop reuses one frame. Each recursive call pushes a new one, and HotSpot performs no tail-call elimination, partly because stack traces and security checks historically relied on frames. Stack depth depends on `-Xss` and frame size, so it is not a fixed number of calls.

??? question "Can you override and overload main?"
    You can overload `main` freely; the launcher looks for specific signatures. Static methods are hidden, not overridden. Since JDK 25 (JEP 512) the launcher also accepts an instance `main` and one without parameters, choosing `main(String[])` first.

??? question "How would you return two values from a method?"
    Use a small `record`. It is a named, typed, immutable carrier. An `Object[]` or a `Map` loses type safety, and mutating a parameter hides the data flow.

## Exercises

1. Write an overload set where adding one method makes an existing call ambiguous.
2. Time row-major against column-major summation of an `int[5000][5000]` with JMH, and explain the ratio.

## Summary

Switch expressions give exhaustiveness checks, arrays are reified and covariant with a store check, and method arguments are always copied. Overloads are picked at compile time, overrides at run time.
