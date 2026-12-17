---
level: Senior
summary: The spectrum from linearizability to eventual consistency, session guarantees, causal consistency and bounded staleness.
objectives:
  - Navigate the consistency model topics
---
# Consistency models

A consistency model is a **contract** between a data store and its clients: which values a read may return, given the writes that have happened. Stronger models are easier to program against and cost more coordination; weaker ones are faster and more available but expose anomalies. This group goes from the strongest guarantee (linearizability) through the per-session guarantees to causal consistency and bounded staleness.

<!-- topic-map -->
