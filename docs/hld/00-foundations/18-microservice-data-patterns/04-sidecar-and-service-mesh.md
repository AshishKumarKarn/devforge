---
level: Senior
summary: The sidecar pattern, what a service mesh adds (mTLS, traffic management, telemetry), sidecar versus ambient data planes, and when a mesh is worth its cost.
objectives:
  - Explain the sidecar pattern and its uses beyond meshes
  - Describe a service mesh's data plane and control plane and their features
  - Decide when a mesh is worth its operational cost
related: [hld/00-foundations/04-building-blocks/07-api-gateway-and-service-discovery.md, hld/00-foundations/17-networking-for-designers/02-tls-and-https.md, hld/00-foundations/15-resilience-patterns/02-circuit-breakers-and-bulkheads.md]
refs: [azure-sidecar, istio, istio-ambient, linkerd, envoy]
---
# Sidecar and service mesh

## The sidecar pattern

A **sidecar** is a helper process deployed **alongside** each instance of a service, sharing its lifecycle and network (in Kubernetes, a second container in the same pod). It adds capabilities without changing the service's code or language.

| Sidecar | Does |
|---|---|
| Proxy (Envoy, linkerd2-proxy) | traffic, TLS, retries, metrics: the basis of a service mesh |
| Log or metrics agent | ships logs, scrapes and forwards metrics |
| Secrets or certificate agent | fetches and rotates credentials (Vault agent) |
| Config reloader | watches configuration and signals the app |
| Adapter | translates protocols for legacy apps |

Trade-offs: extra resources per instance (CPU, memory), extra latency on proxied calls, and more containers to upgrade. Related patterns are the **ambassador** (a proxy for outbound calls) and the **adapter**.

## Service mesh

A **service mesh** is a dedicated infrastructure layer for service-to-service traffic.

```mermaid
flowchart TB
    CP["control plane (istiod, Linkerd control plane): config, certificates, service discovery"]
    subgraph podA["pod: orders"]
        A["orders app"] <--> PA["proxy"]
    end
    subgraph podB["pod: payments"]
        PB["proxy"] <--> B["payments app"]
    end
    PA <-->|"mTLS"| PB
    CP -.->|"push config and certs"| PA
    CP -.-> PB
```

- **Data plane**: the proxies that carry every request.
- **Control plane**: distributes routing rules, policies and workload certificates to the proxies.

| Feature | Examples |
|---|---|
| Security | automatic **mutual TLS** with rotating workload identities; authorisation policies (orders may call payments, nothing else may) |
| Traffic management | per-request load balancing, retries, timeouts, circuit breaking, traffic splitting for canaries, mirroring, fault injection |
| Observability | uniform golden metrics (rate, errors, latency) per service pair, distributed trace spans, access logs |

**Retries and timeouts in the mesh** must be coordinated with those in application code, or they multiply (see [retry storms](../15-resilience-patterns/01-timeouts-and-retries.md#retry-storms-and-how-to-prevent-them)).

## Sidecar or ambient

Running a full proxy in every pod costs resources and complicates upgrades. Newer data planes reduce this: Istio's **ambient mode** uses a per-node proxy (ztunnel) for mTLS and layer-4 features, and optional per-namespace or per-service **waypoint** proxies only where layer-7 features are needed. Linkerd keeps lightweight sidecars written in Rust. Choose based on the features you need, the number of pods and your team's capacity to run it.

## Is a mesh worth it?

| Worth it | Probably not yet |
|---|---|
| Dozens to hundreds of services in several languages | a handful of services, one language with a good resilience library |
| Compliance requires encryption and identity for all internal traffic | traffic encrypted and authenticated another way |
| Canary and traffic-splitting needs across many teams | simple rolling deployments suffice |
| A platform team to operate it | no one owns it |

A mesh does not fix poor service boundaries, and it adds a complex, critical system: when the control plane or proxies misbehave, every service is affected.

## Engineering scenario

A company with 120 services in Java, Go and Node needed encryption in transit for an audit. Implementing mTLS in every codebase was estimated at months. A service mesh rolled out namespace by namespace provided mTLS with automatic rotation in permissive mode first (accepting plain traffic too), then strict mode once metrics showed every caller was meshed. Two services broke when strict mode began: they were called by a batch job outside the mesh, which the permissive-mode metrics had shown, but no one had checked.

## Common mistakes

- Adopting a mesh for a few services.
- Duplicated retries in the app and the mesh.
- Going straight to strict mTLS without checking unmeshed callers.
- Treating the mesh as a substitute for application-level authorisation of users.

## Interview questions

??? question "What does a service mesh give you?"
    Through proxies next to every service and a control plane: automatic mTLS and service identity, authorisation policies between services, request-level load balancing, retries, timeouts, traffic splitting, and uniform metrics and tracing, without changing application code. **Follow-up:** "What does it cost?" Latency and resources per proxy, operational complexity, and a new critical dependency.

??? question "What is the sidecar pattern?"
    Deploying a helper process alongside each service instance, sharing its lifecycle and network, to add cross-cutting capabilities (proxying, logging, secrets) independent of the service's language.

## Exercises

1. List the sidecars you would run with a Java service in Kubernetes, and the resources each needs.
2. Plan a mesh rollout from permissive to strict mTLS for 50 services.

## Summary

Sidecars add cross-cutting capabilities next to each service; a service mesh uses proxies and a control plane to provide mTLS, traffic management and telemetry uniformly. Ambient data planes cut the per-pod cost. Adopt a mesh when the number of services, languages and compliance needs justify a complex platform.
