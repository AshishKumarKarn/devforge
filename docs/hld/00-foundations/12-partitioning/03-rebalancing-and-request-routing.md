---
level: Senior
summary: Fixed, dynamic and per-node partitioning schemes for rebalancing, automatic versus manual moves, and how clients find the right node.
objectives:
  - Compare rebalancing with a fixed number of partitions, dynamic splitting and partitions proportional to nodes
  - Explain the risks of fully automatic rebalancing
  - Describe the three request-routing approaches and how routing metadata stays current
prereqs: [hld/00-foundations/12-partitioning/01-partitioning-strategies.md]
related: [hld/00-foundations/05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md, hld/00-foundations/05-distributed-fundamentals/03-gossip-protocol.md, hld/00-foundations/08-consensus/index.md]
refs: [ddia, mongo-balancer, crdb-distribution, redis-clusterspec, kafka-kraft42]
---
# Rebalancing and request routing

## Why rebalance

Data grows, throughput grows, nodes fail and are added. **Rebalancing** moves partitions between nodes so that load is fair again, while the database keeps serving and **no more data moves than necessary**. `hash mod N` fails the last requirement: changing N moves almost every key (see [the measurement](../05-distributed-fundamentals/02-consistent-and-rendezvous-hashing.md#measured-comparison)).

## Three rebalancing schemes

### 1. Fixed number of partitions

Create **many more partitions than nodes** at the start (for example 1,000 partitions on 10 nodes). Adding a node moves **whole partitions** to it from the others; keys never change partition, only partitions change owner.

```mermaid
flowchart LR
    subgraph before["4 nodes, 12 partitions"]
        A1["node A: p0 p1 p2"]
        B1["node B: p3 p4 p5"]
        C1["node C: p6 p7 p8"]
        D1["node D: p9 p10 p11"]
    end
    subgraph after["node E added"]
        A2["A: p0 p1"]
        B2["B: p3 p4 p5"]
        C2["C: p6 p7"]
        D2["D: p9 p10"]
        E2["E: p2 p8 p11"]
    end
    before --> after
```

- Simple and predictable; stronger nodes can take more partitions.
- The partition count is the **maximum number of nodes** and is hard to change later. Too few partitions limits growth; too many adds overhead. Partition size grows with total data.
- **Used by**: Riak, Elasticsearch (shards fixed per index; reindex or split to change), Couchbase, Redis Cluster (16,384 hash slots).

### 2. Dynamic partitioning

Partitions **split** when they grow beyond a size and **merge** when they shrink, like B-tree pages.

- The number of partitions follows the data volume.
- **HBase** splits a region at a configured size (10 GB by default in the first edition of DDIA). **MongoDB** splits data into ranges (128 MB by default) and its balancer migrates ranges when shards differ by about three times the range size. **CockroachDB** splits and merges ranges automatically.
- An empty database starts with **one partition**, so all early writes hit one node; **pre-splitting** with known key boundaries avoids this.
- Works with key-range and with hash partitioning.

### 3. Partitions proportional to nodes

A **fixed number of partitions per node** (Cassandra's vnodes: originally 256 per node by default, 16 since Cassandra 4.0). When a node joins, it picks random split points, takes part of existing partitions, and the total grows with the cluster. Each partition's size stays roughly stable as data and nodes grow together. This is the original consistent hashing approach.

### Comparison

| | Fixed count | Dynamic | Per node |
|---|---|---|---|
| Number of partitions | fixed at creation | follows data size | follows node count |
| Partition size | grows with data | bounded | roughly stable |
| Main risk | wrong initial count | hot single partition when empty; split storms | random splits can be uneven |
| Examples | Riak, Elasticsearch, Redis Cluster | HBase, MongoDB, CockroachDB | Cassandra |

## Automatic or manual?

Moving partitions copies large amounts of data and reroutes traffic, so it is expensive and risky. Fully automatic rebalancing combined with automatic failure detection can **cascade**: an overloaded node is slow, is declared dead, its partitions move, the move adds load to the others, and they slow down too. Many systems therefore generate a rebalancing **plan automatically** and let an **operator approve** it, or throttle moves heavily.

## Request routing

After partitions move, how does a client find the node that owns key `user:42`? This is service discovery for partitions.

```mermaid
flowchart TB
    subgraph one["1. Any node forwards"]
        C1["client"] --> N1["any node"] -->|"forward if not owner"| O1["owner"]
    end
    subgraph two["2. Routing tier"]
        C2["client"] --> R2["partition-aware router"] --> O2["owner"]
    end
    subgraph three["3. Smart client"]
        C3["client with partition map"] --> O3["owner"]
    end
```

All three need an up-to-date **partition map**, and every participant must agree on it, which is a consensus problem:

| How the map is kept | Examples |
|---|---|
| A coordination service (ZooKeeper, etcd) holds the authoritative map; routers and clients subscribe to changes | HBase, SolrCloud, Kafka before 4.0 |
| An internal Raft quorum or config servers hold it | Kafka (KRaft) metadata, MongoDB config servers with `mongos` routers, CockroachDB's meta ranges |
| Nodes **gossip** the map among themselves; any node can forward | Cassandra, Riak, Redis Cluster (clients get `MOVED` redirects and cache the slot map) |

Clients still need the addresses of a few nodes or routers to start; those change rarely, and DNS is enough.

## Engineering scenario

An Elasticsearch index was created with 5 primary shards. Two years later it held 2.5 TB: 500 GB shards, slow recovery, and searches limited by 5-way parallelism. Changing the count required the split API (multiples only) or a full reindex. The team reindexed into a new index with 40 shards through an alias, then set index templates to create time-based indices with right-sized shards for new data.

## Common mistakes

- Too few fixed partitions for the system's lifetime.
- Fully automatic rebalancing with aggressive failure detection.
- Not pre-splitting a new range-partitioned table before a bulk load.
- Clients that cache the partition map forever.

## Interview questions

??? question "What are the ways to rebalance partitions?"
    Fixed number of partitions moved between nodes; dynamic split and merge by size; a fixed number of partitions per node that split when nodes join. Never `hash mod N`. **Follow-up:** "Trade-off of a fixed count?" Simple moves, but the count caps cluster size and partition size grows with data.

??? question "How does a client know which node holds a key?"
    Ask any node and let it forward, go through a partition-aware routing tier, or use a client that holds the partition map. The map is kept consistent by a coordination service, a consensus quorum or gossip, and clients refresh it on redirects.

## Exercises

1. You expect to grow from 6 to 60 nodes over three years. Choose a fixed partition count and justify it.
2. Draw the steps of moving one partition from node A to node E without losing writes.

## Summary

Rebalance by moving whole partitions (fixed count), splitting by size (dynamic) or scaling partitions with nodes. Keep a human or a throttle in the loop. Requests find partitions via forwarding nodes, routers or smart clients, all of which depend on a consistently maintained partition map.
