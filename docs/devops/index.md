---
level: Intermediate
priority: critical
summary: DevOps and CI/CD for Java engineers, DORA metrics computed from data and observed on this site's own pipeline, trunk-based development and flaky tests, real GitHub Actions pipelines and their security, versioning and the software supply chain, feature flags and canary analysis, infrastructure as code and GitOps, SLOs, alerting and incidents, and interview questions.
objectives:
  - Build and secure delivery pipelines that ship small changes safely
  - Release progressively with flags, canaries and fast rollback
  - Run services with SLOs, burn-rate alerts and blameless postmortems
related: [kubernetes/index.md, aws/index.md, leadership/08-engineering-excellence-and-operations.md]
refs: [dora-metrics, continuous-delivery, sre-alerting]
---
# DevOps and CI/CD

How code gets from a commit to production safely, many times a day, and how the team that wrote it runs it there.

How the examples were checked:

- **Runnable models** compiled and executed on every build: DORA metrics from a deployment log, merge overlap versus branch age, the cost of flaky tests with and without retries, a semantic version comparator, hashed percentage rollouts, statistical canary judgement, a `terraform plan` model with drift and replacements, and error-budget burn rates.
- **Observed on a real pipeline**: this site's own GitHub Actions workflow is shown in full, with its run history (36 of 36 pushes to main deployed, median 104 seconds).

```mermaid
flowchart TD
    M["01 DevOps and delivery metrics"] --> B["02 branching and CI"]
    B --> P["03 pipelines in practice"]
    P --> A["04 artifacts and supply chain"]
    A --> R["05 release strategies and flags"]
    R --> I["06 infrastructure as code and GitOps"]
    I --> S["07 SLOs, alerting and incidents"]
    S --> Q["08 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Interview next week** | [Delivery metrics](01-devops-and-delivery-metrics.md) → [Pipelines](03-pipelines-in-practice.md) → [Release strategies](05-release-strategies-and-feature-flags.md) → [Interview questions](08-devops-interview-questions.md) |
| **Speed up a slow team** | [Delivery metrics](01-devops-and-delivery-metrics.md) → [Branching and CI](02-branching-and-continuous-integration.md) → [Release strategies](05-release-strategies-and-feature-flags.md) |
| **Harden a pipeline** | [Pipelines](03-pipelines-in-practice.md) → [Supply chain](04-artifacts-versions-and-supply-chain.md) → [IaC and GitOps](06-infrastructure-as-code-and-gitops.md) |
| **Going on call** | [SLOs and incidents](07-slos-alerting-and-incidents.md) |
| **Day before** | [DevOps revision sheet](../quick-revision/devops/devops.md) |

## Topic map

<!-- topic-map -->
