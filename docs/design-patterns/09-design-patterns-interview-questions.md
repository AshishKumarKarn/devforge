---
level: Senior
priority: critical
summary: Design patterns interview questions for senior Java engineers, purpose of patterns, modern Java replacements, builder and singleton, adapter, decorator and proxy, chain of responsibility, command, observer, state and strategy, Spring internals, enterprise patterns and refactoring, with model answers.
objectives:
  - Explain patterns by the problem they solve and their trade-offs
  - Connect patterns to Java language features and Spring internals
related: [design-patterns/index.md, quick-revision/design-patterns/design-patterns.md, lld/index.md]
refs: [gof-book, effective-java, fowler-eaa]
---
# Design patterns interview questions

??? question "What is a design pattern and why use one?"
    A named solution to a recurring design problem in a context, with known trade-offs. The name gives teams a shared vocabulary; the structure is proven. Use one when you have the problem, not to decorate code. [Lesson 1](01-patterns-in-modern-java.md)

??? question "Which patterns has modern Java simplified?"
    Strategy and command to lambdas, visitor to sealed interfaces with exhaustive switch, value objects to records, singletons to enums or DI beans, iterators to streams. [Lesson 1](01-patterns-in-modern-java.md)

??? question "Builder versus constructor versus static factory?"
    Constructors for few required parameters; static factories for named, cached or subtype-returning creation; builders for many optional parameters with validation and an immutable result. [Lesson 2](02-creational-patterns.md)

??? question "How do you write a thread-safe singleton?"
    An enum, or the lazy holder idiom. In applications, let the container manage a single instance and inject it. [Lesson 2](02-creational-patterns.md)

??? question "Adapter, decorator, proxy?"
    Adapter changes the interface; decorator keeps it and adds behaviour, stackably; proxy keeps it and controls access. [Lesson 3](03-structural-patterns.md)

??? question "How does a dynamic proxy work?"
    A runtime-generated class implementing the interfaces forwards every call to an InvocationHandler, which can add behaviour and call the target. Interfaces only; classes need CGLIB or ByteBuddy. [Lesson 3](03-structural-patterns.md)

??? question "Where is chain of responsibility used?"
    Servlet filters, Spring Security's filter chain, MVC interceptors, Netty pipelines. Order is behaviour. [Lesson 4](04-chain-command-and-observer.md)

??? question "Why model operations as commands?"
    To queue, log, retry, send or undo them. At system scale: job queues and event sourcing. [Lesson 4](04-chain-command-and-observer.md)

??? question "What goes wrong with observers?"
    Synchronous listeners slowing or failing the publisher, leaked subscriptions, hidden control flow. Isolate failures, manage lifecycles, publish after commit. [Lesson 4](04-chain-command-and-observer.md)

??? question "How would you model an order lifecycle?"
    A state machine: sealed states holding only valid data, a total transition function that rejects illegal events, persisted with optimistic locking. [Lesson 5](05-state-strategy-and-template-method.md)

??? question "Template method or composition?"
    Template method fixes a skeleton through inheritance; composition passes the steps in, combining freely and testing easily. Prefer composition unless a framework expects subclassing. [Lesson 5](05-state-strategy-and-template-method.md)

??? question "Why does @Transactional fail on self-invocation?"
    It is implemented by a proxy; internal calls go to `this`, not the proxy. Observed with Spring 7.1.1: the inner method's advice did not run. [Lesson 6](06-patterns-in-spring-and-the-jdk.md)

??? question "Repository, specification and unit of work?"
    Repository: a collection-like interface for aggregates. Specification: composable business predicates, translated to queries. Unit of work: track changes and commit them together; JPA's persistence context. [Lesson 7](07-enterprise-patterns.md)

??? question "How do you refactor safely?"
    Characterisation tests, small named steps, tests after each, separate commits from behaviour changes. [Lesson 8](08-anti-patterns-and-refactoring.md)

## Design exercise

??? question "Design a notification service that sends email, SMS and push, with retries, per-user preferences and quiet hours."
    A `Channel` strategy interface per transport, chosen per user preference. Each channel wrapped in decorators for retries with backoff, rate limiting and metrics. A chain of rules (preferences, quiet hours, deduplication) decides whether and when to send. Requests are commands placed on a queue so they can be retried and audited. Delivery status is a state machine (queued, sent, delivered, failed). Providers sit behind adapters so a vendor change touches one class.
