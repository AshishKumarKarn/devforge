---
level: Staff
priority: critical
objectives:
  - Model money with double-entry bookkeeping
  - Make transfers atomic and idempotent
  - Separate balances, holds and history
prereqs: [hld/14-famous-system-designs/payment-gateway.md]
related: [hld/09-distributed-transactions/cqrs-event-sourcing.md, hld/06-databases/index.md]
refs: [pg-iso, pg-lock, sagas, spanner, pci]
---
# Core banking ledger

## Problem statement

Keep accounts and transfers for a bank or wallet. The overriding invariant: **money is never created or destroyed by the system**. Every movement is complete, traceable and reproducible, years later.

## Functional requirements

- Accounts, balances, statements
- Internal transfers, deposits and withdrawals through external rails
- Holds (card authorisations), interest, fees
- Reversals only by counter-bookings

## Non-functional requirements

- Atomic: never half a transfer
- RPO 0, history immutable
- Transfer p99 below 300 ms; balance always current for the owner
- Regulatory audit and reports

## Assumptions

30 million accounts, 50 million transactions per day, peak 5 ×, each with 2 to 4 entries of 200 bytes; retention 10 years.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Transactions | 50M / 86,400 | 580/s, peak 2,900 |
| Entries | × 3 | 8,700/s at peak |
| Storage | 150M × 200 B | 30 GB per day, 110 TB in 10 years |
| Hot accounts | the bank's own fee or clearing account | thousands of entries/s on **one** account |

**Conclusion**: the volume fits sharded relational storage. The hot internal accounts are the design problem.

## API design

```text
POST /v1/transfers   Idempotency-Key
{ "from": "acc_1", "to": "acc_2", "amount": 1500, "currency": "INR", "reference": "rent" }
-> { "transactionId", "status": "POSTED" }      422 insufficient funds
POST /v1/holds  { "account", "amount", "expiresAt" }
GET  /v1/accounts/{id}/balance   -> { "ledger": 10000, "available": 8500 }
GET  /v1/accounts/{id}/entries?from&to&cursor
```

## Data model

```sql
CREATE TABLE accounts (id text PRIMARY KEY, currency char(3), type text, balance_minor bigint NOT NULL,
                       version bigint NOT NULL, allow_negative boolean NOT NULL DEFAULT false);
CREATE TABLE transactions (id uuid PRIMARY KEY, idempotency_key text UNIQUE, type text, posted_at timestamptz);
CREATE TABLE entries (transaction_id uuid, account_id text, amount_minor bigint,   -- debit negative, credit positive
                      balance_after bigint, seq bigint, PRIMARY KEY (account_id, seq));
CREATE TABLE holds (id uuid PRIMARY KEY, account_id text, amount_minor bigint, status text, expires_at timestamptz);
```

**Invariant**: for each transaction, `SUM(amount) = 0` per currency. Every movement has a source and a destination. The bank's own cash, fees and clearing are accounts as well.

```mermaid
flowchart LR
    T["transfer 1500: rent"] --> D["entry: account 1, -1500"]
    T --> C["entry: account 2, +1500"]
    F["fee 10"] --> D2["entry: account 1, -10"]
    F --> C2["entry: fee income, +10"]
```

## High-level architecture

```mermaid
flowchart LR
    CH["channels: app, cards, rails"] --> API["transfer API"]
    API --> LS["ledger service"] --> DB[("ledger, sharded by account, synchronous replicas")]
    LS -->|"outbox"| K["Kafka"]
    K --> ST["statements, read model"]
    K --> NT["notifications"]
    K --> RP["regulatory reports"]
    EXT["external rails"] <--> GW["rail gateway"] --> LS
    REC["reconciliation"] --> DB
```

## Component details

### Posting a transfer

```sql
BEGIN;
INSERT INTO transactions(id, idempotency_key, type, posted_at) VALUES (...);   -- duplicate key: return stored result
UPDATE accounts SET balance_minor = balance_minor - 1500, version = version + 1
  WHERE id = 'acc_1' AND (allow_negative OR balance_minor - 1500 >= :holds_total);
UPDATE accounts SET balance_minor = balance_minor + 1500, version = version + 1 WHERE id = 'acc_2';
INSERT INTO entries ... ;   -- two rows with balance_after
COMMIT;
```

Lock accounts in **sorted order** to avoid deadlocks. Balance and entries in the same transaction, so the balance always equals the sum of entries.

### Transfers across shards

If both accounts are on the same shard: one transaction. Otherwise: a saga through a **suspense account**: debit A and credit suspense (shard 1), then debit suspense and credit B (shard 2). Each step balanced, retried until it succeeds. The suspense balance shows the money in flight, and must return to zero. Alternatively a distributed SQL database with serializable transactions (Spanner, CockroachDB), at higher latency.

### Hot accounts

The fee account receives an entry with every transaction. Options: split into sub-accounts (`fees#0..63`) summed for reports; or write its entries asynchronously in batches, since its balance is not checked for each transfer.

### Holds

Available = balance − active holds. A card authorisation creates a hold; capture turns it into a transaction and releases the hold; expiry releases it.

### Corrections

Never `UPDATE` an entry. A wrong booking is corrected by a **reversal** transaction with opposite amounts, with a reference. The history shows both.

## Database selection

Relational with ACID, synchronous replication within a region, point-in-time recovery, and backups in a separate account. Ledger databases or distributed SQL are alternatives.

## Caching strategy

None for balances used in decisions. Statements and history from a read model.

## Messaging strategy

Outbox for every posted transaction, Kafka for downstream, exactly-once effect by transaction ID at consumers.

## Scalability

Shard by account (customers' accounts are rarely hot). Split hot internal accounts. Archive old entries into partitions, with summaries at period ends.

## Consistency

Strict serializability per account; across shards through balanced sagas; reconciliation with external rails daily.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Client retries | idempotency key returns the result |
| Crash in the middle | transaction rolls back completely |
| Cross-shard saga step fails | retried; suspense balance visible and alerted |
| External rail rejects later | reversal transaction |
| Data corruption suspected | recompute balances from entries and compare |

## Security

Four-eyes principle for manual bookings, segregation of duties, immutable audit (write-once storage), encryption, strong customer authentication, fraud and sanctions screening before posting.

## Monitoring

**Sum of all entries per currency = 0** (a continuously checked invariant), balance vs sum of entries per account (sampled), suspense balances, posting latency, reconciliation differences.

## Bottlenecks

Hot internal accounts, statement queries on large accounts (read model), end-of-day batch jobs (interest).

## Trade-offs

Single shard per transaction is simple but restricts placement. Distributed SQL eases cross-shard transfers at higher latency. Event sourcing fits naturally, as the entries already form an event log.

## Possible improvements

Multi-currency with FX accounts, real-time regulatory reports, a ledger as a platform for other products.

## Interview follow-up questions

??? question "Why store the balance if it can be computed from entries?"
    For performance: checking funds must not sum millions of entries. It is a derived value in the same transaction, verifiable at any time.

??? question "Can a floating-point type store amounts?"
    No. 0.1 + 0.2 is not 0.3 in binary floating point. Use integers in minor units, or `BigDecimal`/`NUMERIC` with explicit rounding rules.

??? question "How do you prove the system is correct after an incident?"
    Recompute every balance from entries, check the zero-sum invariant per transaction, and reconcile with external statements. Immutability makes this possible.
