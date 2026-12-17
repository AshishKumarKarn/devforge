---
level: Intermediate
summary: How content delivery networks cache at the edge, cache keys and Cache-Control, invalidation and versioned URLs, origin shielding and dynamic acceleration.
objectives:
  - Explain how a CDN reduces latency and origin load
  - Configure caching with Cache-Control, cache keys and versioned URLs
  - Choose between push and pull, and design invalidation
related: [hld/00-foundations/04-building-blocks/02-cache-patterns.md, hld/14-famous-system-designs/netflix.md, hld/14-famous-system-designs/youtube.md]
refs: [aws-cdn, cloudfront, rfc9111, mdn-caching, openconnect]
---
# Content delivery networks

## What a CDN does

A **CDN** is a large set of caching reverse proxies (**points of presence**, PoPs) close to users. A user's request is routed (by DNS or anycast) to a nearby PoP; if the PoP has a fresh copy, it answers immediately; otherwise it fetches from the **origin**, stores the response and serves it.

```mermaid
flowchart LR
    U1["user in Chennai"] --> E1["edge PoP Chennai"]
    U2["user in Frankfurt"] --> E2["edge PoP Frankfurt"]
    E1 -->|"miss"| S["regional shield cache"]
    E2 -->|"miss"| S2["regional shield cache"]
    S -->|"miss"| O["origin: S3 bucket or web servers"]
    S2 --> O
```

Benefits:

- **Latency**: round trips of a few milliseconds to the edge instead of 100 to 300 ms across continents, and TLS connections terminated nearby.
- **Origin offload**: with a 95% hit ratio, the origin handles one request in twenty.
- **Absorbing spikes and attacks**: a global network with DDoS protection and a WAF at the edge.

## What to cache, and for how long

Caching is controlled by HTTP headers (RFC 9111):

| Header | Meaning |
|---|---|
| `Cache-Control: public, max-age=31536000, immutable` | anyone may cache it for a year and need not revalidate: for versioned static assets |
| `Cache-Control: public, s-maxage=60, max-age=0` | shared caches (CDN) keep it 60 s; browsers revalidate |
| `Cache-Control: private` or `no-store` | personal or sensitive: no shared caching |
| `ETag` / `Last-Modified` | allow cheap revalidation (`304 Not Modified`) |
| `stale-while-revalidate`, `stale-if-error` | serve a stale copy while refreshing, or when the origin fails |
| `Vary` | which request headers create different variants (for example `Accept-Encoding`) |

**The cache key** (by default URL plus host) decides what counts as "the same" response. Including needless query parameters or headers fragments the cache and lowers the hit ratio; omitting a parameter that changes the response serves the wrong content.

## Invalidation: version instead of purge

| Approach | How | Trade-off |
|---|---|---|
| **Versioned URLs** | `app.3f9a1c.js`, `/v42/logo.png`; new content gets a new URL; old URLs can be cached forever | the best default for assets |
| **Purge or invalidation API** | tell the CDN to drop a path or tag | takes seconds to minutes across all PoPs; may be rate-limited or billed |
| **Short TTLs** | content expires quickly | more origin traffic; always slightly stale |

## Push versus pull

| | Pull (origin pull) | Push |
|---|---|---|
| How content gets there | fetched on the first miss | uploaded to the CDN in advance |
| Good for | websites, APIs, long-tail content | large, predictable files: video libraries, game patches, software releases |
| Example | most CDN configurations | Netflix Open Connect fills its appliances in ISPs during off-peak hours |

## Beyond static files

- **Dynamic acceleration**: even uncacheable requests benefit from TLS termination near the user and optimised, persistent connections from edge to origin.
- **Edge compute**: small functions at the PoP for redirects, A/B assignment, authentication checks, header rewrites.
- **Video streaming**: segments of HLS or DASH streams are ideal CDN objects: immutable and requested by many viewers.

## Engineering scenario

A news site cached article pages for 5 minutes. A breaking story at 20,000 requests per second produced a **thundering herd** at the origin each time the page expired, because hundreds of PoPs missed at once. Enabling an origin shield (one regional cache in front of the origin, so PoPs fetch from it), request collapsing (one origin fetch per object per shield) and `stale-while-revalidate=60` reduced origin traffic for the article to about one request per minute.

## Common mistakes

- Caching personalised responses publicly (one user's page served to another).
- Purging instead of versioning static assets.
- Cache keys that include tracking parameters.
- No shield, so every PoP misses independently.

## Interview questions

??? question "How does a CDN improve performance, and what can you not cache?"
    Edge PoPs near users serve cached responses with low latency and offload the origin, and terminate connections nearby even for dynamic requests. Do not cache personalised or sensitive responses in shared caches unless the key includes what makes them different, safely. **Follow-up:** "How do you deploy a new version of a JavaScript bundle?" Content-hashed file names with year-long immutable caching; the HTML that references them has a short TTL.

??? question "Push or pull CDN?"
    Pull for most web content: simple, on demand. Push for large, predictable content you want in place before demand, such as video catalogues and software releases.

## Exercises

1. Write `Cache-Control` headers for: a product image, a product page, a cart API response, a login page.
2. Estimate origin bandwidth for 10 Gbit/s of edge traffic at 92% and 99% byte hit ratios.

## Summary

CDNs serve content from PoPs near users, cutting latency and origin load and absorbing spikes. Control caching with `Cache-Control`, careful cache keys and versioned URLs; use shields, request collapsing and stale-while-revalidate to protect the origin; push large predictable content.
