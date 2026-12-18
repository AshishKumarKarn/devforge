---
level: Senior
priority: critical
summary: Testing Spring Boot applications at the right level, plain unit tests, test slices such as WebMvcTest and DataJpaTest, full SpringBootTest, Testcontainers with ServiceConnection, MockitoBean, and keeping suites fast through context caching.
objectives:
  - Choose between unit tests, slices and full integration tests
  - Test web, data and integration layers with real dependencies where it matters
  - Keep a Spring test suite fast and reliable
related: [spring-boot/05-spring-mvc-and-rest.md, spring-boot/06-transactions-and-data-access.md, spring-boot/03-auto-configuration.md]
refs: [boot-testing, boot-testcontainers, framework-testing]
---
# Testing Spring Boot applications

## The levels

| Level | Starts | Use for | Speed |
|---|---|---|---|
| **Unit test** | no Spring; `new MyService(fakes)` | business logic | milliseconds |
| **Slice test** | part of the context (`@WebMvcTest`, `@DataJpaTest`, `@JsonTest`, ...) | one layer with its Spring configuration | about a second |
| **`@SpringBootTest`** | the whole application context | wiring, configuration, end-to-end flows | seconds |
| With **Testcontainers** | real PostgreSQL, Kafka, Redis in Docker | anything that touches infrastructure | seconds (shared containers) |

Constructor injection makes most business logic testable **without Spring**: that should be the majority of tests.

## Web layer: @WebMvcTest

Loads controllers, advice, filters, converters and validation, but not services or repositories; mock those.

```java
@WebMvcTest(OrderController.class)
class OrderControllerTest {
    @Autowired MockMvcTester mvc;
    @MockitoBean OrderService orders;

    @Test
    void returnsProblemDetailForUnknownOrder() {
        when(orders.find(42)).thenThrow(new OrderNotFoundException(42));

        assertThat(mvc.get().uri("/api/orders/{id}", 42))
                .hasStatus(HttpStatus.NOT_FOUND)
                .bodyJson().extractingPath("$.orderId").isEqualTo(42);
    }

    @Test
    void rejectsInvalidBody() {
        assertThat(mvc.post().uri("/api/orders").contentType(MediaType.APPLICATION_JSON)
                .header("Idempotency-Key", "k1").content("{\"customerId\":\"\",\"lines\":[]}"))
                .hasStatus(HttpStatus.BAD_REQUEST);
    }
}
```

`MockMvcTester` wraps MockMvc with AssertJ assertions; the classic `MockMvc`, `RestTestClient` and `WebTestClient` can also drive MockMvc. `@MockitoBean` (and `@MockitoSpyBean`) from Spring Framework replace a bean in the context with a Mockito mock or spy.

## Data layer: @DataJpaTest with a real database

`@DataJpaTest` loads JPA, repositories and a transaction per test (rolled back afterwards). Test against the **same database engine** as production: H2 accepts SQL that PostgreSQL rejects and vice versa.

```java
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers
class OrderRepositoryTest {
    @Container @ServiceConnection
    static PostgreSQLContainer postgres = new PostgreSQLContainer("postgres:17");

    @Autowired OrderRepository orders;

    @Test
    void findsOrdersWithLinesInOneQuery() {
        /* save fixtures, then assert results and the number of SQL statements */
    }
}
```

`@ServiceConnection` tells Boot to derive the connection details (URL, user, password) from the container, so no `@DynamicPropertySource` boilerplate is needed. It works for databases, Kafka, Redis, RabbitMQ and others.

## Full application: @SpringBootTest

```java
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Testcontainers
class CheckoutFlowTest {
    @Container @ServiceConnection static PostgreSQLContainer postgres = new PostgreSQLContainer("postgres:17");
    @Container @ServiceConnection static KafkaContainer kafka = new KafkaContainer("apache/kafka:4.1.0");

    @Test
    void placingAnOrderPublishesOrderPlaced() {
        /* call the API on the random port, then poll the topic with a timeout */
    }
}
```

`RANDOM_PORT` starts the real embedded server; the default `MOCK` environment uses MockMvc without a server. Keep these tests for critical flows and wiring; they are slower and harder to diagnose.

## Keeping the suite fast

Spring's test framework **caches application contexts** between test classes with the same configuration, so a context is built once and reused. Things that create a new context (and slow the suite):

- different `@MockitoBean` sets, properties, profiles or `@Import`s per class;
- `@DirtiesContext`, which throws the context away.

Practices: a small number of shared base configurations, mocks only where needed, containers declared once and reused (static fields, or Testcontainers' reuse), and parallel test execution for unit tests.

## Testing auto-configuration and configuration

`ApplicationContextRunner` starts tiny contexts quickly, ideal for testing conditions and `@ConfigurationProperties` validation:

```java
class AuditAutoConfigurationTest {
    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withConfiguration(AutoConfigurations.of(AuditAutoConfiguration.class));

    @Test
    void backsOffWhenUserDefinesClient() {
        runner.withBean(AuditClient.class, () -> new AuditClient(URI.create("http://custom"), Duration.ofSeconds(1)))
              .run(ctx -> assertThat(ctx).hasSingleBean(AuditClient.class));
    }

    @Test
    void disabledByProperty() {
        runner.withPropertyValues("audit.enabled=false")
              .run(ctx -> assertThat(ctx).doesNotHaveBean(AuditClient.class));
    }
}
```

## Engineering scenario

A team's 900 integration tests took 24 minutes. A profile of the build showed 61 distinct application contexts: almost every test class declared its own `@MockBean` combination, and 40 classes used `@DirtiesContext` "to be safe". They moved logic tests to plain unit tests, standardised three base test configurations, replaced H2 with one shared PostgreSQL container, and removed `@DirtiesContext` where tests cleaned up their own data. The suite ran in 7 minutes and caught two SQL incompatibilities that H2 had hidden.

## Common mistakes

- `@SpringBootTest` for everything, including pure logic.
- H2 in tests and PostgreSQL in production.
- A unique mock set per test class, defeating context caching.
- `@DirtiesContext` as a default.
- Asserting on log output or timing instead of behaviour.

## Interview questions

??? question "What is the difference between @WebMvcTest and @SpringBootTest?"
    `@WebMvcTest` loads only the web layer (controllers, advice, converters, validation) with MockMvc and requires mocking services; `@SpringBootTest` loads the full application context, optionally with a real server.

??? question "How do you test against a real database?"
    Testcontainers with `@ServiceConnection` (and `replace = NONE` for `@DataJpaTest`), using the same engine and version as production, with migrations applied.

??? question "Why is my Spring test suite slow?"
    Usually too many distinct application contexts (different mocks, properties or profiles per class, `@DirtiesContext`), too many full-context tests, and containers started per class. Align configurations to benefit from context caching and push logic into unit tests.

## Exercises

1. Write a `@WebMvcTest` for the versioned `AccountController` from [MVC and REST](05-spring-mvc-and-rest.md) that sends `X-Version: 1.2`.
2. List the test classes in a project you know and count the distinct contexts they need. Which could share one?

## Summary

Test most logic without Spring; use slices for one layer and `@SpringBootTest` for wiring and critical flows. Use Testcontainers with `@ServiceConnection` to test against real infrastructure, `@MockitoBean` for replacements, `MockMvcTester` for readable web assertions, and `ApplicationContextRunner` for configuration. Keep the suite fast by sharing contexts and containers.
