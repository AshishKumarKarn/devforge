---
level: Senior
priority: critical
summary: One-page revision of AWS for Java engineers, AZs and static stability, IAM evaluation, compute and Lambda, VPC filtering and endpoints, S3 and SigV4, DynamoDB capacity and keys, SQS semantics, backoff and DR, the Java SDK and cost.
related: [aws/index.md, aws/11-aws-interview-questions.md, quick-revision/kubernetes/kubernetes.md]
refs: [aws-wa, aws-iam-eval]
---
# AWS revision sheet

## Foundations

- Region = independent area; AZ = isolated data centres; zonal (EC2, EBS, subnets), regional (S3, DynamoDB, SQS), global (IAM, Route 53). Runtime path on data planes only.
- Static stability: survive one AZ without scaling. 3 AZs = 150% of peak, 2 AZs = 200%.
- Shared responsibility: AWS secures the cloud, you secure what is in it.

## IAM

- Explicit deny → guardrails (SCP, boundary, session) must allow → identity or resource policy grants → else implicit deny. Cross-account: both sides.
- Roles and temporary credentials via the platform (instance profile, task role, execution role, EKS Pod Identity). No access keys. SigV4 signs every call.

## Compute and network

- Fargate for steady services, Lambda for spiky events, EKS for the Kubernetes ecosystem, EC2 for control and scale.
- Lambda: concurrency = rps x duration; cold starts per new environment; SnapStart; 1,000 concurrent per Region default; 15-minute cap. 1 GB, 120 ms: Lambda costs more than Fargate above about 12 req/s.
- Subnets per tier per AZ; NAT per AZ. Security groups stateful, NACLs stateless (ephemeral ports). Gateway endpoints for S3 and DynamoDB are free.
- ALB L7 (paths, headers, weights), NLB L4 (static IPs, throughput). Deregistration delay 300 s default. Route 53: weighted, latency, failover, geo.

## Data and messaging

- S3: strong read-after-write consistency, 11 nines, 3,500 writes and 5,500 reads per second per prefix. Presigned URLs = SigV4 + expiry, capped by the signing credentials' lifetime. Abort incomplete multipart uploads.
- DynamoDB: RCU 4 KB strong (half for eventual), WCU 1 KB, transactions x2. Per partition 3,000 RCU / 1,000 WCU. Design keys for access patterns; write-shard hot keys; conditional writes for locking and idempotency; 400 KB items.
- Aurora: 6 copies over 3 AZs, up to 15 replicas, fast failover.
- SQS: at least once; visibility timeout above worst case; idempotent consumers; long polling 20 s; DLQ with maxReceiveCount. SNS fan-out to queues; EventBridge content routing; Kinesis or MSK for replayable streams.

## Resilience, Java, cost

- Timeouts everywhere, retry in one layer, exponential backoff with jitter (SDK standard mode: 3 attempts). DR: backup and restore, pilot light, warm standby, active-active by RPO and RTO.
- SDK v2: one shared client per service, attempt and total timeouts, default credentials chain, Spring Cloud AWS, LocalStack for tests.
- Cost: NAT $0.045 per GB (use endpoints), cross-AZ transfer, right-size, Graviton, Savings Plans, Spot, tags and budgets.
