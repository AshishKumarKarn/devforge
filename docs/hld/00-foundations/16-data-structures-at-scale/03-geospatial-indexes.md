---
level: Senior
priority: critical
summary: Geohash encoding and its edge problem, quadtrees, S2 and H3 cells, and how ride-hailing and maps find nearby points.
objectives:
  - Encode and decode geohashes and explain prefix search
  - Explain why proximity search must include neighbouring cells
  - Compare geohash, quadtree, S2 and H3 for proximity and density problems
related: [hld/14-famous-system-designs/uber.md, hld/14-famous-system-designs/ride-matching.md, hld/14-famous-system-designs/food-delivery.md]
refs: [geohash, redis-geo, s2, h3]
---
# Geospatial indexes

## The problem

"Find available drivers within 2 km of this rider." Scanning every driver is too slow, and an ordinary index on latitude and longitude separately cannot answer a two-dimensional range efficiently. Spatial indexes map **two dimensions into cells** that can be stored and searched with ordinary one-dimensional structures.

## Geohash

Repeatedly halve the world: one bit chooses the western or eastern half of the longitude range, the next bit the southern or northern half of the latitude range, alternating. Every 5 bits become one base-32 character.

| Length | Cell size (approximately, at the equator) |
|---|---|
| 4 | 39 km × 19.5 km |
| 5 | 4.9 km × 4.9 km |
| 6 | 1.2 km × 0.61 km |
| 7 | 153 m × 153 m |
| 8 | 38 m × 19 m |

**Shared prefix means same cell**: all points in cell `tdr1y` have hashes starting with `tdr1y`. A proximity query becomes a **prefix (range) scan** in any sorted store: a B-tree, Redis sorted set (Redis geo commands store a 52-bit geohash as the score), Cassandra clustering keys, DynamoDB sort keys.

### The edge problem

Two points a few metres apart can lie in **different cells with no common prefix** if a cell boundary runs between them. A correct search therefore queries the target cell **and its 8 neighbours**, then filters by exact distance.

```java title="GeohashDemo.java"
import java.util.*;

public class GeohashDemo {
    static final String BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz";

    static String encode(double lat, double lon, int length) {
        double[] latR = {-90, 90}, lonR = {-180, 180};
        StringBuilder sb = new StringBuilder();
        boolean even = true;          // even bits encode longitude
        int bit = 0, ch = 0;
        while (sb.length() < length) {
            double[] r = even ? lonR : latR;
            double v = even ? lon : lat, mid = (r[0] + r[1]) / 2;
            ch <<= 1;
            if (v >= mid) { ch |= 1; r[0] = mid; } else r[1] = mid;
            even = !even;
            if (++bit == 5) { sb.append(BASE32.charAt(ch)); bit = 0; ch = 0; }
        }
        return sb.toString();
    }

    /** Returns {minLat, maxLat, minLon, maxLon}. */
    static double[] bounds(String hash) {
        double[] latR = {-90, 90}, lonR = {-180, 180};
        boolean even = true;
        for (char c : hash.toCharArray()) {
            int cd = BASE32.indexOf(c);
            for (int mask = 16; mask > 0; mask >>= 1) {
                double[] r = even ? lonR : latR;
                double mid = (r[0] + r[1]) / 2;
                if ((cd & mask) != 0) r[0] = mid; else r[1] = mid;
                even = !even;
            }
        }
        return new double[] {latR[0], latR[1], lonR[0], lonR[1]};
    }

    static List<String> neighbours(String hash) {
        double[] b = bounds(hash);
        double dLat = b[1] - b[0], dLon = b[3] - b[2];
        double lat = (b[0] + b[1]) / 2, lon = (b[2] + b[3]) / 2;
        List<String> cells = new ArrayList<>();
        for (int i = -1; i <= 1; i++)
            for (int j = -1; j <= 1; j++)
                cells.add(encode(lat + i * dLat, lon + j * dLon, hash.length()));
        return cells;
    }

    static double km(double lat1, double lon1, double lat2, double lon2) {   // haversine distance
        double dLat = Math.toRadians(lat2 - lat1), dLon = Math.toRadians(lon2 - lon1);
        double a = Math.pow(Math.sin(dLat / 2), 2)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2)) * Math.pow(Math.sin(dLon / 2), 2);
        return 6371 * 2 * Math.asin(Math.sqrt(a));
    }

    public static void main(String[] args) {
        System.out.println("MG Road, Bengaluru     " + encode(12.9757, 77.6011, 7));
        System.out.println("Cubbon Park, Bengaluru " + encode(12.9763, 77.5929, 7));
        System.out.println("Gateway, Mumbai        " + encode(18.9220, 72.8347, 7));

        double[] west = {51.4779, -0.0010}, east = {51.4779, 0.0010};   // either side of the prime meridian
        System.out.printf("%.0f m apart: %s and %s%n", 1000 * km(west[0], west[1], east[0], east[1]),
                encode(west[0], west[1], 7), encode(east[0], east[1], 7));

        String cell = encode(west[0], west[1], 6);
        List<String> search = neighbours(cell);
        System.out.println("search cells around " + cell + ": " + search);
        System.out.println("east point found by neighbour search: " + search.contains(encode(east[0], east[1], 6)));
    }
}
```

```text title="Output"
MG Road, Bengaluru     tdr1vf5
Cubbon Park, Bengaluru tdr1vdm
Gateway, Mumbai        te7g9ks
139 m apart: gcpuzgr and u10hb52
search cells around gcpuzg: [gcpuzd, gcpuzf, u10hb4, gcpuze, gcpuzg, u10hb5, gcpuzs, gcpuzu, u10hbh]
east point found by neighbour search: true
```

MG Road and Cubbon Park, under a kilometre apart, share a long prefix. The two points near Greenwich are about 140 m apart but share **no prefix at all**, because the prime meridian is the very first split. The neighbour search finds the second point anyway.

## Quadtrees

A **quadtree** divides a region into four quadrants, recursively, but only where there are many points: a cell splits when it holds more than a threshold (say 100 points). Dense cities get small cells and empty oceans stay as one big cell, so every leaf holds a similar number of points. Good for in-memory indexes of moving objects and "find K nearest" queries; it must be rebalanced as points move.

## S2 and H3

| | Geohash | Quadtree | S2 (Google) | H3 (Uber) |
|---|---|---|---|---|
| Cell shape | rectangles, distorted near poles | squares, adaptive | quadrilaterals on a cube projected onto the sphere | **hexagons** (plus 12 pentagons) |
| Hierarchy | prefix | tree | 30 levels; 64-bit cell IDs on a Hilbert curve | 16 resolutions |
| Strength | simple, string prefix scans | adapts to density | little distortion; covers arbitrary regions with cell sets | **all neighbours equidistant**; good for surge pricing, heat maps, demand forecasting |
| Used by | Redis geo, Elasticsearch geohash grids | game engines, in-memory services | Google Maps, MongoDB 2dsphere index, CockroachDB | Uber, many analytics tools |

## Designing "nearby drivers"

```mermaid
flowchart LR
    D["driver app: location every 4 s"] --> G["location service"]
    G --> I[("in-memory index: cell → drivers, partitioned by city or cell")]
    R["rider request"] --> M["matching: target cell + neighbours, filter by distance and ETA"]
    M --> I
```

- Locations change constantly: keep them **in memory** (Redis geo sets, or a custom service), with TTLs so stale drivers disappear.
- Partition by region; a search near a partition border queries both.
- Rank by **ETA on the road network**, not straight-line distance.

## Engineering scenario

A delivery company stored courier positions in PostgreSQL and searched with a bounding box on latitude and longitude B-tree indexes. At 40,000 updates per second, write load and query latency both became problems. Moving live positions to Redis geo sets per city (updates are `GEOADD`, searches `GEOSEARCH` by radius) with a 30-second expiry per courier, and keeping PostgreSQL only for history, brought p99 search time under 5 ms.

## Common mistakes

- Searching only the target cell.
- Euclidean distance on latitude and longitude degrees.
- Storing high-frequency moving positions in a durable OLTP table.
- One cell size for both dense cities and rural areas.

## Interview questions

??? question "How would you find drivers within 2 km of a rider?"
    Index live driver locations by spatial cell (geohash, S2 or H3) in memory, query the rider's cell and its neighbours at a resolution about the size of the radius, filter by exact distance, rank by ETA. **Follow-up:** "Why the neighbours?" Nearby points can fall in adjacent cells with different prefixes.

??? question "Why does Uber use hexagons?"
    In a hexagonal grid all six neighbours are the same distance from the centre, which makes smoothing, gradients and radius approximations (demand, supply, surge) more uniform than with squares.

## Exercises

1. Choose a geohash precision for a 500 m search radius and explain how many cells you query.
2. Design a quadtree that splits at 50 points; what happens when 10,000 drivers gather at a stadium?

## Summary

Spatial indexes map two dimensions into cells: geohashes (prefix scans, edge problem solved by searching neighbours), quadtrees (adaptive to density), S2 (low distortion on the sphere) and H3 (uniform hexagons). Keep fast-moving points in memory, partition by region, and rank by real travel time.
