---
level: Senior
priority: critical
summary: What replication lag is, the anomalies it causes, how to measure it and how to design around it.
objectives:
  - Explain why lag exists with asynchronous replication and what drives it
  - Recognise the read-your-writes, monotonic-read and consistent-prefix anomalies
  - Measure lag and choose mitigations
prereqs: [hld/00-foundations/07-replication/02-replication-logs.md]
related: [hld/00-foundations/10-consistency-models/02-session-guarantees.md, hld/00-foundations/10-consistency-models/03-causal-and-bounded-staleness.md]
refs: [pg-standby, mysql-repl, ddia, cosmos-consistency]
---
# Replication lag

## What it is

With asynchronous replication, a follower applies a write some time after the leader committed it. That delay is **replication lag**. Normally it is milliseconds; under load, during a large transaction, a network problem or a slow follower, it can reach seconds, minutes or hours. Reads from a lagging follower return **stale** data: the system is **eventually consistent**.

```mermaid
sequenceDiagram
    participant U as User
    participant L as Leader
    participant F as Follower
    U->>L: update profile name = "Asha"
    L-->>U: OK
    L-)F: replicate (slow, 3 s)
    U->>F: read profile
    F-->>U: old name, the write seems lost
```

## What causes lag

| Cause | Why |
|---|---|
| Write volume above what the follower can apply | many replicas apply changes in a single thread or with limited parallelism |
| Large transactions | a 10-minute batch update becomes visible on followers only after it is shipped and applied |
| Long-running queries on the follower | the follower may pause replay to avoid cancelling them (PostgreSQL `max_standby_streaming_delay`) |
| Network latency or bandwidth across regions | |
| Follower under-provisioned or busy with reads | |
| Schema changes and index builds | |

## The anomalies

| Anomaly | What the user sees | Guarantee that prevents it |
|---|---|---|
| **Reading your own writes fails** | "I saved it, and it's gone" | read-your-writes |
| **Time goes backwards** | a comment appears, then disappears on refresh, because the second read went to a more-lagging replica | monotonic reads |
| **Answer before question** | a reply is visible before the message it replies to, because they are on different partitions with different lag | consistent prefix reads |
| **Stale decision** | a check against a replica lets a user overspend or reuse a coupon | read from the leader for decisions |

These guarantees are explained in [session guarantees](../10-consistency-models/02-session-guarantees.md).

## Measuring lag

| Measure | How |
|---|---|
| Log position difference | leader's current LSN minus the follower's replayed LSN (PostgreSQL `pg_stat_replication`: `sent_lsn`, `write_lsn`, `flush_lsn`, `replay_lsn`) |
| Time-based | `replay_lag` in PostgreSQL; `Seconds_Behind_Source` in MySQL (approximate: based on event timestamps) |
| Heartbeat | the leader writes a timestamp to a heartbeat table every second; followers compare it with their clock (pt-heartbeat). Works even when there are no writes |

Alert on lag in **seconds** for user impact and in **bytes** for catch-up time and disk retention.

## Designing around lag

1. **Read from the leader** what the user just changed (for example for a minute after a write, or always for the user's own profile).
2. **Track positions**: the client remembers the log position of its last write; reads go to a replica that has replayed at least that far, or wait for it.
3. **Sticky sessions**: route a user to the same replica so time does not go backwards.
4. **Partition-aware ordering**: put causally related data in the same partition (a conversation's messages on one partition).
5. **Bounded staleness**: refuse to serve from a replica more than T seconds behind.
6. **Show freshness** in the UI for analytical views ("as of 10:42").
7. **Reduce the lag itself**: parallel apply, smaller transactions, faster followers, keep heavy analytical queries on dedicated replicas.

## Engineering scenario

A marketplace computed "items left in stock" from read replicas. During a flash sale, replicas fell 20 s behind and 600 orders were accepted for items already sold out, because the stock check read stale data. The fix moved the stock check into the write transaction on the leader (`UPDATE ... SET stock = stock - 1 WHERE stock > 0`) and kept replicas for listing pages only, with a "few left" label instead of an exact number.

## Common mistakes

- Making decisions (stock, balances, permissions) from replicas.
- Load balancing a user's consecutive reads across replicas with different lag.
- Alerting on average lag; the problem is the maximum and the outliers.
- Using `Seconds_Behind_Source` as an exact number.

## Interview questions

??? question "What is replication lag, and what problems does it cause?"
    The delay between a commit on the leader and its application on a follower with asynchronous replication. It causes users not to see their own writes, data that appears and disappears across reads, and effects seen before causes. **Follow-up:** "How do you give read-your-writes?" Read from the leader for recently modified data, or from a replica that has replayed past the user's last write position.

??? question "How do you measure replication lag?"
    By log position difference (bytes), by replay time, or with a heartbeat table, which also works when no writes are happening.

## Exercises

1. Your follower lags 2 minutes during a nightly batch. List three ways to reduce lag and three ways to protect users from it.
2. Implement position-based read routing for a service: what does the client store, and what does the router check?

## Summary

Asynchronous replication means followers lag, normally briefly, sometimes badly. Lag produces specific anomalies that session guarantees prevent. Measure it in seconds and bytes, route decision-making reads to the leader, and design reads with explicit freshness rules.
