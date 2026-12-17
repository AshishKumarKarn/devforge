---
level: Senior
priority: critical
objectives:
  - Explain lazy evaluation and how a pipeline is fused into one pass
  - Choose and compose collectors, including downstream collectors
  - Decide when parallel streams help and when they hurt
  - Use gatherers for custom intermediate operations
prereqs: [core-java/08-functional-programming/index.md]
related: [core-java/07-collections/index.md, core-java/08-functional-programming/optional-datetime.md]
refs: [api-stream, api-collectors, api-gatherers, jep485]
---
# Stream API

## Why streams

A loop mixes *what* with *how*. A stream states what: filter, map, group. The library decides how: in one pass, with short-circuiting, possibly in parallel. A stream is not a data structure. It stores nothing, is consumed once, and does nothing until a terminal operation asks.

## Lazy evaluation, observed

```java title="Lazy.java"
import java.util.*;
import java.util.stream.*;

public class Lazy {
    public static void main(String[] args) {
        var pipeline = Stream.of("kafka", "go", "redis", "java")
            .filter(s -> { System.out.println("filter " + s); return s.length() > 3; })
            .map(s -> { System.out.println("map " + s); return s.toUpperCase(); });
        System.out.println("nothing has run yet");
        System.out.println(pipeline.limit(2).toList());
    }
}
```

```text title="Output"
nothing has run yet
filter kafka
map kafka
filter go
filter redis
map redis
[KAFKA, REDIS]
```

Elements travel **one at a time through the whole chain**, not stage by stage, and `java` was never examined.

### How it works inside

Each intermediate operation adds a stage to a linked list. The terminal operation wraps the stages inside out into a chain of `Sink` objects and pushes elements from the source `Spliterator` through it. That is one traversal however many stages exist.

```mermaid
flowchart LR
    SP["Spliterator of source"] -->|push| F["filter sink"] -->|push| M["map sink"] -->|push| L["limit sink"] -->|push| T["collector"]
    L -. "cancellationRequested" .-> SP
```

- **Stateless** operations (`filter`, `map`, `flatMap`, `peek`) need only the current element.
- **Stateful** ones (`sorted`, `distinct`) buffer. `sorted` is a full barrier and loads everything into memory.
- **Short-circuiting** ones (`limit`, `findFirst`, `anyMatch`) can end early, even on infinite streams.

Characteristics of the source (`SIZED`, `SORTED`, `DISTINCT`) allow skipping work. Since Java 9, `count()` may skip the pipeline altogether if the size is known, so side effects in `peek` may never run.

## Collectors

```java title="Sales.java"
import java.util.*;
import static java.util.stream.Collectors.*;

public class Sales {
    record Sale(String region, String product, int amount) {}
    public static void main(String[] args) {
        var sales = List.of(new Sale("APAC", "book", 30), new Sale("EMEA", "pen", 5),
                            new Sale("APAC", "pen", 10), new Sale("EMEA", "book", 45));

        Map<String, Integer> perRegion = sales.stream().collect(
            groupingBy(Sale::region, TreeMap::new, summingInt(Sale::amount)));
        System.out.println(perRegion);

        Map<String, String> bestRegion = sales.stream().collect(groupingBy(Sale::product, TreeMap::new,
            collectingAndThen(maxBy(Comparator.comparingInt(Sale::amount)), m -> m.orElseThrow().region())));
        System.out.println(bestRegion);

        String average = sales.stream().collect(teeing(
            summingInt(Sale::amount), counting(), (sum, n) -> "avg " + sum / n));
        System.out.println(average);

        try { sales.stream().collect(toMap(Sale::region, Sale::amount)); }
        catch (IllegalStateException e) { System.out.println("toMap needs a merge function"); }
    }
}
```

```text title="Output"
{APAC=40, EMEA=50}
{book=EMEA, pen=APAC}
avg 22
toMap needs a merge function
```

A collector is four functions: supplier, accumulator, combiner, finisher. `collect` is a **mutable** reduction: each thread fills its own container and containers are merged. `reduce` is for immutable values. `reduce("", String::concat)` copies the string each time and is O(n^2).

| Need | Use | Note |
|---|---|---|
| Unmodifiable list | `toList()` | allows nulls |
| Mutable list | `collect(toCollection(ArrayList::new))` | `toList()` collector gives no such promise |
| Yes/no split | `partitioningBy` | both keys always present |
| Histogram | `groupingBy(f, counting())` | values are `Long` |

## Gatherers (Java 24)

Before gatherers, you could write custom *terminal* steps but not custom *intermediate* ones. `Stream.gather` (JEP 485, final in JDK 24) closes the gap:

```java title="Windows.java"
import java.util.stream.*;

public class Windows {
    public static void main(String[] args) {
        System.out.println(IntStream.rangeClosed(1, 5).boxed().gather(Gatherers.windowSliding(3)).toList());
        System.out.println(Stream.of(1, 2, 3, 4).gather(Gatherers.scan(() -> 0, Integer::sum)).toList());
    }
}
```

```text title="Output"
[[1, 2, 3], [2, 3, 4], [3, 4, 5]]
[1, 3, 6, 10]
```

`Gatherers.mapConcurrent(n, f)` runs a blocking function on virtual threads with at most `n` in flight, and keeps the encounter order. That is the right tool for calling a remote service per element, rather than `parallel()`.

## Parallel streams

`parallel()` splits the source and runs on the **common ForkJoinPool**, by default with one worker fewer than the number of processors, plus the caller. It helps only when all of these hold:

1. Much CPU work in total. A rule of thumb from the JDK team is N × Q above 10,000, where N is elements and Q the operations per element.
2. The source splits well: arrays, `ArrayList`, `IntStream.range`. Not `LinkedList`, `Files.lines` or `iterate`.
3. Operations are stateless, associative and non-blocking.
4. The machine has idle cores. A busy web server does not.

!!! danger "The production failure"
    A blocking call inside a parallel stream occupies common-pool workers shared by the **whole JVM**: other parallel streams and default `CompletableFuture` async stages. One slow HTTP endpoint can stall unrelated features.

## Common mistakes

- Reusing a stream: `IllegalStateException`.
- Mutating outside state in `forEach`. Use `collect`.
- `map(...).flatMap(Optional::stream)` versus `filter(isPresent).map(get)`. Prefer the first.
- Boxing: `map(Order::amount).reduce(0, Integer::sum)` allocates where `mapToInt(...).sum()` does not.
- `sorted().limit(k)` on huge input sorts everything. Use a bounded heap.

## Interview questions

??? question "What is the difference between findFirst and findAny, and between forEach and forEachOrdered?"
    In sequential streams there is no practical difference. In parallel, `findFirst` and `forEachOrdered` respect encounter order, which costs coordination. Use the unordered ones if order is irrelevant.

??? question "Does Stream.iterate(1, x -> x + 1).filter(x -> x < 5).toList() terminate?"
    No. `filter` cannot know that no further element will match. `takeWhile(x -> x < 5)` stops at the first failure, as does the three-argument `iterate` with a condition.

??? question "Are streams slower than loops?"
    For tiny collections and trivial work, yes: set-up and megamorphic calls have a fixed cost. For real work per element the difference disappears. Choose by readability and measure hot paths with JMH.

??? question "Why must the reduce identity really be an identity?"
    In parallel, every chunk starts from it. `reduce(10, Integer::sum)` adds 10 once sequentially and once **per chunk** in parallel. The accumulator must also be associative: subtraction gives different answers depending on splitting.

## Exercises

1. Given `List<Order>` with lines, compute revenue per category for the last month, sorted descending, top 5.
2. Write a gatherer that drops consecutive duplicates.

## Summary

Streams are lazy pipelines fused into one pass by chained sinks. Collectors compose; gatherers add custom intermediate steps. Parallel streams are for CPU-heavy, splittable, non-blocking work on idle cores.
