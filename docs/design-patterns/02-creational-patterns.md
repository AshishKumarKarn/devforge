---
level: Intermediate
summary: Creational patterns in modern Java, a builder with validation and an immutable record result, static factories with names and caching, factory method through a Supplier, safe singletons with enum and the holder idiom in one runnable program, and why dependency injection replaced most hand-made factories and singletons.
objectives:
  - Build objects with many optional parts readably and safely
  - Choose between constructors, static factories and builders
  - Avoid singleton and factory designs that hurt testing
related: [design-patterns/01-patterns-in-modern-java.md, design-patterns/06-patterns-in-spring-and-the-jdk.md, lld/01-foundations/03-design-patterns-essentials.md]
refs: [gof-book, effective-java]
---
# Creational patterns

## The program

```java title="Creational.java"
import java.util.*;
import java.util.function.Supplier;

/** Builder for many optional parameters, static factories with names and caching, and the two safe singletons. */
public class Creational {
    // Builder: readable construction, validation in one place, immutable result.
    record HttpRequest(String method, String url, Map<String, String> headers, int timeoutMs, String body) {
        static Builder get(String url) { return new Builder("GET", url); }
        static Builder post(String url, String body) { return new Builder("POST", url).body(body); }
        static final class Builder {
            private final String method, url; private final Map<String, String> headers = new LinkedHashMap<>(); private int timeoutMs = 2000; private String body = "";
            private Builder(String m, String u) { method = m; url = u; }
            Builder header(String k, String v) { headers.put(k, v); return this; }
            Builder timeoutMs(int t) { if (t <= 0) throw new IllegalArgumentException("timeout"); timeoutMs = t; return this; }
            Builder body(String b) { body = b; return this; }
            HttpRequest build() { return new HttpRequest(method, url, Map.copyOf(headers), timeoutMs, body); }
        }
    }

    // Static factory: a name, may cache, may return a subtype.
    sealed interface Currency permits Iso {}
    record Iso(String code) implements Currency {}
    static final Map<String, Iso> CACHE = new HashMap<>();
    static Currency of(String code) { return CACHE.computeIfAbsent(code.toUpperCase(Locale.ROOT), Iso::new); }

    // Singletons: enum (serialization- and reflection-safe) and the lazy holder idiom.
    enum IdGenerator { INSTANCE; private long next = 1000; synchronized long next() { return next++; } }
    static final class Config { private Config() { System.out.println("  Config created on first use"); }
        private static final class Holder { static final Config INSTANCE = new Config(); }
        static Config get() { return Holder.INSTANCE; } }

    // Factory method via a supplier: the caller decides what to create.
    static <T extends Collection<String>> T collect(Supplier<T> factory, String... items) { T c = factory.get(); c.addAll(List.of(items)); return c; }

    public static void main(String[] args) {
        HttpRequest r = HttpRequest.post("https://api.example/orders", "{\"sku\":42}").header("Idempotency-Key", "k-1").timeoutMs(500).build();
        System.out.println(r);
        System.out.println("same cached instance: " + (of("eur") == of("EUR")));
        System.out.println("ids " + IdGenerator.INSTANCE.next() + ", " + IdGenerator.INSTANCE.next());
        System.out.println("before Config.get()"); Config.get(); Config.get();
        System.out.println(collect(TreeSet::new, "b", "a", "b") + " " + collect(ArrayList::new, "b", "a", "b"));
    }
}
```

```text title="Output"
HttpRequest[method=POST, url=https://api.example/orders, headers={Idempotency-Key=k-1}, timeoutMs=500, body={"sku":42}]
same cached instance: true
ids 1000, 1001
before Config.get()
  Config created on first use
[a, b] [b, a, b]
```

## Builder

Use a builder when an object has **many parameters, several optional**, and you want an immutable result. It replaces telescoping constructors (`new HttpRequest("POST", url, null, 0, body)`, which reads as nothing) and validates in one place. Named entry points (`HttpRequest.post(url, body)`) enforce what is required. `Map.copyOf` makes the result truly immutable.

For records with two or three fields, a constructor is clearer than a builder. Lombok's `@Builder` saves typing but hides the validation point.

## Static factory methods

`Currency.of("EUR")`, `List.of(...)`, `Optional.empty()`, `Duration.ofSeconds(5)`:

- They have **names** (`ofSeconds` versus `ofMillis` with the same parameter type).
- They can **cache** or return shared instances (`of("eur") == of("EUR")` above, `Boolean.valueOf`).
- They can return a **subtype** or a hidden implementation (`List.of` returns internal immutable lists).

Prefer them over public constructors for value-like types (Effective Java, item 1).

## Factory method and abstract factory

The GoF **factory method** lets subclasses decide what to create; **abstract factory** creates families of related objects (a UI toolkit's buttons and menus per platform). In modern code, both usually become **a `Supplier` or function passed in** (`collect(TreeSet::new, ...)`) or a **bean chosen by configuration** in the DI container.

```mermaid
sequenceDiagram
    %% narration: The client asks the builder for a request, sets optional parts, and calls build. Validation happens in the
    %% narration: setters and in build, and the result is an immutable record. The client never sees a half-built object.
    participant C as client code
    participant B as HttpRequest.Builder
    participant R as HttpRequest record
    C->>B: HttpRequest.post(url, body), required parts
    C->>B: header Idempotency-Key, timeoutMs 500
    B->>B: validate each value, timeout must be positive
    C->>B: build()
    B->>R: new record with Map.copyOf(headers)
    R-->>C: immutable, complete request
```

## Singleton

If you need exactly one instance in a plain JVM, use an **enum** (safe against reflection and serialisation) or the **holder idiom** (lazy and thread-safe through class initialisation, as the output shows: created on first `get()`). Double-checked locking is correct only with `volatile` and is never needed now.

In applications, **do not hand-roll singletons**: they are global state, hard to replace in tests, and hide dependencies. Let the DI container create one instance (Spring beans are singletons by default, [lesson 6](06-patterns-in-spring-and-the-jdk.md)) and inject it.

## Interview angle

??? question "When do you use a builder?"
    For objects with many parameters, especially optional ones, where constructors would be unreadable, and when you want validation in one place and an immutable result. Not for two or three required fields, where a constructor or record is clearer.

??? question "How do you implement a thread-safe singleton, and should you?"
    An enum with one constant, or a lazy holder class whose static field is initialised on first access. But in application code prefer a container-managed single instance injected where needed, because hand-made singletons are global state that makes testing and changing implementations hard.
