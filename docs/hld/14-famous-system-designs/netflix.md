---
level: Senior
objectives:
  - Use a predictable catalogue to pre-position content
  - Separate control plane and data plane
  - Design for regional failure
prereqs: [hld/14-famous-system-designs/youtube.md]
related: [hld/02-scalability-reliability/availability-dr.md, hld/11-reliability-patterns/index.md]
refs: [openconnect, hls, tail, aws-dr]
---
# Netflix-like streaming service

## Problem statement

Stream a curated catalogue to hundreds of millions of paying customers. Upload is rare, the catalogue is small, and demand is **predictable**. So the main question is not processing, but: how do you get 100 Tbit/s to the viewers at acceptable cost, and stay available if a region fails?

## Functional requirements

- Browse a personalised home page, search
- Play, pause, continue on another device
- Profiles, parental control, downloads
- Limit on simultaneous streams

## Non-functional requirements

- Start p75 below 1 s, rebuffering minimal
- Playback 99.99%; browsing may be reduced
- Failure of a region without visible interruption of running streams

## Assumptions

250 million subscribers, 100 million active per day with 2 hours, average 5 Mbit/s. Peak 3 × average. 10,000 titles, 1.5 h average, 100 encodings per title with 4 Mbit/s average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Simultaneous, average | 100M × 2 / 24 | 8.3M |
| At peak | × 3 | 25M |
| Egress at peak | 25M × 5 Mbit/s | **125 Tbit/s** |
| Catalogue | 10,000 × 5,400 s × 0.5 MB/s × 100 | **2.7 PB** |
| Cache nodes | 125 Tbit/s / 100 Gbit/s | 1,250, with reserve 2,500 |
| Position updates | 25M / 30 s | 833,000/s |

**Conclusion**: the entire catalogue is tiny compared with YouTube. It can be copied to many locations **in advance**. And 833,000 position writes per second are the largest load on the backend.

## API design

```text
GET  /v1/home                          -> rows with titles
POST /v1/playback/sessions             { "titleId", "deviceCaps" }
     -> { "sessionId", "manifests", "cdnHosts": ["a","b","c"], "license": "..." }
PUT  /v1/playback/sessions/{id}/position  { "positionMs" }
DELETE /v1/playback/sessions/{id}
```

## Data model

- `titles`, `seasons`, `rights(title_id, country, from, to)`
- `viewing(profile_id, title_id)` → position, updated at
- `sessions(account_id, session_id)` → device, TTL 60 s
- `home_rows(profile_id)` → precomputed rows with version

## High-level architecture

```mermaid
flowchart TB
    subgraph control["Control plane: cloud, three regions active"]
        GW["gateway"] --> HM["home, search"]
        GW --> PB["playback: rights, licence, steering"]
        GW --> VP["viewing positions"]
        ST["steering: health and content of caches"] --> PB
    end
    subgraph data["Data plane: cache nodes at providers and exchanges"]
        OC1["cache at ISP A"]
        OC2["cache at exchange"]
    end
    D["device"] --> GW
    D -->|"segments"| OC1
    D -. "fallback" .-> OC2
    EN["encoding pipeline"] --> OS[("object storage")]
    OS -->|"night fill by forecast"| OC1
    OS --> OC2
```

## Component details

### Pre-positioning

Forecast demand per region by title and encoding, and copy at night when lines are empty. Popular titles lie on many nodes of a location, rare ones on one, or only at the exchange.

!!! info "Documented fact"
    Netflix documents its Open Connect programme: it provides Open Connect Appliances to qualifying internet providers at no charge for embedding in their networks, and interconnects settlement-free at exchange locations. It states that it partners with over a thousand ISPs.

### Steering

At the start, the service returns a **ranked list** of hosts, calculated from network proximity, health, load and content. The client measures and switches itself. So running streams need the control plane hardly at all: if it fails, films continue. This separation is the most important decision in this design.

### Personalised home page

Rows are computed in advance by batch, and reordered on request with current signals. Fallback chain: personal → last known → popular in the country.

## Database selection

Viewing positions: wide column by `profile_id`, with high write rate and simple access. Account and billing: relational. Catalogue: relational source, distributed as an immutable snapshot into service memory.

## Caching strategy

Catalogue completely in memory. Home pages in a distributed cache. Video segments on nodes with whole files instead of LRU on the fly.

## Messaging strategy

Kafka for playback events: quality, billing to licensors, training. Position updates may be combined: only the last one counts.

## Scalability

Control plane by stateless services, data plane by more locations. Both grow independently.

## Consistency

Positions: last write wins by device time with server correction, as seconds do not matter. Rights: checked strictly at start. The limit of simultaneous streams is tolerant: with uncertain state, better permit.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Cache node fails | client takes the next host |
| Region of the control plane fails | redirect traffic to the two others; each runs at under 66% |
| Personalisation fails | popular rows |
| Licence service slow | licences cached for running sessions, renewed early |
| Premiere of a big title | fill completely in advance, scatter releases |

## Security

DRM with device-bound keys, signed URLs with short life, protection against account sharing and credential stuffing, isolation of unreleased titles.

## Monitoring

**Stream starts per second** compared with the forecast: a fall is visible in seconds and covers every cause. Plus start time, rebuffering by provider and device, cache hits by location, error codes.

## Bottlenecks

Last mile and provider interconnections, position updates (collect at the client, every 30 to 60 s), premieres.

## Trade-offs

Own cache network: very high investment, low cost per bit, full control. Commercial CDN: immediately available, expensive at 125 Tbit/s. For start-ups clearly the latter.

## Possible improvements

Encoding per scene, predicting the next episode and preloading it, live events with a separate path.

## Interview follow-up questions

??? question "Why not simply use a normal CDN with LRU?"
    It works, but fills during the day, just when lines are expensive, and evicts rare titles. With a known catalogue, filling by forecast at night is better. For unpredictable content like YouTube, pull remains right.

??? question "How do you test regional failure?"
    By doing it regularly: move traffic out of a region in production, observe stream starts, return. Precondition is that the capacity is available without scaling.

??? question "Two devices report different positions. Which counts?"
    The latest by time of the event. Show the choice if the difference is large. No one loses money, so a simple rule suffices.
