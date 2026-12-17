---
level: Senior
objectives:
  - Map major features to the release that finalised them
  - Distinguish preview, incubator, final, deprecated and removed
related: [core-java/09-java-evolution/index.md, core-java/09-java-evolution/java-9-to-17.md, core-java/09-java-evolution/java-18-to-27.md]
refs: [jdk27, jdk25, jdk21, jep12, roadmap, jdk28]
---
# Java versions 9 to 27 in ten minutes

## In one minute

- A feature release every six months, in March and September. **LTS** every two years: 11, 17, 21, 25.
- **JDK 27** (September 2026) is current; **JDK 25** is the latest LTS; JDK 28 is planned for March 2027.
- **Preview** features are complete but may change, and need `--enable-preview`. **Incubator** APIs live in `jdk.incubator.*`. Only **final** features belong in production code.
- Deprecated is a warning; removed is gone. CMS was removed in 14, the Security Manager disabled in 24.

## Final features by release

| Release | Highlights (final) |
|---|---|
| 9 | module system, JShell, `List.of`, compact strings, G1 default |
| 10 | `var` for locals |
| 11 LTS | `HttpClient`, single-file source launch, ZGC experimental |
| 14 | switch expressions, helpful NullPointerExceptions |
| 15 | text blocks, ZGC and Shenandoah production |
| 16 | records, pattern matching for `instanceof` |
| 17 LTS | sealed classes, strong encapsulation of JDK internals |
| 21 LTS | virtual threads, record patterns, pattern matching for `switch`, sequenced collections, generational ZGC |
| 22 | unnamed variables and patterns `_`, foreign function and memory API |
| 23 | ZGC generational by default, Markdown in Javadoc |
| 24 | stream gatherers, `synchronized` without pinning virtual threads, non-generational ZGC removed |
| 25 LTS | scoped values, compact source files and instance `main`, flexible constructor bodies, module imports, compact object headers (product, off by default), generational Shenandoah (product) |
| 26 | G1 throughput improvement (JEP 522), warnings on deep reflection that mutates `final` fields (JEP 500) |
| 27 | G1 default in all environments (JEP 523), compact object headers on by default (JEP 534) |

## Still preview or incubating in JDK 27

Structured concurrency (7th preview; final targeted for 28), lazy constants (3rd preview), primitive types in patterns (5th preview), Vector API (incubator). JDK 28 also targets value objects as a preview (JEP 401).

## Rapid-fire questions

??? question "Which LTS would you upgrade a Java 17 service to, and why?"
    25: virtual threads without the `synchronized` pinning problem, generational ZGC, many language features final, and support for years. Check frameworks and agents first, especially anything using deep reflection into JDK internals.

??? question "What is the difference between a preview feature and an incubator API?"
    Preview: a language or VM feature, fully specified, enabled by a flag, may change. Incubator: an API in a `jdk.incubator` module, still being designed.

??? question "What happened to string templates?"
    Previewed in 21 and 22, then withdrawn for redesign; they are not in later releases.

## Say it in an interview

"We are on a six-month cadence with LTS every two years — 21 and 25 are the ones I'd target. I only ship final features, and I treat a version upgrade as a performance project too, since defaults like G1 behaviour and object headers change underneath the application."
