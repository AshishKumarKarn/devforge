---
level: Senior
priority: critical
summary: One-page revision of Docker and Kubernetes for Java engineers, containers and images, JVM heap, collector and CPU in containers, reconciliation, rollouts, probes and shutdown, Services, scheduling and QoS, config and secrets, StatefulSets, autoscaling and debugging.
related: [kubernetes/index.md, kubernetes/12-kubernetes-interview-questions.md, quick-revision/hld/reliability.md]
refs: [k8s-components, k8s-resources]
---
# Docker and Kubernetes revision sheet

## Containers and images

- Container = process + namespaces (view) + cgroups (limits), shared kernel. Exceeding memory.max: OOMKilled, exit 137.
- Images: content-addressed layers plus a manifest. Deploy by **digest**; tags move.
- Dockerfile: multi-stage, dependencies before code, Boot layered jar (`-Djarmode=tools extract --layers`), JRE only, non-root, exec-form entrypoint (JVM as PID 1 gets SIGTERM). Model: 1615 MB vs 238 MB pushed over 19 commits.

## JVM in containers (observed JDK 26)

- Default heap 25% of the limit. 1 CPU means Serial GC up to JDK 26 (G1 everywhere from JDK 27, JEP 523); 2+ CPUs means G1.
- Heap + non-heap (metaspace, code cache, threads, direct buffers, GC: often 300-700 MB) must fit. 75% at 1 GiB gets OOMKilled.
- CPU limit = quota per 100 ms: throttling inflates tail latency (model: 50 ms becomes 313 ms). Request CPU, avoid tight limits, set `ActiveProcessorCount`. JVM ignores requests (shares) since JDK 19.
- Flags: `MaxRAMPercentage=70`, `ExitOnOutOfMemoryError`, GC logs to stdout, NMT to measure.

## Kubernetes core

- API server + etcd hold desired state; controllers reconcile (level-triggered, idempotent); scheduler binds; kubelet runs.
- Deployment → ReplicaSet → pods. Defaults: maxSurge 25% (up), maxUnavailable 25% (down), revisionHistoryLimit 10, progressDeadline 600 s, grace period 30 s.
- Probes: startup (started?), readiness (traffic?), liveness (restart?). Defaults period 10 s, timeout 1 s, threshold 3. **No dependencies in liveness.**
- Shutdown: endpoint removal ∥ SIGTERM. preStop sleep 5 s + `server.shutdown=graceful` + grace period > total.

## Networking

- Flat pod network; Service = virtual IP + EndpointSlices; kube-proxy picks per **connection**. HTTP/2 and gRPC need max connection age, client-side or L7 balancing.
- DNS `svc.ns.svc.cluster.local`, `ndots:5`. Gateway API over Ingress for new work. NetworkPolicy: default deny, needs an enforcing CNI.

## Resources and scheduling

- Requests schedule, limits enforce. QoS: Guaranteed, Burstable, BestEffort (evicted first).
- Java: memory request = limit; CPU request, no or loose limit.
- Topology spread across zones; PDB for drains (not crashes), never 0 allowed disruptions.

## Config, state, scaling, operations

- Env vars fixed at start; checksum annotation turns config changes into rollouts. Secrets are base64: KMS at rest, RBAC, external manager, files, workload identity.
- StatefulSet: stable name, DNS, own PVC; volumes retained; use an operator.
- HPA: `ceil(replicas x metric / target)`, 10% tolerance, scale-down window 300 s, utilisation vs requests. Consumers scale on lag (KEDA), at most one per partition. Never scale JVMs on memory.
- Debug: describe → logs --previous → exit code (137 kill, 143 term). CrashLoopBackOff 10 s doubling to 5 min. `kubectl debug --target` + `jcmd` for distroless.
