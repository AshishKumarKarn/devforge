---
level: Senior
priority: critical
summary: When to write a design doc, a structure that works, how to write alternatives and trade-offs, how to run reviews and RFC processes, and how to review other people's designs.
objectives:
  - Decide when a design doc is worth writing and how long it should be
  - Write a design doc with clear goals, non-goals, alternatives and trade-offs
  - Run a review that produces a decision, and review others' designs constructively
related: [leadership/03-technical-decisions.md, hld/01-system-design-fundamentals/index.md, leadership/06-influence-and-alignment.md]
refs: [design-docs-google, k8s-keps, staffeng-tech-quality]
---
# Design docs and RFCs

A design doc is the cheapest place to find a mistake: changing a paragraph costs minutes, changing a deployed system costs months. It is also how a staff engineer **scales**: one well-written document aligns more people than a hundred conversations, and it outlives the meetings.

## When to write one

| Write one when | Skip it when |
|---|---|
| the change affects several teams or a shared interface | the change is local and easy to reverse |
| the decision is expensive to reverse (data model, public API, storage, protocol) | the solution is obvious and agreed |
| there are real alternatives with different trade-offs | it is a spike to learn; write up the findings afterwards |
| the work takes more than a few engineer-weeks | it would only restate a ticket |
| you need agreement from people who are not in the room | |

Length should match the risk: a **one-page** proposal for a modest change, **5 to 10 pages** for a significant system, and appendices for data and details. A long doc nobody reads aligns nobody.

## A structure that works

| Section | What it answers | Tips |
|---|---|---|
| **Context** | what exists today and why it matters now | facts and numbers, not adjectives |
| **Goals** | what success looks like, measurably | "p99 checkout latency below 300 ms" beats "faster" |
| **Non-goals** | what this deliberately does not solve | the section that prevents most arguments |
| **Proposal** | the design: components, data, APIs, flows | a diagram, then the details |
| **Alternatives considered** | at least two real options and why they lost | include "do nothing" and its cost |
| **Trade-offs and risks** | what we give up, what could go wrong, mitigations | be honest; reviewers trust docs that admit costs |
| **Rollout and migration** | phases, flags, backfill, rollback | how we get from today to the design safely |
| **Operations** | monitoring, SLOs, on-call impact, cost | who gets paged, and for what |
| **Security and privacy** | data handled, threats, access | involve security early for sensitive data |
| **Open questions** | what is not decided yet | each with an owner and a date |

```mermaid
flowchart LR
    P["problem and goals"] --> A["alternatives"]
    A --> T["trade-offs"]
    T --> D["proposal"]
    D --> R["rollout and operations"]
    R --> O["open questions with owners"]
```

Write the **context, goals and non-goals first** and get them agreed before writing the solution. Most failed designs solved a problem the stakeholders did not have.

## Writing alternatives honestly

Weak docs list straw-man alternatives that were never serious. Strong docs:

- present each alternative at its **best**, as its advocate would;
- compare all of them on the **same criteria** (often a table: latency, cost, operational load, migration effort, team familiarity, reversibility);
- state the **deciding factor** in one sentence: "We chose B because it removes the cross-region write path; A is cheaper but keeps the failure mode that caused two incidents."

## Running the review

1. **Pre-circulate** to the people who must agree, and to one sceptic. Ask for written comments within a deadline (often 3 to 5 working days).
2. Resolve most comments **in writing**. Use the meeting only for the few that need discussion.
3. In the meeting, state what decision is needed. End with: decided, decided with changes, or not decided with the next step and owner.
4. Record the decision in the doc (and as an [ADR](03-technical-decisions.md#architecture-decision-records) if your organisation keeps them). Update the doc when the design changes during implementation, or mark it as superseded.

Larger organisations formalise this as an **RFC process** (Request for Comments): a template, a public review period, named approvers and a status (draft, in review, accepted, rejected, superseded). Kubernetes Enhancement Proposals (KEPs) are a public example. The process should be **light for reversible changes** and stricter for one-way doors.

## Reviewing other people's designs

| Do | Avoid |
|---|---|
| start with the goals: does the design meet them? | rewriting the design in your preferred style |
| ask questions before stating conclusions ("What happens when the queue is full?") | "Why didn't you just use X?" |
| label comments: **blocking**, **suggestion**, **nit** | leaving 60 unlabelled comments |
| focus on irreversible and cross-team parts | polishing details that are cheap to change later |
| say what is good | silence on strengths |
| offer to pair on a hard section | approving without reading |

The best design reviewers make the author's design better, not more like their own.

## Engineering scenario

Two teams spent a quarter building incompatible event formats for the same order lifecycle. A staff engineer wrote a four-page doc: context (two formats, three consumers already translating), goals (one schema, versioned, owned by the orders team), **non-goals** (no change to the payment events this quarter), three alternatives with a comparison table, and a rollout plan with dual publishing for six weeks. Comments were resolved in writing within a week; a 30-minute meeting settled the versioning rule. The non-goals section alone ended a debate that had run for a month.

## Common mistakes

- Writing the solution before the problem and goals are agreed.
- Straw-man alternatives, or none.
- No non-goals, so the scope keeps growing.
- A review meeting with no decision at the end.
- Docs that are never updated, so the codebase and the doc disagree.
- Heavyweight process for small, reversible changes.

## Interview questions

??? question "Walk me through a design doc you wrote. What would you do differently?"
    Context and goals with numbers, alternatives and the deciding trade-off, how review went, what changed because of feedback, and how it held up in production. A good "differently" is specific: "I would have agreed the non-goals with the data team before writing the proposal."

??? question "How do you get a design approved when several teams disagree?"
    Agree the problem and goals first, pre-wire the key people one-to-one, compare alternatives on shared criteria, resolve most issues in writing, and make the decision-maker explicit. If no agreement, escalate with a clear summary of options rather than let it stall.

??? question "How do you review a design from a more junior engineer?"
    Check it meets its goals, ask questions instead of prescribing, label comments by severity, focus on the irreversible parts, and pair on the hardest section. The aim is a better design and a better designer.

## Exercises

1. Take a recent change you made and write its one-page version: context, goals, non-goals, proposal, two alternatives, rollout.
2. Find a design doc in your organisation and review it with labelled comments. How many were blocking?

## Summary

Write a design doc when a change is cross-team, expensive to reverse or has real alternatives; match its length to the risk. Agree context, goals and non-goals first, compare honest alternatives on shared criteria, and cover rollout, operations and security. Pre-circulate, resolve comments in writing, end reviews with a decision, and keep the doc current. Review others' designs against their goals, with questions and labelled comments.
