---
level: Senior
priority: critical
summary: Fetching strategies and the N+1 problem, lazy proxies, N+1 observed and fixed three ways (join fetch, entity graphs, batch fetching with an IN list), LazyInitializationException reproduced, open-session-in-view and why Spring Boot warns about it, pagination with collection fetches in Hibernate 7, and DTO projections.
objectives:
  - Detect N+1 queries and choose the right fix
  - Avoid LazyInitializationException without open-session-in-view
  - Paginate and project data efficiently
related: [hibernate-jpa/03-associations-and-cascades.md, hibernate-jpa/05-queries-and-projections.md, databases/05-query-plans-and-optimisation.md]
refs: [hibernate-guide, vlad-hibernate, spring-data-jpa]
---
# Fetching and the N+1 problem

## N+1, observed

List the books, then show each book's author name:

```java
List<Book> books = em.createQuery("select b from Book b order by b.id", Book.class).getResultList();
for (Book b : books) b.getAuthor().getName();
```

```text title="Observed (Hibernate 7.4.18, H2): 4 statements"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 order by b1_0.id
select a1_0.id,a1_0.name from author a1_0 where a1_0.id=?
select a1_0.id,a1_0.name from author a1_0 where a1_0.id=?
select a1_0.id,a1_0.name from author a1_0 where a1_0.id=?
```

One query for the list, then one per **distinct** author (the identity map spares repeats): 1 + N. With 50 books from 50 authors on a page and 1 ms per round trip, that is 51 ms of pure latency, and it grows with the data.

## Three fixes, observed

**1. Join fetch** (one query, use-case specific):

```java
List<Book> books = em.createQuery("select b from Book b join fetch b.author order by b.id", Book.class).getResultList();
```

```text title="Observed (Hibernate 7.4.18, H2): 1 statement"
select b1_0.id,a1_0.id,a1_0.name,b1_0.title from book b1_0 join author a1_0 on a1_0.id=b1_0.author_id order by b1_0.id
```

**2. Entity graph** (fetch plan separate from the query, also used by Spring Data's `@EntityGraph`):

```java
EntityGraph<Book> g = em.createEntityGraph(Book.class);
g.addAttributeNode("author");
query.setHint("jakarta.persistence.fetchgraph", g);
```

```text title="Observed (Hibernate 7.4.18, H2): 1 statement"
select b1_0.id,a1_0.id,a1_0.name,b1_0.title from book b1_0 left join author a1_0 on a1_0.id=b1_0.author_id order by b1_0.id
```

Note the **left** join: an entity graph keeps books without an author; `join fetch` as written is an inner join.

**3. Batch fetching** (`hibernate.default_batch_fetch_size = 16`, or `@BatchSize` on the association): lazy loads are grouped.

```text title="Observed (Hibernate 7.4.18, H2): 2 statements"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 order by b1_0.id
select a1_0.id,a1_0.name from author a1_0 where a1_0.id in (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
```

| Fix | Queries | Best for |
|---|---|---|
| join fetch | 1 | a specific use case that always needs the association |
| entity graph | 1 | the same, declared outside the query (repositories) |
| batch fetch size | 1 + N / batch | a global safety net, collections, deep graphs |
| DTO projection | 1 | read-only views: fetch only the columns shown |

```java title="FetchCost.java"
public class FetchCost {
    public static void main(String[] args) {
        int rows = 50;                                   // books on a page
        double rttMs = 1.0;                              // network round trip to the database
        int[] distinctParents = {1, 10, 50};
        System.out.printf("%-22s %8s %8s %8s%n", "strategy \\ authors", "1", "10", "50");
        print("lazy (N+1)", rttMs, distinctParents, p -> 1 + p);
        print("batch size 16", rttMs, distinctParents, p -> 1 + (p + 15) / 16);
        print("join fetch / graph", rttMs, distinctParents, p -> 1);
        System.out.println("(milliseconds of round trips, " + rows + " rows per page)");
    }
    interface Queries { int of(int parents); }
    static void print(String name, double rtt, int[] ps, Queries q) {
        System.out.printf("%-22s", name);
        for (int p : ps) System.out.printf(" %8.0f", q.of(p) * rtt);
        System.out.println();
    }
}
```

```text title="Output"
strategy \ authors            1       10       50
lazy (N+1)                    2       11       51
batch size 16                 2        2        5
join fetch / graph            1        1        1
(milliseconds of round trips, 50 rows per page)
```

## LazyInitializationException

Load a book, let the transaction end, then touch its lazy collection:

```text title="Observed (Hibernate 7.4.18, H2)"
LazyInitializationException: Cannot lazily initialize collection of role 'Lab$Book.reviews' with key '4' (no session)
```

The fix is to **fetch what the use case needs inside the transaction** (join fetch, entity graph, DTO), not to make associations EAGER and not to call `Hibernate.initialize` everywhere.

## Open session in view

Spring Boot's `spring.jpa.open-in-view` keeps the `EntityManager` open for the whole web request, so lazy loading "works" in controllers and serialisers. It is **on by default**, and Spring Boot 4.2.1 still logs: *"spring.jpa.open-in-view is enabled by default. Therefore, database queries may be performed during view rendering."* Costs: N+1 queries hidden in JSON serialisation, a database connection held while rendering, and lazy loads outside any transaction. **Set `spring.jpa.open-in-view=false`** in new services and fetch explicitly in the service layer.

## Pagination with collection fetches

Paginating a query that join-fetches a **collection** cannot use `LIMIT` on the joined rows (a page of 2 books might be 2 reviews of one book). Hibernate 5 and 6 fetched everything and paginated **in memory** with warning HHH90003004. Hibernate 7.4 generated a subquery instead:

```java
List<Book> page = em.createQuery("select distinct b from Book b join fetch b.reviews order by b.id", Book.class)
        .setFirstResult(0).setMaxResults(2).getResultList();
```

```text title="Observed (Hibernate 7.4.18, H2), reformatted"
select ... from (select distinct b1_0.id,b1_0.author_id,b1_0.title from book b1_0
                 where exists(select 1 from review r1_0 where b1_0.id=r1_0.book_id)
                 order by b1_0.id offset ? rows fetch first ? rows only) b1_0(id,author_id,title)
join review r1_0 on b1_0.id=r1_0.book_id order by b1_0.id
```

It returned exactly 2 books. Still, the portable pattern works on every version and is easier to tune: **page the ids first, then fetch the entities with their collections** for those ids. Setting `hibernate.query.fail_on_pagination_over_collection_fetch=true` turns in-memory pagination into an error.

## DTO projections

For read-only screens, select only what is shown:

```java
record BookRow(String title, String author) {}
List<BookRow> rows = em.createQuery(
        "select new com.example.BookRow(b.title, a.name) from Book b join b.author a order by b.id", BookRow.class).getResultList();
```

```text title="Observed (Hibernate 7.4.18, H2)"
select b1_0.title,a1_0.name from book b1_0 join author a1_0 on a1_0.id=b1_0.author_id order by b1_0.id
DTO rows: 6, managed entities: 0
```

No entities, no snapshots, no dirty checking, no lazy loading surprises, and fewer columns. Spring Data supports interface and record projections directly ([Spring Data JPA](08-spring-data-jpa-in-practice.md)).

## Detecting N+1 before production

- Log SQL in development (`org.hibernate.SQL` at DEBUG) and enable `hibernate.generate_statistics` to see statement counts.
- **Assert statement counts in tests** for important endpoints (a `StatementInspector` like the one used for this course, or libraries such as datasource-proxy).
- In production, watch queries per request in tracing.

## Common mistakes

- Fixing N+1 by making associations EAGER.
- Relying on open-session-in-view.
- `Hibernate.initialize` loops (still N+1).
- Join fetching several collections for a page of results.
- Loading entities for read-only lists.

## Interview questions

??? question "What is the N+1 select problem and how do you fix it?"
    Loading N entities with one query, then lazily loading an association for each, causing N more queries. Fix with join fetch or entity graphs for the use case, batch fetching as a safety net, or DTO projections for read models.

??? question "How do you avoid LazyInitializationException?"
    Load everything the use case needs inside the transaction with join fetch, entity graphs or DTOs. Do not rely on open-session-in-view or EAGER mappings.

??? question "Why is open-in-view considered an anti-pattern?"
    It hides lazy-loading queries in the view layer, holds connections for the whole request and runs queries outside transactions, which causes N+1 problems and pool exhaustion under load.

## Exercises

1. In `FetchCost`, add a 0.3 ms local-database case. At what round-trip time does N+1 stop being noticeable?
2. Write the two-step page-then-fetch query pair for books with reviews.

## Summary

N+1 appears whenever a lazy association is touched per row; fix it per use case with join fetch or entity graphs, globally with batch fetching, or avoid entities with DTO projections. Fetch inside the transaction to prevent LazyInitializationException and disable open-in-view. Hibernate 7.4 paginates collection fetches with a subquery, but paging ids first is portable. Assert statement counts in tests.
