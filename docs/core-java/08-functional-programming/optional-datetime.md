---
level: Intermediate
objectives:
  - Use Optional as a return type and avoid its anti-patterns
  - Choose the correct java.time type for a business question
  - Handle time zones, DST and durations without bugs
related: [core-java/08-functional-programming/streams.md, core-java/04-strings/immutability.md]
refs: [api-optional, api-time]
---
# Optional and the Date and Time API

## Optional

**Why it exists.** A method that may find nothing used to return null, and nothing in the signature warned the caller. `Optional<T>` puts absence in the return type. It was designed for **return values**, primarily in stream results, not as a general "maybe" type.

```java title="Greeting.java"
import java.util.*;

public class Greeting {
    record Address(String city) {}
    record User(String name, Address address) {}
    static Optional<User> find(int id) {
        return switch (id) {
            case 1 -> Optional.of(new User("asha", new Address("Pune")));
            case 2 -> Optional.of(new User("ravi", null));
            default -> Optional.empty();
        };
    }
    static String expensive() { System.out.print("(computed) "); return "unknown"; }

    public static void main(String[] args) {
        for (int id = 1; id <= 3; id++)
            System.out.println(find(id).map(User::address).map(Address::city).orElse("unknown"));
        System.out.println(find(1).map(User::name).orElse(expensive()));
        System.out.println(find(1).map(User::name).orElseGet(Greeting::expensive));
    }
}
```

```text title="Output"
Pune
unknown
unknown
(computed) asha
asha
```

`map` turns a null result into empty, so chains are null-safe. `orElse` **always evaluates** its argument; `orElseGet` only when needed. With `orElse(createInDatabase())` that difference is a production bug.

Avoid: `Optional` fields (extra object, not `Serializable`), parameters (callers now have three cases, including null), collections of optionals, `isPresent()` followed by `get()`, and returning null from an `Optional` method. Use `orElseThrow()` rather than `get()`, since it states the intent.

## java.time

**Why the old API failed.** `java.util.Date` is mutable, is an instant pretending to be a date, has months starting at 0, and prints in the default zone. `SimpleDateFormat` is not thread-safe, and sharing one silently corrupts results.

| Question | Type |
|---|---|
| When did it happen? (logs, events, created_at) | `Instant` |
| What is on the calendar? (birthday, invoice date) | `LocalDate` |
| What does the wall clock say, zone unspecified? | `LocalDateTime` |
| A future meeting at 9:00 in New York | `ZonedDateTime`, or local time plus zone ID |
| A fixed offset for wire formats | `OffsetDateTime` |
| Elapsed machine time | `Duration` |
| Calendar amounts | `Period` |

All types are immutable and thread-safe, and so is `DateTimeFormatter`.

```java title="Dst.java"
import java.time.*;

public class Dst {
    public static void main(String[] args) {
        ZoneId ny = ZoneId.of("America/New_York");
        var before = ZonedDateTime.of(2025, 3, 8, 12, 0, 0, 0, ny);       // clocks change next morning
        System.out.println(before.plusDays(1));
        System.out.println(before.plusHours(24));
        System.out.println(LocalDateTime.of(2025, 3, 9, 2, 30).atZone(ny));  // this time never existed
        System.out.println(LocalDate.of(2025, 1, 31).plusMonths(1));
    }
}
```

```text title="Output"
2025-03-09T12:00-04:00[America/New_York]
2025-03-09T13:00-04:00[America/New_York]
2025-03-09T03:30-04:00[America/New_York]
2025-02-28
```

"One day later" and "24 hours later" are different questions. Ask the business which one it means.

### Storing future events

For a future appointment, do **not** convert to UTC and discard the zone. Governments change DST rules, and the stored instant would then show the wrong local time. Store the local date-time and the **zone ID**, and derive the instant. For past events, `Instant` is right.

### Testable time

```java
class TokenService {
    private final Clock clock;
    TokenService(Clock clock) { this.clock = clock; }
    boolean expired(Instant expiry) { return !Instant.now(clock).isBefore(expiry); }
}
```

Inject `Clock`; use `Clock.fixed` in tests. For measuring elapsed time use `System.nanoTime()`, which is monotonic. `currentTimeMillis` jumps when NTP adjusts the clock.

## Interview questions

??? question "Why is Optional not Serializable and why does that matter?"
    It signals the intended use: a transient return value and not state. It will probably become a value class, and fixing a serial form would restrict that. Entities and DTOs should have plain nullable fields, with an `Optional`-returning getter if helpful.

??? question "A daily job runs at 02:30 in Europe/Berlin. What happens at the DST changes?"
    In spring that time does not exist and in autumn it occurs twice, so the job is skipped, shifted or run twice depending on the scheduler. Schedule outside the window or in UTC, and make the job idempotent per business date.

??? question "How do you compare an OffsetDateTime with a ZonedDateTime?"
    Convert both to `Instant`. `equals` on `ZonedDateTime` also compares zone and offset, so equal instants can be unequal objects.

## Exercises

1. Compute the next business day given a holiday set, using a `TemporalAdjuster`.
2. Find every `new Date()` or `LocalDateTime.now()` without a clock in one module and judge the risk.

## Summary

`Optional` documents absence in return types; mind eager `orElse`. In `java.time`, pick the type that matches the question, keep the zone for future events, inject `Clock`, and measure durations with a monotonic source.
