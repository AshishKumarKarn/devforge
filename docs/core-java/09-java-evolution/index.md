---
level: Intermediate
priority: critical
objectives:
  - Place important features in the right release without hesitation
  - Distinguish incubator, preview, experimental, final, deprecated and removed
  - Argue an upgrade path between LTS versions
related: [core-java/09-java-evolution/java-1-to-8.md, core-java/09-java-evolution/java-9-to-17.md, core-java/09-java-evolution/java-18-to-27.md]
refs: [jep12, langchanges, migrate, roadmap, jeps, jdk28]
---
# How Java evolves

## Why the release model changed

Until Java 9, releases waited for their largest feature. Java 7 took almost five years and Java 9 three and a half. Finished features sat unused, and upgrades were huge. Since 2018 a feature release ships every **March and September**, with whatever is ready.

```mermaid
timeline
    title Landmarks
    1996 : 1.0
    1998 : 1.2 Collections
    2004 : 5 Generics, concurrency, new memory model
    2011 : 7 try-with-resources, invokedynamic
    2014 : 8 LTS Lambdas, streams
    2017 : 9 Modules
    2018 : 11 LTS
    2021 : 17 LTS Sealed, strong encapsulation
    2023 : 21 LTS Virtual threads
    2025 : 25 LTS Scoped values
    2026 : 26 and 27
```

## The vocabulary of maturity

| Status | Meaning | How to enable | Production? |
|---|---|---|---|
| **Incubator** | API in a `jdk.incubator.*` module, may change or vanish | `--add-modules` | no |
| **Preview** | Language, VM or API feature, fully specified but not permanent (JEP 12) | `--enable-preview` at compile and run time | no |
| **Experimental** | A JVM feature such as a collector | `-XX:+UnlockExperimentalVMOptions` | with care |
| **Final** | Permanent part of the platform | nothing | yes |
| **Deprecated** | Discouraged | compiler warning | still works |
| **Deprecated for removal** | Will disappear | stronger warning | migrate |
| **Removed** | Gone | not available | fails to link or start |

Preview class files are marked and run **only on the exact same feature release**. Saying that preview features are "beta quality" is inaccurate: they are complete, but the design is open to feedback.

A preview can also fail. String templates previewed in 21 and 22 and were then **withdrawn**: they are in no release from 23 onwards. Mentioning that shows you follow the process and not the headlines.

## Which version introduced what

| Feature | Previewed | Final |
|---|---|---|
| Switch expressions | 12, 13 | **14** |
| Text blocks | 13, 14 | **15** |
| Records | 14, 15 | **16** |
| Pattern matching for `instanceof` | 14, 15 | **16** |
| Sealed classes | 15, 16 | **17** |
| Pattern matching for `switch` | 17 to 20 | **21** |
| Record patterns | 19, 20 | **21** |
| Virtual threads | 19, 20 | **21** |
| Unnamed variables `_` | 21 | **22** |
| Foreign function and memory API | incubated 14 to 18, previewed 19 to 21 | **22** |
| Stream gatherers | 22, 23 | **24** |
| Scoped values | incubated 20, previewed 21 to 24 | **25** |
| Module import declarations | 23, 24 | **25** |
| Compact source files, instance `main` | 21 to 24 | **25** |
| Flexible constructor bodies | 22 to 24 | **25** |
| Structured concurrency | incubated 19, 20; previewed 21 to 27 | listed as final for **28** |
| Primitive types in patterns | 23 to 27 | not yet |
| Lazy constants (first named stable values) | 25 to 27 | not yet |
| Vector API | incubating since 16 | not yet |

## What has been removed

| Gone | Since | Replacement |
|---|---|---|
| PermGen | 8 | Metaspace |
| Java EE and CORBA modules (JAXB, JAX-WS) | 11 | Jakarta dependencies |
| CMS collector | 14 | G1, ZGC, Shenandoah |
| Nashorn | 15 | GraalJS or others |
| Experimental Java-based AOT and JIT compiler in the JDK | 17 | GraalVM; Leyden AOT cache for start-up |
| Security Manager, permanently disabled | 24 | container and OS isolation |
| Non-generational ZGC | 24 | generational ZGC |
| Applet API | 26 | none |

Finalization has been deprecated for removal since 18 and still works by default in 27.

## Planning an upgrade

1. Run `jdeps --jdk-internals` and `jdeprscan --release 25` on your artifacts.
2. Upgrade build tooling, bytecode libraries (ASM, Byte Buddy, Lombok) and agents **first**.
3. Run the *old* bytecode on the *new* JVM in staging. That separates run-time problems from compile problems.
4. Review JVM flags: removed flags prevent start-up (`-XX:+UseConcMarkSweepGC`).
5. Change `--release` afterwards, then adopt language features gradually.

## Interview questions

??? question "Which jump hurts more, 8 to 11 or 11 to 17, and why?"
    8 to 11 brings the module system and the removal of Java EE modules, so missing JAXB classes are typical. 11 to 17 brings strong encapsulation: `--illegal-access` no longer works, so libraries using deep reflection into the JDK throw `InaccessibleObjectException` and need an upgrade or `--add-opens`. From 17 on, jumps are mostly smooth, with exceptions such as the UTF-8 default charset in 18.

??? question "Would you use a preview feature in production?"
    Normally not. It ties you to one feature release: you cannot take the next JDK without possibly rewriting source. A contained internal tool may be a reasonable exception.

??? question "What is JDK 28 expected to bring?"
    As of December 2026 it is in rampdown with general availability planned for March 2027. Its page lists structured concurrency as final (JEP 543), value objects as a preview (JEP 401) and generational mode as Shenandoah's default (JEP 535), among others. Until it ships, describe these as targeted, not delivered.

## Summary

Releases come twice a year, some are LTS, and features move from preview to final at their own pace. Learn the finalization version of each feature, know what was removed, and upgrade tooling before code.
