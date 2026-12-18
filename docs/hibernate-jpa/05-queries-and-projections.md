---
level: Senior
priority: critical
summary: Querying with JPA and Hibernate, JPQL and HQL, the Criteria API, native SQL, parameter binding, record and interface projections, Spring Data derived queries and @Query, Page versus Slice and keyset scrolling, bulk updates that bypass the persistence context (observed), and Jakarta Data repositories.
objectives:
  - Choose between JPQL, Criteria, native SQL and derived queries
  - Write efficient projections and pagination
  - Use bulk operations safely
related: [hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md, hibernate-jpa/08-spring-data-jpa-in-practice.md, databases/05-query-plans-and-optimisation.md]
refs: [hibernate-hql, spring-data-jpa, spring-data-projections, jakarta-persistence-32]
---
# Queries and projections

## Which query style?

| Style | Best for | Watch out |
|---|---|---|
| **JPQL / HQL** | most queries: entity-level, portable, checked at startup in named queries | string typos found at runtime unless validated |
| **Criteria API** | queries assembled dynamically from optional filters | verbose; consider Spring Data Specifications or Querydsl |
| **Native SQL** | window functions, CTEs, vendor features, tuned SQL | no auto-flush guarantees, result mapping, portability |
| **Spring Data derived queries** | simple lookups (`findByEmail`) | long method names; switch to `@Query` |
| **Jakarta Data** (`@Find`, `@Query` on repository interfaces) | type-safe repositories generated at compile time by Hibernate's processor | newer; fewer integrations |

HQL in Hibernate 6+ is a superset of JPQL with CTEs, set operations, window functions and `LIMIT`, so many queries that used to need native SQL no longer do.

## Always bind parameters

```java
List<Book> found = em.createQuery("select b from Book b where b.title = :title", Book.class)
        .setParameter("title", userInput).getResultList();
```

Concatenating input into JPQL or SQL is an injection vulnerability just as in JDBC. Bound parameters also let the database reuse plans.

## Projections

Selecting entities you only display wastes memory and invites N+1 queries ([fetching](04-fetching-and-the-n-plus-1-problem.md#dto-projections)). Options:

```java
// JPQL constructor expression into a record
List<BookRow> viaNew = em.createQuery("select new com.example.BookRow(b.title, a.name) from Book b join b.author a", BookRow.class).getResultList();

// Hibernate 6+: records and tuples without the fully qualified name
List<BookRow> rows = session.createSelectionQuery("select b.title, a.name from Book b join b.author a", BookRow.class).getResultList();

// Spring Data: interface or record projection, derived automatically
interface BookTitle { String getTitle(); }
List<BookTitle> findByAuthorName(String name);
```

## Pagination

| | Count query | Use |
|---|---|---|
| Spring Data `Page<T>` | yes, an extra `select count(*)` | page numbers and totals in the UI |
| `Slice<T>` | no, fetches size + 1 to know if there is a next page | infinite scroll |
| `Window<T>` with `ScrollPosition.keyset()` | no, keyset | deep pagination at constant cost |

The count query can cost more than the page itself on large tables: provide a cheaper `countQuery` or use `Slice`. Deep `OFFSET` pages degrade linearly; keyset pagination stays constant ([why](../databases/05-query-plans-and-optimisation.md#pagination-offset-versus-keyset)).

## Bulk updates bypass the persistence context

`UPDATE` and `DELETE` JPQL statements go straight to the database:

```java
Account acc = em.find(Account.class, 1L);                                   // balance 100, now managed
int n = em.createQuery("update Account a set a.balance = a.balance + 50").executeUpdate();
```

```text title="Observed (Hibernate 7.4.18, H2)"
bulk update rows: 1, managed entity still shows balance 100
after refresh: 150
```

The managed object is now **stale**; if it were later dirty, its flush would overwrite the bulk change. Run bulk operations in their own transaction or **before** loading entities, or clear/refresh afterwards (Spring Data: `@Modifying(clearAutomatically = true, flushAutomatically = true)`). Bulk statements also skip lifecycle callbacks, cascades and (unless the version is set explicitly) optimistic version increments.

## Named queries, validation and the second-level cache

- Named queries (`@NamedQuery`) are parsed at startup, so errors fail fast.
- Hibernate's annotation processor (`hibernate-processor`) can **validate HQL at compile time** and generates the static metamodel (`Book_.title`) for type-safe Criteria.
- Query results are not cached unless the query cache is enabled per query (see [batching and caching](07-performance-batching-and-caching.md)).

## Common mistakes

- String concatenation instead of parameters.
- `Page` with an expensive count on every request.
- Bulk updates followed by use of stale managed entities.
- Native queries mapped to entities with missing columns.
- Fetching entities for reports; use projections or native SQL with window functions.

## Interview questions

??? question "JPQL versus native SQL?"
    JPQL works on entities and attributes, is portable and integrates with the persistence context (auto flush, entity results). Native SQL reaches vendor features and hand-tuned queries but needs explicit mapping and flushing.

??? question "Page versus Slice in Spring Data?"
    Page runs an extra count query to provide totals; Slice fetches one extra row to know whether a next page exists, avoiding the count.

??? question "What is the risk of a JPQL bulk update?"
    It bypasses the persistence context, so already loaded entities become stale and may overwrite the change on a later flush; it also skips callbacks, cascades and version increments.

## Exercises

1. Write a Criteria query with optional `title`, `authorName` and `minStars` filters.
2. Convert a `Page<Order>` endpoint to keyset scrolling with a `(createdAt, id)` key.

## Summary

Use JPQL or HQL by default, Criteria or Specifications for dynamic filters and native SQL for vendor features, always with bound parameters. Project to records or interfaces for read models, prefer Slice or keyset scrolling over counted deep pages, and remember that bulk updates bypass the persistence context and leave managed entities stale.
