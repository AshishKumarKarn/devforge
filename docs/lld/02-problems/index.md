---
level: Intermediate
priority: critical
summary: A 45-minute routine for machine-coding rounds, then classic problems solved end to end with runnable Java, each with extensions and follow-up questions.
objectives:
  - Run a machine-coding interview in a predictable sequence
  - Practise the most frequently asked LLD problems
---
# Machine-coding problems

## The 45-minute routine

```mermaid
flowchart LR
    R["1 requirements, 5 min"] --> E["2 entities and relationships, 5 min"]
    E --> I["3 interfaces and key flows, 5 min"]
    I --> C["4 code the core, 20 min"]
    C --> T["5 run a scenario, 5 min"]
    T --> X["6 extensions and concurrency, 5 min"]
```

1. **Requirements**: list functional requirements, then cut to a core you can finish ("park and exit with hourly pricing; reservations later"). Ask about scale only where it changes the design (concurrency, number of objects).
2. **Entities**: nouns to classes, enums for fixed sets, records for value objects ([modelling](../01-foundations/02-object-modelling.md)).
3. **Interfaces**: where will variation come from? Those become strategies (pricing, allocation, scheduling). Sketch the main method signatures.
4. **Code the core** top-down: the public API first, then the pieces. Keep `main` runnable early.
5. **Run a scenario** in `main` that shows the happy path and one edge case.
6. **Extend**: explain how a new requirement fits (new class, not edits) and how the design behaves with concurrent callers ([concurrency in LLD](../01-foundations/04-concurrency-in-lld.md)).

## Problem list

| Problem | Main ideas |
|---|---|
| [Parking lot](01-parking-lot.md) | allocation strategy, pricing strategy, per-spot concurrency |
| [LRU cache](02-lru-cache.md) | hash map plus doubly linked list, O(1) operations, thread safety |
| [Rate limiter](03-rate-limiter.md) | token bucket and sliding window, per-key state, injectable clock |
| [Elevator system](04-elevator-system.md) | state, scheduling strategy (LOOK), simulation |
| [Vending machine](05-vending-machine.md) | state pattern, change-making |
| [Splitwise](06-splitwise.md) | split strategies, balances, debt simplification |
| [Movie ticket booking](07-movie-ticket-booking.md) | seat holds with expiry, atomic multi-seat booking |

<!-- topic-map -->
