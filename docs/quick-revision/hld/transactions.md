---
level: Senior
objectives:
  - Compare 2PC and sagas
  - Explain the outbox pattern and CDC
related: [hld/09-distributed-transactions/index.md, hld/09-distributed-transactions/outbox-cdc.md, hld/09-distributed-transactions/cqrs-event-sourcing.md]
refs: [sagas, saga-ms, outbox-ms, debezium]
---
# Distributed transactions in eight minutes

## 2PC

Prepare (participants vote yes and hold locks) → commit. If the coordinator dies after "yes", participants are **in doubt** and block. Fine inside a distributed database whose coordinator and participants are replicated by consensus; poor across independent services.

## Saga

Local transactions with **compensations**. Compensation is semantic (refund), not rollback.

| Step type | Example | Rule |
|---|---|---|
| Compensatable | reserve stock | early |
| Pivot | capture payment | point of no return |
| Retriable | send confirmation | after the pivot, retry until success |

- Choreography (events) for short flows; orchestration (a state machine that persists before each step) for complex ones.
- No isolation: use pending states (semantic locks), commutative updates, and handle compensations arriving before actions.

## Outbox

```mermaid
flowchart LR
    S["service"] --> T["one transaction: business row + outbox row"]
    T --> R["relay: polling or CDC"] --> K["broker"] --> C["idempotent consumer"]
```

Solves the dual-write problem (DB commit and message send cannot be atomic). Relay gives at least once; consumers dedupe. CDC: watch replication slots that nobody reads.

## CQRS and event sourcing

CQRS: separate read and write models, in degrees (classes → views → replicas → separate stores). Event sourcing: store events, derive state; great for ledgers and audit, costly for CRUD. Events are forever: plan schema evolution and GDPR (crypto-shredding).

## Rapid-fire questions

??? question "Payment timed out in a saga. Compensate?"
    Not yet: the result is unknown. Query status or retry with the same idempotency key first.

??? question "Why not send to Kafka after commit in the same method?"
    A crash between commit and send loses the event. Outbox makes it part of the commit.
