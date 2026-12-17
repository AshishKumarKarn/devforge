---
level: Senior
priority: critical
objectives:
  - Explain how a partially constructed object can be seen
  - List the safe publication idioms and what each relies on
  - Explain final field semantics and their limits
  - Analyse double-checked locking line by line
prereqs: [core-java/13-java-memory-model/happens-before.md]
related: [core-java/04-strings/immutability.md, core-java/11-jvm/class-loading.md]
refs: [jls17, dcl, jep531, jep500, jsr133faq]
---
# Safe publication and final fields

## Why publication is a problem

*Publishing* means making an object reachable by other threads. This looks like one step:

```java
config = new Config("db1", 5432);
```

It is at least three: allocate memory, run the constructor's writes, store the reference in `config`. Nothing in a single thread requires the last two to stay in that order. So another thread may see the **reference before the fields**:

```mermaid
sequenceDiagram
    participant A as Thread A
    participant H as Heap
    participant B as Thread B
    A->>H: allocate, fields are default
    A->>H: config = reference (moved up)
    B->>H: config != null
    B->>H: reads port
    H-->>B: 0
    A->>H: port = 5432
```

Thread B uses an object with port 0. No exception, no trace, and no way to reproduce it reliably.

## The safe idioms

| Idiom | Relies on |
|---|---|
| `static` initializer | class initialization lock |
| `volatile` field or `AtomicReference` | volatile rule |
| Field guarded by a lock, on both sides | monitor rule |
| Concurrent collection or `BlockingQueue` | their documented HB |
| `final` field of a properly constructed object | final field semantics |
| Before `thread.start()` or `executor.submit()` | start rule, submission rule |

## Final field semantics

JLS 17.5 says there is a *freeze* at the end of the constructor. A thread that gets the reference **in any way, even through a race**, sees:

- the correct values of `final` fields, and
- everything reachable through them **as it was at the freeze**.

```java title="FinalVsPlain.java"
import java.util.*;

public class FinalVsPlain {
    static final class Holder {
        final Map<String, Integer> ports;       // guaranteed, including the map's content
        int plain;                              // not guaranteed under racy publication
        Holder() {
            var m = new HashMap<String, Integer>();
            m.put("db", 5432);
            ports = m;
            plain = 7;
        }
    }
    static Holder shared;                       // deliberately neither volatile nor locked

    public static void main(String[] args) throws Exception {
        Thread t = new Thread(() -> {
            Holder h;
            while ((h = shared) == null) Thread.onSpinWait();
            System.out.println(h.ports.get("db"));
        });
        t.start();
        shared = new Holder();
        t.join();
    }
}
```

```text title="Output"
5432
```

`h.ports.get("db")` must print 5432 *if a non-null reference is read*. Reading `h.plain` could legally give 0. (That the reader ever leaves its loop is not guaranteed by the JMM, since `shared` is plain; in practice `onSpinWait` prevents hoisting.)

**Limits**

- `this` must not escape during construction: no registering listeners, starting threads or storing `this` in a static field.
- Changes to the map *after* construction are not covered.
- Reflection that writes final fields breaks the guarantee. JDK 26 warns about that (JEP 500).

This is why truly immutable classes such as `String` are safe to share without any synchronization.

## Double-checked locking

```java
class Service {
    private static volatile Service instance;       // volatile is essential
    static Service get() {
        Service s = instance;                       // (1) one volatile read on the fast path
        if (s == null) {
            synchronized (Service.class) {
                s = instance;                       // (2) check again under the lock
                if (s == null) instance = s = new Service();   // (3)
            }
        }
        return s;
    }
}
```

- **Without `volatile`**, a thread at (1) may see a non-null reference to an incompletely constructed object. The lock does not help, because that thread never acquired it. The reader has no HB edge with the writer.
- **Check (2)** is necessary because another thread may have created the instance while we waited for the lock.
- **The local variable** saves a second volatile read and prevents returning a different value than was checked.

Before Java 5, not even `volatile` fixed it, because ordinary writes could be reordered around a volatile write. JSR-133 changed that.

### Better alternatives

```java
// Holder idiom: lazy, no volatile, the JVM does the locking
class Settings {
    private Settings() {}
    private static class Holder { static final Settings INSTANCE = new Settings(); }
    static Settings get() { return Holder.INSTANCE; }
}

// Enum: also safe against reflection and serialization
enum Registry { INSTANCE }
```

The holder works because class initialization takes place at first access, under a lock, with HB to every later user. Use double-checked locking only for lazy **instance** fields.

!!! info "Lazy constants"
    `LazyConstant.of(() -> load())` expresses exactly this: computed at most once, thread-safe, and treated as a constant by the JIT. It is in its third preview in JDK 27 (JEP 531), so not for production yet.

## Engineering scenario

A routing table was loaded into a `HashMap`, completely filled, and assigned to a plain field, with a comment "never modified after loading". On x86 it worked for three years. After a move to ARM servers, one request in several million failed with a `NullPointerException` *inside* `HashMap.get`. The reader had seen the new map reference before the map's table. Making the field `volatile`, or `final` in an immutable holder, or using `Map.copyOf` **plus** a volatile field repaired it. "Never modified" was true. "Safely published" was not.

## Interview questions

??? question "Is an object with only final fields always thread-safe?"
    Its final fields and what was reachable at construction are visible correctly. If a field refers to a mutable object that somebody changes later, you need synchronization for that. And `this` must not have escaped.

??? question "What is the difference between effectively immutable and immutable here?"
    Effectively immutable objects are not changed after publication but have non-final fields. They are safe only if *published* safely. Immutable objects with final fields are safe even if published through a race.

??? question "Is a race on a plain field holding an immutable object harmless?"
    Often called *benign*: readers see either null, an old or the new object, and each is intact. But there is no guarantee that the new value is ever seen, and two reads of the field may return the new object first and then null. Read once into a local. Better, pay for `volatile`, since a volatile read on current hardware is cheap.

??? question "Can a constructor start a thread?"
    It may, but should not. The thread can see the object before the freeze, so even final fields are not guaranteed. Subclass constructors have not even run yet. Use a factory that constructs first and starts afterwards.

## Exercises

1. List all reasons why this is wrong: `class A { static A a; final int x; A() { a = this; x = 5; } }`.
2. Write a jcstress test for unsafe publication, and compare plain, volatile and final fields.

## Summary

Publishing must be ordered. Use static initialization, volatile, locks, concurrent containers or final fields. Final fields protect even under races, if `this` does not escape. Double-checked locking needs volatile; the holder idiom usually needs nothing.
