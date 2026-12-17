---
level: Intermediate
objectives:
  - Explain lambdas, functional interfaces and stream laziness
  - Use collectors and Optional correctly
related: [core-java/08-functional-programming/index.md, core-java/08-functional-programming/streams.md, core-java/08-functional-programming/optional-datetime.md]
refs: [jep126, api-stream, api-collectors, api-optional, api-time, api-gatherers]
---
# Java 8 and streams in nine minutes

## In one minute

- Java 8 (2014) brought lambdas, method references, default methods, streams, `Optional`, `java.time` and `CompletableFuture`.
- A lambda implements a **functional interface** (one abstract method). Captured locals must be effectively final.
- Streams are **lazy**: intermediate operations run only when a terminal operation pulls, element by element, and short-circuit.
- A stream can be consumed once. Prefer stateless, non-interfering lambdas.

## Laziness, visibly

```java title="Lazy.java"
import java.util.stream.Stream;

public class Lazy {
    public static void main(String[] args) {
        Stream.of(1, 2, 3, 4)
            .filter(x -> { System.out.print("f" + x + " "); return x % 2 == 0; })
            .map(x -> { System.out.print("m" + x + " "); return x * 10; })
            .findFirst()
            .ifPresent(System.out::println);
    }
}
```

```text title="Output"
f1 f2 m2 20
```

Elements flow through the whole pipeline one at a time; 3 and 4 are never touched.

## Must-know table

| Topic | Fact |
|---|---|
| Core interfaces | `Function`, `Predicate`, `Supplier`, `Consumer`, `UnaryOperator`, `BinaryOperator`, plus primitive variants |
| Method references | static, bound instance, unbound instance, constructor |
| Stateful ops | `sorted`, `distinct` buffer elements |
| `toMap` | throws on duplicate keys unless you give a merge function |
| `groupingBy` | `Map<K, List<V>>` by default; add a downstream collector for counts or sums |
| `parallel()` | common ForkJoinPool; worth it only for large, CPU-bound, splittable work |
| `peek` | for debugging; may not run if the result can be computed without it |
| `Stream.toList()` | JDK 16, unmodifiable |
| Gatherers | `Stream.gather` for custom intermediate operations, final in JDK 24 (JEP 485) |

## Optional

Use it as a **return type** for "may be absent". Do not use it for fields, parameters or collections. Prefer `map`, `orElseGet`, `orElseThrow` over `isPresent` plus `get`. `orElse(expensive())` evaluates the argument always.

## java.time

`Instant` for machine time, `LocalDate`/`LocalDateTime` without zone, `ZonedDateTime` for human time with rules, `Duration` and `Period`. All immutable and thread-safe, unlike `Date` and `SimpleDateFormat`.

## Rapid-fire questions

??? question "Why must captured variables be effectively final?"
    The lambda captures a copy of the value. Allowing changes would make the two copies diverge, and would invite data races on locals.

??? question "Difference between `map` and `flatMap`?"
    `map` transforms each element into one element; `flatMap` transforms each into a stream and concatenates them.

??? question "Is a parallel stream always faster?"
    No. Splitting, merging and contention cost time; `LinkedList` splits badly; blocking work starves the shared pool. Measure.

## Say it in an interview

"Streams are lazy pipelines evaluated by the terminal operation, one element at a time with short-circuiting. I keep lambdas side-effect free, give `toMap` a merge function, use Optional only as a return type, and use java.time for anything involving dates."
