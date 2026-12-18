---
level: Senior
summary: Debugging and operating workloads on Kubernetes, a triage path from pod status to cause, CrashLoopBackOff timing in a runnable model, ImagePullBackOff, Pending and OOMKilled, kubectl debug with ephemeral containers for distroless JVM images, JVM diagnostics in pods, and logs, metrics and GitOps.
objectives:
  - Triage a failing pod from its status and events
  - Debug a JVM in a minimal image without changing the image
  - Run workloads with logs, metrics and GitOps
related: [kubernetes/03-the-jvm-in-a-container.md, kubernetes/06-probes-and-graceful-shutdown.md, core-java/11-jvm/troubleshooting.md]
refs: [k8s-debug, k8s-pod-lifecycle]
---
# Debugging and operating

## Triage: status first

```mermaid
flowchart TD
    %% narration: Start from the pod status. Pending means scheduling, so read the events. ImagePullBackOff means the image name or
    %% narration: registry credentials. CrashLoopBackOff means the app exits, so read the previous container's logs and exit code.
    %% narration: Running but not ready means the readiness probe, and OOMKilled means the memory limit.
    S["kubectl get pod"] --> P{"status?"}
    P -->|Pending| E["describe pod: events, Insufficient memory, taints, PVC not bound"]
    P -->|ImagePullBackOff| I["wrong tag or digest, registry auth, imagePullSecrets"]
    P -->|CrashLoopBackOff| L["logs --previous, exit code, describe: Last State"]
    P -->|"Running, 0/1 ready"| R["readiness probe failing: describe events, hit the endpoint"]
    P -->|OOMKilled| O["memory limit vs heap plus non-heap, lesson 3"]
    L --> X{"exit code?"}
    X -->|1| A["app error at startup: config, missing secret, DB unreachable"]
    X -->|137| K["SIGKILL: OOM kill or failed liveness after grace period"]
    X -->|143| T["SIGTERM: stopped normally"]
```

```text title="The commands that answer most questions"
kubectl get pods -o wide                         # status, restarts, node, IP
kubectl describe pod orders-7c9f-x2k             # events, Last State, probe failures, exit codes
kubectl logs orders-7c9f-x2k --previous          # the crashed container's last words
kubectl get events --sort-by=.lastTimestamp      # what the cluster did, recently
kubectl top pod --containers                     # live CPU and memory against requests
kubectl get endpointslices -l kubernetes.io/service-name=orders   # does the Service have ready endpoints?
kubectl rollout status deployment/orders
kubectl auth can-i list secrets --as=system:serviceaccount:shop:orders
```

Exit codes above 128 are 128 plus the signal: **137 = SIGKILL** (OOM kill, or the grace period ran out), **143 = SIGTERM**.

## CrashLoopBackOff is a timer

The kubelet restarts a crashing container with exponential back-off: 10 s, doubling, capped at 5 minutes, reset after the container has run for 10 minutes:

```java title="CrashLoopBackoff.java"
/** CrashLoopBackOff: the kubelet waits 10 s, 20 s, 40 s ... up to 5 minutes between restarts, and resets after 10 minutes of running. */
public class CrashLoopBackoff {
    public static void main(String[] args) {
        int delay = 10, t = 0;
        StringBuilder sb = new StringBuilder();
        for (int restart = 1; restart <= 8; restart++) {
            t += 2 + delay;                                  // the container runs 2 s, crashes, then waits
            sb.append(String.format("restart %d after %3d s (t=%4d s)%n", restart, delay, t));
            delay = Math.min(delay * 2, 300);
        }
        System.out.print(sb);
        System.out.println("a fix deployed at t=600 s waits for the current back-off unless the pod is recreated (rollout or delete)");
    }
}
```

```text title="Output"
restart 1 after  10 s (t=  12 s)
restart 2 after  20 s (t=  34 s)
restart 3 after  40 s (t=  76 s)
restart 4 after  80 s (t= 158 s)
restart 5 after 160 s (t= 320 s)
restart 6 after 300 s (t= 622 s)
restart 7 after 300 s (t= 924 s)
restart 8 after 300 s (t=1226 s)
a fix deployed at t=600 s waits for the current back-off unless the pod is recreated (rollout or delete)
```

After about 5 minutes of crashing, each retry is 5 minutes apart. Fixing a missing Secret does not help until the next attempt. Delete the pod (or roll out) to retry now. And `CrashLoopBackOff` is not a cause: the cause is in `logs --previous` and the exit code.

## Debugging a distroless JVM

Minimal images have no shell, `curl` or `jcmd`. Do not add them; attach an **ephemeral debug container** that shares the target's process namespace:

```text title="Ephemeral debug container"
kubectl debug -it orders-7c9f-x2k --image=eclipse-temurin:25-jdk --target=orders -- bash
# inside: the JVM is visible as a process in the shared PID namespace
jcmd 1 Thread.print                      # thread dump: deadlocks, pool exhaustion
jcmd 1 GC.heap_info
jcmd 1 VM.native_memory summary          # needs -XX:NativeMemoryTracking=summary at start
jcmd 1 JFR.start duration=60s filename=/tmp/rec.jfr
```

`jcmd` attaches through files in `/tmp`, so it needs the same user and a shared `/tmp`. When that is awkward, a thread dump via `kill -3 1` prints to the app's stdout, and Actuator's `threaddump` and `heapdump` endpoints (secured, on the management port) work over HTTP. Copy files out with `kubectl cp`.

For heap dumps on OOM, write to a mounted volume (`-XX:HeapDumpPath=/dumps`), because the container's filesystem disappears with the restart.

## Operating well

- **Logs**: write to stdout as structured JSON (Boot's `logging.structured.format.console=ecs`); a DaemonSet ships them. Never write log files inside the container.
- **Metrics**: Micrometer with Prometheus, plus kube-state-metrics and cAdvisor for pods. Alert on restarts, OOM kills, CPU throttling, unready pods and rollout failures, not just on the app's own errors.
- **GitOps**: Argo CD or Flux applies what is in Git and reverts drift. Changes go through pull requests, and rollback is a revert.
- **Packaging**: Helm charts or Kustomize overlays per environment, with images pinned by digest and resource settings per environment.
- **Upgrades**: clusters need a minor version upgrade a few times a year. PDBs, spread and graceful shutdown make node drains a non-event.

## Interview angle

??? question "A pod is in CrashLoopBackOff. How do you debug it?"
    describe pod for the last state, exit code and events. Then logs --previous for the crashed container's output. Exit 1 usually means an app startup error (config, a missing Secret, an unreachable dependency); 137 means an OOM kill or a liveness kill after the grace period. Fix the cause, then delete the pod or roll out, because back-off can delay the next attempt by up to 5 minutes.

??? question "How do you take a thread dump from a JVM in a distroless container?"
    Attach an ephemeral container with a JDK using kubectl debug --target so it shares the process namespace, then run jcmd against the JVM's PID. Alternatives: kill -3 to print a dump to stdout, or Actuator's threaddump endpoint on a secured management port.
