---
level: Intermediate
priority: critical
summary: Turning requirements into classes, choosing entities, value objects and services, relationships, class and sequence diagrams, and modelling state with enums and sealed types.
objectives:
  - Derive classes and responsibilities from a problem statement
  - Choose between entities, value objects, services and enums
  - Draw a class diagram and a sequence diagram that explain the design
related: [lld/01-foundations/01-solid-principles.md, lld/02-problems/index.md, core-java/03-oop/object-contracts.md]
refs: [ddd-fowler, mermaid-class]
---
# Object modelling

## From words to classes

A quick, reliable technique: read the requirements and mark

- **nouns** as candidate classes or attributes (*ticket*, *spot*, *vehicle*, *fee*);
- **verbs** as candidate methods or services (*park*, *pay*, *exit*);
- **rules** as candidate strategies or validations (*large vehicles need large spots*, *hourly pricing*);
- **states** as candidate enums or state objects (*spot free or occupied*, *ticket active or paid*).

Then discard nouns that are only attributes (a *colour* is a field, not a class) and merge synonyms.

## Kinds of objects

| Kind | Identity | Mutability | Example |
|---|---|---|---|
| **Entity** | has an id that persists through changes | mutable state | `Ticket`, `Account`, `Elevator` |
| **Value object** | defined by its values; equal if values are equal | immutable (records) | `Money`, `TimeRange`, `SeatId` |
| **Service** | stateless operation spanning objects | none | `PricingService`, `PaymentProcessor` |
| **Enum** | fixed set of constants | none | `VehicleSize`, `Direction` |
| **Repository** | stores and finds entities | — | `TicketRepository` |

Value objects remove whole classes of bugs: `Money` with a currency cannot be added to a different currency by accident, and `record SeatId(int row, int col)` cannot be confused with two loose ints.

```java
record Money(long cents, String currency) {
    Money { if (cents < 0) throw new IllegalArgumentException("negative"); }
    Money plus(Money o) {
        if (!currency.equals(o.currency)) throw new IllegalArgumentException("currency mismatch");
        return new Money(cents + o.cents, currency);
    }
}
```

## Relationships

| Relationship | Meaning | In code |
|---|---|---|
| Association | uses or knows about | field or parameter |
| Aggregation | has, parts can live alone | `ParkingLot` has `Level`s |
| Composition | owns, parts die with the whole | `Order` owns its `OrderLine`s |
| Inheritance | is a | `extends`, `implements` |
| Dependency | uses temporarily | method parameter |

## Class diagram

```mermaid
classDiagram
    class ParkingLot {
        +park(Vehicle) Ticket
        +exit(Ticket) Money
    }
    class Level
    class Spot {
        +SpotSize size
        +boolean free
    }
    class Ticket {
        +String id
        +Instant entry
    }
    class Vehicle
    class PricingStrategy {
        <<interface>>
        +fee(Duration) Money
    }
    ParkingLot "1" *-- "many" Level
    Level "1" *-- "many" Spot
    ParkingLot --> PricingStrategy
    Ticket --> Spot
    Ticket --> Vehicle
```

Draw only what explains the design: the core classes, the key relationships and the main methods. A diagram with forty classes communicates nothing in an interview.

## Sequence diagram for the main flow

```mermaid
sequenceDiagram
    participant D as Driver
    participant L as ParkingLot
    participant A as SpotAllocator
    participant P as PricingStrategy
    D->>L: park(vehicle)
    L->>A: findSpot(vehicle size)
    A-->>L: spot L1-07
    L-->>D: ticket T-1
    D->>L: exit(ticket T-1)
    L->>P: fee(duration)
    P-->>L: amount
    L->>A: release(spot L1-07)
    L-->>D: amount due
```

## Modelling state

When behaviour depends on state, make the states explicit. Small fixed lifecycles: an `enum` plus a transition table. Behaviour that differs per state: the **state pattern** (see [vending machine](../02-problems/05-vending-machine.md)). With Java 21+, **sealed interfaces and records** model states that carry different data, and `switch` pattern matching checks every case:

```java
sealed interface PaymentState permits Pending, Authorised, Failed {}
record Pending() implements PaymentState {}
record Authorised(String authCode) implements PaymentState {}
record Failed(String reason) implements PaymentState {}

String describe(PaymentState s) {
    return switch (s) {
        case Pending p -> "waiting";
        case Authorised a -> "ok " + a.authCode();
        case Failed f -> "failed: " + f.reason();
    };
}
```

## Common mistakes

- God classes (`ParkingLotManager` doing everything).
- Anaemic models: entities with only getters and setters while all logic lives in services.
- Primitive obsession: `String` for every id and `double` for money.
- Inheritance for code reuse where there is no true is-a relationship.

## Interview questions

??? question "Entity or value object?"
    If two instances with the same values are interchangeable, it is a value object: make it an immutable record with value equality. If it has a lifecycle and identity that persists while attributes change, it is an entity with an id. **Follow-up:** "Why does it matter?" Value objects can be shared, cached and used as map keys safely; entities need identity-based equality and careful mutation.

## Summary

Find candidate classes from nouns, methods from verbs, strategies from rules and states from lifecycles. Distinguish entities, value objects, services and enums, keep relationships explicit, draw a small class diagram plus one sequence diagram for the main flow, and model state explicitly.
