---
level: Senior
priority: critical
summary: Elevator bank with a dispatcher that assigns hall calls by cost, per-car LOOK scheduling with stop sets, and a tick-based simulation you can run and extend.
objectives:
  - Model cars, requests and direction state
  - Implement LOOK scheduling and a cost-based dispatcher as replaceable strategies
  - Test the design with a deterministic simulation
related: [lld/01-foundations/03-design-patterns-essentials.md, lld/01-foundations/02-object-modelling.md]
---
# Elevator system

## Requirements

- A building with N floors and M cars.
- **Hall calls**: a person on floor f wants to go somewhere; the system assigns a car. (Destination dispatch: the person enters the destination at the hall panel, as in many modern buildings.)
- **Car behaviour**: serve stops in the current direction before reversing (the LOOK algorithm), so no request waits forever.
- Pluggable dispatch policy; deterministic simulation for testing.

## Design

```mermaid
classDiagram
    class Dispatcher {
        +request(from, to)
        +tick()
    }
    class Car {
        +int floor
        +Direction direction
        +TreeSet stops
        +step() String
    }
    class DispatchStrategy {
        <<interface>>
        +choose(List~Car~, from, to) Car
    }
    Dispatcher --> DispatchStrategy
    Dispatcher *-- Car
```

- Each **car** holds a sorted set of stops and a direction. Every tick it either opens its doors (if the current floor is a stop) or moves one floor.
- **LOOK**: keep going in the current direction while there are stops ahead; otherwise reverse; idle when there are none.
- The **dispatcher** asks a strategy for the best car. The cost here is the travel distance, counting the detour to the far end when the car is moving away.
- Pickups remember their destinations; when the doors open at the pickup floor, the destination becomes a stop.

## Code

```java title="ElevatorDemo.java"
import java.util.*;

public class ElevatorDemo {
    enum Direction { UP, DOWN, IDLE }

    static final class Car {
        final String id; int floor; Direction dir = Direction.IDLE;
        final TreeSet<Integer> stops = new TreeSet<>();
        final Map<Integer, List<Integer>> pickups = new HashMap<>();   // floor -> destinations of people waiting
        Car(String id, int floor) { this.id = id; this.floor = floor; }

        /** Distance to reach `f`, including the detour if the car is heading away from it. */
        int cost(int f) {
            if (dir == Direction.IDLE || stops.isEmpty()) return Math.abs(floor - f);
            boolean onTheWay = (dir == Direction.UP && f >= floor) || (dir == Direction.DOWN && f <= floor);
            if (onTheWay) return Math.abs(floor - f);
            int turn = dir == Direction.UP ? stops.last() : stops.first();
            return Math.abs(turn - floor) + Math.abs(turn - f);
        }

        void pickup(int from, int to) {
            pickups.computeIfAbsent(from, k -> new ArrayList<>()).add(to);
            stops.add(from);
        }

        /** One tick: open doors at a stop, or move one floor following LOOK. Returns an event or null. */
        String step() {
            if (stops.remove(floor)) {
                List<Integer> boarding = pickups.remove(floor);
                if (boarding != null) stops.addAll(boarding);
                if (stops.isEmpty()) dir = Direction.IDLE;
                return id + " doors open at " + floor + (boarding != null ? ", boarding to " + boarding : "");
            }
            if (stops.isEmpty()) { dir = Direction.IDLE; return null; }
            if (dir == Direction.IDLE) dir = stops.higher(floor) != null ? Direction.UP : Direction.DOWN;
            else if (dir == Direction.UP && stops.higher(floor) == null) dir = Direction.DOWN;
            else if (dir == Direction.DOWN && stops.lower(floor) == null) dir = Direction.UP;
            floor += dir == Direction.UP ? 1 : -1;
            return null;
        }
    }

    interface DispatchStrategy { Car choose(List<Car> cars, int from, int to); }
    static final DispatchStrategy NEAREST_EFFECTIVE = (cars, from, to) ->
            cars.stream().min(Comparator.comparingInt((Car c) -> c.cost(from)).thenComparing(c -> c.id)).orElseThrow();

    static final class Dispatcher {
        final List<Car> cars; final DispatchStrategy strategy; int time;
        Dispatcher(List<Car> cars, DispatchStrategy s) { this.cars = cars; strategy = s; }
        void request(int from, int to) {
            Car c = strategy.choose(cars, from, to);
            System.out.printf("t=%2d call %d->%d assigned to %s (at %d, cost %d)%n", time, from, to, c.id, c.floor, c.cost(from));
            c.pickup(from, to);
        }
        void tick() {
            for (Car c : cars) { String e = c.step(); if (e != null) System.out.printf("t=%2d %s%n", time, e); }
            time++;
        }
    }

    public static void main(String[] args) {
        Dispatcher d = new Dispatcher(List.of(new Car("A", 0), new Car("B", 10)), NEAREST_EFFECTIVE);
        Map<Integer, int[][]> calls = Map.of(
                0, new int[][]{{3, 7}, {8, 1}},
                2, new int[][]{{5, 9}},
                4, new int[][]{{2, 0}});
        for (int t = 0; t <= 16; t++) {
            for (int[] c : calls.getOrDefault(t, new int[0][])) d.request(c[0], c[1]);
            d.tick();
        }
        for (Car c : d.cars) System.out.println(c.id + " ends at floor " + c.floor + ", " + c.dir);
    }
}
```

```text title="Output"
t= 0 call 3->7 assigned to A (at 0, cost 3)
t= 0 call 8->1 assigned to B (at 10, cost 2)
t= 2 call 5->9 assigned to A (at 2, cost 3)
t= 2 B doors open at 8, boarding to [1]
t= 3 A doors open at 3, boarding to [7]
t= 4 call 2->0 assigned to B (at 7, cost 5)
t= 6 A doors open at 5, boarding to [9]
t= 9 A doors open at 7
t= 9 B doors open at 2, boarding to [0]
t=11 B doors open at 1
t=12 A doors open at 9
t=13 B doors open at 0
A ends at floor 9, IDLE
B ends at floor 0, IDLE
```

Car A picks up at 3, collects the passenger at 5 on the way up, and drops them at 7 and 9. Car B serves the trip from 8 to 1 and, because floor 2 is on its way down, also takes the call from 2 to 0.

## Extensions

- **Direction-aware hall calls**: a car moving up should not stop for someone going down; store requested direction with each pickup.
- **Capacity and load**: skip pickups when the car is full; the dispatcher's cost includes load.
- **Other strategies**: zoning (cars per floor range at peak times), energy-saving parking, destination grouping.
- **States**: doors opening, open, closing, moving, maintenance, emergency, as a state machine with timers.
- **Concurrency**: requests arrive from many panels; put them on a queue consumed by a single controller thread per bank, which avoids locking car state.

## Interview questions

??? question "Why LOOK rather than first-come-first-served?"
    FCFS makes the car zig-zag across the building; LOOK serves everything in one direction before reversing, which bounds waiting time and travel. **Follow-up:** "LOOK versus SCAN?" SCAN always goes to the last floor before reversing; LOOK reverses at the last requested stop, saving travel.

??? question "How do you test elevator logic?"
    A tick-based simulation with a fixed sequence of calls, as above, asserting events and final positions. Time is a parameter, not `Thread.sleep`.

## Summary

Each car runs LOOK over a sorted stop set; a dispatcher assigns calls to cars through a replaceable cost strategy; a deterministic tick simulation exercises the design, and a single controller thread per bank keeps car state free of races.
