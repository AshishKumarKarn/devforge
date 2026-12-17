---
level: Intermediate
priority: critical
summary: Multi-level parking lot with vehicle sizes, a pluggable spot-allocation strategy, pluggable pricing, tickets and per-spot atomic allocation, as a runnable program.
objectives:
  - Model levels, spots, vehicles and tickets
  - Isolate allocation and pricing behind strategies
  - Keep allocation correct with concurrent entries
related: [lld/01-foundations/02-object-modelling.md, lld/01-foundations/04-concurrency-in-lld.md]
---
# Parking lot

## Requirements

- Several levels; spots are **small**, **medium** or **large**.
- Motorcycles fit any spot, cars need medium or large, trucks need large.
- Entry issues a ticket; exit computes a fee from the duration.
- Pricing differs per vehicle type; rules may change (weekends, flat night rate).
- Show free spots per size. Many gates operate concurrently.

## Design

```mermaid
classDiagram
    class ParkingLot {
        +park(Vehicle, Instant) Optional~Ticket~
        +exit(String ticketId, Instant) long
    }
    class Spot {
        +String id
        +Size size
        +tryOccupy() boolean
        +release()
    }
    class AllocationStrategy {
        <<interface>>
        +candidates(List~Spot~, Vehicle) List~Spot~
    }
    class PricingStrategy {
        <<interface>>
        +feeCents(Vehicle, Duration) long
    }
    ParkingLot *-- Spot
    ParkingLot --> AllocationStrategy
    ParkingLot --> PricingStrategy
    ParkingLot --> Ticket
```

- `Spot.tryOccupy()` is an atomic compare-and-set, so two gates cannot take the same spot; the allocator simply tries the next candidate if it loses.
- **Allocation** (nearest first, smallest fitting first, spread across levels) and **pricing** are strategies.

## Code

```java title="ParkingLotDemo.java"
import java.time.*;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public class ParkingLotDemo {
    enum Size { SMALL, MEDIUM, LARGE }
    enum VehicleType {
        MOTORCYCLE(Size.SMALL), CAR(Size.MEDIUM), TRUCK(Size.LARGE);
        final Size minSize;
        VehicleType(Size s) { minSize = s; }
    }
    record Vehicle(String plate, VehicleType type) {}

    static final class Spot {
        final String id; final Size size; final int level;
        private final AtomicBoolean occupied = new AtomicBoolean();
        Spot(String id, Size size, int level) { this.id = id; this.size = size; this.level = level; }
        boolean fits(Vehicle v) { return size.compareTo(v.type().minSize) >= 0; }
        boolean isFree() { return !occupied.get(); }
        boolean tryOccupy() { return occupied.compareAndSet(false, true); }
        void release() { occupied.set(false); }
    }

    record Ticket(String id, Vehicle vehicle, Spot spot, Instant entry) {}

    interface AllocationStrategy { List<Spot> candidates(List<Spot> spots, Vehicle v); }
    /** Smallest fitting spot first, then lowest level: keeps large spots for trucks. */
    static final AllocationStrategy SMALLEST_FIT = (spots, v) -> spots.stream()
            .filter(s -> s.fits(v) && s.isFree())
            .sorted(Comparator.comparing((Spot s) -> s.size).thenComparingInt(s -> s.level).thenComparing(s -> s.id))
            .toList();

    interface PricingStrategy { long feeCents(Vehicle v, Duration d); }
    static final class HourlyPricing implements PricingStrategy {
        private final Map<VehicleType, Long> perHour;
        HourlyPricing(Map<VehicleType, Long> perHour) { this.perHour = perHour; }
        public long feeCents(Vehicle v, Duration d) {
            long hours = Math.max(1, (d.toMinutes() + 59) / 60);   // started hours, minimum one
            return hours * perHour.get(v.type());
        }
    }

    static final class ParkingLot {
        private final List<Spot> spots;
        private final AllocationStrategy allocation;
        private final PricingStrategy pricing;
        private final Map<String, Ticket> active = new ConcurrentHashMap<>();
        private final AtomicInteger ticketSeq = new AtomicInteger();

        ParkingLot(List<Spot> spots, AllocationStrategy a, PricingStrategy p) { this.spots = spots; allocation = a; pricing = p; }

        Optional<Ticket> park(Vehicle v, Instant now) {
            for (Spot s : allocation.candidates(spots, v)) {
                if (s.tryOccupy()) {                                  // atomic: lose the race, try the next spot
                    Ticket t = new Ticket("T-" + ticketSeq.incrementAndGet(), v, s, now);
                    active.put(t.id(), t);
                    return Optional.of(t);
                }
            }
            return Optional.empty();
        }

        long exit(String ticketId, Instant now) {
            Ticket t = active.remove(ticketId);
            if (t == null) throw new IllegalArgumentException("unknown or used ticket " + ticketId);
            t.spot().release();
            return pricing.feeCents(t.vehicle(), Duration.between(t.entry(), now));
        }

        Map<Size, Long> freeBySize() {
            Map<Size, Long> m = new EnumMap<>(Size.class);
            for (Size s : Size.values()) m.put(s, spots.stream().filter(x -> x.size == s && x.isFree()).count());
            return m;
        }
    }

    public static void main(String[] args) {
        List<Spot> spots = new ArrayList<>();
        for (int level = 1; level <= 2; level++) {
            spots.add(new Spot("L" + level + "-S1", Size.SMALL, level));
            spots.add(new Spot("L" + level + "-M1", Size.MEDIUM, level));
            spots.add(new Spot("L" + level + "-L1", Size.LARGE, level));
        }
        ParkingLot lot = new ParkingLot(spots, SMALLEST_FIT,
                new HourlyPricing(Map.of(VehicleType.MOTORCYCLE, 100L, VehicleType.CAR, 250L, VehicleType.TRUCK, 600L)));

        Instant t0 = Instant.parse("2026-12-17T08:00:00Z");
        for (Vehicle v : List.of(new Vehicle("MC-1", VehicleType.MOTORCYCLE), new Vehicle("CAR-1", VehicleType.CAR),
                new Vehicle("CAR-2", VehicleType.CAR), new Vehicle("CAR-3", VehicleType.CAR), new Vehicle("TRUCK-1", VehicleType.TRUCK), new Vehicle("TRUCK-2", VehicleType.TRUCK))) {
            System.out.println(v.plate() + " -> " + lot.park(v, t0).map(t -> t.id() + " at " + t.spot().id).orElse("LOT FULL for this size"));
        }
        System.out.println("free: " + lot.freeBySize());
        System.out.printf("exit T-2 after 2h10m: fee %.2f%n", lot.exit("T-2", t0.plus(Duration.ofMinutes(130))) / 100.0);
        System.out.println("TRUCK-2 retry -> " + lot.park(new Vehicle("TRUCK-2", VehicleType.TRUCK), t0).map(t -> t.spot().id).orElse("full"));
        System.out.println("free: " + lot.freeBySize());
    }
}
```

```text title="Output"
MC-1 -> T-1 at L1-S1
CAR-1 -> T-2 at L1-M1
CAR-2 -> T-3 at L2-M1
CAR-3 -> T-4 at L1-L1
TRUCK-1 -> T-5 at L2-L1
TRUCK-2 -> LOT FULL for this size
free: {SMALL=1, MEDIUM=0, LARGE=0}
exit T-2 after 2h10m: fee 7.50
TRUCK-2 retry -> full
free: {SMALL=1, MEDIUM=1, LARGE=0}
```

The smallest-fit allocator put CAR-3 into a large spot once the medium spots ran out, so TRUCK-2 found no space, and a car leaving frees only a medium spot. Whether to reserve large spots for trucks is a policy choice worth discussing; it is one more allocation strategy.

## Extensions

- **Reservations**: a spot state `RESERVED` with expiry; the allocator skips reserved spots.
- **Electric charging spots**: a `features` set on `Spot` and a filter in the allocator; pricing adds energy used.
- **Display boards**: an observer notified on occupy and release, keeping per-level counters instead of scanning.
- **Payment**: a `PaymentProcessor` interface with card, cash and app implementations; exit completes only after payment.
- **Scale**: one lot per instance is fine; a city-wide system keeps spot state in a database with conditional updates.

## Interview questions

??? question "How do you stop two gates from assigning the same spot?"
    Each spot's state changes with an atomic compare-and-set; a gate that loses moves to the next candidate. No global lock is needed, so gates do not block each other. **Follow-up:** "With the state in a database?" `UPDATE spots SET vehicle = ? WHERE id = ? AND vehicle IS NULL` and check the updated row count.

??? question "Where does the fee logic live?"
    Behind a `PricingStrategy`, so hourly, flat, weekend or dynamic pricing can be swapped or composed without changing `ParkingLot`.

## Summary

Model spots, vehicles and tickets explicitly; isolate the policies that vary (allocation and pricing) behind strategies; make spot occupation atomic so concurrent gates stay correct without a global lock.
