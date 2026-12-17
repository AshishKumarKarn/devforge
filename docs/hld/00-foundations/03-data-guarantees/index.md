---
level: Intermediate
summary: ACID and BASE, and how databases make committed data durable through failures.
objectives:
  - Navigate the topics on transactional guarantees and durability
---
# Data guarantees

Before data is distributed, it must be correct and durable on one machine. This group covers the guarantees a transaction gives (ACID), the looser model many distributed stores choose instead (BASE), and the machinery that keeps committed data safe through crashes: the write-ahead log.

<!-- topic-map -->
