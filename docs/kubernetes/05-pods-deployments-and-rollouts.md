---
level: Intermediate
summary: Pods, ReplicaSets and Deployments, a complete production manifest validated against the Kubernetes 1.38 schema, rolling updates with maxSurge and maxUnavailable in a runnable model, rollbacks and revision history, and when to use canary or blue-green releases instead.
objectives:
  - Write a production Deployment for a Java service
  - Predict a rolling update from maxSurge and maxUnavailable
  - Roll back and choose a release strategy
related: [kubernetes/04-kubernetes-architecture-and-reconciliation.md, kubernetes/06-probes-and-graceful-shutdown.md, microservices/index.md]
refs: [k8s-deploy, k8s-disruptions]
---
# Pods, Deployments and rollouts

- A **pod** is one or more containers that share a network namespace (one IP, talk over `localhost`) and volumes, scheduled together on one node. Pods are disposable: they get a new IP and name every time.
- A **ReplicaSet** keeps N identical pods running.
- A **Deployment** manages ReplicaSets to roll out new versions: each change to the pod template creates a new ReplicaSet and shifts pods from the old one to the new.

You almost never create pods or ReplicaSets directly. You write Deployments (stateless services), StatefulSets ([lesson 9](09-config-secrets-and-statefulsets.md)), Jobs and CronJobs (batch) or DaemonSets (one pod per node: log shippers, node agents).

## A production Deployment

Every field below passes validation against the official Kubernetes 1.38 OpenAPI schema. The comments explain the choices, and later lessons cover each part:

```yaml title="orders.yaml"
apiVersion: apps/v1
kind: Deployment
metadata:
  name: orders
  labels: {app: orders}
spec:
  replicas: 3
  revisionHistoryLimit: 5
  strategy:
    type: RollingUpdate
    rollingUpdate: {maxSurge: 25%, maxUnavailable: 0}     # never drop below 3 ready pods
  selector:
    matchLabels: {app: orders}
  template:
    metadata:
      labels: {app: orders}
      annotations:
        checksum/config: "3f1c9a0e7b2d"                    # set by the deploy tool: config change -> rollout
    spec:
      terminationGracePeriodSeconds: 45
      securityContext: {runAsNonRoot: true, seccompProfile: {type: RuntimeDefault}}
      topologySpreadConstraints:
        - {maxSkew: 1, topologyKey: topology.kubernetes.io/zone, whenUnsatisfiable: ScheduleAnyway, labelSelector: {matchLabels: {app: orders}}}
      containers:
        - name: orders
          image: registry.example.com/shop/orders:1.4.2@sha256:6f1d2c3b4a5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8
          ports: [{name: http, containerPort: 8080}]
          env:
            - {name: JAVA_TOOL_OPTIONS, value: "-XX:MaxRAMPercentage=70 -XX:+ExitOnOutOfMemoryError"}
            - name: DB_PASSWORD
              valueFrom: {secretKeyRef: {name: orders-db, key: password}}
          envFrom: [{configMapRef: {name: orders-config}}]
          resources:
            requests: {cpu: 500m, memory: 1Gi}
            limits: {memory: 1Gi}                          # memory limit = request; no CPU limit to avoid throttling
          startupProbe:
            httpGet: {path: /actuator/health/liveness, port: http}
            periodSeconds: 5
            failureThreshold: 30                           # up to 150 s to start
          livenessProbe:
            httpGet: {path: /actuator/health/liveness, port: http}
          readinessProbe:
            httpGet: {path: /actuator/health/readiness, port: http}
            periodSeconds: 5
          lifecycle:
            preStop:
              sleep: {seconds: 5}                          # let endpoint removal propagate before shutdown
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
          volumeMounts: [{name: tmp, mountPath: /tmp}]
      volumes: [{name: tmp, emptyDir: {}}]
---
apiVersion: v1
kind: Service
metadata: {name: orders}
spec:
  selector: {app: orders}
  ports: [{name: http, port: 80, targetPort: http}]
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: {name: orders}
spec:
  minAvailable: 2
  selector: {matchLabels: {app: orders}}
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: {name: orders}
spec:
  scaleTargetRef: {apiVersion: apps/v1, kind: Deployment, name: orders}
  minReplicas: 3
  maxReplicas: 20
  metrics:
    - type: Resource
      resource: {name: cpu, target: {type: Utilization, averageUtilization: 60}}
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies: [{type: Percent, value: 50, periodSeconds: 60}]
---
apiVersion: v1
kind: ConfigMap
metadata: {name: orders-config}
data:
  SPRING_PROFILES_ACTIVE: prod
  ORDERS_PAYMENT_TIMEOUT_MS: "800"
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: orders}
spec:
  podSelector: {matchLabels: {app: orders}}
  policyTypes: [Ingress]
  ingress:
    - from: [{podSelector: {matchLabels: {app: gateway}}}]
      ports: [{port: 8080, protocol: TCP}]
```

Defaults worth knowing, from the 1.38 API reference: `maxSurge` and `maxUnavailable` 25%, `revisionHistoryLimit` 10, `progressDeadlineSeconds` 600, `terminationGracePeriodSeconds` 30, probe period 10 s with timeout 1 s and failure threshold 3.

## A rolling update, step by step

`maxSurge` is how many extra pods may exist during the rollout (rounded up); `maxUnavailable` is how many may be missing from the desired count (rounded down). This model shows the rollout as rounds; the real controller works continuously, but the counts follow the same rules:

```java title="RollingUpdate.java"
import java.util.*;

/** A Deployment rollout with maxSurge and maxUnavailable, then the shutdown race that drops requests without a preStop delay. */
public class RollingUpdate {
    public static void main(String[] args) {
        int replicas = 10;
        int maxSurge = (int) Math.ceil(replicas * 0.25), maxUnavailable = (int) Math.floor(replicas * 0.25);   // defaults 25%, rounded as Kubernetes does
        System.out.printf("replicas %d, maxSurge %d (25%%, rounded up), maxUnavailable %d (25%%, rounded down)%n", replicas, maxSurge, maxUnavailable);
        int old = replicas, created = 0, ready = 0, round = 0;
        while (old > 0 || ready < replicas) {
            round++;
            created = Math.min(replicas, replicas + maxSurge - old);                 // surge: total may reach replicas + maxSurge
            System.out.printf("  round %d: create new -> old %2d, new %2d (ready %2d), total %2d, available %2d%n", round, old, created, ready, old + created, old + ready);
            old = Math.max(0, Math.min(old, replicas - maxUnavailable - ready));    // keep at least replicas - maxUnavailable available
            System.out.printf("           scale old -> old %2d, new %2d (ready %2d), total %2d, available %2d%n", old, created, ready, old + created, old + ready);
            ready = created;                                                         // new pods pass their readiness probes
            System.out.printf("           new ready -> old %2d, new %2d (ready %2d), total %2d, available %2d%n", old, created, ready, old + created, old + ready);
        }

        // Termination: endpoints removal and SIGTERM happen in parallel. Load balancers keep sending for a few seconds.
        System.out.println("pod termination at 200 requests/s per pod, endpoints update reaches all proxies after 3 s:");
        double propagation = 3.0;
        for (double preStopSleep : new double[] {0, 5}) {
            double stopsAccepting = preStopSleep;                             // the app closes its listener after preStop
            double failedSeconds = Math.max(0, propagation - stopsAccepting);
            System.out.printf("  preStop sleep %.0f s: %.0f requests sent to a closed port%n", preStopSleep, failedSeconds * 200);
        }
    }
}
```

```text title="Output"
replicas 10, maxSurge 3 (25%, rounded up), maxUnavailable 2 (25%, rounded down)
  round 1: create new -> old 10, new  3 (ready  0), total 13, available 10
           scale old -> old  8, new  3 (ready  0), total 11, available  8
           new ready -> old  8, new  3 (ready  3), total 11, available 11
  round 2: create new -> old  8, new  5 (ready  3), total 13, available 11
           scale old -> old  5, new  5 (ready  3), total 10, available  8
           new ready -> old  5, new  5 (ready  5), total 10, available 10
  round 3: create new -> old  5, new  8 (ready  5), total 13, available 10
           scale old -> old  3, new  8 (ready  5), total 11, available  8
           new ready -> old  3, new  8 (ready  8), total 11, available 11
  round 4: create new -> old  3, new 10 (ready  8), total 13, available 11
           scale old -> old  0, new 10 (ready  8), total 10, available  8
           new ready -> old  0, new 10 (ready 10), total 10, available 10
pod termination at 200 requests/s per pod, endpoints update reaches all proxies after 3 s:
  preStop sleep 0 s: 600 requests sent to a closed port
  preStop sleep 5 s: 0 requests sent to a closed port
```

- With the defaults on 10 replicas, availability dips to 8 during the rollout. If you sized the service to need all 10, set `maxUnavailable: 0` (as in the manifest above) and pay with extra capacity during the rollout.
- **Readiness gates the rollout.** A new pod counts as available only after its readiness probe passes (and `minReadySeconds`). A version that never gets ready stops the rollout, and the old pods keep serving.
- The last lines are the shutdown race, covered in [the next lesson](06-probes-and-graceful-shutdown.md).

```mermaid
stateDiagram-v2
    %% narration: A Deployment change creates a new ReplicaSet and shifts pods across while readiness probes pass.
    %% narration: If new pods never become ready within the progress deadline, the rollout is marked as failed and you roll back.
    [*] --> Progressing: pod template changed
    Progressing --> Progressing: new pod ready, scale old down
    Progressing --> Complete: all replicas updated and available
    Progressing --> Failed: no progress within progressDeadlineSeconds
    Failed --> Progressing: kubectl rollout undo
    Complete --> [*]
```

## Rollback

```text title="Rollout commands"
kubectl rollout status deployment/orders --timeout=5m   # wait; non-zero exit if it fails, use it in CD
kubectl rollout history deployment/orders               # revisions kept (revisionHistoryLimit)
kubectl rollout undo deployment/orders                  # back to the previous ReplicaSet
kubectl rollout undo deployment/orders --to-revision=7
```

Rollback scales the old ReplicaSet back up, which is fast because its image is still on the nodes. It does not undo database migrations, so keep schema changes backward compatible ([zero-downtime schema changes](../hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md)). In GitOps, revert the commit instead, or the next sync re-applies the bad version.

## Release strategies

| Strategy | How | Good for | Cost |
|---|---|---|---|
| Rolling update | Built in | Most stateless services | Old and new run side by side; both must work together |
| Recreate | `strategy: Recreate` | Versions that cannot coexist | Downtime |
| Canary | Second Deployment or a tool (Argo Rollouts, Flagger) sends 1-10% to the new version, analyses metrics, then promotes | Risky changes; services with good metrics | Tooling, metric analysis |
| Blue-green | Full second environment, switch the Service selector or route | Fast, all-at-once switch and rollback | Double capacity during release |

A plain Deployment canary splits traffic by pod count (1 new pod among 10 = about 10%). Precise percentages, header-based routing and automated analysis need a service mesh, Gateway API weights or a rollout controller.

## Common pitfalls

- **No readiness probe.** Pods take traffic before the app has started, and the rollout cannot detect a broken version.
- **`latest` or a reused tag.** Changing the image content without changing the pod template does not trigger a rollout at all.
- **No PodDisruptionBudget.** Node drains during cluster upgrades can take down every replica at once.

## Interview angle

??? question "How does a Deployment do a zero-downtime rollout?"
    It creates a new ReplicaSet and shifts pods across, bounded by maxSurge (extra pods allowed) and maxUnavailable (pods allowed missing). New pods count only once readiness passes, so a broken version stalls instead of replacing the old one. Zero downtime also needs graceful shutdown on the old pods and versions that can run side by side.

??? question "Rolling update, canary or blue-green?"
    Rolling for most stateless services. Canary when the change is risky and you have metrics to judge a small slice of traffic automatically. Blue-green when you need an instant switch and rollback and can afford double capacity. Recreate only when versions cannot coexist.
