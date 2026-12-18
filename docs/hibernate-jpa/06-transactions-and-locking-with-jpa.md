---
level: Senior
priority: critical
summary: Transactions and concurrency with JPA, how the persistence context, flush and commit relate to @Transactional, optimistic locking with @Version observed rejecting a lost update, retry design, pessimistic locks observed as SELECT FOR UPDATE, lock timeouts, and choosing between them with a runnable retry model.
objectives:
  - Use @Version to prevent lost updates and design retries
  - Apply pessimistic locks with timeouts where contention is high
  - Relate JPA operations to database transactions and isolation
related: [databases/06-transactions-isolation-and-mvcc.md, databases/07-locking-and-concurrency-control.md, spring-boot/06-transactions-and-data-access.md]
refs: [hibernate-guide, jakarta-persistence-32, pg-iso]
---
# Transactions and locking with JPA

## The layers

- The **database transaction** gives atomicity and isolation ([isolation and MVCC](../databases/06-transactions-isolation-and-mvcc.md)).
- The **persistence context** buffers changes and writes them at **flush**, normally just before commit.
- Spring's `@Transactional` opens both around a method (proxy rules, propagation and rollback rules are in [Spring transactions](../spring-boot/06-transactions-and-data-access.md)).

Two consequences: SQL errors such as constraint violations often surface **at commit**, outside your method's try/catch, so call `flush()` inside the method when you need to handle them there. And a read-only transaction (`@Transactional(readOnly = true)`) lets Spring and Hibernate skip dirty checking and snapshots for loaded entities.

## Optimistic locking with @Version

The read-modify-write race from the [databases course](../databases/06-transactions-isolation-and-mvcc.md#the-lost-update-one-engine-allows-it-the-other-refuses) disappears with a version column:

```java
@Entity class Account { @Id Long id; long balance; @Version int version; }
```

Two persistence contexts load the same account, both add money, both commit:

```text title="Observed (Hibernate 7.4.18, H2)"
both read version 0 balance 100
select a1_0.id,a1_0.balance,a1_0.version from account a1_0 where a1_0.id=?
select a1_0.id,a1_0.balance,a1_0.version from account a1_0 where a1_0.id=?
update account set balance=?,version=? where id=? and version=?      <- first: 1 row, version becomes 1
update account set balance=?,version=? where id=? and version=?      <- second: 0 rows
second commit: RollbackException caused by jakarta.persistence.OptimisticLockException
final balance 110, version 1
```

The second update matched 0 rows because the version had moved on, so Hibernate threw instead of silently overwriting (Spring translates it to `ObjectOptimisticLockingFailureException`). The +20 was not lost silently: it was **rejected**, and the application must decide what to do.

## Designing the retry

```java title="OptimisticRetry.java"
import java.util.*;

public class OptimisticRetry {
    record Row(long balance, int version) {}
    static Row db = new Row(100, 0);
    static int updates;

    // UPDATE account SET balance = ?, version = version + 1 WHERE id = 1 AND version = ?
    static boolean update(long newBalance, int expectedVersion) {
        updates++;
        if (db.version() != expectedVersion) return false;
        db = new Row(newBalance, expectedVersion + 1);
        return true;
    }

    public static void main(String[] args) {
        // Interleave two deposits: both read before either writes.
        Row a = db, b = db;
        System.out.println("A and B read " + a);
        System.out.println("A writes +10: " + update(a.balance() + 10, a.version()));
        boolean ok = update(b.balance() + 20, b.version());
        System.out.println("B writes +20: " + ok + "  (version moved on)");

        int attempts = 1;
        while (!ok && attempts < 3) {                    // retry the WHOLE unit: re-read, re-apply, re-write
            attempts++;
            Row fresh = db;
            ok = update(fresh.balance() + 20, fresh.version());
            System.out.println("B retry " + attempts + " after re-reading " + fresh + ": " + ok);
        }
        System.out.println("final " + db + ", update statements " + updates);

        List<String> rules = List.of(
            "retry only idempotent units of work, re-reading state each time",
            "bound the attempts and add jittered backoff",
            "retry outside the @Transactional method, so each attempt gets a new transaction",
            "surface a conflict to the user when their input was based on stale data");
        rules.forEach(r -> System.out.println("- " + r));
    }
}
```

```text title="Output"
A and B read Row[balance=100, version=0]
A writes +10: true
B writes +20: false  (version moved on)
B retry 2 after re-reading Row[balance=110, version=1]: true
final Row[balance=130, version=2], update statements 3
- retry only idempotent units of work, re-reading state each time
- bound the attempts and add jittered backoff
- retry outside the @Transactional method, so each attempt gets a new transaction
- surface a conflict to the user when their input was based on stale data
```

In Spring, a retry must wrap the **transactional method from outside** (a new transaction and persistence context per attempt); retrying inside the same transaction reuses the stale managed entity. For web forms, carry the version to the client and back, so an edit based on an old page is rejected rather than retried blindly.

## Pessimistic locking

```java
Account acc = em.find(Account.class, 1L, LockModeType.PESSIMISTIC_WRITE);
```

```text title="Observed (Hibernate 7.4.18, H2)"
select a1_0.id,a1_0.balance,a1_0.version from account a1_0 where a1_0.id=? for update
```

| Lock mode | SQL (typical) |
|---|---|
| `PESSIMISTIC_WRITE` | `SELECT ... FOR UPDATE` |
| `PESSIMISTIC_READ` | `SELECT ... FOR SHARE` where supported |
| `OPTIMISTIC_FORCE_INCREMENT` | increments the version even without changes (lock a parent when children change) |

Always set a timeout (`jakarta.persistence.lock.timeout` hint, in milliseconds; 0 means NOWAIT on databases that support it), keep the transaction short, and lock rows in a consistent order to avoid deadlocks ([locking](../databases/07-locking-and-concurrency-control.md#deadlocks)). Spring Data: `@Lock(LockModeType.PESSIMISTIC_WRITE)` on a repository method.

## Choosing

| Situation | Choice |
|---|---|
| low contention, user edits forms | `@Version` with conflict message |
| high contention on a counter or stock level | atomic `UPDATE ... SET qty = qty - 1 WHERE id = ? AND qty > 0` (a bulk JPQL or native update) |
| must read, decide and write one hot row | `PESSIMISTIC_WRITE` with a timeout |
| work queue | native `SELECT ... FOR UPDATE SKIP LOCKED` |
| invariant across rows | lock a common parent (`OPTIMISTIC_FORCE_INCREMENT` or pessimistic), or Serializable with retries |

## Common mistakes

- No `@Version` on entities edited concurrently.
- Catching the optimistic exception inside the same transaction and continuing.
- Retrying non-idempotent work (sending an email inside the retried unit).
- Pessimistic locks without timeouts, held across remote calls.
- Expecting `@Version` to protect bulk JPQL updates.

## Interview questions

??? question "How does @Version prevent lost updates?"
    Each UPDATE includes WHERE version = the loaded version and increments it. If another transaction changed the row first, 0 rows match and Hibernate throws OptimisticLockException instead of overwriting.

??? question "Where should a retry for optimistic lock failures live?"
    Outside the transactional method, so each attempt starts a new transaction and re-reads current state; bounded with backoff, and only for idempotent units of work.

??? question "Optimistic or pessimistic locking?"
    Optimistic for low contention and long user think time; pessimistic with a timeout for short, high-contention read-decide-write sections; atomic SQL updates when the logic fits in one statement.

## Exercises

1. Extend `OptimisticRetry` to run three deposits that all read version 0. How many update statements run in total?
2. Design the stock decrement for a flash sale without pessimistic locks.

## Summary

The persistence context writes at flush inside the database transaction, so errors can surface at commit. @Version turns lost updates into OptimisticLockException (observed), which a bounded retry outside the transaction or a user-facing conflict must handle. Pessimistic modes map to SELECT FOR UPDATE and need timeouts and consistent ordering; atomic updates often beat both.
