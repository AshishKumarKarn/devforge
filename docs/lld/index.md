---
level: Intermediate
priority: critical
summary: Object-oriented design and machine-coding interviews, from principles and patterns to complete, runnable solutions.
objectives:
  - Know what low-level design interviews assess and how they differ from system design
  - Follow a repeatable method from requirements to working code
related: [hld/index.md, core-java/03-oop/index.md, core-java/17-concurrency/index.md]
---
# Low-Level Design

**High-level design** asks how services, databases and queues fit together. **Low-level design** (LLD), also called object-oriented design or machine coding, asks how to structure the **code inside one service**: classes, interfaces, responsibilities, state and concurrency, so that it is correct today and easy to change tomorrow.

| | High-level design | Low-level design |
|---|---|---|
| Unit | services, stores, queues | classes, interfaces, methods |
| Output | boxes and arrows, capacity numbers | class diagram and **working code** |
| Main risk | scale, availability, consistency | wrong abstractions, rigid code, races |
| Typical prompt | "Design Twitter" | "Design a parking lot", "implement an LRU cache" |

Every problem page here ends in a **complete Java program** that was compiled and run, with its output shown, so you can study and modify a working solution rather than a sketch.

```mermaid
flowchart LR
    F["Foundations: SOLID, modelling, patterns, concurrency"] --> M["Method: 45-minute machine-coding routine"]
    M --> P["Problems: parking lot, LRU cache, rate limiter, elevator, vending machine, Splitwise, ticket booking"]
```

## How interviews assess LLD

- **Requirements**: do you clarify scope and pick a sensible core?
- **Modelling**: are entities, responsibilities and relationships right?
- **Extensibility**: can a new vehicle type, pricing rule or payment method be added without editing everything (open/closed)?
- **Correctness**: does the code run, handle edge cases, and stay correct with concurrent users?
- **Communication**: do you explain trade-offs as you go?

## Topic map

<!-- topic-map -->
