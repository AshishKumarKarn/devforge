---
level: Senior
objectives:
  - List what immutability buys in security, concurrency and caching
  - Design a deeply immutable class and spot the leaks
  - Apply defensive copying in the right order
  - Explain why final fields matter beyond preventing reassignment
prereqs: [core-java/04-strings/index.md]
related: [core-java/13-java-memory-model/safe-publication.md, core-java/10-modern-java/index.md]
refs: [jls17, api-record, jep395, jep500]
---
# Immutable class design

## Why String is immutable

- **Pooling** is safe only if no holder can change the shared object.
- **Security.** A path or class name validated once cannot be altered before it is used.
- **Thread safety** without locks.
- **Hash caching** and dependable use as a map key.

These are the benefits of *every* immutable class. The cost is allocation when values change, which young-generation collection makes cheap.

## The recipe

1. Make the class `final`, or a record.
2. Make every field `private final`.
3. Provide no mutators. "Changes" return new instances.
4. Copy mutable inputs on the way in and mutable state on the way out.
5. Do not let `this` escape during construction.

```java title="Itinerary.java"
import java.util.*;

public final class Itinerary {
    private final String traveller;
    private final List<String> stops;
    private final Date departure;                  // a mutable legacy type, on purpose

    public Itinerary(String traveller, List<String> stops, Date departure) {
        this.departure = new Date(departure.getTime());   // copy first
        this.stops = List.copyOf(stops);
        this.traveller = Objects.requireNonNull(traveller);
        if (this.departure.getTime() < 0)                 // then validate the copy
            throw new IllegalArgumentException("departure before 1970");
    }
    public List<String> stops() { return stops; }                       // already unmodifiable
    public Date departure() { return new Date(departure.getTime()); }   // copy on the way out
    public Itinerary withStop(String stop) {
        var next = new ArrayList<>(stops);
        next.add(stop);
        return new Itinerary(traveller, next, departure);
    }

    public static void main(String[] args) {
        var input = new ArrayList<>(List.of("DEL", "DXB"));
        var trip = new Itinerary("asha", input, new Date(0));
        input.clear();
        trip.departure().setTime(5);
        System.out.println(trip.stops() + " " + trip.departure().getTime());
        System.out.println(trip.withStop("LHR").stops() + " " + trip.stops());
    }
}
```

```text title="Output"
[DEL, DXB] 0
[DEL, DXB, LHR] [DEL, DXB]
```

### Copy, then validate

Validating the caller's object and copying afterwards leaves a window in which another thread can change it. This time-of-check to time-of-use flaw is why the copy comes first.

### View or copy?

| Call | Result | Source changes visible? |
|---|---|---|
| `Collections.unmodifiableList(x)` | read-only **view** | yes |
| `List.copyOf(x)` | immutable copy, or the same instance if already immutable | no |
| `stream.toList()` | unmodifiable, allows nulls | no |

Both are shallow. A `List.copyOf` of mutable `Account` objects is an immutable list of mutable things.

## Records are shallowly immutable

```java
public record Team(String name, List<String> members) {
    public Team {                          // compact constructor
        members = List.copyOf(members);    // without this, the caller keeps a handle
    }
}
```

Records give final fields and value-based `equals` for free. Deep immutability is still your job.

## final fields and other threads

If all fields are `final` and `this` does not escape, any thread that obtains a reference sees the correctly constructed values, **even if the reference was published through a data race**. No other field type has that guarantee. An "effectively immutable" class without `final` is safe only when published safely. [Chapter 13](../13-java-memory-model/safe-publication.md) explains why.

!!! info "Final is becoming more final"
    Deep reflection can still overwrite instance `final` fields in ordinary classes, but not in records or hidden classes. JDK 26 issues warnings when that happens (JEP 500), as preparation for denying it by default. Audit old libraries that inject into final fields.

## Engineering scenario: configuration reload

A service held configuration in a mutable object with setters and reloaded it field by field. Requests during a reload saw the new host with the old port. The fix is an immutable snapshot behind one volatile reference:

```java
private volatile Config config = Config.load();
void reload() { config = Config.load(); }     // atomic swap of a complete snapshot
void handle(Request r) {
    Config c = config;                         // read once, use throughout
    connect(c.host(), c.port());
}
```

Reading `config` twice in `handle` would bring the bug back.

## Interview questions

??? question "Is a class with only final fields immutable?"
    No. A final field can refer to a mutable object. It also needs no leaked references to mutable internals, no `this` escape, and protection from mutable subclasses.

??? question "How do you build an immutable object with fifteen optional fields?"
    A mutable builder confined to one thread and an immutable product, with cross-field validation in `build()`. Or group related fields into smaller records, which often shows that fifteen fields were three concepts.

??? question "Does immutability hurt GC?"
    Usually not. Short-lived objects die in Eden and cost nothing to reclaim. Immutable objects also never create old-to-young references after construction, which means less remembered-set work. The exception is large structures copied often; use persistent structures or controlled mutation there.

## Exercises

1. Find three leaks in `final class Report { private final byte[] data; private final Map<String, List<String>> tags; }` with ordinary getters.
2. Make a deep-immutable version and write a test that tries to break it.

## Summary

Final class, final fields, copy in, copy out, validate the copy, no escaping `this`. You gain free thread safety, safe sharing and reliable map keys, and lose only some short-lived allocation.
