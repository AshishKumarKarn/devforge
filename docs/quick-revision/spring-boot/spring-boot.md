---
level: Senior
priority: critical
objectives:
  - Recall Spring Framework and Spring Boot mechanisms quickly
  - Avoid the classic traps in interview answers
related: [spring-boot/index.md, spring-boot/10-interview-questions.md]
refs: [boot-docs, framework-docs]
---
# Spring Boot in ten minutes

**Versions**: Spring Boot 4.2 on Spring Framework 7.1, Java 17 to 27, Jackson 3 by default.

## Container

- Definitions (scan, `@Bean`, auto-config) → `BeanFactoryPostProcessor` → create: constructor → injection → aware → BPP before → `@PostConstruct` → BPP **after (proxies)** → ready → `@PreDestroy`.
- Constructor injection; `@Primary`, `@Qualifier`, `List<T>` for all candidates, `ObjectProvider` for lazy/optional.
- Scopes: singleton (shared, keep stateless), prototype, request, session. Narrow into wide = scoped proxy or provider.
- Circular references rejected by default (since Boot 2.6).

## Proxies

- Boot default **CGLIB** (subclass); JDK proxies implement interfaces.
- **Self-invocation, private and final methods bypass** `@Transactional`, `@Async`, `@Cacheable`, `@Retryable`.
- Rollback on **unchecked** exceptions only, unless `rollbackFor`.

## Auto-configuration

`AutoConfiguration.imports` → `@AutoConfiguration` + conditions (`OnClass`, `OnMissingBean`, `OnProperty`, `OnWebApplication`). Your beans first, so they win. Debug with `--debug` / `conditions` endpoint. Prefer properties and customizers to replacing beans.

## Configuration

Precedence (high → low): **command line > system properties > environment variables > config files** (profile-specific > plain, external > packaged). Relaxed binding: `my-service.retry-max-attempts` ↔ `MYSERVICE_RETRYMAXATTEMPTS`. Validated `@ConfigurationProperties` records. Profiles for configuration, not code paths.

## Web

Filters → `DispatcherServlet` → handler mapping → interceptor → argument resolvers / message converters / `@Valid` → controller → converter. Errors: `@RestControllerAdvice` + RFC 9457 `ProblemDetail`. Framework 7 **API versioning**: `@GetMapping(version = "1.2+")`. Clients: `RestClient`, `@HttpExchange` interfaces, `WebClient` (reactive); always timeouts.

## Transactions

| | |
|---|---|
| REQUIRED | join or create |
| REQUIRES_NEW | suspend, independent, second connection |
| NESTED | savepoint |
| Caught inner runtime exception in shared tx | rollback-only → `UnexpectedRollbackException` |

Short transactions; no remote calls inside; events `AFTER_COMMIT` or outbox. `spring.jpa.open-in-view=false`. N+1: fetch join, `@EntityGraph`, projections.

## Concurrency

`spring.threads.virtual.enabled=true` (Java 24+ recommended: no `synchronized` pinning). Then the limits are **connection pools and downstream capacity**: add `@ConcurrencyLimit` / bulkheads. WebFlux for streaming, backpressure, gateways.

## Testing

Unit (no Spring) > slices (`@WebMvcTest` + `MockMvcTester`, `@DataJpaTest`) > `@SpringBootTest`. Testcontainers + `@ServiceConnection`. `@MockitoBean`. Context caching: avoid unique mock sets and `@DirtiesContext`.

## Production

Actuator: only `health` exposed by default; separate management port. Liveness = internal state; readiness = can serve. Micrometer metrics and tracing, trace ids in JSON logs, low-cardinality tags. Graceful shutdown on by default + pre-stop delay. `@Retryable` (default 3 retries, 1 s) and `@ConcurrencyLimit` with `@EnableResilientMethods`. Packaging: jar, extracted + AOT cache, buildpacks, native image.

## Rapid-fire questions

??? question "Self-call to a @Transactional method?"
    No transaction: the call bypasses the proxy.

??? question "Checked exception in @Transactional?"
    Commits by default.

??? question "Your DataSource bean and Boot's?"
    Yours wins: Boot's is `@ConditionalOnMissingBean`.

??? question "SERVER_PORT env var and --server.port=9090?"
    The command-line argument wins.

??? question "Virtual threads on: what breaks first?"
    The database connection pool or a downstream service, unless concurrency is limited.

Full course: [Spring Framework and Spring Boot](../../spring-boot/index.md).
