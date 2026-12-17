---
level: Senior
priority: critical
objectives:
  - Recall the core idea of all 24 designs in one sitting
  - Have the decisive numbers and trade-off ready for each
related: [hld/14-famous-system-designs/index.md, hld/15-interview-preparation/questions-and-mocks.md]
refs: [sre-nalsd]
---
# 24 designs on one page

For each design: the **core difficulty**, the **key decisions**, and the **one trade-off** to say out loud. Click through for the full walkthrough.

| Design | Core difficulty | Key decisions | Trade-off to state |
|---|---|---|---|
| [URL shortener](../../hld/14-famous-system-designs/url-shortener.md) | keys without coordination | ID ranges + permutation, 7 base-62 chars, cache + edge, 302 | 302 costs load but keeps analytics |
| [Rate limiter](../../hld/14-famous-system-designs/rate-limiter.md) | shared state on every request | token bucket in Redis Lua, local rejection, leases, fail-open policy | accuracy vs latency and availability |
| [Notifications](../../hld/14-famous-system-designs/notification-service.md) | fan-out to unreliable providers | separate transactional and bulk paths, idempotency per channel, provider failover | duplicates vs losses by type |
| [News feed](../../hld/14-famous-system-designs/news-feed.md) | ranking in 300 ms | candidate funnel, feature store, session lists for pagination | quality vs compute cost |
| [Twitter](../../hld/14-famous-system-designs/twitter.md) | celebrity fan-out | push for normal authors, pull and merge for large ones, IDs only in timelines | two code paths for both extremes |
| [Instagram](../../hld/14-famous-system-designs/instagram.md) | media at 1 Tbit/s | presigned direct upload, async variants, immutable URLs on CDN | pre-generated variants vs on-demand |
| [WhatsApp](../../hld/14-famous-system-designs/whatsapp.md) | offline, encrypted devices | durable-then-ack, inbox per device, delete after delivery, session registry | E2EE vs server features |
| [Chat app](../../hld/14-famous-system-designs/chat-application.md) | large channels with history | per-channel sequence, gap detection, gateway subscriptions, unread = last − read | gap-free order limits channel throughput |
| [YouTube](../../hld/14-famous-system-designs/youtube.md) | transcoding and egress | segment-parallel DAG, ABR via HLS/DASH, tiering of cold videos | variants vs storage cost |
| [Netflix](../../hld/14-famous-system-designs/netflix.md) | 125 Tbit/s egress | pre-positioned caches filled at night, control/data plane split, client steering | own CDN vs commercial |
| [Uber](../../hld/14-famous-system-designs/uber.md) | trip lifecycle + live location | state machine with conditional updates, in-memory geo index, city cells, saga with payment | locations in memory are lossy, and that's fine |
| [Ride matching](../../hld/14-famous-system-designs/ride-matching.md) | assignment under competition | H3 cells, ETA on top candidates, batch assignment, offer leases | batch quality vs waiting window |
| [Food delivery](../../hld/14-famous-system-designs/food-delivery.md) | three parties, timing | orchestrated saga, dispatch at ready time, ETA components | early dispatch vs courier waiting |
| [Amazon](../../hld/14-famous-system-designs/amazon.md) | many domains, sale-day peaks | read models for product pages, checkout reservations, degrade non-critical | stale pages vs authoritative checkout |
| [Inventory](../../hld/14-famous-system-designs/inventory.md) | never oversell | conditional update + CHECK constraint, expiry, hot-item splitting or Redis gate | reserve at cart vs checkout |
| [Ticket booking](../../hld/14-famous-system-designs/ticket-booking.md) | 10× demand over supply | waiting room tokens, all-or-nothing holds, PK on tickets | fairness vs user patience |
| [Payment gateway](../../hld/14-famous-system-designs/payment-gateway.md) | one charge despite timeouts | idempotency table, UNKNOWN state, status queries, reconciliation | void unknowns vs lost sales |
| [Banking](../../hld/14-famous-system-designs/banking.md) | money conservation | double-entry, balance + entries in one transaction, reversals only, suspense accounts | single-shard simplicity vs placement |
| [Google Drive](../../hld/14-famous-system-designs/google-drive.md) | permissions at 2M checks/s | relation-based authorisation (Zanzibar-style), consistency tokens, fail closed | inheritance convenience vs evaluation cost |
| [Dropbox](../../hld/14-famous-system-designs/dropbox.md) | sync with minimal transfer | content-defined chunks, hash dedup, journal cursor, conflicted copies | chunk size vs metadata |
| [Search engine](../../hld/14-famous-system-designs/search-engine.md) | fan-out over 600 shards | document partitioning, tiers, hedging, base + fresh index | partial results vs completeness |
| [Web crawler](../../hld/14-famous-system-designs/web-crawler.md) | politeness, infinite web | front/back queues, partition by host, robots cache, URL normalisation + seen set | freshness vs coverage |
| [Job scheduler](../../hld/14-famous-system-designs/job-scheduler.md) | on time, once | partition leases, unique (job, time) run, worker leases + fencing | short leases vs false expiry |
| [Real-time analytics](../../hld/14-famous-system-designs/realtime-analytics.md) | late data, cardinality | event-time windows + watermarks, sketches, column store, batch correction | freshness vs accuracy |

## Patterns that solve most of them

1. **Idempotency key + unique constraint** whenever a client or network can repeat.
2. **Conditional update** (`WHERE state = ? AND version = ?`) for state machines and scarce resources.
3. **Outbox** whenever a database change must produce an event.
4. **Partition by the entity that needs order** (conversation, account, driver, host).
5. **Precompute for reads**, but keep a pull path for the extremes.
6. **Leases with fencing** for ownership that must move on failure.
7. **Reconciliation** as the final safety net for everything involving external parties.
