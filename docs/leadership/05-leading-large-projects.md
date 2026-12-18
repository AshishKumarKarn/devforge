---
level: Senior
priority: critical
summary: Leading projects that span teams and quarters, from kickoff and milestones to three-point estimates, the critical path, risk registers, status updates and migrations that actually finish.
objectives:
  - Set up a cross-team project with clear outcomes, owners and milestones
  - Estimate with ranges and find the critical path
  - Communicate status and risk, and run migrations to completion
related: [leadership/04-technical-strategy-and-roadmaps.md, hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md, behavioural/06-leadership-ownership-and-ambiguity.md]
refs: [lethain-migrations, fowler-strangler, fowler-parallel]
---
# Leading large projects

Staff engineers are often asked to lead projects no single team owns: a platform migration, a new region, a re-architecture across five services. These fail less from bad technology than from unclear ownership, hidden dependencies, optimistic estimates and silent drift.

## Kickoff: make the project legible

Before work starts, write a one-page **project brief** and get it agreed:

| Item | Example |
|---|---|
| Outcome | "All card payments run on the new ledger; the legacy ledger is switched off" |
| Why now | "Legacy ledger cannot support the March EU regulation" |
| Measures of success | "Zero reconciliation differences for 30 days; p99 posting latency below 200 ms" |
| Scope and non-goals | "Not included: wallet payments, reporting rewrite" |
| Owners | one **directly responsible individual** for the project; one owner per workstream |
| Milestones | dated, demonstrable outcomes (next section) |
| Risks | top five, with owners (see the risk register) |
| Communication | weekly written status, fortnightly stakeholder review, one channel |

## Milestones that mean something

A good milestone is **demonstrable** ("EU test merchants process payments on the new ledger in production behind a flag"), not an activity ("ledger service 80% done"). Order them to:

- **Retire risk early**: build the riskiest, least-known part first, even as a thin slice.
- Deliver a **walking skeleton** end to end early, then thicken it.
- Put **real traffic** on the system as early as safely possible (shadow traffic, internal users, one small market).

## Estimate with ranges, and find the critical path

Single-number estimates hide uncertainty. Ask each owner for three numbers: **optimistic (O)**, **most likely (M)** and **pessimistic (P)**. The PERT approximation gives an expected duration `(O + 4M + P) / 6` and a standard deviation `(P - O) / 6`.

The **critical path** is the longest chain of dependent tasks; any delay on it delays the whole project, while other tasks have **slack**. Your attention, and help, belong on the critical path.

```java title="CriticalPath.java"
import java.util.*;

public class CriticalPath {
    record Task(String id, String name, double o, double m, double p, List<String> deps) {
        double expected() { return (o + 4 * m + p) / 6; }
        double variance() { double sd = (p - o) / 6; return sd * sd; }
    }

    public static void main(String[] args) {
        List<Task> tasks = List.of(   // weeks; listed in dependency order
            new Task("A", "Ledger schema and API",        2, 3,  6, List.of()),
            new Task("B", "Dual-write from checkout",     2, 4,  9, List.of("A")),
            new Task("C", "Backfill historical entries",  1, 2,  6, List.of("A")),
            new Task("D", "Reconciliation job",           2, 3,  5, List.of("A")),
            new Task("E", "Shadow reads and compare",     1, 2,  4, List.of("B", "C", "D")),
            new Task("F", "Switch reads, market by market", 2, 3, 8, List.of("E")),
            new Task("G", "Retire legacy ledger",         1, 1,  3, List.of("F")));

        Map<String, Task> byId = new LinkedHashMap<>();
        Map<String, Double> finish = new HashMap<>();
        Map<String, String> via = new HashMap<>();
        for (Task t : tasks) {
            byId.put(t.id(), t);
            double start = 0; String from = null;
            for (String d : t.deps()) if (finish.get(d) > start) { start = finish.get(d); from = d; }
            finish.put(t.id(), start + t.expected());
            via.put(t.id(), from);
        }

        String last = Collections.max(finish.entrySet(), Map.Entry.comparingByValue()).getKey();
        Deque<String> path = new ArrayDeque<>();
        for (String id = last; id != null; id = via.get(id)) path.addFirst(id);

        System.out.println("task                              expected  finishes  slack");
        double end = finish.get(last);
        for (Task t : tasks) {
            double latestFinish = latestFinish(t.id(), tasks, end);
            System.out.printf("%s %-31s %5.1f w   %5.1f w  %4.1f w%s%n", t.id(), t.name(), t.expected(),
                    finish.get(t.id()), latestFinish - finish.get(t.id()), path.contains(t.id()) ? "  critical" : "");
        }

        double mean = 0, var = 0;
        for (String id : path) { mean += byId.get(id).expected(); var += byId.get(id).variance(); }
        double sd = Math.sqrt(var);
        System.out.printf("%ncritical path: %s%n", String.join(" -> ", path));
        System.out.printf("expected %.1f weeks, standard deviation %.1f%n", mean, sd);
        System.out.printf("about 50%% likely by week %.0f, about 84%% by week %.0f, about 98%% by week %.0f%n",
                Math.ceil(mean), Math.ceil(mean + sd), Math.ceil(mean + 2 * sd));
        double naive = tasks.stream().filter(t -> path.contains(t.id())).mapToDouble(Task::m).sum();
        System.out.printf("adding the 'most likely' numbers alone gives %.0f weeks%n", naive);
    }

    /** Latest finish that does not delay the end: backward pass over successors. */
    static double latestFinish(String id, List<Task> tasks, double end) {
        double lf = end;
        for (Task s : tasks)
            if (s.deps().contains(id)) lf = Math.min(lf, latestFinish(s.id(), tasks, end) - s.expected());
        return lf;
    }
}
```

```text title="Output"
task                              expected  finishes  slack
A Ledger schema and API             3.3 w     3.3 w   0.0 w  critical
B Dual-write from checkout          4.5 w     7.8 w   0.0 w  critical
C Backfill historical entries       2.5 w     5.8 w   2.0 w
D Reconciliation job                3.2 w     6.5 w   1.3 w
E Shadow reads and compare          2.2 w    10.0 w   0.0 w  critical
F Switch reads, market by market    3.7 w    13.7 w   0.0 w  critical
G Retire legacy ledger              1.3 w    15.0 w   0.0 w  critical

critical path: A -> B -> E -> F -> G
expected 15.0 weeks, standard deviation 1.8
about 50% likely by week 15, about 84% by week 17, about 98% by week 19
adding the 'most likely' numbers alone gives 13 weeks
```

Two lessons from the numbers: the sum of "most likely" estimates is **optimistic**, because delays add up and rarely cancel; and the date to commit to depends on how sure you need to be. Communicate a **range with a confidence** ("about week 15, very likely by week 17"), and narrow it as milestones complete.

## Risks and dependencies

Keep a **risk register**: each risk with likelihood, impact, an owner, a mitigation and a trigger ("if the backfill exceeds 3 weeks, we reduce history to 2 years"). Review it weekly. For dependencies on other teams:

- Get commitments **in their planning**, not as favours; make them visible on both roadmaps.
- Offer to do the work in their codebase, with their review, when they lack capacity.
- Have a fallback for each critical external dependency.

## Status that people read

A weekly written update, the same format every week:

```text
Ledger migration — week 9 of ~15 (84%: week 17) — status: AT RISK (was ON TRACK)
Since last week: dual-write live for 5% of EU checkout; reconciliation job running nightly.
Next week: dual-write 50% EU; start backfill.
Risk: backfill throughput is 40% of plan (task C). Mitigation: parallelise by month,
      decision needed from data platform on extra replicas by Thursday (owner: Priya).
Decisions needed: none other.
```

Status rules: lead with the **colour and why it changed**, report **outcomes not activity**, make **asks explicit with owners and dates**, and turn a status red **early**. "Green, green, green, red" in the final month is the classic failure; leaders forgive bad news early, not late.

## Migrations that finish

Migrations are the most common large project and the most common to stall at 80%. Larson's approach:

1. **De-risk**: migrate the hardest, most representative consumers first, not the easiest, so you learn early.
2. **Enable**: make migration cheap with tooling, automation, documentation, and do it for teams where possible.
3. **Finish**: track every remaining consumer by name, migrate the long tail yourself, and **switch off the old system**. A migration that leaves both systems running has doubled the cost.

Technical patterns: dual writes and shadow reads with comparison, the strangler fig (route traffic piece by piece), expand and contract for schemas, feature flags per market or customer for rollback.

## Engineering scenario

A service-mesh rollout had been "90% done" for two quarters: 140 of 155 services migrated. A staff engineer listed the 15 remaining by name: six had a custom TLS setup, five belonged to a team with no capacity, four were nearly dead. They wrote an adapter for the TLS cases, migrated the five services themselves with the owners' review, worked with product to decommission the four, and switched off the old proxy configuration six weeks later. Tracking by name, not percentage, was what finished it.

## Common mistakes

- No single responsible owner, so every problem is somebody else's.
- Milestones as activities instead of demonstrable outcomes.
- Single-number estimates, and dates from summing "most likely" values.
- Spreading attention evenly instead of on the critical path.
- Status reports that stay green until it is too late.
- Migrations that start with the easiest consumers and never switch off the old system.

## Interview questions

??? question "Tell me about the largest project you led across teams."
    Outcome and why it mattered, how ownership and milestones were set, how dependencies and risks were managed, one thing that went wrong and how it was caught, and the measurable result. Show the mechanisms (brief, register, weekly status), not just effort.

??? question "Your project is going to miss its date. What do you do?"
    Tell stakeholders early with the new range and why. Then options: cut or phase scope, add help on the critical path only, remove dependencies, or move the date. Recommend one, with its trade-off, and let the owner of the date decide.

??? question "How do you estimate a project with many unknowns?"
    Break it down, give three-point estimates, spike the biggest unknowns first, compute the critical path, communicate a range with confidence, and narrow it as milestones land.

## Exercises

1. In `CriticalPath`, the backfill (task C) becomes `2, 5, 12` weeks. Does the critical path change? How does the 84% date move?
2. Write a one-page brief and a first weekly status for a project you are working on now.

## Summary

Make large projects legible with a brief: outcome, measures, scope, one responsible owner, milestones and risks. Use demonstrable milestones that retire risk early. Estimate with ranges, find the critical path and focus there, and commit to dates with an explicit confidence. Keep a risk register, secure cross-team dependencies in the other teams' plans, and write short, honest weekly status. Finish migrations by tracking the long tail by name and switching the old system off.
