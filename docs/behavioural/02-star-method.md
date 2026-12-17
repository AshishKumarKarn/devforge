---
level: Intermediate
priority: critical
summary: Structuring answers with STAR plus reflection, how much time to spend on each part, a weak answer rewritten into a strong one, and handling follow-up questions.
objectives:
  - Structure any behavioural answer in two to three minutes
  - Put most of the time into actions and decisions
  - Handle follow-up probing confidently
related: [behavioural/03-building-a-story-bank.md, behavioural/01-what-interviewers-assess.md]
refs: [amazon-star]
---
# The STAR method

## STAR plus reflection

| Part | Content | Share of time |
|---|---|---|
| **S**ituation | context in two or three sentences: team, system, stakes | 10 to 15% |
| **T**ask | your responsibility or goal; what made it hard | 10% |
| **A**ction | what **you** did, step by step, with the reasoning and trade-offs | 50 to 60% |
| **R**esult | outcome with numbers; what happened next | 10 to 15% |
| **+ Reflection** | what you learned or would do differently | 5 to 10% |

Aim for **two to three minutes**, then stop and let the interviewer ask follow-ups. They will steer you to what they need.

```mermaid
flowchart LR
    S["Situation: short"] --> T["Task: your goal and the difficulty"]
    T --> A["Action: most of the time, decisions and why"]
    A --> R["Result: measurable"]
    R --> L["Reflection: learning"]
```

## A weak answer rewritten

**Question:** "Tell me about a time you improved the reliability of a system."

**Weak:**

> We had a lot of outages in our payment service, so we worked on making it more reliable. We added monitoring and fixed a lot of bugs, and things got much better. The team was really happy with the result.

Problems: "we" throughout, no specifics, no decisions, no numbers, no learning.

**Strong:**

> **Situation.** I was a senior engineer on the payments team. Our checkout API had six incidents in one quarter, each costing roughly an hour of failed payments.
>
> **Task.** My manager asked me to lead the reliability work, with the goal of halving incidents next quarter without stopping feature work.
>
> **Action.** First I read all six postmortems and grouped the causes: four came from retries to a slow fraud-check dependency that exhausted our thread pool. I proposed three changes and wrote a short design doc comparing a bulkhead, a circuit breaker and moving the fraud check to an asynchronous path. I chose a bulkhead plus circuit breaker because the asynchronous change needed product sign-off on the user experience, which would have taken a quarter. I implemented the bulkhead myself, paired with a junior engineer on the circuit breaker so the knowledge spread, and added per-dependency latency dashboards and an SLO-based alert to replace twenty noisy alerts. I also ran a game day where we injected latency into the fraud service to prove the fix.
>
> **Result.** The next quarter had one incident, which the circuit breaker limited to four minutes. Pages to on-call fell by about 70%, and the game-day format was adopted by two other teams.
>
> **Reflection.** I would involve product earlier: the asynchronous fraud check was the better long-term fix, and we only started it two quarters later.

Notice: a clear "I", the analysis before acting, options with a reason for the choice, collaboration and mentoring, numbers, and an honest reflection.

## Handling follow-ups

Expect questions such as:

- "What was the hardest part?"
- "What did others disagree with, and how did you handle it?"
- "What would you do differently?"
- "How did you measure that?"
- "What exactly did you do versus the team?"

Prepare each story to three levels of depth. If you do not remember a detail, say so rather than inventing it. If asked for a different example, have a second story ready for the same theme.

## Common mistakes

- Two minutes of situation, thirty seconds of action.
- Ending at the result with no reflection.
- Memorised scripts that sound recited; know the points, not the words.
- Answering a different, easier question than the one asked.

## Summary

Use STAR plus reflection: brief situation and task, most of the time on your actions and reasoning, measurable results, then learning. Keep to two or three minutes, make "I" explicit, and prepare each story deeply enough to survive follow-ups.
