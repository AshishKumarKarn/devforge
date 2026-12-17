---
level: Senior
objectives:
  - Design channels with server-side history and search
  - Assign sequence numbers and compute unread state
  - Deliver to channels with 100,000 members
prereqs: [hld/14-famous-system-designs/whatsapp.md]
related: [hld/03-networking/protocols.md, hld/14-famous-system-designs/search-engine.md]
refs: [rfc6455, kafka, es-docs, redis-cluster]
---
# Team chat application

## Problem statement

Chat for companies, similar to Slack or Teams. In contrast to [WhatsApp](whatsapp.md), the **server owns the history**: every device sees everything, search finds messages from years ago, and channels may have 100,000 members. The difficulties are read state, large channels and tenants.

## Functional requirements

- Workspaces, public and private channels, direct messages, threads
- Persistent history, editing, deletion, reactions
- Unread and mention counters, synchronised across devices
- Full-text search, files

## Non-functional requirements

- Delivery p99 below 500 ms to those online
- The same order for all in a channel
- 99.99%; strict separation of tenants
- Retention and export by company policy

## Assumptions

20 million DAU, 50 messages each per day, 10 million simultaneously connected, average 40 members online per message. Message 500 bytes. Peak 5 × average (office hours).

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Messages | 1B / 86,400 | 11,600/s, peak 58,000 |
| Deliveries | × 40 | 463,000/s, peak 2.3M |
| Storage | 1B × 500 B | 500 GB per day, 183 TB per year, × 3 = 550 TB |
| Connections | 10M / 200,000 | 50 gateways, reserve 80 |
| Read-state updates | 20M × 100 per day | 23,000/s |

**Conclusion**: message writes are moderate, and delivery dominates. Read state is updated more often than messages are written.

## API design

```text
POST  /v1/channels/{id}/messages   { "clientMsgId", "text", "threadId": null }  -> { "seq": 48211 }
GET   /v1/channels/{id}/messages?before=48211&limit=50
PUT   /v1/channels/{id}/read       { "seq": 48211 }
GET   /v1/search?q=invoice&in=finance
WS    { type: "message", channelId, seq, ... }   { type: "subscribe", channelIds: [...] }
```

## Data model

| Table | Partition | Sort | Content |
|---|---|---|---|
| `messages` | `channel_id#bucket` | `seq` | author, text, version, deleted |
| `channels` | `channel_id` | | workspace, `last_seq`, type |
| `members` | `channel_id` | `user_id` | role |
| `memberships` | `user_id` | `channel_id` | `last_read_seq`, `mentions`, notification setting |

`bucket = seq / 10,000` limits the partition size of lively channels.

**Unread = `last_seq − last_read_seq`.** No counters per message and member. Only mentions are counted individually.

## High-level architecture

```mermaid
flowchart LR
    C["clients"] <-->|"WebSocket"| G["gateways"]
    C --> API["API"]
    API --> MS["message service"]
    MS --> SEQ["sequencer by channel"]
    MS --> DB[("messages")]
    MS -->|"outbox"| K["Kafka by channel_id"]
    K --> D["dispatcher"] --> PS["pub/sub: channel to gateways"] --> G
    K --> N["mentions, push"]
    K --> IX["indexer"] --> S[("search by workspace")]
    API --> RS["read state"]
```

## Component details

### Order

All messages of a channel need consecutive numbers. Options: atomic counter (`UPDATE channels SET last_seq = last_seq + 1 ... RETURNING`) in the same transaction as the message: simple and gap-free, limited to some hundred messages per second and channel, which people do not exceed. For more: one owner per channel in memory with a lease.

Clients detect **gaps** (they have 48,210 and receive 48,212) and fetch what is missing. Thus WebSocket delivery may be unreliable while the overall result is reliable.

### Large channels

Do not distribute to 100,000 members individually. Each *gateway* subscribes to channels for which it has interested clients. A message goes to at most 80 gateways, which distribute it locally. Clients subscribe only to visible channels, and for others receive a bundled "unread" signal.

### Reconnecting

The client sends `{channelId: lastSeq}` for open channels and receives differences. With more than 500 missing messages it only gets the last page.

## Database selection

Messages: wide column or sharded MySQL/PostgreSQL by channel. Metadata relational. Search in a separate engine.

## Caching strategy

Last 100 messages of active channels in Redis, memberships for permission checks (short TTL plus event on removal), user profiles.

## Messaging strategy

Kafka by `channel_id`, so each consumer sees the order. Pub/sub (Redis or NATS) for transient distribution to gateways.

## Scalability

Shard by workspace for isolation, with large workspaces split by channel. Gateways by connections. Search index per workspace or with routing by workspace.

## Consistency

Strict order in the channel. Read state: `max(old, new)`, therefore idempotent and correct over several devices. Search is a few seconds behind.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Pub/sub loses a message | gap detection loads it |
| Shard of a workspace down | only those customers affected |
| Search down | chat continues, search displays a notice |
| Reconnect storm on Monday 9:00 | scatter, limits for initial loading, snapshot from cache |

## Security

Tenant from the token in every query, row-level security as a second line. Check membership for reading, searching and *files*. Audit and retention. Encryption with customer keys for large customers. Control previews of links against SSRF.

## Monitoring

Send → displayed on synthetic clients, gaps per 1,000 messages, lag of dispatcher and indexer, connection duration, hot channels.

## Bottlenecks

`@channel` in large channels (push storm: limit and confirm), initial loading of users with 2,000 channels, read-state writes (collect for 2 to 5 s at the client).

## Trade-offs

Server history enables search and compliance, and excludes real end-to-end encryption. A gap-free sequence limits channel throughput. Sharding by workspace isolates, but creates uneven shards.

## Possible improvements

Regional data storage by contract, semantic search, shared channels between companies (two tenants, one channel owner).

## Interview follow-up questions

??? question "Why sequence numbers and not timestamps?"
    Timestamps collide and deviate between servers. With numbers the order is unambiguous, gaps are visible, and unread is a subtraction.

??? question "How do typing indicators work?"
    Only via pub/sub, never stored, at most one per 3 s, expiring at the client after 5 s. Off in channels above 100 members.

??? question "A user is removed from a private channel. How quickly does it take effect?"
    The removal event reaches gateways and closes the subscription; caches are invalidated. Reading checks the current membership in the database for private channels. Target under 5 s, as a defined and measured value.
