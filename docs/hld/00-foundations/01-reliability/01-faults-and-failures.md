---
level: Intermediate
priority: critical
summary: Fault versus failure, hardware, software and human causes, and the bathtub curve of failure probability over time.
objectives:
  - Distinguish fault, error and failure, and explain why we design for fault tolerance rather than fault prevention
  - Classify hardware, software and human faults with their typical causes and countermeasures
  - Read the bathtub curve and compute the expected number of failures in a fleet
related: [hld/00-foundations/01-reliability/02-availability-metrics.md, hld/00-foundations/01-reliability/03-redundancy-and-failover.md, hld/02-scalability-reliability/availability-dr.md]
refs: [ddia, disk-failures, bathtub, cf-leap, aws-wa-rel]
---
# Faults and failures

## Why the distinction matters

You cannot build a system in which nothing ever breaks: disks die, deployments contain bugs, people type the wrong command. What you *can* build is a system in which a broken part does not break the whole. That is only possible if you separate two ideas:

| Term | Meaning | Example |
|---|---|---|
| **Fault** | one component deviates from its specification | a disk returns I/O errors; a pod runs out of memory; a config value is wrong |
| **Error** | the incorrect internal state the fault produces | a replica holds a corrupted page; a request handler gets a null |
| **Failure** | the system as a whole stops delivering the service users expect | checkout returns 500; a payment is lost |

The chain is **fault → error → failure**. Reliability engineering is about breaking the chain: a fault should be *detected*, *contained* and *tolerated* before it becomes a failure. A system that does this is called **fault-tolerant** (or resilient). The goal is not to prevent every fault, which is impossible, but to prevent faults from turning into failures.

```mermaid
flowchart LR
    F["Fault: disk dies"] --> E["Error: replica 2 has no data"] --> X{"Tolerated?"}
    X -- "yes: replicas 1 and 3 still answer" --> OK["Users notice nothing"]
    X -- "no: single copy" --> FAIL["Failure: data unavailable"]
```

!!! tip "Deliberately injecting faults"
    Because faults are inevitable, mature teams *trigger* them on purpose (chaos engineering: kill instances, add latency, fail a zone) to prove the tolerance mechanisms work. A fault-tolerance path that is never exercised usually does not work when it is needed.

## Hardware faults

| Fault | Typical cause | Countermeasure |
|---|---|---|
| Disk failure | mechanical wear, flash wear-out, firmware bugs | RAID, replication across machines, checksums, scrubbing |
| Silent data corruption | bit rot, faulty controllers, cosmic rays in RAM | end-to-end checksums, ECC memory, Merkle-tree comparison |
| Machine failure | power supply, motherboard, kernel panic | stateless instances behind a load balancer, auto-replacement |
| Network failure | switch, cable, NIC, misconfigured router | redundant paths, multiple zones, timeouts and retries |
| Power or cooling loss | utility outage, UPS failure | independent power feeds, separate availability zones |
| Whole data centre | fire, flood, regional power | multi-region deployment, tested disaster recovery |

Two properties of hardware faults shape the design:

1. **At scale they are routine.** If a disk has a mean time to failure of 10 years (about 3,650 days), a fleet of 10,000 disks loses on average 10,000 / 3,650 ≈ **2.7 disks per day**. A failure that is rare for one machine is a daily event for a fleet, so replacing hardware has to be automatic and boring.
2. **They are mostly independent.** One disk dying does not make another disk die, so redundancy works well: two independent copies with a 1% chance each of being down are both down only 0.01% of the time. (Batches of identical drives from the same production run and shared power or cooling do correlate failures, which is why replicas go into different racks and zones.)

A large field study of disk drives at Google (FAST 2007) found that temperature and activity levels correlated with failures much less than previously believed. It also found that models based on SMART health data alone are unlikely to predict *individual* drive failures. The practical lesson: you cannot predict which disk dies next, so design so that it does not matter.

## Software faults

Software faults are more dangerous than hardware faults because they are **correlated**: the same bug runs on every node at the same moment.

| Fault | Example | Countermeasure |
|---|---|---|
| Bug triggered by a specific input | a malformed request crashes every instance that receives it ("query of death") | input validation, crash isolation, request quarantine |
| Bug triggered by time | leap-second handling; certificate expiry; a 32-bit counter overflow | time-related testing, monitoring certificate and counter limits |
| Resource leak | memory, file handles, connections grow until the process dies | limits, leak detection, periodic restarts as a last resort |
| Runaway process | one tenant's query uses all CPU | per-tenant quotas, bulkheads |
| Dependency slowdown | a downstream service becomes slow, callers pile up | timeouts, circuit breakers, load shedding |
| Cascading failure | one overloaded node fails, its load kills the next | see [cascading failures](04-cascading-failures.md) |

On 1 January 2017, a negative time value produced during the leap second crashed part of Cloudflare's DNS infrastructure (see References). The code path existed for years and ran only when a leap second occurred, on every server at once.

**Countermeasures for software faults** are mostly about limiting correlation and blast radius:

- **staged rollouts and canaries**, so that a bad build reaches 1% of servers before 100%
- **cell-based architecture**, so that one bad request or customer affects one cell
- **diversity** where it is cheap, such as different versions or different providers for critical dependencies
- **fast rollback** and **feature flags**, so that a fault can be removed in minutes
- **process isolation**: crash only the request or the worker, not the whole server

## Human faults

People design, deploy, configure and operate systems, and people make mistakes. In a frequently cited 2003 study of large internet services (Oppenheimer and others, discussed in *Designing Data-Intensive Applications*), operator configuration errors were the leading cause of outages, ahead of hardware faults. Most large post-incident reports tell the same story: the trigger is a change.

| Human fault | Countermeasure |
|---|---|
| wrong configuration value | configuration as code, review, validation, staged rollout of config just like code |
| command run against the wrong environment | separate credentials per environment, confirmation for destructive commands |
| manual step forgotten in a procedure | automate runbooks; checklists for what cannot be automated |
| misunderstood interface | good abstractions, safe defaults, clear names, documentation |
| unsafe experiment in production | sandbox environments with production-like data; feature flags |

Two principles: **make the right thing easy and the wrong thing hard** (well-designed APIs and tooling), and **make mistakes cheap to undo** (fast rollback, versioned data, soft deletes, point-in-time recovery). Blameless post-mortems matter because people stop reporting near-misses when they are punished for them.

## The bathtub curve: probability of failure over time

The probability that a component fails is not constant over its life. Plotting the **failure rate** (the hazard rate: the probability of failing in the next instant, given that it has survived until now) against age gives the classic **bathtub curve**:

![Bathtub curve: decreasing infant mortality, constant random failures, increasing wear-out; and cumulative failure probability](../../../assets/diagrams/bathtub-curve.svg)

| Phase | Failure rate | Cause | Engineering response |
|---|---|---|---|
| **Infant mortality** | high, decreasing | manufacturing defects, bad installs, bugs in new releases | burn-in testing; canaries; extra monitoring after changes |
| **Useful life** | low, roughly constant | random, independent events | redundancy; capacity planning with the constant rate |
| **Wear-out** | rising | mechanical wear, flash write limits, ageing capacitors | planned replacement before wear-out; track age of the fleet |

In reliability engineering these phases are often modelled with a **Weibull distribution** whose shape parameter β is below 1 (decreasing rate), equal to 1 (constant rate, which is the exponential distribution) or above 1 (increasing rate).

During the flat part, failures are memoryless, and the probability that a component fails within time *t* is

```text
P(failed by t) = 1 − e^(−t / MTTF)
```

so a disk with MTTF 10 years has a 1 − e^(−0.1) ≈ **9.5%** chance of failing in its first year of useful life, and a fleet of 10,000 such disks sees about 950 failures per year.

!!! warning "Real data is messier than the curve"
    Field studies of large disk fleets have shown failure rates that rise steadily with age instead of staying flat. The bathtub is a model, not a law. Measure your own fleet.

**Software has a bathtub too.** Most incidents cluster right after a change (infant mortality of a release), then the system is stable, and "wear-out" shows up as accumulated state: growing data, leaking resources, certificates approaching expiry, dependencies drifting out of support.

## Engineering scenario

A team saw two database replicas fail within the same week, after two years without disk problems. Both used drives from the same purchase batch, installed on the same day, and both were entering the wear-out phase. The fix had two parts: replace the remaining drives of that batch proactively, and change procurement so that replicas of the same data never share a drive batch. A single fault was expected; correlated wear-out was not.

## Common mistakes

- Treating "fault tolerance" as "no faults": the design must assume faults and contain them.
- Assuming replicas fail independently when they share software version, batch, rack, power or configuration.
- Ignoring the human factor: most outages start with a change, so the change process is part of the reliability design.
- Using the average failure rate during infant mortality, for example in the first hours of a new release.

## Interview questions

??? question "What is the difference between a fault and a failure?"
    A fault is a component deviating from its specification; a failure is the system as a whole not delivering its service. Fault tolerance stops faults from becoming failures through redundancy, isolation and recovery. **Follow-up:** "Give an example of a fault that did not become a failure." A replica's disk dies, the other two replicas keep serving, and the dead node is replaced automatically.

??? question "Why are software faults harder to tolerate than hardware faults?"
    They are correlated. A disk failure hits one machine; a bug or bad configuration hits every machine running that code at the same time, so replication does not help. Countermeasures limit blast radius: canaries, staged rollouts, cells, fast rollback. **Follow-up:** "How would you protect against a query of death?" Isolate per request, detect the crashing input, quarantine it, and make sure retries do not spread it to every replica.

??? question "You run 20,000 servers whose MTTF is 5 years. How many fail per day, and what does that imply?"
    5 years ≈ 1,825 days, so about 20,000 / 1,825 ≈ 11 per day. Replacement and recovery must therefore be fully automated, and the system must always run with some failed machines. **Follow-up:** "What if all of them were installed on the same day?" Then wear-out will come in a wave, and replacement must be planned before it arrives.

??? question "What does the bathtub curve tell an engineer?"
    Failure rates are high just after deployment, low and constant during useful life, and rising at wear-out. So extra care is needed right after changes and installs, redundancy is sized for the constant random rate, and components should be replaced before wear-out.

## Exercises

1. List one hardware, one software and one human fault that could take down a service you own. For each, write the countermeasure that turns it from a failure into a tolerated fault.
2. A fleet has 3,000 SSDs with an MTTF of 1.5 million hours. How many failures per month do you expect during useful life?

??? success "Solution to exercise 2"
    A month is about 730 hours. 3,000 × 730 / 1,500,000 ≈ 1.5 failures per month.

## Summary

Faults are inevitable; failures are a design choice. Hardware faults are frequent at scale but independent, so redundancy handles them. Software and human faults are correlated, so they need isolation, staged change and fast rollback. Failure probability changes over a component's life, which the bathtub curve describes.
