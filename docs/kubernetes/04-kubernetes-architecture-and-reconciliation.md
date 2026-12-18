---
level: Intermediate
summary: How Kubernetes works, the control plane and node components, desired state in the API server and etcd, controllers that reconcile it with a runnable model through crashes, node loss and scaling, the path from kubectl apply to a running pod, and labels and selectors.
objectives:
  - Explain the role of each control plane and node component
  - Explain reconciliation and why Kubernetes is declarative
  - Trace what happens after kubectl apply
related: [kubernetes/05-pods-deployments-and-rollouts.md, hld/00-foundations/20-operating-at-scale/index.md, hld/00-foundations/05-distributed-fundamentals/03-gossip-protocol.md]
refs: [k8s-components, k8s-controller]
---
# Kubernetes architecture and reconciliation

Kubernetes is a database of **desired state** plus a set of **controllers** that keep making the real world match it. You never tell it "start three pods". You record "there should be three pods", and something notices and makes it so, again and again.

## The components

| Component | Where | Job |
|---|---|---|
| **kube-apiserver** | Control plane | The only door to cluster state. Authenticates, authorizes, validates, runs admission, stores objects |
| **etcd** | Control plane | Consistent key-value store (Raft) holding every object |
| **kube-scheduler** | Control plane | Picks a node for each unscheduled pod ([lesson 8](08-scheduling-resources-and-qos.md)) |
| **kube-controller-manager** | Control plane | Runs the built-in controllers: Deployment, ReplicaSet, Node, Job, EndpointSlice ... |
| **kubelet** | Every node | Makes the pods assigned to its node run, via the container runtime, and reports status |
| **kube-proxy** (or an eBPF CNI) | Every node | Programs Service virtual IPs into iptables, IPVS or eBPF ([lesson 7](07-services-ingress-and-networking.md)) |
| Container runtime | Every node | containerd or CRI-O: pulls images and starts containers |

Nothing talks to etcd except the API server, and the components do not call each other: they all **watch** the API server and write back to it.

## Reconciliation

Every controller runs the same loop: read desired state, observe actual state, act to close the gap. The loop is level-triggered (it looks at the current state, not at the events that led there) and idempotent (running it twice with nothing changed does nothing), which is why Kubernetes survives missed events and restarts.

```java title="Reconciler.java"
import java.util.*;

/** The core idea of Kubernetes: controllers compare desired state with observed state and act to close the gap, forever. */
public class Reconciler {
    record Pod(String name, String node, boolean running) {}

    public static void main(String[] args) {
        int desired = 3; List<Pod> pods = new ArrayList<>(); int seq = 0;
        Set<String> nodes = new TreeSet<>(List.of("node-a", "node-b", "node-c"));
        String[] events = {"start", "", "pod crashes", "", "node-b lost", "", "scale to 5", "", "scale to 2", ""};
        for (int tick = 0; tick < events.length; tick++) {
            String ev = events[tick];
            if (ev.equals("pod crashes")) pods.set(0, new Pod(pods.get(0).name(), pods.get(0).node(), false));
            if (ev.equals("node-b lost")) { nodes.remove("node-b"); pods.removeIf(p -> p.node().equals("node-b")); }
            if (ev.startsWith("scale to")) desired = Integer.parseInt(ev.substring(9));

            // Reconcile: observe, diff, act. Idempotent: running it again with no change does nothing.
            List<String> actions = new ArrayList<>();
            for (ListIterator<Pod> it = pods.listIterator(); it.hasNext(); ) {
                Pod p = it.next();
                if (!p.running()) { it.remove(); actions.add("delete failed " + p.name()); }
            }
            while (pods.size() < desired) {
                String node = nodes.stream().min(Comparator.comparingLong(n -> pods.stream().filter(p -> p.node().equals(n)).count())).get();
                Pod p = new Pod("web-" + (++seq), node, true); pods.add(p); actions.add("create " + p.name() + " on " + node);
            }
            while (pods.size() > desired) { Pod p = pods.remove(pods.size() - 1); actions.add("delete " + p.name()); }
            System.out.printf("t%-2d %-12s desired %d, running %d  %s%n", tick, ev.isEmpty() ? "-" : ev, desired, pods.size(),
                actions.isEmpty() ? "(no change)" : actions);
        }
    }
}
```

```text title="Output"
t0  start        desired 3, running 3  [create web-1 on node-a, create web-2 on node-b, create web-3 on node-c]
t1  -            desired 3, running 3  (no change)
t2  pod crashes  desired 3, running 3  [delete failed web-1, create web-4 on node-a]
t3  -            desired 3, running 3  (no change)
t4  node-b lost  desired 3, running 3  [create web-5 on node-a]
t5  -            desired 3, running 3  (no change)
t6  scale to 5   desired 5, running 5  [create web-6 on node-c, create web-7 on node-a]
t7  -            desired 5, running 5  (no change)
t8  scale to 2   desired 2, running 2  [delete web-7, delete web-6, delete web-5]
t9  -            desired 2, running 2  (no change)
```

Nobody handled "pod crashed" or "node lost" as special cases: each tick, the loop saw fewer pods than desired and created more. The same idea powers operators, which are controllers for your own resource types (a `KafkaCluster`, a `PostgresCluster`).

## From kubectl apply to a running pod

```mermaid
sequenceDiagram
    %% narration: kubectl sends the Deployment to the API server, which stores it in etcd. The Deployment controller creates
    %% narration: a ReplicaSet, the ReplicaSet controller creates pods, the scheduler binds each pod to a node, and that node's
    %% narration: kubelet starts the containers and reports status. Every component works by watching the API server.
    participant U as kubectl
    participant A as API server
    participant E as etcd
    participant D as Deployment controller
    participant RS as ReplicaSet controller
    participant S as scheduler
    participant K as kubelet on node-b
    U->>A: apply Deployment orders, replicas 3
    A->>A: authenticate, authorize, admission, validate
    A->>E: store Deployment
    A-->>D: watch event, new Deployment
    D->>A: create ReplicaSet orders-7c9f, replicas 3
    A-->>RS: watch event, new ReplicaSet
    RS->>A: create 3 pods with no node
    A-->>S: watch event, unscheduled pods
    S->>A: bind pod orders-7c9f-x2k to node-b
    A-->>K: watch event, pod assigned to me
    K->>K: pull image, create containers, run probes
    K->>A: status Running, Ready
    Note over A,K: each step is a separate controller reacting to state, none calls another directly
```

## Labels and selectors tie it together

Objects do not hold pointers to each other. A ReplicaSet owns "pods whose labels match `app=orders, pod-template-hash=7c9f`", and a Service sends traffic to "pods matching `app=orders`". So a pod with the wrong labels is invisible to its Service, and a stray pod with matching labels gets traffic. Keep labels consistent and selectors specific.

## Common pitfalls

- **Imperative changes in production** (`kubectl edit`, `kubectl scale`). The next `apply` from Git reverts them, or worse, they drift silently. Keep desired state in Git (GitOps).
- **Treating the API server as optional.** If it is down, running pods keep running, but nothing heals, scales or deploys.
- **Too many watchers or huge objects.** Large ConfigMaps and controllers that list everything load the API server and etcd for everyone.

## Interview angle

??? question "What does 'declarative' mean in Kubernetes?"
    You store the desired state as objects. Controllers continuously compare it with the observed state and act to converge. Because the loops are level-triggered and idempotent, the system recovers from crashes, missed events and partial failures without special handling. You change the system by changing desired state, not by issuing commands.

??? question "Walk me through what happens when you apply a Deployment."
    The API server authenticates, authorizes, runs admission and stores it in etcd. The Deployment controller creates a ReplicaSet; the ReplicaSet controller creates pods; the scheduler binds each pod to a node; the kubelet on that node pulls the image, starts the containers, runs probes and reports status. Each step is a controller watching the API server.
