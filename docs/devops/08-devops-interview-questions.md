---
level: Senior
priority: critical
summary: DevOps and CI/CD interview questions for senior engineers, DORA metrics, trunk-based development, flaky tests, pipeline design and security, versioning and supply chain, feature flags and canaries, infrastructure as code and GitOps, SLOs and incidents, with model answers and a design exercise.
objectives:
  - Answer DevOps and delivery questions with evidence and trade-offs
  - Design a delivery pipeline end to end
related: [devops/index.md, quick-revision/devops/devops.md, kubernetes/12-kubernetes-interview-questions.md]
refs: [dora-metrics, continuous-delivery, sre-alerting]
---
# DevOps interview questions

??? question "What are the DORA metrics and why do they matter?"
    Deployment frequency, lead time for changes, change failure rate and failed deployment recovery time. They show that speed and stability improve together with small, automated changes, and they describe the delivery system, not individuals. [Lesson 1](01-devops-and-delivery-metrics.md)

??? question "Why trunk-based development?"
    Short-lived branches merged at least daily keep integration continuous: merge conflicts grow quickly with branch age. Incomplete work hides behind flags, and main stays releasable. [Lesson 2](02-branching-and-continuous-integration.md)

??? question "How do you handle flaky tests?"
    Measure, quarantine with an owner, fix shared state, timing and ordering causes. Retries hide but do not remove the cost. [Lesson 2](02-branching-and-continuous-integration.md)

??? question "What does a good pipeline look like?"
    Fast feedback, automated quality gates, one immutable artifact promoted by digest, progressive deployment with automatic rollback, least-privilege OIDC credentials, everything as code. [Lesson 3](03-pipelines-in-practice.md)

??? question "Why build once and promote?"
    Rebuilding per environment means production runs something never tested. Promote the same digest; inject configuration per environment. [Lesson 3](03-pipelines-in-practice.md)

??? question "How do you secure the software supply chain?"
    Pinned and verified dependencies, isolated builds, SBOMs, signatures and SLSA provenance verified at deploy, continuous scanning, small frequent updates. [Lesson 4](04-artifacts-versions-and-supply-chain.md)

??? question "Deploy versus release?"
    Deploy installs code; release exposes behaviour. Feature flags with stable hashed percentages separate them and give an instant off switch. [Lesson 5](05-release-strategies-and-feature-flags.md)

??? question "How do you judge a canary?"
    Against a simultaneous baseline, on SLO metrics, with a test that accounts for sample size; short canaries on little traffic prove little. [Lesson 5](05-release-strategies-and-feature-flags.md)

??? question "What risks does terraform apply carry, and how do you control them?"
    Replacements that destroy data, deletes from removed code, drift overwrites, concurrent applies. Review saved plans in pull requests, apply from the pipeline under a lock, split state by blast radius, protect critical resources. [Lesson 6](06-infrastructure-as-code-and-gitops.md)

??? question "What is GitOps?"
    A controller reconciles the cluster to Git continuously; deploy is a commit, rollback a revert, drift is corrected. [Lesson 6](06-infrastructure-as-code-and-gitops.md)

??? question "SLI, SLO, SLA and error budgets?"
    SLI measures user experience, SLO is its target, SLA is the contract. The error budget is the allowed failure; alert on burn rate. [Lesson 7](07-slos-alerting-and-incidents.md)

??? question "Production is failing after a deploy. What do you do?"
    Mitigate first: roll back or turn the flag off, communicate, confirm recovery with metrics, then investigate and hold a blameless postmortem with tracked actions. [Lesson 7](07-slos-alerting-and-incidents.md)

## Design exercise

??? question "Design the delivery pipeline for 40 Java microservices on Kubernetes, deploying many times a day."
    Trunk-based repositories with required checks. A shared, versioned pipeline template: build and unit tests, Testcontainers integration and contract tests, dependency and secret scanning, a layered image pinned by digest with SBOM, cosign signature and provenance. CI never touches clusters: it bumps the image digest in a GitOps repository, and Argo CD syncs staging, runs smoke tests, then promotes to production through Argo Rollouts canaries judged on SLO metrics with automatic rollback. Feature flags release behaviour separately. Terraform with remote locked state manages cloud resources through the same review flow. Admission policies verify signatures. DORA metrics and SLO burn-rate alerts per service close the loop.
