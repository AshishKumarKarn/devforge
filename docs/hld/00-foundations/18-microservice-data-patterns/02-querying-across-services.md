---
level: Senior
summary: API composition with parallel calls, timeouts and partial results, versus CQRS read models built from events, and how to choose.
objectives:
  - Implement API composition with parallel calls, deadlines and graceful partial results
  - Build query-side read models from events for cross-service queries
  - Choose between composition and read models by latency, freshness and complexity
prereqs: [hld/00-foundations/18-microservice-data-patterns/01-database-per-service.md]
related: [hld/09-distributed-transactions/cqrs-event-sourcing.md, hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md, hld/00-foundations/04-building-blocks/07-api-gateway-and-service-discovery.md]
refs: [ms-apicomp, cqrs, sre-cascading]
---
# Querying across services

With database per service, a query such as "show order 42 with its customer, payment status and delivery ETA" needs data from four services. There are two main approaches.

## 1. API composition

A **composer** (an API gateway, a BFF, or the service that owns the main entity) calls each service and combines the results.

```mermaid
sequenceDiagram
    participant C as Client
    participant B as Order details BFF
    participant O as Orders
    participant U as Customers
    participant P as Payments
    participant D as Delivery
    C->>B: GET /order-details/42
    par in parallel
        B->>O: order 42
        B->>U: customer 7
        B->>P: payment for order 42
        B->>D: ETA for order 42
    end
    B-->>C: combined view (ETA missing: timed out)
```

Rules that make it work:

1. Call independent services **in parallel**; total latency is the slowest call, not the sum.
2. Give the whole composition a **deadline**, and each call a timeout within it.
3. Decide per field whether it is **required** (fail the request) or **optional** (return without it, and say so).
4. Watch the **fan-out**: availability multiplies. Four required services at 99.9% each give at most 99.6%.

```java title="ApiCompositionDemo.java"
import java.util.*;
import java.util.concurrent.*;

public class ApiCompositionDemo {
    record Result(String field, String value, boolean required) {}

    static CompletableFuture<Result> call(String field, String value, long latencyMs, boolean required, ExecutorService pool) {
        return CompletableFuture.supplyAsync(() -> {
            try { Thread.sleep(latencyMs); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            return new Result(field, value, required);
        }, pool).completeOnTimeout(new Result(field, null, required), 300, TimeUnit.MILLISECONDS);  // per-call timeout
    }

    public static void main(String[] args) {
        try (ExecutorService pool = Executors.newVirtualThreadPerTaskExecutor()) {
            long start = System.nanoTime();
            List<CompletableFuture<Result>> calls = List.of(
                    call("order", "order 42: 2 items, 1,250 INR", 40, true, pool),
                    call("customer", "Asha, Pune", 60, true, pool),
                    call("payment", "captured", 90, true, pool),
                    call("delivery", "ETA 18 min", 2_000, false, pool));     // delivery service is slow today
            CompletableFuture.allOf(calls.toArray(CompletableFuture[]::new)).join();
            long elapsed = (System.nanoTime() - start) / 1_000_000;

            Map<String, Object> view = new LinkedHashMap<>();
            List<String> missing = new ArrayList<>();
            for (CompletableFuture<Result> f : calls) {
                Result r = f.join();
                if (r.value() == null && r.required()) throw new IllegalStateException(r.field() + " unavailable");
                if (r.value() == null) missing.add(r.field()); else view.put(r.field(), r.value());
            }
            view.put("partial", missing);
            view.forEach((k, v) -> System.out.println(k + ": " + v));
            System.out.println("answered without waiting for the 2 s call: " + (elapsed < 1_000));
        }
    }
}
```

```text title="Output"
order: order 42: 2 items, 1,250 INR
customer: Asha, Pune
payment: captured
partial: [delivery]
answered without waiting for the 2 s call: true
```

The slow delivery service costs the user 300 ms, not 2 seconds, and the response says which part is missing so the UI can show "ETA unavailable".

## 2. Read models built from events (CQRS)

For queries that are frequent, need joins, filtering or sorting across services ("all orders of customers in Pune with failed payments"), composition becomes slow or impossible. Instead, a **query service** subscribes to the events of all the services involved and maintains a **denormalised view** in a store chosen for the query (a document store, a search index, a relational table).

```mermaid
flowchart LR
    O["Orders"] -->|"OrderPlaced"| K[["event log"]]
    U["Customers"] -->|"CustomerMoved"| K
    P["Payments"] -->|"PaymentFailed"| K
    K --> Q["order-search service"]
    Q --> V[("view: one document per order with customer city and payment status")]
    C["support UI"] --> Q
```

- Fast, simple reads, independent of the source services' availability.
- **Eventually consistent**: the view lags the sources; show freshness where it matters, and read from the owning service when the user needs their own latest write.
- The view is derived: rebuild it by replaying events when its shape changes.
- More moving parts: event schemas, consumers, a second store.

## Choosing

| | API composition | Event-built read model |
|---|---|---|
| Freshness | current | seconds behind |
| Latency | slowest dependency | one local query |
| Availability | depends on all called services | independent |
| Queries | lookups by key | joins, filters, search, sorting |
| Effort | low | higher |
| Use for | detail pages, low fan-out | search, lists, dashboards, high traffic |

## Engineering scenario

A support tool searched orders by customer name, city and payment status by calling three services for every candidate order: 3 to 8 seconds per search, and outages in any service broke the tool. A read model in Elasticsearch, built from the three services' events, answered the same searches in under 200 ms. The detail page kept API composition, so agents always saw current payment status before acting.

## Common mistakes

- Sequential calls in a composer.
- No deadline, so one slow service sets the response time.
- Treating every field as required.
- Composing large lists by calling a service once per row (N+1 across the network).

## Interview questions

??? question "How do you implement a query that needs data from several services?"
    For lookups by key with modest fan-out, compose: parallel calls with a deadline and partial results for optional fields. For searches and joins across services, build a read model from the services' events in a store suited to the query. **Follow-up:** "What is the cost of the read model?" Eventual consistency and extra infrastructure.

??? question "How does fan-out affect availability?"
    If a request needs N services, each with availability a, the request's availability is at most a^N; make non-essential calls optional, cache, and keep fan-out small.

## Exercises

1. Add a cached fallback to `ApiCompositionDemo`: if delivery times out, return the last known ETA with its age.
2. Design the read model for "orders with failed payments in the last 24 hours, by city".

## Summary

Cross-service queries use API composition (parallel calls, deadlines, partial results) for key lookups, or event-built read models for joins, search and high traffic. Composition is fresh but fragile; read models are fast and independent but eventually consistent.
