---
level: Senior
priority: critical
objectives:
  - Use one consistent structure for any design problem
  - Recognise which core difficulty each problem is really about
  - Choose the next problem to practise
related: [hld/01-system-design-fundamentals/index.md, hld/15-interview-preparation/index.md, quick-revision/hld/famous-designs.md]
refs: [sre-nalsd, azure-patterns]
---
# 24 famous system designs

## Why these problems

Each one has a **core difficulty** hidden behind familiar product features. If you know it, you can use your time where it counts.

| Design | Core difficulty | Main tools |
|---|---|---|
| [URL shortener](url-shortener.md) | unique short keys, read-heavy | ID ranges, caching, CDN |
| [Rate limiter](rate-limiter.md) | shared state on the hot path | token bucket, atomic scripts |
| [Notification service](notification-service.md) | fan-out over unreliable providers | priority queues, idempotency |
| [News feed](news-feed.md) | ranking within a latency budget | candidate stages, feature store |
| [Twitter](twitter.md) | fan-out with extreme followers | hybrid push and pull |
| [Instagram](instagram.md) | media processing and delivery | direct upload, CDN |
| [WhatsApp](whatsapp.md) | delivery to offline, encrypted devices | connection registry, inbox |
| [Chat application](chat-application.md) | large channels with history and search | sequencing, read state |
| [YouTube](youtube.md) | transcoding and global delivery | segment DAG, adaptive streaming |
| [Netflix](netflix.md) | predictable catalogue, enormous egress | pre-positioned edge caches |
| [Uber](uber.md) | trip state machine and live location | geo cells, saga |
| [Ride matching](ride-matching.md) | assignment under competition | cell index, batch matching, leases |
| [Food delivery](food-delivery.md) | three parties, time estimates | orchestrated saga, ETA |
| [Amazon](amazon.md) | a large shop of many domains | service boundaries, read models |
| [Inventory](inventory.md) | never sell twice, under contention | conditional updates, reservations |
| [Ticket booking](ticket-booking.md) | 500,000 people, 50,000 seats | waiting room, holds |
| [Payment gateway](payment-gateway.md) | exactly one charge despite timeouts | idempotency, state machine, reconciliation |
| [Banking](banking.md) | money must never appear or vanish | double-entry ledger |
| [Google Drive](google-drive.md) | permissions and shared editing | relationship checks, operation log |
| [Dropbox](dropbox.md) | synchronization with little traffic | chunks, hashes, cursor |
| [Search engine](search-engine.md) | low latency across thousands of shards | inverted index, scatter-gather |
| [Web crawler](web-crawler.md) | politeness and an infinite web | URL frontier, deduplication |
| [Job scheduler](job-scheduler.md) | on time, once, despite failures | leases, fencing |
| [Real-time analytics](realtime-analytics.md) | late data and high cardinality | stream windows, column store |

## How to read the designs

- **Assumptions** are invented for the exercise, so that the calculations can be checked.
- Architectures are **proposals for an interview**. A *Documented fact* box marks what a company has published, with the source in the references.
- Try 25 minutes yourself before reading.

## Suggested order

```mermaid
flowchart LR
    A["1. URL shortener, rate limiter"] --> B["2. Twitter, chat, notifications"] --> C["3. Inventory, tickets, payment"] --> D["4. YouTube, Dropbox, ride matching"] --> E["5. Search, scheduler, analytics, banking"]
```

## Patterns that recur

| Situation | Pattern | Seen in |
|---|---|---|
| Many reads of few items | cache and CDN | URL shortener, Netflix |
| One write, many recipients | fan-out on write, pull for the extremes | Twitter, notifications |
| Scarce item, many bidders | reserve with expiry, conditional update | tickets, inventory, matching |
| External party with unknown result | idempotency key, status query, reconciliation | payment, notifications |
| Large files | direct upload, object storage, asynchronous processing | YouTube, Instagram, Dropbox |
| Order within a group | partition by group, sequence number | chat, banking |
| Who is nearby? | geo cells | Uber, ride matching, food delivery |

## Common mistakes

- Describing a memorised architecture without reference to the stated numbers.
- Forgetting the failure of the part you have just added.
- Covering everything superficially instead of two areas in depth.
