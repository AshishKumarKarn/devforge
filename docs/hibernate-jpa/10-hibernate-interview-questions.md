---
level: Senior
priority: critical
summary: Hibernate and JPA interview preparation, rapid-fire questions with short answers, predict-the-SQL puzzles based on observed Hibernate 7.4 behaviour, a performance debugging scenario, and a design discussion about when not to use an ORM.
objectives:
  - Answer core JPA questions concisely
  - Predict SQL for common code patterns
  - Debug ORM performance problems systematically
related: [hibernate-jpa/index.md, quick-revision/hibernate-jpa/hibernate-jpa.md, databases/11-sql-interview-questions.md]
refs: [hibernate-guide, vlad-hibernate]
---
# Hibernate and JPA interview questions

## Rapid fire

??? question "JPA versus Hibernate versus Spring Data JPA?"
    JPA (Jakarta Persistence) is the specification and API; Hibernate is an implementation with extra features; Spring Data JPA builds repositories on top of any JPA implementation.

??? question "What are the entity states?"
    Transient, managed, detached and removed.

??? question "What is dirty checking?"
    At flush, Hibernate compares managed entities with their loaded snapshots and writes UPDATEs for changes, with no explicit save call.

??? question "get versus load, find versus getReference?"
    find (Hibernate's former get) queries immediately and returns null if absent; getReference (former load, removed from Session in Hibernate 7) returns a proxy and fails only when the proxy is initialised and the row is missing.

??? question "Default fetch types?"
    ToOne associations EAGER, ToMany and element collections LAZY. Make ToOne LAZY explicitly.

??? question "What is the N+1 problem?"
    One query for N parents plus one query per parent for a lazy association. Fix with join fetch, entity graphs, batch fetching or projections.

??? question "LazyInitializationException?"
    Touching an uninitialised lazy association after its persistence context closed. Fetch what you need inside the transaction.

??? question "What does mappedBy mean?"
    It marks the inverse side of a bidirectional association; the other side owns the foreign key and its changes are what get written.

??? question "Optimistic locking?"
    A @Version column checked in UPDATE ... WHERE version = ?; a mismatch throws OptimisticLockException.

??? question "First-level versus second-level cache?"
    First-level is the persistence context of one EntityManager, always on; second-level is shared across sessions, opt-in per entity with a cache provider.

??? question "Why does IDENTITY disable batching?"
    The id is only known after executing the INSERT, so each persist inserts immediately.

??? question "What happens on merge?"
    Hibernate loads (or finds) the managed instance, copies the argument's state onto it and returns it; the argument stays detached.

## Predict the SQL

Each answer is what Hibernate 7.4.18 actually ran in this course's lab.

??? question "1. find(Book, 1) twice in one transaction."
    One SELECT; both calls return the same object.

??? question "2. find a book, set its title to the value it already has, commit."
    One SELECT and no UPDATE: dirty checking compares values, and nothing changed.

??? question "3. Query 12 reviews whose @ManyToOne book uses the default fetch type; 6 distinct books."
    7 statements: the review query plus one SELECT per distinct book.

??? question "4. Same as N+1 over 6 books by 3 authors, with default_batch_fetch_size=16."
    2 statements: books, then authors WHERE id IN (16 placeholders).

??? question "5. persist an entity with IDENTITY id, then one with SEQUENCE id; commit."
    INSERT for the first immediately at persist; a sequence call at the second persist; its INSERT at commit.

??? question "6. Remove a review from a book's collection mapped with orphanRemoval, commit."
    SELECT book, SELECT reviews (collection initialised), DELETE review.

??? question "7. Spring Data save() of a new entity with an assigned id and primitive version."
    SELECT by id (merge), then INSERT.

## Scenario: the order page takes 3 seconds

**Symptoms:** an order history endpoint went from 200 ms to 3 s after a feature release; database CPU is fine.

Strong answer:

1. **Count statements per request** (tracing or SQL logs): 400 SELECTs, a classic N+1 signature. The new feature added `order.getCustomer().getLoyaltyTier()` to the DTO mapper.
2. **Find the association**: `Order.customer` is a default-EAGER `@ManyToOne` loaded by a JPQL query, or a lazy one touched in a loop; open-in-view had hidden it in the serialiser.
3. **Fix per use case**: an `@EntityGraph` on the repository method or a DTO projection selecting the tier directly; make the `@ManyToOne` LAZY; set `default_batch_fetch_size` as a safety net.
4. **Prevent**: a statement-count test on the endpoint, open-in-view disabled, and a per-request query-count metric with an alert.

## Discussion: when not to use an ORM

ORMs shine for **transactional domain logic**: loading an aggregate, changing it, and saving consistent changes with optimistic locking. They fit poorly for:

- **reporting and analytics**: window functions, large aggregations (use SQL, jOOQ, or a read model);
- **bulk data processing**: set-based SQL or StatelessSession;
- **very hot, simple paths** where every statement is hand-tuned.

A good answer mixes them: JPA for the write model, SQL or jOOQ projections for reads, with the same transaction manager.

## Summary

Know the vocabulary (states, dirty checking, owning side, fetch defaults, flush) well enough to answer in one sentence, and predict the SQL for common patterns: identity map hits, EAGER defaults, batch fetching, IDENTITY versus SEQUENCE, orphan removal and save with assigned ids. Debug by counting statements, and use the ORM where it fits.
