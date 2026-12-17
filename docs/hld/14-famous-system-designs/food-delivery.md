---
level: Senior
objectives:
  - Coordinate customer, restaurant and courier with an orchestrated saga
  - Predict delivery times from preparation and travel
  - Search restaurants by location and opening state
prereqs: [hld/09-distributed-transactions/index.md, hld/14-famous-system-designs/ride-matching.md]
related: [hld/14-famous-system-designs/uber.md, hld/14-famous-system-designs/payment-gateway.md]
refs: [saga-ms, h3, es-docs, kafka]
---
# Food delivery platform

## Problem statement

Customers order from nearby restaurants, a restaurant prepares, a courier collects and delivers. In contrast to ride hailing, **three** parties take part, and timing decides quality: a courier who arrives too early waits, one who arrives too late delivers cold food.

## Functional requirements

- Search restaurants that deliver to me now, view menus
- Order and pay; restaurant accepts or rejects
- Assign a courier, live tracking
- Cancellation and refunds

## Non-functional requirements

- Search p99 below 300 ms
- Order confirmation within 60 s by the restaurant, otherwise cancellation
- Predicted delivery time with ±10 minutes for 80% of orders
- No lost orders, no double payment

## Assumptions

10 million orders per day, 70% within 3 hours (lunch, dinner), 500,000 restaurants, 1 million couriers online at peak, menu 50 KB.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Orders at peak | 7M / 10,800 s | 650/s |
| Searches | 20 per order | 13,000/s |
| Menus | 500,000 × 50 KB | 25 GB |
| Courier locations | 1M / 5 s | 200,000/s |
| Status events | 10M × 15 | 150M per day |

**Conclusion**: modest write load, high read load on search and menus, and a location stream as with Uber. The hard part is the process.

## API design

```text
GET  /v1/restaurants?lat&lng&cuisine&cursor   -> open and delivering, with ETA
GET  /v1/restaurants/{id}/menu                -> versioned, cacheable
POST /v1/orders     Idempotency-Key   { restaurantId, items, menuVersion, address }
POST /v1/merchant/orders/{id}/accept   { prepMinutes }
POST /v1/courier/offers/{id}/accept
```

## Data model

- `restaurants(id, location, h3_cells_served, status, hours)`, `menus(restaurant_id, version, document)`
- `orders(id, customer, restaurant, courier, state, version, totals, eta)`
- `order_events(order_id, seq, type, at)`
- `courier_state(courier_id, status, location, current_orders)`

## High-level architecture

```mermaid
flowchart LR
    C["customer"] --> GW["gateway"]
    GW --> SR["search: geo and text"] --> IX[("search index")]
    GW --> MN["menus, CDN"]
    GW --> OS["order orchestrator"] --> ODB[("orders")]
    OS --> PAY["payment"]
    OS --> MR["merchant service"] --> T["restaurant tablet"]
    OS --> DP["dispatch"] --> CI["courier index"]
    OS --> ETA["ETA model"]
    CO["courier app"] --> LG["location gateway"] --> CI
    OS -->|"events"| K["Kafka"] --> N["notifications"]
```

## Component details

### Orchestrated saga

| Step | Type | Compensation |
|---|---|---|
| Validate menu version and price | check | |
| Authorise payment | compensatable | release |
| Restaurant accepts | **pivot** | after it: cancellation costs the restaurant |
| Assign courier | retriable | other courier |
| Pick up, deliver | retriable | support case |
| Capture payment | retriable | |

The orchestrator persists the state before each step and has timers: no acceptance in 60 s → cancel and release.

### Timing the courier

Assign so that arrival ≈ ready time. Ready time = acceptance + predicted preparation (per restaurant, time of day, order size). Dispatch therefore runs *later* than the order, at `ready − travel time − buffer`. Batching: one courier with two orders from the same restaurant or route.

### ETA

Components: confirmation + preparation + waiting for courier + pickup + travel. Each is a model with its own data. Show a range, and update visibly at every step.

## Database selection

Orders relational and sharded by region (state transitions, joins for support). Search index with geo filters. Menus as documents with versions.

## Caching strategy

Menus at the CDN by version (immutable). Open state in Redis, since it changes often and is checked again on ordering. Search results per cell for 30 s.

## Messaging strategy

Kafka for order events (key `order_id`), restaurant tablets via WebSocket with acknowledgement and a fallback by phone call when unconfirmed.

## Scalability

Cells by metropolitan region: orders, dispatch and couriers of one region together. Search horizontal by shards.

## Consistency

Order state strongly consistent per order. Menus: the order carries the version; if prices have changed, the customer confirms. Availability of dishes ("sold out") eventual.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Tablet offline | phone call by system, then cancellation |
| No courier | widen the radius, bonus, inform the customer, last resort cancellation |
| Courier app crashes during delivery | state kept on the server, continue after restart |
| Payment unknown | query status before cancelling |

## Security

Addresses visible to the courier only during the order, masked phone numbers, fraud with refunds (photo evidence, limits), restaurant accounts with strong authentication.

## Monitoring

ETA error, waiting time of couriers at restaurants, acceptance time, cancellation by cause, orders stuck in a state for longer than expected (a dedicated alarm).

## Bottlenecks

Lunch peak per region, search on menus with text, restaurants with mass orders (rate limit per kitchen capacity).

## Trade-offs

Early dispatch: food waits less, couriers wait more. Batching saves couriers, delays one of the orders. Orchestration centralises knowledge and becomes a critical service.

## Possible improvements

Kitchen capacity as a signal for search ranking, delivery slots, dynamic delivery fees.

## Interview follow-up questions

??? question "How do you find restaurants that deliver to me?"
    Restaurants store the set of cells they serve (precomputed from their delivery zone). Search: `cells contains cell(customer)` plus open now plus text and ranking.

??? question "A restaurant always accepts and is always late. What can the system do?"
    Learn the preparation time per restaurant, use it for dispatch and ETA, and lower ranking with persistent lateness.

??? question "Why orchestration rather than choreography?"
    Many steps with timeouts, branches and a support team that needs to see the state of an order at one glance.
