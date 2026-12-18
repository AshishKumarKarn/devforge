---
level: Intermediate
priority: critical
summary: One-page revision of DevOps and CI/CD, DORA metrics, trunk-based development and flaky tests, pipeline design and security, semantic versioning and supply chain, feature flags and canaries, infrastructure as code and GitOps, SLOs, burn-rate alerts and incidents.
related: [devops/index.md, devops/08-devops-interview-questions.md, quick-revision/kubernetes/kubernetes.md]
refs: [dora-metrics, sre-alerting]
---
# DevOps revision sheet

## Delivery

- DORA: deployment frequency, lead time, change failure rate, failed deployment recovery time. Speed and stability go together. Never individual targets.
- Small batches: easy review, easy rollback, obvious cause.
- Trunk-based: branches under a day or two, main releasable, flags for unfinished work. Merge overlap grows fast with branch age.
- Flaky tests: 200 tests at 0.2% each → 33% of pipelines red for nothing. Quarantine with an owner, fix causes.

## Pipelines

- Fast feedback (< 10 min), gates as code, build once and promote by digest, config outside the artifact.
- Security: minimal `permissions`, OIDC short-lived credentials, actions pinned to SHA, no secrets for forks, protected branches and environments.

## Supply chain

- SemVer: MAJOR breaks, MINOR adds, PATCH fixes; compare numerically; pre-release sorts before release.
- Pin dependencies and base images by digest; verify checksums; reproducible builds.
- SBOM (CycloneDX/SPDX), signature (Sigstore cosign keyless), provenance (SLSA), verified by admission policy.

## Release

- Deploy ≠ release. Flags: hash(flag + user) into buckets → stable, monotonic, independent per flag. Remove release flags promptly.
- Canary vs simultaneous baseline, SLO metrics, significance test; little traffic proves little. Roll back first, roll forward only for tiny fixes.

## Infrastructure

- `plan` = desired config vs refreshed state: create, update, **replace (destroys data)**, destroy, drift.
- Remote encrypted state with locking, split by blast radius, apply only from the pipeline.
- GitOps: controller reconciles cluster to Git; deploy = commit, rollback = revert.

## Operations

- SLI = good/total events; SLO = target; SLA = contract. 99.9%/30 d = 43.2 min budget.
- Burn-rate alerts: 14.4x/1 h and 6x/6 h page (with short windows), slow burn → ticket.
- Incidents: mitigate first, IC/ops/comms roles, status updates. Blameless postmortems with tracked actions.
