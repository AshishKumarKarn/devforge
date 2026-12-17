---
level: Senior
priority: critical
summary: Idempotency keys, request fingerprints, concurrent duplicates, storing responses atomically with side effects, and idempotent consumers.
objectives:
  - Explain why retries require idempotent operations
  - Implement idempotency keys, including concurrent duplicates and mismatched payloads
  - Make message consumers idempotent with deduplication tables and natural keys
related: [hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md, hld/08-messaging/delivery-semantics.md, hld/14-famous-system-designs/payment-gateway.md]
refs: [stripe-idem, aws-idem, idem-header, ddia]
---
# Idempotency

## Why this matters

A timeout does not say whether the operation happened (see [partial failures](../05-distributed-fundamentals/04-partial-failures-and-system-models.md)). Retrying is therefore safe only if doing the operation twice has the same effect as doing it once: the operation must be **idempotent**. Message brokers deliver at least once, so consumers face the same problem.

| Naturally idempotent | Not idempotent |
|---|---|
| `PUT /users/7 {name}`, `DELETE /orders/9` | `POST /payments`, `POST /orders` |
| `SET balance = 100` | `SET balance = balance - 10` |
| "mark order 9 shipped" | "send an email", "increment a counter" |

## Idempotency keys

The client generates a unique key (a UUID) **per logical operation** and sends it with every attempt, for example in an `Idempotency-Key` header, as Stripe does and an IETF draft standardises. The server remembers the key and the result.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Payments API
    participant K as Idempotency store
    C->>S: POST /payments, key k1
    S->>K: insert k1 as IN_PROGRESS (unique)
    S->>S: charge card
    S->>K: k1 = COMPLETED, response 201
    S--xC: response lost (timeout)
    C->>S: retry POST /payments, key k1
    S->>K: lookup k1, COMPLETED
    S-->>C: replay stored 201, no second charge
```

Details that matter:

1. **Concurrent duplicates**: a retry can arrive while the first attempt is still running. Insert the key with a **unique constraint** as `IN_PROGRESS` before doing the work; a second request sees the conflict and gets 409 (try later) instead of running in parallel.
2. **Same key, different request**: store a fingerprint (hash) of the request; a reused key with a different body is a client bug: return 422.
3. **Atomicity with the side effect**: if the result is stored in the same database transaction as the business change (the order row and the key row), a crash cannot leave one without the other. When the side effect is external (a card network), record progress in steps and make the external call itself idempotent by passing the key downstream.
4. **Scope and expiry**: keys are scoped per client or account and kept for a defined period (Stripe documents keys being removed after they are at least 24 hours old).
5. **Which results to store**: successes and deterministic failures; do not cache transient 5xx results, so the retry can succeed.

```java title="IdempotencyDemo.java"
import java.util.*;

public class IdempotencyDemo {
    enum Status { IN_PROGRESS, COMPLETED }
    record Entry(String fingerprint, Status status, String response) {}

    static final Map<String, Entry> keys = new HashMap<>();   // in production: a table with a unique key
    static int charges = 0;

    static String handle(String key, String body, boolean crashBeforeReply) {
        String fp = Integer.toHexString(body.hashCode());
        Entry existing = keys.putIfAbsent(key, new Entry(fp, Status.IN_PROGRESS, null));
        if (existing != null) {
            if (!existing.fingerprint().equals(fp)) return "422 key reused with a different request";
            if (existing.status() == Status.IN_PROGRESS) return "409 original request still in progress";
            return existing.response() + " (replayed)";
        }
        if (crashBeforeReply && body.contains("slow")) return "(still processing)";  // simulate a concurrent retry
        charges++;
        String response = "201 payment p-" + charges + " created";
        keys.put(key, new Entry(fp, Status.COMPLETED, response));  // same transaction as the charge record
        return crashBeforeReply ? "(response lost)" : response;
    }

    public static void main(String[] args) {
        System.out.println("attempt 1: " + handle("k1", "{amount: 50}", true));
        System.out.println("retry:     " + handle("k1", "{amount: 50}", false));
        System.out.println("retry:     " + handle("k1", "{amount: 50}", false));
        System.out.println("misuse:    " + handle("k1", "{amount: 500}", false));
        System.out.println("slow call: " + handle("k2", "{amount: 20, slow}", true));
        System.out.println("duplicate: " + handle("k2", "{amount: 20, slow}", false));
        System.out.println("card charged " + charges + " time(s)");
    }
}
```

```text title="Output"
attempt 1: (response lost)
retry:     201 payment p-1 created (replayed)
retry:     201 payment p-1 created (replayed)
misuse:    422 key reused with a different request
slow call: (still processing)
duplicate: 409 original request still in progress
card charged 1 time(s)
```

## Idempotent consumers

For at-least-once messaging, give each message a unique ID and make processing idempotent:

| Technique | How |
|---|---|
| **Deduplication table** | in the same transaction as the effect: `INSERT INTO processed(message_id)`; a duplicate violates the key and the transaction is skipped |
| **Natural keys and upserts** | `INSERT ... ON CONFLICT (order_id) DO NOTHING`; the business key prevents duplicates |
| **Version or offset checks** | apply an update only if its version is newer than the stored one; makes reordering harmless too |
| **Conditional writes** | DynamoDB condition expressions, compare-and-set |

The key insight from DDIA's discussion of end-to-end correctness: deduplication inside one component (TCP, a broker's exactly-once mode) does not protect the **whole path**. The operation ID must be created at the **origin** (the client) and carried end to end to the system of record.

## Engineering scenario

A mobile app retried `POST /orders` on network errors. On flaky connections, about 0.3% of orders were duplicated, each one shipped and charged twice. The app now generates a UUID when the user taps "Place order" and sends it on every attempt; the server stores it in a unique column of the orders table, inside the same transaction that creates the order, and returns the existing order on conflict. Duplicates fell to zero; support tickets about double charges disappeared.

## Common mistakes

- Generating the idempotency key on the server, or per attempt.
- Check-then-insert without a unique constraint (two concurrent requests both pass the check).
- Storing the key in a different system from the business change, without handling the gap.
- Caching transient failures under the key.

## Interview questions

??? question "How do you make a payment API safe to retry?"
    Require a client-generated idempotency key per payment; insert it with a unique constraint before processing, store the response with the result atomically, replay it for retries, reject the key with a different payload, return a conflict for concurrent duplicates, and pass the key to the payment processor. **Follow-up:** "How long do you keep keys?" Longer than any client retry window, for example 24 hours or more, then expire them.

??? question "How do you make a Kafka consumer idempotent?"
    Deduplicate by message or business key in the same transaction as the effect (a processed-IDs table or an upsert), or apply updates conditionally by version so duplicates and reordering have no effect.

## Exercises

1. Extend `IdempotencyDemo` so keys expire after a configurable time.
2. Design idempotency for a "transfer money between accounts" API whose two accounts are in different databases.

## Summary

Retries and at-least-once delivery are safe only with idempotency. Use client-generated keys per logical operation, unique constraints, request fingerprints and atomic storage of results; make consumers idempotent with deduplication tables, upserts or version checks; carry the operation ID end to end.
