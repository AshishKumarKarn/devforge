---
level: Senior
priority: critical
summary: One-page revision of Hibernate and JPA, persistence context and flush, mapping and ids, associations and fetch defaults, N+1 fixes, queries and bulk updates, locking, batching and caching, Spring Data save semantics and testing traps, with observed Hibernate 7.4 statement counts.
related: [hibernate-jpa/index.md, hibernate-jpa/10-hibernate-interview-questions.md]
refs: [hibernate-guide, spring-data-jpa]
---
# Hibernate and JPA revision sheet

Versions: Jakarta Persistence 3.2, Hibernate 7.4 (Spring Boot 4.2.1), Spring Data JPA 4.2.

## Persistence context

- Identity map + snapshots. Same row twice → same object, 1 SELECT.
- Dirty checking writes UPDATEs at flush (all columns unless `@DynamicUpdate`).
- AUTO flush before commit and before affected JPQL queries; flush explicitly before native queries.
- States: transient, managed, detached, removed. `merge` returns a new managed copy.
- `getReference` sets a foreign key with no SELECT.
- Hibernate 7 removed `save`, `update`, `saveOrUpdate`, `delete`, `load` from `Session`.

## Mapping

- SEQUENCE (pooled, `allocationSize` 50: 60 inserts → 2 sequence calls) batches; IDENTITY inserts at persist, no batching.
- equals/hashCode: hash must not change when the id is assigned.
- `EnumType.STRING`; records as embeddables (JPA 3.2).
- Access other entities through methods: proxy fields are null.

## Associations and fetching

- ToOne defaults to EAGER: 12 reviews → 7 statements. Make them LAZY.
- `mappedBy` side is read-only; sync both sides with helpers.
- Two `List` join fetches → `MultipleBagFetchException`.
- N+1 (6 books, 3 authors) = 4 statements. Join fetch / entity graph = 1. Batch size 16 = 2.
- `LazyInitializationException`: fetch inside the transaction. `open-in-view` is on by default: turn it off.
- Hibernate 7.4 paginates collection fetches with a subquery; page ids first for portability.

## Queries and locking

- Bind parameters. Project to records or interfaces for reads.
- `Page` adds a count query; `Slice` and keyset scrolling do not.
- Bulk JPQL bypasses the context: managed entity showed 100 after a +50 bulk update until refresh.
- `@Version`: second writer gets `OptimisticLockException`; retry outside the transaction.
- `PESSIMISTIC_WRITE` → `SELECT ... FOR UPDATE`; always with a timeout.

## Performance

- `jdbc.batch_size`, `order_inserts`, `order_updates`; flush + clear every batch or use `StatelessSession`.
- `readOnly` transactions and hints skip snapshots.
- Second-level cache for read-mostly entities by id; query cache rarely.

## Spring Data and testing

- `save` = `isNew ? persist : merge`; assigned id → SELECT then INSERT (use `Persistable`).
- `@Modifying(clearAutomatically = true)`; `@EntityGraph` on methods.
- Migrations with Flyway or Liquibase; `ddl-auto` validate or none.
- Testcontainers on the real engine; flush and clear in tests; assert statement counts.
