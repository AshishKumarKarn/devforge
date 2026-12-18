---
level: Senior
summary: Atomicity in Redis, MULTI and EXEC observed on Redis 8.8 including why a runtime error does not roll back, WATCH for optimistic concurrency, Lua scripts and Redis Functions as atomic read-modify-write, script rules for clusters and replication, and when atomic is not enough.
objectives:
  - Choose between pipelines, MULTI, WATCH and scripts
  - Write correct atomic read-modify-write operations
  - Keep scripts fast and cluster-safe
related: [redis/02-the-event-loop-and-pipelining.md, redis/09-rate-limiting-and-locks.md, databases/index.md]
refs: [redis-transactions, redis-lua, redis-functions]
---
# Transactions, Lua and functions

## MULTI and EXEC

Commands between `MULTI` and `EXEC` are queued and then executed together, with no other client's commands in between. That is **isolation**, not rollback:

```text title="Observed: MULTI with a runtime error, Redis 8.8.0"
SET a 1
MULTI
INCR a          QUEUED
LPUSH a x       QUEUED
INCR a          QUEUED
EXEC            1) 2   2) WRONGTYPE Operation against a key holding the wrong kind of value   3) 3
GET a           3
```

```text title="Observed: MULTI with a syntax error, Redis 8.8.0"
MULTI
INCR a          QUEUED
INCRBY a        ERR wrong number of arguments for 'incrby' command
EXEC            EXECABORT Transaction discarded because of previous errors.
GET a           3
```

- A command that fails **while executing** (wrong type) does not undo the others: both `INCR`s applied. Redis has no rollback.
- A command rejected **while queuing** (syntax, unknown command) aborts the whole transaction.
- You cannot read a value inside `MULTI` and decide what to write: replies come only at `EXEC`.

## WATCH: optimistic concurrency

`WATCH key` before `MULTI` makes `EXEC` fail (return nil) if the key changed in between, so you retry:

```text title="Observed: WATCH conflict, two clients, Redis 8.8.0"
client 1: WATCH balance; GET balance -> 100
client 2: INCRBY balance 5 -> 105
client 1: MULTI; DECRBY balance 30; EXEC -> (nil), nothing applied
GET balance -> 105
```

Under contention WATCH retries waste work; a script is usually simpler.

## Lua scripts and functions

A script runs **atomically** on the server: read, decide and write with no interleaving, in one round trip.

```text title="Observed: EVAL and a function, Redis 8.8.0"
EVAL "local c = redis.call('INCR', KEYS[1]) if c == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end return c" 1 rl:user1 60000
-> 1          PTTL rl:user1 -> 59988

FUNCTION LOAD "#!lua name=ratelimit ... redis.register_function('hit', ...)"   -> ratelimit
FCALL hit 1 rl:a 60000 -> 1
FCALL hit 1 rl:a 60000 -> 2
```

- `EVAL` sends the script (clients cache it with `EVALSHA`); **Functions** (Redis 7+) are named libraries loaded once, persisted and replicated with the data, which suits shared, versioned logic.
- Pass every key in `KEYS`, never build key names inside the script: that is how cluster routing finds the slot, and all keys must be in one slot.
- Scripts **block the server** while they run, like any command. Keep them short; `busy-reply-threshold` (5 s) only lets you kill a runaway script, it does not prevent the stall.
- Scripts are replicated by their effects, so time and randomness inside them are safe in Redis 7+.

## Choosing

```mermaid
flowchart TD
    Q["several commands"] --> A{"need to read a value and decide?"}
    A -- no --> B{"must apply together, without interleaving?"}
    B -- no --> P["pipeline"]
    B -- yes --> M["MULTI and EXEC"]
    A -- yes --> C{"low contention and simple?"}
    C -- yes --> W["WATCH, MULTI, EXEC with retry"]
    C -- no --> L["Lua script or function"]
```

## When atomic is not enough

A script is atomic **within one Redis**. It does not make a Redis update and a database update atomic together, and asynchronous replication can still lose it on failover. Use it for counters, limits, reservations of Redis-held state, and compare-and-delete; keep money in a database.

## Engineering scenario

A coupon service checked remaining uses with `GET`, then decremented with `DECR` if positive. Under a promotion, 4,000 concurrent requests read "1" and all decremented: the counter went to -3,999 and 4,000 coupons were redeemed. A Lua script that decrements only if positive made the check and the write one atomic step.

## Common mistakes

- Expecting rollback from MULTI.
- Read-then-write from the application instead of a script.
- Long-running scripts that stall the server.
- Key names built inside scripts, breaking cluster routing.

## Interview questions

??? question "Does Redis support transactions?"
    MULTI/EXEC executes a queue of commands in isolation, with no rollback: a runtime error in one command does not undo the others. WATCH adds optimistic checks. For conditional logic, Lua scripts and functions execute atomically.

??? question "Why use Lua in Redis?"
    To read, decide and write atomically in one round trip, for example rate limits, conditional decrements or safe lock release. The whole script runs without interleaving, but blocks other clients while it runs, so keep it short.

## Exercises

1. Write a script that moves N units from one hash field to another only if the source has enough, returning the new balances.
2. Why does a script that computes `'user:' .. ARGV[1]` as a key fail in a cluster?

## Summary

MULTI/EXEC isolates a batch without rollback; WATCH adds optimistic checks; Lua scripts and functions give atomic read-modify-write in one round trip. Pass keys explicitly, keep scripts short, and remember atomicity stops at the edge of one Redis.
