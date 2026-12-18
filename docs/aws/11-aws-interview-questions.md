---
level: Senior
priority: critical
summary: AWS interview questions for senior Java engineers, Regions and AZs, IAM evaluation, compute choices and Lambda cold starts, VPC design, S3 and presigned URLs, DynamoDB keys and capacity, SQS semantics, retries with jitter, disaster recovery, cost and a full design scenario, with model answers.
objectives:
  - Answer AWS architecture questions with mechanisms and numbers
  - Design a resilient, secure and cost-aware AWS service
related: [aws/index.md, quick-revision/aws/aws.md, hld/06-databases/dynamodb.md]
refs: [aws-wa, aws-iam-eval, aws-static-stability]
---
# AWS interview questions

## Foundations and security

??? question "Region vs AZ, and how many AZs should a service use?"
    A Region is an independent area with its own control planes; AZs are isolated data centres within it. Use three AZs: to survive losing one without scaling you need 150% of peak with three, 200% with two. [Lesson 1](01-regions-azs-and-static-stability.md)

??? question "How is an IAM request evaluated?"
    Explicit deny wins, guardrails (SCPs, boundaries) must allow, then an identity or resource policy must grant; otherwise implicit deny. Cross-account needs both sides to allow. [Lesson 2](02-iam-and-policy-evaluation.md)

??? question "How do services get credentials?"
    Roles provided by the platform, found by the SDK's default chain, as short-lived credentials. No access keys. [Lesson 9](09-java-on-aws.md)

## Compute and networking

??? question "Lambda or Fargate?"
    Lambda for spiky, low or event-driven traffic and zero operations; Fargate for steady services. With 1 GB and 120 ms per request, Lambda costs more above about 12 requests per second on average. [Lesson 3](03-compute-choices.md)

??? question "What causes Lambda cold starts and how do you reduce them?"
    A new execution environment per extra unit of concurrency, which starts the JVM and runs init. Use SnapStart, lighter init, more memory, or provisioned concurrency. [Lesson 3](03-compute-choices.md)

??? question "Security groups vs NACLs?"
    Stateful and per interface vs stateless and per subnet. A NACL must also allow replies to ephemeral ports. [Lesson 4](04-vpc-networking-load-balancers-and-dns.md)

## Data and messaging

??? question "How do presigned URLs work?"
    The service signs a URL for one operation on one key with SigV4 and an expiry, using its own credentials. S3 recomputes the signature. The URL dies early if the signing credentials expire. [Lesson 5](05-s3-and-presigned-urls.md)

??? question "What is a hot partition?"
    One partition key taking more than a partition's 1,000 WCU or 3,000 RCU per second. Fix with high-cardinality keys or write sharding. [Lesson 6](06-databases-aurora-and-dynamodb.md)

??? question "How do you implement optimistic locking in DynamoDB?"
    A version attribute and a condition expression `version = :expected` on the write. A `ConditionalCheckFailedException` means someone else won: re-read and decide. [Lesson 6](06-databases-aurora-and-dynamodb.md)

??? question "Why do SQS consumers see duplicates?"
    At-least-once delivery plus visibility timeouts shorter than processing. Set the timeout above the worst case, heartbeat, and make processing idempotent; add a DLQ. [Lesson 7](07-messaging-sqs-sns-and-eventbridge.md)

## Resilience and cost

??? question "Why exponential backoff with jitter?"
    Spreads synchronized retries so the overloaded dependency can recover. Model: 1.7 s with jitter versus 42.6 s without, for 100 clients. [Lesson 8](08-resilience-and-multi-region.md)

??? question "Which DR strategy would you choose?"
    Driven by RPO and RTO: backup and restore, pilot light, warm standby or active-active, increasingly fast and costly. Test restores. [Lesson 8](08-resilience-and-multi-region.md)

??? question "Name a hidden AWS cost and its fix."
    NAT gateway data processing ($0.045 per GB) for traffic to S3 or DynamoDB: add free gateway endpoints. [Lesson 10](10-cost-and-well-architected.md)

## Design scenario

??? question "Design an order service on AWS for 2,000 requests per second at peak with high availability."
    Route 53 to an ALB across three AZs; ECS on Fargate tasks in private subnets, sized for peak in two AZs (static stability), Java with explicit SDK timeouts. Aurora PostgreSQL Multi-AZ for orders, DynamoDB for idempotency keys with conditional writes, ElastiCache for hot reads. Events through an outbox to SNS with an SQS queue per consumer and DLQs. Presigned S3 URLs for invoices. Task roles with least privilege, Secrets Manager, gateway and interface endpoints, KMS encryption, CloudTrail. Savings Plans for the baseline, autoscaling for the rest. Backups cross-Region with a tested warm standby if the RTO demands it.
