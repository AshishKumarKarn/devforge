# High-Level Design Masterclass

System design is the skill of making large decisions with incomplete information and explaining them. This course teaches the building blocks from first principles, then applies them in 24 complete walkthroughs. The aim is that you can *derive* a design, not recite one.

| Chapters | Theme |
|---|---|
| 01, 02 | [Method and estimation](01-system-design-fundamentals/index.md), scalability, availability |
| 03, 04 | Networking, load balancing, rate limiting |
| 05, 06 | Caching, databases |
| 07 to 09 | [Distributed systems](07-distributed-systems/index.md), messaging, distributed transactions |
| 10 to 13 | Microservices, reliability, observability, security |
| 14 | [24 famous system designs](14-famous-system-designs/index.md) |
| 15, 16 | Interview preparation, summary sheets |

```mermaid
flowchart LR
    A["01-02 Method"] --> B["03-04 Traffic"] --> C["05-06 Data"]
    C --> D["07-09 Distribution"]
    D --> E["10-13 Operation"]
    E --> F["14 Case studies"]
    A -. "use from day one" .-> F
    F --> G["15-16 Interview"]
```

## Facts and proposals

The case studies are named after well-known products because interviewers use those names. The architectures are **interview-oriented proposals**, not descriptions of what those companies run. Where a company has documented something publicly, a box marked *Documented fact* says so and links to the source. All traffic numbers are stated assumptions.
