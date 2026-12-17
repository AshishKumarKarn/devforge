---
level: Intermediate
priority: critical
summary: Forward and reverse proxies, what each is for, and their pros and cons.
objectives:
  - Distinguish forward and reverse proxies by whom they represent
  - List the benefits and costs of each
  - Place load balancers, API gateways, CDNs and sidecars in the proxy family
related: [hld/03-networking/index.md, hld/04-load-balancing/index.md, hld/13-security/api-and-data.md]
refs: [nginx-proxy, rfc9110, envoy-lb, owasp-ssrf]
---
# Proxy servers: forward and reverse

## What a proxy is

A **proxy** is an intermediary that receives a request, possibly changes it, forwards it to another server, and returns the response. The key question is **whom it acts for**.

```mermaid
flowchart LR
    subgraph clientside["Client side"]
        C1["client"] --> FP["forward proxy: acts for clients"]
        C2["client"] --> FP
    end
    FP --> NET(("Internet"))
    NET --> RP["reverse proxy: acts for servers"]
    subgraph serverside["Server side"]
        RP --> S1["server"]
        RP --> S2["server"]
    end
```

| | Forward proxy | Reverse proxy |
|---|---|---|
| Represents | the **clients** | the **servers** |
| Who configures it | the client or its network | the service owner |
| The destination server sees | the proxy's address, not the client's | the request; the client only knows the proxy |
| Hides | the client's identity | the servers' topology |
| Examples | corporate web proxy, Squid, egress gateway, VPN-style privacy proxies | NGINX, HAProxy, Envoy, cloud load balancers, CDNs, API gateways |

## Forward proxy

Sits in front of clients, typically inside a company or a network, and sends their requests out to the internet on their behalf.

**Uses**: controlling and auditing outbound traffic (egress), content filtering, caching common downloads, anonymity or a fixed source IP for partners' allow lists, reaching resources the client cannot reach directly.

| Pros | Cons |
|---|---|
| central control of outbound access: allow lists, auditing, data-loss prevention | single point of failure and bottleneck for all outbound traffic |
| hides client addresses; provides a stable egress IP | inspecting HTTPS requires TLS interception: certificates installed on clients, privacy and legal concerns |
| shared cache saves bandwidth | extra hop adds latency |
| blocks known-malicious destinations | clients must be configured (or traffic intercepted transparently) |
| makes SSRF harder: services can only reach allowed destinations | misconfiguration can break many applications at once |

## Reverse proxy

Sits in front of servers and receives requests from the internet on their behalf. Clients usually do not know it exists.

**Uses**: load balancing, TLS termination, caching, compression, request routing by path or host, rate limiting, authentication, buffering slow clients, serving static files, shielding back ends.

| Pros | Cons |
|---|---|
| **load balancing** and health checks across back ends | another component to scale and run highly available |
| **TLS termination** in one place; certificates managed centrally | extra hop: a little latency, and a place where errors can hide (502, 504) |
| **security**: hides internal topology, absorbs malformed traffic, WAF and rate limiting | traffic between proxy and back end must be secured separately (re-encrypt or mTLS) |
| **caching and compression** of responses | caching mistakes can serve one user's private data to another |
| **buffers slow clients**, so application threads are not tied up | client IP must be passed explicitly (`X-Forwarded-For`, `Forwarded`) and trusted only from the proxy |
| one stable endpoint; back ends can change freely | misconfigured timeouts or retries can amplify failures |
| zero-downtime deployments by draining back ends | can become a monolith of routing rules if every team adds logic |

## The reverse proxy family

| Component | What it adds |
|---|---|
| **Load balancer** | a reverse proxy focused on distributing traffic (layer 4 or 7) |
| **API gateway** | API-aware: authentication, quotas, versioning, request transformation |
| **CDN** | a globally distributed caching reverse proxy at the network edge |
| **Sidecar / service-mesh proxy** | a reverse *and* forward proxy next to each service: mTLS, retries, metrics for east-west traffic |
| **Ingress controller** | a reverse proxy for traffic entering a Kubernetes cluster |

A **transparent proxy** intercepts traffic without the client being configured for it (by network routing); it can act as either kind.

## Engineering scenario

A company put all its services behind a reverse proxy that cached `GET` responses for 30 s to absorb traffic spikes. A new endpoint, `GET /account/summary`, returned personal data, and its URL did not include the user ID (the user came from the cookie). For half a minute, users saw each other's summaries. Fixes: cache only explicitly allowed routes; respect `Cache-Control: private`; include auth-relevant values in the cache key (`Vary`); and add automated tests with two users.

## Common mistakes

- Trusting `X-Forwarded-For` from anyone, which lets clients spoof their IP to bypass limits.
- Default proxy timeouts that are shorter or longer than the application's, causing confusing 504s or stuck connections.
- Retrying non-idempotent requests at the proxy.
- A single proxy instance in front of a "highly available" cluster.

## Interview questions

??? question "What is the difference between a forward and a reverse proxy?"
    A forward proxy acts for clients and hides them from servers; a reverse proxy acts for servers and hides them from clients. Forward: egress control, filtering, anonymity. Reverse: load balancing, TLS termination, caching, security. **Follow-up:** "Is a CDN a forward or a reverse proxy?" Reverse: it represents the origin servers.

??? question "What are the downsides of putting a reverse proxy in front of everything?"
    Extra hop and component to operate and scale, potential single point of failure, lost client information unless headers are forwarded and trusted correctly, caching and retry configurations that can leak data or amplify failures.

??? question "Why does a reverse proxy help with slow clients?"
    It reads the full request and buffers the response, so a mobile client sending slowly ties up a cheap proxy connection instead of an application thread.

## Exercises

1. Draw every proxy that a request to your product passes through, from the user's device to the database.
2. Configure (on paper) a reverse proxy rule set: TLS termination, two back-end pools by path, a 5-second timeout, no retries for `POST`, caching only for `/static`.

## Summary

Forward proxies act for clients (egress control, privacy, caching); reverse proxies act for servers (balancing, TLS, caching, protection). Load balancers, gateways, CDNs and sidecars are specialised reverse proxies. Each adds control and an extra hop to secure and keep available.
