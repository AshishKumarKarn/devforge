---
level: Senior
summary: Operability, simplicity and evolvability, and concrete techniques for making systems extendable.
objectives:
  - Explain the three parts of maintainability
  - Apply techniques that keep systems extendable and evolvable over years
  - Recognise accidental complexity and how to remove it
related: [hld/10-microservices/index.md, hld/10-microservices/communication-deployment.md, core-java/03-oop/abstraction-composition.md]
refs: [ddia, bc, monofirst]
---
# Maintainability, extensibility and evolvability

## Why it matters

Most of the cost of software comes after the first release: fixing bugs, operating, adapting to new requirements, paying down mistakes. A system that is fast and reliable today but that nobody dares to change will fail more slowly, but just as surely. *Designing Data-Intensive Applications* splits maintainability into three properties:

| Property | Question | Signs it is missing |
|---|---|---|
| **Operability** | Can the operations team keep it running smoothly? | manual procedures, poor visibility, surprises on deploy |
| **Simplicity** | Can new engineers understand it? | "only Asha knows how that works"; changes break unrelated things |
| **Evolvability** (extensibility, plasticity) | Can we adapt it to new requirements cheaply? | every feature touches ten modules; schema changes need downtime |

## Operability

- **Visibility**: metrics, logs and traces that answer "what is it doing and why".
- **Automation with predictable behaviour**: deployments, scaling and failover without manual steps, but with a way to intervene.
- **Good defaults** and self-healing, with the option to override.
- **No single machine is special**: any node can be replaced; maintenance does not need downtime.
- **Documentation and runbooks** for what cannot be automated.

## Simplicity: remove accidental complexity

Some complexity is **essential**: it comes from the problem (tax rules are complicated). Much is **accidental**: it comes from the implementation (tangled dependencies, inconsistent naming, special cases, leaky abstractions). The main tool against accidental complexity is **abstraction**: a clean interface hiding details. SQL hides storage layout; a queue hides the consumer's speed; a well-named service hides its database.

## Evolvability: how to make systems extendable

| Technique | What it buys | Example |
|---|---|---|
| **Clear module and service boundaries** along business capabilities | changes stay local | bounded contexts; a modular monolith |
| **Stable contracts, flexible implementations** | replace internals without breaking callers | interfaces, versioned APIs, events as public schemas |
| **Backward and forward compatible data** | old and new code run side by side during rollout | add optional fields only; tolerant readers; schema registry |
| **Expand and contract migrations** | schema changes without downtime | add column → dual write → backfill → switch reads → drop |
| **Extension points instead of modification** (open/closed) | add behaviour without editing core code | strategy objects, plugins, event subscribers |
| **Configuration and feature flags** | change behaviour without redeploying | gradual rollout, kill switches |
| **Data-driven design** | add cases by adding data, not code | rules tables, routing configuration |
| **Automated tests at the boundaries** | refactor with confidence | contract tests, characterisation tests |
| **Small, reversible steps** | lower risk per change | continuous delivery, canaries |
| **Records of decisions** | future maintainers know *why* | architecture decision records (ADRs) |

**Evolvability is not "add every extension point up front".** Speculative generality is its own accidental complexity. Make the *likely* changes cheap (you learn which from history), keep the rest simple, and rely on good tests and small steps to handle the unexpected.

!!! example "This site is built this way"
    The Foundations section you are reading is generated from its folders: a new topic is one Markdown file, the sidebar and topic maps update themselves, and references come from a central registry. Adding content does not require touching configuration. That is data-driven design applied to documentation.

## Measuring maintainability

- **Lead time for changes** and **deployment frequency** (from the DORA research): how quickly a change reaches production.
- **Change failure rate** and **time to restore**: how safe changes are.
- How many modules or services a typical feature touches.
- Time for a new engineer to make their first production change.

## Engineering scenario

A billing system had a 4,000-line `calculateInvoice` method with flags for every country. Each new country took six weeks and broke two others. The team extracted a `TaxPolicy` interface with one implementation per country, wrote characterisation tests from 18 months of production invoices, and moved country rates into a versioned table. The next country took four days, and none broke. The code did not get shorter; it got *separated along the axis of change*.

## Common mistakes

- Equating maintainability with "clean code" only; operability and evolvability matter as much.
- Building plugin frameworks for changes that never come.
- Breaking changes in shared schemas and events without a migration path.
- No decision records, so future teams repeat old debates or undo deliberate trade-offs.

## Interview questions

??? question "How do you design a system to be evolvable?"
    Separate along the axes of likely change, keep contracts stable and compatible in both directions, migrate data with expand and contract, ship in small reversible steps behind flags, and protect it with tests at the boundaries. **Follow-up:** "How do you know the axes of change?" From history: which parts changed most in the last two years, and what the product roadmap says.

??? question "What is the difference between essential and accidental complexity?"
    Essential comes from the problem domain and cannot be removed, only organised. Accidental comes from the solution: poor abstractions, inconsistencies, unnecessary components. Good design minimises accidental complexity.

??? question "How do you change an event schema used by five teams?"
    Add new optional fields only; never change meaning or remove fields without a deprecation period. Check compatibility in a schema registry during the build. If a breaking change is unavoidable, publish a new versioned event type alongside the old one and retire the old one once consumers have moved.

## Exercises

1. Which part of your system changes most often? Is it isolated behind an interface?
2. Write an ADR for a decision your team made last month: context, options, decision, consequences.

## Summary

Maintainability = operability + simplicity + evolvability. Remove accidental complexity through good abstractions, keep contracts compatible, change in small reversible steps, and make the likely changes cheap without speculating about every possible one.
