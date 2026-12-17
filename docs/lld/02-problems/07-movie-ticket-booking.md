---
level: Senior
priority: critical
summary: Ticket booking with shows and seat maps, temporary holds that expire, atomic all-or-nothing multi-seat holds, confirmation after payment, and a concurrent race showing that one user wins.
objectives:
  - Model shows, seats, holds and bookings with explicit states
  - Hold several seats atomically and release them on expiry
  - Keep the design correct under concurrent users and explain the database version
related: [lld/01-foundations/04-concurrency-in-lld.md, hld/14-famous-system-designs/ticket-booking.md, core-java/17-concurrency/locks-and-synchronizers.md]
---
# Movie ticket booking

## Requirements

- Cinemas have screens; a **show** is a movie on a screen at a time, with a seat map.
- A user selects seats and gets a **hold** for a few minutes while paying.
- Holds for several seats are **all or nothing**.
- Payment confirms the hold into a **booking**; an expired hold frees the seats.
- Many users select seats for the same show at once.

The system-level design (queues for popular releases, database sharding, payment integration) is the [ticket booking case study](../../hld/14-famous-system-designs/ticket-booking.md); this page is the object design and concurrency inside one service.

## Design

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> Held: hold (atomic, all seats)
    Held --> Booked: confirm before expiry
    Held --> Free: expiry or cancel
    Booked --> [*]
```

- `Show` owns its seats' state. All changes to one show go through the show's lock, so a multi-seat hold is atomic without lock-ordering concerns; different shows never contend.
- A `Hold` has an id, user, seats and expiry. Expired holds are treated as free **lazily** whenever seats are read, so no timer is needed for correctness (a sweeper can still clean up).
- The clock is injected for tests.

## Code

```java title="TicketBooking.java"
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

public class TicketBooking {
    record Hold(String id, String user, Set<String> seats, Instant expiresAt) {}

    static final class Show {
        final String id;
        private final Map<String, String> bookedBy = new HashMap<>();   // seat -> booking id
        private final Map<String, Hold> heldSeats = new HashMap<>();     // seat -> active hold
        private final Map<String, Hold> holds = new HashMap<>();
        private final Set<String> allSeats;
        private final Clock clock;
        private final Duration holdFor;
        private final AtomicInteger seq = new AtomicInteger();

        Show(String id, Set<String> seats, Clock clock, Duration holdFor) { this.id = id; allSeats = seats; this.clock = clock; this.holdFor = holdFor; }

        private void expireHolds() {
            Instant now = clock.instant();
            holds.values().removeIf(h -> {
                if (!h.expiresAt().isAfter(now)) { h.seats().forEach(heldSeats::remove); return true; }
                return false;
            });
        }

        synchronized Optional<Hold> hold(String user, Set<String> seats) {
            expireHolds();
            for (String s : seats)
                if (!allSeats.contains(s) || bookedBy.containsKey(s) || heldSeats.containsKey(s)) return Optional.empty(); // all or nothing
            Hold h = new Hold(id + "-H" + seq.incrementAndGet(), user, Set.copyOf(seats), clock.instant().plus(holdFor));
            holds.put(h.id(), h);
            seats.forEach(s -> heldSeats.put(s, h));
            return Optional.of(h);
        }

        synchronized String confirm(String holdId, boolean paymentOk) {
            expireHolds();
            Hold h = holds.remove(holdId);
            if (h == null) return "hold " + holdId + " expired or unknown: payment must be refunded";
            h.seats().forEach(heldSeats::remove);
            if (!paymentOk) return "payment failed, seats released";
            String booking = "B-" + holdId;
            h.seats().forEach(s -> bookedBy.put(s, booking));
            return "booked " + new TreeSet<>(h.seats()) + " as " + booking;
        }

        synchronized List<String> available() {
            expireHolds();
            return allSeats.stream().filter(s -> !bookedBy.containsKey(s) && !heldSeats.containsKey(s)).sorted().toList();
        }
    }

    static final class TestClock extends Clock {
        Instant now = Instant.parse("2026-12-17T18:00:00Z");
        public Instant instant() { return now; }
        public ZoneId getZone() { return ZoneOffset.UTC; }
        public Clock withZone(ZoneId z) { return this; }
    }

    public static void main(String[] args) throws Exception {
        TestClock clock = new TestClock();
        Show show = new Show("S1", Set.of("A1", "A2", "A3", "A4", "B1", "B2"), clock, Duration.ofMinutes(8));

        Hold ana = show.hold("ana", Set.of("A1", "A2")).orElseThrow();
        System.out.println("ana holds A1,A2:            " + ana.id());
        System.out.println("raj wants A2,A3:            " + show.hold("raj", Set.of("A2", "A3")).map(Hold::id).orElse("rejected, A2 is held (A3 untouched)"));
        System.out.println("available:                  " + show.available());
        System.out.println("ana pays:                   " + show.confirm(ana.id(), true));

        Hold raj = show.hold("raj", Set.of("A3", "A4")).orElseThrow();
        clock.now = clock.now.plus(Duration.ofMinutes(9));
        System.out.println("9 min later, available:     " + show.available());
        System.out.println("raj pays too late:          " + show.confirm(raj.id(), true));

        // 50 users race for the same two seats at the same moment: exactly one may win.
        CountDownLatch go = new CountDownLatch(1);
        List<Future<Boolean>> results = new ArrayList<>();
        try (ExecutorService pool = Executors.newFixedThreadPool(16)) {
            for (int u = 0; u < 50; u++) {
                String user = "user" + u;
                results.add(pool.submit(() -> { go.await(); return show.hold(user, Set.of("B1", "B2")).isPresent(); }));
            }
            go.countDown();
            int winners = 0;
            for (Future<Boolean> f : results) if (f.get()) winners++;
            System.out.println("50 concurrent holds on B1,B2: winners = " + winners);
        }
    }
}
```

```text title="Output"
ana holds A1,A2:            S1-H1
raj wants A2,A3:            rejected, A2 is held (A3 untouched)
available:                  [A3, A4, B1, B2]
ana pays:                   booked [A1, A2] as B-S1-H1
9 min later, available:     [A3, A4, B1, B2]
raj pays too late:          hold S1-H2 expired or unknown: payment must be refunded
50 concurrent holds on B1,B2: winners = 1
```

## Scaling the design

- **One lock per show** is simple and right in one process: holds are short, and a show has at most a few hundred seats.
- **Several instances**: the database must arbitrate. Either `UPDATE seats SET status='HELD', hold_id=?, held_until=? WHERE show_id=? AND seat IN (...) AND (status='FREE' OR held_until < now())` inside a transaction and check that the updated row count equals the number of seats, or route all requests for a show to one owner (partition by show id).
- **Hot shows** (a premiere): a virtual waiting room in front, so only a manageable number of users select seats at a time.
- **Payment and expiry race**: a payment completing after expiry must be refunded (handled above) or the hold extended when payment starts.

## Interview questions

??? question "How do you make sure a seat is never sold twice?"
    The check and the state change happen as one atomic operation: under the show's lock in memory, or as a conditional update in the database whose row count is verified. Multi-seat requests are all or nothing. A unique constraint on (show, seat) in the bookings table is the last line of defence. **Follow-up:** "What if the payment succeeds after the hold expired?" Detect it at confirmation and refund automatically, or extend the hold when the payment begins.

??? question "Why expire holds lazily?"
    Correctness then does not depend on a timer firing on time: any read or write first treats expired holds as free. A background sweeper only tidies up.

## Summary

Model seats as free, held or booked; hold several seats atomically under one per-show lock (or one conditional database update); expire holds lazily with an injected clock; confirm on payment and refund late payments; and let the database or a per-show owner arbitrate once there are several instances.
