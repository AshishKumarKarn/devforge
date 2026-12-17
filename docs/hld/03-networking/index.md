---
level: Intermediate
objectives:
  - Count round trips from DNS to first byte, and reduce them
  - Explain TCP behaviour that matters for system design
  - Describe proxies, gateways and connection pooling
related: [hld/03-networking/protocols.md, hld/04-load-balancing/index.md, hld/13-security/index.md]
refs: [rfc9293, rfc1034, rfc8446, rfc9000, rfc9110]
---
# Networking fundamentals


!!! tip "Deep dive"
    DNS, TLS 1.3, HTTP/1.1 to HTTP/3 with a head-of-line blocking simulation, polling versus SSE versus WebSockets with a working SSE server, and API styles: [Foundations: Networking for designers](../00-foundations/17-networking-for-designers/index.md).

## Why designers need networking

Distributed systems consist of computers *and the network between them*, and the network is slow, unreliable and limited by the speed of light. A round trip between Mumbai and Virginia takes about 200 ms. No optimization of your service removes that. You can only make **fewer round trips** or move closer.

## Life of a request

```mermaid
sequenceDiagram
    participant C as Client
    participant D as DNS resolver
    participant E as Edge or server
    C->>D: A or AAAA for api.shop.com
    D-->>C: address, TTL 60
    Note over C,E: 1 RTT: TCP handshake
    C->>E: SYN
    E-->>C: SYN, ACK
    Note over C,E: 1 RTT: TLS 1.3
    C->>E: ClientHello with key share
    E-->>C: ServerHello, certificate, Finished
    Note over C,E: 1 RTT: request and response
    C->>E: Finished, HTTP request
    E-->>C: first byte
```

| Set-up | Round trips before the first response byte, without DNS |
|---|---|
| TCP + TLS 1.2 | 4 |
| TCP + TLS 1.3 | 3 |
| QUIC (HTTP/3), new | 2 |
| QUIC with 0-RTT resumption | 1 |
| Existing connection | **1** |

At 200 ms, a new connection costs 600 ms and a reused one 200 ms. That is the argument for keep-alive, connection pools and **terminating TLS at an edge** near the user, with warm connections from there to the origin.

## DNS

DNS maps names to addresses through a hierarchy (root, top-level domain, authoritative), with caching at each step. Design relevance:

- **TTL is a promise you cannot recall.** Lower it *before* a migration. Some resolvers and clients ignore small values. Older JVM configurations cached addresses for a long time; check `networkaddress.cache.ttl`.
- DNS supports weighted, latency-based and geographic routing, plus failover. It is coarse: a resolver stands for many users, and there is no immediate reaction.
- DNS failure looks like total failure. Use two providers for critical names.

**Anycast** announces one IP address from many places, and the network routes to the nearest one. CDNs and DNS servers use it, and it reacts faster than DNS.

## TCP and UDP

| | TCP | UDP |
|---|---|---|
| Delivery | ordered, reliable byte stream | independent datagrams, may be lost or reordered |
| Set-up | handshake | none |
| Control | flow and congestion control | none, the application's job |
| Use | HTTP/1.1, HTTP/2, databases | DNS, voice, video, games, the basis of QUIC |

What matters in design:

- **Slow start.** A new connection begins with about 10 packets (14 KB) and doubles each round trip. Large responses on fresh long-distance connections are slow regardless of bandwidth. Another reason to reuse connections.
- **Bandwidth-delay product.** Throughput of a connection ≤ window / RTT. A 64 KB window at 200 ms gives only 2.6 Mbit/s.
- **Head-of-line blocking.** A lost packet delays everything after it in the stream.
- **A peer can vanish silently.** Without data or keep-alive, a dead connection may look alive for hours. Firewalls and NAT drop idle connections after minutes. So: timeouts everywhere, and application heartbeats on long-lived connections.

## TLS

TLS provides confidentiality, integrity and server authentication through certificates. It combines asymmetric cryptography (key agreement, signature) with fast symmetric encryption. TLS 1.3 requires forward secrecy: stealing the server key later does not decrypt recorded traffic. The CPU cost today is small; the round trips are what you notice.

**mTLS** also authenticates the client and is the usual basis of service-to-service identity.

## Proxies, reverse proxies and gateways

```mermaid
flowchart LR
    subgraph Company
        U["employee"] --> FP["forward proxy: acts for clients"]
    end
    FP --> I(("Internet"))
    I --> CDN["CDN edge"] --> RP["reverse proxy or load balancer: acts for servers"]
    RP --> GW["API gateway: auth, quotas, routing"]
    GW --> S1["orders"]
    GW --> S2["payments"]
```

- **Forward proxy**: represents clients. Egress control, filtering.
- **Reverse proxy**: represents servers. TLS termination, compression, caching, buffering slow clients, hiding topology.
- **API gateway**: a reverse proxy that understands your API: authentication, rate limits, versioning, aggregation.

A gateway must not collect business logic. Otherwise it becomes a monolith that every team has to change.

## Connection pooling

Opening a database connection costs several round trips, authentication, and in PostgreSQL an entire server process. Pools reuse them. Sizing follows Little's law: `queries per second × duration`, plus a margin. More connections than the database has cores and disks to serve only moves the queue into the database, where it costs more.

Always set: maximum size, **acquisition timeout** (short), maximum lifetime (below the firewall's idle limit), and leak detection.

## Interview questions

??? question "What happens when you type a URL and press Enter? Give the version for a system designer."
    Name resolution with caches; possibly anycast to the nearest edge; TCP and TLS, or QUIC; HTTP request; CDN hit or forward over warm connections; load balancer selects an instance; gateway authenticates; service reads cache and database; response flows back, is cached per headers; browser then loads assets in parallel. For each step I can give time and typical failure. Offer depth on one of them.

??? question "Users in Australia complain about 2 s for an API in Frankfurt. Server time is 50 ms. What do you do?"
    Round trips dominate: about 280 ms each. Count them: several sequential calls plus a new connection explains 2 s. Terminate TLS at an edge, reuse connections, HTTP/3, combine sequential API calls into one, cache what can be cached. If it still does not suffice, read replicas in the region.

??? question "What is the difference between a connection timeout and a read timeout?"
    Connection timeout limits establishing the connection; failure means unreachable or overloaded, and retrying elsewhere is safe. Read timeout limits waiting for data; the server **may have processed** the request, so a retry needs idempotency.

## Exercises

1. Use `curl -w` with `time_namelookup`, `time_connect`, `time_appconnect`, `time_starttransfer` against a distant service and explain each difference.
2. Calculate the pool size for 3,000 queries/s with 4 ms average and 20 ms p99.

## Summary

Latency is round trips times distance. Reuse connections, terminate near users, and bound every wait. Gateways handle cross-cutting concerns, not business rules.
