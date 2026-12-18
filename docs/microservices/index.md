---
level: Senior
priority: critical
summary: Building and running microservices in Java and Spring, finding boundaries from evidence, API contracts and versioning, HTTP calls with timeouts and deadlines, Resilience4j observed, events and idempotent consumers, sagas and the outbox in code, discovery and gateways, service-to-service security, tracing, contract testing and safe deployment.
objectives:
  - Decide where service boundaries go, using change history rather than diagrams
  - Make service calls that fail fast, retry safely and degrade gracefully
  - Keep data consistent across services with sagas, the outbox and idempotent consumers
  - Test, secure, observe and deploy services independently
related: [hld/10-microservices/index.md, hld/00-foundations/18-microservice-data-patterns/index.md, spring-boot/index.md]
refs: [fowler-microservices, spring-cloud, resilience4j, framework-rest-clients]
---
# Microservices

The [HLD course](../hld/10-microservices/index.md) explains *why* systems are split and which patterns exist. This course is the hands-on half: how a Java team builds, connects, tests and runs services, and the defaults that will surprise you if you do not know them.

How the examples were checked:

- **Real HTTP, real timings.** The timeout and deadline lesson starts a real HTTP server and client from the JDK and measures what happens.
- **Resilience4j 2.4.0 observed.** Circuit breaker, retry, bulkhead and time limiter blocks labelled *Observed* are copied from runs against the released jars, including the defaults.
- **Spring facts read from the shipped jars.** Defaults for Spring Boot 4.2.1 (HTTP clients, tracing, health probes, shutdown) come from its configuration metadata; Resilience4j's annotation order comes from its bytecode. Spring Cloud **2026.0.1** is the release train built on Boot 4.2.1.
- **Mechanisms are modelled in plain Java** where a model teaches more: change coupling, tolerant readers, load balancing, idempotent consumers, sagas, the outbox, JWT checks, trace propagation, contracts and shutdown timing. Each program runs on every build.

Versions in this course: **Java 25+**, **Spring Boot 4.2**, **Spring Framework 7.1**, **Spring Cloud 2026.0**, **Resilience4j 2.4**.

```mermaid
flowchart TD
    B["01 boundaries from evidence"] --> C["02 contracts and versioning"]
    C --> S["03 synchronous calls"]
    S --> R["04 resilience in code"]
    R --> E["05 events and messaging"]
    E --> SG["06 sagas and the outbox"]
    SG --> D["07 discovery, gateway, config"]
    D --> SEC["08 security between services"]
    SEC --> O["09 observability"]
    O --> T["10 testing"]
    T --> DEP["11 deployment and operations"]
    DEP --> I["12 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Calls between services keep timing out or cascading** | [Synchronous calls](03-synchronous-communication.md) → [Resilience in code](04-resilience-with-resilience4j.md) |
| **Data gets out of step between services** | [Events](05-events-and-messaging.md) → [Sagas and the outbox](06-sagas-and-the-outbox-in-code.md) |
| **Splitting a monolith** | [Boundaries](01-finding-service-boundaries.md) → [Contracts](02-api-contracts-and-versioning.md) → [Testing](10-testing-microservices.md) |
| **Interview next week** | [Resilience](04-resilience-with-resilience4j.md) → [Sagas](06-sagas-and-the-outbox-in-code.md) → [Interview questions](12-microservices-interview-questions.md) |
| **Day before** | [Microservices revision sheet](../quick-revision/microservices/microservices.md) |

## The example system

Every lesson uses the same small shop:

```mermaid
flowchart LR
    U["web and mobile clients"] --> G["gateway"]
    G --> O["orders"]
    O --> I["inventory"]
    O --> P["payments"]
    O -. "OrderPlaced event" .-> K["broker"]
    K -.-> SH["shipping"]
    K -.-> N["notifications"]
```

Orders calls inventory and payments synchronously because the customer waits for the answer; shipping and notifications react to events because nobody waits for them.

## Topic map

<!-- topic-map -->
