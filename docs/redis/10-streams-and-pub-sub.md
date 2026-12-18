---
level: Senior
summary: Redis Streams as a durable log with consumer groups, the pending entries list, acknowledgements and claiming abandoned messages with XAUTOCLAIM, all observed on Redis 8.8, trimming, a comparison with Kafka, and pub/sub's fire-and-forget delivery.
objectives:
  - Build a reliable work queue with Redis Streams and consumer groups
  - Recover messages from crashed consumers
  - Choose between streams, lists, pub/sub and Kafka
related: [kafka/03-consumers-groups-and-offsets.md, redis/01-data-structures-and-encodings.md, microservices/05-events-and-messaging.md]
refs: [redis-streams, redis-pubsub]
---
# Streams and pub/sub

## Streams

A stream is an append-only log of entries with ids (`<milliseconds>-<sequence>`), each a small map of fields. Consumer groups give each entry to **one** consumer in the group and track what was delivered but not acknowledged.

```mermaid
sequenceDiagram
    autonumber
    participant P as Producer
    participant S as Stream orders
    participant C1 as Consumer c1
    participant C3 as Consumer c3
    P->>S: XADD orders entry
    C1->>S: XREADGROUP GROUP shipping c1 STREAMS orders >
    S-->>C1: entries 1-0 and 2-0, now pending for c1
    C1->>S: XACK 1-0
    Note over C1: c1 crashes before acknowledging 2-0
    C3->>S: XAUTOCLAIM orders shipping c3 min-idle 1000 ms
    S-->>C3: entry 2-0, delivery count 2
    C3->>S: XACK 2-0
```

```text title="Observed: a consumer group, Redis 8.8.0"
XADD orders 1-0 / 2-0 / 3-0 (order ids 42, 43, 44)
XGROUP CREATE orders shipping 0                               OK
XREADGROUP GROUP shipping c1 COUNT 2 STREAMS orders >         1-0 (42), 2-0 (43)
XACK orders shipping 1-0                                      1
XPENDING orders shipping                                      1 pending: 2-0 owned by c1
XREADGROUP GROUP shipping c2 COUNT 10 STREAMS orders >        3-0 (44)
after 1.1 s, XAUTOCLAIM orders shipping c3 1000 0-0           2-0 and 3-0 move to c3
XPENDING ... detail                                           2-0 c3 delivery count 2;  3-0 c3 delivery count 2
XINFO GROUPS                                                  consumers 3, pending 2, last-delivered 3-0, lag 0
```

- `>` means "entries never delivered to this group". Reading with an id instead re-reads your own pending entries, which is how a restarted consumer recovers its work.
- The **pending entries list** holds delivered, unacknowledged entries with their owner and **delivery count**. A consumer that dies leaves its entries there until another consumer claims them. Use the delivery count to send poison messages to a dead-letter stream after N attempts.
- Delivery is **at least once**: handlers must be idempotent.
- Trim with `XADD ... MAXLEN ~ 1000000` or `MINID`; the `~` lets Redis trim whole internal nodes efficiently. Otherwise the stream grows until memory runs out.

## Streams or Kafka?

| | Redis Streams | Kafka |
|---|---|---|
| storage | memory, bounded by RAM | disk, days to years |
| scale | one key lives on one shard | partitions across brokers |
| ordering | per stream | per partition |
| replay | yes, from any id while retained | yes, by offset |
| operations | you already run Redis | a separate platform |

Streams suit modest-volume work queues and event fan-out where data fits in memory and Redis is already there. High volume, long retention and many consumer teams point to [Kafka](../kafka/index.md).

## Pub/sub

`PUBLISH` delivers a message to the clients subscribed **at that moment** and forgets it. Observed: `PUBLISH news hello` with no subscribers returned **0**, and the message was gone. A subscriber that disconnects misses everything sent meanwhile, and a slow subscriber is disconnected when its output buffer exceeds the pub/sub limit. Use pub/sub for ephemeral signals (cache invalidation hints, live UI updates) and streams for anything that must be processed.

## Engineering scenario

An email worker used `BRPOP` on a list: when a worker crashed after popping a job, the job was lost. Moving to a stream with a consumer group, plus a reaper that ran `XAUTOCLAIM` every minute for entries idle over 5 minutes and moved entries with a delivery count above 5 to `emails:dead`, made every job either sent or visible in the dead-letter stream.

## Common mistakes

- Never acknowledging, so the pending list grows forever.
- No claimer for crashed consumers.
- Untrimmed streams.
- Pub/sub where losing messages is not acceptable.

## Interview questions

??? question "How do consumer groups in Redis Streams handle a crashed consumer?"
    Entries delivered to it stay in the group's pending entries list. Another consumer claims entries idle longer than a threshold with XAUTOCLAIM (or XCLAIM), processes and acknowledges them; the delivery count shows retries.

??? question "What is the difference between pub/sub and streams?"
    Pub/sub pushes each message only to currently connected subscribers and keeps nothing. Streams store entries, support consumer groups with acknowledgements and replay, at the cost of memory and trimming.

## Exercises

1. Write the loop of a consumer that first re-reads its own pending entries (id `0`) on startup, then reads new ones with `>`.
2. At 2,000 entries per second of 500 bytes, how much memory does one day of stream retention need?

## Summary

Streams are an in-memory log with consumer groups, pending lists, acknowledgements and claiming, giving at-least-once processing. Trim them and reap stale entries. Pub/sub is fire-and-forget. Large, long-retained event streams belong in Kafka.
