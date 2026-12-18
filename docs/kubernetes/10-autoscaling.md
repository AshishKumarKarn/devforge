---
level: Senior
summary: Autoscaling on Kubernetes, the HorizontalPodAutoscaler formula with tolerance and the 300 second scale-down window in a runnable model, scaling on the right metric, the Vertical Pod Autoscaler, event-driven scaling with KEDA for queues and Kafka lag, and node autoscaling with Cluster Autoscaler and Karpenter.
objectives:
  - Predict what the HPA will do from its formula and rules
  - Pick the right scaling metric for a service or consumer
  - Combine pod and node autoscaling without surprises
related: [kubernetes/08-scheduling-resources-and-qos.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md, kafka/index.md]
refs: [k8s-hpa, k8s-resources]
---
# Autoscaling

Three layers scale independently:

| Layer | Tool | Changes |
|---|---|---|
| Pods, horizontally | **HorizontalPodAutoscaler** (HPA), KEDA | Replica count |
| Pods, vertically | **Vertical Pod Autoscaler** (VPA) | Requests and limits |
| Nodes | **Cluster Autoscaler**, Karpenter | Number and type of nodes |

## The HPA formula

Every 15 seconds the HPA computes:

`desired = ceil(currentReplicas x currentMetric / targetMetric)`

It skips changes within a **10% tolerance**, and by default scales up immediately but scales down only to the **highest recommendation of the last 300 seconds** (from the 1.38 API reference: scale-up stabilization 0, scale-down 300 s). CPU utilisation is measured **against the request**, so a pod using 600m of a 1000m request is at 60%.

```java title="Hpa.java"
/** The HorizontalPodAutoscaler rule: desired = ceil(current * metric / target), with a 10% tolerance and a 300 s scale-down window. */
public class Hpa {
    public static void main(String[] args) {
        double target = 60;                                           // average CPU utilisation target, percent of requests
        int replicas = 4, min = 2, max = 20;
        double[] load = {240, 250, 260, 400, 700, 700, 650, 300, 280, 260, 250, 240, 240, 240, 240, 240, 240, 240};   // total CPU percent, every 30 s
        java.util.Deque<Integer> recent = new java.util.ArrayDeque<>();
        System.out.println("t(s)  load  per-pod  raw desired  after rules  replicas");
        for (int i = 0; i < load.length; i++) {
            double perPod = load[i] / replicas, ratio = perPod / target;
            int raw = Math.abs(ratio - 1) <= 0.10 ? replicas : (int) Math.ceil(replicas * ratio);
            raw = Math.max(min, Math.min(max, raw));
            recent.addLast(raw); if (recent.size() > 10) recent.removeFirst();          // 300 s of 30 s samples
            int decided = raw >= replicas ? raw : recent.stream().mapToInt(Integer::intValue).max().getAsInt();   // scale down to the highest recent recommendation
            System.out.printf("%4d  %4.0f  %6.1f%%  %11d  %11d  %8d%n", i * 30, load[i], perPod, raw, decided, decided);
            replicas = decided;
        }
    }
}
```

```text title="Output"
t(s)  load  per-pod  raw desired  after rules  replicas
   0   240    60.0%            4            4         4
  30   250    62.5%            4            4         4
  60   260    65.0%            4            4         4
  90   400   100.0%            7            7         7
 120   700   100.0%           12           12        12
 150   700    58.3%           12           12        12
 180   650    54.2%           12           12        12
 210   300    25.0%            5           12        12
 240   280    23.3%            5           12        12
 270   260    21.7%            5           12        12
 300   250    20.8%            5           12        12
 330   240    20.0%            4           12        12
 360   240    20.0%            4           12        12
 390   240    20.0%            4           12        12
 420   240    20.0%            4           12        12
 450   240    20.0%            4           12        12
 480   240    20.0%            4            5         5
 510   240    48.0%            4            5         5
```

- At 0 to 60 s, load is within 10% of target: no change.
- The spike scales 4 to 7 to 12 within a minute.
- Load falls at 210 s, but the replica count holds at 12 for five minutes, then drops to 5. That window prevents flapping when traffic is spiky.
- The HPA reacts **after** the metric rises, and new JVM pods need time to start and warm up. For sharp, predictable peaks, raise `minReplicas` on a schedule or scale ahead, and keep headroom with a target of 50 to 70%.

```mermaid
sequenceDiagram
    %% narration: The metrics server collects pod usage. Every 15 seconds the HPA reads it, applies the formula, tolerance and
    %% narration: stabilization window, and updates the Deployment's replica count. New pods that cannot fit make the
    %% narration: cluster autoscaler add a node, which takes minutes.
    participant M as metrics-server
    participant H as HPA controller
    participant D as Deployment
    participant S as scheduler
    participant CA as cluster autoscaler
    loop every 15 s
        H->>M: average CPU of orders pods vs requests
        M-->>H: 100 percent, target 60 percent
        H->>H: ceil of 7 x 100 / 60 = 12, outside tolerance, scale up now
        H->>D: replicas 12
    end
    D->>S: 5 new pods
    S-->>CA: 2 pods unschedulable, no node fits
    CA->>CA: add a node, ready in 1 to 3 minutes
    Note over H,CA: pod scaling takes seconds, node scaling minutes. Keep some spare node capacity for spikes
```

## Scale on the right metric

| Workload | Good metric | Why |
|---|---|---|
| CPU-bound API | CPU utilisation | Simple, built in |
| I/O-bound API (waits on databases and other services) | Requests per second per pod, or concurrency | CPU stays low while latency climbs |
| Queue or Kafka consumer | **Backlog** (queue depth, consumer lag) | The work is waiting in the queue, not using CPU |
| JVM service | Not memory | The heap grows to its maximum and stays there, so memory never drops and the HPA never scales down |

Custom and external metrics come through the custom metrics API (Prometheus Adapter) or **KEDA**. KEDA scales on Kafka lag, SQS depth, cron schedules and more, and can scale to zero. For Kafka, remember the cap: **replicas beyond the partition count sit idle** ([Kafka consumer groups](../kafka/index.md)).

## VPA and node autoscaling

- **VPA** recommends or sets requests from observed usage. Use it in recommendation mode to right-size, and do not let VPA and HPA act on the same metric (CPU) for the same workload, or they fight.
- **Cluster Autoscaler** adds nodes when pods are unschedulable and removes underused nodes (respecting PDBs). **Karpenter** (AWS and Azure) provisions right-sized nodes directly from pending pods' needs, faster and with better bin-packing.
- Node scale-up takes minutes. Keep headroom with low-priority placeholder pods that real pods preempt.

## Common pitfalls

- **No requests.** CPU utilisation is relative to requests, so the HPA cannot compute it.
- **Probes failing under load.** New pods take load before they are warm, fail readiness, and the HPA adds more. Use startup probes and warm-up.
- **`maxReplicas` above what downstreams can take.** Autoscaling a service can overwhelm its database connection limit (20 pods x pool of 10 = 200 connections).

## Interview angle

??? question "How does the HPA decide how many replicas to run?"
    desired = ceil(current replicas x current metric / target), every 15 seconds, ignoring changes within a 10% tolerance and clamped to min and max. It scales up immediately by default and scales down only to the highest recommendation of the last 5 minutes. Resource utilisation is relative to the pods' requests.

??? question "How would you autoscale a Kafka consumer?"
    On consumer lag, not CPU, using KEDA or an external metric. Cap max replicas at the partition count, because extra consumers in the group sit idle. Account for the rebalance on each scale event, and make sure the downstream can take the higher throughput.
