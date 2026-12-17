---
level: Senior
objectives:
  - Handle a demand spike far beyond seat count
  - Hold seats with expiry and confirm atomically
  - Keep the experience fair and the system up
prereqs: [hld/14-famous-system-designs/inventory.md]
related: [hld/11-reliability-patterns/index.md, hld/04-load-balancing/rate-limiting.md]
refs: [pg-lock, pg-excl, redis-lock, sre-overload]
---
# Ticket booking (BookMyShow / Ticketmaster)

## Problem statement

Sell seats for events and screenings. Most of the time the load is low. Then a large concert goes on sale: 500,000 people want 50,000 seats **in the same minute**. The system must not sell a seat twice, must not collapse, and should feel fair.

## Functional requirements

- Browse events, view the seat map with availability
- Select seats, hold them for a few minutes, pay, receive tickets
- Waiting room for high-demand sales, purchase limits

## Non-functional requirements

- Never two tickets for one seat
- Seat map p99 below 500 ms; holding p99 below 200 ms
- Survive 100 × normal traffic at sale start
- Hold expiry within seconds of its deadline

## Assumptions

Normal: 100 bookings/s across all events. Big sale: 500,000 users in 10 minutes for 50,000 seats, each refreshing the map every 5 s.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Map refreshes | 500,000 / 5 s | **100,000/s** for one event |
| Hold attempts | 500,000 in the first 2 min | ~4,000/s, most fail |
| Seats | 50,000 × 100 B | 5 MB |
| Payments | 50,000 / 10 min | 83/s |

**Conclusion**: the seat data is tiny. The problem is 100,000 reads/s of a constantly changing map and thousands of competing writes for the same rows. A waiting room converts this into a controlled flow.

## API design

```text
GET  /v1/events/{id}/seatmap           -> sections with free counts, version
GET  /v1/events/{id}/sections/{s}/seats
POST /v1/holds    Idempotency-Key   { eventId, seatIds: ["A-12","A-13"] }   -> { holdId, expiresAt }   409 taken
POST /v1/bookings { holdId, paymentToken }
DELETE /v1/holds/{id}
```

## Data model

```sql
CREATE TABLE seats (
  event_id bigint, seat_id text, section text, price_minor int,
  status text NOT NULL,                -- FREE, HELD, SOLD
  hold_id uuid, hold_expires timestamptz, version int,
  PRIMARY KEY (event_id, seat_id)
);
CREATE TABLE bookings (id uuid PRIMARY KEY, hold_id uuid UNIQUE, user_id bigint, status text);
CREATE TABLE tickets (event_id bigint, seat_id text, booking_id uuid, PRIMARY KEY (event_id, seat_id));
```

The primary key of `tickets` is the final guarantee: a seat can be sold only once.

## High-level architecture

```mermaid
flowchart LR
    U["users"] --> CDN["CDN: static pages, waiting room"]
    CDN --> WR["waiting room: admits N per minute, signed token"]
    WR --> GW["gateway: checks token, limits"]
    GW --> MAP["seat map service"] --> RC["Redis: free counts, bitmap"]
    GW --> HS["hold service"] --> DB[("seats, sharded by event")]
    HS -->|"events"| K["Kafka"] --> MAP
    GW --> BK["booking"] --> PAY["payment"]
    BK --> DB
    EXP["expiry worker"] --> DB
```

## Component details

### Waiting room

At sale start, users enter a queue (randomised position for everyone who arrived before the opening, then FIFO). The waiting room admits as many per minute as the booking path can serve, and issues a **signed, short-lived token**. The rest wait on a static page served by the CDN, costing almost nothing. This is load shedding with a fair face.

### Holding seats

```sql
UPDATE seats SET status = 'HELD', hold_id = :h, hold_expires = now() + interval '8 minutes'
WHERE event_id = :e AND seat_id = ANY(:seats) AND status = 'FREE';
-- affected rows must equal the number requested, otherwise ROLLBACK
```

All-or-nothing in one transaction. If someone else was faster: 409, and the client suggests other seats. Some systems additionally use a Redis `SET NX` per seat as a fast pre-filter.

### Booking

Payment with the hold ID as idempotency key. Then in one transaction: check that the hold is still valid, set `SOLD`, insert tickets. If payment succeeded but the hold has expired in the meantime (rare, but possible): try to re-hold the same seats; if they are gone, refund automatically.

### Seat map

Read from Redis: per section a free count and a bitmap of seats, updated from hold and sale events. Up to a second stale, which is fine: the hold is the authority. Push updates by section to clients who view it, or polling with the version.

### Expiry

`UPDATE seats SET status='FREE', hold_id=NULL WHERE status='HELD' AND hold_expires < now()` in small batches with `SKIP LOCKED`. Freed seats appear on the map.

## Database selection

Relational: the invariants (one ticket per seat, all-or-nothing holds) fit constraints and transactions. Shard by `event_id`, as an event fits easily on one node.

## Caching strategy

Event pages and venue maps at the CDN. Availability in Redis. Holds never from the cache.

## Messaging strategy

Seat changes as events for the map and analytics. Ticket emails and PDFs asynchronous.

## Scalability

The waiting room protects the core. Hot events get their own database instance or cell. Reads go to Redis, writes to the shard of the event.

## Consistency

Seats: strong, through conditional updates and the primary key of tickets. Map: eventual. Holds expire within the period of the expiry job.

## Failure scenarios

| Failure | Reaction |
|---|---|
| User abandons | hold expires |
| Payment succeeds, booking fails | retry booking with the same key; reconciliation; refund if seat lost |
| Redis map lost | rebuild from the database for the event |
| Bots buy everything | waiting room with challenge, limit per account and card |

## Security

Bot protection (challenge, device fingerprint), purchase limits, tokens bound to the session, transfer and resale rules with identity, rotating barcodes to prevent screenshots being resold.

## Monitoring

Admission rate against booking capacity, hold success rate, hold-to-booking conversion, expiry count, double-booking attempts (blocked by PK: should be few, alert if many).

## Bottlenecks

Popular sections (front rows): everyone competes for the same 200 rows. Offer "best available" assignment by the server, which reduces contention.

## Trade-offs

Waiting room: protects and is fair, but users hate queues. Holding time: long enough to pay, short enough not to block. Server-chosen seats reduce conflicts but reduce choice.

## Possible improvements

Lottery registration instead of a race, dynamic pricing, verified fans.

## Interview follow-up questions

??? question "Why not lock seats in Redis only?"
    A Redis lock can be lost on failover, and then two people pay for one seat. Redis may serve as a pre-filter; the database decides.

??? question "How do you pick a fair order in the waiting room?"
    Everyone arriving before the opening gets a random position, so refreshing early is no advantage. After that FIFO. Tokens are bound to the session and expire.

??? question "Hold of four seats: two are free, two are taken. What happens?"
    The transaction affects only 2 rows instead of 4, so roll back completely, and offer alternatives. Never a partial hold the user did not choose.
