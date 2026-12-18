---
level: Senior
priority: critical
summary: Calling other services over HTTP from Spring, RestClient and HTTP service interfaces, Spring Boot 4.2's client selection and the missing default timeouts, a real HTTP experiment with timeouts and deadline propagation, retry budgets and amplification, idempotency keys, and when to choose gRPC.
objectives:
  - Configure connect and read timeouts and explain the defaults
  - Propagate a deadline so downstream services stop wasted work
  - Retry only safe calls, with backoff, jitter and a budget
related: [hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md, hld/00-foundations/15-resilience-patterns/04-idempotency.md, spring-boot/05-spring-mvc-and-rest.md]
refs: [framework-rest-clients, boot-rest-client, aws-jitter, idem-header, grpc]
---
# Synchronous calls between services

## Every call is a bet on another process

A method call in a monolith either returns or throws. A call to another service can also **hang**, **succeed after you gave up**, or **succeed twice**. Design each call for those outcomes: a timeout, a decision on retrying, and a plan for the unknown result.

## The clients

In Spring Boot 4.2 applications, outbound HTTP goes through `RestClient` or a declarative HTTP service interface that Spring implements on top of it:

```java
@HttpExchange("/api/inventory")
interface InventoryClient {
    @GetExchange("/stock/{sku}")
    Stock stock(@PathVariable String sku);
}
```

```properties
spring.http.serviceclient.inventory.base-url=http://inventory
spring.http.serviceclient.inventory.connect-timeout=500ms
spring.http.serviceclient.inventory.read-timeout=2s
```

Registration with `@ImportHttpServices` and the client comparison are in [Spring MVC and REST](../spring-boot/05-spring-mvc-and-rest.md#calling-other-services).

## Defaults you must override

Two facts from the Spring Boot 4.2.1 jars:

- Boot picks the underlying HTTP library by what is on the classpath, in this order: **Apache HttpClient 5, Jetty, Reactor Netty, the JDK's `HttpClient`**, then a simple `HttpURLConnection` fallback. With no extra dependency you get the JDK client.
- `spring.http.clients.connect-timeout` and `spring.http.clients.read-timeout` have **no default**: the library's own applies. For the JDK client Spring's request factory sets **no read timeout**, and a JDK `HttpRequest` without `.timeout(...)` waits indefinitely.

So a service that "just uses RestClient" may wait forever for a stuck dependency, holding a thread (or a virtual thread and a connection) the whole time. Set both timeouts globally and tighten them per client:

```properties
spring.http.clients.connect-timeout=1s
spring.http.clients.read-timeout=5s
```

## Timeouts and deadlines, measured

This program starts a real HTTP server whose endpoint takes 400 ms, and calls it three ways with the JDK client:

```java title="DeadlineDemo.java"
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

public class DeadlineDemo {
    static final AtomicInteger finished = new AtomicInteger();
    static final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofMillis(200)).build();

    public static void main(String[] args) throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        // inventory: takes 400 ms, but first checks the caller's remaining budget
        server.createContext("/inventory", ex -> {
            String h = ex.getRequestHeaders().getFirst("X-Deadline-Remaining-Ms");
            int status;
            if (h != null && Long.parseLong(h) < 400) {
                status = 504;                    // cannot finish in time: fail fast, do no work
            } else {
                sleep(400);
                finished.incrementAndGet();
                status = 200;
            }
            ex.sendResponseHeaders(status, -1);
            ex.close();
        });
        server.start();
        String base = "http://127.0.0.1:" + server.getAddress().getPort();

        // 1. No timeout: the caller waits as long as the server takes
        long t = System.nanoTime();
        int s = client.send(HttpRequest.newBuilder(URI.create(base + "/inventory")).build(),
                HttpResponse.BodyHandlers.discarding()).statusCode();
        System.out.println("no timeout:       status " + s + ", waited >= 400 ms: " + (ms(t) >= 400));

        // 2. A per-request timeout: the caller gives up, the server still does the work
        t = System.nanoTime();
        try {
            client.send(HttpRequest.newBuilder(URI.create(base + "/inventory"))
                    .timeout(Duration.ofMillis(150)).build(), HttpResponse.BodyHandlers.discarding());
        } catch (HttpTimeoutException e) {
            System.out.println("150 ms timeout:   " + e.getClass().getSimpleName() + ", gave up before 400 ms: " + (ms(t) < 400));
        }
        sleep(350);
        System.out.println("                  server finished the abandoned work anyway: " + (finished.get() == 2));

        // 3. Deadline propagation: the caller sends what is left of its budget
        long budget = 300, spentUpstream = 100;
        t = System.nanoTime();
        s = client.send(HttpRequest.newBuilder(URI.create(base + "/inventory"))
                .header("X-Deadline-Remaining-Ms", String.valueOf(budget - spentUpstream))
                .timeout(Duration.ofMillis(budget - spentUpstream)).build(),
                HttpResponse.BodyHandlers.discarding()).statusCode();
        System.out.println("200 ms remaining: status " + s + ", answered in < 150 ms: " + (ms(t) < 150));
        server.stop(0);
    }

    static long ms(long start) { return (System.nanoTime() - start) / 1_000_000; }
    static void sleep(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }
}
```

```text title="Output"
no timeout:       status 200, waited >= 400 ms: true
150 ms timeout:   HttpTimeoutException, gave up before 400 ms: true
                  server finished the abandoned work anyway: true
200 ms remaining: status 504, answered in < 150 ms: true
```

Three lessons:

1. **Without a timeout, the caller's latency is the slowest dependency's latency.**
2. **A timeout frees the caller but not the server.** The abandoned request still did 400 ms of work; under load that is pure waste, and retries multiply it.
3. **Propagating the deadline lets the callee refuse work it cannot finish in time.** The inventory service answered 504 immediately because only 200 ms of the caller's budget remained.

### Choosing timeout values

- Start from the **caller's budget**: if the user-facing request has 1 s, a step that calls two services in sequence cannot give each 1 s.
- Set the read timeout a little above the dependency's **p99.9** latency under normal load, not its average.
- Pass the remaining budget downstream (a header such as the one above; gRPC does this natively with deadlines), and subtract time already spent at each hop.

```mermaid
flowchart LR
    G["gateway, budget 1000 ms"] -->|"900 ms left"| O["orders"]
    O -->|"after 150 ms, 750 ms left"| I["inventory"]
    O -->|"after 300 ms, 600 ms left"| P["payments"]
```

## Retries: safe, spaced and budgeted

Retry only when all three hold:

| Condition | Why |
|---|---|
| the failure is likely transient (connect error, 503, 429 with `Retry-After`, timeout on an idempotent call) | a 400 or a 404 will fail again |
| the operation is idempotent, or made so with an idempotency key | a POST that timed out may have succeeded |
| there is budget left | a retry after the caller gave up is wasted work |

Space attempts with **exponential backoff and full jitter**, and cap retries across the service with a **retry budget** (for example, retries may add at most 10 percent to traffic). Without the cap, retries multiply through layers: three layers that each try three times turn one user request into 27 calls on the bottom service during an outage ([retry storms](../hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md#retry-storms-and-how-to-prevent-them)). **Retry at one layer**, normally the one closest to the user that knows the deadline.

## Idempotency keys for unsafe operations

A timed-out `POST /payments` leaves the caller not knowing whether the card was charged. Make the operation retryable by sending a client-generated key, and have the server store the first result per key:

```java
class PaymentsCaller {
    PaymentResult charge(RestClient payments, ChargeRequest request) {
        String key = request.orderId() + ":charge";       // stable across retries of the same intent
        return payments.post().uri("/payments")
                .header("Idempotency-Key", key)
                .body(request)
                .retrieve()
                .body(PaymentResult.class);
    }
}
```

The server's side (store key and response atomically, return the stored response on a repeat, reject a repeat with a different body) is in [idempotency](../hld/00-foundations/15-resilience-patterns/04-idempotency.md#idempotency-keys).

## REST or gRPC between services

| | REST with JSON | gRPC with Protobuf |
|---|---|---|
| contract | OpenAPI, optional | `.proto`, required and generated |
| payload | text, larger, easy to inspect | binary, smaller, faster to parse |
| deadlines and cancellation | by convention | built in and propagated |
| streaming | SSE or WebSocket alongside | four call styles built in |
| browsers and public APIs | native | needs a proxy (gRPC-Web) |
| load balancing | per request on HTTP/1.1 | long-lived HTTP/2 connections need request-level (L7) balancing |

A common split: REST at the edge, gRPC for high-volume internal calls.

## Engineering scenario

The checkout p99 jumps from 300 ms to 30 s whenever the recommendations service is slow, although checkout only shows recommendations as a side panel. Cause: a `RestClient` built without timeouts on the JDK client, so every request thread waited on recommendations. Fix: a 300 ms read timeout for that client, recommendations fetched in parallel with a fallback to an empty list, and the remaining deadline forwarded so recommendations stops computing for callers that have left.

## Common mistakes

- Trusting library defaults for timeouts.
- The same timeout at every layer, so outer layers give up before inner ones finish.
- Retrying POSTs without idempotency keys.
- Retrying at every layer.
- Calling services in sequence when the calls are independent.

## Interview questions

??? question "How do you choose a timeout for a downstream call?"
    From the caller's end-to-end budget and the dependency's high percentile latency: a little above its p99.9 under normal load, and never more than the remaining budget. Deadlines should shrink as the request moves down the call chain.

??? question "What is deadline propagation and why does it matter?"
    Sending the remaining time budget with each call so the callee can refuse or abandon work that cannot finish before the caller gives up. Without it, services keep doing work for requests whose callers have already timed out, which makes overload worse.

??? question "When is it safe to retry a failed HTTP call?"
    When the failure is likely transient, the operation is idempotent (naturally or via an idempotency key), the deadline allows it, and a retry budget limits the extra load. Use backoff with jitter and retry at one layer only.

## Exercises

1. Change `DeadlineDemo` so the caller retries the 150 ms-timeout call twice. How much server work does one user request cause?
2. Draw the deadlines for a gateway with a 2 s budget calling orders, which calls inventory and payments in parallel and then shipping.

## Summary

Set connect and read timeouts explicitly: Spring Boot 4.2 has no defaults for them and the JDK client waits indefinitely. Timeouts protect the caller, not the callee, so propagate deadlines. Retry only transient failures of idempotent operations, with backoff, jitter, a budget and at one layer. Use idempotency keys for unsafe operations.
