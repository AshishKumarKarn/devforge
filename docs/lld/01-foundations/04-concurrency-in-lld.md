---
level: Senior
priority: critical
summary: Making designs correct with concurrent users, confinement, immutability, fine-grained locks, atomic check-and-reserve, optimistic versus pessimistic locking, and a runnable seat-reservation race.
objectives:
  - Identify the shared mutable state in a design and protect it
  - Choose between pessimistic locks, optimistic versioning and single-writer designs
  - Make check-then-act operations such as booking atomic
related: [core-java/17-concurrency/index.md, core-java/17-concurrency/concurrency-bugs.md, lld/02-problems/07-movie-ticket-booking.md]
refs: [api-chm, api-jucpkg]
---
# Concurrency in LLD

Interviewers often finish a design with "now two users book the same seat at the same moment". The answer is not "add `synchronized` everywhere"; it is identifying the shared state and choosing how to protect it.

## Step 1: find the shared mutable state

List what is both **shared** between requests and **mutable**: seat status, spot availability, account balance, cache contents, counters. Everything else (requests, value objects, configuration) needs no protection.

## Step 2: choose a strategy

| Strategy | How | Good for |
|---|---|---|
| **Immutability** | value objects, copy on change | configuration, prices, results |
| **Confinement** | one thread owns the data (actor, single-writer queue, partition per key) | per-elevator controllers, per-account processing |
| **Fine-grained locks** | one lock per seat, spot or account, not one for the system | independent resources |
| **Atomic operations** | `ConcurrentHashMap.compute`, `AtomicReference.compareAndSet` | single-resource check-and-update |
| **Optimistic versioning** | read version, update only if unchanged, retry on conflict | low contention, databases |
| **Pessimistic locking** | lock rows (`SELECT ... FOR UPDATE`) or objects before deciding | high contention, short operations |

## Check-then-act must be one step

The bug: "if the seat is free, mark it booked" as two operations. Two threads both see free.

```java title="SeatRace.java"
import java.util.*;
import java.util.concurrent.*;

public class SeatRace {
    enum Status { FREE, HELD }

    // Broken: check and act are separate (do not do this)
    static final class NaiveSeats {
        final Map<String, Status> seats = new HashMap<>(Map.of("A1", Status.FREE));
        final Map<String, String> holder = new ConcurrentHashMap<>();
        boolean hold(String seat, String user) {
            if (seats.get(seat) == Status.FREE) {          // check
                Thread.yield();                            // widen the window, as real work would
                seats.put(seat, Status.HELD);              // act
                holder.merge(seat, user, (a, b) -> a + "," + b);
                return true;
            }
            return false;
        }
    }

    // Correct: the check and the update are one atomic operation on the seat's entry
    static final class AtomicSeats {
        final ConcurrentHashMap<String, String> heldBy = new ConcurrentHashMap<>();
        boolean hold(String seat, String user) { return heldBy.putIfAbsent(seat, user) == null; }
    }

    static int race(java.util.function.Predicate<String> attempt, int users) throws Exception {
        CountDownLatch start = new CountDownLatch(1);
        List<Future<Boolean>> results = new ArrayList<>();
        try (ExecutorService pool = Executors.newFixedThreadPool(users)) {
            for (int u = 0; u < users; u++) {
                String user = "user" + u;
                results.add(pool.submit(() -> { start.await(); return attempt.test(user); }));
            }
            start.countDown();
            int winners = 0;
            for (Future<Boolean> f : results) if (f.get()) winners++;
            return winners;
        }
    }

    public static void main(String[] args) throws Exception {
        int worstNaive = 0;
        for (int round = 0; round < 200 && worstNaive < 2; round++) {
            NaiveSeats naive = new NaiveSeats();
            worstNaive = Math.max(worstNaive, race(u -> naive.hold("A1", u), 16));
        }
        System.out.println("naive check-then-act: double booking observed: " + (worstNaive > 1));

        int worstAtomic = 0;
        for (int round = 0; round < 200; round++) {
            AtomicSeats atomic = new AtomicSeats();
            worstAtomic = Math.max(worstAtomic, race(u -> atomic.hold("A1", u), 16));
        }
        System.out.println("atomic putIfAbsent: max winners per seat in 200 rounds = " + worstAtomic);
    }
}
```

The naive version usually double-books within a few rounds (it is a race, so the first line can occasionally differ and the program has no fixed output); the atomic version never gives a seat to more than one user.

## Several resources at once

Booking seats A1, A2 and A3 together must be all-or-nothing:

- **Lock ordering**: lock the seats in a canonical order (sorted ids), check all, update all, unlock. Prevents deadlock.
- **Try and roll back**: `putIfAbsent` each in sorted order; if one fails, remove the ones you took.
- **Database**: one transaction with `SELECT ... FOR UPDATE` on the rows in id order, or a conditional `UPDATE seats SET status='HELD' WHERE id IN (...) AND status='FREE'` and check that the row count equals the number requested.

## Holds with expiry

Real booking flows hold seats while the user pays. Store `heldUntil` with the hold and treat expired holds as free (lazily on read, plus a sweeper), so abandoned carts release seats. See [movie ticket booking](../02-problems/07-movie-ticket-booking.md).

## In-memory versus distributed

LLD answers usually stay in one JVM. Say explicitly what changes with several instances: in-memory locks no longer protect anything, so the database (row locks, conditional updates, unique constraints), a distributed lock with fencing tokens, or partitioning requests by resource to one owner must take over.

## Interview questions

??? question "Two users try to book the last seat simultaneously. What happens in your design?"
    The seat's status changes with one atomic operation (a `putIfAbsent`/`compute` on the seat's entry in memory, or a conditional update in the database). Exactly one caller succeeds; the other gets "seat unavailable". Multi-seat bookings take seats in sorted order and roll back on failure. **Follow-up:** "And with ten application servers?" The database's conditional update or row lock is the arbiter; in-memory locks only work within one process.

??? question "Optimistic or pessimistic locking?"
    Optimistic (version check, retry) when conflicts are rare: no locks held, cheap reads. Pessimistic when conflicts are frequent or retries are expensive: lock first, then act, keeping the lock time short.

## Summary

Find the shared mutable state, then protect it with the lightest tool that works: immutability, confinement, per-resource locks, atomic operations, or optimistic versioning. Check-then-act must be one atomic step; multi-resource operations need ordering or rollback; across processes the database or a fenced lock is the arbiter.
