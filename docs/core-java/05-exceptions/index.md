---
level: Intermediate
objectives:
  - Explain the hierarchy and argue both sides of checked exceptions
  - Predict finally, return and suppressed-exception behaviour
  - Design an exception strategy for a layered service
  - Estimate the real cost of exceptions
related: [core-java/02-fundamentals/control-arrays-methods.md, core-java/11-jvm/troubleshooting.md, hld/11-reliability-patterns/index.md]
refs: [jls11, jls14, jvms4]
---
# Exception handling

## Why exceptions

Return codes fail in two ways: callers forget to check them, and error handling interleaves with the main logic until neither is readable. Exceptions separate the two paths and propagate by default, so an unhandled error is loud. The price is a hidden control path through every method, which is why cleanup needs language support.

## Hierarchy

```mermaid
classDiagram
    Throwable <|-- Error
    Throwable <|-- Exception
    Exception <|-- RuntimeException
    Exception <|-- IOException
    Exception <|-- SQLException
    Error <|-- OutOfMemoryError
    Error <|-- StackOverflowError
    Error <|-- LinkageError
    RuntimeException <|-- NullPointerException
    RuntimeException <|-- IllegalArgumentException
    RuntimeException <|-- IllegalStateException
    class Error { unchecked, JVM or linkage problem }
    class RuntimeException { unchecked, usually a bug }
    class Exception { checked, expected failure }
```

Checked versus unchecked is purely a **compiler** rule. The JVM does not distinguish them, which is why Kotlin and Lombok's `@SneakyThrows` can throw checked exceptions undeclared.

### The checked exception debate

*For*: failure is part of the contract and the compiler makes you decide. *Against*: they leak implementation through layers (`SQLException` in a service interface), do not fit lambdas, and in practice encourage empty catch blocks. Most modern frameworks, including Spring, use unchecked ones.

A workable rule: use checked exceptions only if a reasonable **immediate caller can recover**, and unchecked otherwise. For expected domain outcomes, a sealed result type is often better than either.

## How it works inside

A method's `Code` attribute holds an *exception table*: ranges of instructions, a type and a handler address. `try` costs **nothing** when no exception occurs, because no instruction marks its entry. When one is thrown, the JVM searches the current table, then pops frames one by one until something matches.

`finally` is compiled by **duplicating** its code into every exit path.

The expensive part of an exception is `fillInStackTrace()`, which walks the stack in the constructor. Cost grows with depth, typically microseconds. Two related facts:

- A custom exception used for frequent control flow can disable the trace through the four-argument `Throwable` constructor (`writableStackTrace = false`).
- C2 may replace frequently thrown implicit exceptions such as `NullPointerException` with a **preallocated instance without a stack trace**. If logs show a bare `NullPointerException`, look earlier in the log for the first full trace, or run with `-XX:-OmitStackTraceInFastThrow`.

## finally and return

```java title="FinallyPuzzle.java"
public class FinallyPuzzle {
    @SuppressWarnings("finally")
    static int a() { try { throw new RuntimeException("lost"); } finally { return 1; } }
    static int b() { int x = 1; try { return x; } finally { x = 2; } }
    static StringBuilder c() { var s = new StringBuilder("x"); try { return s; } finally { s.append("y"); } }

    public static void main(String[] args) {
        System.out.println(a() + " " + b() + " " + c());
    }
}
```

```text title="Output"
1 1 xy
```

`a` swallowed an exception: never return or throw from `finally`. `b` had already copied the return value. `c` copied a reference, and the object it points to was changed.

`finally` does not run if the JVM exits (`System.exit`, `kill -9`), the thread never leaves the `try`, or the machine dies. Correctness that must survive a crash belongs in a transaction or write-ahead log, not in `finally`.

## try-with-resources

```java title="Resources.java"
public class Resources {
    record Res(String name) implements AutoCloseable {
        Res { System.out.println("open " + name); }
        @Override public void close() {
            System.out.println("close " + name);
            throw new IllegalStateException("close " + name + " failed");
        }
    }
    public static void main(String[] args) {
        try (var a = new Res("a"); var b = new Res("b")) {
            throw new RuntimeException("body failed");
        } catch (RuntimeException e) {
            System.out.println("caught: " + e.getMessage());
            for (Throwable s : e.getSuppressed()) System.out.println("  suppressed: " + s.getMessage());
        }
    }
}
```

```text title="Output"
open a
open b
close b
close a
caught: body failed
  suppressed: close b failed
  suppressed: close a failed
```

Resources close in reverse order **before** `catch` and `finally` run. The primary exception is kept and close failures are attached. The old `finally { r.close(); }` pattern did the opposite: a failing close replaced the real cause.

!!! warning "Declare each resource separately"
    In `new BufferedReader(new InputStreamReader(open()))`, if an outer constructor throws, the inner stream leaks. Give each resource its own variable.

## Strategy for a layered service

```mermaid
flowchart TB
    DB["Repository: DataAccessException"] -->|"translate, keep cause"| SVC["Domain: InsufficientFundsException"]
    SVC -->|"propagate untouched"| API["Boundary handler"]
    API -->|"domain rule"| E4["422 with stable error code"]
    API -->|"unexpected"| E5["500 with trace id, log once at ERROR"]
```

1. **Throw early**: validate at the boundary, before side effects.
2. **Catch late**: only where you can recover, translate or report.
3. **Translate between layers and keep the cause**: `throw new OrderStoreException("save order " + id, e)`.
4. **Log or rethrow, never both.** Otherwise one failure appears five times.
5. **Put facts in messages**: identifiers and limits, never secrets.

### Interruption

`InterruptedException` is a cancellation request. Swallowing it makes a thread unstoppable.

```java
try {
    queue.put(task);
} catch (InterruptedException e) {
    Thread.currentThread().interrupt();   // restore the flag, since throwing cleared it
    throw new CancellationException("interrupted while queueing");
}
```

## Common mistakes

- `catch (Exception e) {}`, and `catch (Throwable t)` in application code, which traps `OutOfMemoryError` and continues in an unknown state.
- `@Transactional` with checked exceptions: Spring by default rolls back only on unchecked exceptions and errors.
- Throwing inside a `CompletableFuture` stage that nobody joins. The failure vanishes.
- A task submitted with `executor.submit()` whose `Future` is never read hides its exception; with `execute()` it reaches the uncaught exception handler.

## Interview questions

??? question "Should you ever catch OutOfMemoryError?"
    Generally no. Any thread may receive it, not only the guilty one, and invariants may already be broken. Run with `-XX:+ExitOnOutOfMemoryError` and `-XX:+HeapDumpOnOutOfMemoryError` and let the orchestrator restart the process. A defensible exception is one large, isolated allocation, such as decoding an untrusted image, where failure can be contained.

??? question "What is the difference between NoClassDefFoundError and ClassNotFoundException?"
    `ClassNotFoundException` is checked and comes from explicit lookup by name (`Class.forName`, `loadClass`). `NoClassDefFoundError` means a class needed by already compiled code could not be defined. A frequent cause is that an earlier static initializer failed: the first attempt gives `ExceptionInInitializerError`, and later ones give `NoClassDefFoundError`.

??? question "Exception or Optional or sealed result?"
    `Optional` when absence is normal and needs no explanation. A sealed result when there are several expected outcomes the caller must handle, such as `Approved | Declined | NeedsReview`. An exception when the caller normally cannot continue.

## Exercises

1. Write the pre-Java 7 equivalent of a two-resource try-with-resources, with suppression handled correctly.
2. Benchmark throwing at stack depth 10 and 200, with and without a writable stack trace.
3. Review one service for double logging and lost causes.

## Summary

Happy-path `try` is free, throwing costs a stack walk. Let exceptions travel to a layer that can act, translate with the cause attached, close with try-with-resources, and never swallow interruption.
