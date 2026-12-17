---
level: Senior
summary: What an API gateway does and should not do, backends for frontends, client-side and server-side discovery, service registries, health checks and service meshes.
objectives:
  - List the cross-cutting responsibilities of an API gateway and its risks
  - Compare client-side, server-side and DNS-based service discovery
  - Explain how Kubernetes Services and service meshes implement discovery and traffic policy
related: [hld/00-foundations/04-building-blocks/01-proxies.md, hld/10-microservices/communication-deployment.md, hld/04-load-balancing/rate-limiting.md]
refs: [ms-apigw, ms-csd, ms-ssd, k8s-svc, k8s-gateway, envoy, istio]
---
# API gateway and service discovery

## API gateway

An **API gateway** is a [reverse proxy](01-proxies.md) that is the single entry point for external clients into a set of services.

```mermaid
flowchart LR
    M["mobile app"] --> G["API gateway"]
    W["web app"] --> G
    P["partners"] --> G
    G -->|"/orders"| O["order service"]
    G -->|"/users"| U["user service"]
    G -->|"/catalog"| C["catalog service"]
```

| Responsibility | Example |
|---|---|
| Routing | path, host or header to a backend service and version |
| Authentication | validate JWTs or API keys once, pass identity downstream |
| Rate limiting and quotas | per client, per plan |
| TLS termination | certificates in one place |
| Request shaping | header injection, request IDs, CORS, size limits |
| Aggregation | one client call fanned out to several services and combined |
| Observability | access logs, metrics and tracing at the edge |
| Protocol translation | REST to gRPC, WebSocket handling |

**Risks**: it is on every request path, so it must be highly available and fast; it can become a **bottleneck of team ownership** if business logic creeps in. Keep it to cross-cutting concerns; domain logic belongs in services.

**Backends for frontends (BFF)**: a separate gateway per client type (mobile, web, partner), each owned by the team that builds that client, so each can shape responses for its own needs without one shared gateway accumulating every client's special cases.

Products: AWS API Gateway, Kong, Apigee, Envoy-based gateways, NGINX, Spring Cloud Gateway, and Kubernetes **Gateway API** implementations.

## Service discovery

Instances of a service come and go (autoscaling, deploys, failures), and their addresses change. Callers need the **current healthy instances**.

```mermaid
flowchart TB
    subgraph client["Client-side discovery"]
        C1["caller with registry client"] -->|"1. query"| R1[("registry")]
        C1 -->|"2. call a chosen instance"| I1["instance"]
    end
    subgraph server["Server-side discovery"]
        C2["caller"] --> LB["load balancer or proxy"]
        LB -->|"query"| R2[("registry")]
        LB --> I2["instance"]
    end
```

| | Client-side | Server-side |
|---|---|---|
| Who chooses the instance | the caller's library | a load balancer or proxy |
| Network hops | none extra | one extra |
| Language support | a client library per language | none needed in the caller |
| Examples | Netflix Eureka with Ribbon, gRPC client load balancing | AWS ELB, Kubernetes Services, service mesh sidecars |

**The registry** must know which instances are alive: instances **register** on start (self-registration) or are registered by the platform (third-party registration), and are removed when **health checks** fail or their lease (heartbeat) expires. Registries such as Consul, etcd and ZooKeeper are themselves replicated with consensus; Eureka favours availability with eventually consistent replicas.

**DNS-based discovery** is the simplest form: a name resolves to the current instances. DNS caching and TTLs delay updates, and plain DNS has no health information, so it works best for slowly changing sets or in front of a load balancer.

## In Kubernetes

- A **Service** gives a stable virtual IP and DNS name to a set of pods chosen by labels; kube-proxy (or an eBPF data plane) load-balances connections to the ready pods.
- **Readiness probes** decide whether a pod receives traffic; liveness probes decide whether it is restarted.
- **Headless Services** return the pod IPs directly, for clients that do their own balancing (databases, gRPC).
- The **Gateway API** (successor to Ingress) configures north-south routing at the cluster edge.

## Service mesh

A **service mesh** (Istio, Linkerd, Consul Connect) puts a proxy next to every service instance (a sidecar, or a per-node proxy in newer "ambient" modes). The proxies handle discovery, load balancing, retries, timeouts, circuit breaking, mTLS and telemetry, configured centrally by a control plane, so application code does not implement them. The costs: extra latency per hop, resources for every proxy, and significant operational complexity.

## Engineering scenario

A company let teams add custom routing scripts to its shared API gateway. After two years, the gateway held 300 scripts, deploying it needed approval from five teams, and one faulty script took down all external traffic. The team split it into a thin edge gateway (TLS, authentication, rate limits, routing only) and per-client BFFs owned by the mobile and web teams. Gateway changes became rare and safe; client teams shipped independently.

## Common mistakes

- Business logic in the gateway.
- A single gateway instance or zone.
- DNS discovery with long TTLs for rapidly changing instances.
- Health checks that report healthy while dependencies are broken, or that fail because a dependency is down and take every instance out.

## Interview questions

??? question "What does an API gateway do, and what should it not do?"
    It is the entry point for external traffic: routing, authentication, rate limiting, TLS, aggregation, observability. It should not hold domain logic, which turns it into a shared bottleneck. **Follow-up:** "What is a BFF?" A gateway per client type, owned by that client's team.

??? question "Client-side or server-side discovery?"
    Client-side avoids a hop and lets clients balance intelligently, but needs a library per language. Server-side keeps clients simple at the cost of a hop and a component to run. Platforms such as Kubernetes and service meshes provide server-side discovery transparently.

## Exercises

1. Draw the request path of a mobile request through edge gateway, BFF and two services, marking where authentication, rate limiting and retries happen.
2. Design health checks for a service that depends on a database and a cache.

## Summary

An API gateway centralises cross-cutting edge concerns and should stay thin; BFFs give each client type its own. Service discovery keeps callers pointed at healthy instances, through client libraries, load balancers, DNS, Kubernetes Services or a service mesh.
