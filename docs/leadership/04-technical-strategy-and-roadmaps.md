---
level: Staff
priority: critical
summary: Writing a technical strategy with diagnosis, guiding policy and actions, turning it into a roadmap, managing technical debt deliberately, and keeping a vision and strategy alive over time.
objectives:
  - Write a technical strategy that makes real choices
  - Turn a strategy into a sequenced roadmap teams can execute
  - Classify and prioritise technical debt as an investment decision
related: [leadership/03-technical-decisions.md, leadership/05-leading-large-projects.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md]
refs: [lethain-strategy, staffeng-tech-quality, fowler-debt-quadrant, fowler-strangler]
---
# Technical strategy and roadmaps

## Vision, strategy and roadmap

| | Answers | Horizon | Example |
|---|---|---|---|
| **Vision** | where do we want to be? | 2 to 3 years | "Any team can launch a new market in a week, without the platform team" |
| **Strategy** | how will we get there, and what will we **not** do? | 1 to 2 years | "Consolidate on one payments path; stop accepting new country-specific integrations" |
| **Roadmap** | what happens in what order? | quarters | "Q1 unified ledger, Q2 migrate EU, Q3 migrate US, Q4 retire legacy" |

Teams often write roadmaps without a strategy, so the roadmap is a wish list. Or they write visions without a strategy, so nothing changes.

## Good strategy makes choices

Richard Rumelt's *Good Strategy Bad Strategy* defines the **kernel** of a strategy, and Will Larson applies it to engineering:

1. **Diagnosis**: what is actually going on? A clear, honest statement of the problem, with evidence.
2. **Guiding policies**: the approach that addresses the diagnosis, including what we will **stop** or **refuse**.
3. **Coherent actions**: concrete steps that carry out the policies and reinforce each other.

Bad strategy is a list of goals ("be reliable, scalable and fast"), fluff, or a refusal to choose. A test: if nobody could disagree with your strategy, it is not making choices.

| Bad | Good |
|---|---|
| "Improve reliability." | **Diagnosis**: 70% of last year's customer-visible incidents started in the shared database cluster that 14 services write to. **Policy**: every service owns its data; no new direct cross-service database access from today; shared tables are migrated by order of incident impact. **Actions**: platform team ships a change-data-capture pipeline in Q1; top three offenders migrate in Q2; a database-access lint blocks new cross-service queries. |

## Writing one

1. **Gather**: talk to teams, read incident reports, look at the data (latency, cost, lead time, incidents by cause). Write the diagnosis from evidence.
2. **Draft** the kernel in two pages or less. Include the choices you are rejecting.
3. **Test** it with the people who will do the work, and with those it will constrain. Expect objections; they improve it.
4. **Get it endorsed** by the people with authority. A strategy nobody senior supports is an essay.
5. **Make it operational**: the roadmap, the standards and the reviews that enforce it.
6. **Review it** every six to twelve months. Strategies are hypotheses.

Larson suggests a practical route: write **design docs** for specific problems first; after five of them, the common patterns become a **strategy**; after several strategies, a **vision** emerges. Strategy written bottom-up from real decisions tends to be grounded.

## From strategy to roadmap

- Sequence by **dependencies, risk and value**: do the work that unblocks others and retires the biggest risks first.
- Deliver value in **every phase**; a roadmap whose value arrives only at the end is fragile.
- Leave **capacity for the unplanned** (operations, incidents, requests); 20 to 30% is common.
- Show the roadmap as **outcomes** ("EU traffic on the new ledger") with milestones, not as a list of tasks.

## Technical debt as an investment decision

Martin Fowler's **technical debt quadrant** separates kinds of debt:

| | Reckless | Prudent |
|---|---|---|
| **Deliberate** | "We don't have time for design." | "We must ship now and will deal with the consequences." |
| **Inadvertent** | "What's layering?" | "Now we know how we should have done it." |

Prudent, deliberate debt is a legitimate tool. The problems are reckless debt and debt nobody tracks. To prioritise debt:

- Describe each item by its **interest**, not its ugliness: incidents caused, lead time added, onboarding time, cost.
- Fix debt **where work is happening** (the code changes often), not where it is merely ugly.
- Bundle debt reduction with **feature work** in the same area, and reserve a steady share of capacity rather than waiting for a "debt quarter".
- Prefer **incremental replacement** (the strangler fig pattern) over big-bang rewrites.

Larson's advice on technical quality follows the same order: fix **hot spots** first, then adopt practices that prevent new debt, then build leverage points (interfaces, data models), and only then large migrations.

## Engineering scenario

An organisation had a three-year "platform vision" deck and a backlog of 140 infrastructure tickets, and nothing changed. A staff engineer replaced both with a two-page strategy: a **diagnosis** from six months of incidents and lead-time data (two shared libraries caused most failed deployments), **policies** (version libraries independently, no new features in the monolith's shared module, every team owns its deploy pipeline) and **actions** for two quarters. Thirty of the 140 tickets were explicitly declined. Within two quarters, the change failure rate had halved, and the strategy was cited in planning as the reason to say no to new shared-module work.

## Common mistakes

- Strategy as a list of goals with no choices or trade-offs.
- Diagnosis from opinions rather than data.
- No executive endorsement, so the strategy is ignored at the first conflict.
- Roadmaps with all value at the end and no slack for the unplanned.
- Treating all technical debt as equal, or as purely aesthetic.
- Big-bang rewrites instead of incremental replacement.

## Interview questions

??? question "How would you set the technical direction for an area you have just joined?"
    Listen first: talk to teams and stakeholders, read incidents and metrics. Write a diagnosis, then a short strategy with guiding policies that make real choices, test it with the people affected, get it endorsed, and turn it into a sequenced roadmap with value in each phase. Review it regularly.

??? question "How do you convince leadership to invest in technical debt?"
    Express debt as business cost: incidents, lead time, delayed features, cloud cost, attrition. Propose a bounded investment with measurable outcomes, prefer incremental work tied to features, and report results. "Reduce failed deployments from 18% to under 8% in two quarters" gets funded; "clean up the code" does not.

??? question "What makes a strategy bad?"
    No diagnosis, goals instead of choices, nothing it refuses to do, no actions, or no endorsement from people with authority.

## Exercises

1. Write a one-page kernel (diagnosis, policies, actions) for the most painful technical problem in your area. Include two things you will refuse to do.
2. List your team's five biggest debt items with their interest in incidents, hours or money. Which one would you fix first, and why?

## Summary

Vision says where, strategy says how and what not, roadmap says in what order. A good strategy has a diagnosis from evidence, guiding policies that make choices, and coherent actions; it is tested with the people affected and endorsed by those with authority. Roadmaps sequence by dependencies, risk and value, deliver in every phase and keep slack. Treat technical debt as an investment: prioritise by interest, fix where work happens, and replace incrementally.
