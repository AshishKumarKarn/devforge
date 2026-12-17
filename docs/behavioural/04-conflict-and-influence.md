---
level: Senior
priority: critical
summary: Answering conflict, disagreement and influence questions, disagreeing on substance not people, disagree-and-commit, influencing without authority, and pushing back on managers and stakeholders.
objectives:
  - Tell conflict stories that show empathy, data and resolution
  - Demonstrate influence without authority across teams
  - Show how you disagree with and commit to decisions you did not choose
related: [behavioural/02-star-method.md, behavioural/06-leadership-ownership-and-ambiguity.md]
refs: [amazon-lp]
---
# Conflict and influence

## What good looks like

Interviewers want evidence that you:

- separate **the problem from the person**, and assume good intent;
- **understand the other side** before arguing for yours;
- use **data, prototypes and principles** rather than authority or volume;
- reach a decision and **commit**, even when it is not yours;
- keep the relationship working afterwards.

## A resolution pattern worth showing

```mermaid
flowchart LR
    U["understand: what do they need, what are they worried about?"] --> C["common goal: what do we both want?"]
    C --> O["options: including theirs, with trade-offs"]
    O --> E["evidence: data, prototype, small experiment"]
    E --> D["decide: by agreement, or escalate together with a clear framing"]
    D --> K["commit and follow up"]
```

## Example: technical disagreement (sketch)

> **Situation.** Another team wanted every service to call their new customer-profile service synchronously on each request. I led the checkout team, where that call would sit on our critical path.
>
> **Action.** Instead of objecting in the design review, I met their lead to understand the goal: they wanted one source of truth and to retire three copies of the data. I agreed with the goal and shared our latency budget and the effect of an extra dependency on our availability target. I proposed consuming their change events into a local read model for checkout, while other teams used the API. I built a small prototype that showed the lag was under two seconds, which was acceptable for checkout. We took both options to the architecture forum with a joint write-up.
>
> **Result.** The forum adopted the event-driven option for latency-critical consumers and the API for others. Their migration finished a month early because we contributed the event schema.
>
> **Reflection.** Starting with their goal rather than my objection changed the conversation from a fight to joint problem-solving.

## Disagree and commit

Sometimes the decision goes against you. A strong answer shows that you:

1. made your case clearly, with evidence, once;
2. accepted the decision when it was made by the person accountable for it;
3. committed fully (no "I told you so", no quiet sabotage);
4. set up a way to learn: a metric, a checkpoint, a revisit date.

## Influence without authority

Typical tools to mention, with specifics:

- writing a short design document or one-page proposal that frames the problem and options;
- finding allies who share the pain, and the decision makers' real concerns;
- a prototype or a measured experiment instead of an argument;
- making it easy to say yes: offering to do the first part, providing migration tooling;
- sharing credit.

## Pushing back on a manager or product owner

Show that you raise concerns early, quantify the risk ("shipping without load tests risks a repeat of the March outage, which cost X"), offer alternatives (reduced scope, a phased launch) and respect the final call when it is theirs.

## Common mistakes

- Stories where you were simply right and others were wrong.
- Conflicts resolved by your manager deciding for you, with no action of your own.
- Interpersonal drama instead of a disagreement on substance.
- Never having disagreed with anyone (it reads as low influence or low honesty).

## Interview questions

??? question "Tell me about a time you disagreed with your manager."
    Pick a real disagreement on substance (scope, timeline, technical approach), show how you understood their constraints, made your case with evidence and alternatives, and what happened, including committing if the decision went the other way. **Follow-up:** "Would you do anything differently?" A genuine improvement, such as raising it earlier or involving the people affected.

??? question "How do you convince another team to change their design?"
    Understand their goals, find the shared objective, present options with trade-offs and data or a prototype, make adoption easy, and escalate jointly with a neutral framing only if you cannot agree.

## Summary

Show conflict resolved through understanding, shared goals, options and evidence, followed by commitment and a working relationship. Influence without authority with written proposals, prototypes, allies and making it easy to say yes; disagree openly, once, with data, then commit.
