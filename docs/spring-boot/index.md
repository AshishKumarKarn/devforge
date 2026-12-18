---
level: Senior
priority: critical
summary: Spring Framework 7 and Spring Boot 4 from the inside, the container, proxies, auto-configuration, configuration, MVC and REST, transactions, virtual threads and WebFlux, testing and production readiness, with plain-Java models of each mechanism.
objectives:
  - Understand how Spring works internally, not only which annotations to use
  - Follow a route through the course that matches your goal
related: [core-java/03-oop/index.md, hld/10-microservices/index.md, lld/01-foundations/03-design-patterns-essentials.md]
refs: [boot-docs, framework-docs, boot-system-req]
---
# Spring Framework and Spring Boot

Most Java backend interviews include Spring, and the questions that separate candidates are about **how it works**: why `@Transactional` does nothing on a self-call, how Boot decides which beans to create, which property wins when the same key is set in three places, and what changes when you turn on virtual threads.

This course covers **Spring Boot 4.2** on **Spring Framework 7.1** (Java 17 to 27). Each mechanism lesson includes a small **plain-Java model** of what Spring does internally (a mini container, a transactional proxy, an auto-configuration report), so you can run it and see the idea without a Spring project; the real Spring code is shown alongside.

```mermaid
flowchart LR
    C["01 container and beans"] --> A["02 AOP and proxies"]
    A --> AC["03 auto-configuration"]
    AC --> CF["04 configuration and profiles"]
    CF --> M["05 MVC and REST"]
    M --> T["06 transactions and data"]
    T --> V["07 virtual threads and WebFlux"]
    V --> TE["08 testing"]
    TE --> P["09 production readiness"]
    P --> Q["10 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Interview soon** | [Interview questions](10-interview-questions.md) → [AOP and proxies](02-aop-and-proxies.md) → [Transactions](06-transactions-and-data-access.md) → [Auto-configuration](03-auto-configuration.md) |
| **Use Spring daily, want depth** | lessons 01 to 04 in order, then 06 |
| **Building a new service** | [MVC and REST](05-spring-mvc-and-rest.md) → [Testing](08-testing.md) → [Production readiness](09-production-readiness.md) |
| **Day before the interview** | [Spring Boot revision sheet](../quick-revision/spring-boot/spring-boot.md) |

Spring Security and Hibernate/JPA internals are planned as separate courses; this course covers the parts of them every Spring developer needs.

## Topic map

<!-- topic-map -->
