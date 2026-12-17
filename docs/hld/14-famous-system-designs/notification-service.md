---
level: Senior
objectives:
  - Fan out to push, SMS, e-mail and in-app channels
  - Isolate urgent messages from campaigns
  - Handle providers with uncertain results
prereqs: [hld/08-messaging/delivery-semantics.md]
related: [hld/11-reliability-patterns/index.md, hld/14-famous-system-designs/news-feed.md]
refs: [apns, fcm, aws-queue, stripe-idem, kafka]
---
# Notification service

## Problem statement

Internal teams want to notify users by push, SMS, email and in-app. The service must respect preferences, avoid duplicates, and deliver a one-time code within seconds **while** a campaign to 50 million people is running.

## Functional requirements

- Send to a user or segment, immediately or scheduled
- Templates with languages, preferences, quiet hours, frequency caps
- Channel selection with fallback (push, then SMS)
- Status tracking

## Non-functional requirements

- Transactional: p99 below 5 s to handover to the provider, 99.95% accepted
- Campaigns: 50 million within 1 hour
- No accepted message is lost; duplicates rare

## Assumptions

300 million users, 1 billion notifications per day, 80% push, 15% email, 5% SMS. Peak 10 × average. 2 KB per notification with status.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Average | 1B / 86,400 | 11,600/s |
| Peak | × 10 | 116,000/s |
| Campaign | 50M / 3,600 | 13,900/s |
| Push connections | 116,000 × 0.8 × 0.1 s latency | 9,300 open requests; with HTTP/2 about 100 connections at ~100 streams |
| Storage | 1B × 2 KB | 2 TB per day, 60 TB for 30 days |
| SMS cost | 50M per day × $0.01 | **$500,000 per day** |

**Conclusion**: money, not technology, limits SMS. The design needs budgets and approval for this channel.

## API design

```text
POST /v1/notifications     Idempotency-Key: order-91-shipped
{ "userId": "42", "type": "ORDER_SHIPPED", "priority": "transactional",
  "params": { "orderId": "91" }, "expiresAt": "..." }
202 { "id": "n-7f..." }

POST /v1/campaigns   { "segmentId": "...", "templateId": "...", "startAt": "...", "ratePerSecond": 15000 }
PUT  /v1/users/42/preferences
```

Callers state *type*, not channel. The service decides on the channel, or every team builds its own rules.

## Data model

| Table | Key | Content |
|---|---|---|
| `preferences` | `user_id` | by type and channel, quiet hours, time zone |
| `devices` | `user_id`, `device_id` | token, platform, last activity |
| `templates` | `id`, `version`, `locale` | content |
| `notifications` | `user_id`, `created_at#id` | status, attempts, provider ID; TTL 30 days |
| `dedupe` | `idempotency_key` | notification ID; TTL 7 days |

## High-level architecture

```mermaid
flowchart LR
    S["services"] --> API["ingest API"]
    CP["campaign planner"] --> KL
    API --> KH["topic: transactional"]
    API --> KL["topic: bulk"]
    KH --> O1["orchestrator: preferences, template, dedupe"]
    KL --> O2["orchestrator pool, bulk"]
    O1 --> Q["queues by channel and priority"]
    O2 --> Q
    Q --> PW["push workers"] --> AP["APNs, FCM"]
    Q --> EW["e-mail workers"] --> ES["e-mail provider"]
    Q --> SW["SMS workers"] --> SP["SMS providers A, B"]
    AP -. "result, invalid token" .-> F["feedback"]
    ES -. "bounce, webhook" .-> F
    F --> DB[("status, devices")]
```

## Component details

### Separate priorities

**Physically separate** topics, queues and workers for transactional and bulk. A shared queue with a priority field does not help once the workers are busy with a campaign. Reserve part of the provider's quota for transactional messages.

### Sending and uncertainty

A timeout at the provider means unknown. If the provider supports idempotency keys, use them. Otherwise decide by type: security codes are repeated (a duplicate is harmless), advertising is not.

!!! info "Documented fact"
    Apple describes APNs as a best-effort service that may reorder notifications. It can store a notification for an offline device for up to 30 days depending on `apns-expiration`, and the payload is limited to 4 KB for regular notifications. So push is a *hint*: the app must fetch the true state from the server.

### Campaigns

Split the segment into portions of 1,000 users, each a task with its own progress. Pausing means that no new portions start. Scatter by time zone, and limit the speed: not because of your own system, but because all recipients open the app and hit the *backend*.

### Frequency caps

A counter per user and day in Redis. Combine similar events ("Asha and 12 others liked..."): wait 60 s in a window, then send one message.

## Database selection

Key-value or wide column for notifications (key access, high write rate, TTL). PostgreSQL for templates, campaigns and configuration. Object storage for segment lists.

## Caching strategy

Preferences and devices in Redis with event-based invalidation: an opt-out must take effect quickly. Templates in process memory, keyed by version.

## Messaging strategy

Kafka for acceptance and distribution, partitioned by `user_id`, so that frequency and order per user work. Delayed retries in separate topics. DLQ by channel.

## Scalability

Workers scale by queue age. The limits are provider quotas, so workers have a distributed rate limiter. Several SMS providers with routing by country, price and success rate.

## Consistency

At least once from acceptance to provider, with deduplication by `notification_id + channel`. Status is eventual, since some webhooks come hours later.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Provider down | breaker opens, switch to B, or pause until `expiresAt` |
| Code is late | expires after 5 min; do not send it any more |
| Token invalid | delete the device on feedback |
| Wrong campaign started | stop button, staged start with 1% |
| Worker dies after sending | possibly a duplicate; store the send attempt beforehand |

## Security

Internal callers authenticated and authorised by type. No sensitive content in push texts (lock screen). SMS pumping fraud: limits by number range and country. Signed unsubscribe links. Verify webhooks.

## Monitoring

Time from acceptance to handover by type, success by provider and country, age of the oldest message, opt-out rate, SMS costs per hour, conversion of login codes (the best end-to-end signal).

## Bottlenecks

Provider quotas, hot preferences during campaigns (load in bulk by portion), status writes (batch).

## Trade-offs

Duplicates or losses by type. Central rules against freedom for teams. Detailed status costs 60 TB a month; sampling for advertising reduces it.

## Possible improvements

Learned sending time, per-user channel selection, an in-app inbox as a reliable base, a preview and test environment for templates.

## Interview follow-up questions

??? question "How do you guarantee that a user receives a code exactly once?"
    I cannot: the network and provider are outside my control. I guarantee at-least-once handover, the same code within its validity (so duplicates are harmless) and expiry.

??? question "The campaign breaks the app's backend. What did you overlook?"
    The *consequences* of sending: 50 million notifications with 5% opening within minutes. Limit the rate by backend capacity, warm caches with the linked content, and agree on campaigns in advance.

??? question "How are quiet hours implemented?"
    The orchestrator calculates the next permitted time in the user's zone and puts the message into delayed storage (table by due minute, or a delay queue). On wake-up, check preferences and relevance again.
