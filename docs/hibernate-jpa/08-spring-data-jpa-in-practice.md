---
level: Senior
priority: critical
summary: Spring Data JPA as it really behaves, save() choosing persist or merge (verified in SimpleJpaRepository 4.2.1) and the extra SELECT it causes for assigned ids (observed), derived queries, @Query and @Modifying, @EntityGraph, projections, auditing, Specifications, and production defaults such as open-in-view.
objectives:
  - Predict what repository methods do in SQL
  - Avoid the save() and isNew pitfalls with assigned identifiers
  - Configure Spring Data JPA sensibly for production
related: [hibernate-jpa/01-persistence-context-and-entity-lifecycle.md, hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md, spring-boot/06-transactions-and-data-access.md]
refs: [spring-data-jpa, spring-data-projections, boot-data-access-howto]
---
# Spring Data JPA in practice

## save() is persist or merge

`SimpleJpaRepository.save` in Spring Data JPA 4.2.1 (checked in the bytecode) does exactly this:

```java
if (entityInformation.isNew(entity)) { em.persist(entity); return entity; }
else                                 { return em.merge(entity); }
```

`isNew` is true when the **version** attribute is null (for a wrapper-type `@Version`), otherwise when the **id** is null (or 0 for primitive ids). Consequences:

1. **Managed entities need no `save()`.** Inside a transaction, dirty checking writes changes ([lesson 1](01-persistence-context-and-entity-lifecycle.md)). Calling `save` on a managed entity is harmless noise.
2. **Assigned ids cause a merge.** A new entity whose id you set yourself (a UUID from the client, a natural key) is "not new", so `save` calls `merge`, which **selects first**:

```text title="Observed (Hibernate 7.4.18, H2): merge of a new Account with id 2"
select a1_0.id,a1_0.balance,a1_0.version from account a1_0 where a1_0.id=?
insert into account (balance,version,id) values (?,?,?)
```

   Fixes: implement `Persistable<ID>` with an `isNew()` backed by a transient flag set in `@PostLoad`/`@PostPersist`, or use a wrapper `@Version Long version` (null means new).

3. **Use the returned object.** For detached entities `save` returns the merged managed copy.

## Query methods

```java
interface OrderRepository extends JpaRepository<Order, Long> {
    List<Order> findByCustomerIdAndStatusOrderByCreatedAtDesc(long customerId, Status status);   // derived

    @Query("select o from Order o join fetch o.lines where o.id = :id")
    Optional<Order> findWithLines(long id);

    @EntityGraph(attributePaths = {"customer"})
    Slice<Order> findByStatus(Status status, Pageable pageable);

    @Modifying(clearAutomatically = true, flushAutomatically = true)
    @Query("update Order o set o.status = 'EXPIRED' where o.createdAt < :cutoff and o.status = 'PENDING'")
    int expireOlderThan(Instant cutoff);

    <T> List<T> findByCustomerId(long id, Class<T> type);           // dynamic projection
}
```

- Derived names are fine for two or three conditions; beyond that, `@Query` reads better.
- `@Modifying` queries need `clearAutomatically` to avoid stale managed entities ([bulk updates](05-queries-and-projections.md#bulk-updates-bypass-the-persistence-context)).
- `@EntityGraph` per method is the cleanest N+1 fix in repositories.
- **Specifications** (`JpaSpecificationExecutor`) or Querydsl compose dynamic filters.
- `deleteBy...` derived methods load each entity and delete it one by one (lifecycle callbacks run); use a `@Modifying` JPQL delete for bulk deletes.

## Projections

```java
interface OrderSummary { Long getId(); BigDecimal getTotal(); String getCustomerName(); }   // interface projection
record OrderRow(Long id, BigDecimal total) {}                                                // class/record projection
```

Closed interface and record projections select only the needed columns. Open projections (`@Value("#{...}")` SpEL) load whole entities, losing the benefit.

## Auditing

`@EnableJpaAuditing` with `@CreatedDate`, `@LastModifiedDate`, `@CreatedBy` (via an `AuditorAware` bean) fills audit columns on persist and flush. It works through entity callbacks, so bulk updates do not touch them.

## Production defaults to set

| Setting | Default | Recommended |
|---|---|---|
| `spring.jpa.open-in-view` | `true`, with a startup warning (verified in Boot 4.2.1) | `false` ([why](04-fetching-and-the-n-plus-1-problem.md#open-session-in-view)) |
| `spring.jpa.hibernate.ddl-auto` | `create-drop` for embedded databases, otherwise none | `validate` or none; schema owned by migrations ([lesson 9](09-migrations-and-testing.md)) |
| `spring.jpa.show-sql` | `false` | keep false; log `org.hibernate.SQL` at DEBUG when needed |
| batching | off | `hibernate.jdbc.batch_size`, `order_inserts`, `order_updates` ([lesson 7](07-performance-batching-and-caching.md)) |
| `hibernate.default_batch_fetch_size` | not set | 16 to 64 as an N+1 safety net |
| Hikari `maximum-pool-size` | 10 | sized by measurement ([pool sizing](../databases/10-scaling-and-operations.md#connection-pools-smaller-than-you-think)) |

## Common mistakes

- `repository.save(entity)` after every change to a managed entity.
- Assigned ids without `Persistable`, doubling statements on insert.
- Derived `deleteBy` for bulk deletes.
- `@Modifying` without clearing the persistence context.
- `findAll()` on large tables; always page or stream.

## Interview questions

??? question "What does Spring Data's save() do?"
    If the entity is new by its version or id, it calls persist; otherwise merge, which loads the current row and copies state onto a managed instance that it returns.

??? question "Why can saving a new entity run a SELECT first?"
    With an assigned id the entity does not look new, so save calls merge, which selects to check for an existing row before inserting. Implement Persistable or use a nullable version to signal newness.

??? question "How do you fix N+1 queries in a Spring Data repository?"
    @EntityGraph(attributePaths = ...) or a @Query with join fetch on the method, DTO projections for read models, and default_batch_fetch_size as a safety net.

## Exercises

1. Implement `Persistable<UUID>` on an entity with a client-generated id and show `save` no longer selects first.
2. Rewrite a `deleteByCreatedAtBefore` derived method as a single bulk delete.

## Summary

Spring Data's save is persist for new entities and merge otherwise; managed entities need no save, and assigned ids trigger a SELECT unless Persistable or a nullable version marks them new. Use @Query, @EntityGraph and projections deliberately, clear the context after @Modifying updates, and set production defaults: open-in-view off, schema validated, batching on.
