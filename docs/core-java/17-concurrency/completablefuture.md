---
level: Senior
priority: critical
objectives:
  - Compose asynchronous steps with thenApply, thenCompose, thenCombine and allOf
  - Handle errors and timeouts without losing exceptions
  - Choose executors deliberately instead of relying on the common pool
related: [core-java/17-concurrency/index.md, core-java/10-modern-java/virtual-threads.md, core-java/08-functional-programming/index.md]
refs: [api-cf, api-jucpkg, vt-guide]
---
# CompletableFuture

## Why it exists

A `Future` can only be waited on with a blocking `get`. `CompletableFuture` is a future you can **compose**: "when the user and the orders have both arrived, build the page; if either fails, use a fallback; give up after 500 ms". It implements `CompletionStage`, the pipeline API.

## The core operations

| Method | Like | Use when the next step |
|---|---|---|
| `thenApply(f)` | `map` | is a plain function of the result |
| `thenCompose(f)` | `flatMap` | itself returns a `CompletableFuture` (another async call) |
| `thenCombine(other, f)` | zip | needs the results of two independent futures |
| `thenAccept`, `thenRun` | consume | produces no value |
| `allOf(...)`, `anyOf(...)` | join | waits for all or the first of many |
| `exceptionally(f)` | catch | recovers from a failure with a value |
| `handle(f)`, `whenComplete(f)` | finally | sees the result or the exception |
| `orTimeout`, `completeOnTimeout` | timeout | must bound waiting (Java 9+) |

```mermaid
flowchart LR
    U["fetchUser (async)"] --> C["thenCombine: build page"]
    O["fetchOrders (async)"] --> C
    R["fetchRecommendations (async)"] --> T["completeOnTimeout: empty list after 100 ms"]
    T --> A["allOf then join"]
    C --> A
    A --> P["page"]
```

```java title="AsyncPage.java"
import java.util.*;
import java.util.concurrent.*;

public class AsyncPage {
    static final ExecutorService io = Executors.newFixedThreadPool(8);

    static CompletableFuture<String> fetchUser(int id) {
        return CompletableFuture.supplyAsync(() -> { sleep(50); return "user-" + id; }, io);
    }
    static CompletableFuture<List<String>> fetchOrders(String user) {
        return CompletableFuture.supplyAsync(() -> { sleep(50); return List.of(user + "/order-1", user + "/order-2"); }, io);
    }
    static CompletableFuture<List<String>> fetchRecommendations(int id) {
        return CompletableFuture.supplyAsync(() -> { sleep(2_000); return List.of("slow pick"); }, io);
    }
    static CompletableFuture<Integer> fetchLoyaltyPoints(int id) {
        return CompletableFuture.supplyAsync(() -> { throw new IllegalStateException("loyalty service down"); }, io);
    }

    public static void main(String[] args) {
        long start = System.nanoTime();
        CompletableFuture<String> user = fetchUser(42);
        CompletableFuture<List<String>> orders = user.thenCompose(AsyncPage::fetchOrders);     // depends on user
        CompletableFuture<List<String>> recs = fetchRecommendations(42)
                .completeOnTimeout(List.of(), 100, TimeUnit.MILLISECONDS);                     // bounded wait
        CompletableFuture<Integer> points = fetchLoyaltyPoints(42)
                .exceptionally(ex -> { System.out.println("fallback because: " + ex.getCause().getMessage()); return 0; });

        String page = user.thenCombine(orders, (u, o) -> u + " has " + o.size() + " orders")
                .thenCombine(recs, (s, r) -> s + ", " + r.size() + " recommendations")
                .thenCombine(points, (s, p) -> s + ", " + p + " points")
                .join();
        long ms = (System.nanoTime() - start) / 1_000_000;
        System.out.println(page);
        System.out.println("finished well under the 2 s of the slow service: " + (ms < 1_000));

        CompletableFuture<Integer> failed = CompletableFuture.supplyAsync(() -> 1 / 0, io);
        try { failed.join(); } catch (CompletionException e) { System.out.println("join wraps: " + e.getCause()); }
        io.shutdownNow();
    }

    static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }
}
```

```text title="Output"
fallback because: loyalty service down
user-42 has 2 orders, 0 recommendations, 0 points
finished well under the 2 s of the slow service: true
join wraps: java.lang.ArithmeticException: / by zero
```

## Executors matter

- Without an executor argument, `*Async` methods use `ForkJoinPool.commonPool()`, sized to cores minus one and shared by the whole JVM, including parallel streams. **Blocking I/O there starves everyone.** Always pass an executor for I/O.
- Non-async callbacks (`thenApply`) run on whichever thread completes the previous stage, or on the caller if it is already complete. A slow callback therefore runs on, and blocks, the I/O pool thread.
- With virtual threads, `Executors.newVirtualThreadPerTaskExecutor()` is a good executor for blocking calls; for new code, plain blocking code on virtual threads with [structured concurrency](../10-modern-java/virtual-threads.md#structured-concurrency) is often simpler than long pipelines.

## Error handling

- An exception skips the following `thenApply` stages until an `exceptionally`, `handle` or `whenComplete`.
- `join()` throws an unchecked `CompletionException`, `get()` a checked `ExecutionException`; the cause is the real exception.
- `orTimeout` completes exceptionally with `TimeoutException`; `completeOnTimeout` completes with a default. Neither cancels the underlying work: `cancel(true)` on a `CompletableFuture` does **not** interrupt the running task.
- A future nobody joins and that has no handler swallows its exception. Attach a `whenComplete` that logs.

## Interview questions

??? question "thenApply versus thenCompose?"
    `thenApply` maps the result with a plain function. If the function returns another `CompletableFuture`, `thenApply` gives you a future of a future; `thenCompose` flattens it, chaining the second asynchronous call after the first. **Follow-up:** "And thenCombine?" Runs two independent futures in parallel and combines their results.

??? question "What is wrong with supplyAsync(() -> httpCall())?"
    It runs blocking I/O on the common ForkJoinPool, shared with parallel streams and other libraries, which has only cores minus one threads. Pass a dedicated executor or use virtual threads.

??? question "Does orTimeout stop the slow task?"
    No. It completes the future exceptionally after the timeout; the task keeps running on its thread. Cancellation must be built into the task (timeouts on the HTTP client, interruption checks).

## Exercises

1. Fetch prices from five suppliers in parallel and return the cheapest that answers within 300 ms.
2. Rewrite `AsyncPage` with virtual threads and `StructuredTaskScope`. Compare readability and cancellation behaviour.

## Summary

`CompletableFuture` composes asynchronous steps: `thenApply` maps, `thenCompose` chains, `thenCombine` and `allOf` join. Handle errors explicitly, bound waits with timeouts (which do not cancel work), and give I/O stages their own executor rather than the common pool.
