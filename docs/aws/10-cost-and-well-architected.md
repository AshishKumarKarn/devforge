---
level: Senior
summary: Cost and the Well-Architected Framework, how AWS bills compute, storage, requests and data transfer, the hidden costs of NAT gateways and cross-AZ traffic with a runnable model using AWS price list rates, Savings Plans and Spot, tagging and budgets, and the six pillars as a review checklist.
objectives:
  - Estimate the main cost drivers of an architecture
  - Find and remove hidden network costs
  - Review a design against the Well-Architected pillars
related: [aws/03-compute-choices.md, aws/04-vpc-networking-load-balancers-and-dns.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md]
refs: [aws-pricing, aws-vpc-pricing, aws-wa]
---
# Cost and Well-Architected

## What you pay for

| Dimension | Examples | Watch for |
|---|---|---|
| Compute time | EC2, Fargate per second, Lambda per GB-second | Idle capacity, oversized instances |
| Storage | S3 per GB-month by class, EBS provisioned GB and IOPS | Old snapshots, unattached volumes, incomplete multipart uploads |
| Requests | S3 PUT and GET, SQS, DynamoDB on-demand, API Gateway | Chatty designs, small objects, polling |
| **Data transfer and processing** | Out to the internet, **between AZs**, through **NAT gateways** | The bill line nobody designed for |

## The NAT gateway trap

Private subnets reach AWS services through the NAT gateway unless you add endpoints, and NAT charges per GB processed. Rates from the AWS price list (us-east-1, December 2026): NAT $0.045 per GB, interface endpoints $0.01 per GB, S3 and DynamoDB gateway endpoints free:

```java title="NatCost.java"
/** Traffic from private subnets to S3 through a NAT gateway pays per GB. A gateway VPC endpoint for S3 costs nothing. Prices: AWS price list, us-east-1. */
public class NatCost {
    public static void main(String[] args) {
        double natPerGb = 0.045, interfaceEndpointPerGb = 0.01, gatewayEndpointPerGb = 0.0;
        double tbPerMonth = 50;                                          // logs, backups and data lake reads to S3
        double gb = tbPerMonth * 1024;
        System.out.printf("%.0f TB/month from private subnets to S3:%n", tbPerMonth);
        System.out.printf("  through a NAT gateway:            $%,9.2f data processing (plus hourly charge)%n", gb * natPerGb);
        System.out.printf("  through an interface endpoint:    $%,9.2f%n", gb * interfaceEndpointPerGb);
        System.out.printf("  through the S3 gateway endpoint:  $%,9.2f%n", gb * gatewayEndpointPerGb);
    }
}
```

```text title="Output"
50 TB/month from private subnets to S3:
  through a NAT gateway:            $ 2,304.00 data processing (plus hourly charge)
  through an interface endpoint:    $   512.00
  through the S3 gateway endpoint:  $     0.00
```

A route table entry saves $2,304 a month here. Other usual suspects: container image pulls from ECR through NAT (add ECR and S3 endpoints), cross-AZ traffic between chatty services and their caches, and logs shipped through NAT.

```mermaid
flowchart LR
    %% narration: The same 50 terabytes to S3 cost 2304 dollars through a NAT gateway, 512 dollars through an interface endpoint,
    %% narration: and nothing through the S3 gateway endpoint, which only needs a route table entry.
    T["ECS tasks, private subnets, 50 TB per month to S3"] -->|"no endpoint: 2304 USD"| N["NAT gateway"]
    T -->|"interface endpoint: 512 USD"| I["PrivateLink ENI"]
    T -->|"gateway endpoint: 0 USD"| G["route table prefix list"]
    N --> S3["S3"]
    I --> S3
    G --> S3
```

## Paying less for the same thing

- **Right-size** first, from metrics: CPU and memory utilisation, then pick smaller or Graviton (arm64) instances, which usually give better price-performance for Java.
- **Savings Plans** (1 or 3 years) for the steady baseline of EC2, Fargate and Lambda; on-demand for the variable part.
- **Spot** (up to about 90% off, can be reclaimed with 2 minutes' notice) for stateless, interruptible work: batch, CI, workers, part of a Kubernetes node pool.
- **Turn things off**: non-production environments outside working hours, old data via lifecycle rules.
- **Tag everything** (team, service, environment), enable cost allocation tags, set AWS Budgets alerts and review Cost Explorer per service. Cost is an engineering metric like latency.

## The Well-Architected pillars as a checklist

| Pillar | Questions to ask of a design |
|---|---|
| Operational excellence | Is everything in code (CDK, Terraform)? Are deploys small and reversible? Runbooks and alarms? |
| Security | Least-privilege roles, no long-lived keys, encryption, private networking, audit logs (CloudTrail)? |
| Reliability | Multi-AZ, static stability, timeouts and backoff, tested backups ([lesson 8](08-resilience-and-multi-region.md))? |
| Performance efficiency | Right service for the access pattern, caching, measured load tests? |
| Cost optimisation | Right-sized, Savings Plans, endpoints, lifecycle rules, tagged? |
| Sustainability | Utilisation high, Graviton, data retention minimal? |

## Interview angle

??? question "Your AWS bill has a large NAT gateway line. What do you do?"
    Find the traffic with VPC Flow Logs or Cost Explorer by usage type. Add gateway endpoints for S3 and DynamoDB (free), interface endpoints for heavy services like ECR, SQS or Secrets Manager, keep one NAT per AZ to avoid cross-AZ charges, and move bulk transfers off the NAT path.

??? question "How do you reduce compute cost without hurting reliability?"
    Right-size from utilisation data, move to Graviton where the stack supports it, cover the steady baseline with Savings Plans, run interruptible work on Spot with diversified instance types, scale non-production down outside hours, and keep the static-stability headroom you need for AZ failures.
