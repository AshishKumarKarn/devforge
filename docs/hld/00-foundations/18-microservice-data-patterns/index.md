---
level: Senior
summary: Owning data per service, querying across services, migrating from a monolith with the strangler fig, sidecars and service meshes, and safe deployment strategies.
objectives:
  - Navigate the microservice data and delivery pattern topics
---
# Microservice data patterns

Splitting a system into services is mostly a **data** problem: who owns which data, how other services read it, how to keep it consistent, how to move it out of a monolith, and how to change it without downtime. This group covers those patterns, plus the infrastructure (sidecars, meshes) and deployment strategies that make many services operable. Consistency across services through sagas, outbox and CDC is covered in [Distributed transactions](../../09-distributed-transactions/index.md); the overview chapter is [Microservices](../../10-microservices/index.md).

```mermaid
flowchart LR
    O["Order service"] --> ODB[("orders DB")]
    P["Payment service"] --> PDB[("payments DB")]
    I["Inventory service"] --> IDB[("inventory DB")]
    O -->|"API calls"| P
    O -->|"events via outbox"| K[["event log"]]
    K --> I
    K --> V["query view service"]
```

<!-- topic-map -->
