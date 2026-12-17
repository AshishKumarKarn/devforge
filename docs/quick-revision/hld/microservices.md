---
level: Senior
objectives:
  - Decide when to split and where to cut
  - Recall communication and deployment patterns
related: [hld/10-microservices/index.md, hld/10-microservices/communication-deployment.md]
refs: [monofirst, bc, istio]
---
# Microservices in eight minutes

## When

Split for **independent teams and deployments**. One team → modular monolith. Need stable domain boundaries and a platform (CI/CD, tracing, on-call) first.

## Where to cut

- By business capability and bounded context, not by entity or layer.
- Each service owns its data; no shared tables.
- Warning signs: changes span services, synchronous chains, coordinated releases (distributed monolith).

## Communication

| Need | Use |
|---|---|
| user waits, needs current answer | REST/gRPC |
| others should react | events |
| work later | queue |
| data from another service on every request | local copy via events |

Gateway (north–south: auth, quotas), BFF (per client type), mesh (east–west: mTLS, retries, metrics). **Retry in one layer only.**

## Deployment

- Rolling, blue-green, canary (compare against a fresh baseline, segment by client version), shadow, feature flags.
- Separate deploy from release.
- Expand–contract for schema changes; contract tests between services.

## Migration

Strangler: facade, extract one capability, sync data, shadow, shift traffic, delete old code.

## Rapid-fire questions

??? question "How big should a service be?"
    Owned entirely by one team; a typical change touches one service.

??? question "Two services need the same data. Share the DB?"
    No: one owns it; the other calls an API or keeps a local event-fed copy.
