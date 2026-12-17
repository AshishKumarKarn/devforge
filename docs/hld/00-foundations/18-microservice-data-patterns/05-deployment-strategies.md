---
level: Senior
priority: critical
summary: Rolling, blue-green and canary deployments, automated canary analysis with a working statistical check, feature flags, shadow traffic, and database compatibility.
objectives:
  - Compare rolling, blue-green and canary deployments by risk, cost and rollback speed
  - Decide automatically whether a canary is healthy, using a statistical comparison
  - Separate deployment from release with feature flags, and keep databases compatible
related: [hld/00-foundations/18-microservice-data-patterns/03-strangler-fig-and-migrations.md, hld/10-microservices/communication-deployment.md, hld/12-observability/slo-incidents.md]
refs: [fowler-bluegreen, fowler-canary, sre-canary, feature-toggles, k8s-deploy, argo-rollouts]
---
# Deployment strategies

Most production incidents follow a change. Deployment strategies limit how many users a bad change can reach and how fast it can be undone.

## Rolling

Replace instances a few at a time (Kubernetes Deployments: `maxSurge`, `maxUnavailable`), checking readiness before continuing.

- No extra capacity needed; the default in most platforms.
- Old and new versions **serve traffic at the same time**: they must be compatible with each other and with the data.
- Rollback is another rolling deployment: minutes.

## Blue-green

Run two complete environments. **Blue** serves production; deploy to **green**, test it, then switch the router to green. Blue stays ready for instant rollback.

```mermaid
flowchart LR
    R["router / load balancer"] -->|"100%"| B["blue: v1 (live)"]
    R -.->|"0%, after switch 100%"| G["green: v2 (tested)"]
    B --> DB[("shared database")]
    G --> DB
```

- **Instant switch and rollback.**
- Double capacity during the deployment.
- The database is usually shared, so schema changes must work with both versions ([expand and contract](03-strangler-fig-and-migrations.md#expand-and-contract)).
- All users switch at once: a bug reaches everyone, though briefly.

## Canary

Send a **small share** of traffic (1%, then 5%, 25%, 100%) to the new version, compare it with the old one, and continue only if it is healthy.

```mermaid
flowchart LR
    R["router"] -->|"95%"| S["stable v1"]
    R -->|"5%"| C["canary v2"]
    S & C --> M["metrics per version: errors, latency, saturation, business KPIs"]
    M --> D{"canary as good as baseline?"}
    D -->|"yes"| P["increase share"]
    D -->|"no"| RB["roll back automatically"]
```

The Google SRE workbook makes the key observation: because the canary handles a small share of traffic, its errors are **invisible in overall metrics**. Compare the canary against a baseline **per version**, and test whether the difference is statistically meaningful, not just eyeballed.

```java title="CanaryAnalysis.java"
public class CanaryAnalysis {
    /** Two-proportion z-test: is the canary's error rate significantly higher than the baseline's? */
    static String evaluate(String name, long baseReq, long baseErr, long canReq, long canErr) {
        double p1 = (double) baseErr / baseReq, p2 = (double) canErr / canReq;
        double pooled = (double) (baseErr + canErr) / (baseReq + canReq);
        double se = Math.sqrt(pooled * (1 - pooled) * (1.0 / baseReq + 1.0 / canReq));
        double z = (p2 - p1) / se;
        boolean enoughData = canReq >= 2_000;
        String verdict = !enoughData ? "WAIT (not enough canary traffic)"
                : z > 2.33 ? "FAIL, roll back (worse at 99% confidence)"
                : "PASS, promote";
        return String.format("%-22s baseline %.2f%%  canary %.2f%%  z=%5.2f  -> %s", name, 100 * p1, 100 * p2, z, verdict);
    }

    public static void main(String[] args) {
        System.out.println(evaluate("healthy release", 190_000, 380, 10_000, 21));
        System.out.println(evaluate("noisy but fine", 190_000, 380, 10_000, 27));
        System.out.println(evaluate("real regression", 190_000, 380, 10_000, 45));
        System.out.println(evaluate("too early to tell", 190_000, 380, 900, 4));
    }
}
```

```text title="Output"
healthy release        baseline 0.20%  canary 0.21%  z= 0.22  -> PASS, promote
noisy but fine         baseline 0.20%  canary 0.27%  z= 1.51  -> PASS, promote
real regression        baseline 0.20%  canary 0.45%  z= 5.29  -> FAIL, roll back (worse at 99% confidence)
too early to tell      baseline 0.20%  canary 0.44%  z= 1.63  -> WAIT (not enough canary traffic)
```

A canary error rate of 0.27% against a 0.20% baseline looks worse but is within normal variation at this traffic volume; 0.45% is a real regression. Tools such as Argo Rollouts, Flagger and Spinnaker's Kayenta automate this analysis and the rollback.

## Comparison

| | Rolling | Blue-green | Canary |
|---|---|---|---|
| Users exposed to a bad version | growing share during the rollout | everyone, until switched back | a small share, until analysis fails |
| Rollback | minutes | seconds | seconds (shift traffic back) |
| Extra capacity | small | double | small |
| Needs | readiness checks | router switch, two environments | per-version metrics, traffic splitting, automated analysis |

## Separating deployment from release: feature flags

**Deploy** code dark, then **release** it by turning on a flag, for a percentage of users, internal staff, or one market. Rollback becomes a flag change, not a deployment. Flags also enable trunk-based development and [branch by abstraction](03-strangler-fig-and-migrations.md#inside-the-code-branch-by-abstraction).

Flags are debt: each one doubles code paths. Give release flags an owner and an expiry, and remove them once fully rolled out.

## Shadow traffic

**Mirror** a copy of real production requests to the new version and discard its responses, comparing behaviour and performance without affecting users. Ideal for read paths and rewrites; dangerous for writes and side effects (emails, payments), which must be disabled or pointed at sandboxes.

## Engineering scenario

A release changed a serialisation library, and 2% of checkout requests with a rare currency failed. In overall dashboards, the error rate rose from 0.20% to 0.30% after a rolling deployment, below the alert threshold; it took six hours and customer complaints to notice. The team moved to canaries with per-version analysis: the next similar regression would show up as a statistically significant difference between canary and baseline within minutes, at 5% of traffic, and roll back automatically.

## Common mistakes

- Comparing canary errors with the global error rate.
- Deciding on too little canary traffic.
- Database migrations that break the previous version.
- Feature flags that are never removed.
- Shadowing write traffic with side effects enabled.

## Interview questions

??? question "Blue-green or canary?"
    Blue-green gives an instant switch and rollback but exposes everyone at once and needs double capacity; canary exposes a small share first and decides by comparing metrics with a baseline, so it catches regressions with little impact. Many teams canary within a blue-green or rolling setup. **Follow-up:** "How do you decide a canary is healthy?" Compare canary and baseline per version on error rate, latency and business metrics with a statistical test and a minimum sample size, automatically.

??? question "How do you deploy a change that needs a schema change?"
    Make it backward compatible with expand and contract: deploy the schema expansion first, then code that handles both, backfill, switch, and remove the old schema only after the old code is gone, so every deployment and rollback step is safe.

## Exercises

1. In `CanaryAnalysis`, how many canary requests are needed to detect a rise from 0.20% to 0.30% errors at 99% confidence?
2. Design the release of a new pricing algorithm using a flag, a canary and a parallel run.

## Summary

Rolling deployments are cheap but mix versions; blue-green switches and rolls back instantly; canaries limit exposure and need per-version, statistical comparison against a baseline. Feature flags separate deployment from release, shadow traffic tests safely, and expand and contract keeps the database compatible throughout.
