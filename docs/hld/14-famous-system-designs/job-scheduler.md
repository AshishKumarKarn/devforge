---
level: Staff
objectives:
  - Fire scheduled jobs on time across a cluster
  - Guarantee at-most-one concurrent run with leases and fencing
  - Handle missed runs, retries and long jobs
prereqs: [hld/07-distributed-systems/consensus.md]
related: [hld/08-messaging/delivery-semantics.md, hld/11-reliability-patterns/index.md, core-java/10-modern-java/virtual-threads.md]
refs: [sre-cron, fencing, pg-lock, raft]
---
# Distributed job scheduler

## Problem statement

Run millions of jobs, one-off and recurring (cron), at the right time, on a cluster of workers, even when machines fail. The difficulty: being **on time** and **not running twice** are in tension. A crashed worker might be dead or just slow.

## Functional requirements

- Create one-off and cron jobs with time zone
- Retries with backoff, timeouts, priorities
- Missed-run policy, concurrency policy
- History and manual re-run

## Non-functional requirements

- Firing delay p99 below 2 s
- At most one concurrent run per job (when requested), at least once overall
- Scheduler survives node and zone failure

## Assumptions

100 million scheduled jobs, 10 million runs per day, peak at full hours (20 × average in the first minute), average run 30 s.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Runs | 10M / 86,400 | 116/s average |
| Full-hour burst | 116 × 20 | 2,300/s for a minute |
| Concurrent runs | 116 × 30 s | 3,500, burst several times that |
| Job definitions | 100M × 1 KB | 100 GB |

**Conclusion**: the hour boundary creates thundering herds. Scheduling must scan due jobs efficiently and spread them.

## API design

```text
POST /v1/jobs   { name, schedule: "0 2 * * *", timezone: "Asia/Kolkata", target, payload,
                  retry: { max: 5, backoff: "exponential" }, timeoutSeconds: 600,
                  concurrency: "forbid", missedRuns: "run_once" }
POST /v1/jobs/{id}/runs        manual run
GET  /v1/jobs/{id}/runs?cursor=
```

## Data model

```sql
CREATE TABLE jobs (id uuid PRIMARY KEY, schedule text, tz text, next_run_at timestamptz, enabled bool, version int);
CREATE INDEX due ON jobs (next_run_at) WHERE enabled;
CREATE TABLE runs (id uuid PRIMARY KEY, job_id uuid, scheduled_for timestamptz, state text,
                   attempt int, lease_owner text, lease_until timestamptz, fence bigint,
                   UNIQUE (job_id, scheduled_for));
```

`UNIQUE (job_id, scheduled_for)`: one run per scheduled time, regardless of how many schedulers try.

## High-level architecture

```mermaid
flowchart LR
    API["job API"] --> DB[("jobs, runs, partitioned")]
    SCH["schedulers, one owner per partition via lease"] --> DB
    SCH --> Q["ready queue by priority"]
    Q --> W["workers: heartbeat extends lease"]
    W --> T["targets: HTTP, container, function"]
    W --> DB
    RP["reaper: expired leases"] --> DB
```

## Component details

### Firing

Each partition of jobs has one active scheduler (lease in etcd or the database). It repeatedly selects `next_run_at <= now() + lookahead`, inserts a run with the unique key, advances `next_run_at` (computed in the job's time zone, careful with daylight saving), and enqueues. Partitioning plus lookahead handles the full-hour burst.

!!! info "Documented fact"
    The Google SRE book's chapter on distributed cron describes running multiple replicas, with Paxos used so that a single leader launches jobs, and storing the state of launches in the replicated state so that a new leader knows what was started.

### Running at most once concurrently

A worker takes a run with a lease (`lease_until`) and a **fence** number incremented on each take. It heartbeats to extend. If it stops, the reaper marks the lease expired and the run is retried with a higher fence. Targets that change state must check the fence, or be idempotent by `run_id`, since the old worker may still be running after a pause.

### Policies

- Missed runs (scheduler was down): skip, run once, or run all.
- Concurrency: forbid (skip if previous running), queue, or replace.
- Retries with exponential backoff and jitter; after max, mark failed and alert the owner.

## Database selection

Relational with partitioning by job ID hash and an index on `next_run_at`. Or a sorted structure per partition in Redis for very high rates, with the database as record.

## Caching strategy

Not needed for correctness. Job definitions in scheduler memory per partition, refreshed on change events.

## Messaging strategy

The ready queue may be a broker (SQS, Kafka) or the `runs` table itself with `SKIP LOCKED`. Result events to Kafka for history and alerts.

## Scalability

Partition jobs; scheduler leases per partition; workers stateless and autoscaled by queue age; spread jobs with "0 * * * *" by adding a deterministic random offset where allowed.

## Consistency

Run creation exactly once by the unique key; execution at least once with fencing or idempotency; history eventual.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Scheduler leader dies | lease expires, another takes the partition and finds due jobs |
| Worker dies | lease expires, retry with new fence |
| Worker paused (GC), lease taken by another | old worker's writes rejected by fence |
| Clock jumps | use database time for leases, monotonic time for local timeouts |
| DST transition | skipped or repeated local times handled by the policy |

## Security

Jobs execute with the owner's identity and minimum rights; secrets via secret manager; tenant isolation of workers; audit of manual runs.

## Monitoring

Firing delay (scheduled vs started), queue age, runs per state, retries, lease expiries (worker health), jobs failing repeatedly.

## Bottlenecks

Full-hour bursts, scanning large tables (partial index on due jobs), very long jobs holding workers.

## Trade-offs

Exactly once is impossible; choose at least once plus idempotency, or at most once by skipping uncertain runs. Short leases detect failures quickly but risk false expiry under load.

## Possible improvements

Workflows with dependencies (DAGs), calendars and business days, rate-limited target groups.

## Interview follow-up questions

??? question "How do you prevent two schedulers from firing the same job?"
    Leader per partition, and the unique key on runs as a second line: even if two leaders exist briefly, only one insert succeeds.

??? question "A job runs at 02:30 local time, and that time does not exist on the DST day. What happens?"
    Define the policy: run at the next valid time (03:00) or skip. Compute next times with a proper time zone library (`ZonedDateTime` in Java), never by adding 24 hours.

??? question "How do you scale to millions of firings per minute?"
    Time-bucketed partitions (a timing wheel per partition in memory, loaded with a lookahead window), many scheduler partitions, and a broker in front of workers.
