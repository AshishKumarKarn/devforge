---
level: Senior
priority: critical
summary: Why each service should own its data, the costs of a shared database, ways to share data safely, and how ownership maps to bounded contexts.
objectives:
  - Explain the coupling a shared database creates
  - Apply database-per-service with private schemas, separate databases or separate engines
  - Share data between services through APIs, events and replicated read models
related: [hld/10-microservices/index.md, hld/09-distributed-transactions/outbox-cdc.md, hld/00-foundations/14-batch-and-stream-processing/03-derived-data.md]
refs: [ms-dbps, ms-shareddb, bc, monofirst]
---
# Database per service

## The pattern

Each service **owns its data**: only that service reads and writes its tables directly. Every other service goes through the owner's **API** or consumes its **events**.

```mermaid
flowchart TB
    subgraph shared["Shared database: hidden coupling"]
        A1["orders"] --> DB1[("one database")]
        B1["billing"] --> DB1
        C1["reporting"] --> DB1
    end
    subgraph owned["Database per service"]
        A2["orders"] --> D2[("orders data")]
        B2["billing"] --> D3[("billing data")]
        B2 -->|"API or events"| A2
    end
```

## Why a shared database hurts

| Problem | Example |
|---|---|
| **Schema coupling** | renaming a column in `orders` breaks billing's queries, so every change needs cross-team coordination |
| **No encapsulation** | other services bypass the owner's rules and write inconsistent data |
| **Runtime coupling** | a reporting query locks tables or saturates the database, and orders slow down |
| **Deployment coupling** | migrations must be coordinated across services that deploy independently |
| **One technology for all** | a search, graph or time-series need is forced into the same engine |

A shared database is the most common reason a "microservices" system behaves like a **distributed monolith**.

## Levels of separation

| Level | Isolation | Cost |
|---|---|---|
| Private tables in a shared database, enforced by permissions | schema ownership; shared load and failure | low; a reasonable first step |
| **Schema per service** on a shared server | ownership plus separate migrations; shared hardware | low to moderate |
| **Database server per service** | full isolation of load and failures | more instances to run |
| Different engines per service (polyglot persistence) | best fit per workload | more technologies to operate |

What matters most is the **rule**: no other service touches your tables. The physical separation can follow load and team needs.

## Sharing data without sharing a database

| Need | Approach |
|---|---|
| Read another service's current data occasionally | call its API (with timeouts, caching) |
| Read it frequently, or join it with your own data | keep a **local read-only copy** updated from the owner's events (CDC or domain events) |
| Report across services | stream all services' events into a warehouse or a dedicated query service |
| Change data in several services consistently | a [saga](../../09-distributed-transactions/index.md) with the [outbox](../../09-distributed-transactions/outbox-cdc.md) |

Local copies are **derived data**: eventually consistent, rebuildable from the owner's events, and never written by anyone but the replication process.

## Where the boundaries go

Service boundaries should follow **bounded contexts** of the domain: areas where a model and its language are consistent (orders, billing, shipping). If two services constantly need each other's data in the same transaction, the boundary is probably wrong, and they may belong together. Fowler's "monolith first" advice applies: boundaries are easier to discover inside a well-modularised monolith than to fix after the split.

## Engineering scenario

Five services shared one PostgreSQL database. A new reporting service ran a heavy join every 15 minutes; during each run, order placement latency spiked to seconds. Moving reporting onto a replica helped, but schema changes still needed sign-off from four teams. The team gave each service its own schema with permissions, published order and customer changes through Debezium, and built the reporting views from the event stream in a separate database. Schema changes became local decisions.

## Common mistakes

- Separate services with one shared schema.
- Synchronous call chains to fetch data that rarely changes, instead of local copies.
- Writing to another service's local copy.
- Splitting services along technical layers instead of business capabilities.

## Interview questions

??? question "Why should each microservice have its own database?"
    So that services can change their schema, scale and deploy independently, and enforce their own invariants; a shared database couples schemas, deployments and runtime load across teams. **Follow-up:** "How does another service get the data?" Through the owner's API, or a local read model updated from the owner's events.

??? question "How do you report across many service databases?"
    Stream each service's changes (CDC or events) into a warehouse or a dedicated query service that builds the joined views; do not query services' databases directly.

## Exercises

1. A shipping service needs the customer's address on every shipment. Compare an API call with a local copy updated from events.
2. Identify the bounded contexts in a food delivery platform and assign data ownership.

## Summary

Each service owns its data; everyone else uses its API or events. Shared databases create schema, runtime and deployment coupling. Share data through APIs, event-fed local read models and stream-fed reporting stores, and draw boundaries along bounded contexts.
