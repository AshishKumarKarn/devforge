---
level: Senior
priority: critical
objectives:
  - Recall the key frameworks for staff-level leadership work
  - Answer leadership interview questions with scope, mechanisms and results
related: [leadership/index.md, leadership/09-leadership-interviews.md, behavioural/02-star-method.md]
refs: [staffeng-archetypes, amazon-2016-letter, dora-metrics, sre-postmortem]
---
# Technical leadership in ten minutes

## The role

- Senior → staff: **scope** (several teams), **ambiguity** (find and define the problem), **leverage** (impact through others).
- Archetypes: **tech lead**, **architect**, **solver**, **right hand**.
- Choose work that is high-stakes, neglected, or stuck at 80%. Avoid snacking, preening and pet projects. Make glue work visible.

## Design docs

Context → **goals** → **non-goals** → proposal → **alternatives** (incl. do nothing) → trade-offs and risks → rollout → operations → security → open questions with owners. Agree goals first; pre-circulate; resolve in writing; end the review with a decision.

## Decisions

| Two-way door | One-way door |
|---|---|
| reversible: decide fast, small group, ~70% of the information | hard to reverse: design doc, alternatives, prototype, wide review |

Name **one decider**. Weighted matrix: weights **before** scores, then a sensitivity check. **ADR**: title, status, context, decision, consequences; immutable, superseded by new ones. **Disagree and commit**: be heard once with evidence, agree a checkpoint, then commit fully.

## Strategy

Kernel: **diagnosis** (evidence) → **guiding policies** (real choices, including what you refuse) → **coherent actions**. Endorsed by authority, reviewed every 6–12 months. Debt = investment: prioritise by **interest** (incidents, lead time, cost), fix where work happens, strangler fig over rewrites.

## Large projects

- Brief: outcome, measures, non-goals, **one responsible owner**, demonstrable milestones, risks.
- Risky part first, walking skeleton, real traffic early.
- PERT: `(O + 4M + P) / 6`, sd `(P − O) / 6`; focus on the **critical path**; commit to a range with confidence.
- Weekly status: colour and why, outcomes, asks with owners and dates; go red early.
- Migrations: hardest consumers first, make it cheap, track the long tail **by name**, switch the old system off.

## Influence

Credibility, relationships, clarity. Stakeholder map; **pre-wire** sceptics one-to-one; agree the problem before the solution. Executives: bottom line first, options with a recommendation, business numbers. Say no by showing the trade-off. Escalate **jointly** and early.

## Growing engineers

Mentor (advice), coach (questions), **sponsor** (your influence for their opportunity). Delegate outcomes with checkpoints. Feedback: situation, behaviour, impact. Reviews: fast, small, labelled, "improves code health". Psychological safety: admit mistakes, invite dissent.

## Operations

| DORA metric | Kind |
|---|---|
| change lead time, deployment frequency, failed deployment recovery time | throughput |
| change fail rate, deployment rework rate | instability |

Incidents: commander does not debug; **mitigate first**; updates on a cadence. Postmortems: blameless, contributing factors, owned and dated actions, track completion. Alert on symptoms (SLOs), not causes.

## Interview answers

STAR + **scope up front** + **mechanisms, not effort** + **results with numbers that lasted**. "I" for your actions. Six to eight stories at target scope, plus a 10-minute project deep dive.

## Rapid-fire questions

??? question "Senior versus staff in one sentence?"
    Senior solves defined problems well; staff finds and defines the problems that matter across teams and gets them solved, mostly through others.

??? question "How do you decide quickly without being reckless?"
    Classify by reversibility: two-way doors fast with a checkpoint; one-way doors slowly; turn one-way into two-way with flags, adapters or pilots.

??? question "What makes a strategy good?"
    An evidence-based diagnosis, guiding policies that make choices, coherent actions, and endorsement from people with authority.

??? question "Your project will miss its date."
    Tell stakeholders early with a new range; offer options (cut scope, help on the critical path, move the date) with a recommendation; the owner of the date decides.

??? question "Mentor or sponsor?"
    Both, but sponsorship (using your influence for their opportunities) changes careers most and is rarest.

Full course: [Engineering and Technical Leadership](../../leadership/index.md).
