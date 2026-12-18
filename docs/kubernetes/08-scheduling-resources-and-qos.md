---
level: Senior
summary: How the scheduler places pods by requests, not usage, with a runnable model of a node that is half reserved but out of memory, QoS classes and the eviction order under memory pressure, affinity, taints and topology spread across zones, PodDisruptionBudgets, and namespaces with quotas.
objectives:
  - Set requests and limits that schedule and survive pressure
  - Predict QoS class and eviction order
  - Spread replicas across nodes and zones and protect them during drains
related: [kubernetes/03-the-jvm-in-a-container.md, kubernetes/10-autoscaling.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md]
refs: [k8s-scheduler, k8s-resources, k8s-qos, k8s-eviction, k8s-spread, k8s-disruptions]
---
# Scheduling, resources and QoS

## Requests schedule, limits enforce

| | `requests` | `limits` |
|---|---|---|
| Used by | The **scheduler**: a pod fits a node if the sum of requests fits its allocatable capacity | The **kernel**, via cgroups at run time |
| CPU | Guaranteed share under contention | Hard quota, throttled above it ([lesson 3](03-the-jvm-in-a-container.md)) |
| Memory | Reserved for placement | Killed (OOMKilled) above it |

The scheduler never looks at real usage. Pods that use far more than they request, or request nothing, overcommit the node:

```java title="SchedulerSim.java"
import java.util.*;

/** The scheduler places pods by their REQUESTS, not their real usage. Under memory pressure, the kubelet evicts by QoS class. */
public class SchedulerSim {
    record Pod(String name, int cpuReqM, int memReqMi, int memLimitMi, int memUsedMi) {
        String qos() {
            if (cpuReqM == 0 && memReqMi == 0 && memLimitMi == 0) return "BestEffort";
            if (memLimitMi == memReqMi && memLimitMi > 0) return "Guaranteed";
            return "Burstable";
        }
    }
    static final class Node {
        final String name; final int cpuM, memMi; final List<Pod> pods = new ArrayList<>();
        Node(String n, int c, int m) { name = n; cpuM = c; memMi = m; }
        int cpuReq() { return pods.stream().mapToInt(Pod::cpuReqM).sum(); }
        int memReq() { return pods.stream().mapToInt(Pod::memReqMi).sum(); }
        int memUsed() { return pods.stream().mapToInt(Pod::memUsedMi).sum(); }
    }

    public static void main(String[] args) {
        List<Node> nodes = List.of(new Node("node-a", 4000, 8192), new Node("node-b", 4000, 8192));
        List<Pod> pods = List.of(
            new Pod("api-1", 1000, 2048, 2048, 1900), new Pod("api-2", 1000, 2048, 2048, 1900),
            new Pod("worker-1", 500, 1024, 4096, 3500), new Pod("worker-2", 500, 1024, 4096, 3600),
            new Pod("batch-1", 0, 0, 0, 1200), new Pod("batch-2", 0, 0, 0, 1200));
        for (Pod p : pods) {
            // Filter: nodes where the requests fit. Score: least requested memory (spread).
            Node best = nodes.stream().filter(n -> n.cpuReq() + p.cpuReqM() <= n.cpuM && n.memReq() + p.memReqMi() <= n.memMi)
                .min(Comparator.comparingInt(Node::memReq)).orElseThrow();
            best.pods.add(p);
        }
        for (Node n : nodes) {
            System.out.printf("%s: requests %d/%d Mi, actual use %d/%d Mi  %s%n", n.name, n.memReq(), n.memMi, n.memUsed(), n.memMi,
                n.pods.stream().map(p -> p.name() + "(" + p.qos() + ")").toList());
            if (n.memUsed() > n.memMi * 0.9) {
                // Eviction order: BestEffort first, then Burstable using the most above its request, Guaranteed last.
                List<Pod> order = new ArrayList<>(n.pods);
                order.sort(Comparator.comparingInt((Pod p) -> switch (p.qos()) { case "BestEffort" -> 0; case "Burstable" -> 1; default -> 2; })
                    .thenComparingInt(p -> -(p.memUsedMi() - p.memReqMi())));
                int used = n.memUsed(); List<String> evicted = new ArrayList<>();
                for (Pod p : order) { if (used <= n.memMi * 0.9) break; used -= p.memUsedMi(); evicted.add(p.name()); }
                System.out.println("   memory pressure: kubelet evicts " + evicted + ", node back to " + used + " Mi");
            }
        }
    }
}
```

```text title="Output"
node-a: requests 3072/8192 Mi, actual use 7800/8192 Mi  [api-1(Guaranteed), worker-1(Burstable), batch-1(BestEffort), batch-2(BestEffort)]
   memory pressure: kubelet evicts [batch-1], node back to 6600 Mi
node-b: requests 3072/8192 Mi, actual use 5500/8192 Mi  [api-2(Guaranteed), worker-2(Burstable)]
```

node-a looked 37% full to the scheduler while actually 95% used. The two batch pods requested nothing, and worker-1 used 3.5 GB against a 1 GB request. When memory runs short, the kubelet evicts by QoS class.

## QoS classes

| Class | Rule | Under node memory pressure |
|---|---|---|
| **Guaranteed** | Every container has CPU and memory requests equal to limits | Evicted last |
| **Burstable** | At least one request or limit, not Guaranteed | Evicted by how far usage exceeds the request |
| **BestEffort** | No requests or limits at all | Evicted first |

For Java services: **memory request = memory limit** (the JVM uses what it is given and rarely gives it back, so a gap only invites eviction), and a CPU request with no or a higher CPU limit. That makes the pod Burstable but with predictable memory, a common and sound choice. Guaranteed needs CPU limits too.

```mermaid
flowchart TD
    %% narration: When a node runs low on memory, the kubelet first evicts BestEffort pods, then Burstable pods using the most
    %% narration: memory above their requests, and Guaranteed pods last. Separately, a container that exceeds its own memory limit
    %% narration: is OOM killed by the kernel regardless of class.
    P["node memory below eviction threshold"] --> B["evict BestEffort pods"]
    B --> C{"still under pressure?"}
    C -->|yes| U["evict Burstable pods, largest usage above request first"]
    U --> D{"still under pressure?"}
    D -->|yes| G["evict Guaranteed pods, last resort"]
    C -->|no| OK["stop"]
    D -->|no| OK
```

## Placing pods

| Tool | What it says | Example |
|---|---|---|
| `nodeSelector` / node affinity | Run only on nodes with these labels | GPU nodes, arm64 nodes |
| Taints and tolerations | Nodes repel pods unless they tolerate the taint | Dedicated nodes for Kafka; spot instances |
| Pod anti-affinity | Do not co-locate with pods like these | One Kafka broker per node |
| **Topology spread constraints** | Keep replicas balanced across a topology key | Spread across zones (`topology.kubernetes.io/zone`) with `maxSkew: 1` |
| PriorityClass | Who gets preempted when the cluster is full | Critical services preempt batch |

Spread across **zones** for availability: with three replicas in one zone, losing that zone loses the service. The manifest in [lesson 5](05-pods-deployments-and-rollouts.md) uses `whenUnsatisfiable: ScheduleAnyway` (a preference); `DoNotSchedule` makes it a hard rule that can leave pods pending.

## PodDisruptionBudgets

Voluntary disruptions (node drains for upgrades, the cluster autoscaler removing nodes) go through the **eviction API**, which honours PodDisruptionBudgets. `minAvailable: 2` on a 3-replica service lets a drain evict one pod at a time and wait for its replacement to become ready.

- A PDB does **not** protect against involuntary disruptions: node crashes, kernel OOM kills.
- `minAvailable` equal to replicas (or `maxUnavailable: 0`) blocks every drain forever, and cluster upgrades stall. Leave room for at least one.

## Namespaces, quotas and limits

Namespaces separate teams and environments. Add a **ResourceQuota** (total requests, limits and object counts per namespace) and a **LimitRange** (default requests and limits for containers that set none), so a pod without requests does not become BestEffort by accident.

## Common pitfalls

- **No requests.** BestEffort pods, overcommitted nodes, first to be evicted.
- **Requests far above real usage.** Nodes look full while idle; you pay for reserved, unused capacity. Right-size from metrics (the VPA in recommendation mode helps, [lesson 10](10-autoscaling.md)).
- **Pending pods.** `kubectl describe pod` shows the scheduler's reason, for example `0/6 nodes are available: 3 Insufficient memory, 3 node(s) had untolerated taint`.

## Interview angle

??? question "What is the difference between requests and limits?"
    Requests are what the scheduler reserves: a pod is placed only where the sum of requests fits. Limits are enforced at run time by cgroups: above the CPU limit the container is throttled, above the memory limit it is OOM killed. Together they set the QoS class, which decides eviction order under node pressure.

??? question "How do you make a service survive a zone failure and a cluster upgrade?"
    Enough replicas to serve with one zone gone, spread with topology spread constraints on the zone key. A PodDisruptionBudget so drains evict one pod at a time. Readiness probes and graceful shutdown so each eviction is clean. Requests sized so replacements can be scheduled.
