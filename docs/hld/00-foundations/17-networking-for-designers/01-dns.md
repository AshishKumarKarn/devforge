---
level: Intermediate
summary: How a name is resolved through recursive resolvers and authoritative servers, record types, TTLs and caching, and DNS-based routing and failover.
objectives:
  - Trace a DNS resolution from stub resolver to authoritative server
  - Choose record types and TTLs for services, failover and migrations
  - Use DNS for geographic and latency-based routing, and know its limits
related: [hld/03-networking/index.md, hld/00-foundations/04-building-blocks/08-cdn.md, hld/00-foundations/04-building-blocks/07-api-gateway-and-service-discovery.md]
refs: [rfc1034, rfc1035, rfc8484, route53-routing]
---
# DNS

## What it does

DNS translates names (`api.example.com`) into addresses and other records. It is a **hierarchical, distributed and heavily cached** database: no single server knows every name, and most lookups are answered from a cache without reaching the authoritative servers at all.

## Resolution step by step

```mermaid
sequenceDiagram
    participant A as App (stub resolver)
    participant R as Recursive resolver (ISP, 8.8.8.8, 1.1.1.1, VPC resolver)
    participant Root as Root server
    participant TLD as .com TLD server
    participant Auth as example.com authoritative
    A->>R: api.example.com?
    R->>Root: api.example.com?
    Root-->>R: ask the .com servers
    R->>TLD: api.example.com?
    TLD-->>R: ask ns1.example-dns.net
    R->>Auth: api.example.com?
    Auth-->>R: A 203.0.113.10, TTL 60
    R-->>A: 203.0.113.10 (cached by resolver and OS for 60 s)
```

1. The application's **stub resolver** (in the OS or language runtime) asks a **recursive resolver**.
2. On a cache miss, the recursive resolver walks the hierarchy: root servers point to the top-level-domain servers, which point to the domain's **authoritative** name servers.
3. The answer is cached at every level for its **TTL**: in the recursive resolver, the operating system, the browser and the language runtime (the JVM has its own DNS cache, controlled by `networkaddress.cache.ttl`).

DNS traditionally uses UDP on port 53 (TCP for large responses); DNS over HTTPS (RFC 8484) and over TLS encrypt the queries.

## Record types

| Record | Maps | Use |
|---|---|---|
| **A / AAAA** | name → IPv4 / IPv6 address | the basic lookup |
| **CNAME** | name → another name | point `www` or `api` at a load balancer or CDN name; not allowed at the zone apex |
| **ALIAS / ANAME** (provider-specific) | apex name → another name, resolved by the provider | `example.com` pointing at a load balancer |
| **NS** | zone → its authoritative servers | delegation |
| **MX** | domain → mail servers | email |
| **TXT** | name → text | domain verification, SPF, DKIM |
| **SRV** | service → host and port | service discovery in some systems |
| **CAA** | domain → which CAs may issue certificates | certificate security |

## TTLs: the main design lever

| TTL | Effect |
|---|---|
| Long (hours, days) | fewer queries, faster lookups, resilient to DNS provider outages; **changes propagate slowly** |
| Short (30 to 60 s) | fast failover and migrations; more queries; some clients ignore short TTLs and cache longer |

**Before a migration**, lower the TTL well in advance (at least one old TTL earlier), switch, then raise it again. Remember that DNS changes never take effect instantly everywhere: some caches and long-lived connections keep using old addresses.

The JVM caches lookups too. In OpenJDK, when the property is not set, successful lookups are cached for 30 seconds, but some base images and older configurations set it to cache forever. For services that follow DNS-based failover, set it explicitly:

```java
// at startup, before the first lookup (or in the java.security file)
java.security.Security.setProperty("networkaddress.cache.ttl", "30");          // successful lookups
java.security.Security.setProperty("networkaddress.cache.negative.ttl", "5");  // failed lookups

for (InetAddress address : InetAddress.getAllByName("api.example.com")) {
    System.out.println(address.getHostAddress());    // every A/AAAA record, as resolved through the OS
}
```

Connection pools hold connections to old addresses after DNS changes, so also give pooled connections a **maximum lifetime** (minutes), so clients re-resolve eventually.

## DNS-based routing

Authoritative DNS can return **different answers to different clients**:

| Policy | Answer based on | Use |
|---|---|---|
| Weighted | configured weights | gradual migrations, A/B splits |
| Latency-based | measured latency from the resolver's region | send users to the closest region |
| Geolocation / geoproximity | client location | data residency, regional content |
| Failover | health checks | active-passive regions |
| Multivalue | several healthy addresses | simple client-side balancing |

**Limits**: the decision is based on the **resolver's** location, not the user's (unless the resolver sends the EDNS Client Subnet extension); TTL caching delays failover; and clients that hold connections open do not re-resolve. That is why global systems often combine DNS routing with **anycast** (the same IP address announced from many locations, routed by BGP to the nearest), as CDNs and public resolvers do.

## Engineering scenario

A company failed over from its primary region with a DNS change, expecting 60 seconds of disruption. Most web traffic moved within two minutes, but a partner's Java batch system kept calling the old region for hours: its JVM cached DNS results with a long TTL setting, and it reused pooled connections indefinitely. The runbook now includes a connection maximum lifetime in client guidance, partners' DNS cache settings, and a check of traffic still arriving at the old region.

## Common mistakes

- Expecting DNS changes to apply instantly.
- Long TTLs on records you may need to fail over.
- CNAME at the zone apex.
- One DNS provider with no fallback for critical domains.

## Interview questions

??? question "What happens when you type a URL into a browser? (DNS part)"
    The browser and OS check their caches; on a miss the stub resolver asks a recursive resolver, which (if it has not cached the answer) queries a root server, the TLD server and the domain's authoritative server, caching each answer for its TTL, and returns the address. **Follow-up:** "How would you route users to the nearest region?" Latency-based or geolocation DNS records, or anycast.

??? question "Why is DNS failover slow, and how do you speed it up?"
    Resolvers and clients cache answers for the TTL, and some clients cache longer or keep connections open. Use short TTLs on failover records, health-checked routing, connection lifetimes, and anycast or global load balancers for faster switching.

## Exercises

1. Plan a DNS migration from one load balancer to another with zero downtime.
2. Explain why `dig` returns a different answer from your laptop and from a server in another region.

## Summary

DNS resolves names through a cached hierarchy of recursive and authoritative servers. TTLs trade propagation speed for efficiency; routing policies return answers per region, latency or health, limited by caching and resolver location; anycast complements it for fast, global routing.
