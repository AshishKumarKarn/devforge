---
level: Senior
priority: critical
summary: What changes from senior to staff and principal, the four common staff archetypes, where staff engineers spend their time, and the traps of the role.
objectives:
  - Describe how scope, ambiguity and impact grow with each level
  - Recognise the four staff archetypes and which one a role needs
  - Choose work that matters and avoid the common traps of the role
related: [leadership/06-influence-and-alignment.md, behavioural/06-leadership-ownership-and-ambiguity.md, behavioural/01-what-interviewers-assess.md]
refs: [staffeng-archetypes, staffeng-work-on-what-matters, staffeng-aligned, being-glue]
---
# The staff engineer role

## What changes with each level

Titles differ between companies, but the expectations grow along the same three axes: **scope** (how much of the organisation your work affects), **ambiguity** (how defined the problem is when it reaches you) and **leverage** (how much of the impact happens through others).

| Level | Typical scope | Problem arrives as | Impact mainly through |
|---|---|---|---|
| Mid-level | features and tasks | a defined task | own code |
| Senior | a service or a significant project | a defined problem | own code and leading a small group on a project |
| **Staff** | several teams, a domain or a critical system | a fuzzy problem, often "something is wrong here" | direction, design, unblocking teams, raising the bar |
| Principal | an organisation or the company's technical direction | an opportunity or risk nobody has named yet | strategy, standards, people who make decisions |

The sharpest change is from senior to staff: **nobody hands you the problem**. You are expected to notice that a problem exists, decide whether it matters, define it well enough that others can work on it, and get it solved, often without writing most of the code.

## Four archetypes

Will Larson's *Staff Engineer* describes four common shapes of the role. Most people lean towards one; most organisations need all four.

| Archetype | Works on | Typical week |
|---|---|---|
| **Tech lead** | the direction and execution of one team or a few related teams | scoping, design reviews, unblocking, partnering with the manager |
| **Architect** | the direction and quality of a critical area across teams | design docs, standards, reviewing designs, long-term technical health |
| **Solver** | the hardest problem the organisation has right now, one after another | deep investigation, prototypes, then hand over |
| **Right hand** | extending an executive's attention across the organisation | cross-cutting initiatives, operating reviews, organisational problems |

In interviews and promotions, the archetype explains **what evidence** you should bring: a tech lead shows delivery across teams; an architect shows decisions that shaped many systems; a solver shows hard problems cracked.

## Where the time goes

A useful self-check is to look at a month of your calendar and code reviews:

| Activity | Why it matters at staff level |
|---|---|
| Writing and reviewing designs | the cheapest point to change a system is before it is built |
| Talking to teams and stakeholders | most problems are discovered in conversations, not tickets |
| Coding on the critical path, prototypes, tooling | keeps judgement grounded and earns credibility |
| Unblocking and reviewing | multiplies other engineers' output |
| Mentoring and sponsoring | grows the next tech leads |
| Incident and operational reviews | the system tells you where the design is wrong |

There is no correct ratio, but **zero coding** usually erodes judgement and credibility, and **only coding** usually means the staff-level work is not happening.

## Choosing what to work on

The most important staff-level skill is choosing problems. Good candidates are:

- **Existential or high-stakes**: a reliability, security or scaling problem that threatens the business.
- **Foster growth**: work that develops the team or other engineers, so the organisation is less dependent on you.
- **Edit, do not create**: a project that is 80% right and needs a nudge, a decision nobody is making, a migration stuck at 70%.
- **Neglected but valuable**: the "glue work" (onboarding, documentation, cross-team coordination) that nobody owns but everybody needs. Do it, but make it visible and agreed with your manager, so it counts.

Avoid **snacking** (easy, visible, low-impact tasks), **preening** (high-visibility work with little real impact), and **chasing ghosts** (work driven by your preferences that the organisation does not need).

## Staying aligned with authority

Staff engineers rarely have formal authority, so their influence depends on being aligned with the people who do. In practice:

- Know your manager's and director's top three priorities, and connect your work to them explicitly.
- Share your plans before you start, not after you finish; surprises cost trust.
- When you disagree with a direction, disagree in private with evidence, then commit or escalate openly. Never undermine a decision in public.

## Engineering scenario

A senior engineer was promoted to staff and kept doing what had made them successful: taking the hardest tickets and finishing them fast. Six months later, their team's delivery was excellent, but two neighbouring teams were blocked on an unclear shared data contract, and a migration was stuck. In the review, the feedback was "senior-level impact at staff level". They moved half their coding time into writing the shared contract design, chairing a weekly integration review and mentoring the engineer who led the migration. The next review cited "unblocked three teams" as the key evidence.

## Common mistakes

- Measuring yourself by your own code output after moving to staff.
- Waiting for a well-defined problem to be assigned.
- Doing glue work invisibly, then being surprised it does not count.
- Becoming the bottleneck by reviewing or deciding everything personally.
- Working on what interests you rather than what the organisation needs.

## Interview questions

??? question "What does a staff engineer do that a senior engineer does not?"
    Finds and defines problems instead of receiving them, works across team boundaries, makes and documents decisions others build on, and multiplies others through design reviews, mentoring and unblocking. Impact is measured at the level of several teams or a critical system. **Follow-up:** "Which archetype are you?" Name one and give evidence that matches it.

??? question "How do you decide what to work on when nobody tells you?"
    Start from the organisation's goals and its biggest risks, talk to teams to find what blocks them, and prefer problems that are high-stakes, neglected, or nearly done but stuck. Check the choice with my manager so it is aligned and visible.

??? question "How much do you code as a staff engineer?"
    Enough to keep judgement and credibility: prototypes, critical-path pieces, tooling, reviews. Not so much that I am on the critical path of delivery or skip the cross-team work that only I can do.

## Exercises

1. Review your last four weeks. Classify each block of time with the activity table above. What would you change?
2. Write down the three biggest technical risks in your area that nobody owns. For one, describe how you would define it so a team could work on it.

## Summary

Staff work differs from senior work in scope, ambiguity and leverage: you find and define problems across teams and solve them mostly through others. The four archetypes (tech lead, architect, solver, right hand) shape what evidence counts. Choose high-stakes, neglected or stuck work, keep some hands-on work for credibility, make glue work visible, and stay aligned with the people who hold authority.
