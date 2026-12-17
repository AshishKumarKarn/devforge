---
level: Intermediate
priority: critical
summary: Answering questions about failures, mistakes, missed deadlines and difficult feedback, choosing a real failure, owning it without self-destruction, and showing what changed afterwards.
objectives:
  - Choose a failure story that is real, significant and yours
  - Show ownership, recovery and lasting learning
  - Talk about receiving and giving difficult feedback
related: [behavioural/02-star-method.md, behavioural/03-building-a-story-bank.md, hld/12-observability/slo-incidents.md]
---
# Failure and feedback

## Why interviewers ask

Everyone who has shipped real software has failed. The question tests **self-awareness**, **ownership** and **learning**: do you see your own part, did you fix the damage, and did your behaviour change?

## Choosing the failure

| Good choice | Poor choice |
|---|---|
| a real mistake with real consequences that you contributed to | a humble-brag ("I cared too much") |
| something from which you clearly learned | a catastrophic ethical or legal lapse |
| moderately recent, so the learning is visible in later work | something from university, ten years ago |
| your own decision or omission | a failure caused entirely by someone else |

## Structure: STAR with an emphasis on afterwards

1. **What happened**, briefly and honestly, including your part.
2. **Immediate response**: how you limited the damage and communicated.
3. **Root cause**, including your own decision or blind spot.
4. **What you changed**: in your behaviour and in the system (process, tooling, tests) so it does not recur.
5. **Evidence of learning**: a later situation where you acted differently.

> **Example sketch.** I estimated a data migration at two weeks without profiling the largest customers' data, and committed that date to sales. Three days before the deadline it was clear the backfill would take a week longer. I told my manager and the sales lead that day with a revised plan, split the migration so 90% of customers moved on time, and ran the rest with throttling. The root cause was that I estimated from averages and did not validate the riskiest assumption first. Since then I start large estimates with a short spike on the worst case and give ranges instead of single dates; on the next migration that spike found a 40x outlier before we committed.

## Missed deadlines and incidents

- Show **early communication** of the risk, not a surprise on the deadline.
- For incidents: your role in detection, mitigation, communication, and the blameless postmortem and follow-up actions. If you caused it, say so plainly.

## Feedback

**Receiving**: describe specific feedback that was hard to hear, how you responded (asked for examples, did not argue), what you changed and how you checked that it worked.

**Giving**: show that you give it promptly, privately, specifically (behaviour and impact, not personality), and follow up. Example themes: a peer whose reviews were blocking the team, a teammate who missed commitments, feedback to your manager.

## Common mistakes

- Choosing a failure that was really someone else's.
- Spending the whole answer on the failure and none on the learning.
- Excessive self-criticism; owning a mistake is not the same as dwelling on it.
- A learning that is generic ("communication is important") rather than a concrete behaviour change.

## Interview questions

??? question "Tell me about your biggest professional mistake."
    A real mistake with real impact where you were a contributing cause; how you contained it and communicated; the root cause including your blind spot; what you changed; and a later situation where the change paid off. **Follow-up:** "How do you make sure it doesn't happen to others?" The system change: a checklist, a test, an alert or a review step you introduced.

??? question "Tell me about difficult feedback you received."
    The specific feedback, your first reaction honestly, how you sought to understand it, what you changed and how you measured the improvement.

## Summary

Pick a real, significant failure you contributed to; own it briefly and clearly; show damage control and communication; name the root cause including your part; and prove learning with a concrete behaviour or system change that later paid off. Treat feedback stories the same way.
