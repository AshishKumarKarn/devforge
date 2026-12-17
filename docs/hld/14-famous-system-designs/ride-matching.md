---
level: Staff
objectives:
  - Index moving objects with geo cells
  - Compare greedy and batch assignment
  - Prevent double assignment under concurrency
prereqs: [hld/14-famous-system-designs/uber.md]
related: [hld/07-distributed-systems/consensus.md, hld/14-famous-system-designs/food-delivery.md, core-java/07-collections/sorted-and-heaps.md]
refs: [h3, redis-geo, fencing]
---
# Ride matching and geospatial dispatch

## Problem statement

Given many requests and drivers in a city, assign drivers so that waiting time is short overall, nobody receives two offers at once, and decisions take seconds. This page focuses on the **index** and the **algorithm**.

## Functional requirements

- Find candidates near a point within road ETA
- Make an offer to one driver, with timeout and next candidate
- Consider vehicle type, rating and destination filters

## Non-functional requirements

- Candidate search p99 below 50 ms
- Decision within 2 s of the request
- No driver with two offers, no trip with two drivers

## Assumptions

Large city: 50,000 drivers online, 2,000 requests per minute at peak, updates every 4 s.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Updates | 50,000 / 4 | 12,500/s |
| Requests | 2,000 / 60 | 33/s |
| Index | 50,000 × 64 B | 3.2 MB, fits on one machine |
| ETA calculations | 33 × 20 candidates | 660 routes/s |

**Conclusion**: one city fits on a single node; this problem is about **latency and correctness**, not size. Partition by city, and replicate for availability.

## API design

```text
findCandidates(lat, lng, radiusM, filters, limit) -> [ { driverId, distanceM } ]
offer(tripId, driverId, ttlMs) -> OFFERED | DRIVER_BUSY
accept(offerId, driverId, leaseToken) -> ASSIGNED | EXPIRED
```

## Data model

- `cell → set(driverId)`, `driverId → {lat, lng, cell, status, updatedAt, offerLease}`
- Cell: H3 resolution 8 or 9 (average area 0.74 km² or 0.11 km²)

## High-level architecture

```mermaid
flowchart LR
    LU["location updates"] --> IX["geo index for the city, primary and replica"]
    RQ["requests"] --> BA["batcher: 2 s window"]
    BA --> CS["candidate search: ring of cells"]
    CS --> IX
    CS --> ETA["road ETA"]
    BA --> AS["assignment: cost matrix"]
    AS --> OF["offer service, lease per driver"]
    OF --> DA["driver app"]
```

## Component details

### Geo index

| Index | Idea | Assessment |
|---|---|---|
| Geohash | interleaved bits, prefix = area | simple; neighbours with different prefixes at edges |
| Quadtree | divide where it is dense | adapts to density; rebuild with movement |
| **Hexagons (H3)** | hierarchical hexagonal cells | all neighbours have the same distance; ring search is simple |
| Redis GEO | sorted set with geohash score | ready-made radius search |

With cells: `cell(point)`, then rings `k = 0, 1, 2` until enough candidates. Updates move a driver between sets only when the cell changes.

!!! info "Documented fact"
    H3 is an open source hexagonal hierarchical grid system developed at Uber, documented at h3geo.org.

Straight-line distance is just a filter. A driver 300 m away across a river may need 15 minutes. So calculate road ETAs for the best 10 to 20 candidates.

### Greedy or batch

**Greedy**: each request takes the nearest free driver. Simple and fast, but locally optimal choices produce bad overall results:

```text
Request A: driver 1 is 2 min away, driver 2 is 3 min.
Request B, 1 s later: driver 1 is 3 min, driver 2 is 12 min.
Greedy: A-1, B-2 = 14 min.   Batch: A-2, B-1 = 6 min.
```

**Batch**: collect for 1 to 2 s, build a cost matrix (requests × drivers, ETA plus penalties) and solve an *assignment problem* (Hungarian method, or approximate for large matrices). Splitting the city into independent zones keeps matrices small.

```java title="Assign.java"
import java.util.*;

public class Assign {
    /** Exhaustive minimum-cost assignment for small batches (n requests <= drivers). */
    static int best = Integer.MAX_VALUE; static int[] bestPick;
    static void search(int[][] eta, int r, boolean[] used, int[] pick, int cost) {
        if (cost >= best) return;
        if (r == eta.length) { best = cost; bestPick = pick.clone(); return; }
        for (int d = 0; d < eta[r].length; d++) if (!used[d]) {
            used[d] = true; pick[r] = d; search(eta, r + 1, used, pick, cost + eta[r][d]); used[d] = false;
        }
    }
    public static void main(String[] args) {
        int[][] eta = { {2, 3}, {3, 12} };                 // minutes: request x driver
        int greedy = 0; boolean[] taken = new boolean[2];
        for (int[] row : eta) {
            int d = row[0] <= row[1] && !taken[0] ? 0 : 1; taken[d] = true; greedy += row[d];
        }
        search(eta, 0, new boolean[2], new int[2], 0);
        System.out.println("greedy=" + greedy + " batch=" + best + " " + Arrays.toString(bestPick));
    }
}
```

```text title="Output"
greedy=14 batch=6 [1, 0]
```

The cost: up to 2 s of waiting for the window. Use batch in dense areas and greedy where few requests compete.

### No double assignment

An offer sets a lease on the driver: `SET offer:{driver} trip NX PX 15000`, or a conditional update of the driver state. Accepting checks the token. When a driver rejects or the lease expires, the next candidate gets the offer. The trip itself moves to `DRIVER_ASSIGNED` only with a conditional update on `MATCHING`.

## Database selection

All in memory, as primary and replica per city. Leases with an atomic store (Redis, or in the same in-memory process that is the single owner of the city).

## Caching strategy

Road ETAs between cells for 1 to 5 minutes, exact routes only for the final candidates. Traffic speeds from the location stream.

## Messaging strategy

Location updates arrive through gateways; Kafka only for analysis. Offers go directly through the driver's connection; push as fallback.

## Scalability

Per city or zone one owner process. The largest cities are split into zones with an overlap at the edges, so that drivers close to a border are candidates on both sides; the lease resolves the competition.

## Consistency

One writer per zone avoids races in the index. Between zones the lease is the arbiter. Positions are up to 4 s old, so ETAs are estimates.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Owner process fails | replica takes over by lease; index fills again in 4 s |
| Driver does not answer | lease expires after 15 s, next candidate |
| ETA service slow | straight-line distance with city factor |
| GPS jumps | filter implausible speeds |

## Security

Hide exact positions of drivers from riders before matching (show approximate vehicles), detect location falsification, avoid discrimination in filters.

## Monitoring

Waiting time until pickup, offer rate until acceptance, average offers per trip, share of conflicts at lease, index age, ETA error (predicted vs actual).

## Bottlenecks

ETA calculations, large matrices at events (stadiums), hot zones at airports with queues.

## Trade-offs

Batch optimises globally and costs waiting time. Hexagons are uniform, but do not follow streets. One owner per zone is simple and limits the zone size.

## Possible improvements

Learned acceptance probability in costs, destination-dependent matching (next request near the drop-off), proactive repositioning.

## Interview follow-up questions

??? question "Why not just query the database with a radius?"
    12,500 updates/s would rebuild a spatial index constantly; data in memory is enough, as it is renewed every 4 s.

??? question "How do airport queues work?"
    A geofence around the airport, a FIFO queue of drivers in it, and matching takes the head of the queue instead of the nearest.

??? question "Two zones offer the same driver at the same moment. What happens?"
    Only one `SET NX` succeeds. The other zone gets "busy" and moves to its next candidate.
