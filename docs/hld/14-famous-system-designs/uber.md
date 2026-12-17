---
level: Senior
objectives:
  - Model a trip as a durable state machine
  - Ingest and query millions of moving locations
  - Coordinate pricing, matching and payment as a saga
prereqs: [hld/09-distributed-transactions/index.md]
related: [hld/14-famous-system-designs/ride-matching.md, hld/14-famous-system-designs/payment-gateway.md, hld/14-famous-system-designs/food-delivery.md]
refs: [h3, redis-geo, kafka, saga-ms, aws-cell]
---
# Uber-like ride hailing

## Problem statement

Riders request trips, nearby drivers accept, both see each other live, and payment is automatic. This page covers the **whole trip**: life cycle, location, prices, payment and failure. The assignment algorithm itself is in [ride matching](ride-matching.md).

## Functional requirements

- Estimate price and arrival time, request a trip
- Match, accept, follow live on the map
- Pick up, drive, complete, pay, rate
- Cancel with rules and fees

## Non-functional requirements

- Request to offer: p95 below 5 s
- Locations on the map below 2 s old
- No trip in two states at once, no double charge
- Per city available; failure of one city does not affect others

## Assumptions

20 million trips per day, 5 million active drivers sending every 4 s, peak 3 × average. 100 bytes per location.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Trips | 20M / 86,400 | 230/s, peak 700 |
| Locations | 5M / 4 s | **1.25M/s** |
| Location traffic | 1.25M × 100 B | 125 MB/s |
| Live positions in memory | 5M × 100 B | 500 MB |
| Location history | 1.25M × 86,400 × 100 B | 10.8 TB per day |
| Trip records | 20M × 5 KB | 100 GB per day |

**Conclusion**: trips are few and valuable, locations numerous and transient. They need two completely different storage paths.

## API design

```text
POST /v1/quotes            { pickup, dropoff, product }  -> { quoteId, price, expiresAt }
POST /v1/trips             Idempotency-Key   { quoteId }  -> { tripId, state: "MATCHING" }
POST /v1/trips/{id}/cancel
WS   driver -> { lat, lng, heading, speed, ts }     server -> { offer, tripUpdate }
POST /v1/offers/{id}/accept
```

## Data model

```mermaid
stateDiagram-v2
    [*] --> REQUESTED
    REQUESTED --> MATCHING
    MATCHING --> DRIVER_ASSIGNED: accepted
    MATCHING --> NO_DRIVER: timeout
    DRIVER_ASSIGNED --> ARRIVED
    DRIVER_ASSIGNED --> CANCELLED: rider or driver
    ARRIVED --> IN_PROGRESS
    IN_PROGRESS --> COMPLETED
    COMPLETED --> PAID
    COMPLETED --> PAYMENT_FAILED
```

- `trips(trip_id, city, rider, driver, state, version, quote, route)` with every transition as `UPDATE ... WHERE state = ? AND version = ?`
- `trip_events(trip_id, seq, type, data)` for audit and disputes
- `driver_state(driver_id)` → available, busy, offline; current cell; lease of an offer

## High-level architecture

```mermaid
flowchart LR
    R["rider app"] --> GW["gateway, city routing"]
    D["driver app"] <-->|"WebSocket"| LG["location gateway"]
    LG --> LS["location index, in memory by H3 cell"]
    LG --> K["Kafka: locations"] --> HIST[("history, object storage")]
    K --> ETA["ETA and traffic"]
    GW --> PR["pricing"] --> ETA
    GW --> TS["trip service, state machine"] --> DB[("trips")]
    TS --> M["matching"] --> LS
    TS -->|"events"| K2["Kafka: trips"]
    K2 --> PAY["payments"]
    K2 --> NT["notifications"]
```

## Component details

### Location

Drivers send by WebSocket. The gateway updates the live index (cell → drivers, driver → position) and appends to Kafka for history and traffic. Live positions are kept only in memory, replicated: after a loss, the next updates arrive within 4 s.

Riders do not poll. While a trip is active, the trip service subscribes to the driver's position and passes it on. Clients interpolate between points.

### Prices

The quote contains the price, the validity and a signature. Creating the trip checks the signature, so the user pays what they saw. Surge prices are calculated by cell from supply and demand every minute.

### Trip as a saga

Pricing → reservation of the amount on the card → matching → trip → final amount → capture. If matching fails, the reservation is released. Steps after `COMPLETED` are retried until they succeed. Payment problems do not undo a trip, they lead to a debt process.

## Database selection

Trips: relational and sharded by city or `trip_id`, since state transitions need conditional updates and history is relational. Locations: in-memory index plus object storage. Analysis: column store.

## Caching strategy

Live index **is** a cache. Quotes in Redis until expiry. Map tiles and routes in a CDN or provider.

## Messaging strategy

Kafka for locations (key `driver_id`) and trip events (key `trip_id`), with an outbox from the trip service.

## Scalability

Cells per city or region: index, matching and trips of a city in one cell. Cities grow independently, failures stay local. Large cities are split.

## Consistency

The trip state is strongly consistent (one row, conditional updates). A driver must have **only one** active offer: lease with expiry in the driver state. Locations eventual.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Driver app loses connection | offline after 30 s; for an active trip, rider sees "connection lost" |
| Matching node fails | requests time out, the client asks again with the same key |
| Payment provider down | trip completes, payment retried later |
| Location gateway overloaded | drivers send less often, prioritise those on a trip |
| City cell fails | only this city; standby cell in another zone |

## Security

Phone numbers masked through a relay, location data protected and deleted by retention, emergency button with priority, protection against GPS spoofing (speed and jump plausibility), fraud checks for new accounts.

## Monitoring

Requests without driver by city, time to offer, offer acceptance rate, location age, rate of illegal state transitions (should be 0), payment success.

## Bottlenecks

Location ingestion at 1.25M/s (batch per gateway), hot cells at stadiums, matching at peak.

## Trade-offs

City cells give isolation, but trips across city boundaries need a handover rule. Pre-authorization protects revenue but irritates customers with low limits.

## Possible improvements

Shared rides with route matching, planned trips with dispatch beforehand, prediction of demand to reposition drivers.

## Interview follow-up questions

??? question "Rider presses 'request' twice because of a slow network. What happens?"
    Same idempotency key: the second call returns the existing trip. Without a key, a rule "one active trip per rider" with a unique partial index.

??? question "How do you store locations for a dispute two months later?"
    Kafka → object storage by trip and hour, in columnar format, retention by law. The trip event log refers to the time span.

??? question "Why not a database with geo index for the live positions?"
    1.25 million updates per second with an index rebuild each is expensive and unnecessary, since the data is obsolete in 4 s. Memory with cells is cheaper and faster, and loss is harmless.
