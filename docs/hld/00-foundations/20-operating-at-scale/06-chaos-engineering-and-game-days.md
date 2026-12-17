---
level: Senior
summary: Chaos engineering as experiments with a hypothesis and a blast radius, what to inject, game days for people and runbooks, and how to start safely.
objectives:
  - Design a chaos experiment with a steady-state hypothesis, a limited blast radius and abort conditions
  - Choose failures to inject at the infrastructure, network, dependency and application levels
  - Run a game day that tests people and runbooks as well as systems
related: [hld/00-foundations/20-operating-at-scale/02-disaster-recovery-and-backups.md, hld/12-observability/slo-incidents.md, hld/00-foundations/15-resilience-patterns/index.md]
refs: [principles-chaos, sre-incident, aws-fis]
---
# Chaos engineering and game days

## Why it matters

Timeouts, retries, failover and circuit breakers are code paths that run only when something breaks, so they are the least tested code you have. Chaos engineering runs those paths **on purpose, under control**, to find weaknesses before an outage does.

## An experiment, not random breakage

From the Principles of Chaos Engineering:

1. Define **steady state** with a business metric (orders per minute, successful plays), not CPU.
2. **Hypothesise** that steady state continues during the failure: "if one cache node dies, checkout success stays above 99.5% and p99 below 800 ms".
3. **Inject** a realistic failure.
4. **Limit the blast radius**: one instance, one zone, 1% of traffic; have an abort button and automatic stop conditions.
5. **Compare** with a control group and learn. A disproved hypothesis is a success: you found a weakness.

```mermaid
flowchart LR
    H["hypothesis: steady state holds"] --> I["inject failure, small blast radius"]
    I --> O["observe business metric vs control"]
    O --> D{"steady state held?"}
    D -->|"yes"| W["widen scope or automate as a regular test"]
    D -->|"no"| F["abort, fix weakness, repeat"]
```

## What to inject

| Level | Examples |
|---|---|
| Infrastructure | kill instances or pods, lose a zone, fill a disk, exhaust memory |
| Network | latency, packet loss, partition between services, DNS failure |
| Dependencies | a downstream returns errors or slow responses, a database fails over |
| Application | exceptions in a code path, clock skew, expired certificates |
| Load | sudden traffic spike, retry storm |

**Latency is the most valuable injection**: slow dependencies cause more outages than dead ones, because they hold threads and connections ([cascading failures](../01-reliability/04-cascading-failures.md)).

## Game days

A game day is a scheduled exercise where a team runs a scenario ("the primary database region is lost") end to end: detection, paging, diagnosis with real dashboards, runbook execution, communication, and recovery. It tests **people and procedures**: Does the alert fire? Does the on-call engineer have access? Is the runbook current? Can we fail back? Record findings like an incident and fix them.

## Starting safely

1. Start in staging, then production with tiny blast radius during working hours with the team watching.
2. Prerequisites: good observability, SLO-based alerts, the ability to stop the experiment instantly.
3. Begin with failures you believe you handle (killing one stateless instance) and progress.
4. Automate passing experiments to run continuously, so regressions are caught.
5. Tools: Chaos Monkey, AWS Fault Injection Service, Gremlin, Chaos Mesh and LitmusChaos for Kubernetes, Toxiproxy for network faults in tests.

## Common mistakes

- Breaking things without a hypothesis or an abort plan.
- Measuring infrastructure metrics instead of user-facing outcomes.
- Experiments only in staging, which never behaves like production.
- Running a game day and not fixing what it found.

## Interview questions

??? question "How do you know your failover works?"
    Exercise it: scheduled chaos experiments that kill instances and fail over databases with a steady-state business metric as the pass criterion, plus regular game days that fail over a region for real. Record the measured RTO and RPO each time. **Follow-up:** "Isn't that risky in production?" Less risky than finding out during a real outage; start with a small blast radius, abort conditions and the team watching.

??? question "What failure would you inject first?"
    Added latency on a critical dependency, because it reveals missing timeouts, unbounded retries and thread-pool exhaustion, the usual causes of cascading failures.

## Summary

Chaos engineering tests resilience mechanisms with controlled experiments: steady-state hypothesis, realistic failures, small blast radius, abort conditions and comparison with a control. Game days add people and runbooks. Start small, measure user outcomes, automate what passes and fix what fails.
