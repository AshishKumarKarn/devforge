---
level: Senior
priority: critical
summary: How staff and leadership interview rounds work, what signals they look for, how to answer leadership questions with scope and mechanisms, a question bank with strong answer outlines, and red flags to avoid.
objectives:
  - Know the formats and signals of staff-level leadership interviews
  - Answer leadership questions with scope, mechanisms and results
  - Practise with a question bank and avoid common red flags
related: [behavioural/02-star-method.md, behavioural/07-question-bank.md, hld/15-interview-preparation/index.md, leadership/01-the-staff-engineer-role.md]
refs: [staffeng-archetypes, amazon-lp]
---
# Leadership interviews

For staff and principal roles, and for senior roles at many companies, interviews include rounds that assess **leadership**: how you set direction, decide, influence, deliver across teams and grow people. They often decide the level of the offer.

## Formats

| Round | What happens | What is assessed |
|---|---|---|
| **Behavioural / leadership** | "Tell me about a time ..." with deep follow-ups | scope, ownership, influence, judgement, conflict, growth of others |
| **Project deep dive** | you present one or two major projects; they drill in | technical depth, your personal contribution, decision quality, cross-team leadership |
| **System design with leadership lens** | design a system, then "how would you roll it out with four teams?" | trade-offs, phasing, migration, operability, communication |
| **Technical strategy / architecture review** | critique a design or propose a direction | diagnosis, choices, risk, stakeholder thinking |
| **Hiring manager or bar raiser** | mix of the above | level calibration |

## The signals, by level

| Signal | Senior | Staff |
|---|---|---|
| Scope | a project or service | several teams, a domain or critical system |
| Ambiguity | refines a defined problem | finds and defines the problem |
| Influence | leads a team on a project | aligns teams and leaders without authority |
| Decisions | sound trade-offs in their area | decisions that others build on, documented, with long-term consequences considered |
| Others | mentors | grows tech leads, sponsors, raises standards across teams |
| Results | delivers the project | changes outcomes for the organisation (reliability, speed, cost) |

To be levelled at staff, your stories must show staff **scope**. A great senior-scope story is still a senior signal.

## Answering well: scope, mechanisms, results

Use STAR (see the [STAR method](../behavioural/02-star-method.md)), with three additions for leadership:

1. **Scope up front**: "This affected four teams and about 40% of revenue."
2. **Mechanisms, not effort**: what you **set up** that made it work: a design doc, a decision record, a weekly review, a migration tracker, an alert. "I worked very hard" is not a mechanism.
3. **Results with numbers and what lasted**: "Change fail rate from 18% to 7%; the review process is still used by six teams."

And use **"I"** for your actions and **"we"** for the team's. Interviewers must assess you.

## Preparing

- Pick **six to eight stories** at your target scope: a cross-team project, a hard technical decision, a strategy or direction you set, a conflict, a failure, growing someone, an incident, saying no.
- For each, prepare the **numbers**, the **trade-off** you made, the **alternative** you rejected, and **what you would do differently**.
- Prepare a 10-minute **project deep dive** with one diagram: problem, constraints, design, your decisions, results, lessons.
- Practise aloud with follow-ups: "Why not X?", "What did you personally do?", "What would happen at 10 times the scale?", "Who disagreed?"

## Question bank

??? question "Tell me about the most technically complex project you led."
    Scope and why it mattered; the hardest technical problem and the options; your decision and its trade-off; how you organised the teams (brief, milestones, critical path); a setback and how you caught it; measurable results; what you would change.

??? question "Describe a time you set technical direction for multiple teams."
    The diagnosis with evidence, the strategy's choices (including what you said no to), how you built alignment and got endorsement, how it was made operational (roadmap, standards, reviews), and the outcome over months.

??? question "Tell me about a time you were wrong about a technical decision."
    The decision and why it seemed right, the signal that it was wrong, how quickly you said so, how you corrected course, and what changed in how you decide. Owning it plainly is the signal.

??? question "How did you handle a team or leader who strongly disagreed with you?"
    Their concern and why it was reasonable, how you understood it (one-to-one, data), what you changed in your proposal, how the decision was made, and how the relationship continued.

??? question "Tell me about someone you helped grow."
    Starting point, what you did (coaching, delegated stretch work, sponsorship), how you let them own it, and their outcome.

??? question "Describe a time you had to deliver bad news to leadership."
    What, when, how (bottom line first, options and recommendation), and what happened. Early and clear is the signal.

??? question "What is a technical bet you made that paid off over years?"
    The bet, the evidence at the time, the cost and risk, how you made it reversible or limited the downside, and the long-term payoff.

??? question "How do you balance feature work and technical debt?"
    Express debt as business interest, fix it where work happens, reserve steady capacity, tie it to features, and measure the effect. Give an example with numbers.

??? question "How would you roll out this design across four teams? (after a system design)"
    Phase it: walking skeleton, risky part first, shadow traffic, market-by-market rollout behind flags, dual writes for data, a migration tracker, owners per workstream, weekly status, and a plan to switch off the old path.

??? question "Why staff, and what kind of staff engineer are you?"
    Name an archetype, show evidence from your work at that scope, and connect it to what the role needs.

## Red flags interviewers note

- Stories at a smaller scope than the level.
- "We" throughout, so your contribution is invisible.
- No trade-offs or alternatives: decisions that sound obvious.
- Blaming others, or no failures at all.
- Effort without mechanisms or results.
- Rambling: no structure, no numbers, no ending.

## Exercises

1. Write the scope sentence and three mechanisms for each of your six best stories.
2. Record a 10-minute project deep dive and listen to it. Where did you say "we" when you meant "I"?

## Summary

Leadership rounds assess scope, ambiguity, influence, decisions, growth of others and results, calibrated by level. Prepare six to eight stories at your target scope, each with numbers, trade-offs, rejected alternatives and lessons, plus a project deep dive. Answer with STAR plus scope up front, mechanisms instead of effort, and results that lasted. Avoid small-scope stories, invisible personal contribution and blame.
