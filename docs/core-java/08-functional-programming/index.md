---
level: Intermediate
objectives:
  - Explain what a lambda is at compile time and at run time
  - Compose the core functional interfaces
  - Use default and static interface methods deliberately
  - Apply functional principles without fighting the language
related: [core-java/08-functional-programming/streams.md, core-java/01-introduction/bytecode.md]
refs: [jls15, jls9, jep126, api-comparator]
---
# Lambdas and functional interfaces

## Why lambdas

Before Java 8, passing behaviour meant an anonymous class: six lines of ceremony around one line of logic. That friction kept iteration inside client code (`for` loops) rather than in libraries, and only a library that controls iteration can make it lazy or parallel. Lambdas exist mainly so that **streams** could exist.

## Functional interfaces

A functional interface has exactly one abstract method. `@FunctionalInterface` makes the compiler enforce it.

| Interface | Shape | Example |
|---|---|---|
| `Supplier<T>` | `() -> T` | deferred creation, lazy log messages |
| `Consumer<T>` | `T -> void` | side effects |
| `Function<T,R>` | `T -> R` | mapping, `andThen`, `compose` |
| `UnaryOperator<T>` / `BinaryOperator<T>` | `T -> T` / `(T,T) -> T` | `replaceAll`, reduction |
| `Predicate<T>` | `T -> boolean` | filtering, `and`, `or`, `negate` |
| `IntFunction`, `ToLongFunction`, ... | primitive variants | avoid boxing |

A lambda has no type of its own. It takes the **target type** from context, so the same `x -> x + 1` may be a `Function<Integer,Integer>` or an `IntUnaryOperator`, while `var f = x -> x + 1` does not compile.

## Method references

| Kind | Example | Equivalent |
|---|---|---|
| Static | `Integer::parseInt` | `s -> Integer.parseInt(s)` |
| Bound instance | `log::info` | `m -> log.info(m)` |
| Unbound instance | `String::length` | `s -> s.length()` |
| Constructor | `ArrayList::new` | `() -> new ArrayList<>()` |

A **bound** reference evaluates its receiver immediately; a lambda evaluates it at each call:

```java title="Capture.java"
import java.util.function.*;

public class Capture {
    static String prefix = "A";
    public static void main(String[] args) {
        Supplier<String> bound = prefix::toLowerCase;        // receiver captured now
        Supplier<String> lambda = () -> prefix.toLowerCase(); // field read at each call
        prefix = "B";
        System.out.println(bound.get() + " " + lambda.get());

        Function<Integer, Integer> plusOne = x -> x + 1, twice = x -> x * 2;
        System.out.println(plusOne.andThen(twice).apply(5) + " " + plusOne.compose(twice).apply(5));

        Runnable[] jobs = new Runnable[3];
        for (int i = 0; i < 3; i++) { int copy = i; jobs[i] = () -> System.out.print(copy + " "); }
        for (Runnable r : jobs) r.run();
        System.out.println();
    }
}
```

```text title="Output"
a b
12 11
0 1 2 
```

## Capture and "effectively final"

Captured locals must be effectively final. The lambda may run later, possibly on another thread, after the frame is gone, so the value is **copied** into it. If the local could change, the copy and the original would disagree. Mutable capture would also invite data races. An `AtomicInteger` or one-element array gets past the compiler, but usually signals that a reduction was wanted.

In a lambda, `this` is the **enclosing** object; in an anonymous class it is the anonymous instance. A lambda that uses a field therefore captures the whole enclosing object, which is a common leak with long-lived listeners.

## Run-time mechanics

```mermaid
sequenceDiagram
    participant C as Call site
    participant B as LambdaMetafactory
    participant H as Hidden class
    C->>B: first execution of invokedynamic
    B->>H: spin class implementing Function
    B-->>C: link call site permanently
    C->>H: non-capturing: reuse one instance
    C->>H: capturing: new instance per evaluation
```

Consequences: the first lambda in a process adds start-up time; non-capturing lambdas are effectively free afterwards; stack traces show names like `lambda$main$0`.

## Default and static interface methods

Default methods let interfaces evolve (`Iterable.forEach`, `Map.merge`). Static methods keep factories beside the type (`Comparator.comparing`). Private interface methods (Java 9) share code between defaults. Conflict rules are in [Abstraction](../03-oop/abstraction-composition.md#resolving-conflicts-between-defaults).

## Principles that pay off in Java

- **Pure core, imperative shell.** Put decisions in pure functions and I/O at the edges. Pure functions need no mocks.
- **Immutability by default**, with records as data carriers.
- **Functions as strategy.** A `Map<Type, Function<..>>` often replaces a class hierarchy of one-method strategies.
- **Know where to stop.** Java has no tail-call elimination and checked exceptions do not fit standard interfaces. Deep monad-like chains are harder to debug than a loop.

### Checked exceptions in lambdas

`Function.apply` declares none. Options: handle inside the lambda, write your own `ThrowingFunction` and adapt it, or use a loop. Do not wrap blindly in `RuntimeException`; `UncheckedIOException` at least keeps the meaning.

## Interview questions

??? question "Is a lambda just syntactic sugar for an anonymous class?"
    No. It has different `this` semantics, introduces no new scope for names, compiles to `invokedynamic` and not a class file, has no guaranteed identity, and may be one shared instance.

??? question "Why must captured variables be effectively final when captured fields need not be?"
    A field lives in the heap object, and the lambda captures the reference to that object, so everyone sees the same storage. A local lives in a frame that can disappear, so only its value can be copied.

??? question "Comparator has many abstract-looking methods, including equals. Why is it functional?"
    `equals` is also a public method of `Object`, so every implementation already has it, and the JLS excludes such methods from the count. Everything else except `compare` is default or static.

## Exercises

1. Implement `compose` for a list of `UnaryOperator<T>` with `reduce`.
2. Write `ThrowingFunction<T, R, E extends Exception>` with an adapter that keeps the original exception as cause.

## Summary

A lambda is a value with a target type, linked lazily through `invokedynamic`. It copies locals, refers to the enclosing `this`, and exists so that libraries can own iteration.
