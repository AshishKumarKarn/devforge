---
level: Intermediate
summary: What DevOps means in practice, the flow from commit to production, the four DORA metrics computed from a deployment log in a runnable program, this site's own pipeline as observed data, and why small, frequent changes are safer than big, rare ones.
objectives:
  - Explain DevOps as a set of practices with measurable outcomes
  - Compute and interpret the DORA delivery metrics
  - Argue for small batches with evidence
related: [leadership/08-engineering-excellence-and-operations.md, devops/02-branching-and-continuous-integration.md, kubernetes/05-pods-deployments-and-rollouts.md]
refs: [dora-metrics, continuous-delivery]
---
# DevOps and delivery metrics

DevOps is not a team or a tool. It is a set of practices that let the people who build a service also ship and run it safely: version control for everything, automated build and test on every change, automated deployment, small batches, observability, and learning from incidents. Its outcome is measurable.

## The four DORA metrics

The DORA research programme found four measures that separate high and low performers, and that **speed and stability go together** rather than trading off:

| Metric | Question | Throughput or stability |
|---|---|---|
| **Deployment frequency** | How often do we deploy to production? | Throughput |
| **Lead time for changes** | How long from commit to running in production? | Throughput |
| **Change failure rate** | What share of deployments cause a failure needing a fix? | Stability |
| **Failed deployment recovery time** | How long to recover from such a failure? | Stability |

They come straight out of your deployment log:

```java title="DoraMetrics.java"
import java.time.*;
import java.util.*;

/** The four DORA metrics computed from a deployment log: frequency, lead time, change failure rate and time to restore. */
public class DoraMetrics {
    record Deploy(LocalDateTime committed, LocalDateTime deployed, boolean failed, Duration restore) {}

    public static void main(String[] args) {
        Random r = new Random(7); List<Deploy> log = new ArrayList<>();
        LocalDateTime t = LocalDateTime.of(2026, 11, 2, 9, 0);
        for (int day = 0; day < 28; day++) {
            LocalDateTime d = t.plusDays(day);
            if (d.getDayOfWeek().getValue() > 5) continue;                    // no weekend deploys
            int deploys = 1 + r.nextInt(4);
            for (int i = 0; i < deploys; i++) {
                LocalDateTime deployed = d.plusHours(1 + 2L * i);
                LocalDateTime committed = deployed.minusMinutes(40 + r.nextInt(300));
                boolean failed = r.nextDouble() < 0.08;
                log.add(new Deploy(committed, deployed, failed, failed ? Duration.ofMinutes(10 + r.nextInt(80)) : Duration.ZERO));
            }
        }
        double perDay = log.size() / 20.0;
        List<Long> lead = log.stream().map(x -> Duration.between(x.committed(), x.deployed()).toMinutes()).sorted().toList();
        List<Deploy> failures = log.stream().filter(Deploy::failed).toList();
        List<Long> restore = failures.stream().map(x -> x.restore().toMinutes()).sorted().toList();
        System.out.printf("deployments: %d in 4 weeks, %.1f per working day%n", log.size(), perDay);
        System.out.printf("lead time for changes: median %d min, p90 %d min%n", lead.get(lead.size() / 2), lead.get((int) (lead.size() * 0.9)));
        System.out.printf("change failure rate: %d of %d = %.1f%%%n", failures.size(), log.size(), 100.0 * failures.size() / log.size());
        System.out.printf("failed deployment recovery time: median %d min, worst %d min%n", restore.get(restore.size() / 2), restore.get(restore.size() - 1));
    }
}
```

```text title="Output"
deployments: 57 in 4 weeks, 2.9 per working day
lead time for changes: median 215 min, p90 321 min
change failure rate: 3 of 57 = 5.3%
failed deployment recovery time: median 50 min, worst 69 min
```

Measure them per service from data you already have (CI/CD runs, incident tickets), look at trends rather than absolute targets, and never turn them into individual performance goals: they describe the system of work, and gamed metrics stop describing anything.

## Observed: this site's own pipeline

Every page of this site goes through the pipeline in [lesson 3](03-pipelines-in-practice.md): strict build, every Java snippet compiled and run, every diagram rendered, the page reader and planner tested, then deployed to GitHub Pages.

```text title="Observed: GitHub Actions runs on main, December 2026"
pushes to main fetched:    36
final conclusion:          36 success
runs needing a re-run:     1  (checkout step failed transiently, re-run passed)
duration of successful runs: median 104 s, p90 154 s
```

Lead time from commit to live page is about two minutes, and a broken snippet or diagram cannot reach production because the build fails first. The one red run was infrastructure, not code: worth tracking separately from real change failures.

```mermaid
sequenceDiagram
    %% narration: A developer pushes a small change. CI builds and tests it in minutes. If anything fails the change never deploys
    %% narration: and the developer fixes it while the context is fresh. If it passes, it deploys automatically, and monitoring
    %% narration: confirms health. Small changes make both failures and fixes small.
    participant Dev as developer
    participant CI as CI pipeline
    participant P as production
    participant M as monitoring
    Dev->>CI: push a small change
    CI->>CI: build, test, scan, about 2 minutes
    alt checks fail
        CI-->>Dev: red build, fix while context is fresh
    else checks pass
        CI->>P: automated deploy, progressive
        P->>M: metrics, logs, traces
        M-->>Dev: healthy, or alert and roll back
    end
```

## Why small batches win

- A small change is easy to review, test, deploy and **roll back**; when it breaks, the cause is obvious.
- Big releases batch risk: many changes fail together, and finding which one broke production takes hours.
- Frequent deployment keeps the deployment process itself exercised and automated, so it stops being an event.

## Interview angle

??? question "What are the DORA metrics?"
    Deployment frequency and lead time for changes (throughput), change failure rate and failed deployment recovery time (stability). The research shows high performers are better on all four at once: speed and stability are not a trade-off when changes are small and automated.

??? question "How would you improve a team that deploys once a month?"
    Measure the four metrics and map the path from commit to production to find the waits (manual testing, approvals, environment queues). Automate build, tests and deployment, shrink batch size with trunk-based development and feature flags, add progressive delivery and fast rollback, and deploy more often to make it routine.
