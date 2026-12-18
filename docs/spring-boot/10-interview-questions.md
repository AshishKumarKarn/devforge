---
level: Senior
priority: critical
summary: A Spring and Spring Boot interview question bank across the container, proxies, auto-configuration, configuration, MVC, transactions, concurrency, testing and production, with model answers and a 30-minute deep-dive mock.
objectives:
  - Answer the most common Spring interview questions precisely
  - Explain the mechanism behind each answer, not just the annotation
  - Practise a timed Spring deep-dive round
related: [quick-revision/spring-boot/spring-boot.md, spring-boot/02-aop-and-proxies.md, spring-boot/06-transactions-and-data-access.md]
refs: [boot-docs, framework-docs]
---
# Spring interview questions

Answer each aloud before opening it. Strong answers name the **mechanism** (a proxy, a condition, a property source), not only the annotation.

## Container and beans

??? question "What is the difference between @Component, @Service, @Repository and @Bean?"
    The first three are stereotype annotations for component scanning on your own classes (`@Repository` also enables persistence exception translation). `@Bean` declares a bean from a factory method in a `@Configuration` class, typically for third-party classes or conditional construction.

??? question "Are Spring singleton beans thread-safe?"
    No: singleton means one instance per container, shared by all threads. They are safe only if stateless or properly synchronised. Keep request data in parameters, not fields.

??? question "What does @Configuration(proxyBeanMethods = false) change?"
    By default, `@Configuration` classes are CGLIB-proxied so calling one `@Bean` method from another returns the container's singleton. With `false` they are not proxied (faster startup, used by Boot's auto-configuration), and inter-bean method calls create new objects, so inject dependencies as method parameters instead.

??? question "How are circular dependencies handled?"
    Constructor cycles cannot be resolved. Since Boot 2.6, circular references are prohibited by default even with field injection. Redesign: extract a third bean, use events, or merge responsibilities.

## Proxies

??? question "Why does @Transactional (or @Async, @Cacheable) not work on a self-call?"
    They are applied by a proxy; a call through `this` reaches the target directly. Move the method to another bean, annotate the caller, or use `TransactionTemplate`.

??? question "Does @Transactional work on private methods?"
    No. Proxies intercept only calls that pass through them; private methods are never intercepted, and CGLIB cannot override final methods.

??? question "What is the order of @Retryable and @Transactional on the same method?"
    It depends on advisor order. Usually you want retry outside the transaction so each attempt gets a fresh transaction; set the order explicitly and test it.

## Boot

??? question "How does auto-configuration decide what to create?"
    Candidates come from `AutoConfiguration.imports`; each is guarded by conditions on classes, beans, properties and application type. User beans are registered first, so `@ConditionalOnMissingBean` lets them override defaults. Inspect with `--debug` or the `conditions` endpoint.

??? question "Which property value wins?"
    Command-line arguments over Java system properties over environment variables over config files; profile-specific files over plain; external files over packaged ones; test properties above all in tests.

??? question "What is a starter?"
    A dependency descriptor that brings a set of libraries and their auto-configuration, with versions managed by Boot.

## Web

??? question "Filter versus HandlerInterceptor versus aspect?"
    A filter is servlet-level and sees every request before Spring MVC. An interceptor runs around a resolved controller method. An aspect wraps bean method calls anywhere, not only web requests.

??? question "How do you handle errors consistently?"
    A `@RestControllerAdvice` mapping exceptions to RFC 9457 `ProblemDetail` responses, with validation errors listed per field and no internal details leaked.

??? question "RestTemplate, RestClient or WebClient?"
    `RestClient` (or declarative HTTP service interfaces) for synchronous calls in MVC apps, `WebClient` for reactive apps; `RestTemplate` only in existing code. Always with timeouts.

## Data and transactions

??? question "REQUIRED versus REQUIRES_NEW versus NESTED?"
    REQUIRED joins or creates; REQUIRES_NEW suspends and runs independently on another connection; NESTED uses a savepoint within the current transaction.

??? question "Why did I get UnexpectedRollbackException?"
    An inner method in the same transaction threw a runtime exception, marking it rollback-only; the outer method caught it and tried to commit.

??? question "What is the N+1 problem and how do you fix it in Spring Data JPA?"
    One query for parents and one per parent for a lazy association. Fix with fetch joins, `@EntityGraph`, batch fetching or DTO projections; detect by counting SQL statements in tests; disable open-in-view so it surfaces.

## Concurrency, testing, production

??? question "Virtual threads or WebFlux for a new service?"
    MVC with virtual threads for typical blocking-I/O services; WebFlux for streaming, backpressure and gateways. With virtual threads, limit connection pools and downstream concurrency explicitly.

??? question "@WebMvcTest or @SpringBootTest?"
    `@WebMvcTest` for the web layer with mocked services; `@SpringBootTest` for full wiring and critical flows, ideally with Testcontainers and `@ServiceConnection`.

??? question "What goes in liveness versus readiness?"
    Liveness: internal state only. Readiness: startup and essential dependencies. Never the shared database in liveness.

??? question "How do you shut down without dropping requests on Kubernetes?"
    Graceful shutdown with a timeout, readiness turning false, a pre-stop delay, and a grace period longer than the shutdown timeout.

## Mock: Spring deep-dive round (30 minutes)

**Prompt**: "Here is a service method. A customer was charged but has no order. What happened, and how do you fix it?"

```java
@Service
public class CheckoutService {
    private final PaymentClient payments;
    private final OrderRepository orders;
    private final KafkaTemplate<String, OrderPlaced> kafka;

    public CheckoutService(PaymentClient payments, OrderRepository orders, KafkaTemplate<String, OrderPlaced> kafka) {
        this.payments = payments; this.orders = orders; this.kafka = kafka;
    }

    public void checkout(Cart cart) throws PaymentException {
        this.placeOrder(cart);
    }

    @Transactional
    public void placeOrder(Cart cart) throws PaymentException {
        payments.charge(cart.customerId(), cart.total());          // remote call
        Order order = orders.save(Order.from(cart));
        kafka.send("orders", new OrderPlaced(order.getId()));
        if (cart.hasRestrictedItems()) throw new PaymentException("age check failed");
    }
}
```

| Minutes | A strong candidate finds |
|---|---|
| 0–8 | `checkout` calls `placeOrder` on `this`: **self-invocation**, so there is **no transaction** at all |
| 8–14 | even with a transaction, `PaymentException` is **checked**: it would commit, not roll back |
| 14–20 | the **payment call happens before** the order is saved and inside the would-be transaction: a failure after charging leaves money taken and no order; the remote call would also hold a connection |
| 20–25 | the Kafka message is sent **before commit**: consumers may see an order that does not exist |
| 25–30 | redesign: validate (age check) first; create order `PENDING` in a short transaction; charge with an idempotency key outside the transaction; confirm in a second transaction; publish through an outbox; compensating refund if confirmation fails |

??? question "Follow-up: How would you test that this cannot happen again?"
    A `@SpringBootTest` with Testcontainers that injects a failure after the payment (for example, a database constraint) and asserts no charge without an order, or a refund issued; a test that the event is not published when the transaction rolls back; and an ArchUnit-style rule or review check against self-invocation of transactional methods.

## Summary

Spring interview answers are strongest when they explain the mechanism: the container lifecycle and post-processors, proxies and their limits, conditions in auto-configuration, property-source order, transaction propagation and rollback rules, and where threads and connections run out. The deep-dive mock combines the classic traps: self-invocation, checked-exception commits, remote calls and messages inside transactions.
