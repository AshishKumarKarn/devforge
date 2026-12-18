---
level: Senior
priority: critical
summary: Docker and Kubernetes for Java engineers, containers from namespaces and cgroups, building layered Java images, the JVM under container limits, reconciliation, rollouts, probes and graceful shutdown, Services and networking, scheduling and QoS, config, secrets and StatefulSets, autoscaling, debugging and interview questions.
objectives:
  - Build, size and run Java services in containers with confidence
  - Predict what Kubernetes does during rollouts, failures and scaling
  - Debug and harden workloads in production
related: [hld/00-foundations/20-operating-at-scale/index.md, microservices/index.md, spring-boot/index.md]
refs: [k8s-components, k8s-resources, docker-practices]
---
# Docker and Kubernetes

The [operating at scale](../hld/00-foundations/20-operating-at-scale/index.md) chapter treats the platform as a given. This course opens it up, from the Linux features under a container to how Kubernetes rolls out, routes, schedules, scales and heals the services you write, with a Java engineer's concerns first: heap sizing, CPU throttling, probes and shutdown.

How the examples were checked:

- **Observed on real JVMs.** The heap and collector the JVM picks under container limits come from `-XX:+PrintFlagsFinal` on JDK 26, 21 and 11.
- **Manifests validated against the real schema.** Every Kubernetes object in the course passes validation against the official Kubernetes 1.38 OpenAPI specification: field names, required fields and types. Defaults quoted (rollout surge, probe timings, grace period, HPA windows) come from the same 1.38 API reference.
- **Mechanisms modelled in plain Java** and run on every build: layer caching, image digests, the container memory budget, CPU throttling, reconciliation, rolling updates, probe cascades, Service load balancing, scheduling and eviction, config-triggered rollouts, the HPA, and CrashLoopBackOff timing.
- No cluster or Docker daemon was run for this course. The Dockerfile follows the Spring Boot reference and was not built here.

Versions in this course: **Kubernetes 1.38**, **Java 25+** (observed on JDK 26), **Spring Boot 4.2**.

```mermaid
flowchart TD
    C["01 containers from first principles"] --> I["02 building Java images"]
    I --> J["03 the JVM in a container"]
    J --> A["04 architecture and reconciliation"]
    A --> D["05 pods, Deployments, rollouts"]
    D --> P["06 probes and graceful shutdown"]
    P --> N["07 Services and networking"]
    N --> S["08 scheduling, resources, QoS"]
    S --> CF["09 config, secrets, StatefulSets"]
    CF --> AS["10 autoscaling"]
    AS --> DB["11 debugging and operating"]
    DB --> Q["12 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **My Java pods get OOMKilled or are slow** | [JVM in a container](03-the-jvm-in-a-container.md) → [Scheduling and QoS](08-scheduling-resources-and-qos.md) → [Debugging](11-debugging-and-operating.md) |
| **Zero-downtime deployments** | [Rollouts](05-pods-deployments-and-rollouts.md) → [Probes and shutdown](06-probes-and-graceful-shutdown.md) → [Networking](07-services-ingress-and-networking.md) |
| **New to containers** | [Containers](01-containers-from-first-principles.md) → [Images](02-building-java-images.md) → [Architecture](04-kubernetes-architecture-and-reconciliation.md) |
| **Interview next week** | [JVM in a container](03-the-jvm-in-a-container.md) → [Probes](06-probes-and-graceful-shutdown.md) → [Interview questions](12-kubernetes-interview-questions.md) |
| **Day before** | [Docker and Kubernetes revision sheet](../quick-revision/kubernetes/kubernetes.md) |

## Topic map

<!-- topic-map -->
