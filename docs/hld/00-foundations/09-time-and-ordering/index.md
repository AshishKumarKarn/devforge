---
level: Senior
summary: Physical time and its standards, clock synchronisation with NTP and PTP, logical clocks and the ordering of events.
objectives:
  - Navigate the topics on time and ordering
---
# Time and ordering

Distributed systems constantly ask "what happened first?": which write is newer, whether a lease has expired, in what order to apply events. Physical clocks answer approximately and can be wrong; logical clocks answer exactly but only about causality. This group covers both, and the delivery and ordering guarantees built on them.

<!-- topic-map -->
