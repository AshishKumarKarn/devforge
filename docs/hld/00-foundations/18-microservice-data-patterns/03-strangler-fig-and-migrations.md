---
level: Staff
priority: critical
summary: Migrating from a monolith incrementally with the strangler fig, branch by abstraction, parallel runs, moving data out with CDC, and expand-and-contract schema changes.
objectives:
  - Plan an incremental migration with a routing facade and the strangler fig pattern
  - Move data ownership out of a monolith without a big-bang cutover
  - Change schemas and APIs without downtime using expand and contract
related: [hld/00-foundations/18-microservice-data-patterns/01-database-per-service.md, hld/09-distributed-transactions/outbox-cdc.md, hld/00-foundations/18-microservice-data-patterns/05-deployment-strategies.md]
refs: [fowler-strangler, azure-strangler, fowler-bba, fowler-parallel, debezium]
---
# Strangler fig and incremental migration

## Why incremental

Big-bang rewrites fail often: the old system keeps changing while the new one is built, the cutover is a single huge risk, and value arrives only at the end. The **strangler fig** (named by Martin Fowler after a vine that grows around a tree until it replaces it) migrates **one capability at a time**, with both systems running in production throughout.

## The strangler fig pattern

```mermaid
flowchart LR
    C["clients"] --> F["routing facade: gateway or proxy"]
    F -->|"/catalog (migrated)"| N1["new catalog service"]
    F -->|"/reviews (migrated)"| N2["new reviews service"]
    F -->|"everything else"| M["monolith"]
```

1. **Put a facade in front** of the monolith (an API gateway or proxy) that routes every request; initially everything goes to the monolith.
2. **Pick a capability** with clear boundaries and real value: often something that changes frequently or has distinct scaling needs.
3. **Build it as a service**, then **shift traffic** at the facade gradually (by endpoint, percentage or customer), with the ability to route back.
4. **Remove the old code** from the monolith once the new path has run well. Repeat until the monolith is gone or small enough to keep.

## Inside the code: branch by abstraction

When the capability is deep inside the monolith, not behind its own URL:

1. Introduce an **abstraction** (an interface) in front of the existing implementation, and make all callers use it.
2. Build the new implementation (often a client for the new service) behind the same interface.
3. Switch callers over with a **feature flag**, gradually.
4. Delete the old implementation and, if useful, the abstraction.

The code stays releasable on the main branch throughout; no long-lived branches.

## Verifying before switching: parallel run

For critical logic (pricing, tax, eligibility), call **both** implementations, return the old result, and **compare** the new one in the background, logging differences. Switch when the difference rate is understood and near zero. This catches behaviour the specification never mentioned.

## Moving the data

Data is the hardest part: the new service must own its data, but the monolith still reads and writes it during the migration.

```mermaid
flowchart LR
    subgraph s1["Step 1: monolith owns, service reads a copy"]
        M1["monolith"] --> MD1[("monolith DB")]
        MD1 -->|"CDC"| SD1[("service DB, read-only copy")]
    end
    subgraph s2["Step 2: service owns, monolith reads a copy"]
        S2["service"] --> SD2[("service DB")]
        SD2 -->|"events / CDC"| MD2[("monolith tables, read-only copy")]
    end
    s1 --> s2
```

1. **Copy** the data to the new service's store with CDC (a snapshot followed by the change stream); the new service serves reads from it while the monolith still writes.
2. **Verify** with reconciliation: counts, checksums, sampled comparisons.
3. **Switch the write path** to the service; now the monolith receives the data through events or CDC for whatever still needs it.
4. **Remove** the monolith's copy when nothing reads it.

Avoid **dual writes** from application code during the transition (see [derived data](../14-batch-and-stream-processing/03-derived-data.md#why-dual-writes-fail)); one side should always be the source of truth.

## Expand and contract

Any change that both old and new code must survive, such as a schema change, an API field rename, or an event format change, is done in phases (also called **parallel change**):

| Phase | Example: rename `orders.addr` to `shipping_address` |
|---|---|
| **Expand** | add `shipping_address`; deploy code that writes both and reads the new column with a fallback to the old one |
| **Migrate** | backfill `shipping_address` from `addr` in batches |
| **Switch** | deploy code that reads and writes only `shipping_address` |
| **Contract** | after all old code is gone, drop `addr` |

Each step is backward compatible with the code running at that time, so deployments and rollbacks are safe. The same rule makes [deployment strategies](05-deployment-strategies.md) such as canaries and blue-green possible.

## Engineering scenario

An insurer wanted to move quoting out of a 15-year-old monolith. Instead of a rewrite, the team placed an API gateway in front, extracted the rating engine behind an interface, and ran the new rating service in parallel for six weeks. Differences in 0.4% of quotes revealed three undocumented rounding rules, which were implemented before the switch. Traffic moved by product line over two months; the old rating code was deleted, along with 40,000 lines of the monolith.

## Common mistakes

- Big-bang cutovers.
- Extracting a service but leaving it reading the monolith's tables.
- Dual writes from application code during data migration.
- Never deleting the old path, leaving two systems to maintain.

## Interview questions

??? question "How would you migrate a monolith to microservices?"
    Incrementally with the strangler fig: a routing facade, extract one well-bounded capability at a time, use branch by abstraction and feature flags inside the code, verify with parallel runs, move data ownership with CDC and reconciliation, shift traffic gradually, and delete the old code. **Follow-up:** "Which capability first?" One with clear boundaries, frequent change or distinct scaling needs, and limited data entanglement.

??? question "How do you rename a database column without downtime?"
    Expand and contract: add the new column, write both, backfill, switch reads, stop writing the old column, and drop it after all old code is gone. Every intermediate state is compatible with the running code.

## Exercises

1. Plan the extraction of "notifications" from an e-commerce monolith: routing, data, verification, rollback.
2. Write the expand-and-contract steps for splitting a `name` column into `first_name` and `last_name`.

## Summary

Migrate incrementally: a routing facade and the strangler fig for endpoints, branch by abstraction for internal code, parallel runs for verification, CDC and reconciliation for data, and expand and contract for every schema and contract change. Delete the old path when done.
