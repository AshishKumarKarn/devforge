---
level: Senior
objectives:
  - Explain what changed for developers and operators from 9 to 17
  - Describe strong encapsulation and its migration effects
prereqs: [core-java/09-java-evolution/java-1-to-8.md]
related: [core-java/10-modern-java/modules.md, core-java/10-modern-java/index.md, core-java/12-garbage-collection/g1.md]
refs: [jdk9, jdk11, jdk17, jep261, jep248, jep403, jep374, jep321, jep361, jep395, jep409]
---
# Java 9 to Java 17

## Java 9 (September 2017)

- **Modules** (JEP 261): reliable configuration and strong encapsulation. The JDK itself was split up. See [Modules](../10-modern-java/modules.md).
- **G1 as default** on server-class machines (JEP 248), replacing Parallel.
- **Compact strings**, `invokedynamic` concatenation, segmented code cache.
- **API**: `List.of` and friends, `Optional.ifPresentOrElse` and `stream`, `takeWhile` and `dropWhile`, `ProcessHandle`, `VarHandle`, `StackWalker`, `CompletableFuture.orTimeout`.
- **Tools**: `jshell`, `jlink`, multi-release jars. `--release` flag.

## Java 10 and 11 (2018)

- **10**: `var` for local variables; container awareness for CPU and memory limits (also backported to 8u191); application class-data sharing.
- **11 (LTS)**: standard **HTTP client** with HTTP/2 and async; `var` in lambda parameters; `String.isBlank`, `strip`, `lines`, `repeat`; `Files.readString`; run a source file with `java Hello.java`; TLS 1.3; Flight Recorder open-sourced; ZGC and Epsilon experimental; nest-based access. **Java EE and CORBA modules removed.**

```java title="Http.java"
import java.net.URI;
import java.net.http.*;
import java.time.Duration;

public class Http {
    private static final HttpClient CLIENT = HttpClient.newBuilder()   // reuse: it owns the pool
        .connectTimeout(Duration.ofSeconds(2)).build();

    static HttpRequest request(String url) {
        return HttpRequest.newBuilder(URI.create(url)).timeout(Duration.ofSeconds(3))
            .header("Accept", "application/json").GET().build();
    }
    static String fetch(String url) throws Exception {
        return CLIENT.send(request(url), HttpResponse.BodyHandlers.ofString()).body();
    }
    public static void main(String[] args) {
        System.out.println(request("https://example.com/a").timeout().orElseThrow());
    }
}
```

```text title="Output"
PT3S
```

Before this, the choices were the awkward `HttpURLConnection` or a third-party library. Note the **two** timeouts: connect and whole request. Neither has a default.

## Java 12 to 16

| Release | Final features worth knowing |
|---|---|
| 12 | `Collectors.teeing`; G1 returns unused memory and can abort mixed collections; Shenandoah experimental |
| 13 | ZGC returns memory; legacy socket API reimplemented, which later helped virtual threads |
| 14 | **Switch expressions**; **helpful NullPointerExceptions**; **CMS removed** |
| 15 | **Text blocks**; ZGC and Shenandoah production ready; biased locking disabled; hidden classes; Nashorn removed |
| 16 | **Records**; **pattern matching for `instanceof`**; `Stream.toList()`; Elastic Metaspace; Unix domain sockets; internals strongly encapsulated by default |

```java title="Npe.java"
public class Npe {
    record Address(String city) {}
    record User(Address address) {}
    public static void main(String[] args) {
        User user = new User(null);
        try { System.out.println(user.address().city().length()); }
        catch (NullPointerException e) { System.out.println(e.getMessage()); }
    }
}
```

```text title="Output"
Cannot invoke "Npe$Address.city()" because the return value of "Npe$User.address()" is null
```

**Why biased locking went away.** It optimized a lock used by a single thread, typical of old synchronized collections such as `Vector`. Modern code uses unsynchronized collections, the revocation step needed safepoints, and the machinery complicated the VM. "Biased, then lightweight, then heavyweight" is therefore a pre-15 answer.

## Java 17 (September 2021, LTS)

- **Sealed classes** (JEP 409).
- **Strong encapsulation** of JDK internals without the `--illegal-access` escape (JEP 403).
- Always-strict floating point, so `strictfp` became redundant.
- Enhanced random number generators; context-specific deserialization filters; macOS on AArch64.
- Security Manager deprecated for removal.

### What strong encapsulation means in operation

```text
java.lang.reflect.InaccessibleObjectException: Unable to make field private final
byte[] java.lang.String.value accessible: module java.base does not "opens java.lang" to unnamed module
```

First upgrade the library. If impossible, open precisely what it needs: `--add-opens java.base/java.lang=ALL-UNNAMED`. Record each such flag as technical debt with an owner.

## Interview questions

??? question "Why does List.of throw on contains(null)?"
    These collections reject nulls consistently, including in queries, to expose bugs early. It surprises code migrated from `Arrays.asList`.

??? question "Is var dynamic typing?"
    No. The compiler infers a static type from the initializer, and the bytecode is the same. It hides the type from the *reader*, so use it where the right-hand side makes the type obvious. `var list = new ArrayList<>()` infers `ArrayList<Object>`, which is rarely what you meant.

??? question "What did G1 replace and who may regret it?"
    It replaced Parallel as the default on server machines. Batch jobs that only care about throughput may still run faster on Parallel, so set the collector explicitly for them.

## Exercises

1. Take a small Java 8 project, run it on 17 unchanged, and note each failure and its JEP.
2. Convert an `if/else instanceof` chain to the patterns available in 17.

## Summary

Java 9 changed the platform's structure, 10 to 16 delivered language features in small steps, and 17 consolidated both with sealed types and closed internals.
