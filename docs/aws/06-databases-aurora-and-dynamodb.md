---
level: Senior
summary: Databases on AWS, choosing between RDS, Aurora and DynamoDB, DynamoDB capacity units and the per-partition limits with a runnable model of a hot partition key and write sharding, single-table design and access patterns, conditional writes for optimistic locking, and caching with ElastiCache.
objectives:
  - Choose between RDS, Aurora and DynamoDB
  - Compute DynamoDB capacity and design keys that avoid hot partitions
  - Use conditional writes and transactions correctly
related: [hld/06-databases/dynamodb.md, databases/index.md, redis/index.md]
refs: [aws-aurora, aws-ddb-keys, aws-ddb-capacity, dynamo]
---
# Databases: Aurora and DynamoDB

| | RDS (PostgreSQL, MySQL) | Aurora | DynamoDB |
|---|---|---|---|
| Model | Relational | Relational, PostgreSQL or MySQL compatible | Key-value and document |
| Storage | EBS volumes on the instance | Shared, distributed storage, 6 copies across 3 AZs | Fully managed partitions |
| Scaling reads | Read replicas | Up to 15 replicas on the same storage, low lag | Automatic |
| Scaling writes | Bigger instance | Bigger instance (one writer) | Automatic, by partition |
| Failover | Multi-AZ standby, typically 1-2 minutes | Promote a replica, typically under a minute | None needed |
| Queries | Full SQL, joins, ad hoc | Full SQL | Only by key and index; you design for your access patterns |
| Pick when | Relational data, moderate scale, lowest cost | Relational with high availability and read scale | Known access patterns, huge scale, predictable latency, serverless |

A practical default: **Aurora PostgreSQL** for core relational data ([SQL course](../databases/index.md) applies unchanged), **DynamoDB** for high-volume key-value access such as sessions, carts, idempotency keys and event-sourced aggregates.

## DynamoDB capacity

- One **read capacity unit** = one strongly consistent read per second of up to 4 KB, or two eventually consistent reads. Transactions cost double.
- One **write capacity unit** = one write per second of up to 1 KB. Transactions cost double.
- Data is split into **partitions** by the hash of the partition key. Each partition serves at most **3,000 RCU and 1,000 WCU per second**, however much capacity the table has. On-demand mode charges per request but obeys the same per-partition limit.

```java title="DynamoCapacity.java"
import java.util.*;

/** DynamoDB capacity units and the hot partition: a table can have plenty of capacity while one key is throttled. */
public class DynamoCapacity {
    static int rcu(int itemBytes, boolean strong) { int units = (int) Math.ceil(itemBytes / 4096.0); return strong ? units : (int) Math.ceil(units / 2.0); }
    static int wcu(int itemBytes) { return (int) Math.ceil(itemBytes / 1024.0); }

    public static void main(String[] args) {
        System.out.println("read 6 KB item, strongly consistent: " + rcu(6 * 1024, true) + " RCU, eventually consistent: " + rcu(6 * 1024, false) + " RCU");
        System.out.println("read 6 KB item in a transaction: " + 2 * rcu(6 * 1024, true) + " RCU");
        System.out.println("write 2.5 KB item: " + wcu(2560) + " WCU, transactional: " + 2 * wcu(2560) + " WCU");

        // Each partition serves at most 3,000 RCU and 1,000 WCU per second, however large the table's total.
        int partitions = 8, perPartitionWcu = 1000, writesPerSec = 4000;
        Map<String, Double> skew = new LinkedHashMap<>();
        skew.put("pk = customerId (spread)", 1.0 / partitions);
        skew.put("pk = date, today's orders", 1.0);
        skew.put("pk = date#shard(0..7)", 1.0 / 8);
        for (var e : skew.entrySet()) {
            double hottest = writesPerSec * e.getValue();
            double throttled = Math.max(0, hottest - perPartitionWcu);
            System.out.printf("%-28s hottest partition %5.0f WCU/s -> %s%n", e.getKey(), hottest,
                throttled > 0 ? String.format("%.0f writes/s throttled", throttled) : "fine");
        }
    }
}
```

```text title="Output"
read 6 KB item, strongly consistent: 2 RCU, eventually consistent: 1 RCU
read 6 KB item in a transaction: 4 RCU
write 2.5 KB item: 3 WCU, transactional: 6 WCU
pk = customerId (spread)     hottest partition   500 WCU/s -> fine
pk = date, today's orders    hottest partition  4000 WCU/s -> 3000 writes/s throttled
pk = date#shard(0..7)        hottest partition   500 WCU/s -> fine
```

Keying today's orders by date sends every write to one partition, and 3,000 of 4,000 writes per second are throttled although the table has capacity. Spread with a high-cardinality key, or **write-shard** a naturally hot key (`date#0` to `date#7`) and read all shards in parallel. DynamoDB's adaptive capacity and split-for-heat help with uneven traffic, but not with a single item hotter than one partition's limit.

## Design for access patterns

Start from the queries, not the entities. Single-table design puts related items under one partition key so one `Query` fetches them:

```text title="Single-table layout for orders"
pk                 sk                     attributes
CUSTOMER#42        PROFILE                name, email
CUSTOMER#42        ORDER#2026-12-18#981   status, total        <- customer's orders, newest first by sk
ORDER#981          ITEM#1                 sku, qty, price      <- order lines
ORDER#981          ITEM#2                 sku, qty, price
GSI1: gsi1pk = STATUS#PENDING, gsi1sk = 2026-12-18T10:02Z      <- pending orders by time
```

- `Query` reads one partition key with a sort-key condition; `Scan` reads the whole table and should not be on a request path.
- Global secondary indexes are eventually consistent and have their own capacity; a throttled GSI throttles writes to the table.
- Items are limited to 400 KB. Store large payloads in S3 and keep a pointer.

## Conditional writes and transactions

DynamoDB has no locks, but every write can carry a **condition** checked atomically on the item: optimistic locking on a version attribute, create-if-absent (`attribute_not_exists(pk)`) for idempotency keys, or guards like `stock >= :qty`. The compiled SDK example is in [lesson 9](09-java-on-aws.md). `TransactWriteItems` makes up to 100 actions all-or-nothing, at double cost.

```mermaid
sequenceDiagram
    %% narration: Two workers read the same order at version 7. The first writes with the condition version equals 7 and succeeds,
    %% narration: making it version 8. The second worker's write with the same condition fails, so it re-reads and decides again
    %% narration: instead of overwriting the first worker's change.
    participant W1 as worker 1
    participant W2 as worker 2
    participant D as DynamoDB
    W1->>D: GetItem ORDER#981
    D-->>W1: status PAID, version 7
    W2->>D: GetItem ORDER#981
    D-->>W2: status PAID, version 7
    W1->>D: PutItem status SHIPPED, version 8, condition version = 7
    D-->>W1: OK
    W2->>D: PutItem status CANCELLED, version 8, condition version = 7
    D-->>W2: ConditionalCheckFailedException
    W2->>D: re-read, version 8 SHIPPED, cancel no longer allowed
```

## Caching

ElastiCache (Redis OSS or Valkey) and DynamoDB Accelerator (DAX) sit in front of databases. The patterns and failure modes are in the [Redis course](../redis/index.md). DAX is write-through for DynamoDB only and serves eventually consistent reads.

## Interview angle

??? question "What is a hot partition in DynamoDB and how do you fix it?"
    A partition key that gets a disproportionate share of traffic, hitting the per-partition limit of 3,000 RCU or 1,000 WCU per second while the rest of the table is idle, so requests are throttled. Fix it with a higher-cardinality key, write sharding with a suffix and parallel reads, or caching for hot reads.

??? question "Aurora or DynamoDB?"
    Aurora when you need relational modelling, ad hoc queries, joins and transactions across entities at moderate to high scale. DynamoDB when access patterns are known, scale or latency predictability matters most, and you can model data around keys. Many systems use both.
