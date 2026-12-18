---
level: Senior
priority: critical
summary: Mapping associations without surprises, owning and inverse sides, keeping bidirectional links in sync, the EAGER default of ManyToOne observed causing six extra queries, lists versus sets and the MultipleBagFetchException reproduced, cascades and orphanRemoval observed, and why many-to-many usually becomes an entity.
objectives:
  - Map one-to-many, many-to-one and many-to-many associations correctly
  - Choose fetch types, collection types and cascades deliberately
  - Avoid the common association performance traps
related: [hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md, hibernate-jpa/02-mapping-entities-and-identifiers.md, lld/01-foundations/02-object-modelling.md]
refs: [hibernate-guide, vlad-hibernate]
---
# Associations and cascades

## Owning side and mappedBy

In a bidirectional association only **one side writes the foreign key**: the **owning side**, which in one-to-many/many-to-one is always the `@ManyToOne` (the table holding the column). The `@OneToMany(mappedBy = "author")` side is a read-only mirror. Setting only `author.getBooks().add(book)` writes nothing; setting `book.setAuthor(author)` does. Keep both in sync with helper methods:

```java
@Entity class Author {
    @OneToMany(mappedBy = "author") private List<Book> books = new ArrayList<>();
    public void addBook(Book b)    { books.add(b); b.setAuthor(this); }
    public void removeBook(Book b) { books.remove(b); b.setAuthor(null); }
}
```

Prefer **unidirectional `@ManyToOne`** plus a query for the children when you rarely navigate parent to children; a unidirectional `@OneToMany` without `mappedBy` uses a join table or extra UPDATEs and is the least efficient mapping.

## Fetch type defaults: the EAGER trap

| Association | JPA default |
|---|---|
| `@ManyToOne`, `@OneToOne` | **EAGER** |
| `@OneToMany`, `@ManyToMany`, `@ElementCollection` | LAZY |

`Review.book` was left at the default. A plain query for all reviews:

```java
em.createQuery("select r from Review r", Review.class).getResultList();      // 12 reviews
```

```text title="Observed (Hibernate 7.4.18, H2): 7 statements"
select r1_0.id,r1_0.book_id,r1_0.stars from review r1_0
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
```

EAGER does not mean "joined": a JPQL query loads the reviews, then fetches each distinct book separately, an N+1 nobody asked for, and it cannot be switched off per query. **Rule: make every `@ManyToOne` and `@OneToOne` `fetch = FetchType.LAZY`**, and fetch eagerly per use case with join fetch or entity graphs ([fetching](04-fetching-and-the-n-plus-1-problem.md)).

## Lists, sets and bags

A `List` without `@OrderColumn` is a **bag** (unordered, duplicates allowed). Fetching two bags in one query would multiply rows (a Cartesian product), so Hibernate refuses:

```java
em.createQuery("select b from Book b join fetch b.reviews join fetch b.tags", Book.class).getResultList();
```

```text title="Observed (Hibernate 7.4.18, H2)"
MultipleBagFetchException: cannot simultaneously fetch multiple bags: [Lab$Book.reviews, Lab$Book.tags]
```

Changing them to `Set` silences the exception but keeps the Cartesian product (reviews × tags rows per book). The real fix: **fetch one collection per query** (the second query reuses the managed books from the persistence context), or use batch fetching.

## Cascades and orphanRemoval

`cascade` propagates operations from parent to children; `orphanRemoval = true` deletes a child removed from the collection:

```java
Book b = em.find(Book.class, 3L);
b.getReviews().remove(0);                       // commit
```

```text title="Observed (Hibernate 7.4.18, H2)"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
select r1_0.book_id,r1_0.id,r1_0.stars from review r1_0 where r1_0.book_id=?
delete from review where id=?
```

Guidelines:

- Cascade from an **aggregate root to parts it owns** (order → lines, book → reviews). Never cascade from child to parent (`@ManyToOne(cascade = ALL)` can delete a shared parent).
- `CascadeType.REMOVE` on large collections loads every child and deletes them one by one; for bulk deletes use a JPQL/SQL `DELETE` or `ON DELETE CASCADE` in the schema.
- Cascading `MERGE` makes `merge()` load the children too (observed in [lesson 1](01-persistence-context-and-entity-lifecycle.md#persist-merge-and-getreference)).

## Many-to-many

`@ManyToMany` with a `List` deletes **all** join rows and reinserts them on any change; with a `Set` it is better. But the join table soon needs its own columns (added_at, role), so model it as an **entity** (`Enrollment` between `Student` and `Course`) with two `@ManyToOne`s. Never cascade `REMOVE` across a many-to-many.

## One-to-one

A bidirectional `@OneToOne` whose inverse side is not the owner cannot be lazy without bytecode enhancement (Hibernate must query to know whether it is null). Prefer `@MapsId` so the child shares the parent's primary key, and navigate from the child.

## Common mistakes

- Leaving `@ManyToOne` and `@OneToOne` EAGER.
- Updating only the inverse side of a bidirectional association.
- Two `List` collections fetched together.
- Cascading from child to parent, or `REMOVE` across many-to-many.
- Huge `@OneToMany` collections mapped "because the relationship exists"; query them with paging instead.

## Interview questions

??? question "What is the owning side of an association?"
    The side whose mapping controls the foreign key column, the @ManyToOne in a one-to-many relationship, or the side without mappedBy. Only changes to the owning side are written to the database.

??? question "Why should @ManyToOne be LAZY?"
    Its EAGER default loads the target for every row, in separate queries when loaded by JPQL, causing N+1 queries that cannot be disabled per query. LAZY plus explicit fetching per use case is controllable.

??? question "What causes MultipleBagFetchException?"
    Join fetching two unordered List collections in one query, which would create a Cartesian product Hibernate cannot de-duplicate. Fetch collections in separate queries or use batch fetching.

## Exercises

1. Map `Student`, `Course` and `Enrollment(grade, enrolledAt)` with lazy associations and helper methods.
2. Predict the SQL for `author.getBooks().add(new Book(...))` with no cascade and no `setAuthor` call.

## Summary

Only the owning side (@ManyToOne) writes the foreign key, so keep bidirectional links in sync with helper methods. Make @ManyToOne and @OneToOne LAZY: the EAGER default caused six extra queries in a plain JPQL query. Fetch at most one bag per query, cascade only from aggregate roots to owned parts, use orphanRemoval for owned children, and turn many-to-many into an entity when it gains attributes.
