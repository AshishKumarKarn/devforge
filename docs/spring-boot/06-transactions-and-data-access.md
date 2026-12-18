---
level: Senior
priority: critical
summary: Declarative transactions in depth, propagation (REQUIRED, REQUIRES_NEW, NESTED and others), rollback-only and UnexpectedRollbackException, isolation and read-only, transaction boundaries with remote calls and events, Spring Data repositories, open-in-view, and the N+1 problem, with a runnable propagation model.
objectives:
  - Choose propagation and rollback rules and predict what commits
  - Keep transactions short and free of remote calls, using events after commit
  - Avoid open-in-view and N+1 pitfalls with Spring Data JPA
related: [spring-boot/02-aop-and-proxies.md, hld/00-foundations/11-transactions/index.md, hld/00-foundations/18-microservice-data-patterns/index.md]
refs: [framework-tx-annotations, framework-tx-propagation, boot-data-sql]
---
# Transactions and data access

## Declarative transactions

`@Transactional` on a public method of a Spring bean asks the transaction proxy (see [AOP and proxies](02-aop-and-proxies.md)) to open a transaction before the call and commit or roll back after it. Defaults:

| Attribute | Default | Meaning |
|---|---|---|
| `propagation` | `REQUIRED` | join the current transaction or start one |
| `isolation` | `DEFAULT` | the database's default (PostgreSQL: read committed; MySQL InnoDB: repeatable read) |
| `readOnly` | `false` | `true` is a hint: the JPA provider skips dirty checking, some drivers route to replicas |
| `timeout` | none | seconds before the transaction is rolled back |
| rollback | `RuntimeException` and `Error` | checked exceptions **commit** unless `rollbackFor` is set |

Put `@Transactional` on **service** methods that form one business operation, not on controllers or repositories individually.

## Propagation

| Propagation | Existing transaction | No transaction |
|---|---|---|
| **REQUIRED** | join it | start one |
| **REQUIRES_NEW** | **suspend** it and start an independent one | start one |
| NESTED | savepoint inside it (rolls back to the savepoint only) | start one |
| SUPPORTS | join it | run without |
| NOT_SUPPORTED | suspend it, run without | run without |
| MANDATORY | join it | throw |
| NEVER | throw | run without |

Two behaviours cause most surprises:

1. **REQUIRES_NEW** commits independently: an audit record written in it survives when the outer transaction rolls back. It also holds a **second connection** while the first is suspended, which can exhaust the pool under load.
2. When an inner **REQUIRED** method throws a runtime exception, the **shared** transaction is marked **rollback-only**, even if the outer method catches the exception. The outer commit then fails with `UnexpectedRollbackException`.

```java title="PropagationDemo.java"
import java.util.*;

public class PropagationDemo {
    enum Propagation { REQUIRED, REQUIRES_NEW }
    static final class Tx { final int id; boolean rollbackOnly; final List<String> writes = new ArrayList<>(); Tx(int id) { this.id = id; } }

    static final List<String> database = new ArrayList<>();
    static final Deque<Tx> active = new ArrayDeque<>();
    static int nextId = 1;

    interface Work { void run() throws Exception; }

    static void transactional(String method, Propagation p, Work work) throws Exception {
        boolean newTx = p == Propagation.REQUIRES_NEW || active.isEmpty();
        if (newTx) {
            if (!active.isEmpty()) System.out.println("    suspend tx" + active.peek().id);
            active.push(new Tx(nextId++));
            System.out.println("    begin tx" + active.peek().id + " for " + method);
        } else System.out.println("    " + method + " joins tx" + active.peek().id);
        Tx tx = active.peek();
        try {
            work.run();
        } catch (RuntimeException e) {
            tx.rollbackOnly = true;                       // runtime exception: mark the (shared) transaction
            if (newTx) finish(tx);
            throw e;
        }
        if (newTx) {
            finish(tx);
            if (tx.rollbackOnly)                          // completed normally, but someone marked it: fail loudly
                throw new IllegalStateException("UnexpectedRollbackException: transaction silently rolled back because it was marked rollback-only");
        }
    }

    static void finish(Tx tx) {
        active.pop();
        if (tx.rollbackOnly) System.out.println("    rollback tx" + tx.id + " " + tx.writes);
        else { database.addAll(tx.writes); System.out.println("    commit tx" + tx.id + " " + tx.writes); }
        if (!active.isEmpty()) System.out.println("    resume tx" + active.peek().id);
    }

    static void write(String row) { active.peek().writes.add(row); }

    public static void main(String[] args) {
        System.out.println("1) placeOrder (REQUIRED) calls audit.log (REQUIRES_NEW), then fails");
        try {
            transactional("placeOrder", Propagation.REQUIRED, () -> {
                write("order#1");
                transactional("audit.log", Propagation.REQUIRES_NEW, () -> write("audit: order#1 attempted"));
                throw new IllegalStateException("payment declined");
            });
        } catch (Exception e) { System.out.println("    caller sees: " + e.getMessage()); }
        System.out.println("    database = " + database);

        database.clear();
        System.out.println("\n2) placeOrder (REQUIRED) catches a failure from inventory.reserve (REQUIRED)");
        try {
            transactional("placeOrder", Propagation.REQUIRED, () -> {
                write("order#2");
                try {
                    transactional("inventory.reserve", Propagation.REQUIRED, () -> { throw new IllegalStateException("out of stock"); });
                } catch (IllegalStateException e) {
                    System.out.println("    placeOrder catches '" + e.getMessage() + "' and carries on");
                }
                write("order#2 status=BACKORDER");
            });
        } catch (Exception e) { System.out.println("    caller sees: " + e.getMessage()); }
        System.out.println("    database = " + database);
    }
}
```

```text title="Output"
1) placeOrder (REQUIRED) calls audit.log (REQUIRES_NEW), then fails
    begin tx1 for placeOrder
    suspend tx1
    begin tx2 for audit.log
    commit tx2 [audit: order#1 attempted]
    resume tx1
    rollback tx1 [order#1]
    caller sees: payment declined
    database = [audit: order#1 attempted]

2) placeOrder (REQUIRED) catches a failure from inventory.reserve (REQUIRED)
    begin tx3 for placeOrder
    inventory.reserve joins tx3
    placeOrder catches 'out of stock' and carries on
    rollback tx3 [order#2, order#2 status=BACKORDER]
    caller sees: UnexpectedRollbackException: transaction silently rolled back because it was marked rollback-only
    database = []
```

Scenario 2 surprises many engineers: catching the exception does not undo the rollback-only mark. If the inner operation's failure is expected and recoverable, give it its own boundary (`REQUIRES_NEW` or `NESTED`), validate before calling it, or let it return a result instead of throwing.

## Keep transactions short

A transaction holds a database connection and often row locks until it ends. Never keep one open across:

- **remote calls** (HTTP, gRPC): a slow dependency then exhausts the connection pool;
- user think time or long computations;
- **message publishing**: a message sent before commit announces data that may roll back.

Publish side effects **after commit**: `@TransactionalEventListener(phase = AFTER_COMMIT)` for in-process reactions, and the [transactional outbox](../hld/00-foundations/18-microservice-data-patterns/index.md) for messages that must not be lost.

```java
@Service
class OrderService {
    private final OrderRepository orders;
    private final ApplicationEventPublisher events;

    OrderService(OrderRepository orders, ApplicationEventPublisher events) { this.orders = orders; this.events = events; }

    @Transactional
    public Order place(CreateOrder cmd) {
        Order order = orders.save(Order.from(cmd));
        events.publishEvent(new OrderPlaced(order.getId()));     // delivered only if the transaction commits
        return order;
    }
}

@Component
class ConfirmationMailer {
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    void on(OrderPlaced event) { /* send e-mail */ }
}
```

## Spring Data repositories

```java
interface OrderRepository extends JpaRepository<Order, Long> {
    List<Order> findByCustomerIdAndStatus(String customerId, Status status);   // derived query

    @Query("select o from Order o join fetch o.lines where o.id = :id")
    Optional<Order> findWithLines(@Param("id") long id);                        // explicit fetch join

    @EntityGraph(attributePaths = "lines")
    List<Order> findTop50ByStatusOrderByCreatedAtDesc(Status status);

    Page<OrderSummary> findByCustomerId(String customerId, Pageable page);      // projection + paging
}
```

Spring Data generates the implementation from method names and annotations. Repository methods are transactional (read-only for queries) by default, but business operations should still define their own boundary in a service.

## Two JPA pitfalls every Spring developer must know

**N+1 queries**: loading 50 orders and then touching `order.getLines()` for each runs 1 + 50 queries. Fix with fetch joins, entity graphs, batch fetching, or DTO projections; detect it by logging SQL counts in tests.

**Open-in-view**: Boot registers `OpenEntityManagerInViewInterceptor` by default (`spring.jpa.open-in-view=true`) and logs a warning at startup. It keeps the persistence context open until the view is rendered, so lazy loading "works" in controllers and JSON serialisation, but it hides N+1 queries and holds a database connection for the whole request. Set `spring.jpa.open-in-view=false` and load what each use case needs inside the service transaction.

The planned Hibernate and JPA course covers the persistence context, flushing, locking and batching in depth.

## Engineering scenario

A checkout method annotated `@Transactional` reserved stock, called a payment provider over HTTP, then saved the order. During a payment-provider slowdown, each checkout held a connection for up to 30 seconds; the pool of 20 connections was exhausted and even product pages failed. The team split it: a short transaction to create the order in `PENDING` and reserve stock, the payment call outside any transaction, and a second short transaction to confirm or release; an outbox event triggered fulfilment.

## Common mistakes

- Remote calls or message publishing inside transactions.
- Expecting checked exceptions to roll back.
- Catching an inner runtime exception and expecting the outer transaction to commit.
- `REQUIRES_NEW` everywhere, doubling connection usage.
- Leaving open-in-view on and serialising entities in controllers.

## Interview questions

??? question "What is the difference between REQUIRED and REQUIRES_NEW?"
    REQUIRED joins an existing transaction or creates one; REQUIRES_NEW suspends the current one and runs in a separate transaction that commits or rolls back independently, using a second connection.

??? question "What causes UnexpectedRollbackException?"
    An inner method in the same transaction threw a runtime exception, marking the transaction rollback-only; the outer method caught it and tried to commit. Spring rolls back and throws to make the silent rollback visible.

??? question "Why should you not call an external API inside a transaction?"
    It holds a connection and locks for the duration of the call; slow dependencies exhaust the pool and cause contention. Also, the call cannot be rolled back. Split into short transactions and use after-commit events or an outbox.

??? question "What is open-in-view and why disable it?"
    It keeps the JPA session open for the whole web request so lazy loading works in the view. It hides N+1 queries and holds connections longer; with it disabled, services must load the data each use case needs.

## Exercises

1. In `PropagationDemo`, make `inventory.reserve` use `REQUIRES_NEW`. What does scenario 2 print now, and what is committed?
2. Design the checkout in the engineering scenario as three steps with their transaction boundaries and failure handling.

## Summary

`@Transactional` defaults to REQUIRED, the database's isolation and rollback on unchecked exceptions only. REQUIRES_NEW commits independently on a second connection; a runtime exception inside a shared transaction marks it rollback-only and leads to `UnexpectedRollbackException` if caught and committed. Keep transactions short, never span remote calls, and publish side effects after commit or through an outbox. Use Spring Data with explicit fetching, disable open-in-view, and watch for N+1 queries.
