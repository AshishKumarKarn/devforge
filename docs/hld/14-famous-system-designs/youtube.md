---
level: Senior
objectives:
  - Design a parallel transcoding pipeline
  - Explain adaptive bitrate streaming
  - Estimate storage, compute and delivery cost
prereqs: [hld/14-famous-system-designs/instagram.md]
related: [hld/14-famous-system-designs/netflix.md, hld/14-famous-system-designs/job-scheduler.md]
refs: [hls, s3-mpu, rfc9111, kafka]
---
# YouTube-like video platform

## Problem statement

Anyone may upload videos of any length and format, and within minutes they should play smoothly worldwide. In contrast to [Netflix](netflix.md), the content is **unpredictable and enormous in number**, and most of it is hardly viewed.

## Functional requirements

- Upload up to several GB, resumable
- Play with adaptive quality, seek
- Metadata, search, views, comments
- Publishing states: private, unlisted, public

## Non-functional requirements

- Start within 1 s (p75), rebuffering under 0.5% of viewing time
- Playable in low quality within 5 minutes, all qualities within an hour
- Originals durable, playback 99.99%

## Assumptions

500 hours uploaded per minute. Original 8 Mbit/s. 100 million DAU × 40 minutes viewing at an average of 3 Mbit/s. All variants together 12 Mbit/s. Peak 2 × average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Uploaded per day | 500 × 1,440 | 720,000 hours |
| Original | 720,000 × 3,600 s × 1 MB/s | 2.6 PB per day |
| Variants | × 1.5 MB/s | 3.9 PB per day |
| Together per year | 6.5 PB × 365 | **2.4 EB** |
| Transcoding | 720,000 h × 4 variants × 1 CPU-hour each | 2.9M core hours/day = **120,000 cores** |
| Simultaneous viewers | 100M × 40 min / 1,440 | 2.8M average |
| Egress | 2.8M × 3 Mbit/s | 8.3 Tbit/s, peak 17 |

**Conclusion**: storage grows by exabytes although the majority is rarely viewed. Tiers (hot, cold) and creating expensive formats *only for popular videos* are essential.

## API design

```text
POST /v1/videos                 { "title", "bytes", "visibility" } -> { "videoId", "uploadUrls": [] }
POST /v1/videos/{id}/complete
GET  /v1/videos/{id}            -> { "status", "manifestUrl", "durationMs" }
POST /v1/playback-events        [ { "videoId", "sessionId", "positionMs", "bufferMs", "bitrate" } ]
```

## Data model

- `videos(video_id, owner_id, title, status, visibility, duration, published_at)`
- `renditions(video_id, codec, height, bitrate, segment_prefix, status)`
- `jobs(job_id, video_id, step, segment, state, attempt, lease_until)`
- `views_hourly(video_id, hour, count)`

## High-level architecture

```mermaid
flowchart LR
    U["creator"] -->|"parts, signed"| RAW[("originals")]
    RAW --> K["event"] --> W["workflow engine"]
    W --> SP["split into segments"]
    SP --> T1["transcode 360p"]
    SP --> T2["transcode 1080p"]
    SP --> AU["audio"]
    SP --> TH["thumbnails, checks"]
    T1 --> PK["package, manifest"]
    T2 --> PK
    AU --> PK
    PK --> OUT[("segments")]
    TH --> PUB["publish"]
    PK --> PUB
    V["viewer"] --> CDN["CDN"] --> SH["regional shield"] --> OUT
    V --> API["video API"]
```

## Component details

### Parallel transcoding

Split at keyframes into segments of e.g. 10 s, so each can be processed independently. A video of one hour becomes 360 segments × 4 variants = 1,440 tasks, and with enough machines it finishes in minutes rather than hours. Failure of one task repeats 10 s of video, not an hour. Output paths are deterministic, so repeats are idempotent.

**Order by benefit**: first 360p for a quick start, then 1080p; AV1 (several times more expensive, smaller) only when views justify it.

### Adaptive streaming

```mermaid
sequenceDiagram
    participant P as Player
    participant C as CDN
    P->>C: master manifest
    C-->>P: list of qualities
    P->>C: segment 1 at 480p
    Note over P: measure throughput, look at buffer
    P->>C: segment 2 at 1080p
    Note over P: network worse
    P->>C: segment 3 at 480p
```

In HLS (RFC 8216) or DASH, the **client** decides for every segment. The server provides only static files, which caches perfectly. Segments with 2 to 6 s: short ones react faster, long ones compress better.

### Counting views

Events → Kafka → deduplication by session → check for bots → hourly aggregate. Display approximate and immediate, payment exact and later.

## Database selection

Metadata: sharded relational, by `video_id`, with a secondary table by owner. Segments: object storage. Views: column store. Search: own index.

## Caching strategy

Segments immutable, with a long life at the CDN. Manifests short for live, long for finished videos. Metadata in Redis. The "long tail" is served from a regional shield instead of every edge location.

## Messaging strategy

Workflow engine or queue with priorities for tasks, Kafka for events. Transcoding tasks last minutes, so leases with heartbeat instead of Kafka consumers.

## Scalability

Workers on interruptible machines with GPU or special chips, scaling by queue age. Fair distribution per creator: one upload of 1,000 videos must not delay others.

## Consistency

The state machine `UPLOADED → PROCESSING → PLAYABLE → COMPLETE` is authoritative. Changing visibility must take effect quickly: the manifest URL is signed and short-lived.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Worker interrupted | lease expires, another takes the segment |
| Defective file | permanent error after 3 attempts, message to the creator |
| CDN region slow | player switches host by measurement |
| Storage tier slow | shield cache, lower quality |

## Security

Isolated decoders (hostile files), content matching against copyright, signed URLs for private videos, DRM where contracts require it, limits per account.

## Monitoring

Start time, rebuffering ratio, errors by device and provider, time to playable, queue age, cost per hour of video, CDN hit ratio.

## Bottlenecks

Computing for transcoding, egress cost, cold videos with several seconds to first byte, sudden viral videos (shield with request collapsing).

## Trade-offs

More variants: better experience, more cost. Early publication in low quality against complete processing. Own CDN pays only at very large scale.

## Possible improvements

Live streaming with shorter segments, quality per scene, peer assistance in companies, automatic subtitles.

## Interview follow-up questions

??? question "How does seeking to minute 47 work?"
    The manifest maps time to segments. The player calculates the number and loads only this segment. No server function is necessary.

??? question "90% of videos are hardly viewed. How do you save money?"
    Keep only few variants, the original in cold storage, create others on demand at the first view. The first viewer receives a lower quality. Decide by views in the last 90 days.

??? question "What changes for live?"
    No parallel processing of the whole, but a continuous stream: ingest (RTMP, SRT or WebRTC), transcoding in real time with redundancy, segments of 1 to 2 s or parts, manifests with a TTL of a second, and request collapsing at the edge, since all viewers want the same segment at the same time.
