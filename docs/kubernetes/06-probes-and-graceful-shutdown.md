---
level: Senior
summary: Startup, readiness and liveness probes and what each should check, a runnable model where a liveness probe that checks the database restarts every pod during a database slowdown, Spring Boot probe groups, and graceful shutdown with preStop, SIGTERM, the grace period and the endpoint removal race.
objectives:
  - Choose what each probe type should check
  - Avoid restart cascades caused by liveness probes
  - Shut a Spring Boot pod down without dropping requests
related: [kubernetes/05-pods-deployments-and-rollouts.md, spring-boot/index.md, microservices/index.md]
refs: [k8s-probes, k8s-pod-lifecycle, k8s-hooks]
---
# Probes and graceful shutdown

## Three probes, three questions

| Probe | Question | On failure | Should check |
|---|---|---|---|
| **startupProbe** | Has the app finished starting? | Keep waiting, then restart after `failureThreshold x periodSeconds` | The same endpoint as liveness. Holds liveness and readiness off until it passes |
| **readinessProbe** | Should this pod get traffic now? | Removed from Service endpoints. **Not restarted** | The app can serve: started, warmed up, not shutting down, maybe critical local state |
| **livenessProbe** | Is the process broken beyond recovery? | **Container restarted** | Only the process itself: deadlock, a wedged event loop. **Never external dependencies** |

## The liveness cascade

If liveness checks the database, a slow database makes every pod fail liveness at once, and Kubernetes restarts all of them. The restarted pods spend their startup time unavailable, then fail again:

```java title="ProbeCascade.java"
/** A liveness probe that checks a dependency restarts every pod when that dependency is slow. Readiness would only shed traffic. */
public class ProbeCascade {
    public static void main(String[] args) {
        int pods = 6, period = 10, failureThreshold = 3, startupSeconds = 45;   // probe defaults: 10 s period, 3 failures
        int dbSlowFrom = 60, dbSlowUntil = 150;                                 // the database is slow for 90 s
        for (String design : new String[] {"liveness checks the database", "liveness checks the process only"}) {
            boolean dependent = design.startsWith("liveness checks the database");
            int restarts = 0, servingAt120 = 0; int[] failures = new int[pods]; int[] downUntil = new int[pods];
            for (int t = 0; t <= 240; t += period) {
                for (int p = 0; p < pods; p++) {
                    if (t < downUntil[p]) continue;                             // restarting and warming up
                    boolean healthy = !(dependent && t >= dbSlowFrom && t < dbSlowUntil);
                    failures[p] = healthy ? 0 : failures[p] + 1;
                    if (failures[p] >= failureThreshold) { restarts++; failures[p] = 0; downUntil[p] = t + startupSeconds; }
                }
                if (t == 120) for (int p = 0; p < pods; p++) if (t >= downUntil[p]) servingAt120++;
            }
            System.out.printf("%-34s restarts %2d, pods up at t=120 s: %d of %d%n", design, restarts, servingAt120, pods);
        }
        System.out.println("with the dependency check in readiness instead: 0 restarts, pods stay up and return 503 or degrade until the database recovers");
    }
}
```

```text title="Output"
liveness checks the database       restarts  6, pods up at t=120 s: 0 of 6
liveness checks the process only   restarts  0, pods up at t=120 s: 6 of 6
with the dependency check in readiness instead: 0 restarts, pods stay up and return 503 or degrade until the database recovers
```

A 90-second database slowdown became a total outage. Restarting your service cannot fix someone else's database. Dependency problems belong in readiness (if the pod truly cannot serve anything without that dependency) or, better, in circuit breakers and degraded responses inside the app. Be careful with readiness too: if every pod is unready because of a shared dependency, the Service has no endpoints and clients get connection errors instead of a clear 503.

```mermaid
flowchart TD
    %% narration: When the database slows down, a liveness probe that checks it fails on every pod, Kubernetes restarts them all,
    %% narration: and the service is down while they start. A liveness probe that checks only the process keeps pods up,
    %% narration: and the app degrades or returns errors until the database recovers.
    DB["database slow for 90 s"] --> L1{"liveness checks the database?"}
    L1 -->|yes| R["all pods fail 3 probes, all restart"]
    R --> W["45 s startup each, nothing serving"]
    W --> O["total outage, longer than the database incident"]
    L1 -->|no| P["pods stay up"]
    P --> C["circuit breaker: fast errors or cached, degraded answers"]
    C --> OK["recovers the moment the database does"]
```

## Spring Boot probe groups

On Kubernetes, Spring Boot enables `/actuator/health/liveness` and `/actuator/health/readiness`, driven by its availability state. By default neither includes database or other dependency checks. Keep it that way for liveness:

```yaml title="application.yaml"
management:
  endpoint:
    health:
      probes:
        enabled: true            # automatic on Kubernetes, explicit elsewhere
      group:
        readiness:
          include: readinessState, db   # only if this pod truly cannot serve without the database
server:
  shutdown: graceful             # the default since Boot 2.3
spring:
  lifecycle:
    timeout-per-shutdown-phase: 30s
```

Readiness goes to `REFUSING_TRAFFIC` as soon as shutdown begins, and the app can set it itself (for example while a cache warms) by publishing an `AvailabilityChangeEvent`.

## Graceful shutdown and the endpoint race

When a pod is deleted, two things happen **in parallel**: the kubelet starts terminating the container, and the endpoints controller removes the pod from the Service. The removal takes a few seconds to reach every kube-proxy, ingress controller and client-side load balancer. If the app stops accepting connections immediately, requests still being routed to it fail:

```mermaid
sequenceDiagram
    %% narration: Deleting a pod triggers two parallel paths. The endpoint removal takes seconds to reach every proxy.
    %% narration: The preStop sleep keeps the app serving during that window. Then SIGTERM starts Spring's graceful shutdown,
    %% narration: which finishes in-flight requests before the JVM exits. SIGKILL comes only if the grace period runs out.
    participant A as API server
    participant E as endpoints controller and proxies
    participant K as kubelet
    participant P as orders pod, Spring Boot
    A->>E: pod marked Terminating
    A->>K: pod marked Terminating
    par endpoint removal
        E->>E: remove pod IP from EndpointSlices, proxies update over 1 to 5 s
    and container shutdown
        K->>P: run preStop, sleep 5 s, still serving
    end
    K->>P: SIGTERM
    P->>P: readiness REFUSING_TRAFFIC, stop accepting, finish in-flight requests
    P-->>K: JVM exits 0
    Note over K,P: if still running at terminationGracePeriodSeconds, 45 s here, SIGKILL
```

The [rolling update model](05-pods-deployments-and-rollouts.md) put a number on it: at 200 requests per second and 3 seconds of propagation, no preStop delay means about 600 failed requests per pod per rollout. The fix:

- `lifecycle.preStop.sleep.seconds: 5` (the built-in sleep action, no shell needed in the image).
- `server.shutdown: graceful` so in-flight requests finish after `SIGTERM`.
- `terminationGracePeriodSeconds` greater than preStop plus the longest request plus shutdown phases (45 s in the manifest).
- The JVM as PID 1 so it actually receives `SIGTERM` ([lesson 1](01-containers-from-first-principles.md)).

Consumers need the same care: a Kafka consumer should stop polling, commit offsets and leave the group on `SIGTERM`, which Spring Kafka does on context close.

## Probe tuning

- **Slow starters**: use a startupProbe (`failureThreshold x periodSeconds` covers the worst start) instead of a long `initialDelaySeconds` on liveness.
- **Timeouts**: the default 1 s timeout is tight for a JVM in a GC pause. 2 to 5 s is common for liveness.
- **Make probes cheap**: no work per call, no logging every probe.
- **Separate port** (`management.server.port`) keeps probes working when the main connector's thread pool is saturated, but then they no longer prove the main port serves.

## Interview angle

??? question "What should a liveness probe check?"
    Only whether the process itself is broken in a way a restart fixes: deadlock, a wedged event loop. Never external dependencies, because a shared dependency failing makes every pod fail liveness together and Kubernetes restarts the whole fleet. Dependencies belong in circuit breakers, or carefully in readiness.

??? question "How do you avoid dropped requests during a rollout?"
    Readiness so new pods get traffic only when ready. On the old pods, a preStop sleep covers the seconds it takes for endpoint removal to reach every proxy. After that, Spring's graceful shutdown finishes in-flight requests on SIGTERM. Set a termination grace period longer than all of it, and run the JVM as PID 1 so the signal arrives.
