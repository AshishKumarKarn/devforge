---
level: Intermediate
priority: critical
summary: Relational, document and graph models, the relationships each handles well, and schema-on-read versus schema-on-write.
objectives:
  - Match one-to-many, many-to-one and many-to-many relationships to the right data model
  - Compare schema-on-read and schema-on-write
  - Explain when a graph model is the natural choice
related: [hld/06-databases/index.md, hld/00-foundations/13-data-models-and-encoding/02-encoding-and-evolution.md]
refs: [ddia, cypher, pg-index]
---
# Data models: relational, document and graph

## Why the model matters

The data model decides what is easy and what is awkward to express. Each model is good at a particular **shape of relationship**:

| Relationship | Example | Natural model |
|---|---|---|
| **One-to-many**, a tree | a résumé with positions and education | document |
| **Many-to-one** | many users live in the same city; many orders refer to one product | relational (normalise, join by ID) |
| **Many-to-many** | users follow users; papers cite papers; roads connect places | relational for modest graphs, **graph** for highly interconnected data |

## Relational model

Data in tables of rows; relationships by foreign keys; a query optimiser chooses how to execute declarative SQL, including joins.

- Strong for many-to-one and many-to-many relationships; normalisation keeps each fact in one place.
- One-to-many trees must be shredded into several tables and reassembled with joins.
- Mismatch with object-oriented code ("impedance mismatch") is handled by ORMs, with their own pitfalls (N+1 queries).

## Document model

Self-contained documents (JSON), often with nested arrays and objects (MongoDB, Couchbase, DynamoDB items, Firestore).

- **Locality**: one read loads the whole tree, one write stores it. Good when you usually need the whole document.
- Close to application objects; flexible structure.
- Weak for many-to-one and many-to-many: joins are limited or done in application code; denormalised copies must be kept in sync by the application.
- Large documents are rewritten in full on small updates; keep them small.

**Data tends to become more interconnected over time.** A résumé starts as one document; then companies and schools become entities with their own pages, recommendations reference other users, and the join-free model starts to hurt.

## Graph model

**Vertices** and **edges**, both with properties.

```mermaid
flowchart LR
    A(("Asha: Person")) -->|"LIVES_IN"| B(("Pune: City"))
    B -->|"WITHIN"| C(("Maharashtra: State"))
    C -->|"WITHIN"| D(("India: Country"))
    A -->|"FOLLOWS"| E(("Ravi: Person"))
    E -->|"LIVES_IN"| F(("Berlin: City"))
    F -->|"WITHIN"| G(("Germany: Country"))
```

- **Property graphs** (Neo4j, Amazon Neptune, JanusGraph): vertices and edges with labels and properties; queried with Cypher or Gremlin.
- **Triple stores** (RDF): everything is a subject, predicate, object triple; queried with SPARQL.
- Queries that follow a variable number of edges ("everyone who lives anywhere within India") are one line in a graph query language and a recursive common table expression in SQL.
- Evolvable: new kinds of vertices and edges can be added without restructuring.

## Schema-on-write versus schema-on-read

| | Schema-on-write (relational) | Schema-on-read (document) |
|---|---|---|
| Where the structure is enforced | by the database on every write | by the application when it reads |
| Analogy | static type checking | dynamic type checking |
| Changing structure | migration (`ALTER TABLE`, backfill) | code handles old and new shapes |
| Good when | records have the same structure; constraints matter | records vary, or structure is controlled by external systems |

"Schemaless" is misleading: there is always an implicit schema, in code.

## Convergence

Relational databases support JSON documents with indexes (PostgreSQL `jsonb` with GIN indexes, MySQL JSON); document databases added joins (`$lookup` in MongoDB) and multi-document transactions. A hybrid is often the right choice: relational tables for entities and relationships, JSON columns for variable attributes.

## Engineering scenario

A learning platform stored each course as one MongoDB document containing modules, lessons and enrolled students. Popular courses grew past several megabytes; each enrolment rewrote the whole document and progress reports needed to scan every course. Enrolments and progress moved to relational tables keyed by user and course (many-to-many), while course content stayed a document, read whole for display.

## Common mistakes

- Embedding unbounded arrays (comments, followers) in a document.
- Choosing a document store for data with many many-to-many relationships.
- Treating "schemaless" as "no schema to manage".

## Interview questions

??? question "When would you choose a document database over a relational one?"
    When data is mostly self-contained trees read and written as a whole, structure varies between records, and there are few many-to-one or many-to-many relationships. **Follow-up:** "What happens as relationships grow?" Joins move into application code and denormalised copies must be kept in sync; a relational or hybrid model becomes simpler.

??? question "When is a graph database the right choice?"
    For highly interconnected data with many-to-many relationships and queries that traverse a variable number of hops: social networks, recommendations, fraud rings, knowledge graphs, network topology.

## Exercises

1. Model a LinkedIn-style profile in all three models and write the query "people who worked at the same company as me and live in my city" for each.
2. List the implicit schema of a "schemaless" collection you know.

## Summary

Documents fit self-contained trees, relational tables fit many-to-one and many-to-many relationships, graphs fit highly interconnected data. Schema-on-write enforces structure in the database; schema-on-read moves it into code. Hybrids are common and often right.
