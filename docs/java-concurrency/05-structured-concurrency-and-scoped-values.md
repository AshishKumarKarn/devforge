---
level: Senior
priority: critical
summary: Structured concurrency with StructuredTaskScope (seventh preview in JDK 27, final in JDK 28), joiners, cancellation, timeouts and observability, and scoped values (final since JDK 25) as the replacement for ThreadLocal context, compared with CompletableFuture and executors, with a runnable scoped-value demo.
objectives:
  - Explain the problems unstructured concurrency causes and how StructuredTaskScope fixes them
  - Use joiners, cancellation and timeouts for fan-out work
  - Replace ThreadLocal request context with scoped values
related: [core-java/10-modern-java/virtual-threads.md, core-java/17-concurrency/completablefuture.md, java-concurrency/04-concurrency-design-patterns.md]
refs: [jep533, jep543, jep506]
---
# Structured concurrency and scoped values

## The problem with unstructured concurrency

```java
Response handle(long userId) throws Exception {
    Future<User> user = executor.submit(() -> users.find(userId));
    Future<List<Order>> orders = executor.submit(() -> orders.recent(userId));
    return new Response(user.get(), orders.get());               // if user.get() throws...
}
```

If loading the user fails, `handle` throws, but the **orders task keeps running**: nobody cancels it, it may hold a connection, and its failure is never seen. If the request thread is interrupted, neither subtask notices. A thread dump shows the subtasks as unrelated threads. `CompletableFuture` chains have the same gaps: cancellation does not propagate to the running work.

**Structured concurrency** applies the rule of structured programming to threads: subtasks start and **finish inside a lexical block**, like a method call. When the block ends, every subtask has completed or been cancelled.

## StructuredTaskScope

`StructuredTaskScope` is a **preview** API through JDK 27 ([JEP 533](https://openjdk.org/jeps/533), seventh preview, run with `--enable-preview`) and becomes **final in JDK 28** ([JEP 543](https://openjdk.org/jeps/543), due March 2027) with no API changes from JDK 27.

```java
Response handle(long userId) throws ExecutionException, InterruptedException {
    try (var scope = StructuredTaskScope.open()) {                // default policy: fail if any subtask fails
        Subtask<User> user = scope.fork(() -> users.find(userId));
        Subtask<List<Order>> orders = scope.fork(() -> orderService.recent(userId));
        scope.join();                                             // waits; throws ExecutionException on first failure
        return new Response(user.get(), orders.get());
    }                                                             // close(): nothing can outlive the block
}
```

What the scope guarantees:

- each `fork` runs the subtask in a **new virtual thread** by default;
- if a subtask fails, the scope is **cancelled**: the other subtasks are **interrupted**, and `join` throws (in JDK 27, an `ExecutionException` with the failure as its cause, like `Future.get`);
- if the owner thread is interrupted while joining, the subtasks are cancelled too;
- subtasks can be forked only by the owner thread or threads in the scope, and the scope must be joined before results are read;
- thread dumps (`jcmd <pid> Thread.dump_to_file -format=json`) show subtasks **grouped under their scope**.

## Joiners: completion policies

A `Joiner` decides when the scope is done and what `join` returns:

| Joiner | Policy | Typical use |
|---|---|---|
| default `open()` | all must succeed; cancel on first failure; `join` returns null, read each `Subtask` | fan-out of different calls |
| `Joiner.allSuccessfulOrThrow()` | all must succeed; `join` returns the results as a list | same-typed fan-out |
| `Joiner.anySuccessfulOrThrow()` | first success wins; cancel the rest | hedged requests to replicas, racing mirrors |
| `Joiner.awaitAllSuccessfulOrThrow()` | wait for all to succeed; `join` returns null | fan-out where results are read from each `Subtask` |
| `Joiner.allUntil(predicate)` | wait for all, or until a completed subtask matches the predicate; failures do not cancel; `join` returns all subtasks | best-effort enrichment: inspect each subtask's state |
| custom `Joiner` | your own `onFork`, `onComplete`, `result` and `timeout` logic | quorum (2 of 3), collect successes and ignore failures |

JDK 27 removed the earlier `awaitAll()` joiner (use `allUntil`) and replaced `onTimeout()` with `timeout()`; check the javadoc of your JDK while the API is in preview.

```java
String fetchQuote(List<URI> replicas) throws ExecutionException, InterruptedException {
    try (var scope = StructuredTaskScope.open(Joiner.<String>anySuccessfulOrThrow(),
                                             cf -> cf.withTimeout(Duration.ofMillis(300)))) {
        for (URI replica : replicas) scope.fork(() -> http.get(replica));
        return scope.join();                                      // fastest success; the others are cancelled
    }
}
```

A timeout cancels the scope when it expires; the joiner's `timeout()` method decides whether that produces a result or an exception.

## Scoped values

`ThreadLocal` has long carried request context (user, tenant, trace id), but it has problems that matter more with millions of virtual threads:

| ThreadLocal | ScopedValue |
|---|---|
| mutable: any code can `set` it | immutable within a binding; rebinding creates a nested scope |
| unbounded lifetime: forgetting `remove()` leaks across pooled tasks | bound for the duration of a call, then gone |
| `InheritableThreadLocal` copies values to every child thread | inherited cheaply by `StructuredTaskScope` subtasks only |
| per-thread storage cost | cheap to bind and read, designed for many virtual threads |

Scoped values are **final since JDK 25** ([JEP 506](https://openjdk.org/jeps/506)):

```java title="ScopedValueDemo.java"
public class ScopedValueDemo {
    static final ScopedValue<String> REQUEST_ID = ScopedValue.newInstance();
    static final ScopedValue<String> TENANT = ScopedValue.newInstance();

    static void log(String message) {
        System.out.println("  [" + REQUEST_ID.orElse("no-request") + " / " + TENANT.orElse("-") + "] " + message);
    }

    static String handle() {                                     // no context parameters threaded through
        log("handling request");
        repository();
        return "ok:" + REQUEST_ID.get();
    }

    static void repository() { log("querying orders for tenant " + TENANT.get()); }

    public static void main(String[] args) throws Exception {
        log("startup, nothing bound");

        ScopedValue.where(REQUEST_ID, "req-1").where(TENANT, "acme").run(() -> {
            handle();
            ScopedValue.where(TENANT, "internal").run(() -> log("nested rebinding for an admin sub-call"));
            log("back in the outer binding");

            boolean[] seenInPlainThread = new boolean[1];
            Thread t = new Thread(() -> seenInPlainThread[0] = REQUEST_ID.isBound());
            t.start();
            try { t.join(); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            log("plain new Thread sees the binding: " + seenInPlainThread[0]);
        });

        String result = ScopedValue.where(REQUEST_ID, "req-2").where(TENANT, "globex").call(ScopedValueDemo::handle);
        System.out.println("result = " + result);
        System.out.println("bound after the call: " + REQUEST_ID.isBound());
        try { REQUEST_ID.get(); } catch (java.util.NoSuchElementException e) { System.out.println("get() outside a binding -> NoSuchElementException"); }
    }
}
```

```text title="Output"
  [no-request / -] startup, nothing bound
  [req-1 / acme] handling request
  [req-1 / acme] querying orders for tenant acme
  [req-1 / internal] nested rebinding for an admin sub-call
  [req-1 / acme] back in the outer binding
  [req-1 / acme] plain new Thread sees the binding: false
  [req-2 / globex] handling request
  [req-2 / globex] querying orders for tenant globex
result = ok:req-2
bound after the call: false
get() outside a binding -> NoSuchElementException
```

Subtasks forked in a `StructuredTaskScope` **do** inherit the scoped values bound when the scope was opened; plain threads and executor tasks do not, as the demo shows. That makes the binding's lifetime exactly the structured block.

## Choosing a tool

| Need | Tool |
|---|---|
| fan out a few blocking calls per request and combine | `StructuredTaskScope` (or, before JDK 28 final, virtual threads with careful cancellation) |
| asynchronous pipelines, callbacks, non-blocking libraries | `CompletableFuture` with an explicit executor |
| long-lived background work | an `ExecutorService` owned by a component with a clear shutdown |
| streams of data with backpressure | reactive streams ([next lesson](06-reactive-streams-and-backpressure.md)) |
| request context | `ScopedValue` (JDK 25+), `ThreadLocal` only with strict `remove()` in older code |

## Engineering scenario

An aggregation endpoint fanned out to five services with `CompletableFuture.allOf`. When one service failed fast, the response returned an error in 20 ms, but the other four calls kept running for up to 2 seconds each; under an incident they doubled the load on already slow services. Using a structured scope with the default policy cancelled the remaining calls on the first failure, and the team added a scope-level timeout so no request outlived its SLA. Trace ids moved from a `ThreadLocal` copied manually into each task to a scoped value inherited by every subtask.

## Common mistakes

- Treating preview APIs as stable in production before your JDK makes them final.
- Forgetting that subtasks must respond to interruption (blocking I/O on virtual threads does; tight CPU loops must check).
- Using `ThreadLocal` with virtual threads for large or per-request objects without `remove()`.
- Fire-and-forget tasks from request handlers with no owner, timeout or cancellation.
- Expecting scoped values to flow into arbitrary executors.

## Interview questions

??? question "What problem does structured concurrency solve?"
    Unstructured tasks can outlive the operation that started them: failures are lost, siblings are not cancelled, interruption does not propagate, and observability is poor. A structured scope ties subtasks to a lexical block, cancelling and joining them all before it exits.

??? question "What happens when one subtask fails in a default StructuredTaskScope?"
    The scope is cancelled, the other subtasks are interrupted, and `join` throws an exception carrying the failure (an `ExecutionException` in JDK 27).

??? question "Why are scoped values better than ThreadLocal for virtual threads?"
    They are immutable per binding, have a bounded lifetime tied to the call, cannot leak between tasks, are cheap to inherit into structured subtasks, and avoid per-thread mutable storage across millions of threads.

## Exercises

1. Write a scope that calls three price providers and returns the cheapest quote from those that answer within 200 ms, ignoring failures. Which joiner do you need?
2. Extend `ScopedValueDemo` with a third scoped value for the authenticated user, and show what `repository()` sees inside a nested rebinding.

## Summary

Structured concurrency makes subtasks finish inside the block that started them, with cancellation on failure, propagated interruption and grouped thread dumps; `StructuredTaskScope` is a preview through JDK 27 and final in JDK 28, with joiners for all, any, or custom policies and scope timeouts. Scoped values, final since JDK 25, carry immutable context for the duration of a call and are inherited by structured subtasks, replacing most `ThreadLocal` use.
