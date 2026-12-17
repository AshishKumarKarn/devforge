---
level: Staff
summary: Limiting blast radius with cells, the cell router, sizing and migration between cells, and shuffle sharding with a runnable calculation of how rarely two customers share fate.
objectives:
  - Explain how cells bound the impact of failures and bad deployments
  - Design the cell router and cell placement
  - Quantify the isolation that shuffle sharding provides
related: [hld/00-foundations/19-security-building-blocks/07-zero-trust-and-tenant-isolation.md, hld/00-foundations/15-resilience-patterns/02-circuit-breakers-and-bulkheads.md, hld/00-foundations/20-operating-at-scale/01-multi-region-architectures.md]
refs: [aws-cell, aws-shuffle]
---
# Cell-based architecture

## Why it matters

Redundancy handles a server failing. It does not handle a **poison request**, a bad deployment, a runaway tenant or a corrupted configuration: those hit every redundant copy at once. **Cells** split the whole system into independent, complete copies, each serving a subset of customers, so any such failure is limited to one cell.

## How it works

```mermaid
flowchart LR
    C["clients"] --> R["thin cell router: customer -> cell"]
    R --> C1["cell 1: full stack (app, cache, DB) for customers A-F"]
    R --> C2["cell 2: full stack for customers G-M"]
    R --> C3["cell 3: full stack for customers N-Z"]
    CP["control plane: placement, provisioning"] -.-> C1
    CP -.-> C2
    CP -.-> C3
```

- Each **cell** is a complete deployment with its own data; cells share nothing at runtime.
- The **router** is the only shared component, so it is kept as simple as possible: a lookup of a partition key (customer, tenant, account) to a cell, cached.
- Cells have a **maximum size**, tested by load tests, so scaling means adding cells, not growing them into unknown territory.
- **Deployments go cell by cell** (a canary cell first), so a bad release hits one cell.

Blast radius becomes `1 / number of cells`. With 20 cells, a cell-wide outage affects 5% of customers.

## Design choices

| Decision | Options |
|---|---|
| Partition key | tenant or account, so a customer's data lives in one cell |
| Mapping | consistent hashing (simple) or a placement table (flexible, allows moving big customers) |
| Cell size | small enough to limit impact, large enough to be efficient; fixed and tested |
| Cross-cell operations | avoid; if needed, go through asynchronous, idempotent workflows |
| Migration | copy data, dual-write or replay, then flip the mapping; needed to rebalance |

AWS uses cells widely (for example in its control planes and in services such as Route 53), and the pattern is the large-scale form of the [bulkhead](../15-resilience-patterns/02-circuit-breakers-and-bulkheads.md).

## Shuffle sharding

With plain sharding, a customer that sends poison requests takes down its whole shard and every other customer on it. **Shuffle sharding** assigns each customer a random **combination** of k workers out of n. A bad customer can only break its own k workers, and another customer is fully affected only if it has **exactly the same** k workers, which is extremely unlikely. Combined with client retries on another worker, partial overlap is survivable.

```java title="ShuffleSharding.java"
import java.math.BigInteger;

public class ShuffleSharding {
    static BigInteger choose(int n, int k) {
        BigInteger r = BigInteger.ONE;
        for (int i = 0; i < k; i++) r = r.multiply(BigInteger.valueOf(n - i)).divide(BigInteger.valueOf(i + 1));
        return r;
    }

    /** Probability that another random customer's shard shares exactly `overlap` workers with the bad customer's shard. */
    static double overlapProbability(int n, int k, int overlap) {
        return choose(k, overlap).multiply(choose(n - k, k - overlap)).doubleValue() / choose(n, k).doubleValue();
    }

    public static void main(String[] args) {
        int n = 8, k = 2;
        System.out.println("Plain sharding, 8 workers in 4 shards of 2: a bad customer takes out 1/4 of all customers");
        System.out.printf("Shuffle sharding, %d workers, shards of %d: %s possible shards%n", n, k, choose(n, k));
        for (int o = k; o >= 0; o--)
            System.out.printf("  share %d of %d workers: %6.2f%% of customers%n", o, k, 100 * overlapProbability(n, k, o));

        n = 100; k = 5;
        System.out.printf("%nShuffle sharding, %d workers, shards of %d: %,d possible shards%n", n, k, choose(n, k));
        for (int o = k; o >= 0; o--)
            System.out.printf("  share %d of %d workers: %.8f%% of customers%n", o, k, 100 * overlapProbability(n, k, o));
    }
}
```

```text title="Output"
Plain sharding, 8 workers in 4 shards of 2: a bad customer takes out 1/4 of all customers
Shuffle sharding, 8 workers, shards of 2: 28 possible shards
  share 2 of 2 workers:   3.57% of customers
  share 1 of 2 workers:  42.86% of customers
  share 0 of 2 workers:  53.57% of customers

Shuffle sharding, 100 workers, shards of 5: 75,287,520 possible shards
  share 5 of 5 workers: 0.00000133% of customers
  share 4 of 5 workers: 0.00063091% of customers
  share 3 of 5 workers: 0.05930598% of customers
  share 2 of 5 workers: 1.83848532% of customers
  share 1 of 5 workers: 21.14258113% of customers
  share 0 of 5 workers: 76.95899533% of customers
```

With 8 workers and shards of 2, only 3.6% of customers share both workers with a bad customer, against 25% with plain sharding. With 100 workers and shards of 5, full overlap happens to about one customer in 75 million.

## Pros and cons

- Bounded blast radius for failures, bad deploys and noisy tenants.
- Known, tested limits; scaling by adding identical cells.
- More infrastructure to operate (automation is mandatory); less efficient pooling of capacity.
- Cross-cell features (global search, analytics) need separate aggregation paths.

## Common mistakes

- A "thin" router that grows business logic and becomes a single point of failure.
- Shared dependencies across cells (one database, one cache) that undo the isolation.
- No ability to move customers between cells, so hot cells cannot be relieved.
- Deploying to all cells at once.

## Interview questions

??? question "How would you limit the impact of a bad customer or bad deploy on a multi-tenant service?"
    Cells partitioned by tenant with a thin router and cell-by-cell deployments; within shared fleets, shuffle sharding so a poisonous tenant affects only its own random subset; per-tenant limits as a first line. **Follow-up:** "How do you handle a tenant that outgrows its cell?" A placement table allows moving it to a larger or dedicated cell through a copy, catch-up and mapping flip.

??? question "What does shuffle sharding buy over plain sharding?"
    With plain sharding everyone on the bad customer's shard is affected; with shuffle sharding the chance that another customer has the exact same combination falls combinatorially, so almost all customers keep at least one healthy worker.

## Summary

Cells are complete, independent copies of the system serving subsets of customers behind a thin router; they bound the blast radius of failures and deployments to one cell. Shuffle sharding gives each customer a random combination of workers, so a bad customer almost never shares its fate with others.
