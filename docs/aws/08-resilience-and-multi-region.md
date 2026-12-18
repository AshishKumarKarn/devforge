---
level: Staff
summary: Resilience on AWS, timeouts and retries with exponential backoff and jitter in a runnable model of synchronized clients, health checks and dependency isolation, backups and disaster recovery strategies with RTO and RPO, multi-region patterns, and testing failure with fault injection.
objectives:
  - Configure timeouts and retries that do not amplify outages
  - Choose a disaster recovery strategy from RTO and RPO
  - Decide when multi-region is worth its cost
related: [hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md, hld/00-foundations/20-operating-at-scale/02-disaster-recovery-and-backups.md, aws/01-regions-azs-and-static-stability.md]
refs: [aws-retries, aws-jitter, aws-dr, aws-multiregion, aws-fis]
---
# Resilience and multi-region

## Retries need backoff and jitter

When a dependency is overloaded, clients that retry at the same moments keep overloading it. Exponential backoff spreads retries out in time; **jitter** (a random delay up to the backoff) stops clients from moving in lockstep. This model sends 100 clients at a server that handles 10 requests per 100 ms:

```java title="BackoffJitter.java"
import java.util.*;

/** Clients that retry in lockstep keep colliding. Exponential backoff with full jitter spreads them out (the approach AWS SDKs use). */
public class BackoffJitter {
    static int[] run(String mode, int clients, Random r) {
        int base = 100, cap = 10_000, capacityPerSlot = 10, slotMs = 100;   // server handles 10 requests per 100 ms slot
        Map<Integer, List<Integer>> schedule = new TreeMap<>();
        for (int c = 0; c < clients; c++) schedule.computeIfAbsent(0, k -> new ArrayList<>()).add(c);
        int[] attempts = new int[clients]; int calls = 0, finishedAt = 0, done = 0;
        while (!schedule.isEmpty()) {
            var e = ((TreeMap<Integer, List<Integer>>) schedule).pollFirstEntry();
            int slot = e.getKey(); List<Integer> arriving = e.getValue(); calls += arriving.size();
            Collections.shuffle(arriving, r);
            for (int i = 0; i < arriving.size(); i++) {
                int c = arriving.get(i);
                if (i < capacityPerSlot) { done++; finishedAt = slot; continue; }
                int n = ++attempts[c];
                int exp = Math.min(cap, base * (1 << Math.min(n, 16)));
                int delay = mode.equals("no jitter") ? exp : r.nextInt(exp + 1);
                schedule.computeIfAbsent(slot + Math.max(slotMs, delay) / slotMs * slotMs, k -> new ArrayList<>()).add(c);
            }
        }
        return new int[] {calls, finishedAt};
    }

    public static void main(String[] args) {
        Random r = new Random(3);
        for (String mode : new String[] {"no jitter", "full jitter"}) {
            int[] res = run(mode, 100, r);
            System.out.printf("%-12s 100 clients: %4d calls in total, all done after %5d ms%n", mode, res[0], res[1]);
        }
    }
}
```

```text title="Output"
no jitter    100 clients:  550 calls in total, all done after 42600 ms
full jitter  100 clients:  336 calls in total, all done after  1700 ms
```

Without jitter, the losers retry together, collide again, and the whole group takes 25 times longer and makes 60% more calls. The AWS SDKs use exponential backoff with jitter by default (3 attempts in standard mode). Add to it:

- **Timeouts on every call**, per attempt and in total ([lesson 9](09-java-on-aws.md) sets both).
- **Retry in one layer only.** Three layers each retrying three times turn one failing request into 27.
- **A retry budget or circuit breaker** so retries stop when most calls fail ([resilience patterns](../hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md)).
- **Idempotency** for any retried write.

## Backups and disaster recovery

**RPO** is how much data you can lose; **RTO** is how long you can be down. AWS describes four strategies, from cheap and slow to expensive and fast:

| Strategy | Standby Region runs | RPO | RTO | Cost |
|---|---|---|---|---|
| Backup and restore | Nothing; backups copied there | Hours | Hours to a day | Lowest |
| Pilot light | Data replicated; compute off | Minutes | Tens of minutes | Low |
| Warm standby | Scaled-down full stack | Seconds to minutes | Minutes | Medium |
| Multi-site active-active | Full stack serving traffic | Near zero | Near zero | Highest, plus data conflicts to design for |

- AWS Backup with cross-Region and cross-account copies, vault lock, and **regular restore tests**. An untested backup is a hope.
- Replication is not a backup: a bad delete or corruption replicates too. Keep point-in-time recovery (RDS, Aurora, DynamoDB PITR) and versioning.

## Multi-region

```mermaid
sequenceDiagram
    %% narration: Route 53 health checks watch the primary Region. When they fail, DNS answers point to the warm standby Region,
    %% narration: which scales up and is promoted. Aurora Global Database promotes the secondary cluster to a writer.
    %% narration: Clients reconnect after their DNS cache expires. Data written in the last second may be lost.
    participant U as clients
    participant R as Route 53 failover records
    participant P as primary, eu-west-1
    participant S as standby, eu-central-1
    U->>R: resolve api.shop.example
    R-->>U: primary endpoint
    U->>P: requests
    P->>S: Aurora Global Database replication, typically under 1 s lag
    Note over P: Region impaired, health checks fail
    R->>R: failover record now answers standby
    S->>S: promote secondary cluster to writer, scale out compute
    U->>R: resolve again after TTL
    R-->>U: standby endpoint
    U->>S: requests resume, writes in the replication lag window may be lost
```

Multi-region is expensive in money and complexity: data replication and its lag, conflicts in active-active writes, every dependency (secrets, queues, identity) duplicated, and regular failover drills. Most services get more availability per dollar from a solid multi-AZ design. Go multi-region when the business requires surviving a Region loss or serving users globally with low latency, and keep the blast radius small with cells.

## Test it

AWS Fault Injection Service runs controlled experiments: stop instances in one AZ, add latency or errors to API calls, fail over databases. Run game days with the [chaos engineering](../hld/00-foundations/20-operating-at-scale/06-chaos-engineering-and-game-days.md) approach and fix what breaks.

## Interview angle

??? question "Why add jitter to retries?"
    Without jitter, clients that failed together retry together, recreating the overload at each backoff step. Randomising the delay spreads retries out, so they succeed sooner with fewer total calls. In the model, 100 clients finished in 1.7 s with jitter versus 42.6 s without.

??? question "How would you pick a disaster recovery strategy?"
    From the business's RPO and RTO and the cost of downtime. Backup and restore for hours of tolerance; pilot light or warm standby for minutes; active-active only when near-zero RTO justifies the cost and the data model can handle multi-region writes. Whatever you choose, test restores and failovers regularly.
