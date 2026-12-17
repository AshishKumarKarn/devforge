---
level: Senior
summary: REST, gRPC and GraphQL compared, resource design, pagination, versioning, error formats and when to use each style.
objectives:
  - Compare REST, gRPC and GraphQL by coupling, performance, tooling and caching
  - Design pagination, versioning and error responses for an API
  - Choose an API style for public, mobile and internal service traffic
related: [hld/00-foundations/13-data-models-and-encoding/02-encoding-and-evolution.md, hld/00-foundations/04-building-blocks/07-api-gateway-and-service-discovery.md, hld/13-security/api-and-data.md]
refs: [rfc9110, grpc, graphql, rfc9457, owasp-api]
---
# API styles: REST, gRPC and GraphQL

## The three styles

| | REST over HTTP | gRPC | GraphQL |
|---|---|---|---|
| Model | resources and HTTP methods | remote procedures defined in `.proto` files | one endpoint; the client describes the data it needs |
| Encoding | usually JSON | Protocol Buffers (binary) | JSON |
| Transport | HTTP/1.1, 2 or 3 | HTTP/2 | HTTP, usually POST |
| Contract | OpenAPI (optional) | `.proto`, required, with generated clients | schema, required, introspectable |
| Streaming | via SSE or WebSockets | client, server and bidirectional streams | subscriptions (usually WebSockets) |
| HTTP caching | **natural** (GET, ETags, CDNs) | none | difficult (POST, one URL); needs persisted queries |
| Browser support | native | needs gRPC-Web and a proxy | native |
| Best for | public APIs, simple CRUD, cacheable reads | internal service-to-service, low latency, polyglot | client-driven UIs aggregating many backends |

## REST design essentials

- **Resources as nouns**, methods as verbs: `GET /orders/42`, `POST /orders`, `PATCH /orders/42`.
- Use status codes correctly: 201 with `Location` on create, 404, 409 for conflicts, 422 for validation errors, 429 with `Retry-After`.
- **Errors in a standard shape**: Problem Details (RFC 9457) with `type`, `title`, `status`, `detail`.
- **Idempotency**: GET, PUT, DELETE are idempotent by definition; give POSTs an [idempotency key](../15-resilience-patterns/04-idempotency.md).
- **Caching**: `Cache-Control` and `ETag` on reads; conditional updates with `If-Match` prevent lost updates.

A well-behaved REST client call combines several of these: a timeout, an idempotency key reused across retries, and respect for `Retry-After`:

```java
String idempotencyKey = UUID.randomUUID().toString();        // one key for every attempt of this payment
HttpRequest request = HttpRequest.newBuilder(URI.create("https://api.example.com/v1/payments"))
        .timeout(Duration.ofSeconds(3))
        .header("Content-Type", "application/json")
        .header("Idempotency-Key", idempotencyKey)
        .POST(HttpRequest.BodyPublishers.ofString("{\"orderId\":42,\"amount\":1250,\"currency\":\"INR\"}"))
        .build();

for (int attempt = 1; attempt <= 3; attempt++) {
    HttpResponse<String> res = client.send(request, HttpResponse.BodyHandlers.ofString());
    if (res.statusCode() == 201 || res.statusCode() == 200) return parsePayment(res.body());
    if (res.statusCode() == 429 || res.statusCode() == 503) {
        long wait = res.headers().firstValue("Retry-After").map(Long::parseLong).orElse(1L << attempt);
        Thread.sleep(Duration.ofSeconds(wait));
        continue;
    }
    throw new ApiException(res.statusCode(), res.body());      // 4xx: a Problem Details body, do not retry
}
throw new ApiException(503, "payments unavailable after 3 attempts");
```

### Pagination

| Style | Example | Pros | Cons |
|---|---|---|---|
| Offset | `?offset=200&limit=50` | simple; jump to page N | slow for large offsets (the database skips rows); items shift when data changes |
| **Cursor (keyset)** | `?after=eyJpZCI6OTk5fQ&limit=50` | stable under inserts; uses an index (`WHERE id > :last ORDER BY id`) | no random page access |

Use cursor pagination for feeds and large or changing collections.

### Versioning

Prefer **additive, backward-compatible changes** (new optional fields, new endpoints), as described in [encoding and evolution](../13-data-models-and-encoding/02-encoding-and-evolution.md). When a breaking change is unavoidable, version explicitly (`/v2/` in the path, or a header), run both versions, measure usage of the old one and announce a deprecation date (the `Deprecation` and `Sunset` headers).

## gRPC essentials

- Generated, typed clients in many languages from one `.proto` contract.
- Compact binary messages and HTTP/2 multiplexing: lower latency and CPU than JSON for chatty internal calls.
- **Deadlines** propagate across calls; status codes (`DEADLINE_EXCEEDED`, `UNAVAILABLE`) are designed for retries.
- Load-balance **per request** (L7 or client-side), not per connection; see [HTTP versions](03-http-versions.md).

## GraphQL essentials

- The client asks for exactly the fields it needs across related objects in **one round trip**: useful for mobile apps and UIs that combine many services.
- Risks: **N+1 queries** in resolvers (use batching such as DataLoader); **expensive queries** (limit depth and cost, use persisted queries); caching and rate limiting by query cost rather than by URL.
- Often deployed as a **BFF** or federation layer over REST or gRPC services, not as the inter-service protocol.

## Choosing

```mermaid
flowchart TB
    Q{"who calls the API?"} -->|"external developers, partners"| R["REST + OpenAPI"]
    Q -->|"your own services"| G["gRPC (or REST for simple cases)"]
    Q -->|"your own UIs combining many sources"| GQ["GraphQL or a BFF"]
```

## Engineering scenario

A mobile home screen made 11 REST calls to 6 services, taking 2.5 seconds on 3G. A GraphQL BFF let the app fetch the screen in one request; resolvers called the services in parallel over gRPC with DataLoader batching. The screen loaded in 700 ms. A depth and cost limit was added after a crafted nested query generated 40,000 backend calls in testing.

## Common mistakes

- Verbs in REST URLs and 200 for every error.
- Offset pagination over large, changing tables.
- Breaking changes without versioning.
- GraphQL without query cost limits.

## Interview questions

??? question "REST, gRPC or GraphQL?"
    REST for public and cacheable APIs; gRPC for internal, low-latency, strongly typed service calls with streaming; GraphQL for client-driven UIs that combine data from many services. **Follow-up:** "Why not GraphQL between services?" It adds query parsing and resolver overhead and makes caching and authorisation harder than fixed, typed RPCs.

??? question "How would you paginate a feed?"
    Cursor-based: the cursor encodes the last item's sort key (time and ID); the query uses an index range after it. It is stable under inserts and fast at any depth.

## Exercises

1. Design the REST API for a ticket booking system: resources, methods, status codes, idempotency.
2. Write the `.proto` for a `PaymentService` with an idempotent `Charge` call and a server-streaming `WatchPayment` call.

## Summary

REST suits public, cacheable resource APIs; gRPC suits typed, fast internal calls with deadlines and streaming; GraphQL suits client-shaped queries over many backends, with cost controls. Use cursor pagination, standard error formats, idempotency and additive evolution.
