---
level: Intermediate
priority: critical
objectives:
  - Choose a database from access patterns and guarantees, not fashion
  - Model data relationally and for key-value access
  - Use denormalization deliberately
related: [hld/06-databases/storage-indexing.md, hld/06-databases/replication-sharding.md, hld/06-databases/dynamodb.md, hld/07-distributed-systems/consistency-models.md]
refs: [pg-iso, pg-part, mysql-innodb, ddb-core, azure-patterns]
---
# Choosing and modelling databases

## Why the choice matters most

Services can be rewritten. Data stays. The data model determines which questions are cheap, which are expensive and which are impossible. So begin with **access patterns**: which queries, how often, with what latency and consistency?

## Families

| Family | Examples | Strong at | Weak at |
|---|---|---|---|
| Relational | PostgreSQL, MySQL | transactions, joins, constraints, ad hoc queries | write scaling beyond one node |
| Key-value | DynamoDB, Redis | predictable latency at any size | queries not planned for |
| Wide column | Cassandra, HBase, ScyllaDB | very high write rates, time series per key | joins, transactions over partitions |
| Document | MongoDB | nested objects read as a whole | many cross relations |
| Search | Elasticsearch, OpenSearch | full text, facets, relevance | being the source of truth |
| Column store | ClickHouse, BigQuery, Redshift | aggregation over billions of rows | single-row updates |
| Graph | Neo4j, Neptune | traversals of unknown depth | horizontal scaling |
| Distributed SQL | Spanner, CockroachDB, YugabyteDB | SQL with transactions over shards | latency per write |
| Object storage | S3 | large files, practically unlimited | small random updates |

```mermaid
flowchart TD
    A{"Transactions over several records, flexible queries?"} -- yes --> B{"Fits one large node plus replicas?"}
    B -- yes --> PG["PostgreSQL or MySQL"]
    B -- no --> NS["shard it, or distributed SQL"]
    A -- no --> C{"Access always by known key?"}
    C -- yes --> D{"Writes dominate, time ordered?"}
    D -- yes --> W["Cassandra or similar"]
    D -- no --> K["DynamoDB or similar"]
    C -- no --> E{"Text search or analytics?"}
    E -- text --> S["search engine, fed from the source"]
    E -- analytics --> O["column store, fed from the source"]
```

**Default: a relational database**, until a number speaks against it. "NoSQL scales, SQL doesn't" is wrong in both halves. NoSQL systems scale because they **forbid** operations that do not scale. If you forgo cross-shard joins and transactions, sharded PostgreSQL scales as well.

## PostgreSQL or MySQL?

| | PostgreSQL | MySQL (InnoDB) |
|---|---|---|
| Row storage | heap table, all indexes point to row locations | **clustered** by primary key; secondary indexes contain the primary key |
| MVCC | old versions in the table, `VACUUM` cleans up | old versions in the undo log |
| Default isolation | Read Committed | Repeatable Read |
| Connections | one process each, so use a pooler | one thread each |
| Strengths | types, extensions (PostGIS, pgvector), complex queries | simple primary-key access, replication ecosystem, Vitess |

Both are excellent. Team experience usually outweighs the differences. A random UUID as primary key hurts InnoDB more, since the table itself is ordered by it. Use time-ordered IDs such as UUIDv7.

## Normalization and denormalization

**Normalize** so that each fact exists once. Updates are then simple and contradictions impossible. **Denormalize** if measured reads are too slow, and then decide *who keeps the copies in step*.

| Technique | Maintained by | Staleness |
|---|---|---|
| Additional column, same transaction | application or trigger | none |
| Materialized view | refresh | until refresh |
| Read model in another store | events or CDC | seconds |
| Aggregate table | stream or batch job | seconds to hours |

Important distinction: `order_line.price` is **not** redundancy to `product.price`. It is the price *at the time of order*, a different fact.

## Modelling for key access

In key-value stores, design the keys from queries. Example messenger:

| Query | Partition key | Sort key |
|---|---|---|
| Messages of a conversation, newest first | `conversation_id` | `message_id`, time-ordered |
| A user's conversations by last activity | `user_id` | `last_activity#conversation_id` |

The second is a table of its own, maintained on writing. You exchange write effort and storage for reading with a single request.

## Transactions and isolation

!!! tip "Deep dive"
    Every anomaly, how MVCC and snapshot isolation work (with a runnable model), and the three ways to implement serializability: [Foundations: Transactions and isolation](../00-foundations/11-transactions/index.md).

| Level | Prevents | Still possible |
|---|---|---|
| Read Committed | dirty reads | non-repeatable reads, lost updates, write skew |
| Repeatable Read / Snapshot | a changing view during the transaction | **write skew** |
| Serializable | everything; like one after the other | aborts, which must be retried |

**Write skew**: two doctors are on call, and at least one must stay. Both read "2 on call" and both sign off. Each changed a *different* row, so there is no conflict, and nobody is left. Remedies: serializable, `SELECT ... FOR UPDATE` on the rows read, or a constraint.

**Optimistic locking** for long user interaction: `UPDATE ... SET version = version + 1 WHERE id = ? AND version = ?`. No row changed means conflict.

## Engineering scenario

A team moved from PostgreSQL to a document database "for scale" at 300 GB and 2,000 QPS. Soon they needed reports across documents, wrote joins in the application, and had inconsistencies after partial failures. Two years later they returned. The original problem had been a missing composite index. *Measure the limit of what you have before replacing it.*

## Interview questions

??? question "SQL or NoSQL for an order system?"
    SQL: orders, lines, payment status and stock need transactions and constraints, and people will ask unforeseen questions. 10 million orders per day are only 116 per second on average. Browsing history or sessions may live elsewhere.

??? question "How do you store a tree, such as categories or comments?"
    Adjacency list (`parent_id`) with recursive queries: simple, good for small depth. Materialized path (`/1/4/9`): subtree by prefix, moving is expensive. Closure table: fast reads, more writes. For comments, path or adjacency with limited depth.

??? question "Why not use Elasticsearch as the primary database?"
    It has no multi-document transactions, makes writes visible only after a refresh (near real-time), and mapping changes need reindexing. Feed it from the source, and be able to rebuild it at any time.

## Exercises

1. List the five most frequent queries of a service of yours and check whether the model fits them.
2. Create write skew in PostgreSQL with Repeatable Read, then show the abort with Serializable.

## Summary

Access patterns first. Relational by default, others for a reason that has a number. Denormalized copies need an owner. Know the anomaly your isolation level still permits.
