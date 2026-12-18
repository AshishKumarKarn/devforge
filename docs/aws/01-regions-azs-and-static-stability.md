---
level: Intermediate
summary: The AWS global infrastructure as fault isolation boundaries, Regions, Availability Zones and edge locations, zonal, regional and global services, the shared responsibility model, and static stability with a runnable model of sizing across two or three AZs to survive losing one without scaling.
objectives:
  - Explain Regions and AZs as failure boundaries
  - Size a workload to survive an AZ loss without new capacity
  - Split security duties between AWS and your team
related: [aws/02-iam-and-policy-evaluation.md, hld/00-foundations/20-operating-at-scale/01-multi-region-architectures.md, kubernetes/08-scheduling-resources-and-qos.md]
refs: [aws-fault-isolation, aws-static-stability, aws-shared-responsibility, aws-wa-rel]
---
# Regions, AZs and static stability

## The map is a set of blast radii

| Boundary | What it is | Fails together |
|---|---|---|
| **Region** (eu-west-1) | An independent geographic area with its own control planes | Regional service control planes, rarely the whole Region |
| **Availability Zone** (eu-west-1a) | One or more data centres with separate power, cooling and networking, a few km to tens of km from the others, with low-latency links | Everything zonal inside it: instances, EBS volumes, subnets |
| Edge location | CloudFront and Route 53 points of presence | Serves cached and DNS traffic close to users |

Services come in three scopes, and the scope tells you what you must do for resilience:

- **Zonal** (EC2 instances, EBS volumes, subnets): you place them; you must spread them across AZs.
- **Regional** (S3, DynamoDB, SQS, Lambda, ALB): AWS spreads them across AZs for you.
- **Global** (IAM, Route 53, CloudFront): one control plane, often in us-east-1, with a data plane that is globally distributed. Design so your **runtime path depends only on data planes** (resolving DNS, checking credentials), not control planes (creating records or roles), which are less available.

AZ names are mapped per account: your `eu-west-1a` may be another account's `eu-west-1b`. Use **AZ IDs** (`euw1-az1`) when coordinating across accounts.

## Static stability

Auto Scaling replaces lost capacity, but during an AZ event the APIs it needs may be slow, and everyone else is scaling too. A **statically stable** design already has enough capacity in the surviving AZs:

```java title="StaticStability.java"
/** Static stability: size each AZ so losing one needs no new capacity, because scaling up during an AZ event may be slow or fail. */
public class StaticStability {
    public static void main(String[] args) {
        int peakTasks = 12;
        for (int azs : new int[] {2, 3}) {
            int perAz = (int) Math.ceil((double) peakTasks / (azs - 1));       // survivors must carry the full peak
            int total = perAz * azs;
            System.out.printf("%d AZs: %d tasks per AZ, %d in total (%.0f%% of peak) to survive losing one AZ without scaling%n",
                azs, perAz, total, 100.0 * total / peakTasks);
        }
        System.out.println("reactive alternative, 3 AZs x 4 tasks: lose an AZ -> 8 of 12 tasks at peak until autoscaling adds 4 more in the surviving AZs");
    }
}
```

```text title="Output"
2 AZs: 12 tasks per AZ, 24 in total (200% of peak) to survive losing one AZ without scaling
3 AZs: 6 tasks per AZ, 18 in total (150% of peak) to survive losing one AZ without scaling
reactive alternative, 3 AZs x 4 tasks: lose an AZ -> 8 of 12 tasks at peak until autoscaling adds 4 more in the surviving AZs
```

Three AZs cost 150% of peak capacity, two cost 200%. That is a main reason to use three. The reactive alternative is cheaper and runs at two-thirds capacity until scaling catches up, which may be fine for internal tools and not for checkout.

```mermaid
sequenceDiagram
    %% narration: When one AZ fails, the load balancer's health checks remove its targets and traffic shifts to the other two AZs.
    %% narration: Because those AZs were sized for the full peak in advance, nothing needs to be launched and service continues.
    participant U as users
    participant LB as ALB, nodes in 3 AZs
    participant A as AZ a, 6 tasks
    participant B as AZ b, 6 tasks
    participant C as AZ c, 6 tasks
    U->>LB: requests at peak, 12 tasks of work
    LB->>A: one third
    LB->>B: one third
    LB->>C: one third
    Note over C: AZ c impaired
    LB->>LB: health checks fail for AZ c targets, stop routing there
    LB->>A: half
    LB->>B: half
    Note over A,B: 12 healthy tasks already running, no scaling call needed during the event
```

Databases follow the same idea: Multi-AZ RDS and Aurora keep a standby or replicas in other AZs and fail over automatically (typically within a minute or two for RDS Multi-AZ, often faster for Aurora). Your app must reconnect: short DNS TTLs in the driver, connection retries, and no caching of resolved IPs forever.

## Shared responsibility

AWS secures **the cloud** (facilities, hardware, the hypervisor, managed service internals). You secure what you put **in the cloud**: IAM, network rules, data encryption choices, patching your instances and images, and application security. The line moves with the service: on EC2 you patch the OS; on Lambda or Fargate AWS does; on S3 you still own bucket policies and encryption settings.

## Common pitfalls

- **Everything in one AZ** because the console default subnet was used. One AZ event takes the whole service down.
- **Cross-AZ chatter.** Data transfer between AZs is charged in both directions. Keep chatty pairs (an app and its cache) zone-aware where you can, without giving up spreading.
- **Runtime dependency on a control plane**, for example creating resources or updating DNS records as part of failover. Prefer pre-provisioned capacity and health-check based routing.

## Interview angle

??? question "What is static stability?"
    Designing so a failure needs no new actions to recover: the surviving AZs already run enough capacity, connections are already established, and failover uses data plane mechanisms such as health checks rather than control plane calls such as launching instances. With 3 AZs that means 150% of peak capacity.

??? question "What are you responsible for on AWS?"
    Everything you configure and run in the cloud: identities and permissions, network exposure, encryption and key policies, OS and image patching for services like EC2, and your application. AWS is responsible for the physical infrastructure and the internals of managed services. The more managed the service, the smaller your share.
