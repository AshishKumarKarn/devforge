---
level: Senior
priority: critical
objectives:
  - Decide between a modular monolith and microservices
  - Find service boundaries with domain-driven design
  - Migrate incrementally with the strangler pattern
related: [hld/10-microservices/communication-deployment.md, hld/09-distributed-transactions/index.md, hld/11-reliability-patterns/index.md]
refs: [monofirst, bc, azure-patterns, saga-ms]
---
# Service boundaries and decomposition


!!! tip "Deep dive"
    Database per service, cross-service queries, the strangler fig and expand-and-contract migrations, sidecars and meshes, and canary analysis: [Foundations: Microservice data patterns](../00-foundations/18-microservice-data-patterns/index.md).

!!! tip "Hands-on course"
    Building them in Java and Spring, with library defaults checked and failure behaviour measured: [Microservices course](../../microservices/index.md).

## Why split a system

Microservices solve an **organizational** problem: many teams want to release independently. Technical reasons exist too (different scaling, fault isolation, different technology), but they are often weaker than assumed. If one team owns everything, you pay the price without receiving the benefit.

| You gain | You pay |
|---|---|
| independent deployment per team | network calls, partial failure, timeouts |
| isolated failures, *if* designed for | distributed transactions and eventual consistency |
| scaling by component | observability, deployment and security per service |
| small, understandable code bases | the complexity moves *between* services, where no compiler checks it |

## The modular monolith

One deployable, with strict internal modules: each has its own schema and a public interface, and the others may use only that. Enforce it in the build (Java modules, ArchUnit, Spring Modulith). You get most of the structure without the network, and can later extract a module along an existing seam.

```mermaid
flowchart TD
    A{"Several teams blocked by shared releases?"} -- no --> M["modular monolith"]
    A -- yes --> B{"Are the domain boundaries stable?"}
    B -- no --> M
    B -- yes --> C{"Platform ready: CI/CD, tracing, on-call?"}
    C -- no --> P["build that first"]
    C -- yes --> S["extract services one at a time"]
```

## Finding boundaries

### Domain-driven design in brief

- **Ubiquitous language**: the same words in conversation and code.
- **Bounded context**: the area in which a model and its words have one meaning. "Product" in the catalogue (text, images) is something different from "product" in the warehouse (weight, shelf). Two models, not one shared class with 80 fields.
- **Aggregate**: objects that must be consistent together, changed in **one** transaction through their root. Other aggregates are referenced by ID. Keep them small.
- **Domain event**: something relevant that has happened.
- **Context map**: how contexts relate. An *anti-corruption layer* translates foreign models so they do not leak in.

A service should cover **at least one** aggregate and usually **one** bounded context.

### Checking a boundary

| Sign of a bad cut | Meaning |
|---|---|
| Changes regularly touch several services | the boundary crosses a concept |
| Service A cannot answer without B, synchronously | they are one service with a network in the middle |
| Shared tables | not separated, only distributed |
| Services named after entities: `UserService`, `AddressService` | CRUD over the network, logic elsewhere |
| Releases must be coordinated | **distributed monolith**, the worst of both worlds |

Cut by **capability** (ordering, pricing, shipping), not by layer or entity.

## Data ownership

Each service owns its data, and others reach it only through APIs or events. Cross-service questions are answered by:

1. **API composition**: call several services and join. Simple; limited by the slowest, and no sorting or filtering across services.
2. **Local copy** by events: fast and independent, but delayed.
3. **Analytical store** for reports.

## Migration: the strangler pattern

```mermaid
flowchart LR
    C["clients"] --> F["facade or gateway"]
    F -->|"/orders"| N["new order service"]
    F -->|"everything else"| M["monolith"]
    N <-->|"events or CDC, anti-corruption layer"| M
```

1. Put a facade in front of the monolith.
2. Choose a first piece: valuable, loosely coupled, not the most critical.
3. Separate it *inside* the monolith first: interface, own tables.
4. Extract, synchronize data, compare in shadow mode.
5. Move traffic in steps. **Remove the old code**, otherwise you operate two systems permanently.

## Engineering scenario

A company with 12 developers operated 45 services. One feature touched six repositories on average, local start-up was impossible, and a page view produced 30 internal calls. They merged to seven services along team and domain lines. Lead time fell from nine days to two. *The number of services should follow the number of teams, not the number of nouns.*

## Interview questions

??? question "How large should a microservice be?"
    So large that one team can own it entirely and a typical feature changes only this service. Lines of code are not a criterion. A team may own several, but a service should not belong to several teams.

??? question "What is a distributed monolith, and how do you recognise it?"
    Services that must be released together, share a database or depend on each other synchronously in long chains. Measure: how often does a change touch more than one service? What share of deployments is coordinated?

??? question "Two services need the same customer data. Share the database?"
    No. One is the owner. The other asks by API, or keeps a local copy of the few fields it needs through events. Shared tables mean that nobody can change the schema any more. Shared read access through a *published* view is a compromise during migration.

??? question "When would you merge services back?"
    If they always change together, have the same owner, need transactions with each other, or if the network between them dominates latency. Merging is a legitimate architecture decision, not a defeat.

## Exercises

1. Draw bounded contexts for a food delivery platform. In which does "order" mean something different?
2. Evaluate three services in your company with the table of warning signs.

## Summary

Split for independent teams, along stable business boundaries. Start modular. Own data exclusively. Migrate piece by piece, and remove the old.
