---
level: Senior
summary: CAP, PACELC and how data is spread across nodes with consistent and rendezvous hashing.
objectives:
  - Navigate the topics on distributed trade-offs and data placement
---
# Distributed fundamentals

As soon as data lives on more than one machine, two questions appear: **what happens when those machines cannot talk to each other** (CAP and PACELC), and **which machine holds which piece of data** (partitioning with consistent or rendezvous hashing). Everything in the later groups (replication, consensus, consistency models) builds on these answers.

<!-- topic-map -->
