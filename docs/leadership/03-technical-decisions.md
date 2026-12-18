---
level: Senior
priority: critical
summary: Making technical decisions at the right speed, one-way and two-way doors, deciding with incomplete information, weighted decision matrices with sensitivity checks, architecture decision records, and disagree and commit.
objectives:
  - Match the decision process to how reversible and costly a decision is
  - Compare options with a weighted matrix and check whether the result is robust
  - Record decisions as ADRs so the reasons survive
related: [leadership/02-design-docs-and-rfcs.md, leadership/06-influence-and-alignment.md, behavioural/04-conflict-and-influence.md]
refs: [amazon-2016-letter, nygard-adr, adr-org]
---
# Technical decisions

A large part of senior and staff work is making decisions, or making sure the right decision gets made, at the right speed, by the right people, with the reasons written down.

## Match the process to the decision

Amazon's shareholder letters describe two kinds of decision:

- **Two-way doors**: reversible. If wrong, you walk back through. Decide fast, with a small group, and correct later.
- **One-way doors**: hard or impossible to reverse. Slow down, consult widely, write it down.

The common failure in growing organisations is to use the one-way-door process for everything, so everything is slow. The 2016 letter also suggests most decisions should be made with **about 70% of the information** you wish you had; waiting for 90% is usually too slow, provided you are good at noticing and correcting bad decisions.

| Decision | Door | Process |
|---|---|---|
| library for a new internal service | two-way | team decides, note in the PR or ADR |
| feature flag default, timeout value | two-way | owner decides, monitor and adjust |
| public API shape, event schema | mostly one-way | design doc, consumers review |
| primary database, data model of core entities | one-way | design doc, alternatives, prototype, senior review |
| build versus buy a core platform | one-way | strategy-level, with cost and exit plan |

Many decisions can be **turned into** two-way doors: a feature flag, an abstraction layer, a reversible migration with dual writes, a time-boxed pilot. That is often the best move when the team cannot agree.

## Who decides

Before debating, settle **who makes the decision**: one named person (a tech lead, an architect, an owner), with others **consulted** and **informed**. Consensus is pleasant when it happens, but as a requirement it gives a veto to everyone. A clear decider plus a fair hearing is faster and usually feels fairer.

## Weighted decision matrices

When options differ on several criteria, a weighted matrix makes the trade-offs explicit and the discussion concrete: people argue about weights and scores, not about who is right.

1. List the criteria from the goals (not from the favourite option).
2. Agree the **weights before scoring**.
3. Score each option 1 to 5 per criterion, with a sentence of evidence each.
4. Check **sensitivity**: does the winner change if a weight moves a little? If yes, the decision depends on that weight; discuss that, not the totals.

```java title="DecisionMatrix.java"
import java.util.*;

public class DecisionMatrix {
    record Option(String name, int[] scores) {}

    static double total(Option o, double[] w) {
        double s = 0;
        for (int i = 0; i < w.length; i++) s += w[i] * o.scores()[i];
        return s;
    }

    static Option winner(List<Option> options, double[] w) {
        return options.stream().max(Comparator.comparingDouble(o -> total(o, w))).orElseThrow();
    }

    public static void main(String[] args) {
        // Decision: how should order events reach five downstream teams?
        String[] criteria = {"reliability", "operational load", "migration effort", "latency", "team familiarity"};
        double[] weights   = {0.30, 0.25, 0.20, 0.15, 0.10};   // agreed before scoring
        List<Option> options = List.of(
            new Option("REST polling (today)", new int[]{2, 4, 5, 2, 5}),
            new Option("Self-run Kafka",       new int[]{5, 2, 2, 5, 3}),
            new Option("Managed event bus",    new int[]{4, 4, 3, 4, 3}));

        options.stream()
               .sorted(Comparator.comparingDouble((Option o) -> total(o, weights)).reversed())
               .forEach(o -> System.out.printf("%-22s %.2f%n", o.name(), total(o, weights)));
        String base = winner(options, weights).name();
        System.out.println("winner: " + base);

        System.out.println("\nsensitivity: double or halve one weight (others rescaled)");
        for (int c = 0; c < criteria.length; c++) {
            for (double factor : new double[]{2.0, 0.5}) {
                double[] w = weights.clone();
                w[c] *= factor;
                double sum = Arrays.stream(w).sum();
                for (int i = 0; i < w.length; i++) w[i] /= sum;
                String win = winner(options, w).name();
                if (!win.equals(base))
                    System.out.printf("  %-17s x%.1f -> %s wins%n", criteria[c], factor, win);
            }
        }
        System.out.println("  (all other changes keep the winner)");
    }
}
```

```text title="Output"
Managed event bus      3.70
Self-run Kafka         3.45
REST polling (today)   3.40
winner: Managed event bus

sensitivity: double or halve one weight (others rescaled)
  reliability       x2.0 -> Self-run Kafka wins
  reliability       x0.5 -> REST polling (today) wins
  operational load  x0.5 -> Self-run Kafka wins
  migration effort  x2.0 -> REST polling (today) wins
  (all other changes keep the winner)
```

The sensitivity check is the useful part. Here the winner is **fragile**: the totals are close (3.70, 3.45, 3.40), and four single changes flip the result. The matrix has not decided anything; it has shown that the real question is how much the team values reliability against migration effort. Discuss that, gather better evidence for the reliability scores (for example incident history of polling), or reduce the risk of being wrong by making the choice reversible (a thin publishing interface, a pilot with one consumer).

## Architecture decision records

An **ADR** is a short document (about one page) recording one significant decision, kept with the code (for example `docs/adr/0007-use-managed-event-bus.md`). Michael Nygard's original format:

| Section | Content |
|---|---|
| Title and number | "ADR 7: Use a managed event bus for order events" |
| Status | proposed, accepted, deprecated, superseded by ADR 12 |
| Context | the forces at play: requirements, constraints, options |
| Decision | "We will ..." in active voice |
| Consequences | what becomes easier and harder, including the costs we accept |

ADRs are **immutable**: when a decision changes, write a new ADR that supersedes the old one. Two years later, they answer the question every new engineer asks: "Why on earth did we do it this way?" Without them, teams either repeat old debates or are afraid to change anything.

## Disagree and commit

When a decision goes against you:

1. Make sure you were **heard**: state your concern once, clearly, with evidence, to the decider.
2. Ask what would change the decision, and agree a **checkpoint** ("If p99 exceeds 500 ms after launch, we revisit").
3. Then **commit fully**: implement it as if it were your idea, and do not reopen it in hallways.
4. Escalate only for ethics, safety, security or legal issues, or when the decision was made without the facts.

Leaders do this too: a staff engineer who visibly commits to a decision they argued against shows the team how it is done.

## Engineering scenario

A team spent five weeks debating gRPC versus REST for a new internal API; design meetings kept ending without a decision. A staff engineer asked two questions: who decides (the owning team's lead) and whether it is a one-way door (no: the service had two consumers and a thin adapter layer). The lead chose REST with OpenAPI that week, recorded an ADR with a checkpoint ("revisit if we add streaming or exceed 20 consumers"), and the team shipped the first version three weeks later.

## Common mistakes

- Heavy process for reversible decisions; casual process for irreversible ones.
- No named decider, so consensus becomes a veto.
- Scoring first and choosing weights afterwards to fit the favourite.
- Decisions recorded only in meeting memories and chat threads.
- Committing in the meeting and undermining the decision afterwards.

## Interview questions

??? question "How do you make a technical decision when the team cannot agree?"
    Clarify the decider and whether it is reversible. If reversible, decide quickly with a checkpoint. If not, make criteria and weights explicit, compare options, look for ways to make it reversible (flags, adapters, pilots), and let the decider decide after a fair hearing. Record it in an ADR.

??? question "Tell me about a decision you disagreed with but committed to."
    State the decision and my concern, how I raised it with evidence, the checkpoint we agreed, how I committed (including what I built), and the outcome, whether I turned out right or wrong. Being wrong and saying so is a strong answer.

??? question "Why write ADRs if you already have design docs?"
    Design docs describe a proposal at a point in time and often go stale. ADRs are short, immutable records of each decision and its consequences, kept with the code, so the reasons survive team changes.

## Exercises

1. In `DecisionMatrix`, a reviewer argues migration effort matters more. Change its weight to 0.35 and rescale. Does the winner change? What does that tell you?
2. Write an ADR for a decision your team made in the last six months.

## Summary

Match the decision process to reversibility: decide two-way doors fast with about 70% of the information, slow down for one-way doors, and turn one-way doors into two-way doors where you can. Name the decider. Use weighted matrices with weights agreed first and a sensitivity check. Record decisions as immutable ADRs. When overruled, be heard, agree a checkpoint, then commit fully.
