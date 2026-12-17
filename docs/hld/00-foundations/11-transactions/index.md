---
level: Senior
summary: Race conditions between concurrent transactions, the isolation levels that prevent them, and how serializability is implemented.
objectives:
  - Navigate the transaction topics
---
# Transactions and isolation

[ACID and BASE](../03-data-guarantees/01-acid-and-base.md) introduced the four guarantees. This group goes deep on the hardest one, **isolation**: what can go wrong when transactions run concurrently, which guarantees each isolation level really gives (the names are misleading), and the three ways databases implement full serializability. The structure follows chapter 7 of *Designing Data-Intensive Applications*.

<!-- topic-map -->
