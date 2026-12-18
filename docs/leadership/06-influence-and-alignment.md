---
level: Senior
priority: critical
summary: Influencing without authority, mapping stakeholders, building alignment before meetings, communicating with executives, saying no, and handling conflict between teams.
objectives:
  - Map stakeholders and build alignment before decisions are made
  - Communicate effectively with executives and non-engineers
  - Say no and resolve cross-team conflict while keeping relationships
related: [behavioural/04-conflict-and-influence.md, leadership/03-technical-decisions.md, leadership/01-the-staff-engineer-role.md]
refs: [staffeng-aligned, amazon-2016-letter, being-glue]
---
# Influence and alignment

Staff engineers rarely manage the people who must change. Influence comes from **credibility** (you are usually right and admit it when you are not), **relationships** (people trust your intent), and **clarity** (your proposals are easy to understand and act on).

## Sources of influence

| Source | Built by |
|---|---|
| Expertise | deep knowledge, good past decisions, honest "I don't know" |
| Track record | delivering what you said, finishing things |
| Relationships | helping others before you need help, regular one-to-ones across teams |
| Clarity | short docs, clear asks, good diagrams |
| Alignment with authority | connecting your proposals to leadership's goals |
| Generosity | giving credit, sponsoring others' ideas |

## Map the stakeholders

For any significant change, list who is affected and where they stand:

| Stakeholder | Interest | Influence | Current position | What they need |
|---|---|---|---|---|
| Payments lead | stability of checkout | high | sceptical | rollback plan, no change in Q4 freeze |
| Data platform | CDC pipeline load | medium | neutral | capacity estimate, a date |
| Director | regulation deadline | high | supportive | risks in one paragraph |
| Support team | fewer reconciliation tickets | low | supportive | early access to new reports |

High-influence sceptics deserve a **one-to-one conversation before any group meeting**. Most decisions are made in the conversations before the meeting; the meeting confirms them.

## Building alignment

1. **Agree the problem first**: people resist solutions to problems they do not believe they have. Share data.
2. **Pre-wire**: walk key people through the proposal one-to-one; ask "what would make this work for you?" and change the proposal.
3. **Use their language**: product cares about outcomes and dates, finance about cost, security about risk, engineers about mechanisms.
4. **Make it easy to say yes**: a pilot, a reversible first step, an explicit checkpoint.
5. **Give credit generously**: a proposal that several people helped shape has several advocates.

## Communicating with executives

- **Bottom line first**: decision or ask, then why, then details. "We recommend delaying the EU launch by three weeks to avoid a data-loss risk. Here is why."
- **One page** or five slides at most; appendices for detail.
- **Options with trade-offs and a recommendation**, not a problem dumped upwards.
- Numbers in business terms: revenue, cost, risk, customer impact, time.
- Be precise about **uncertainty** ("70% confident in the March date").

## Saying no

Saying no protects the work that matters. Ways that keep relationships:

- **"Not now"**: "Yes, after the migration in Q3. Here is what it would displace if we did it now."
- **Trade-offs made visible**: "We can do this if we drop X. Which matters more to you?" Let the owner of priorities choose.
- **Redirect**: point to a better owner, a self-service path, or a smaller version that solves most of the need.
- **Explain the principle** behind the no, so the next request does not need a meeting.

## Conflict between teams

Cross-team conflict is usually about **incentives and ownership**, not personalities. Steps:

1. Understand each team's goals and constraints, one-to-one.
2. Restate the conflict as a **shared problem** with a shared goal.
3. Generate options together; look for ones that change ownership or interfaces rather than splitting the difference.
4. If no agreement, **escalate together**: a joint, neutral summary of options to the common manager. Escalation is a tool, not a failure, when done jointly and early.

## Glue work and visibility

Tanya Reilly's *Being Glue* describes the coordination, onboarding, documentation and unblocking work that makes teams succeed but often goes unrecognised, especially for engineers whose promotion is judged on code. At staff level glue work is the job, but it must be **chosen deliberately, agreed with your manager, and made visible**: write down the problems you unblocked and their effect.

## Engineering scenario

A staff engineer wanted all teams to adopt a shared API gateway. The first proposal, presented at an architecture forum, was rejected in 20 minutes: three teams saw only migration cost. For the second attempt they spent two weeks in one-to-ones, learned that the strongest opponent's team was paged weekly for rate-limiting problems the gateway would solve, and rewrote the proposal around those incidents with that team as the pilot. The pilot team presented the results at the next forum. Adoption was agreed with one question asked.

## Common mistakes

- Presenting a solution before the problem is agreed.
- Using the first group meeting to discover objections.
- Arguing with mechanisms to executives who need outcomes, or the reverse.
- Saying yes to everything, then delivering nothing well.
- Escalating alone and late, so it looks like a complaint.

## Interview questions

??? question "Tell me about a time you influenced a decision without authority."
    The situation and why it mattered, who needed persuading and their concerns, what you did (data, one-to-ones, pilot, changing the proposal), and the result. Show that you listened and changed the proposal, not only that you persuaded.

??? question "How do you handle a senior stakeholder who disagrees with your technical recommendation?"
    Understand their concern in a one-to-one, share data in their terms, offer options with trade-offs, and look for a reversible step. If we still disagree, the decision owner decides and I commit, or we escalate jointly with a neutral summary.

??? question "How do you say no to a product manager's urgent request?"
    Understand the underlying need, make the trade-off visible ("this displaces X"), offer alternatives such as a smaller version or a later date, and let the person who owns priorities choose.

## Exercises

1. Build a stakeholder table for a change you want to make. Who needs a one-to-one before any meeting?
2. Rewrite your last technical update for a director: bottom line first, one paragraph, options and a recommendation.

## Summary

Influence comes from credibility, relationships and clarity. Map stakeholders, agree the problem before the solution, pre-wire high-influence sceptics one-to-one, and speak each audience's language. With executives, lead with the bottom line and give options with a recommendation. Say no by making trade-offs visible. Resolve cross-team conflict as a shared problem and escalate jointly when needed. Make glue work deliberate and visible.
