---
level: Senior
summary: Choosing compute on AWS for Java services, EC2, ECS on Fargate, EKS and Lambda compared, Lambda concurrency and cold starts with a runnable model and SnapStart, and a cost model from the AWS price list showing where Lambda stops being cheaper than Fargate.
objectives:
  - Choose between EC2, ECS, EKS and Lambda for a workload
  - Predict Lambda concurrency and cold starts from traffic
  - Compare compute cost by traffic level
related: [kubernetes/index.md, kubernetes/03-the-jvm-in-a-container.md, aws/10-cost-and-well-architected.md]
refs: [aws-lambda-concurrency, aws-snapstart, aws-lambda-pricing, aws-fargate-pricing]
---
# Compute choices

| | EC2 | ECS on Fargate | EKS | Lambda |
|---|---|---|---|---|
| You manage | OS, patching, scaling groups | Task definitions | Kubernetes objects, add-ons, upgrades | Function code and config |
| Unit | Instance | Task (container) | Pod | Invocation |
| Scaling | Auto Scaling groups, minutes | Service autoscaling, about a minute | HPA plus Karpenter | Per request, milliseconds to seconds |
| Long-running, steady services | Good, cheapest at scale with Savings Plans | Good default | Good if you already run Kubernetes | Poor: 15-minute limit, costly at steady load |
| Spiky or event-driven work | Over-provisioned | OK | OK | Excellent |
| Java concerns | Full control of the JVM | Same as containers ([JVM in containers](../kubernetes/03-the-jvm-in-a-container.md)) | Same | Cold starts, memory sets CPU |

A sensible default for a Java team: **ECS on Fargate** for services (no nodes to run), **Lambda** for glue and event handlers, **EKS** when you need the Kubernetes ecosystem or run many teams on one platform, **EC2** for special hardware, licensing or the lowest cost at large steady scale.

## Lambda: concurrency and cold starts

Lambda runs each concurrent request in its own **execution environment**. Concurrency follows Little's law: requests per second times duration. Each new environment starts **cold**: it downloads the code, starts the runtime, and runs your initialisation (a Spring context, SDK clients) before handling the request.

```java title="LambdaConcurrency.java"
/** Lambda concurrency = requests per second x duration (Little's law). Every new concurrent environment starts cold. */
public class LambdaConcurrency {
    public static void main(String[] args) {
        double durationS = 0.2;
        int[] rpsByMinute = {50, 50, 400, 400, 400, 60};
        double warm = 0; int coldMsJava = 3000, coldMsSnapStart = 400;   // typical: Spring on plain Java vs SnapStart restore
        System.out.println("minute  req/s  concurrency  new environments (cold starts)");
        for (int m = 0; m < rpsByMinute.length; m++) {
            double needed = rpsByMinute[m] * durationS;
            double cold = Math.max(0, needed - warm);
            warm = Math.max(warm, needed);                                  // idle environments stay warm for a while, then are reclaimed
            System.out.printf("%6d  %5d  %11.0f  %d%n", m, rpsByMinute[m], needed, (int) cold);
        }
        System.out.println("a cold start adds about " + coldMsJava + " ms for a Spring Boot function, about " + coldMsSnapStart + " ms with SnapStart (typical, measure yours)");
        System.out.println("account default: 1000 concurrent executions per region, shared by every function unless reserved");
    }
}
```

```text title="Output"
minute  req/s  concurrency  new environments (cold starts)
     0     50           10  10
     1     50           10  0
     2    400           80  70
     3    400           80  0
     4    400           80  0
     5     60           12  0
a cold start adds about 3000 ms for a Spring Boot function, about 400 ms with SnapStart (typical, measure yours)
account default: 1000 concurrent executions per region, shared by every function unless reserved
```

```mermaid
sequenceDiagram
    %% narration: A request with no idle environment triggers a cold start: Lambda creates an environment, starts the JVM and runs
    %% narration: the handler's initialisation once, then handles the request. Later requests reuse the warm environment and skip all of that.
    %% narration: SnapStart replaces the initialisation with restoring a snapshot taken when the version was published.
    participant C as caller
    participant L as Lambda service
    participant E as new execution environment
    C->>L: invoke, no idle environment
    L->>E: create environment, download code
    E->>E: start JVM, run static init and handler constructor
    Note over E: cold start, seconds for a Spring app, much less with SnapStart restore
    E-->>C: response
    C->>L: invoke again
    L->>E: reuse warm environment
    E-->>C: response, no init
```

- **Cut cold starts**: SnapStart (snapshot after init, restore on cold start), fewer dependencies, lazy initialisation, more memory (memory also buys CPU, up to 6 vCPUs at 10,240 MB). Provisioned concurrency keeps environments warm for a price.
- **SnapStart caveats**: anything unique captured during init (random seeds, credentials, connections) is cloned into every restored environment. Re-create it in a restore hook (CRaC `afterRestore`).
- **Concurrency is a shared limit**: the account default is 1,000 concurrent executions per Region across all functions. Set reserved concurrency so one function cannot starve the others, and so a function cannot overwhelm a database with 1,000 connections (use RDS Proxy).

## Cost by traffic level

Prices from the AWS price list API (us-east-1, on-demand, effective December 2026): Lambda $0.0000166667 per GB-second and $0.20 per million requests; Fargate $0.04048 per vCPU-hour and $0.004445 per GB-hour. The model ignores the free tier and Savings Plans:

```java title="ComputeCost.java"
/** Lambda vs Fargate monthly cost by traffic, using us-east-1 on-demand list prices from the AWS price list (December 2026). */
public class ComputeCost {
    static final double LAMBDA_GB_SECOND = 0.0000166667, LAMBDA_PER_REQUEST = 0.0000002;
    static final double FARGATE_VCPU_HOUR = 0.04048, FARGATE_GB_HOUR = 0.004445, HOURS = 730;

    public static void main(String[] args) {
        double memoryGb = 1.0, durationMs = 120;                    // a typical API handler
        double fargateTask = (1 * FARGATE_VCPU_HOUR + 2 * FARGATE_GB_HOUR) * HOURS;   // 1 vCPU, 2 GB task
        int perTaskRps = 150;                                         // what one task serves at target utilisation
        System.out.printf("one 1 vCPU / 2 GB Fargate task: $%.2f per month%n", fargateTask);
        System.out.println("avg req/s   Lambda $/month   Fargate $/month (min 2 tasks)");
        for (double rps : new double[] {1, 10, 50, 100, 300, 1000}) {
            double requests = rps * 3600 * HOURS;
            double lambda = requests * (LAMBDA_PER_REQUEST + memoryGb * durationMs / 1000 * LAMBDA_GB_SECOND);
            int tasks = Math.max(2, (int) Math.ceil(rps / perTaskRps));
            System.out.printf("%9.0f   %14.2f   %15.2f%n", rps, lambda, tasks * fargateTask);
        }
    }
}
```

```text title="Output"
one 1 vCPU / 2 GB Fargate task: $36.04 per month
avg req/s   Lambda $/month   Fargate $/month (min 2 tasks)
        1             5.78             72.08
       10            57.82             72.08
       50           289.08             72.08
      100           578.16             72.08
      300          1734.48             72.08
     1000          5781.61            252.28
```

At this handler's shape (1 GB, 120 ms), Lambda is cheaper below roughly 12 requests per second on average and much more expensive above it. Lambda wins on spiky, low or idle traffic and on zero operations; containers win on steady load. Redo the arithmetic with your memory, duration and per-task throughput.

## Interview angle

??? question "When would you not use Lambda for a Java service?"
    Steady, high traffic, where per-invocation pricing costs several times more than containers. Latency-critical paths that cannot tolerate cold starts (unless SnapStart or provisioned concurrency is enough). Work longer than 15 minutes. And anything that needs many persistent connections, such as a database without a proxy.

??? question "How do you reduce Java cold starts on Lambda?"
    SnapStart, with restore hooks for anything unique; trimming dependencies and init work; more memory for more CPU; avoiding reflection-heavy frameworks or using ahead-of-time options; and provisioned concurrency for predictable peaks.
