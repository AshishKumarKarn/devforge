---
level: Intermediate
priority: critical
summary: One-page revision of design patterns in modern Java, what Java absorbed, creational, structural and behavioural patterns with intent and modern shape, Spring proxies and self-invocation, enterprise patterns, and anti-patterns.
related: [design-patterns/index.md, design-patterns/09-design-patterns-interview-questions.md, quick-revision/jvm-performance/jvm-performance.md]
refs: [gof-book, fowler-eaa]
---
# Design patterns revision sheet

## Modern Java

- Pattern = named solution to a recurring problem in a context. Use it when you have the problem.
- Strategy and command → lambdas. Visitor → sealed interface + exhaustive switch. Value object → record. Singleton → enum or DI bean. Iterator → streams.

## Creational

- Builder: many optional parameters, validation in one place, immutable result. Not for 2-3 fields.
- Static factory: names, caching, subtypes (`List.of`, `Duration.ofSeconds`). Factory method / abstract factory → `Supplier` or configured bean.
- Singleton: enum or holder idiom; in apps, container-managed.

## Structural

- Adapter changes the interface; decorator keeps it and adds behaviour (stackable, order matters); proxy keeps it and controls access.
- JDK dynamic proxy: interfaces only, `InvocationHandler`. CGLIB/ByteBuddy for classes. Composite for trees, facade over subsystems.

## Behavioural

- Chain of responsibility: filters, Spring Security, interceptors. Order is behaviour; handlers can short-circuit.
- Command: queue, log, retry, undo; event sourcing at scale.
- Observer: synchronous by default, isolate failures, unsubscribe handles, after-commit events.
- State: sealed states with only valid data, total transition function, optimistic locking when persisted. Strategy: client chooses; state: changes itself.
- Template method → prefer composition (steps passed in).

## Frameworks and enterprise

- Spring: container = factory + singleton registry; AOP proxies (JDK for interfaces, CGLIB for classes); self-invocation skips advice; `@Configuration` is CGLIB-enhanced; JdbcTemplate callbacks; events; PasswordEncoder strategy.
- Repository per aggregate; Specification → SQL WHERE; Unit of work = persistence context with dirty checking; identity map; DTOs at the API.

## Anti-patterns

- God class, repeated type switches, boolean flags, primitive obsession, singleton abuse, speculative generality, pattern overuse.
- Refactor with characterisation tests and small named steps; removing an abstraction is a refactoring too.
