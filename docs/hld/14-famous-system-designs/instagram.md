---
level: Senior
objectives:
  - Design a direct upload and processing pipeline for media
  - Estimate CDN and storage costs
  - Reuse a feed architecture without redesigning it
prereqs: [hld/14-famous-system-designs/twitter.md]
related: [hld/14-famous-system-designs/youtube.md, hld/14-famous-system-designs/news-feed.md]
refs: [s3-presign, s3-mpu, rfc9111, kafka]
---
# Instagram-like photo sharing

## Problem statement

Users upload photos and short videos, and others see them quickly, on every device and network. Distribution to followers resembles [Twitter](twitter.md). New here is the **life of a medium**: upload over unstable mobile networks, processing, global delivery, cost.

## Functional requirements

- Upload photos with caption and filter
- Follow, home feed, profile grid
- Like, comment
- Stories with a 24-hour lifetime

## Non-functional requirements

- Image appears in under 300 ms (p75) with a good connection
- Upload survives connection loss
- Confirmed photos are never lost (11 nines of durability as a target for storage)
- Feed may be 10 s behind

## Assumptions

500 million DAU, 100 million photos per day, original 2 MB. Four variants totalling 1 MB. 100 images viewed per user per day at 100 KB average. Peak 2.5 × average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Uploads | 100M / 86,400 | 1,160/s, peak 2,900 |
| Inbound traffic | 1,160 × 2 MB | 2.3 GB/s = 19 Gbit/s |
| Storage | 100M × 3 MB | 300 TB per day, **110 PB per year** |
| Views | 500M × 100 / 86,400 | 579,000/s, peak 1.4M |
| Egress at peak | 1.4M × 100 KB | 145 GB/s = **1.2 Tbit/s** |
| Origin at 98% CDN hits | 2% | 23 Gbit/s |

**Conclusion**: application servers must never see image bytes, in either direction. Egress and storage dominate cost, so format and size of variants are *architectural* decisions: AVIF or WebP with 30% smaller files saves about 350 Gbit/s at peak.

## API design

```text
POST /v1/uploads        { "contentType", "bytes", "sha256" }
200  { "uploadId", "parts": [ { "url": "https://storage...signed" } ], "expiresAt" }
POST /v1/uploads/{id}/complete
POST /v1/posts          Idempotency-Key   { "uploadIds": ["..."], "caption": "..." }   -> 202 PROCESSING
GET  /v1/feed?cursor=...
```

## Data model

| Table | Key | Attributes |
|---|---|---|
| `media` | `media_id` | owner, status, object key, width, height, blurhash, variants |
| `posts` | `post_id` | author, caption, media IDs, status |
| `posts_by_author` | `author_id`, `post_id` desc | for the profile grid |
| `likes` | `post_id`, `user_id` | unique |
| `comments` | `post_id`, `comment_id` | |

Image paths contain a hash of their content: `/{media_id}/{variant}-{hash}.avif`. They are immutable and can be cached for a year.

## High-level architecture

```mermaid
flowchart LR
    C["app"] -->|"1. request"| U["upload service"]
    C -->|"2. bytes, presigned"| O[("object storage: originals")]
    O -->|"3. event"| K["Kafka"]
    K --> P["processing: check, strip EXIF, variants"]
    P --> M["moderation"]
    P --> V[("object storage: variants")]
    M --> PS["post service: PUBLISHED"]
    PS --> FO["fan-out and feed"]
    R["reader"] --> F["feed service"]
    R --> CDN["CDN"] --> SH["origin shield"] --> V
```

## Component details

### Upload

The app compresses locally, requests signed URLs, and loads parts in parallel directly to storage. Each part can be repeated individually. The caption is written while the upload is already running. This *perceived* speed costs nothing.

### Processing

Idempotent, with deterministic output paths, so a repeat overwrites the same content. Steps: verify the type by content, remove location from EXIF, create variants (150, 320, 640, 1080 pixels), compute a blurhash for a preview of 30 bytes, check. The post becomes visible only when the smallest set of variants is ready.

### Delivery

The client selects the variant by screen and network. An *origin shield* bundles misses from all edge locations, so each object is fetched from storage once per region.

### Stories

Same pipeline, separate table with TTL of 24 h, deletion in storage by lifecycle rule. Expiry is checked on reading, as TTL deletion is late.

## Database selection

Metadata: sharded PostgreSQL or wide column by `author_id` or `post_id`. Media: object storage only.

## Caching strategy

CDN for bytes, Redis for feed lists, post metadata and counters. Own profile with read-your-writes.

## Messaging strategy

Kafka for `MediaUploaded`, `MediaReady`, `PostPublished`, `PostDeleted`. Separate processing topics for photos and videos, since durations differ by a factor of 100.

## Scalability

Processing scales with queue age, partly on cheap interruptible machines, because tasks can be repeated. Metadata by shard.

## Consistency

The author sees the post immediately ("being processed"). Followers see it eventually. Counters approximate.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Upload stops | continue from the last part; lifecycle rule deletes incomplete ones after 7 days |
| Processing crashes on a file | 3 attempts, then DLQ and message to the user |
| CDN provider down | second provider by DNS or client list |
| Event lost | a job searches for media in `UPLOADED` older than 10 minutes |

## Security

Signed URLs with size and type limits, processing in isolation without network access (image libraries are a popular target), location data removed, private accounts with signed short-lived CDN URLs, scan against known illegal content.

## Monitoring

Time from pressing "share" to visible, upload abort rate by network, processing duration and DLQ, CDN hit ratio, egress cost per day, time to first image at the client.

## Bottlenecks

Egress cost, hot images (solved by CDN), profile grids of large accounts (cached).

## Trade-offs

Create variants in advance (storage, fast) or on demand (computing on first access, less storage). Proposal: common sizes in advance, rare ones on demand. Keep originals (110 PB a year total) or delete: move to cold storage after 30 days.

## Possible improvements

Perceptual deduplication, per-image quality selection, pre-loading the next images on Wi-Fi.

## Interview follow-up questions

??? question "Why not upload through your own API?"
    19 Gbit/s would occupy application servers, with long-lived connections and duplicate transfers. Signed URLs delegate this to storage, while the API retains control over who may upload what.

??? question "A private account blocks a follower. The image URL is already known to them. What now?"
    Signed URLs expire after minutes. For stricter needs the CDN checks a token at the edge. An already downloaded image cannot be retrieved; state this limit.

??? question "How do you reduce storage cost by 40%?"
    Better codecs, original to cold storage, rarely viewed variants deleted and regenerated on demand, erasure coding instead of replication (already included in managed storage).
