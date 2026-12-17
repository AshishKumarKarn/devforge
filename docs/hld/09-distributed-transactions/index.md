---
level: Senior
priority: critical
objectives:
  - Explain two-phase commit and why it blocks
  - Design sagas with choreography or orchestration
  - Handle missing isolation in sagas
related: [hld/09-distributed-transactions/outbox-cdc.md, hld/09-distributed-transactions/cqrs-event-sourcing.md, hld/08-messaging/delivery-semantics.md, hld/07-distributed-systems/consensus.md]
refs: [sagas, saga-ms, azure-patterns, spanner]
---
# Distributed transactions: 2PC and sagas

## Why

In a monolith, `BEGIN ... COMMIT` covers order, stock and payment. Once each belongs to a different service with its own database, nothing covers all of them. If payment fails after stock was reserved, somebody must put things right.

**First ask whether you need it.** If two things must *always* change together, they may belong in one service. The cheapest distributed transaction is the one avoided by a better boundary.

## Two-phase commit

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant A as Database A
    participant B as Database B
    C->>A: prepare
    C->>B: prepare
    A-->>C: yes, locks held, durable
    B-->>C: yes, locks held, durable
    Note over C: decision written to log
    C->>A: commit
    C-xB: commit, coordinator crashes
    Note over B: in doubt: may neither commit nor abort, locks remain
```

After "yes", a participant has given up its freedom to decide. If the coordinator fails, it waits and **holds locks**. Further disadvantages: latency is that of the slowest, availability is the product of all, and most brokers and HTTP APIs do not take part.

2PC is not wrong. *Within* a database it works well (Spanner, CockroachDB), because participants and coordinator are themselves replicated by consensus. Between independently operated services it is usually unsuitable.

## Saga

A saga is a sequence of **local** transactions. Each commits at once. If a step fails, **compensating** transactions undo earlier ones semantically.

```mermaid
flowchart LR
    A["create order: PENDING"] --> B["reserve stock"] --> C["charge payment"] --> D["confirm order"]
    C -- fails --> B2["release stock"] --> A2["cancel order"]
```

Compensation is **not a rollback**. The world has seen the intermediate state. A charge is followed by a refund, with both visible on the statement; a sent email by an apology.

### Three types of step

1. **Compensatable**: can be reversed (reserve).
2. **Pivot**: the point of no return (capture payment).
3. **Retriable**: after the pivot, must succeed eventually, so retry until it does (confirm, send).

Arrange the steps so that whatever is most likely to fail comes early, and whatever is irreversible comes late.

### Choreography or orchestration

| | Choreography | Orchestration |
|---|---|---|
| Control | services react to events | a central process gives commands |
| Coupling | loose, but hidden | orchestrator knows all |
| Overview | spread over many services | in one place, with state |
| Suits | 2 to 4 steps, few branches | complex processes, timeouts, branches |
| Danger | cycles nobody has drawn | business logic concentrates there |

```mermaid
sequenceDiagram
    participant O as Order orchestrator
    participant S as Stock
    participant P as Payment
    O->>O: state = RESERVING, persisted
    O->>S: reserve(orderId)
    S-->>O: reserved
    O->>O: state = CHARGING
    O->>P: charge(orderId), idempotency key
    P-->>O: declined
    O->>O: state = COMPENSATING
    O->>S: release(orderId)
    S-->>O: released
    O->>O: state = CANCELLED
```

The orchestrator must persist its state **before** each step, so it can continue after a crash. Workflow engines such as Temporal, Camunda or AWS Step Functions do this for you.

## Missing isolation

Sagas have A, C and D, but no **I**. Others see intermediate states. Countermeasures:

| Problem | Remedy |
|---|---|
| Someone uses the reserved state | **semantic lock**: status `PENDING`, which others respect |
| Lost update between steps | check version, re-read before the pivot |
| Steps in any order | **commutative** operations: `add(10)` rather than `set(50)` |
| Compensation arrives before the action | store the compensation as "tombstone" and ignore the late action |

The last case does occur: a timeout triggers compensation while the original request is still on its way.

### TCC

*Try, Confirm, Cancel* makes reservations explicit: `try` reserves with expiry, `confirm` uses it, `cancel` releases. It suits seats, stock and credit limits. The expiry cleans up automatically if the orchestrator disappears.

## What if compensation fails?

Retry with backoff, indefinitely. It must therefore be idempotent and must not fail for business reasons. If it does, it goes to a list for manual handling with an alert. **Plan that path.** Reconciliation that compares both systems daily finds what everything else overlooked.

## Engineering scenario

A travel agency booked flight, hotel and car in parallel. If the car failed, the flight was cancelled, at a fee of 80 euros per case. The new order: check availability of all; reserve hotel and car (free cancellation); book the flight last, as the pivot. Compensation costs fell to nearly zero. *The order of steps is a business decision.*

## Interview questions

??? question "Saga or 2PC?"
    Saga between services: no locks held over the network, each service available on its own, brokers usable. The price is visible intermediate states and compensation logic. 2PC where all participants belong to one distributed database, or where a strict invariant permits no intermediate state.

??? question "Payment times out. Was the customer charged?"
    Unknown. Do **not** compensate blindly. Repeat with the same idempotency key, or query the status. Only when the result is certain, continue or compensate. If uncertain for long: show the order as "being checked" and let reconciliation decide.

??? question "How do you test sagas?"
    For each step, inject: failure before, failure after with lost response, duplicate, late response. Check after each run that the invariants hold (no stock reserved for cancelled orders). Property-based tests with random failures are worthwhile here.

## Exercises

1. Draw a saga for food delivery: payment, restaurant accepts, courier found. Which step is the pivot?
2. Write the state table of the orchestrator above, including timeouts.

## Summary

2PC blocks when the coordinator fails. Sagas commit locally and compensate semantically. Order the steps by reversibility, persist state before acting, respect pending states, and reconcile.
