---
level: Senior
priority: critical
summary: AWS and cloud architecture for Java engineers, Regions, AZs and static stability, IAM evaluation, compute choices, VPC networking, S3 and SigV4 presigned URLs, Aurora and DynamoDB, SQS, SNS and EventBridge, resilience and multi-region, the Java SDK, cost and Well-Architected, and interview questions.
objectives:
  - Design resilient, secure and cost-aware services on AWS
  - Use AWS services correctly from Java
  - Answer AWS architecture interview questions with numbers
related: [hld/06-databases/dynamodb.md, hld/00-foundations/04-building-blocks/09-object-storage.md, kubernetes/index.md]
refs: [aws-wa, aws-fault-isolation, aws-iam-eval]
---
# AWS and Cloud Architecture

System design interviews and real projects both end up on a cloud. This course covers the AWS services a Java backend engineer uses daily, and the mechanisms behind them: how a request is authorized, how a URL is signed, why a partition throttles, why a message arrives twice, and where the bill comes from.

How the examples were checked:

- **Signature V4 reproduced.** A JDK-only signer produces exactly the presigned URL signature published in the S3 documentation.
- **SDK code compiles.** The Java examples compile against AWS SDK for Java **2.61.3**.
- **Prices from the AWS price list API** (us-east-1, on-demand, effective December 2026) for Lambda, Fargate, NAT gateways and VPC endpoints.
- **Mechanisms modelled in plain Java** and run on every build: static stability, IAM policy evaluation, Lambda concurrency, compute cost, stateful and stateless filtering, DynamoDB capacity and hot partitions, SQS visibility timeouts, backoff with jitter and NAT costs.
- No AWS account was used; limits and behaviours quoted come from the linked AWS documentation.

```mermaid
flowchart TD
    R["01 Regions, AZs, static stability"] --> I["02 IAM and policy evaluation"]
    I --> C["03 compute choices"]
    C --> N["04 VPC, load balancers, DNS"]
    N --> S["05 S3 and presigned URLs"]
    S --> D["06 Aurora and DynamoDB"]
    D --> M["07 SQS, SNS, EventBridge"]
    M --> RS["08 resilience and multi-region"]
    RS --> J["09 Java on AWS"]
    J --> CO["10 cost and Well-Architected"]
    CO --> Q["11 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **System design interview on AWS** | [Regions and AZs](01-regions-azs-and-static-stability.md) → [DynamoDB](06-databases-aurora-and-dynamodb.md) → [Messaging](07-messaging-sqs-sns-and-eventbridge.md) → [Interview questions](11-aws-interview-questions.md) |
| **Building a Java service on AWS** | [IAM](02-iam-and-policy-evaluation.md) → [Java on AWS](09-java-on-aws.md) → [S3](05-s3-and-presigned-urls.md) |
| **Reliability and cost review** | [Resilience](08-resilience-and-multi-region.md) → [Networking](04-vpc-networking-load-balancers-and-dns.md) → [Cost](10-cost-and-well-architected.md) |
| **Day before** | [AWS revision sheet](../quick-revision/aws/aws.md) |

## Topic map

<!-- topic-map -->
