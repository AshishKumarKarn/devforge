---
level: Intermediate
priority: critical
summary: Design patterns in modern Java, what patterns are and what Java absorbed, creational, structural and behavioural GoF patterns with runnable programs, the patterns inside Spring and the JDK observed with Spring 7.1.1, enterprise patterns, anti-patterns and refactoring, and interview questions.
objectives:
  - Apply GoF and enterprise patterns where they solve a real problem
  - Recognise patterns in Java, Spring and JPA internals
  - Refactor toward, and away from, patterns safely
related: [lld/01-foundations/03-design-patterns-essentials.md, lld/index.md, spring-boot/02-aop-and-proxies.md]
refs: [gof-book, fowler-eaa, effective-java]
---
# Design Patterns

The [LLD essentials](../lld/01-foundations/03-design-patterns-essentials.md) give the quick tour. This course goes pattern by pattern in **modern Java**: records, sealed types, lambdas and pattern matching change what a pattern looks like, and sometimes remove the need for it.

How the examples were checked:

- **Every pattern is a runnable program** on JDK 25+, compiled and executed on every build with its output checked: strategy as functions, sealed visitors, builders, factories and singletons, adapter, decorator and dynamic proxy, a filter chain, undoable commands, an event bus, an order state machine, template method versus composition, repository, specification and unit of work, and a behaviour-preserving refactoring.
- **Spring internals observed** with Spring Framework 7.1.1: JDK versus CGLIB proxies, the self-invocation trap, bean scopes and `@Configuration` enhancement.

```mermaid
flowchart TD
    M["01 patterns in modern Java"] --> C["02 creational"]
    C --> S["03 structural"]
    S --> B1["04 chain, command, observer"]
    B1 --> B2["05 state, strategy, template method"]
    B2 --> SP["06 patterns in Spring and the JDK"]
    SP --> E["07 enterprise patterns"]
    E --> A["08 anti-patterns and refactoring"]
    A --> Q["09 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **LLD or machine-coding interview** | [Modern Java](01-patterns-in-modern-java.md) → [State and strategy](05-state-strategy-and-template-method.md) → [Chain, command, observer](04-chain-command-and-observer.md) → [Interview questions](09-design-patterns-interview-questions.md) |
| **Understand Spring's magic** | [Structural](03-structural-patterns.md) → [Spring and the JDK](06-patterns-in-spring-and-the-jdk.md) → [Enterprise](07-enterprise-patterns.md) |
| **Clean up a codebase** | [Anti-patterns](08-anti-patterns-and-refactoring.md) → [Creational](02-creational-patterns.md) |
| **Day before** | [Design patterns revision sheet](../quick-revision/design-patterns/design-patterns.md) |

## Topic map

<!-- topic-map -->
