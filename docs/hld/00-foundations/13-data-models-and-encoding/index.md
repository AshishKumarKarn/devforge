---
level: Intermediate
summary: Relational, document and graph data models, and how data is encoded and evolved between processes.
objectives:
  - Navigate the data model and encoding topics
---
# Data models and encoding

Before storage engines and replication, two decisions shape a system: **how data is modelled** (tables, documents or graphs), and **how it is encoded** when it leaves a process, to disk, over the network or into a message, so that old and new versions of the code can still read it. This group follows chapters 2 and 4 of *Designing Data-Intensive Applications*.

<!-- topic-map -->
