---
level: Senior
priority: critical
summary: Mapping entities well, identifier generation with IDENTITY versus SEQUENCE and the pooled optimiser observed on Hibernate 7.4, why IDENTITY disables insert batching, equals and hashCode for entities with the HashSet trap reproduced, embeddables and records, enums and converters, inheritance strategies, and why field access on lazy proxies returns null.
objectives:
  - Choose an identifier strategy and explain its batching effects
  - Implement equals and hashCode safely for entities
  - Map value types, enums and inheritance appropriately
related: [hibernate-jpa/03-associations-and-cascades.md, hibernate-jpa/07-performance-batching-and-caching.md, databases/03-schema-design.md]
refs: [hibernate-guide, jakarta-persistence-32, vlad-hibernate]
---
# Mapping entities and identifiers

## Identifier generation

| Strategy | How the id is obtained | Effect |
|---|---|---|
| `IDENTITY` | the database assigns it during INSERT (auto-increment) | Hibernate must INSERT **immediately at `persist()`** to learn the id, so inserts cannot be batched |
| `SEQUENCE` | Hibernate asks a sequence, by default with a **pooled** optimiser (`allocationSize = 50`) | one sequence call per 50 ids; INSERTs wait for flush and can be batched |
| `UUID` (`@GeneratedValue(strategy = GenerationType.UUID)`) | generated in Java | no round trip; random UUIDs hurt clustered indexes (see [schema design](../databases/03-schema-design.md)) |
| assigned | you set it | Spring Data `save()` will treat it as existing (see [Spring Data JPA](08-spring-data-jpa-in-practice.md)) |

Observed in one transaction: persist a `Ticket` (IDENTITY), then a `Tagged` entity (SEQUENCE):

```text title="Observed (Hibernate 7.4.18, H2)"
IDENTITY id right after persist: 1, statements so far: 1
SEQUENCE id right after persist: 1, new statements: 1 (insert waits for flush)

insert into ticket (subject,id) values (?,default)          <- at persist()
select next value for tagged_SEQ                            <- at persist()
insert into tagged (label,id) values (?,?)                  <- at commit
```

Then 60 more `persist` calls with the default `allocationSize` of 50 made **2** sequence calls, not 60. Prefer `SEQUENCE` on PostgreSQL and Oracle. On MySQL, which has no sequences, `IDENTITY` is normal; accept unbatched inserts, or generate ids in the application (a time-ordered UUIDv7 or a snowflake-style id) for very high insert volumes. Keep the database sequence's `INCREMENT BY` equal to `allocationSize`, or let migrations create it so.

## equals and hashCode

The identity map already makes two loads of a row the same object **inside one persistence context**. You need `equals`/`hashCode` for entities used in `Set`s, as map keys, or compared across contexts. The trap with a generated id:

```java
@Override public boolean equals(Object o) { return o instanceof Tagged t && Objects.equals(id, t.id); }
@Override public int hashCode() { return Objects.hashCode(id); }
```

```text title="Observed (Hibernate 7.4.18, H2)"
add to HashSet (id null) -> persist -> id now 62, set.contains(t) = false
```

The hash changed when the id was assigned, so the object is lost in its own set. Safe options:

1. **Natural or business key** (ISBN, email) that never changes: use it in both methods.
2. **Generated id with a constant hash**: `equals` compares ids only when non-null; `hashCode` returns `getClass().hashCode()`. Correct, at the cost of hashing all entities of a type into one bucket (fine for small sets).
3. **Assign the id in the constructor** (UUIDv7): it never changes.

Use `instanceof` or compare effective classes, because Hibernate proxies are subclasses.

## Value types: embeddables, records, enums and converters

- `@Embeddable` groups columns into a value object (`Money(amount, currency)`, `Address`). Jakarta Persistence 3.2 allows **Java records** as embeddables.
- Enums: always `@Enumerated(EnumType.STRING)`. The default `ORDINAL` stores positions, so inserting a constant in the middle silently remaps existing rows.
- `@Convert` with an `AttributeConverter` maps a type to a column (an encrypted string, a list stored as text). Use sparingly; converted values cannot be queried by their parts.
- JSON: Hibernate 6+ maps `@JdbcTypeCode(SqlTypes.JSON)` attributes to JSON columns.

## Inheritance strategies

| Strategy | Tables | Polymorphic query | Use when |
|---|---|---|---|
| `SINGLE_TABLE` (default) | one, with a discriminator | fast, no joins | subclasses add few columns; subclass columns must be nullable |
| `JOINED` | one per class | joins | normalised schema matters, moderate depth |
| `TABLE_PER_CLASS` | one per concrete class | `UNION` | rarely |
| `@MappedSuperclass` | no table for the base | not polymorphic | shared columns only (id, audit fields) |

Often the best mapping is **no inheritance**: composition, or one entity with a `type` column.

## Field access and proxies: a real trap

Hibernate infers **field access** when `@Id` is on a field. Lazy `@ManyToOne` targets are **proxies** (generated subclasses) that load only when a **method** is called:

```text title="Observed (Hibernate 7.4.18, H2)"
author class: Lab$Author$HibernateProxy
field read on the proxy: null, getter: author1
```

Reading `book.author.name` directly (field access from another class in the same package, or reflection-based code) returned `null`, because the proxy's own fields are never filled; the getter triggered the load. Always access other entities' state through **methods**, keep entity classes and those methods non-final, and do not put logic in `equals` that reads another object's fields directly.

## Common mistakes

- `IDENTITY` with an expectation of batched inserts.
- Sequence increment and `allocationSize` out of step.
- id-based `hashCode` on entities stored in hash sets before persisting.
- `EnumType.ORDINAL`.
- Deep inheritance hierarchies mapped with `JOINED`.
- Field access on proxies; final entity classes or methods (proxies cannot override them).

## Interview questions

??? question "Why does IDENTITY generation prevent batching?"
    The id is only known after the database executes the INSERT, and the persistence context needs the id at persist time, so Hibernate inserts immediately, one statement per entity.

??? question "How should you implement equals and hashCode for an entity?"
    Use an immutable business key, or an id assigned at construction. With a generated id, compare ids only when non-null and return a constant hashCode, so the hash does not change when the id is assigned.

??? question "Which inheritance strategy would you choose?"
    SINGLE_TABLE for performance when subclasses differ little, JOINED when the schema must be normalised and polymorphic queries are rarer; consider avoiding entity inheritance altogether.

## Exercises

1. Map `Money` as a record embeddable used twice in one entity (`price`, `discount`) with `@AttributeOverride`.
2. Fix the `Tagged` entity's `equals`/`hashCode` and show the `HashSet` still finds it after persist.

## Summary

Prefer SEQUENCE with the pooled optimiser where the database has sequences: inserts wait for flush and can be batched, while IDENTITY inserts immediately. Implement equals and hashCode so the hash never changes, map enums as strings and value objects as embeddables, choose SINGLE_TABLE unless normalisation demands JOINED, and always reach other entities' state through methods because lazy proxies leave fields empty.
