---
level: Senior
priority: critical
summary: Hibernate and Jakarta Persistence for backend engineers, the persistence context, mapping and associations, fetching and the N+1 problem, queries and projections, locking, batching and caching, Spring Data JPA, migrations and testing, with every Hibernate behaviour observed on Hibernate 7.4.
objectives:
  - Predict the SQL Hibernate will run for a given piece of code
  - Map entities and associations without performance traps
  - Diagnose and fix N+1 queries, lazy loading errors and lost updates
related: [spring-boot/06-transactions-and-data-access.md, databases/index.md, databases/05-query-plans-and-optimisation.md]
refs: [hibernate-guide, hibernate-intro, jakarta-persistence-32, spring-data-jpa]
---
# Hibernate and JPA

Most JPA problems come from one gap: the code says `book.getAuthor().getName()`, and nobody can see the SQL that line runs. This course closes that gap. Every lesson shows **the SQL Hibernate actually issued**, so you learn to predict it.

How the examples were checked:

- **Observed on Hibernate 7.4.18** (the version Spring Boot 4.2.1 manages) with an H2 2.5 database, using a statement inspector that records every SQL statement. Blocks labelled *Observed* are copied from those runs; only table aliases like `b1_0` are Hibernate's own.
- **Spring facts were checked in the shipped jars**: Spring Boot 4.2.1's configuration metadata and Spring Data JPA 4.2.1's `SimpleJpaRepository`.
- **Mechanisms are modelled in plain Java** where a model teaches more than a log: the persistence context, fetch costs and batching arithmetic each have a runnable program, checked on every build.

Versions in this course: **Jakarta Persistence 3.2**, **Hibernate ORM 7.4** (Apache License since 7.0; requires Java 17+), **Spring Data JPA 4.2**.

```mermaid
flowchart TD
    PC["01 persistence context and lifecycle"] --> MAP["02 mapping entities and ids"]
    MAP --> AS["03 associations and cascades"]
    AS --> F["04 fetching and N+1"]
    F --> Q["05 queries and projections"]
    Q --> TX["06 transactions and locking"]
    TX --> P["07 batching and caching"]
    P --> SD["08 Spring Data JPA"]
    SD --> MT["09 migrations and testing"]
    MT --> I["10 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Slow pages, too many queries** | [Fetching and N+1](04-fetching-and-the-n-plus-1-problem.md) → [Batching and caching](07-performance-batching-and-caching.md) |
| **"Why didn't my change save?" or "why did it?"** | [Persistence context](01-persistence-context-and-entity-lifecycle.md) → [Spring Data JPA](08-spring-data-jpa-in-practice.md) |
| **Interview next week** | [Persistence context](01-persistence-context-and-entity-lifecycle.md) → [Fetching](04-fetching-and-the-n-plus-1-problem.md) → [Interview questions](10-hibernate-interview-questions.md) |
| **Day before** | [Hibernate and JPA revision sheet](../quick-revision/hibernate-jpa/hibernate-jpa.md) |

## The lab model

The observed experiments use this small model: 3 authors, 6 books (2 each), 2 reviews per book, an account with a version column.

```java
@Entity class Author { @Id @GeneratedValue Long id; String name;
                       @OneToMany(mappedBy = "author") List<Book> books; }
@Entity class Book   { @Id @GeneratedValue Long id; String title;
                       @ManyToOne(fetch = FetchType.LAZY) Author author;
                       @OneToMany(mappedBy = "book", cascade = CascadeType.ALL, orphanRemoval = true) List<Review> reviews;
                       @ElementCollection List<String> tags; }
@Entity class Review { @Id @GeneratedValue Long id; int stars;
                       @ManyToOne Book book; }                       // default fetch: EAGER
@Entity class Account { @Id Long id; long balance; @Version int version; }
```

## Topic map

<!-- topic-map -->
