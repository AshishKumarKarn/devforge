---
level: Senior
summary: Multi-leader replication across regions and devices, write conflicts, and strategies to avoid or resolve them.
objectives:
  - Explain when multi-leader replication is worth its complexity
  - Detect and resolve write conflicts with LWW, merges, CRDTs or application logic
  - Describe replication topologies between leaders
prereqs: [hld/00-foundations/07-replication/01-replication-overview.md]
related: [hld/00-foundations/09-time-and-ordering/03-logical-clocks.md, hld/02-scalability-reliability/availability-dr.md]
refs: [ddia, dynamo, ddb-cons]
---
# Multi-leader replication and write conflicts

## When it is used

Each of several leaders accepts writes and replicates them asynchronously to the others.

| Use case | Why multi-leader |
|---|---|
| **Multiple regions** | users write to their local region with low latency; each region survives the loss of the others |
| **Offline clients** | each device (phone, laptop) is a leader for its local copy; changes sync when online (calendars, notes) |
| **Collaborative editing** | each user's edits apply locally first and are merged |

## Conflicts

Two leaders accept different writes to the same data at the same time. Neither knows about the other until replication runs.

```mermaid
sequenceDiagram
    participant U1 as User in EU
    participant EU as Leader EU
    participant US as Leader US
    participant U2 as User in US
    U1->>EU: title = "Q3 plan"
    U2->>US: title = "Q3 roadmap"
    EU->>US: replicate "Q3 plan"
    US->>EU: replicate "Q3 roadmap"
    Note over EU,US: conflict, both must converge to the same value
```

## Strategies

| Strategy | How | Pros | Cons |
|---|---|---|---|
| **Avoid conflicts** | route all writes for a given record to one "home" leader (per user, per tenant) | simplest; no merging | home region down means those records are unwritable or must fail over |
| **Last write wins (LWW)** | highest timestamp (or replica ID) wins | simple, converges | **silently loses writes**; depends on clocks |
| **Merge values** | combine both (concatenate, union of sets) | no loss | may not make sense for every type |
| **Keep siblings** | store all concurrent versions, let the application or user resolve on next read | no loss, explicit | application complexity (Riak siblings, Dynamo's shopping cart) |
| **CRDTs** | data types designed so concurrent updates always merge deterministically: counters, sets, maps, sequences | automatic, no loss | limited operations, metadata overhead |
| **Operational transformation** | transform concurrent edits against each other (Google Docs style) | real-time text editing | complex; usually with a central server |
| **Custom handler** | application code invoked on conflict | domain-correct | must be correct, deterministic and tested |

**Detecting** conflicts requires knowing that two writes were **concurrent** rather than one after another. Version vectors do this precisely; see [logical clocks](../09-time-and-ordering/03-logical-clocks.md).

## Topologies between leaders

| Topology | Description | Issue |
|---|---|---|
| All-to-all | every leader sends to every other | messages can arrive out of order: an update before the insert it modifies |
| Ring | each leader forwards to the next | one failed node breaks the ring |
| Star | a central leader forwards to the others | central node is a bottleneck and single point |

Each write carries the IDs of the leaders that have processed it, to avoid infinite loops.

## Engineering scenario

A global SaaS tool used multi-leader replication across three regions with LWW. Two administrators changed the same team's permissions at the same time from different continents; one change was silently lost, and a removed employee kept access for a week. Permissions were moved to a single home region per tenant (conflict avoidance), while comments and reactions stayed multi-leader with CRDT-style merges.

## Common mistakes

- Choosing multi-leader for availability and then using LWW on data where losing a write matters.
- Auto-increment IDs on multiple leaders (use UUIDs, or per-leader ranges).
- Assuming conflicts are rare enough to ignore: at scale, rare happens daily.
- Constraints (uniqueness, balances) cannot be enforced across leaders without coordination.

## Interview questions

??? question "When would you use multi-leader replication, and what is the main difficulty?"
    For local writes in multiple regions, offline-capable clients or collaborative editing. The main difficulty is write conflicts: detecting concurrent writes and resolving them without losing data. **Follow-up:** "How would you avoid conflicts?" Give each record a home leader for writes.

??? question "Why is last-write-wins dangerous?"
    It discards all but one concurrent write without telling anyone, and "last" depends on clocks that may be skewed, so even a later write can lose.

??? question "What is a CRDT?"
    A conflict-free replicated data type: a structure (counter, set, map, list) whose merge function is commutative, associative and idempotent, so replicas that receive the same updates in any order converge.

## Exercises

1. Design conflict handling for a shared shopping list app that works offline.
2. Explain why a uniqueness constraint ("one account per email") cannot be enforced by multi-leader replication alone, and propose a design.

## Summary

Multi-leader replication gives local writes and regional independence at the cost of conflicts. Avoid them with home leaders, or resolve them with merges, siblings, CRDTs or custom logic; use LWW only where losing writes is acceptable.
