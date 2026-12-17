---
level: Intermediate
priority: critical
summary: Concept-by-concept deep dives that the rest of the course builds on.
objectives:
  - Find the precise definition, mechanism and trade-offs of every core distributed-systems concept
  - Use these pages as the reference behind the architecture chapters and case studies
related: [hld/01-system-design-fundamentals/index.md, hld/07-distributed-systems/index.md, quick-revision/hld/cap-consistency.md]
refs: [ddia, aws-wa-rel]
---
# Foundations

The chapters that follow (01 to 16) are organised around **architecture decisions**. This section is organised around **concepts**. Each page takes one idea, such as a fault versus a failure, Bitcask, a vector clock or bounded staleness, and explains it completely: why it exists, how it works internally, where it is used, its trade-offs and the questions interviewers ask about it.

Use it in two ways:

- **As a reference**: when a chapter says "use a version vector" or "the follower lags", the precise mechanism is here.
- **As a study path**: the groups below are ordered so that each one builds on the previous ones.

```mermaid
flowchart LR
    R["Reliability"] --> S["Scalability and qualities"] --> G["Data guarantees"] --> B["Building blocks"]
    B --> D["Distributed fundamentals"] --> E["Storage engines"] --> P["Replication"]
    P --> C["Consensus"] --> T["Time and ordering"] --> M["Consistency models"]
```

## Topic map

<!-- topic-map -->

## Adding topics

This section is generated from its folder structure. To add a topic, copy `templates/topic.md` into the right group folder as `NN-topic-name.md`. To add a group, create a folder `NN-group-name/` containing an `index.md`. The sidebar and every topic map on these pages update on the next build; nothing has to be registered in `mkdocs.yml`.
