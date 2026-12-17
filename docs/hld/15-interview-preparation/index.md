---
level: Senior
priority: critical
objectives:
  - Know what Senior, Staff and Architect interviews assess differently
  - Use a scoring rubric on your own practice sessions
  - Avoid the failure patterns that sink strong engineers
related: [hld/15-interview-preparation/questions-and-mocks.md, hld/01-system-design-fundamentals/index.md, quick-revision/hld/framework.md]
refs: [sre-nalsd]
---
# HLD interview strategy

## What is being assessed

A design interview is not a test of whether you know the "right" architecture. It assesses how you **make decisions under ambiguity** and **communicate** them. Expectations rise with the level:

| Signal | Senior | Staff | Principal / Architect |
|---|---|---|---|
| Scope | clarifies and covers the requested system | reframes the problem, finds the real constraint | connects to business strategy and organisation |
| Depth | solid on 2 components | deep on the hardest part, with numbers | knows where depth matters and delegates the rest |
| Trade-offs | names alternatives | quantifies them and chooses with a trigger to revisit | considers cost, team, migration, risk over years |
| Failure | handles obvious failures | correlated failure, recovery, operability | blast radius, organisational failure modes |
| Driving | follows prompts well | leads the conversation | sets the agenda, invites challenge |

## A rubric for practice

Score each dimension 1 to 4 after every mock:

1. **Requirements**: functional cut, measurable non-functional targets, explicit exclusions.
2. **Estimation**: numbers that change a decision.
3. **API and data model**: access patterns written down, keys justified.
4. **Architecture**: every component earns its place.
5. **Deep dive**: at least one area in real depth.
6. **Failure and operations**: what breaks, how you notice, how you recover.
7. **Trade-offs**: alternatives with costs, a decision.
8. **Communication**: structure, diagrams, checking in, time management.

## Failure patterns

| Pattern | What the interviewer concludes | Fix |
|---|---|---|
| Starts drawing in the first minute | does not gather requirements in real work either | spend 5 minutes on scope and numbers |
| Names products without properties | pattern matching, not understanding | say what property you need, then an example |
| Goes deep on the easy part | cannot judge where risk is | ask "what is the hardest part here?" |
| Defends the first design against new facts | rigid | "With that constraint I'd change X because..." |
| Never mentions failure | no production experience | a failure pass for every component |
| Silent thinking | cannot collaborate | think aloud, summarise every 10 minutes |

## Communication techniques

- **Signpost**: "I'll cover requirements, then numbers, API, the design, and then go deep on the feed."
- **Offer choices**: "I can go deeper on storage or on the fan-out. Which is more interesting to you?"
- **Summarise decisions** on the board as a list; they are what the interviewer writes down.
- **Admit uncertainty** precisely: "I don't know Cassandra's exact default here; I'd check, but the design depends only on it being tunable."

## Before the day

- Rehearse 6 to 8 designs aloud with a timer, two of them with a friend.
- Prepare one real project story for "tell me about a system you designed" with numbers, a mistake and what you changed.
- Revise the [summary sheets](../16-quick-revision/index.md) and the [Quick Revision Academy](../../quick-revision/index.md).

## Summary

Show judgement: clarify, quantify, decide, break, and revise. Depth on the hardest part beats breadth on everything.
