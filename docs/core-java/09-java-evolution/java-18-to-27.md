---
level: Senior
priority: critical
objectives:
  - Describe what 21 and 25 change for server applications
  - Separate final from preview features in 26 and 27
  - Discuss JVM default changes that affect sizing and tuning
prereqs: [core-java/09-java-evolution/java-9-to-17.md]
related: [core-java/10-modern-java/virtual-threads.md, core-java/12-garbage-collection/low-latency.md, core-java/11-jvm/memory.md]
refs: [jdk21, jdk25, jdk26, jdk27, jep444, jep491, jep519, jep522, jep523, jep534, jep500, jep514, jep512]
---
# Java 18 to Java 27

## Java 18 to 20

- **18**: UTF-8 is the default charset everywhere (JEP 400); a simple static web server; **finalization deprecated for removal**.
- **19 and 20**: previews of virtual threads, record patterns and switch patterns; structured concurrency and scoped values incubating. `HashMap.newHashMap`.

The charset change deserves attention on Windows: `new FileReader(f)` used to follow the system code page. Pass a charset explicitly and the version no longer matters.

## Java 21 (September 2023, LTS)

| Feature | Problem it solves |
|---|---|
| **Virtual threads** (JEP 444) | One OS thread per blocking request limits concurrency; asynchronous code solves it but is hard to write and debug |
| **Pattern matching for `switch`**, **record patterns** | Type-dependent logic without casts, with exhaustiveness checks |
| **Sequenced collections** (JEP 431) | No common way to get the first, last or reversed elements |
| **Generational ZGC** (JEP 439) | ZGC used more CPU and stalled under high allocation rates |

```java title="Shapes.java"
import java.util.*;

public class Shapes {
    sealed interface Shape permits Circle, Rect {}
    record Circle(double r) implements Shape {}
    record Rect(double w, double h) implements Shape {}

    static String describe(Shape s) {
        return switch (s) {
            case Circle(double r) when r > 10 -> "big circle";
            case Circle c -> "circle " + c.r();
            case Rect(var w, var h) -> "rect " + w * h;
        };
    }
    public static void main(String[] args) {
        System.out.println(describe(new Circle(11)) + ", " + describe(new Rect(2, 3)));
        System.out.println(new ArrayList<>(List.of(1, 2, 3)).reversed().getFirst());
    }
}
```

```text title="Output"
big circle, rect 6.0
3
```

## Java 22 to 24

- **22**: foreign function and memory API final; unnamed variables `_`; region pinning in G1, so JNI critical sections no longer block collection; multi-file source launch.
- **23**: ZGC is generational by default; Markdown in Javadoc. String templates withdrawn.
- **24**: **stream gatherers** final; **`synchronized` no longer pins virtual threads** in nearly all cases (JEP 491); class-file API final; ahead-of-time class loading and linking; Security Manager permanently disabled; non-generational ZGC removed; post-quantum key encapsulation and signatures.

## Java 25 (September 2025, LTS)

| Feature | Status | Note |
|---|---|---|
| Scoped values (JEP 506) | final | Immutable, bounded alternative to many `ThreadLocal` uses |
| Flexible constructor bodies (JEP 513) | final | Statements before `super()` |
| Module import declarations (JEP 511) | final | `import module java.base;` |
| Compact source files (JEP 512) | final | Programs without a class declaration |
| Key derivation function API (JEP 510) | final | |
| **Compact object headers** (JEP 519) | product option, off by default | `-XX:+UseCompactObjectHeaders` |
| Generational Shenandoah (JEP 521) | product option | |
| AOT cache ergonomics and method profiles (JEPs 514, 515) | final | One-step creation; faster warm-up |
| Structured concurrency, stable values, primitive patterns | preview | APIs still changing |

```java title="Compact.java"
void main() {
    var langs = List.of("Java", "Kotlin");     // java.base is imported implicitly
    IO.println("Hello from " + langs.getFirst());
}
```

```text title="Output"
Hello from Java
```

## Java 26 (March 2026)

- **HTTP/3** in the HTTP client (JEP 517), opt-in per client or request.
- **G1 throughput** improved by a second card table that reduces synchronization between application and GC threads (JEP 522).
- **Warnings when deep reflection mutates `final` fields** (JEP 500).
- AOT object caching works with any collector, including ZGC (JEP 516).
- Applet API removed.
- Preview: structured concurrency (sixth), lazy constants (renamed from stable values), primitive patterns.

## Java 27 (September 2026, current)

- **G1 is the default in all environments** (JEP 523). Previously the JVM silently picked Serial on machines with one CPU or less than 1792 MB of memory, which surprised many small containers.
- **Compact object headers are on by default** (JEP 534): 8 bytes instead of 12. The JEP cites 22% less heap and 8% less CPU for SPECjbb2015 in one setting. Disable with `-XX:-UseCompactObjectHeaders`.
- Hybrid **post-quantum key exchange** for TLS 1.3 (JEP 527).
- JFR can redact sensitive data in process (JEP 536).
- Preview or incubating: structured concurrency (seventh, with API changes), lazy constants (third), primitive patterns (fifth), PEM encodings (third), Vector API (twelfth incubator).

!!! info "What was checked for this page"
    Feature lists come from the OpenJDK release pages linked below. Code on this site was executed on JDK 26. Statements about JDK 27 behaviour are taken from the JEPs and were not measured here.

## Engineering scenario: 17 to 25 for a Spring service

| Gain | Why |
|---|---|
| Simple blocking code at high concurrency | Virtual threads, without the pinning caveat of 21 |
| Lower memory | Compact headers (opt in on 25), G1 improvements |
| Faster starts | AOT cache trained in the build pipeline |
| Cost | Update agents and bytecode libraries; check `ThreadLocal` caches that assume few threads; check `final`-field injection before moving beyond 25 |

## Interview questions

??? question "What would make you choose 25 over 21 for virtual threads?"
    JEP 491, delivered in 24. On 21, blocking while holding a monitor pins the carrier, and a few slow calls inside `synchronized` can exhaust the carriers and stall the whole service. On 25 that is nearly always harmless. Pinning remains for native frames and some class-initialization cases.

??? question "How do compact headers save memory?"
    The 64-bit mark word and the (compressed) class pointer are merged into one 64-bit header. The class pointer shrinks to 22 bits. Small objects dominate most heaps, so 4 bytes less before alignment often saves 8 bytes per object.

??? question "Your container has one CPU and 1 GB. Which collector runs on 25 and on 27?"
    On 25 the JVM is not "server class" there and selects Serial. On 27 it selects G1. Set the collector explicitly if you care, so upgrades do not change it silently.

## Exercises

1. Run `java -XX:+PrintFlagsFinal -version | grep -E "Use.*GC|CompactObject"` on each JDK you have and compare.
2. Build an AOT cache for a small service and measure start-up with and without it.

## Summary

21 changed how we write concurrent servers and 25 made that robust. 26 and 27 mostly improve defaults: G1 everywhere, smaller objects, safer finals.
