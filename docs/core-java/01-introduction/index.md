---
level: Foundation
objectives:
  - Explain why Java targeted a virtual machine instead of hardware, and what that decision costs
  - Distinguish JDK, JRE and JVM, including what changed when the JRE stopped shipping
  - Place any Java release on the timeline and reason about LTS and support policy
  - Trace a program from source to machine code
related: [core-java/01-introduction/bytecode.md, core-java/09-java-evolution/index.md, core-java/11-jvm/index.md]
refs: [jls, jvms2, jdk25, jdk27, jep12, roadmap]
---
# Java and its platform

## Why Java exists

In the early 1990s, shipping software to many kinds of device meant recompiling C or C++ per CPU and per operating system, then debugging each port separately. Pointer errors made every one of those ports a security and stability risk. The team at Sun, led by James Gosling, changed two things:

1. **Compile to an abstract machine.** The compiler emits bytecode for a specified virtual CPU. Anyone who implements that specification can run the program.
2. **Make memory safety a property of the language.** No pointer arithmetic, bounds-checked arrays, verified bytecode and automatic memory reclamation.

The cost was speed. Java 1.0 interpreted bytecode and deserved its slow reputation. HotSpot's adaptive compiler later turned the same design into an advantage: a JIT compiler sees the actual CPU, the loaded classes and the observed types, none of which an ahead-of-time C compiler knows.

## JVM, JRE, JDK

```mermaid
flowchart TB
    subgraph JDK["JDK: what you install today"]
        T["Tools: javac, jcmd, jfr, jlink, jpackage, jshell"]
        subgraph JRE["Runtime image"]
            L["Class libraries as modules: java.base, java.sql, java.net.http"]
            subgraph JVM["JVM, e.g. HotSpot"]
                CL["Class loading"]
                EE["Interpreter and JIT"]
                GC["Memory manager"]
            end
        end
    end
```

- The **JVM** is first a *specification* (JVMS). HotSpot, OpenJ9 and GraalVM Native Image are different products with different relationships to it. Native Image, for example, compiles ahead of time under a closed-world assumption and does not load arbitrary new classes at run time.
- The **JRE** is JVM plus class libraries. Since JDK 11, Oracle and OpenJDK ship no separate JRE. You build a trimmed runtime with `jlink` instead.
- The **JDK** adds development and diagnostic tools.

!!! warning "A subtle interview point"
    "Java is platform independent" is imprecise. *Bytecode* is platform independent. The JVM is a native program built per OS and architecture. Independence also leaks at the edges: file paths, default locale, thread scheduling, native libraries, and (before JDK 18 made UTF-8 the default charset) text encoding.

## Is Java compiled or interpreted?

Both, at different times.

```mermaid
sequenceDiagram
    participant S as Order.java
    participant C as javac
    participant V as JVM
    participant I as Interpreter
    participant J as JIT C1 and C2
    participant P as CPU
    S->>C: source
    C->>C: parse, attribute types, erase generics, desugar
    C->>V: Order.class (bytecode)
    V->>V: load, verify, prepare, resolve, initialize
    V->>I: execute method, count invocations and loops
    I->>P: run template per bytecode
    I-->>J: hot method or loop found
    J->>P: optimized machine code in code cache
    P-->>I: deoptimize if an assumption breaks
```

`javac` performs almost no optimization beyond constant folding. That is deliberate: the JIT can optimize better with run-time information, and simple bytecode keeps the profile accurate.

## Release history in one view

| Release | Date | Why it matters |
|---|---|---|
| 1.0 | Jan 1996 | Applets, AWT, threads built into the language |
| 1.1 | Feb 1997 | Inner classes, JDBC, reflection, JavaBeans |
| 1.2 | Dec 1998 | Collections Framework, Swing, JIT in Sun's JVM |
| 1.3 / 1.4 | 2000 / 2002 | HotSpot by default; NIO, `assert`, regex, logging |
| 5 | Sep 2004 | Generics, annotations, enums, `java.util.concurrent`, the JSR-133 memory model |
| 6 / 7 | 2006 / 2011 | Compiler API; try-with-resources, NIO.2, `invokedynamic`, fork/join |
| **8** (LTS) | Mar 2014 | Lambdas, streams, `java.time`, Metaspace |
| 9 | Sep 2017 | Modules, G1 default on servers, compact strings. Start of the six-month cadence |
| **11** (LTS) | Sep 2018 | HTTP client, Java EE modules removed, JFR open-sourced |
| **17** (LTS) | Sep 2021 | Sealed classes, strong encapsulation of internals |
| **21** (LTS) | Sep 2023 | Virtual threads, pattern matching for `switch`, sequenced collections |
| **25** (LTS) | Sep 2025 | Scoped values, flexible constructors, compact source files, compact object headers as a product option |
| 27 | Sep 2026 | G1 default in all environments, compact object headers on by default |

[Chapter 09](../09-java-evolution/index.md) covers each release in detail.

### LTS is a support label, not a quality label

Java SE has had a feature release every March and September since 2018. Features ship when ready. LTS designates which releases vendors maintain for years; Oracle's cadence has been two years between LTS releases since 17. A non-LTS release is fully production quality, but its updates stop when the next release arrives.

## Engineering scenario: choosing a version

Your team runs Java 17 and debates moving to 21 or 25. A defensible answer weighs:

- **Support window** from your vendor, not just Oracle's.
- **Virtual threads.** On 21 to 23, blocking inside `synchronized` pins the carrier thread. JDK 24 removed nearly all such cases (JEP 491), so 25 is the safer LTS for thread-per-request services that use older JDBC drivers.
- **Ecosystem floor.** Build plugins, bytecode libraries and agents must understand the new class-file version. These are the usual blockers, not your own code.
- **Free performance.** GC improvements and compact object headers arrive without code changes.

## Common mistakes

- Saying bytecode is "interpreted" and stopping there. Steady-state server code runs as compiled machine code.
- Treating preview features as released ones. They need `--enable-preview`, are tied to exactly one release, and can change or vanish.
- Mounting a full JDK in a container when a `jlink` image of the modules you use would be smaller.

## Interview questions

??? question "If the JVM is slower to start than native code, why do long-running Java services match or beat ahead-of-time compiled ones?"
    The JIT specializes for what actually happens. It inlines through virtual calls when the profile shows one receiver type, removes branches never taken, uses the exact instruction set of the host, and can reverse any of it through deoptimization. An ahead-of-time compiler must be conservative or rely on recorded profiles. The trade is warm-up time and memory for the compiler, its profiles and the code cache.

    **Follow-up: how do you reduce warm-up?** Class-data sharing, the ahead-of-time cache from Project Leyden (class loading and linking in JDK 24, method profiles in JDK 25), readiness gates that send synthetic traffic before real traffic, or Native Image when peak throughput matters less than startup.

??? question "Can a class compiled with JDK 25 run on a Java 17 JVM?"
    Not by default. Class files carry a major version (69 for 25, 61 for 17) and an older JVM throws `UnsupportedClassVersionError`. Compile with `--release 17`. Prefer `--release` over `-source`/`-target`, because it also checks that you only call APIs that existed in 17.

??? question "Is the JVM only for Java?"
    No. It knows nothing about Java syntax, only the class-file format. Kotlin, Scala, Groovy and Clojure target it. `invokedynamic` was added in Java 7 largely for dynamic languages, then reused for Java's own lambdas, string concatenation and pattern switches.

## Exercises

1. Run `java -XshowSettings:vm -version` and `java --list-modules`. Which modules does one of your services really need? Check with `jdeps --print-module-deps`.
2. Build a `jlink` image for a hello-world program and compare its size with your JDK.
3. Find the class-file major version of a jar in your local Maven repository using `javap -v`.

## Summary

Java trades a compile step on every machine for a specified virtual machine. `javac` produces simple, verified bytecode; the JVM loads it, interprets it, profiles it and compiles the hot parts. Releases come every six months, some get long-term support, and preview features are opt-in experiments.
