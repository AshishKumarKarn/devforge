---
level: Senior
priority: critical
summary: Turning traffic forecasts into machines, why utilisation targets stay well below 100% (queueing), headroom for failures and peaks, load testing, and a runnable capacity calculator.
objectives:
  - Compute the number of instances for a peak load with redundancy and headroom
  - Explain with queueing theory why latency explodes near full utilisation
  - Plan load tests and forecast growth
related: [hld/01-system-design-fundamentals/estimation.md, hld/00-foundations/02-scalability-and-qualities/03-performance-metrics.md, hld/00-foundations/15-resilience-patterns/03-load-shedding-and-backpressure.md]
refs: [sre-nalsd, sre-overload, sre-managing-load, little]
---
# Capacity planning

## The questions

How many servers, partitions, connections and gigabytes do we need, **at peak, with failures, next year**? Capacity planning answers this with arithmetic you can defend, then verifies it with load tests.

## Step 1: demand

- Start from business numbers: daily active users, actions per user per day, growth forecast.
- Average RPS = daily requests / 86,400. **Peak** is usually 2 to 5 times average (daily cycle, launches, holidays). Plan for the peak, not the average.
- Break it down per endpoint, because a search costs far more than a profile read.

## Step 2: supply per instance

Measure, do not guess: load-test one instance and find the throughput at which latency still meets the SLO. That is the instance's usable capacity, not the throughput at which it falls over.

## Step 3: why not run at 100%

For a single server modelled as an M/M/1 queue, mean response time is `R = S / (1 - ρ)`, where `S` is service time and `ρ` utilisation. At 50% busy a request takes twice its service time; at 90%, ten times; at 95%, twenty. Tail latency grows even faster. **Little's law** (`L = λ × W`: requests in the system equal arrival rate times time in the system) then tells you concurrency, which sizes thread pools and connection pools.

## Step 4: headroom

- **Failure headroom**: lose one availability zone of three, and the remaining two must carry everything: each must be sized for 50% of the load, not 33%. (**N+1** or **N+2** at the instance level.)
- **Burst headroom** for traffic above the forecast peak, and autoscaling delay (new instances take minutes).
- A target utilisation of 50 to 70% for latency-sensitive services is typical.

This program puts the steps together:

```java title="CapacityPlan.java"
public class CapacityPlan {
    public static void main(String[] args) {
        double dau = 20_000_000, requestsPerUserPerDay = 60, peakFactor = 3.0, growth = 1.5;
        double serviceTimeMs = 8, cores = 8;              // measured: 8 ms of CPU per request, 8 cores
        double targetUtilisation = 0.6;
        int zones = 3;

        double avgRps = dau * requestsPerUserPerDay / 86_400;
        double peakRps = avgRps * peakFactor * growth;
        double perInstanceMax = cores * 1000 / serviceTimeMs;  // RPS at 100% CPU
        double perInstanceUsable = perInstanceMax * targetUtilisation;
        int needed = (int) Math.ceil(peakRps / perInstanceUsable);
        // survive one zone loss: the other zones must carry everything
        int perZone = (int) Math.ceil((double) needed / (zones - 1));
        int total = perZone * zones;

        System.out.printf("average RPS:              %,.0f%n", avgRps);
        System.out.printf("planned peak RPS:         %,.0f (x%.1f peak, x%.1f growth)%n", peakRps, peakFactor, growth);
        System.out.printf("instance max / usable:    %,.0f / %,.0f RPS%n", perInstanceMax, perInstanceUsable);
        System.out.printf("instances for peak:       %d%n", needed);
        System.out.printf("with zone loss (%d zones): %d per zone, %d total%n", zones, perZone, total);
        System.out.printf("concurrency at peak (Little): %,.0f requests in flight%n", peakRps * serviceTimeMs / 1000 / (1 - targetUtilisation));

        System.out.println();
        System.out.println("utilisation  mean latency (M/M/1, S = 8 ms)");
        for (double rho : new double[]{0.3, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99})
            System.out.printf("   %3.0f%%       %6.1f ms%n", rho * 100, serviceTimeMs / (1 - rho));
    }
}
```

```text title="Output"
average RPS:              13,889
planned peak RPS:         62,500 (x3.0 peak, x1.5 growth)
instance max / usable:    1,000 / 600 RPS
instances for peak:       105
with zone loss (3 zones): 53 per zone, 159 total
concurrency at peak (Little): 1,250 requests in flight

utilisation  mean latency (M/M/1, S = 8 ms)
    30%         11.4 ms
    50%         16.0 ms
    60%         20.0 ms
    70%         26.7 ms
    80%         40.0 ms
    90%         80.0 ms
    95%        160.0 ms
    99%        800.0 ms
```

Real servers are not single M/M/1 queues (many cores share the queue, which helps), but the shape is right: latency is flat, then rises steeply. Find the knee with a load test and stay to the left of it.

## Step 5: the other resources

CPU is rarely the only limit. Check:

| Resource | Typical limit |
|---|---|
| Database connections | pool size × instances must stay below the database's limit |
| Partitions | Kafka partitions bound consumer parallelism |
| Storage | data growth per day × retention × replication factor |
| Network | egress bandwidth, NAT gateway and load balancer limits |
| Quotas | cloud API rate limits, IP addresses, instance quotas per region |

## Load testing

- Replay production-shaped traffic (mix of endpoints, payload sizes), not one endpoint in a loop.
- Use **open-model** load generators (a fixed arrival rate) so that a slow system does not quietly reduce the load ("coordinated omission").
- Test to failure once, to learn which resource breaks first and how (graceful shedding or collapse).
- Run capacity tests regularly; performance regresses with every release.

## Forecasting and review

Track utilisation per service against forecast, add a lead time (how long it takes to get capacity: minutes for autoscaling, months for hardware or reserved instances), and review quarterly. Autoscaling handles daily cycles; planning handles growth, quotas and the things that do not autoscale (databases, partitions).

## Common mistakes

- Planning for average traffic.
- Sizing for 33% per zone in three zones.
- Using the throughput at failure as capacity.
- Forgetting the database, connection pools and cloud quotas.
- Closed-model load tests that hide latency problems.

## Interview questions

??? question "How many servers do you need for 100,000 peak RPS?"
    Measure one server's throughput at the SLO latency, say 2,000 RPS, apply a target utilisation (60% gives 1,200), divide (84 servers), then add failure headroom: across three zones, survive one zone loss, so 42 per zone, 126 total. Then check databases, connection pools and quotas. **Follow-up:** "Why not run at 90%?" Queueing: latency rises steeply near saturation, and there is no room for a zone failure or a burst.

??? question "What is Little's law and how do you use it?"
    Average items in a system equal arrival rate times average time in the system. 1,000 RPS at 200 ms means 200 requests in flight, which sizes thread pools, connection pools and the number of concurrent downstream calls.

## Summary

Plan from peak demand and measured per-instance capacity at the SLO, keep utilisation well below saturation because queueing makes latency explode, add headroom to survive a zone loss and bursts, check every non-CPU resource, and verify with realistic open-model load tests.
