---
level: Staff
objectives:
  - Decide when separate read and write models pay off
  - Explain event sourcing, snapshots and schema evolution
  - Name the operational costs before adopting either
prereqs: [hld/09-distributed-transactions/outbox-cdc.md]
related: [hld/08-messaging/index.md, hld/14-famous-system-designs/banking.md]
refs: [cqrs, es-fowler, azure-patterns]
---
# CQRS and event sourcing

## Why separate reading and writing

Writing wants small, normalized, protected aggregates. Reading wants flat, joined, sorted data. In a single model, each disturbs the other: more indexes slow writes, normalization slows reads. **CQRS** (command query responsibility segregation) allows two models.

```mermaid
flowchart LR
    U["user"] -->|command| W["write model: rules, transactions"]
    W --> DB[("source of truth")]
    DB -->|"outbox or CDC"| P["projections"]
    P --> S[("search index")]
    P --> L[("list view by customer")]
    P --> A[("analytics")]
    U -->|query| S
    U -->|query| L
```

### Levels, from cheap to expensive

1. Separate classes for commands and queries, same database. Nearly free.
2. SQL views or materialized views.
3. Read replicas.
4. Separate read stores through events.

Stop at the level that solves your problem. Level 4 brings eventual consistency, projections to operate and rebuilds. It pays if read and write load differ strongly, or if queries need another type of store (text search, geo).

### Handling delay

- Return the result of the command and let the client show it at once.
- Return a version, and let the query wait until the projection has reached it (with a limit).
- Say so in the interface: "Your change will be visible shortly".

## Event sourcing

You store not the current state but the **sequence of events** that led to it. State is a fold over events.

```java title="Account.java"
import java.util.*;

public class Account {
    sealed interface Event permits Opened, Deposited, Withdrawn {}
    record Opened(String owner) implements Event {}
    record Deposited(long minor) implements Event {}
    record Withdrawn(long minor) implements Event {}
    record State(String owner, long balance, int version) {
        static State empty() { return new State(null, 0, 0); }
        State apply(Event e) {
            return switch (e) {
                case Opened o -> new State(o.owner(), 0, version + 1);
                case Deposited d -> new State(owner, balance + d.minor(), version + 1);
                case Withdrawn w -> new State(owner, balance - w.minor(), version + 1);
            };
        }
    }
    static List<Event> withdraw(State s, long minor) {          // decide: rules, no side effects
        if (minor > s.balance()) throw new IllegalStateException("insufficient funds");
        return List.of(new Withdrawn(minor));
    }
    static State replay(List<Event> events) {
        State s = State.empty();
        for (Event e : events) s = s.apply(e);
        return s;
    }
    public static void main(String[] args) {
        var log = new ArrayList<Event>(List.of(new Opened("asha"), new Deposited(500)));
        log.addAll(withdraw(replay(log), 120));
        System.out.println(replay(log));
        System.out.println("after two events: " + replay(log.subList(0, 2)).balance());
    }
}
```

```text title="Output"
State[owner=asha, balance=380, version=3]
after two events: 500
```

**Concurrency**: append with expected version; a unique index on `(stream_id, version)` rejects the second writer.

**Snapshots** avoid reading thousands of events: save the state every n events and replay only the rest. They are a cache and can be thrown away.

### What you gain

Complete history (audit), state at any time, new projections from old data, and natural events for integration.

### What you pay

- **Events are for ever.** Their schema must remain readable after ten years. Convert old versions on reading (*upcasting*).
- **Deletion under GDPR** contradicts an immutable log. Keep personal data outside, or encrypt per person and destroy the key (*crypto-shredding*).
- Simple questions ("all accounts under 100") need a projection.
- Repairing means compensating events, not `UPDATE`.
- Rebuilding large projections takes hours. Build the new one beside the old and switch.

### When

Good: accounting, trading, insurance, processes where the *history is the business*. Bad: user profiles, catalogues, CRUD. Apply it to **individual** aggregates, not to the entire system.

CQRS and event sourcing are independent. Event sourcing practically requires CQRS; CQRS does not need event sourcing. And an **audit table** often meets the actual wish at a tenth of the cost.

## Engineering scenario

A team introduced event sourcing for everything, including addresses. After 18 months: 340 event types, projections lagging by minutes, three-day rebuilds. They kept it for the ledger and contracts, and turned the rest into ordinary tables with an outbox. The lesson was not "event sourcing is bad" but "it is a tool for parts where history counts".

## Interview questions

??? question "What is the difference between event sourcing and event-driven architecture?"
    Event-driven concerns communication *between* services. Event sourcing concerns storage *within* one. Internal events of event sourcing should not be published directly, otherwise you can never change them.

??? question "A projection had a bug for a month. What do you do?"
    Correct it, build a new version from the beginning into a new table, compare, switch. This is the great advantage, if the source is complete. Beware of projections with side effects: never send emails there.

??? question "Is a Kafka topic a suitable event store?"
    Limited. It lacks reading by single aggregate and appending with an expected version. Better a relational table or specialised store as source, and Kafka for distribution.

## Exercises

1. Extend the example with `Frozen` and the rule that frozen accounts permit no withdrawals. Where does the rule belong, in `withdraw` or `apply`?
2. Give one place in your system where level 1 or 2 of CQRS would help.

??? success "Solution to exercise 1"
    In `withdraw`. `apply` must never fail: it describes what *has happened*. If rules change later, old events must still be replayable.

## Summary

CQRS separates models, in degrees. Event sourcing stores the history and makes state derivable. Both cost operational effort and delay. Use them where different needs or history justify it.
