---
level: Senior
priority: critical
summary: The persistence context at the heart of JPA, entity states (transient, managed, detached, removed), the identity map, automatic dirty checking, flush timing and auto flush before queries, persist versus merge versus getReference, with SQL observed on Hibernate 7.4 and a runnable model of the mechanism.
objectives:
  - Explain entity states and transitions
  - Predict when Hibernate issues SELECT, INSERT and UPDATE statements
  - Use persist, merge, getReference and flush correctly
related: [hibernate-jpa/04-fetching-and-the-n-plus-1-problem.md, hibernate-jpa/08-spring-data-jpa-in-practice.md, spring-boot/06-transactions-and-data-access.md]
refs: [hibernate-guide, jakarta-persistence-32, hibernate-7-migration]
---
# The persistence context and entity lifecycle

## One idea explains most of JPA

An `EntityManager` (Hibernate `Session`) owns a **persistence context**: a map from `(entity type, id)` to the one Java object representing that row, plus a **snapshot** of the values it had when loaded. In Spring, one persistence context normally lives for one transaction. From that single structure follow:

| Behaviour | Because |
|---|---|
| loading the same row twice returns the **same object**, one SELECT | identity map |
| changing a field and committing issues an **UPDATE** with no `save()` call | dirty checking compares objects with snapshots at flush |
| a query can see your **unflushed** changes | Hibernate flushes before a query that touches affected tables |
| touching a lazy association after the transaction fails | the persistence context that could load it is closed |
| a batch job slows down and runs out of memory | every loaded entity and snapshot stays in the map until `clear()` |

## Entity states

```mermaid
stateDiagram-v2
    [*] --> Transient: new Book()
    Transient --> Managed: persist()
    Managed --> Removed: remove()
    Removed --> [*]: flush deletes the row
    Managed --> Detached: close, clear, detach
    Detached --> Managed: merge() returns a managed copy
    [*] --> Managed: find() or query
```

- **Transient**: a plain object; JPA knows nothing about it.
- **Managed**: in the persistence context; changes are tracked and written at flush.
- **Detached**: was managed, the context closed; changes are **not** tracked.
- **Removed**: scheduled for deletion at flush.

## A model of the mechanism

```java title="MiniPersistenceContext.java"
import java.util.*;

public class MiniPersistenceContext {
    static final Map<Long, String> DB = new TreeMap<>(Map.of(1L, "Dune", 2L, "Emma"));
    static final List<String> SQL = new ArrayList<>();

    static final class Book { final long id; String title; Book(long id, String t) { this.id = id; title = t; } }

    static final class Context {
        final Map<Long, Book> identityMap = new HashMap<>();
        final Map<Long, String> snapshots = new HashMap<>();
        final List<Book> inserts = new ArrayList<>();

        Book find(long id) {
            Book cached = identityMap.get(id);
            if (cached != null) return cached;                       // no SQL: identity map hit
            SQL.add("select ... from book where id=" + id);
            Book b = new Book(id, DB.get(id));
            identityMap.put(id, b);
            snapshots.put(id, b.title);                               // remember loaded state
            return b;
        }
        void persist(Book b) { identityMap.put(b.id, b); inserts.add(b); }   // insert waits for flush

        List<String> query(String titlePrefix) {
            flush();                                                  // auto flush: the query must see our changes
            SQL.add("select ... from book where title like '" + titlePrefix + "%'");
            return DB.values().stream().filter(t -> t.startsWith(titlePrefix)).toList();
        }
        void flush() {
            for (Book b : inserts) { SQL.add("insert into book values (" + b.id + ", '" + b.title + "')"); DB.put(b.id, b.title); snapshots.put(b.id, b.title); }
            inserts.clear();
            for (Book b : identityMap.values())                       // dirty checking: compare with snapshot
                if (!Objects.equals(snapshots.get(b.id), b.title)) {
                    SQL.add("update book set title='" + b.title + "' where id=" + b.id);
                    DB.put(b.id, b.title); snapshots.put(b.id, b.title);
                }
        }
    }

    public static void main(String[] args) {
        Context pc = new Context();
        Book a = pc.find(1), b = pc.find(1);
        System.out.println("same object: " + (a == b));
        a.title = "Dune Messiah";                                     // no save() call
        pc.persist(new Book(3, "Dracula"));
        System.out.println("statements before the query: " + SQL.size());
        System.out.println("query result: " + pc.query("D"));
        pc.flush();                                                   // commit: nothing left to write
        SQL.forEach(s -> System.out.println("  " + s));
    }
}
```

```text title="Output"
same object: true
statements before the query: 1
query result: [Dune Messiah, Dracula]
  select ... from book where id=1
  insert into book values (3, 'Dracula')
  update book set title='Dune Messiah' where id=1
  select ... from book where title like 'D%'
```

## Observed on Hibernate 7.4

**Identity map.** Two `em.find(Book.class, 1L)` calls in one transaction returned the same instance (`a == b` was `true`) and ran **one** statement:

```text title="Observed (Hibernate 7.4.18, H2)"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
```

**Dirty checking.** `em.find(...)`, then `b.title = "renamed"`, then commit:

```text title="Observed (Hibernate 7.4.18, H2)"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
update book set author_id=?,title=? where id=?
```

Note the UPDATE sets **every column**, not just the changed one: Hibernate reuses one prepared statement per entity. `@DynamicUpdate` writes only changed columns, useful for very wide tables or column-level conflicts, at the cost of statement reuse.

**Auto flush.** Change a title, then run a JPQL count on `Book` before committing:

```text title="Observed (Hibernate 7.4.18, H2)"
select b1_0.id,b1_0.author_id,b1_0.title from book b1_0 where b1_0.id=?
update book set author_id=?,title=? where id=?
select count(b1_0.id) from book b1_0 where b1_0.title='flushed-first'
```

The UPDATE ran **before** the query, so the query counted the change. Flush is not commit: the transaction could still roll back. Native SQL queries are a weaker case: Hibernate cannot always tell which tables they touch, so flush explicitly before native queries that must see pending changes.

## persist, merge and getReference

| Call | Does | SQL |
|---|---|---|
| `persist(e)` | makes a **new** object managed | INSERT at flush (or immediately for `IDENTITY` ids, see [mapping](02-mapping-entities-and-identifiers.md)) |
| `merge(e)` | copies state of a detached or new object onto a **managed copy** and returns the copy | SELECT to load the current row (unless already managed), then UPDATE or INSERT |
| `getReference(Author.class, id)` | returns a proxy without querying | none until a non-id property is used |
| `remove(e)` | schedules deletion of a **managed** entity | DELETE at flush |
| `flush()` | writes pending changes now | as needed |
| `detach(e)` / `clear()` | stop tracking one / all | none |

Observed: merging a detached `Book` returned a **different instance**; the detached object stayed unmanaged (`em.contains(detached)` was `false`), and Hibernate ran a SELECT (joining reviews, because the reviews collection cascades merge) and then an UPDATE. Keep using the **returned** object after `merge`.

`getReference` is the right way to set a foreign key without loading the parent:

```java
Book b = new Book("by-reference", em.getReference(Author.class, 1L));
em.persist(b);
```

```text title="Observed (Hibernate 7.4.18, H2)"
getReference statements: 0
insert into book (author_id,title,id) values (?,?,?)
```

## Hibernate 7 removed the old Session methods

`Session.save()`, `update()`, `saveOrUpdate()`, `delete()` and `load()` were deprecated in Hibernate 6 and **removed in 7.0** (checked against the 7.4.18 `Session` class). Use the JPA methods: `persist`, `merge`, `remove`, `getReference`, `find`.

## Common mistakes

- Calling `save()`/`merge()` on an already managed entity "to be safe": it does nothing useful and may add queries.
- Ignoring `merge`'s return value and continuing to modify the detached object.
- Expecting changes to a detached entity to be saved.
- Long-lived persistence contexts in batch jobs without `flush()` and `clear()`.
- Native queries that must see pending changes without an explicit flush.

## Interview questions

??? question "What is the persistence context?"
    The set of managed entities owned by an EntityManager: an identity map from type and id to one object, plus loaded-state snapshots used for dirty checking. It guarantees one object per row per context and defers writes until flush.

??? question "How does Hibernate know what to update if you never call save?"
    At flush it compares each managed entity's current state with the snapshot taken at load (dirty checking) and issues UPDATEs for changed entities. Bytecode enhancement can track changes instead of comparing.

??? question "persist versus merge?"
    persist makes the given new object managed and fails for detached ones; merge copies state onto a managed instance (loading it if needed) and returns that instance, leaving the argument detached.

??? question "When does Hibernate flush?"
    Before commit, when flush() is called, and (in the default AUTO mode) before executing a query whose results could be affected by pending changes.

## Exercises

1. Extend `MiniPersistenceContext` with `remove` and a `clear()` that discards pending changes. What happens to an edit made before `clear()`?
2. Predict the SQL for: find book 1, change its title, change it back, commit.

## Summary

The persistence context is an identity map plus snapshots: one object per row, writes deferred to flush, changes found by dirty checking, and queries preceded by an automatic flush. Entities move between transient, managed, detached and removed. Use persist for new objects, the return value of merge for detached ones, and getReference to set foreign keys without queries. Hibernate 7 removed the old save and update methods.
