---
level: Senior
summary: AWS IAM for engineers, principals, roles and temporary credentials, identity and resource policies, the evaluation logic with explicit deny, SCPs and permission boundaries in a runnable model, request signing with SigV4, workload identities for EC2, ECS, Lambda and EKS, and least privilege in practice.
objectives:
  - Predict whether a request is allowed from the policies that apply
  - Give workloads credentials without long-lived keys
  - Write least-privilege policies and guardrails
related: [aws/01-regions-azs-and-static-stability.md, hld/00-foundations/19-security-building-blocks/04-authorization-models.md, aws/09-java-on-aws.md]
refs: [aws-iam-eval, aws-scp, aws-sigv4, aws-eks-pod-identity]
---
# IAM and policy evaluation

## Principals and credentials

- **Users** have long-lived access keys. Avoid them for workloads, and use them for people only with SSO behind them (IAM Identity Center).
- **Roles** have no keys. A principal **assumes** the role through STS and gets **temporary credentials** (access key, secret, session token) that expire, typically after an hour, and are refreshed automatically by the SDK.
- Workloads get roles from their platform: an **instance profile** on EC2, a **task role** on ECS, an **execution role** on Lambda, **EKS Pod Identity** or IRSA on Kubernetes. The SDK's default credentials chain finds them ([lesson 9](09-java-on-aws.md)). No keys in code, environment files or images.

## How a request is evaluated

Every API call is signed with SigV4 (lesson 5 computes a signature by hand), and IAM evaluates every policy that applies. Inside one account:

1. Any **explicit deny** anywhere: denied.
2. **Guardrails** must allow it: Service Control Policies from AWS Organizations, permission boundaries on the role, session policies. They grant nothing; they cap.
3. An **identity policy** (on the role) or a **resource policy** (on the bucket, queue or key) must allow it.
4. Otherwise: **implicit deny**.

```java title="PolicyEvaluation.java"
import java.util.*;

/** IAM policy evaluation within one account: explicit deny wins, then every applicable guardrail must allow, then something must grant. */
public class PolicyEvaluation {
    record Statement(boolean allow, String action, String resource) {
        boolean matches(String a, String r) { return glob(action, a) && glob(resource, r); }
        static boolean glob(String pattern, String value) { return value.matches(pattern.replace(".", "\\.").replace("*", ".*")); }
    }
    record Policy(String name, List<Statement> statements) {
        boolean denies(String a, String r) { return statements.stream().anyMatch(s -> !s.allow() && s.matches(a, r)); }
        boolean allows(String a, String r) { return statements.stream().anyMatch(s -> s.allow() && s.matches(a, r)); }
    }

    static String evaluate(String action, String resource, Policy scp, Policy boundary, Policy identity, Policy resourcePolicy) {
        List<Policy> all = new ArrayList<>(List.of(scp, boundary, identity)); if (resourcePolicy != null) all.add(resourcePolicy);
        for (Policy p : all) if (p.denies(action, resource)) return "DENY (explicit deny in " + p.name() + ")";
        if (!scp.allows(action, resource)) return "DENY (not allowed by " + scp.name() + ")";
        if (!boundary.allows(action, resource)) return "DENY (outside " + boundary.name() + ")";
        if (identity.allows(action, resource)) return "ALLOW (" + identity.name() + ")";
        if (resourcePolicy != null && resourcePolicy.allows(action, resource)) return "ALLOW (" + resourcePolicy.name() + ")";
        return "DENY (implicit: nothing grants it)";
    }

    public static void main(String[] args) {
        Policy scp = new Policy("SCP", List.of(new Statement(true, "*", "*"), new Statement(false, "s3:DeleteBucket", "*")));
        Policy boundary = new Policy("permissions boundary", List.of(new Statement(true, "s3:*", "*"), new Statement(true, "sqs:*", "*")));
        Policy identity = new Policy("role policy", List.of(
            new Statement(true, "s3:GetObject", "arn:aws:s3:::shop-invoices/*"),
            new Statement(true, "s3:PutObject", "arn:aws:s3:::shop-invoices/*"),
            new Statement(true, "dynamodb:*", "*"),
            new Statement(false, "s3:PutObject", "arn:aws:s3:::shop-invoices/archive/*")));
        Policy bucket = new Policy("bucket policy", List.of(new Statement(true, "s3:ListBucket", "arn:aws:s3:::shop-invoices")));

        String[][] requests = {
            {"s3:GetObject", "arn:aws:s3:::shop-invoices/2026/inv-1.pdf"},
            {"s3:PutObject", "arn:aws:s3:::shop-invoices/archive/inv-1.pdf"},
            {"s3:ListBucket", "arn:aws:s3:::shop-invoices"},
            {"s3:GetObject", "arn:aws:s3:::payroll/salaries.csv"},
            {"dynamodb:GetItem", "arn:aws:dynamodb:eu-west-1:111122223333:table/orders"},
            {"s3:DeleteBucket", "arn:aws:s3:::shop-invoices"}};
        for (String[] r : requests) System.out.printf("%-17s %-52s %s%n", r[0], r[1].replace("arn:aws:", ""), evaluate(r[0], r[1], scp, boundary, identity, bucket));
    }
}
```

```text title="Output"
s3:GetObject      s3:::shop-invoices/2026/inv-1.pdf                    ALLOW (role policy)
s3:PutObject      s3:::shop-invoices/archive/inv-1.pdf                 DENY (explicit deny in role policy)
s3:ListBucket     s3:::shop-invoices                                   ALLOW (bucket policy)
s3:GetObject      s3:::payroll/salaries.csv                            DENY (implicit: nothing grants it)
dynamodb:GetItem  dynamodb:eu-west-1:111122223333:table/orders         DENY (outside permissions boundary)
s3:DeleteBucket   s3:::shop-invoices                                   DENY (explicit deny in SCP)
```

- The DynamoDB call is granted by the role policy (`dynamodb:*`) and still denied: the permission boundary only covers S3 and SQS. Boundaries are how a platform team lets developers create roles without letting them create admins.
- The SCP denies `s3:DeleteBucket` for every principal in the account, administrators included.
- The model is simplified: real evaluation also checks conditions (source VPC, MFA, tags, encryption headers), and **cross-account** requests need an allow on **both** sides, the caller's identity policy and the resource policy.

```mermaid
flowchart TD
    %% narration: IAM first looks for an explicit deny in any policy. Then each guardrail, the SCP and the permission boundary,
    %% narration: must allow the action. Finally an identity or resource policy must grant it. Anything else is an implicit deny.
    R["signed request: principal, action, resource, context"] --> D{"explicit deny in any policy?"}
    D -->|yes| X["DENY"]
    D -->|no| S{"SCP allows?"}
    S -->|no| X
    S -->|yes| B{"permission boundary allows, if set?"}
    B -->|no| X
    B -->|yes| G{"identity or resource policy allows?"}
    G -->|yes| A["ALLOW"]
    G -->|no| I["implicit DENY"]
```

## A least-privilege policy

```json title="orders-service role policy"
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "OrdersTable",
      "Effect": "Allow",
      "Action": ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"],
      "Resource": ["arn:aws:dynamodb:eu-west-1:111122223333:table/orders",
                   "arn:aws:dynamodb:eu-west-1:111122223333:table/orders/index/*"]
    },
    {
      "Sid": "Invoices",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::shop-invoices/orders/*"
    },
    {
      "Sid": "Queue",
      "Effect": "Allow",
      "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:ChangeMessageVisibility"],
      "Resource": "arn:aws:sqs:eu-west-1:111122223333:order-events"
    }
  ]
}
```

Specific actions on specific ARNs, one role per service. Start from what the service calls (IAM Access Analyzer can generate a policy from CloudTrail activity) rather than from `*`.

## Common pitfalls

- **Access keys in code or CI variables.** They leak and never expire. Use roles, and OIDC federation for CI (GitHub Actions assumes a role).
- **`"Resource": "*"` with write actions.** One compromised service can then change everything.
- **Public buckets by accident.** Keep S3 Block Public Access on at the account level; serve public content through CloudFront.
- **Confused deputy.** When a third party assumes a role in your account, require an `sts:ExternalId` condition.

## Interview angle

??? question "How does IAM decide whether a request is allowed?"
    Explicit deny anywhere wins. Then guardrails (SCPs, permission boundaries, session policies) must allow the action, though they never grant. Then an identity policy or resource policy must grant it; otherwise it is implicitly denied. Cross-account access needs both the caller's identity policy and the resource policy to allow.

??? question "How should a service running on AWS get credentials?"
    From a role provided by its platform (instance profile, ECS task role, Lambda execution role, EKS Pod Identity), picked up by the SDK's default credentials chain as short-lived, auto-refreshed credentials. Never long-lived access keys in code, config or images.
