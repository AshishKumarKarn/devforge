---
level: Senior
summary: Building CI/CD pipelines in practice, using this site's real GitHub Actions workflow as the example, stages and gates, caching and concurrency, separate build and deploy jobs with least-privilege permissions and OIDC, pipeline security hardening, and a pipeline for a Java service.
objectives:
  - Design a pipeline with fast feedback and safe deployment
  - Secure a CI/CD pipeline and its credentials
  - Read and write GitHub Actions workflows
related: [devops/02-branching-and-continuous-integration.md, devops/04-artifacts-versions-and-supply-chain.md, kubernetes/02-building-java-images.md]
refs: [gha-syntax, gha-hardening, gha-oidc]
---
# Pipelines in practice

## A real workflow: this site's

This is the complete pipeline that built and deployed the page you are reading:

```yaml title=".github/workflows/deploy.yml"
name: Build, validate and deploy

on:
  push:
    branches: [main]
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: pages-${{ github.ref }}
  cancel-in-progress: true

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7

      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
          cache: pip

      - name: Install MkDocs toolchain
        run: pip install -r requirements.txt

      - name: Resolve Pages base URL
        id: pages
        if: github.event_name != 'pull_request'
        uses: actions/configure-pages@v6

      # --strict turns every warning into a failure: broken internal links,
      # missing anchors, unknown reference keys, invalid front matter.
      - name: Build site (strict)
        env:
          SITE_URL: ${{ steps.pages.outputs.base_url && format('{0}/', steps.pages.outputs.base_url) || 'https://example.invalid/preview/' }}
          NO_MKDOCS_2_WARNING: "1"
        run: mkdocs build --strict

      - uses: actions/setup-java@v6
        with:
          distribution: corretto
          java-version: "26"

      - name: Compile and run Java snippets
        run: java tools/SnippetCheck.java

      - name: Render every Mermaid diagram
        run: python tools/check_diagrams.py

      - name: Read pages aloud with a simulated voice (page reader)
        run: python tools/check_reader.py

      - name: Build, edit and save a plan (interview planner)
        run: python tools/check_planner.py

      - name: Upload Pages artifact
        if: github.event_name != 'pull_request'
        uses: actions/upload-pages-artifact@v5
        with:
          path: site

  deploy:
    if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'
    needs: build
    runs-on: ubuntu-latest
    permissions:
      pages: write
      id-token: write
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v5
```

What it shows:

- **Every push and pull request is verified**; only `main` deploys (`if:` on the `deploy` job and the upload step).
- **Quality gates as code**: strict build (broken links fail), compile and run every Java snippet, render every diagram, run the reader and planner tests. A change that breaks any of them never reaches production.
- **Least privilege**: the workflow defaults to `contents: read`; only the `deploy` job gets `pages: write` and `id-token: write`, and only after `build` succeeded (`needs: build`).
- **OIDC instead of stored secrets**: `id-token: write` lets the job obtain a short-lived token that the hosting service trusts. The same mechanism lets a workflow assume an AWS role ([IAM](../aws/02-iam-and-policy-evaluation.md)) with no keys stored in the repository.
- **Concurrency control**: a newer push cancels the older run for the same ref, so deploys never race.
- **Caching** (`cache: pip`) keeps runs around two minutes ([lesson 1](01-devops-and-delivery-metrics.md)).
- **Environments** (`github-pages`) record deployments and can require approvals or protection rules.

```mermaid
sequenceDiagram
    %% narration: A push triggers the build job with read-only permissions. It installs tools from cache, builds strictly, runs every
    %% narration: check and uploads the site artifact. Only if all pass and the branch is main does the deploy job run, with write
    %% narration: permission and an OIDC token, and publish the artifact.
    participant G as git push to main
    participant B as build job, contents read
    participant A as artifact store
    participant D as deploy job, pages write, id-token write
    participant P as GitHub Pages
    G->>B: trigger, cancel older runs for this ref
    B->>B: checkout, setup with cache, strict build
    B->>B: compile and run snippets, render diagrams, reader and planner tests
    B->>A: upload site artifact
    A-->>D: needs build succeeded, branch is main
    D->>D: request short-lived OIDC token
    D->>P: deploy artifact
    P-->>D: page URL recorded on the environment
```

## A pipeline for a Java service

| Stage | Steps | Gate |
|---|---|---|
| Build | Compile, unit tests, static analysis (Error Prone, SpotBugs), formatting | Any failure |
| Verify | Integration tests (Testcontainers), contract tests, dependency and secret scanning | Failures, critical vulnerabilities |
| Package | Container image ([layered](../kubernetes/02-building-java-images.md)), SBOM, signature ([lesson 4](04-artifacts-versions-and-supply-chain.md)) | Scan policy |
| Deploy to staging | Same artifact, by digest; smoke tests | Smoke failures |
| Deploy to production | Progressive rollout, canary analysis ([lesson 5](05-release-strategies-and-feature-flags.md)) | SLO metrics, automatic rollback |

Two rules matter most: **build once, deploy the same artifact everywhere** (promote by digest; never rebuild per environment), and **configuration per environment comes from outside the artifact**.

## Pipeline security

The pipeline can deploy to production, so it is a prime target.

- **Pin third-party actions to a commit SHA** (tags can be moved), or at least to trusted publishers, and review updates.
- **Minimal `permissions`** per job, default read-only.
- **No long-lived cloud keys**: OIDC federation to short-lived roles scoped by repository, branch and environment.
- **Pull requests from forks** get no secrets; never run untrusted code under `pull_request_target` with a checkout of the fork.
- **Protect `main`** and production environments: required reviews and checks, no direct pushes.
- **Treat build logs as sensitive**: mask secrets, never echo them.

## Interview angle

??? question "What makes a good CI/CD pipeline?"
    Fast feedback (minutes) on every change, quality gates that block bad changes automatically, a single immutable artifact promoted through environments by digest, automated and progressive deployment with automatic rollback, least-privilege credentials via OIDC, and everything defined as code and reviewed.

??? question "How do you secure a CI/CD pipeline?"
    Least-privilege job permissions, short-lived credentials through OIDC instead of stored keys, third-party actions pinned to commit SHAs, no secrets for untrusted fork builds, protected branches and environments with required reviews, signed artifacts with provenance, and dependency and secret scanning.
