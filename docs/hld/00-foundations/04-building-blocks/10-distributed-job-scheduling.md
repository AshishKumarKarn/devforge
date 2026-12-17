---
level: Senior
summary: Running scheduled and delayed jobs reliably across many machines, leader-based and database-queue schedulers, SKIP LOCKED, at-least-once execution and workflow engines.
objectives:
  - Explain why cron on several servers runs jobs multiple times or not at all
  - Design a scheduler with a durable job table, leases and SKIP LOCKED workers
  - Choose between cron jobs, queues, schedulers and workflow engines
related: [hld/14-famous-system-designs/job-scheduler.md, hld/00-foundations/04-building-blocks/06-distributed-locks-and-leases.md, hld/00-foundations/15-resilience-patterns/04-idempotency.md]
refs: [sre-cron, k8s-cronjob, pg-select, temporal, ddia]
---
# Distributed job scheduling

## The problem

"Send the daily digest at 08:00", "cancel unpaid orders after 30 minutes", "retry this webhook in 5 minutes". On one server, cron does this. With many servers:

- run cron on **every** server, and the job runs N times;
- run it on **one** server, and when that server is down the job does not run at all.

The Google SRE book's chapter on distributed cron describes the core requirement: track the state of each launch **durably** and **with consensus**, so that exactly one replica launches each run and a replacement knows what has already happened.

## Designs

```mermaid
flowchart LR
    subgraph leader["1. Leader-elected scheduler"]
        L["scheduler replicas, one elected leader"] --> Q1["enqueue due jobs"]
        Q1 --> W1["workers"]
    end
    subgraph table["2. Durable job table, polled by workers"]
        J[("jobs: id, run_at, status, lease_until, attempts")] --> W2["workers: claim with SKIP LOCKED"]
    end
```

### 1. Leader-elected scheduler

Several scheduler replicas elect a leader (via etcd, ZooKeeper or a database lease); only the leader fires schedules, recording each launch durably before and after. On failover, the new leader reads that record to decide whether a run was missed or already started. Kubernetes **CronJob** follows this model: the controller (leader-elected) creates a Job object for each scheduled time, and `concurrencyPolicy` (Allow, Forbid, Replace) controls overlapping runs.

### 2. Durable job table with competing workers

Store every job, including one-off delayed jobs, in a table, and let workers claim due jobs:

```sql
-- claim up to 10 due jobs without blocking on rows other workers hold
UPDATE jobs SET status = 'RUNNING', lease_until = now() + interval '5 minutes', attempts = attempts + 1
WHERE id IN (
  SELECT id FROM jobs
  WHERE status IN ('PENDING', 'RUNNING') AND run_at <= now()
    AND (lease_until IS NULL OR lease_until < now())
  ORDER BY run_at
  LIMIT 10
  FOR UPDATE SKIP LOCKED)
RETURNING id, payload;
```

- `FOR UPDATE SKIP LOCKED` (PostgreSQL, MySQL 8, Oracle) lets many workers claim different rows concurrently without waiting on each other.
- The **lease** (`lease_until`) makes a crashed worker's job claimable again: at-least-once execution.
- Success sets `DONE`; failure sets `run_at` to a backoff time, and after N attempts the job moves to a dead-letter state.
- Recurring jobs: on completion, insert the next occurrence (or a scheduler process materialises the next runs).
- Libraries following this design: Quartz in clustered mode, db-scheduler, JobRunr, Sidekiq-style queues on Redis.

### 3. Timers in queues

Delayed messages (SQS delay queues up to 15 minutes, RabbitMQ delayed exchanges, Redis sorted sets keyed by due time) work for short delays and high volumes. Long delays are better kept in a database.

### 4. Workflow engines

For multi-step processes with waits, retries and compensation ("charge, wait 3 days for shipping, then remind"), **workflow engines** such as Temporal, AWS Step Functions or Cadence persist each step's state durably and resume after failures, so the timers and retries are part of the engine rather than your code.

## Execution guarantees

Every practical scheduler gives **at-least-once** execution: a worker can finish the work and crash before marking the job done. Therefore jobs must be [idempotent](../15-resilience-patterns/04-idempotency.md) (a natural key for the run, such as `digest:2026-12-17:user-42`), and long jobs should renew their lease or checkpoint progress. Decide explicitly what happens to **missed runs** after downtime: run once, run all, or skip.

## Scaling

- Partition the job table by `run_at` or tenant; index `(status, run_at)`.
- Shard by hash of job ID across scheduler instances for very high volumes; or use a hierarchical timing wheel in memory, backed by durable storage, as many high-volume schedulers do.
- Spread "every day at midnight" jobs with jitter, so millions of jobs do not fire in the same second.

## Engineering scenario

An e-commerce platform ran "cancel unpaid orders" as an in-process scheduled method annotated on every instance of the order service. With 12 instances, each order got 12 cancellation attempts; the database handled it, until one release changed cancellation to also send an email, and customers received 12 cancellation emails. The team moved the work to a job table claimed with `SKIP LOCKED`, made cancellation idempotent with a status check and unique email key, and alerted on jobs older than their due time.

## Common mistakes

- `@Scheduled` methods running on every instance.
- Jobs that are not idempotent under at-least-once execution.
- No handling of missed runs after downtime.
- Millions of jobs scheduled at exactly midnight.

## Interview questions

??? question "Design a distributed job scheduler."
    Durable job table (id, schedule, run_at, status, lease, attempts), workers claiming due jobs with `FOR UPDATE SKIP LOCKED` and leases, retries with backoff and a dead-letter state, recurring jobs materialised by a leader-elected scheduler, idempotent job handlers, partitioning by time and monitoring of lag. **Follow-up:** "Exactly-once?" At-least-once execution plus idempotent handlers gives exactly-once effects.

??? question "Why not run cron on every server?"
    Every server runs every job. Running it on one server loses jobs when that server is down. A scheduler needs durable launch state and a single leader or a claim mechanism.

## Exercises

1. Extend the SQL above with a dead-letter state after 5 attempts and exponential backoff.
2. Design reminders for 50 million users at 09:00 in each user's local time zone.

## Summary

Distributed scheduling needs durable job state and a single owner per run: a leader-elected scheduler, or a job table claimed with leases and `SKIP LOCKED`. Execution is at-least-once, so handlers must be idempotent; use queues for short delays and workflow engines for long multi-step processes.
