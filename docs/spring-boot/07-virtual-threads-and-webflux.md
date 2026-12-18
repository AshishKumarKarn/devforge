---
level: Senior
priority: critical
summary: How Spring MVC uses threads, enabling virtual threads in Spring Boot, pinning and what still limits throughput, when Spring WebFlux and reactive programming are worth it, and how to choose between them, with a runnable comparison of blocking work on platform and virtual threads.
objectives:
  - Explain the thread-per-request model and its limits
  - Enable virtual threads in Spring Boot and know what they do and do not fix
  - Choose between MVC with virtual threads and WebFlux for a given service
related: [core-java/10-modern-java/virtual-threads.md, spring-boot/05-spring-mvc-and-rest.md, core-java/17-concurrency/index.md]
refs: [boot-spring-application, jep444, jep491, framework-webflux]
---
# Virtual threads and WebFlux

## Thread per request

Spring MVC on Tomcat or Jetty handles each request on one thread from start to finish. When the code calls a database or another service, the thread **blocks** while waiting. With platform threads (about 1 MB of stack each, a few hundred to a few thousand per process), the number of concurrent requests is capped by the thread pool:

`concurrent requests = arrival rate × time per request` (Little's law)

At 2,000 requests per second with 100 ms each mostly spent waiting on I/O, you need about **200 threads busy**; at 500 ms per request, about 1,000. Before Java 21, the answer to "more concurrency" was either bigger pools or **reactive** programming.

## Virtual threads in Spring Boot

**Virtual threads** (Java 21, [JEP 444](https://openjdk.org/jeps/444)) are cheap threads managed by the JVM: a blocked virtual thread releases its carrier platform thread, so millions can exist. Enable them in Boot with one property:

```properties
spring.threads.virtual.enabled=true
```

Boot then runs request handling on virtual threads (Tomcat and Jetty), and uses them for `@Async`, scheduled tasks and several messaging listeners. The Boot documentation strongly recommends **Java 24 or later**, because [JEP 491](https://openjdk.org/jeps/491) removed the main cause of **pinning**: before it, a virtual thread blocking inside `synchronized` held on to its carrier thread.

A model of the difference for blocking work:

```java title="VirtualThreadsDemo.java"
import java.time.Duration;
import java.util.concurrent.*;

public class VirtualThreadsDemo {
    static long run(ExecutorService executor, int tasks, Duration blocking) throws Exception {
        long start = System.nanoTime();
        try (executor) {
            for (int i = 0; i < tasks; i++) executor.submit(() -> { Thread.sleep(blocking); return null; });
        }                                                      // close() waits for all tasks
        return Duration.ofNanos(System.nanoTime() - start).toMillis();
    }

    public static void main(String[] args) throws Exception {
        int tasks = 2_000, poolSize = 100;
        Duration io = Duration.ofMillis(50);                    // each "request" waits 50 ms on I/O

        long platform = run(Executors.newFixedThreadPool(poolSize), tasks, io);
        long virtual = run(Executors.newVirtualThreadPerTaskExecutor(), tasks, io);

        long minimumPlatform = (long) Math.ceil(tasks / (double) poolSize) * io.toMillis();
        System.out.printf("%d blocking tasks of %d ms%n", tasks, io.toMillis());
        System.out.printf("pool of %d platform threads: at least %d ms by arithmetic (%d rounds); measured >= %d ms: %b%n",
                poolSize, minimumPlatform, tasks / poolSize, minimumPlatform, platform >= minimumPlatform);
        System.out.printf("one virtual thread per task: finished in under 500 ms: %b%n", virtual < 500);
        System.out.printf("Little's law: 2,000 req/s x 0.1 s = %d requests in flight%n", (int) (2_000 * 0.1));
    }
}
```

```text title="Output"
2000 blocking tasks of 50 ms
pool of 100 platform threads: at least 1000 ms by arithmetic (20 rounds); measured >= 1000 ms: true
one virtual thread per task: finished in under 500 ms: true
Little's law: 2,000 req/s x 0.1 s = 200 requests in flight
```

## What virtual threads do not fix

Virtual threads remove the **thread** limit, so the next limit appears:

| Limit | Why it matters now |
|---|---|
| **Connection pools** | 10,000 virtual threads still share, say, 20 database connections; they queue on the pool |
| **Downstream capacity** | you can now send far more concurrent calls to a dependency than it can handle; add concurrency limits (`@ConcurrencyLimit`, semaphores, bulkheads) |
| CPU-bound work | no gain: virtual threads help waiting, not computing |
| `ThreadLocal`-heavy code | millions of threads × large thread-locals = memory; prefer scoped values or small contexts |
| Pinning (native calls, older JDKs with `synchronized`) | the carrier thread is held; check with JFR's `jdk.VirtualThreadPinned` events |

Do not pool virtual threads: create one per task. Size **resource** limits explicitly instead of relying on thread pools as accidental limiters.

## Spring WebFlux and reactive programming

**WebFlux** is Spring's non-blocking web stack (Reactor Netty by default), built on Project Reactor's `Mono` (0 or 1 value) and `Flux` (0 to many). A few event-loop threads serve many connections, as long as **nothing blocks**.

```java
@RestController
class PriceController {
    private final WebClient catalog;

    PriceController(WebClient.Builder builder) { this.catalog = builder.baseUrl("https://catalog.internal").build(); }

    @GetMapping(value = "/prices/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    Flux<Price> stream(@RequestParam List<String> skus) {
        return Flux.fromIterable(skus)
                .flatMap(sku -> catalog.get().uri("/price/{sku}", sku).retrieve().bodyToMono(Price.class), 16)  // at most 16 concurrent
                .timeout(Duration.ofSeconds(2));
    }
}
```

Reactive strengths: **streaming** (server-sent events, WebSockets), built-in **backpressure**, composing many concurrent calls with operators, and very high connection counts. Costs: a different programming model, harder debugging and stack traces, and **everything** in the path must be non-blocking (R2DBC instead of JDBC, reactive clients); one blocking call on an event loop stalls many requests.

## Choosing

| Situation | Choice |
|---|---|
| typical CRUD and integration service with JDBC/JPA | **MVC + virtual threads** |
| team knows imperative Java, existing blocking libraries | **MVC + virtual threads** |
| streaming responses, SSE, WebSockets at scale | WebFlux |
| gateway or proxy with huge connection counts and little logic | WebFlux (Spring Cloud Gateway is reactive) |
| already reactive end to end, with backpressure needs | WebFlux |

Since virtual threads, the default for new Spring services is MVC with virtual threads; choose WebFlux for streaming and backpressure, not for raw concurrency alone.

## Engineering scenario

A team enabled virtual threads on an order service to survive traffic peaks. Throughput rose, then the database started failing: the service now opened up to its full 50-connection pool immediately at every peak, and slow queries piled up, while previously the 200-thread Tomcat pool had limited concurrency by accident. They added a concurrency limit on the heavy reporting endpoint, tuned the pool and query timeouts, and load-tested with the database in the loop.

## Common mistakes

- Expecting virtual threads to speed up CPU-bound code.
- Removing the accidental limit of a thread pool without adding a real one.
- Pooling virtual threads.
- Blocking calls inside WebFlux pipelines.
- Choosing WebFlux for a CRUD service only for "performance".

## Interview questions

??? question "What changes when you set spring.threads.virtual.enabled=true?"
    Request handling and Boot's task executors and schedulers use virtual threads, so blocking I/O no longer ties up scarce platform threads and concurrency is no longer capped by the thread pool. Connection pools and downstream capacity become the limits.

??? question "When would you still choose WebFlux?"
    For streaming (SSE, WebSockets), backpressure, gateways with very high connection counts, or a stack that is already reactive end to end. Not for ordinary JDBC-based CRUD services.

??? question "What is pinning?"
    A virtual thread that cannot unmount from its carrier thread while blocked, for example during native calls, or inside `synchronized` before JDK 24. It reduces the benefit; detect it with JFR events.

## Exercises

1. In `VirtualThreadsDemo`, change the blocking time to 200 ms and the pool to 50 threads. What is the minimum platform time?
2. A service handles 3,000 requests per second, each waiting 150 ms on a database with a 40-connection pool and 5 ms queries. Where is the bottleneck?

## Summary

Spring MVC uses a thread per request; with platform threads, concurrency is limited by the pool. `spring.threads.virtual.enabled=true` runs requests and Boot's executors on virtual threads (best on Java 24+), removing that limit, so connection pools and downstream capacity must be limited explicitly. WebFlux is non-blocking end to end and fits streaming, backpressure and gateways; for typical services, MVC with virtual threads is simpler.
