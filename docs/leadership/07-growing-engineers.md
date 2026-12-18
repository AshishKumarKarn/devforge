---
level: Senior
priority: critical
summary: Multiplying the team through mentoring, coaching and sponsorship, delegating stretch work, giving feedback, raising the bar with code review, and building psychological safety.
objectives:
  - Distinguish mentoring, coaching and sponsorship and use each well
  - Delegate stretch work without losing quality
  - Raise engineering standards through feedback and code review
related: [leadership/01-the-staff-engineer-role.md, behavioural/05-failure-and-feedback.md, leadership/08-engineering-excellence-and-operations.md]
refs: [hogan-sponsorship, google-code-review, google-team-effectiveness, ship-show-ask]
---
# Growing engineers

A staff engineer's impact is limited by their hours; the impact of the engineers they grow is not. Growing others is also the best way to stop being a bottleneck.

## Mentoring, coaching and sponsorship

| | What it is | Example |
|---|---|---|
| **Mentoring** | sharing your experience and advice | "When I led a migration, I tracked consumers by name." |
| **Coaching** | asking questions so they find the answer | "What options do you see? What would make you choose one?" |
| **Sponsoring** | using your influence for their opportunities | putting their name forward to lead a project, crediting them in a senior meeting |

Lara Hogan's distinction is useful: mentors **talk to** you, sponsors **talk about** you in rooms you are not in. Sponsorship is the most powerful and the least common, and it has the most effect on careers, particularly for under-represented engineers.

Coach by default, mentor when time is short or the risk is high, and sponsor deliberately: keep a list of engineers you are sponsoring and what opportunity you are looking for for each.

## Delegating stretch work

Delegation is how engineers grow and how you stop being the bottleneck. Match the support to the person's experience with **this kind** of task:

| Level of support | You | They |
|---|---|---|
| Direct | define the approach, review closely | execute and learn the approach |
| Guide | agree goals and checkpoints | propose the approach, decide details |
| Support | available for questions | own it, ask when stuck |
| Delegate | informed of outcomes | own it fully, including the decisions |

Rules: delegate **outcomes, not tasks**; agree checkpoints early on the riskiest parts; let them make **recoverable** mistakes; give credit publicly. Doing it yourself because it is faster is right once, and wrong the third time.

## Giving feedback

- **Specific and timely**: about a concrete behaviour, soon after it happens.
- **Situation, behaviour, impact** (SBI): "In yesterday's design review (situation), you dismissed the data team's latency concern without asking for numbers (behaviour), and they stopped contributing (impact)."
- **Then a question**: "How did you see it?" Feedback is a conversation.
- **Praise as specifically as criticism**, more often, and in public; criticism in private.

## Raising the bar with code review

Google's engineering practices describe the standard: approve a change once it **definitely improves the overall code health**, even if it is not perfect. Reviews should be fast (within one working day), focus on design and correctness before style, and teach.

| Good review habit | Why |
|---|---|
| label comments: blocking, suggestion, nit | authors know what matters |
| automate style with formatters and linters | humans review design, not commas |
| explain the why, link to the principle | the reviewer teaches, not just gates |
| small changes | reviews of 200 lines are better than reviews of 2,000 |
| fast turnaround | slow review is the biggest drag on flow |
| not every change needs blocking review | patterns such as Ship / Show / Ask let trusted, low-risk changes merge without waiting |

## Psychological safety

Google's research on team effectiveness (Project Aristotle) found that **psychological safety**, the belief that you will not be punished for admitting mistakes, asking questions or proposing ideas, was the most important factor in effective teams. Staff engineers set the tone:

- Admit your own mistakes and uncertainty openly.
- Ask "what am I missing?" and thank people who disagree.
- Run blameless post-incident reviews (see [Engineering excellence and operations](08-engineering-excellence-and-operations.md)).
- Notice who does not speak in meetings and invite them in, or ask for written input.

## Engineering scenario

A tech lead reviewed every pull request on the team and was the only person who could change the billing engine. Review waits averaged two days, and their holiday stalled a release. They introduced owners per module with a second reviewer from another module, wrote a 10-page guide to the billing engine with a junior engineer who then led the next billing feature with weekly checkpoints, and moved style checks into CI. Within a quarter, median review time fell to four hours and three engineers could change billing safely.

## Common mistakes

- Giving answers when a question would teach more.
- Mentoring without ever sponsoring.
- Delegating tasks instead of outcomes, or delegating and then taking it back at the first problem.
- Code review as gatekeeping, with slow, unlabelled, style-focused comments.
- Punishing mistakes, so people hide them.

## Interview questions

??? question "How have you grown other engineers?"
    Name a person and their starting point, what you did (coaching, a delegated stretch project with checkpoints, sponsorship for an opportunity), and the outcome for them: promotion, owning a system, leading a project. Show sponsorship, not only advice.

??? question "A strong engineer on your team writes code nobody else can maintain. What do you do?"
    Give specific feedback with examples and impact, agree standards as a team (reviews, docs, design notes), pair them on reviews of others' code, and give them a goal that rewards making others effective.

??? question "How do you make code review effective at scale?"
    Small changes, fast turnaround, automated style checks, labelled comments, clear module owners, and a standard of "improves code health" rather than "perfect". Use lighter paths for low-risk changes.

## Exercises

1. List three engineers you could sponsor. What opportunity would you look for for each?
2. Take your last five review comments. Label each as blocking, suggestion or nit. Which should have been automated?

## Summary

Mentoring gives advice, coaching asks questions, sponsoring uses your influence for others' opportunities; sponsor deliberately. Delegate outcomes with support matched to experience and early checkpoints. Give specific, timely feedback (situation, behaviour, impact). Make code review fast, labelled and focused on code health. Build psychological safety by admitting mistakes and inviting dissent.
