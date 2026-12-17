---
level: Senior
priority: critical
objectives:
  - Prevent overselling under concurrency
  - Design reservations with expiry
  - Handle hot items and multi-warehouse stock
prereqs: [hld/06-databases/index.md]
related: [hld/14-famous-system-designs/ticket-booking.md, hld/14-famous-system-designs/amazon.md, hld/09-distributed-transactions/index.md]
refs: [pg-lock, pg-iso, ddb-core, redis-lua]
---
# Inventory management system

## Problem statement

Keep stock across warehouses correct while thousands of customers order at once. The central invariant: **never sell what does not exist**, without making every order slow.

## Functional requirements

- Stock per product and warehouse; receipt, shipping, correction
- Reserve on checkout, confirm on payment, release on cancellation or expiry
- Availability display

## Non-functional requirements

- No overselling (or within an explicit, small tolerance for selected products)
- Reservation p99 below 50 ms
- Hot products: 5,000 reservations/s for one item at a sale start

## Assumptions

50 million products, 100 warehouses, 5 million orders per day with 3 lines, peak 10 ×.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Reservations | 15M / 86,400 | 174/s, peak 1,740 |
| Stock rows | 50M × 5 warehouses on average | 250M rows × 100 B = 25 GB |
| Hot product | | 5,000/s on **one** row |

**Conclusion**: the total is small. The hot row is the problem: a row lock in PostgreSQL permits perhaps 1,000 to a few thousand updates per second.

## API design

```text
POST /v1/reservations  Idempotency-Key   { orderId, lines: [ {sku, qty} ], ttlSeconds: 600 }
     -> { reservationId, lines: [ {sku, warehouse, qty} ], expiresAt }   409 insufficient
POST /v1/reservations/{id}/confirm
POST /v1/reservations/{id}/release
GET  /v1/availability?skus=...
```

## Data model

```sql
CREATE TABLE stock (
  sku text, warehouse text,
  on_hand int NOT NULL, reserved int NOT NULL DEFAULT 0,
  version bigint NOT NULL DEFAULT 0,
  PRIMARY KEY (sku, warehouse),
  CHECK (reserved >= 0 AND reserved <= on_hand)
);
CREATE TABLE reservations (id uuid PRIMARY KEY, order_id text UNIQUE, status text, expires_at timestamptz);
CREATE TABLE reservation_lines (reservation_id uuid, sku text, warehouse text, qty int);
CREATE TABLE stock_movements (id bigserial, sku text, warehouse text, delta int, reason text, ref text, at timestamptz);
```

The **`CHECK` constraint** is the last line of defence: whatever the code does, the database refuses overselling.

## High-level architecture

```mermaid
flowchart LR
    CO["checkout"] --> RS["reservation service"]
    RS --> DB[("stock, sharded by sku")]
    RS --> HOT["hot-item path: Redis counter"]
    HOT -. "asynchronous, durable" .-> DB
    EXP["expiry job"] --> DB
    WMS["warehouse system"] -->|"receipts, shipments"| DB
    DB -->|"CDC"| K["Kafka"] --> AV["availability read model"] --> PP["product pages"]
```

## Component details

### Atomic reservation

```sql
UPDATE stock SET reserved = reserved + :qty, version = version + 1
WHERE sku = :sku AND warehouse = :wh AND on_hand - reserved >= :qty;
-- 1 row: reserved. 0 rows: not enough.
```

One statement, no read-modify-write in the application, no explicit lock. For several lines in one transaction, update in **sorted order** of `(sku, warehouse)`, to avoid deadlocks.

### Expiry

Reservations expire after 10 minutes. A job with `SKIP LOCKED` releases expired ones in batches. Confirmation checks `status = 'ACTIVE' AND expires_at > now()`: a late payment for an expired reservation leads to a new attempt or a refund.

### Hot products

| Technique | Idea | Cost |
|---|---|---|
| Split stock into buckets | 1,000 units in 20 rows of 50; reserve in a random bucket with stock | the last units are scattered: try several |
| Atomic counter in Redis | `DECRBY` if ≥ qty in Lua, durable record afterwards | Redis loss → reconcile |
| Queue per product | requests in order, one consumer | latency, but no contention |
| Token pre-allocation | units issued as tokens to gateways | complex |

For flash sales: Redis Lua as the gate (limited to stock), then an asynchronous durable reservation. Losing a Redis entry can lead to *underselling* (units not sold), never overselling, if the gate only ever lowers.

### Several warehouses

Choose the warehouse by delivery address, stock and cost. Show availability as the sum, but reserve in a specific warehouse.

## Database selection

Relational for the invariant, constraints and movements. Sharded by `sku`, so that all warehouses of one product are on one shard and a line needs one shard. Redis only for the hot path.

## Caching strategy

Availability for product pages from a read model (eventually consistent, "only 3 left"). **Never** reserve from the cache.

## Messaging strategy

CDC from movements to Kafka, consumed by the read model, analytics and replenishment.

## Scalability

Shards by `sku`. Hot products on dedicated paths. Reservation service stateless.

## Consistency

Strong per row. An order with several products on different shards: reserve each one separately and release on failure (saga), since the reservations are compensatable.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Checkout dies after reservation | expiry releases |
| Release lost | expiry releases |
| Warehouse finds less than recorded | correction movement; affected orders reassigned or cancelled |
| Redis gate lost | rebuild from the database; reconcile |

## Security

Only internal services may reserve; limits per customer against bots buying out stock; audit of corrections.

## Monitoring

Reservations: success, conflict, expiry rate; difference between physical counts and system; lock waiting; age of the oldest active reservation.

## Bottlenecks

Hot rows, expiry job under load, multi-line orders with contention.

## Trade-offs

Reserve at cart (secure, blocks stock) or at checkout (fair, may fail at payment). Usually at checkout with short TTL. Strict prevention of overselling against throughput for hot items: some sellers accept a small overselling risk and back-order.

## Possible improvements

Predictive allocation to warehouses, reservations with priority (premium customers), safety stock per channel.

## Interview follow-up questions

??? question "Why not read the stock, check, and write?"
    Two parallel requests read 1, both check successfully, both write 0. The conditional update makes check and write one atomic step.

??? question "Optimistic or pessimistic locking?"
    With low contention, optimistic or the conditional update (no locks held). With a hot item, conflicts multiply and retries make it worse, so serialize (queue) or split.

??? question "How do you reconcile Redis and the database?"
    The database is the record. Periodically compare `on_hand − reserved` with the gate, and set the gate to the database value at quiet moments. Every Redis decision is logged with an ID, so it can be replayed.
