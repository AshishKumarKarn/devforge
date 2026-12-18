---
level: Staff
priority: critical
summary: Measuring delivery with the DORA metrics, managing technical quality, leading incidents, running blameless postmortems, and keeping on-call sustainable.
objectives:
  - Measure delivery performance with the DORA metrics and use them well
  - Lead an incident with clear roles and communication
  - Run blameless postmortems whose actions get done
related: [hld/12-observability/index.md, hld/00-foundations/20-operating-at-scale/06-chaos-engineering-and-game-days.md, leadership/04-technical-strategy-and-roadmaps.md]
refs: [dora-metrics, sre-postmortem, sre-incident, pagerduty-response, staffeng-tech-quality]
---
# Engineering excellence and operations

!!! tip "Go deeper"
    The [DevOps and CI/CD course](../devops/index.md) covers DORA metrics, secure pipelines, feature flags and canaries, infrastructure as code, and SLO-based alerting with runnable models.

Staff engineers are accountable for the **health of systems and of the way teams build them**, not only for new features. This page covers how to measure delivery, how to lead when things break, and how to learn from it.

## Measuring delivery: the DORA metrics

The DORA research programme measures software delivery performance with **throughput** and **instability** metrics:

| Metric | Measures | Kind |
|---|---|---|
| **Change lead time** | time from commit to running in production | throughput |
| **Deployment frequency** | how often changes are deployed | throughput |
| **Failed deployment recovery time** | time to recover from a deployment that needs immediate intervention | throughput |
| **Change fail rate** | share of deployments that need immediate intervention (rollback, hotfix) | instability |
| **Deployment rework rate** | share of deployments that are unplanned, made because of an incident | instability |

DORA's research finds that speed and stability go **together**: the best teams deploy small changes often and recover fast. Use the metrics to find bottlenecks in **your** process and track improvement, never to rank teams or individuals (they will be gamed).

```java title="DoraMetrics.java"
import java.util.*;

public class DoraMetrics {
    /** One production deployment. leadHours = commit to production. */
    record Deploy(int day, double leadHours, boolean failed, double recoveryHours, boolean unplanned) {}

    static double median(List<Double> xs) {
        List<Double> s = new ArrayList<>(xs); Collections.sort(s);
        int n = s.size();
        return n % 2 == 1 ? s.get(n / 2) : (s.get(n / 2 - 1) + s.get(n / 2)) / 2;
    }

    static void report(String team, List<Deploy> d, int days) {
        List<Double> lead = d.stream().map(Deploy::leadHours).toList();
        List<Double> recovery = d.stream().filter(Deploy::failed).map(Deploy::recoveryHours).toList();
        long failed = d.stream().filter(Deploy::failed).count();
        long unplanned = d.stream().filter(Deploy::unplanned).count();
        System.out.printf("%s (%d days)%n", team, days);
        System.out.printf("  change lead time (median)        %6.1f h%n", median(lead));
        System.out.printf("  deployment frequency             %6.2f per day%n", d.size() / (double) days);
        System.out.printf("  failed deployment recovery (med) %6.1f h%n", recovery.isEmpty() ? 0 : median(recovery));
        System.out.printf("  change fail rate                 %6.0f %%%n", 100.0 * failed / d.size());
        System.out.printf("  deployment rework rate           %6.0f %%%n%n", 100.0 * unplanned / d.size());
    }

    public static void main(String[] args) {
        // Big weekly releases: long lead time, risky deploys, slow recovery
        List<Deploy> weekly = List.of(
            new Deploy(3, 120, false, 0, false), new Deploy(10, 140, true, 9, false),
            new Deploy(11, 20, false, 0, true),  new Deploy(17, 130, false, 0, false),
            new Deploy(24, 150, true, 14, false), new Deploy(25, 18, true, 6, true),
            new Deploy(26, 22, false, 0, true));
        // Small changes deployed continuously behind flags
        List<Deploy> continuous = new ArrayList<>();
        for (int i = 0; i < 84; i++)
            continuous.add(new Deploy(i / 3, 3 + (i % 5), i % 21 == 0, 0.5, i % 42 == 1));
        report("Team A, weekly release train", weekly, 28);
        report("Team B, continuous delivery", continuous, 28);
    }
}
```

```text title="Output"
Team A, weekly release train (28 days)
  change lead time (median)         120.0 h
  deployment frequency               0.25 per day
  failed deployment recovery (med)    9.0 h
  change fail rate                     43 %
  deployment rework rate               43 %

Team B, continuous delivery (28 days)
  change lead time (median)           5.0 h
  deployment frequency               3.00 per day
  failed deployment recovery (med)    0.5 h
  change fail rate                      5 %
  deployment rework rate                2 %

```

## Technical quality

Larson's ordering for improving quality across an organisation, from cheapest to most expensive:

1. **Fix hot spots**: the few modules causing most incidents or slowing most changes.
2. **Adopt best practices** that prevent new problems: code review standards, testing, CI checks, incremental rollout.
3. **Leverage points**: invest in interfaces, data models and shared libraries that many teams build on.
4. **Align technical vision** so teams move in the same direction.
5. **Migrations** to better technology, when the above are not enough.
6. **Measure** quality to keep it visible (incidents by cause, lead time, flaky tests).

## Leading an incident

When a serious incident starts, structure matters more than heroics. Common roles (from the Google SRE book and PagerDuty's incident response guide):

| Role | Does |
|---|---|
| **Incident commander** | coordinates, decides, assigns; does **not** debug |
| Operations / technical lead | investigates and applies fixes |
| Communications lead | updates stakeholders and customers on a fixed schedule |
| Scribe | keeps a timeline of actions and findings |

Principles:

- **Mitigate first, diagnose later**: roll back, fail over, shed load, turn off the feature flag. Root cause can wait; customers cannot.
- Declare incidents **early**; downgrading is cheap, a late declaration is not.
- Communicate on a **cadence** ("next update in 30 minutes"), even if nothing has changed.
- One channel, one commander; hand over explicitly when tired.

## Blameless postmortems

After an incident, a written **postmortem** explains what happened, why, and what will change. **Blameless** means the review looks for **system causes**, not guilty people: if one person's action could take production down, the system allowed it.

| Section | Content |
|---|---|
| Summary and impact | who was affected, how long, how badly (with numbers) |
| Timeline | detection, escalation, mitigation, resolution, with times |
| Contributing factors | technical and organisational; usually several, rarely one "root cause" |
| What went well | detection, tooling, people; keep doing it |
| Where we got lucky | near misses that could have made it worse |
| Action items | each with an owner, a priority and a date; prefer ones that remove whole classes of failure |

Most postmortem programmes fail on **follow-through**: track action items like other work, review completion rates, and close the loop in an operations review.

## Sustainable on-call

- Page only for **symptoms users feel** (SLO-based alerts), not every cause.
- Measure pages per shift; more than a couple of out-of-hours pages per week is a reliability problem, not a staffing one.
- Every page should be **actionable** with a runbook; delete or fix alerts that are not.
- Teams that build a service should carry its pager, so they feel its pain.

## Engineering scenario

A team averaged 14 pages a week and three engineers had asked to leave the rotation. A staff engineer classified a month of pages: 60% were non-actionable threshold alerts on CPU and queue depth, 25% came from one flaky dependency, 15% were real user-facing problems. They replaced cause-based alerts with two SLO burn-rate alerts, added a circuit breaker and fallback for the flaky dependency, and turned the remaining causes into tickets. Pages fell to two a week, and the next real outage was detected faster than before.

## Common mistakes

- Using DORA metrics to rank teams, so they are gamed.
- The most senior engineer acting as incident commander and debugging at the same time.
- Diagnosing the root cause before mitigating.
- Postmortems that name a person as the cause, or whose actions are never done.
- Alerting on causes (CPU) instead of symptoms (error rate, latency against SLOs).

## Interview questions

??? question "How do you measure an engineering team's delivery performance?"
    The DORA metrics: change lead time, deployment frequency, failed deployment recovery time, change fail rate and deployment rework rate, used to find bottlenecks and track trends, not to compare teams. Pair them with reliability (SLOs) and developer experience feedback.

??? question "Walk me through how you led a serious incident."
    Declared early, took the commander role and assigned investigation and communications, mitigated first (rollback or failover), communicated on a cadence, then ran a blameless postmortem whose actions removed a class of failure. Give the numbers: detection time, mitigation time, impact.

??? question "What makes a postmortem blameless, and why does it matter?"
    It looks for system and process causes instead of individual fault, assuming people acted reasonably with the information they had. Without it, people hide mistakes, and the organisation stops learning.

## Exercises

1. In `DoraMetrics`, what happens to Team A's change fail rate if they split each weekly release into daily releases with the same total change? Reason about it, then model it.
2. Take your last incident and rewrite its action items so each removes a class of failure, with an owner and a date.

## Summary

Measure delivery with the five DORA metrics to find bottlenecks, not to rank teams; speed and stability improve together through small, frequent changes. Improve quality from hot spots outward. Lead incidents with clear roles, mitigate before diagnosing, and communicate on a cadence. Run blameless postmortems with owned, dated actions and track their completion. Keep on-call sustainable with actionable, symptom-based alerts.
