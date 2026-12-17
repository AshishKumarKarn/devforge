---
level: Senior
objectives:
  - Split an e-commerce platform into domains and services
  - Design catalogue, search, cart, checkout and order flows
  - Handle peak events like sale days
prereqs: [hld/10-microservices/index.md]
related: [hld/14-famous-system-designs/inventory.md, hld/14-famous-system-designs/payment-gateway.md, hld/14-famous-system-designs/search-engine.md]
refs: [dynamo, ddb-core, saga-ms, cqrs, aws-cell]
---
# Amazon-like e-commerce platform

## Problem statement

Design a marketplace with hundreds of millions of products from many sellers. No single component is the difficulty; it is the **combination of domains** with very different demands: the catalogue is read a lot, the cart must always work, checkout must be correct, and on sale days everything happens ten times over.

## Functional requirements

- Product pages, search, recommendations
- Cart, checkout, payment, order history
- Seller listings with price and stock
- Shipping status, returns

## Non-functional requirements

- Product page p99 below 300 ms, search below 500 ms
- Cart always accepts additions (99.99%)
- Checkout correct: no overselling, no double charge
- Sale day: 10 × normal traffic

## Assumptions

300 million products, 100 million DAU, 20 product views each, 5 million orders per day normally, 50 million on sale day.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Page views | 2B / 86,400 | 23,000/s, sale day 230,000 |
| Orders | 5M / 86,400 | 58/s, sale day 580/s, peak minute maybe 5,000/s |
| Catalogue | 300M × 10 KB | 3 TB |
| Order data | 5M × 5 KB | 25 GB per day |

**Conclusion**: reads are 400 times writes. Product pages must come from caches and precomputed read models. Checkout is a small, critical path that must be isolated from the rest.

## API design

```text
GET  /v1/products/{asin}                      -> aggregated page
GET  /v1/search?q=&filters=&cursor=
PUT  /v1/cart/items/{offerId}   { quantity }
POST /v1/checkout/sessions      -> { sessionId, totals, reservedUntil }
POST /v1/orders                 Idempotency-Key   { sessionId, paymentMethodId }
```

## Data model

| Domain | Store | Key |
|---|---|---|
| Catalogue | document store, versioned | `asin` |
| Offers | key-value | `asin`, `seller_id` → price, condition |
| Stock | relational, sharded | `offer_id`, `warehouse_id` |
| Cart | key-value | `customer_id` |
| Orders | relational, sharded | `order_id`, plus `customer_id` index |
| Page read model | key-value | `asin` → finished page data |

## High-level architecture

```mermaid
flowchart LR
    U["customers"] --> CDN["CDN"] --> GW["gateway, BFFs"]
    GW --> PP["product page read model"]
    GW --> SE["search"]
    GW --> CT["cart"]
    GW --> CO["checkout"]
    CO --> PR["pricing, tax"]
    CO --> INV["inventory"]
    CO --> PAY["payment"]
    CO --> OR["orders"]
    CAT["catalogue"] -->|"events"| K["Kafka"]
    OFF["offers, sellers"] --> K
    INV --> K
    K --> PP
    K --> SE
    OR --> K --> FUL["fulfilment, shipping"]
```

## Component details

### Product page as a read model

A page combines catalogue, offers, price, stock indicator, reviews. Assembling it from ten services on each request multiplies latency and availability. Instead, a projection builds a document per product from events, and the page reads **one** item. Price and stock are shown as an indication; checkout uses authoritative values.

### Cart

Adding must always succeed, even with network partitions.

!!! info "Documented fact"
    The 2007 Dynamo paper used the shopping cart as its motivating example: an "add to cart" operation should never be rejected, and divergent versions are reconciled, so that added items are not lost (deleted items may reappear).

Today a strongly consistent key-value store per customer is usually sufficient; mention the trade-off.

### Checkout

1. Session: freeze prices, calculate tax and shipping, **reserve** stock with expiry.
2. Order: authorise payment with idempotency key, create order, confirm reservation.
3. Afterwards asynchronous: fulfilment, email, invoice.

Steps 1 and 2 are synchronous, everything else is event-driven. Payment failure → release reservation.

## Database selection

Each domain chooses: documents for the catalogue, key-value for cart and read models, relational for orders and stock. A search index from events.

## Caching strategy

CDN for static parts and images, read model per product, local caches for prices with seconds of TTL. Never cache the checkout.

## Messaging strategy

Kafka per domain with an outbox. Read models and search consume. Order events drive fulfilment, with one consumer group per downstream system.

## Scalability

Services scale independently. Sale day: scale up beforehand (load tests with the expected profile), a waiting room for checkout if needed, degrade recommendations and reviews first.

## Consistency

Product page eventual (seconds). Cart: read-your-writes. Checkout: strong for stock and payment. Order history eventual after the order is confirmed.

## Failure scenarios

| Failure | Degradation |
|---|---|
| Recommendations down | page without them |
| Search down | categories and cached top results |
| Read model behind | old price shown, checkout uses the current one and shows differences |
| Payment provider slow | queue orders as "payment pending" with a time limit |

## Security

Bot protection for limited offers, seller authentication and isolation, fraud scoring before payment, tokenised cards (PCI scope minimal), protection against price manipulation in the client (server recalculates).

## Monitoring

Orders per minute against forecast (best overall signal), conversion funnel by step, checkout error rate by cause, read-model lag, reservation expiry rate.

## Bottlenecks

Stock for hot products (see [inventory](inventory.md)), checkout on sale days, search at peak.

## Trade-offs

Read models: fast, available, stale. Reservations at checkout: no overselling, but abandoned carts block stock until expiry. Many services: independent teams, complex operations.

## Possible improvements

Cell architecture for the checkout, personalised ranking in search, regional catalogues.

## Interview follow-up questions

??? question "Price changes between product page and checkout. What does the customer see?"
    Checkout computes the authoritative price and shows the difference before payment. The order stores the price that was confirmed.

??? question "Which services must be up for an order?"
    Cart, checkout, pricing, inventory, payment, orders. Everything else may be degraded. Defining this minimal set is part of the design.

??? question "How do you prepare for a sale day?"
    Forecast, load tests with real profiles, pre-scaling, warm caches, feature freeze, prepared switches for degradation, a waiting room, and an incident team on standby.
