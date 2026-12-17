---
level: Intermediate
objectives:
  - Run a 45-minute design interview with a fixed structure
  - Have opening sentences ready for any prompt
related: [hld/01-system-design-fundamentals/index.md, hld/15-interview-preparation/index.md]
refs: [sre-nalsd]
---
# Interview framework in six minutes

## The plan

```mermaid
flowchart LR
    A["Scope 5'"] --> B["Numbers 4'"] --> C["API + data 7'"] --> D["Design 10'"] --> E["Deep dive 13'"] --> F["Failures + wrap-up 6'"]
```

| Step | Say | Write on the board |
|---|---|---|
| Scope | "I suggest these 3 features; I leave out X and Y." | feature list, exclusions |
| Quality | "Which matters more here: availability or consistency? What latency?" | targets with numbers |
| Numbers | "Assuming N users and R:W of 100:1 ..." | QPS, storage, bandwidth, **so what** |
| API | "Three endpoints carry the core flow." | signatures, idempotency |
| Data | "The main access pattern is ..., so the key is ..." | tables with keys |
| Design | "The simplest version first." | boxes and arrows |
| Deep dive | "The hardest part is ... Let me go deep there." | alternatives table |
| Failures | "Let me break it." | failure → detection → reaction |
| Wrap-up | "The weakest point is ...; next I would ..." | decisions list |

## Opening sentences

- "Before designing, I'd like to agree on scope and the numbers that will drive the design."
- "Let me state my assumptions; please correct anything that doesn't match what you have in mind."
- "I'll start with a simple design that meets the requirements and then evolve it where the numbers force me to."

## Checklist of things people forget

- [ ] Read/write ratio and peak factor
- [ ] Idempotency for every write that can be retried
- [ ] The partition key and the hot-key case
- [ ] What happens when the cache is empty
- [ ] Security: authentication, authorisation per object, rate limits
- [ ] Monitoring: one SLI for the main journey
- [ ] A trade-off you consciously accepted

## Rapid-fire questions

??? question "The interviewer stays silent. What do you do?"
    Keep driving: summarise, state the next step, and ask a choice question ("storage or fan-out next?").

??? question "You realise halfway that an earlier decision is wrong. What now?"
    Say so and change it, with the reason. Revising on evidence is a strong signal.
