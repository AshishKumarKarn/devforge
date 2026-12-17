---
level: Intermediate
priority: critical
objectives:
  - Compare HTTP/1.1, HTTP/2 and HTTP/3 by what each fixed
  - Choose between REST, gRPC, GraphQL, WebSockets, SSE and polling
  - Design HTTP APIs that are safe to retry and evolve
prereqs: [hld/03-networking/index.md]
related: [hld/10-microservices/communication-deployment.md, hld/14-famous-system-designs/chat-application.md]
refs: [rfc9110, rfc9113, rfc9114, rfc9000, rfc6455, grpc, rfc9111]
---
# HTTP, gRPC and real-time protocols

## HTTP versions

Each version removed the main bottleneck of the one before.

| Version | Problem solved | Remaining problem |
|---|---|---|
| 1.1 | connection reuse, `Host`, chunked transfer | one response at a time per connection, so browsers open about six |
| 2 | **multiplexing** of streams on one connection, header compression | a lost TCP packet stops **all** streams |
| 3 | runs on **QUIC** over UDP: streams are independent, faster set-up, survives IP changes | more CPU per byte, UDP blocked in some networks, so fallback is needed |

```mermaid
flowchart TB
    subgraph H1["HTTP/1.1"]
        a1["req A"] --> a2["resp A"] --> b1["req B"] --> b2["resp B"]
    end
    subgraph H2["HTTP/2 on one TCP connection"]
        f["frames: A1 B1 C1 A2 B2 ..., a loss blocks all"]
    end
    subgraph H3["HTTP/3 on QUIC"]
        qa["stream A"]
        qb["stream B: loss blocks only B"]
        qc["stream C"]
    end
```

!!! warning "HTTP/2 and load balancing"
    HTTP/2 and gRPC use **one** long-lived connection. A layer 4 balancer distributes *connections*, so all requests of a client land on one server and new instances receive nothing. Use a layer 7 balancer, client-side balancing or a mesh, or limit connection age.

## API styles

| | REST over HTTP | gRPC | GraphQL |
|---|---|---|---|
| Contract | OpenAPI, optional | Protobuf, mandatory | typed schema |
| Payload | usually JSON | compact binary | JSON |
| Strengths | universal, cacheable, debuggable | speed, streaming, generated clients, deadlines | client picks fields, fewer round trips |
| Weaknesses | over- and under-fetching | browsers need a proxy | caching, cost control, N+1 at the server |
| Typical use | public APIs | between services | aggregation for varied front ends |

A common combination: REST or GraphQL outside, gRPC inside, events for what need not be synchronous.

## HTTP semantics that matter

| Method | Safe | Idempotent |
|---|---|---|
| GET, HEAD | yes | yes |
| PUT, DELETE | no | yes |
| POST, PATCH | no | **no**, unless you make it so |

Idempotent means: repeating has the same *effect* on the server, not necessarily the same response. A second `DELETE` may return 404.

Make POST retryable with an **idempotency key** chosen by the client:

```text
POST /v1/payments
Idempotency-Key: 5f0c2a7e-...
{"amount": 4999, "currency": "EUR", "source": "card_123"}
```

Status codes worth getting right: `202` accepted but not finished; `409` conflict; `412` precondition (`If-Match`) failed; `422` semantically invalid; `429` too many requests with `Retry-After`; `503` overloaded, retry later.

**Pagination.** `OFFSET 100000` reads and discards 100,000 rows, and shifts when data is inserted. Use a **cursor**: `WHERE (created_at, id) < (?, ?) ORDER BY created_at DESC, id DESC LIMIT 20`.

**Evolution.** Only add optional fields; never change meaning; ignore what you do not know. A new version is the last resort.

## Real-time delivery

| Technique | Direction | Cost | When |
|---|---|---|---|
| Polling | client asks | many empty answers | rare updates, seconds are fine |
| Long polling | server holds the request | one open request per client | compatibility |
| **SSE** | server → client | one HTTP stream, automatic reconnect with `Last-Event-ID` | feeds, progress, token streaming |
| **WebSocket** | both | stateful connection, own protocol on top | chat, games, collaboration |
| Push (APNs, FCM) | provider → device | no guarantee of delivery | app in the background |
| Webhook | server → server | retries, signatures | events for partners |

WebSockets begin as an HTTP request with `Upgrade`. Afterwards you are responsible for: heartbeats, authentication renewal, message IDs and acknowledgements, resuming after interruption, back-pressure for slow clients, and draining connections on deployment.

**If updates go only one way, SSE is simpler** and passes through normal HTTP infrastructure.

## Engineering scenario: a reconnect storm

A gateway with 400,000 WebSockets was restarted. All clients reconnected within two seconds: 400,000 TLS handshakes and token checks overloaded authentication, connections timed out, and clients tried again. Solutions: random delay with exponential backoff in clients, staged draining (a few percent per second, with a "please reconnect" message), limits on new connections, and session resumption without a full login.

## Interview questions

??? question "Why does gRPC need special care with load balancers?"
    Because of its long-lived multiplexed connections, as described above. Balancing must happen per request.

??? question "Is PUT always idempotent?"
    It is specified so, but your implementation decides. `PUT /cart {"items": [...]}` replaces and is idempotent. An "append" behind a PUT, or an email sent for each call, breaks the promise.

??? question "Would you choose WebSockets for a stock ticker?"
    Only if the client also sends frequently. For prices alone, SSE, perhaps with conflation: send only the latest value per symbol if the client is slow. For trading clients with subscriptions and orders on one connection, WebSockets are reasonable.

??? question "How do you avoid lost updates on a REST resource?"
    Optimistic locking: return an `ETag` with GET, demand `If-Match` with PUT, and answer 412 if the version has changed.

## Exercises

1. Design the messages (connect, send, ack, resume, ping) of a WebSocket chat protocol.
2. Convert an offset-paginated endpoint to cursors. What happens if sort keys are not unique?

## Summary

Each HTTP version removes a form of blocking. Choose the API style by consumer. Make writes retryable with keys. Prefer SSE for one-way streams, and design reconnection from the start.
