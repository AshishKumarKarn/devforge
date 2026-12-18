---
level: Senior
priority: critical
summary: Docker and Kubernetes interview questions for senior Java engineers, containers versus VMs, image builds, the JVM in containers, architecture and reconciliation, rollouts, probes and shutdown, networking, scheduling and QoS, config and secrets, StatefulSets, autoscaling and debugging, with model answers.
objectives:
  - Answer container and Kubernetes questions with mechanisms and numbers
  - Connect platform behaviour to Java service design
related: [kubernetes/index.md, quick-revision/kubernetes/kubernetes.md, microservices/index.md]
refs: [k8s-components, k8s-resources, k8s-probes]
---
# Docker and Kubernetes interview questions

Answers are short on purpose: lead with the mechanism, give a number, name the trade-off. Each links to the lesson that proves it.

## Containers and images

??? question "What is a container and how does it differ from a VM?"
    A process isolated by Linux namespaces and limited by cgroups, sharing the host kernel. It starts in milliseconds and is dense, but the shared kernel is a weaker boundary than a VM's hypervisor. Use VMs or sandboxed runtimes for untrusted multi-tenant code. [Lesson 1](01-containers-from-first-principles.md)

??? question "Why deploy images by digest?"
    Tags are mutable labels; a digest is the hash of the manifest and always means the same content. Digests make rollouts reproducible and rollbacks exact. [Lesson 1](01-containers-from-first-principles.md)

??? question "How do you structure a Dockerfile for a Spring Boot app?"
    Multi-stage: build with the JDK and a cached dependency step, extract the Boot jar into layers, then copy dependencies first and application classes last into a JRE-only runtime as a non-root user, with an exec-form entrypoint. A commit then pushes about 4 MB instead of 85 MB. [Lesson 2](02-building-java-images.md)

## The JVM in containers

??? question "What heap does the JVM pick in a 2 GiB container, and is that right?"
    25% of the limit by default, 512 MB, which wastes memory. Set MaxRAMPercentage to about 70 to 75, but only after checking that heap plus non-heap (metaspace, code cache, threads, direct buffers, often 300 to 700 MB) fits the limit. [Lesson 3](03-the-jvm-in-a-container.md)

??? question "Why did a JVM in a 1-CPU container use the Serial collector?"
    With fewer than 2 CPUs the JVM does not treat the machine as server class and picks Serial GC. Observed on JDK 26, 21 and 11; JDK 27 makes G1 the default everywhere (JEP 523). Give it 2 CPUs or choose G1 explicitly. [Lesson 3](03-the-jvm-in-a-container.md)

??? question "What is CPU throttling and why does it hurt Java?"
    A CPU limit is a quota per 100 ms period. GC threads, JIT and parallel work burn it early and then wait, adding tail latency while CPU graphs look modest. In the model, 400 ms of parallel work took 313 ms under a 1-core limit instead of 50 ms. Use requests, avoid tight CPU limits and set ActiveProcessorCount. [Lesson 3](03-the-jvm-in-a-container.md)

## Kubernetes core

??? question "Explain reconciliation."
    Controllers compare desired state stored in the API server with observed state and act to converge, in level-triggered, idempotent loops. Crashes, node loss and scaling are all just "fewer pods than desired". [Lesson 4](04-kubernetes-architecture-and-reconciliation.md)

??? question "What do maxSurge and maxUnavailable do?"
    They bound a rolling update: maxSurge extra pods may exist (rounded up), maxUnavailable may be missing (rounded down). Defaults are 25% each, so 10 replicas run between 8 and 13 pods during the rollout. Set maxUnavailable to 0 if you need full capacity throughout. [Lesson 5](05-pods-deployments-and-rollouts.md)

??? question "Liveness, readiness and startup probes: what should each check?"
    Startup: has the app finished starting. Readiness: should it get traffic now. Liveness: is the process broken in a way a restart fixes. Never put dependencies in liveness: a slow database then restarts every pod. In the model, a 90 s slowdown became a full outage. [Lesson 6](06-probes-and-graceful-shutdown.md)

??? question "Why do requests fail during a rollout even with graceful shutdown?"
    Endpoint removal and SIGTERM happen in parallel, and proxies learn about the removal seconds later. Add a preStop sleep of about 5 s so the pod keeps serving during propagation, then graceful shutdown, with a long enough grace period. [Lesson 6](06-probes-and-graceful-shutdown.md)

## Networking

??? question "Why is gRPC traffic unbalanced after scaling out?"
    kube-proxy balances connections, not requests, and gRPC keeps one long-lived HTTP/2 connection. Fix with max connection age, client-side balancing over a headless Service, or L7 balancing in a mesh. [Lesson 7](07-services-ingress-and-networking.md)

??? question "Ingress or Gateway API?"
    Gateway API for new work: role separation between platform-owned Gateways and team-owned Routes, and standard header matching, weights and timeouts. Ingress is simpler, ubiquitous and frozen. [Lesson 7](07-services-ingress-and-networking.md)

## Resources and scheduling

??? question "Requests vs limits, and what are QoS classes?"
    Requests drive scheduling; limits are enforced by cgroups (throttle CPU, kill on memory). Guaranteed (requests equal limits), Burstable and BestEffort decide eviction order under node memory pressure: BestEffort first. [Lesson 8](08-scheduling-resources-and-qos.md)

??? question "How do PodDisruptionBudgets work?"
    They limit how many pods voluntary evictions (drains, autoscaler) may take at once. They do not stop crashes or OOM kills, and a budget that allows zero disruptions blocks node upgrades. [Lesson 8](08-scheduling-resources-and-qos.md)

## Config, state, scaling, operations

??? question "Are Secrets encrypted?"
    base64 only, and plain in etcd without encryption at rest. Protect them with KMS encryption, RBAC, an external secret manager, mounted files and workload identity. [Lesson 9](09-config-secrets-and-statefulsets.md)

??? question "When do you use a StatefulSet?"
    When replicas need stable names, stable DNS and their own volumes: databases, Kafka, ZooKeeper. Pair it with an operator for failover and backups, or use a managed service. [Lesson 9](09-config-secrets-and-statefulsets.md)

??? question "Why didn't the HPA scale down when traffic dropped?"
    The default scale-down stabilization window is 300 s: it uses the highest recommendation of the last five minutes. Also check the metric: JVM memory never falls, so a memory-based HPA never scales down. [Lesson 10](10-autoscaling.md)

??? question "A pod restarts with exit code 137. What happened?"
    SIGKILL: usually an OOM kill (describe shows OOMKilled) because heap plus non-heap exceeded the limit, or a container that did not stop within the grace period after a failed liveness probe. [Lesson 11](11-debugging-and-operating.md)

## Design scenario

??? question "Design the Kubernetes deployment of a payments API that must survive a zone outage and deploy daily without errors."
    Deployment with 6 replicas spread over 3 zones (topology spread), PDB minAvailable 4, maxUnavailable 0 and maxSurge 25%. Startup, readiness and process-only liveness probes. preStop 5 s, graceful shutdown, 45 s grace period. Memory request equal to limit with MaxRAMPercentage 70, a CPU request with no limit and ActiveProcessorCount. HPA on requests per second, capped by the database's connection budget. Images by digest, deployed through GitOps with a canary analysed on error rate and p99. Secrets from an external manager, NetworkPolicy default deny, restricted Pod Security.
