---
level: Intermediate
summary: The networking a system designer needs, DNS, TLS, HTTP/1.1 to HTTP/3, real-time push with polling, SSE and WebSockets, and API styles.
objectives:
  - Navigate the networking topics
---
# Networking for designers

Every request in a system design starts with a name lookup, a connection, a secure handshake and an HTTP exchange, and each step costs round trips. This group explains what happens at each step, what it costs, and the design choices it drives: where to terminate TLS, which HTTP version to use, how to push updates to clients, and which API style fits. The [Networking chapter](../../03-networking/index.md) gives the shorter overview.

```mermaid
sequenceDiagram
    participant B as Browser
    participant D as DNS resolver
    participant E as Edge / load balancer
    participant S as Service
    B->>D: resolve api.example.com
    D-->>B: 203.0.113.10 (cached for TTL)
    B->>E: TCP handshake (1 RTT), TLS 1.3 handshake (1 RTT)
    B->>E: HTTP/2 request
    E->>S: forward (often over a pooled connection)
    S-->>E: response
    E-->>B: response
```

<!-- topic-map -->
