---
level: Senior
summary: Owning the schema and testing persistence code, why ddl-auto update is unsafe in production, Flyway and Liquibase migrations with expand and contract, schema validation, testing with Testcontainers against the real database, @DataJpaTest slices, asserting SQL statement counts, and the persistence-context traps that make tests lie.
objectives:
  - Manage schema changes with versioned migrations
  - Test repositories against the production database engine
  - Write tests that catch N+1 queries and flush-time errors
related: [databases/10-scaling-and-operations.md, spring-boot/08-testing.md, hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md]
refs: [flyway-docs, boot-testcontainers, boot-testing]
---
# Migrations and testing

## The schema is code, owned by migrations

`hibernate.hbm2ddl.auto` / `spring.jpa.hibernate.ddl-auto` values:

| Value | Does | Use |
|---|---|---|
| `create`, `create-drop` | drop and recreate | tests with embedded databases only |
| `update` | adds missing tables and columns; never drops, renames or migrates data | **never in production**: unreviewed DDL, no history, can lock big tables |
| `validate` | fails startup if mappings and schema disagree | production, as a safety check |
| `none` | nothing | production with migrations |

Use **Flyway** (versioned SQL files `V7__add_order_status.sql`) or **Liquibase** (changelogs in SQL, XML or YAML, with rollbacks). Spring Boot runs them at startup when on the classpath (Boot 4.2.1 manages Flyway 12.11 and Liquibase 5.0); larger teams often run migrations as a separate deployment step so application instances never race to migrate.

Migrations follow the zero-downtime rules from [scaling and operations](../databases/10-scaling-and-operations.md#zero-downtime-schema-changes): expand, deploy, backfill, switch, contract; online index builds; lock timeouts. In JPA terms: add the new column as nullable and map it, write both, backfill, switch reads, then remove the old mapping **before** dropping the column.

## Test against the real database

H2 is convenient but is not PostgreSQL or MySQL: different SQL dialect, locking, isolation, JSON, sequences and error codes. Tests pass on H2 and fail in production. Use **Testcontainers** with the production engine and version:

```java
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Testcontainers
class OrderRepositoryTest {
    @Container @ServiceConnection
    static PostgreSQLContainer db = new PostgreSQLContainer("postgres:19");   // Testcontainers 2: org.testcontainers.postgresql

    @Autowired OrderRepository orders;
    @Autowired TestEntityManager tem;

    @Test void findsOrdersWithLinesInOneQuery() { /* see below */ }
}
```

`@ServiceConnection` wires the container's URL into the datasource. Reuse one container per test suite (a static container or Testcontainers' reusable mode) to keep the suite fast.

## Tests that lie, and how to stop them

`@DataJpaTest` (and `@Transactional` tests) run each test in a transaction rolled back at the end. Inside one transaction:

- **Nothing is flushed** unless something triggers it, so constraint violations and mapping errors never reach the database. Call `tem.flush()` (or `saveAndFlush`) in tests that write.
- **Reads hit the persistence context**, not the database: you persist an order, find it again, and get the same Java object back without testing the mapping at all. Call `tem.clear()` after flushing, then read.
- **Lazy loading always works**, hiding `LazyInitializationException` that production (with open-in-view off) would throw. Test service methods outside a test transaction for those paths.

```java
@Test void roundTripsThroughTheDatabase() {
    Order saved = orders.save(new Order(customerId, List.of(line("pen", 2), line("ink", 1))));
    tem.flush();                       // force INSERTs: constraints and mappings are exercised
    tem.clear();                       // forget managed objects: the next read hits the database
    Order loaded = orders.findWithLines(saved.getId()).orElseThrow();
    assertThat(loaded.getLines()).hasSize(2);
}
```

## Assert statement counts

N+1 regressions are invisible to functional tests. Count statements:

```java
// a StatementInspector (as used for this course's experiments) or datasource-proxy's QueryCountHolder
SqlCounter.reset();
service.listOrderSummaries(customerId);
assertThat(SqlCounter.selects()).isEqualTo(1);
```

Put such assertions on the endpoints that matter; they catch an innocent-looking `getCustomer().getName()` added to a DTO mapper.

## Common mistakes

- `ddl-auto=update` in production.
- Editing a migration that already ran (checksums fail; write a new one).
- H2 tests for PostgreSQL or MySQL behaviour.
- Tests that never flush or clear.
- No test that catches N+1 or lazy loading outside transactions.

## Interview questions

??? question "Why not use ddl-auto=update in production?"
    It applies unreviewed, unversioned DDL at startup, cannot rename or migrate data, may lock large tables, and leaves no history for other environments. Use versioned migrations and validate.

??? question "Why test with Testcontainers instead of H2?"
    The production database differs in SQL dialect, locking, isolation, types and errors; only the same engine and version gives trustworthy results.

??? question "Why can a @DataJpaTest pass while production fails?"
    The test transaction may never flush, reads come from the persistence context instead of the database, and lazy loading works inside the test transaction. Flush and clear explicitly, and test transaction boundaries separately.

## Exercises

1. Write migrations to split `customer_name` into `first_name` and `last_name` with zero downtime, and the matching entity changes per deployment.
2. Write a test that fails if listing 20 orders runs more than 2 SELECT statements.

## Summary

Own the schema with versioned Flyway or Liquibase migrations following expand and contract, and keep ddl-auto at validate or none in production. Test with Testcontainers on the production engine, flush and clear in persistence tests so they really hit the database, and assert statement counts to catch N+1 regressions.
