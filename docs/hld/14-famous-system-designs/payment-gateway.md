---
level: Staff
priority: critical
objectives:
  - Guarantee one charge despite retries and timeouts
  - Model payments as a state machine with an audit trail
  - Reconcile with acquirers and handle webhooks safely
prereqs: [hld/08-messaging/delivery-semantics.md, hld/09-distributed-transactions/index.md]
related: [hld/14-famous-system-designs/banking.md, hld/13-security/api-and-data.md]
refs: [stripe-idem, pci, owasp-api, saga-ms, pg-iso]
---
# Payment gateway

## Problem statement

Merchants send payment requests; the gateway talks to card networks and banks through acquirers and reports the result. The main difficulty is **uncertainty**: networks time out, merchants retry, banks answer late. Nevertheless, each payment must be charged exactly once, and every cent must be traceable.

## Functional requirements

- Authorise, capture, cancel, refund
- Several payment methods and acquirers
- Webhooks to merchants
- Daily settlement and reports

## Non-functional requirements

- No double charge, no lost payment (RPO 0 for payment state)
- Authorisation p99 below 2 s (mostly the bank's time)
- 99.99% for accepting requests
- PCI DSS compliance; full audit

## Assumptions

50 million payments per day, peak 5 × average, 3 state transitions each, 2 KB per event.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Payments | 50M / 86,400 | 580/s, peak 2,900 |
| State transitions | × 3 | 1,740/s, peak 8,700 |
| Open requests to acquirers | 2,900 × 1.5 s | **4,350** concurrent |
| Data | 150M × 2 KB | 300 GB per day, 110 TB per year |

**Conclusion**: throughput is modest for a sharded relational database. The design is about correctness and about holding thousands of slow external calls without exhausting resources.

## API design

```text
POST /v1/payments          Idempotency-Key: 7c1e...
{ "amount": 4999, "currency": "EUR", "paymentMethod": "pm_tok_...", "capture": "automatic", "orderRef": "91" }
-> 201 { "id": "pay_...", "status": "succeeded" | "requires_action" | "processing" | "failed" }
POST /v1/payments/{id}/capture   { "amount": 4999 }
POST /v1/refunds                 Idempotency-Key   { "payment": "pay_...", "amount": 1000 }
GET  /v1/payments/{id}
```

Amounts in minor units as integers; never floating point.

## Data model

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> AUTHORIZING
    AUTHORIZING --> AUTHORIZED
    AUTHORIZING --> FAILED
    AUTHORIZING --> UNKNOWN: timeout
    UNKNOWN --> AUTHORIZED: status query
    UNKNOWN --> FAILED: status query
    AUTHORIZED --> CAPTURED
    AUTHORIZED --> VOIDED
    CAPTURED --> PARTIALLY_REFUNDED
    CAPTURED --> REFUNDED
```

| Table | Purpose |
|---|---|
| `idempotency(merchant_id, key)` | request hash, response, state; unique |
| `payments(id, merchant, amount, currency, status, version, acquirer, acquirer_ref)` | current state |
| `payment_events(payment_id, seq, type, data, at)` | append-only history |
| `ledger_entries` | double entry for balances (see [banking](banking.md)) |
| `outbox` | webhooks, events |

## High-level architecture

```mermaid
flowchart LR
    M["merchant"] --> API["payment API"]
    API --> ID[("idempotency")]
    API --> RISK["risk scoring"]
    API --> PS["payment service: state machine"] --> DB[("payments, events, ledger")]
    PS --> RT["router: method, cost, health"]
    RT --> A1["acquirer A"]
    RT --> A2["acquirer B"]
    VAULT["card vault, PCI zone"] --> RT
    DB -->|"outbox"| WH["webhook sender"] --> M
    REC["reconciliation"] --> DB
    SF["acquirer settlement files"] --> REC
```

## Component details

### Idempotency

```mermaid
sequenceDiagram
    participant M as Merchant
    participant G as Gateway
    participant DB as Database
    M->>G: POST, key K
    G->>DB: INSERT key K, hash, IN_PROGRESS
    Note over G,DB: on conflict compare hash, then return stored response or 409
    G->>G: process
    G->>DB: store response for K
    G-->>M: response
    M->>G: retry, key K
    G->>DB: find K, done
    G-->>M: same response
```

Same key with a different body is an error (422). Keys expire after 24 hours or more.

### Calls to acquirers

Each call has a timeout and its own idempotency reference towards the acquirer. On timeout: status **UNKNOWN**, never "failed". A worker queries the status; if the acquirer cannot say, the authorisation is reversed (void) to be safe. Bulkhead per acquirer, breaker on errors, and routing to another acquirer only for *new* payments, never a second attempt for an unknown one.

### Card data

The vault is the only place with card numbers, in a separate network segment. Everything else works with tokens. This keeps the PCI scope small.

### Webhooks

From the outbox, signed (HMAC with timestamp), retried with backoff for days, each with an event ID. Merchants must deduplicate and should query the API for the current state.

### Reconciliation

Daily: compare own records with acquirers' settlement files. Differences (missing, different amount, only on one side) become cases. **This is the safety net for all errors the design did not foresee.**

## Database selection

Relational (PostgreSQL or similar) with serializable or careful conditional updates, synchronous replication within the region. Sharded by `merchant_id` or `payment_id`.

## Caching strategy

Hardly any: merchant configuration and routing rules. Payment state always from the database.

## Messaging strategy

Outbox → Kafka for webhooks, ledger, analytics, risk. Key `payment_id` for order.

## Scalability

Stateless API, sharded database, worker pools per acquirer. Connection reuse with acquirers.

## Consistency

Strong for payment state: transitions with `WHERE status = ? AND version = ?`. Events and ledger in the same transaction. External systems eventually agree, through reconciliation.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Acquirer timeout | UNKNOWN, status query, void if unresolved |
| Merchant retries | idempotency returns the same result |
| Database primary fails | synchronous replica, RPO 0 |
| Webhook endpoint down | retries for 3 days, then dashboard |
| Duplicate settlement line | reconciliation case |

## Security

PCI DSS, tokenisation, HSMs for keys, mTLS to acquirers, 3-D Secure for strong customer authentication where required, fraud models, separation of duties for refunds, complete audit, minimal personal data.

## Monitoring

Authorisation rate per acquirer, card network and issuer country (a fall is the first sign of an acquirer problem), latency, UNKNOWN count and age, reconciliation differences, webhook backlog.

## Bottlenecks

Acquirer capacity and latency, hot merchants (sharding), reconciliation of large files.

## Trade-offs

Synchronous replication costs latency but makes RPO 0. Voiding unknown authorisations may lose a sale, but never double-charges. Several acquirers raise availability and complexity.

## Possible improvements

Smart retries for soft declines, network tokens, local payment methods, real-time account-to-account payments.

## Interview follow-up questions

??? question "Two retries with the same key arrive at the same time on different servers. What happens?"
    The unique insert lets only one win. The other sees IN_PROGRESS and answers 409 "retry later" or waits briefly. No double processing.

??? question "The bank says 'approved' after your timeout. The merchant has already shown an error."
    The payment is UNKNOWN, the status query finds AUTHORIZED. Either capture and tell the merchant via webhook, or void, depending on agreement. The merchant should not create a new payment; that is the purpose of the key.

??? question "Why store events and current state?"
    Current state for fast decisions, events for audit, disputes and reconstruction. Both in one transaction, so they never contradict each other.
