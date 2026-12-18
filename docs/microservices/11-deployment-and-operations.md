---
level: Senior
priority: critical
summary: Running services on Kubernetes without dropping requests, liveness, readiness and startup probes with Spring Boot 4.2's probe defaults, graceful shutdown and a runnable timeline showing why a preStop pause matters, resource sizing for the JVM, rolling, blue-green and canary releases, and the operational checklist per service.
objectives:
  - Configure probes and shutdown so deploys drop no requests
  - Size JVM containers and autoscaling sensibly
  - Release with canaries and automatic rollback
related: [hld/00-foundations/18-microservice-data-patterns/05-deployment-strategies.md, spring-boot/09-production-readiness.md, hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md]
refs: [k8s-probes, k8s-pod-lifecycle, boot-graceful-shutdown, boot-actuator-endpoints, k8s-deploy, argo-rollouts]
---
# Deployment and operations

## A deploy is a shutdown and a startup

Every release stops old instances and starts new ones, many times a day across the fleet. If either step drops requests, users see errors on every deploy. Most of this lesson is about those two moments.

## Probes

| Probe | Question | On failure | Spring Boot endpoint |
|---|---|---|---|
| **startup** | has the application finished starting? | keep waiting (until its limit), then restart | use the liveness endpoint with a generous threshold |
| **liveness** | is the process broken beyond recovery? | **restart** the container | `/actuator/health/liveness` |
| **readiness** | should it receive traffic now? | **remove from load balancing**, no restart | `/actuator/health/readiness` |

From the Spring Boot 4.2.1 jars: `management.endpoint.health.probes.enabled` defaults to **true**, so the liveness and readiness groups exist without configuration, and `management.endpoints.web.exposure.include` defaults to `health` only.

The rule that prevents outages: **liveness must not check dependencies.** If the database is down and liveness fails, Kubernetes restarts every instance at once, which fixes nothing and adds a restart storm. Put dependency checks, if any, in readiness, and think hard even then: if all instances go unready together, the service is down rather than degraded.

```yaml
startupProbe:
  httpGet: { path: /actuator/health/liveness, port: 8080 }
  periodSeconds: 5
  failureThreshold: 30            # up to 150 s to start
livenessProbe:
  httpGet: { path: /actuator/health/liveness, port: 8080 }
  periodSeconds: 10
  failureThreshold: 3
readinessProbe:
  httpGet: { path: /actuator/health/readiness, port: 8080 }
  periodSeconds: 5
  failureThreshold: 2
```

## Shutting down without dropping requests

When Kubernetes deletes a pod, it runs the preStop hook (if there is one), then sends `SIGTERM`; **at the same time** it starts removing the pod from Service endpoints. That removal takes a few seconds to reach every node and load balancer, and during that time traffic still arrives. This model counts requests routed to the pod in the 3 seconds after `SIGTERM` (plus the second before):

```java title="ShutdownDrain.java"
public class ShutdownDrain {
    // Timeline of one pod being replaced, in milliseconds after Kubernetes sends SIGTERM (t = 0).
    static final int ROUTED_UNTIL = 3_000;    // load balancers and kube-proxy still send traffic until this point
    static final int REQUEST_MS = 400;        // each request takes this long
    static final int EVERY_MS = 10;           // a new request arrives this often

    /** stopAcceptingAt: when the server refuses new requests. killAt: when the process exits. */
    static void run(String name, int stopAcceptingAt, int killAt) {
        int refused = 0, cut = 0, ok = 0;
        for (int t = -1_000; t < ROUTED_UNTIL; t += EVERY_MS) {   // traffic routed to this pod
            if (t >= stopAcceptingAt) refused++;                   // connection refused or reset
            else if (t + REQUEST_MS > killAt) cut++;               // in flight when the process died
            else ok++;
        }
        System.out.printf("%-46s ok=%d refused=%d cut off=%d%n", name, ok, refused, cut);
    }

    public static void main(String[] args) {
        run("immediate exit on SIGTERM", 0, 0);
        run("graceful shutdown, no preStop", 0, 30_000);
        run("preStop sleep 5 s, then graceful shutdown", 5_000, 5_000 + 30_000);
    }
}
```

```text title="Output"
immediate exit on SIGTERM                      ok=61 refused=300 cut off=39
graceful shutdown, no preStop                  ok=100 refused=300 cut off=0
preStop sleep 5 s, then graceful shutdown      ok=400 refused=0 cut off=0
```

- **Immediate exit** loses both the requests in flight and those still being routed.
- **Graceful shutdown alone** finishes in-flight work but **refuses** every request that arrives before the routing change has propagated: 300 errors per deploy in this model.
- A **preStop pause** keeps serving while the endpoint removal propagates; then graceful shutdown drains in-flight work. Zero errors.

Spring Boot 4.2.1 defaults: `server.shutdown=graceful` and `spring.lifecycle.timeout-per-shutdown-phase=30s`. Add the pause and make the grace period cover pause plus drain:

```yaml
spec:
  terminationGracePeriodSeconds: 45        # default 30; must exceed preStop + drain
  containers:
    - name: orders
      lifecycle:
        preStop:
          sleep:
            seconds: 5                     # or exec: sleep 5 on older clusters
```

Consumers shut down too: stop polling, finish the current batch, commit offsets, then exit; the outbox relay finishes or abandons its batch (rows stay unsent and are picked up by another instance).

## Starting up

- Mark the service ready only when it can serve: caches warmed, connections opened, migrations done (Boot publishes `ReadinessState.ACCEPTING_TRAFFIC` after startup).
- Run schema migrations **before** the rollout or as a separate job, and only [backward-compatible ones](../hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md): during a rolling update old and new versions share the database.
- JVM start time matters for autoscaling; CDS archives and AOT caching shorten it ([packaging and startup](../spring-boot/09-production-readiness.md#packaging-and-startup)).

## Resources for a JVM in a container

- The JVM sizes its heap from the container's memory limit: for most container sizes the default maximum heap is a quarter of it. Set `-XX:MaxRAMPercentage=75` (or an explicit `-Xmx`) and leave room for metaspace, thread stacks, direct buffers and the code cache.
- Set the memory **request equal to the limit** for JVM services: exceeding the limit is an OOM kill, not a slowdown.
- CPU limits cause throttling, which shows up as latency spikes and slow GC; many teams set CPU requests and no CPU limit, or a generous one.
- Autoscale on a signal that tracks load and recovers fast (requests per pod, CPU), not memory; JVM memory rarely shrinks.

## Releasing

| Strategy | How | Rollback |
|---|---|---|
| rolling update | replace instances a few at a time (`maxSurge`, `maxUnavailable`) | roll back the Deployment, minutes |
| blue-green | full new copy, switch traffic at once | switch back, seconds; double capacity during release |
| **canary** | send a small share of traffic to the new version, compare SLIs, increase in steps | stop the canary; automated with Argo Rollouts or Flagger |

Canaries compare the new version's error rate and latency against the old one and roll back automatically on regression ([deployment strategies](../hld/00-foundations/18-microservice-data-patterns/05-deployment-strategies.md)). Every deploy must be compatible with the previous version running at the same time: APIs, events and schema.

## The operational checklist per service

```mermaid
flowchart TD
    A["owned by one team, with on-call"] --> B["SLOs and alerts on symptoms"]
    B --> C["timeouts, retries, breakers per dependency"]
    C --> D["probes, graceful shutdown, preStop pause"]
    D --> E["resource requests and limits, autoscaling"]
    E --> F["dashboards, traces, structured logs"]
    F --> G["runbook and rollback tested"]
```

## Engineering scenario

Every deploy of the orders service caused a burst of about 300 errors at the gateway, accepted as "deploy noise" for months. The gateway logs showed connection refused errors to pods that had already received `SIGTERM`. Graceful shutdown was on, but there was no preStop pause. Adding a 5-second pause and raising the grace period to 45 s removed the errors; the error-budget burn per deploy fell to zero.

## Common mistakes

- Liveness probes that check the database.
- No preStop pause, so every deploy drops requests.
- A grace period shorter than pause plus drain, so pods are killed mid-request.
- Memory limits without matching heap settings, then OOM kills.
- Schema changes deployed with the code that needs them, breaking the old version during the rollout.

## Interview questions

??? question "What is the difference between liveness and readiness probes?"
    Liveness asks whether the process must be restarted; readiness asks whether it should receive traffic. Failing readiness removes the pod from load balancing without restarting it. Liveness should not depend on external systems, or a dependency outage restarts every instance.

??? question "How do you deploy without dropping requests?"
    A preStop pause so the pod keeps serving while endpoint removal propagates, graceful shutdown to drain in-flight requests, a termination grace period longer than both, readiness that turns on only when the instance can serve, and backward-compatible changes so old and new versions coexist.

??? question "How do you size a Java service's container?"
    Set the memory request equal to the limit, the heap to about 75 percent of it with MaxRAMPercentage, and leave the rest for non-heap memory; set CPU requests from measured load and avoid tight CPU limits that throttle; autoscale on request rate or CPU.

## Exercises

1. In `ShutdownDrain`, set the routing delay to 8 s with a 5 s preStop pause. What fails, and what pause would you choose?
2. Write the canary analysis for the payments service: metrics, thresholds and step sizes.

## Summary

Probes: startup for slow starts, liveness for restarts (never dependency checks), readiness for traffic; Boot 4.2 enables both probe groups by default. To stop without errors, add a preStop pause before Boot's graceful shutdown and set the grace period to cover both. Size JVM containers by heap percentage, avoid tight CPU limits, keep every release compatible with the previous version, and release with automated canaries.
