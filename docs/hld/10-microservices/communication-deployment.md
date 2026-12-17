---
level: Senior
objectives:
  - Combine discovery, gateway, BFF and mesh without duplicating responsibilities
  - Choose rolling, blue-green, canary and feature flags
  - Evolve APIs and schemas without downtime
prereqs: [hld/10-microservices/index.md]
related: [hld/03-networking/protocols.md, hld/04-load-balancing/index.md, hld/11-reliability-patterns/index.md]
refs: [istio, envoy-lb, k8s-probes, grpc, azure-patterns, tracectx]
---
# Communication, deployment and service mesh

## Why this is a design topic

The split creates a network of calls. Who finds whom, who protects whom, and how does a new version arrive without stopping the old? If each team solves this itself, you get as many solutions as teams.

## Communication style

| Question | Choose |
|---|---|
| The user waits for the answer, and it must be current | synchronous (REST, gRPC) |
| Others should know that something has happened | event |
| Work can be done later | queue |
| Needs data from another service on each request | local copy through events |

**Limit the depth of synchronous chains.** Three hops at 99.9% give 99.7%. Parallel instead of sequential calls reduce latency, but availability is still multiplied.

## Service discovery

Instances come and go, and addresses change.

- **Server-side**: a stable name leads to a balancer (Kubernetes `Service` and DNS). Clients stay simple.
- **Client-side**: the client gets the list from a registry (Eureka, Consul, xDS) and balances itself. Necessary for per-request balancing of gRPC.

The registry should **keep the last known state** if it fails. Stale addresses are better than none.

## Gateway, BFF, mesh

```mermaid
flowchart LR
    W["web"] --> BW["BFF web"]
    M["mobile"] --> BM["BFF mobile"]
    P["partners"] --> GW["API gateway"]
    BW --> GW2["edge: TLS, auth, limits"]
    BM --> GW2
    GW2 --> S1
    GW --> S1
    subgraph mesh["service mesh: mTLS, retries, metrics"]
        S1["orders"] <--> S2["pricing"]
        S1 <--> S3["stock"]
    end
```

- **API gateway**: traffic from outside (north-south). Authentication, quotas, routing.
- **BFF** (backend for frontend): one per type of client, owned by the front-end team. Aggregates and shapes responses.
- **Service mesh**: traffic inside (east-west). Proxies, either one sidecar per pod or shared per node (Istio's ambient mode), take over mTLS, balancing, retries, metrics and traffic splitting, without libraries in every language.

The mesh costs latency (around a millisecond per hop with sidecars; measure it), memory and expertise. It pays with many services and languages. With ten Java services, a library such as Resilience4j suffices.

!!! danger "Retries multiply"
    If gateway, mesh, client and service each try three times, one request becomes up to 3^4 = 81 at the bottom. Define **one** layer that retries.

## Deployment strategies

| Strategy | How | Rollback | Cost | Risk |
|---|---|---|---|---|
| Rolling | replace gradually | roll back gradually | none | two versions at the same time |
| Blue-green | complete second environment, switch | switch back, seconds | double | all at once; the database is shared |
| **Canary** | 1%, 10%, 50%, 100% with automatic comparison | stop the share | low | needs good metrics and enough traffic |
| Shadow | copy of the traffic, response discarded | not needed | double load | side effects must be suppressed |
| **Feature flag** | code is present, switched off | switch, immediately | discipline | old flags accumulate |

**Separate deployment from release.** Bring code to production switched off, then enable it for 1% of users. Then a rollback is a configuration change, not a new build. But flag changes can also cause incidents: roll them out in stages as well.

## Compatibility

With rolling updates, old and new run **together**. So every change must be compatible in both directions, for APIs, events and schemas.

### Expand and contract

Renaming column `name` to `full_name`:

```mermaid
flowchart LR
    A["1. add full_name, nullable"] --> B["2. write both, read old"] --> C["3. backfill in batches"] --> D["4. read new"] --> E["5. stop writing old"] --> F["6. drop name"]
```

Each step is its own release and reversible. Rollbacks are possible up to step 5. *The database is the part you cannot roll back.*

**Consumer-driven contract tests** (Pact) check in the build whether a provider still meets what its consumers use. They replace many fragile end-to-end tests.

## Kubernetes in four sentences

Deployments describe the desired state, and controllers continually move the actual one towards it. Requests determine placement, limits restrict use. Readiness controls traffic, liveness restarts. PodDisruptionBudgets and topology spread rules protect availability during maintenance and zone failure.

## Engineering scenario

A canary at 5% showed normal error rates and was extended to 100%. Then the error rate rose to 8%. The comparison had been made against *all* instances, so that 5% of bad traffic was lost in the average. Furthermore, the affected customers used an older app version, which was under-represented. Conclusion: compare canary against an equally sized, freshly started **baseline** of the old version, segmented by client version and region, with business metrics (completed orders) as well as technical ones.

## Interview questions

??? question "Gateway or mesh: do you need both?"
    They have different tasks. Gateway: external clients, identity of *users*, quotas, API products. Mesh: identity of *services*, encryption, traffic control inside. Small systems need only the gateway.

??? question "How do you deploy a breaking API change?"
    Avoid it: add a new field or endpoint, let clients migrate, measure use of the old, and remove it when use is zero. For external consumers, versions with announced end dates.

??? question "How do you secure service-to-service communication?"
    mTLS with short-lived, automatically renewed certificates gives identity. Authorization policies state who may call whom. In addition the user's identity travels in a signed token, so a service checks not just "is it orders?" but "may this user do this?".

## Exercises

1. Plan splitting a column `address` into four columns with zero downtime. How many releases?
2. Count potential retries for a request through your system, on all layers.

## Summary

Synchronous only where someone waits. Edge, BFF and mesh have separate tasks. Separate deployment from release, compare canaries fairly, and change schemas by expand and contract.
