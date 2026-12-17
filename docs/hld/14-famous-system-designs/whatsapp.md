---
level: Staff
objectives:
  - Deliver messages to online and offline devices without loss
  - Explain what end-to-end encryption changes in the architecture
  - Design receipts, ordering and multi-device support
prereqs: [hld/03-networking/protocols.md, hld/08-messaging/delivery-semantics.md]
related: [hld/14-famous-system-designs/chat-application.md, hld/14-famous-system-designs/notification-service.md]
refs: [signal, wa-e2e, rfc6455, fcm, apns]
---
# WhatsApp-like messenger

## Problem statement

Transfer private messages between phones that are often offline, quickly, without loss and **unreadable for the server**. Therefore the server is mainly a *store-and-forward* system: it keeps a message only until all recipient devices have it.

## Functional requirements

- One-to-one and group messages (up to 1,000 members), media
- Receipts: sent, delivered, read
- Presence and "typing"
- Several devices per account

## Non-functional requirements

- p95 below 500 ms if both are online
- No acknowledged message is lost, no duplicates visible
- Order per conversation
- 99.99% available; content encrypted end to end

## Assumptions

1 billion DAU, 40 messages sent each per day, average 2.5 recipient devices. 1 KB encrypted message with metadata. 300 million simultaneously connected. Peak 2 × average. 20% of deliveries wait for offline devices, 6 hours on average.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Messages | 40B / 86,400 | 463,000/s, peak 926,000 |
| Deliveries | × 2.5 | 1.16M/s, peak 2.3M |
| Connections | 300M / 500,000 per server | **600 gateways**, with reserve 900 |
| Offline store | 100B × 20% × 1 KB × 6/24 | **5 TB**, × 3 = 15 TB |
| If all were kept for ever | 100B × 1 KB | 100 TB per day |

**Conclusion**: deletion after delivery reduces storage from growing 36 PB a year to a constant 15 TB. The connection layer is the largest part of the system.

## API design

A binary protocol over a long-lived connection, here in readable form:

```text
-> SEND      { clientMsgId, conversationId, envelopes: [ {deviceId, ciphertext} ] }
<- ACK       { clientMsgId, serverTs }              one tick
<- DELIVER   { msgId, fromDevice, ciphertext }
-> RECEIVED  { msgId }                              two ticks at the sender
-> READ      { conversationId, upToMsgId }
```

HTTP for registration, key directory and media.

## Data model

| Store | Key | Content |
|---|---|---|
| `inbox` | `device_id`, `msg_id` | ciphertext, sender, expiry 30 days |
| `sessions` (memory) | `device_id` | gateway, connection, last heartbeat |
| `devices` | `user_id`, `device_id` | public keys, push token |
| `prekeys` | `device_id` | single-use public keys |
| `groups` | `group_id` | members, version |

## High-level architecture

```mermaid
flowchart LR
    A["sender's phone"] <--> G1["gateway 17"]
    G1 --> R["router"]
    R --> I[("inbox by device")]
    R --> S[("session registry")]
    R --> G2["gateway 203"] <--> B["recipient, online"]
    R --> P["push: APNs, FCM"] -. "wakes" .-> C["recipient, offline"]
    A -- "encrypted media" --> O[("object storage")]
    A --> KD["key directory"]
    GS["group service"] --> R
```

## Component details

### Delivery

```mermaid
sequenceDiagram
    participant A as Sender
    participant R as Router
    participant I as Inbox
    participant B as Recipient device
    A->>R: SEND, clientMsgId
    R->>I: write durably, idempotent by clientMsgId
    R-->>A: ACK
    R->>B: DELIVER, if connected
    B->>B: decrypt, store locally
    B-->>R: RECEIVED
    R->>I: delete
    R-->>A: delivered
```

**First durable, then ACK, then deliver.** If the connection breaks anywhere, one side repeats, and IDs remove duplicates. On connecting, the device fetches its entire inbox in order.

### End-to-end encryption

!!! info "Documented fact"
    WhatsApp states that it uses end-to-end encryption based on the Signal protocol. Signal publishes the specifications: X3DH and PQXDH for agreeing on keys, Double Ratchet for a new key per message, and Sesame for several devices.

Consequences for the architecture:

- A message is encrypted **per recipient device**. In groups, *sender keys* are distributed once, after which one ciphertext suffices for all, and the server copies it.
- The server cannot search, filter for spam by content, or provide history to a new device. History transfer runs between devices.
- **Metadata** (who, when, with whom) remains visible. State this limit.

### Groups

With 1,000 members and 1.5 devices each, one message means 1,500 inbox writes. This is fan-out on write, limited by the maximum group size. That limit is an architecture decision.

### Presence

Only in memory, with a heartbeat. Distribute changes only to those who have the chat open *right now*, and not to all contacts.

## Database selection

The inbox is a queue per device with deletion. In LSM databases this produces many tombstones. Remedies: partition by device and day, or a store specialised in queues, or keep recent messages in replicated memory and write only undelivered ones to disk.

## Caching strategy

Session registry in memory, replicated, rebuildable. Group membership is cached with version.

## Messaging strategy

Between gateway and router direct RPC because of latency. Kafka only for secondary matters (statistics, abuse signals). The inbox is the durable queue.

## Scalability

Inbox and sessions partitioned by `device_id`. Gateways scale by connections. Regional cells with the user's home region.

## Consistency

Order per conversation: the sender assigns consecutive numbers, and the recipient sorts and recognises gaps. Global order is unnecessary. Receipts are eventual and idempotent ("read up to").

## Failure scenarios

| Failure | Reaction |
|---|---|
| Gateway with 500,000 connections dies | clients reconnect with scatter; inbox contains everything |
| Registry stale | delivery fails, message stays in the inbox, push |
| ACK lost | sender repeats with the same `clientMsgId` |
| Recipient offline for 30 days | expiry, sender sees one tick |
| Region fails | the replica region takes over the inbox; possible duplicates are recognised |

## Security

Security codes for verifying keys, notification of key change, rate limits against mass messages, limit on forwarding, protection of the key directory (transparency log) so the server cannot secretly insert a foreign key.

## Monitoring

Send → ACK and send → delivered (p50, p95) by region, connections and reconnect rate, age of the inbox, push success, rate of undecryptable messages.

## Bottlenecks

Reconnect storms, large groups, key directory at mass device changes, prekeys running out.

## Trade-offs

E2E encryption against server functions (search, history, moderation). Delivery per device against storage. Push notifications reveal time and provider.

## Possible improvements

Encrypted backup with a user key, proxies for restrictive networks, calls through relay servers.

## Interview follow-up questions

??? question "How do you guarantee no loss?"
    Every handover is confirmed only after durable storage, and the previous holder keeps its copy until then: phone until ACK, server until RECEIVED. Repetition plus deduplication by ID.

??? question "How does a gateway find the recipient's gateway?"
    The session registry maps the device to a gateway, with a TTL extended by heartbeats. A stale entry does no harm, because the inbox is the source of truth.

??? question "Why not Kafka with a topic per user?"
    Billions of topics or partitions are not feasible, and individual deletion after confirmation does not fit the log model.

??? question "How would you add server-side spam protection?"
    By metadata and behaviour: rate, share of unknown recipients, block and report rate, account age. Content only if a user reports it, in which case their device sends the decrypted messages.
