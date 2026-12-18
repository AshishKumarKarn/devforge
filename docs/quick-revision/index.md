# Quick Revision Academy

Short, self-contained refreshers for the day before an interview or a design review. Each one takes **5 to 20 minutes** and stands on its own: the essential model, the facts worth memorising, the traps, and answers you can say out loud. These are not summaries of the chapters. They are written for recall, and each one links to the full lesson for depth.

## How to use them

1. Read the sheet once without notes.
2. Cover the answers to the rapid-fire questions and answer them aloud.
3. For every question you hesitated on, open the linked lesson.

## Core Java

| Sheet | Minutes | Focus |
|---|---|---|
| [Fundamentals](core-java/fundamentals.md) | 8 | primitives, numeric traps, pass-by-value |
| [OOP](core-java/oop.md) | 8 | overloading vs overriding, equals and hashCode, immutability |
| [Strings](core-java/strings.md) | 6 | pool, compact strings, concatenation |
| [Collections](core-java/collections.md) | 12 | HashMap internals, choosing a collection, concurrency |
| [Generics](core-java/generics.md) | 7 | erasure, wildcards, PECS |
| [Java 8 and streams](core-java/java8.md) | 9 | lambdas, laziness, collectors, Optional |
| [Versions 9 to 27](core-java/versions.md) | 10 | what arrived when, preview vs final |
| [JVM](core-java/jvm.md) | 12 | class loading, memory areas, JIT |
| [Garbage collection](core-java/gc.md) | 15 | generations, G1, ZGC, tuning checklist |
| [Java Memory Model](core-java/jmm.md) | 12 | happens-before, volatile, safe publication |
| [Interview checklist](core-java/interview.md) | 10 | the questions asked most, with crisp answers |

## High-Level Design

| Sheet | Minutes | Focus |
|---|---|---|
| [Interview framework](hld/framework.md) | 6 | the 45-minute plan |
| [Estimation](hld/estimation.md) | 8 | numbers and formulas |
| [Load balancing](hld/load-balancing.md) | 7 | algorithms, health checks, hashing, limits |
| [TLS and HTTPS](hld/tls-https.md) | 8 | handshake step by step, certificates, termination, mTLS |
| [Caching](hld/caching.md) | 8 | patterns, invalidation, failure modes |
| [Databases](hld/databases.md) | 12 | choice, indexes, replication, sharding |
| [CAP and consistency](hld/cap-consistency.md) | 10 | CAP, PACELC, models, quorums, consensus |
| [Kafka](hld/kafka.md) | 9 | partitions, ISR, delivery semantics |
| [Distributed transactions](hld/transactions.md) | 8 | 2PC, saga, outbox |
| [Microservices](hld/microservices.md) | 8 | boundaries, communication, deployment |
| [Reliability](hld/reliability.md) | 9 | timeouts, retries, breakers, SLOs |
| [24 designs on one page](hld/famous-designs.md) | 20 | the core idea of each famous design |

## Hibernate and JPA

| Sheet | Minutes | Focus |
|---|---|---|
| [Hibernate and JPA](hibernate-jpa/hibernate-jpa.md) | 10 | persistence context, fetching and N+1, locking, batching, Spring Data save semantics |

## Microservices

| Sheet | Minutes | Focus |
|---|---|---|
| [Microservices](microservices/microservices.md) | 10 | boundaries, contracts, timeouts, Resilience4j defaults, events, sagas and outbox, security, tracing, testing, deploys |

## Kafka

| Sheet | Minutes | Focus |
|---|---|---|
| [Kafka](kafka/kafka.md) | 10 | partitions and keys, producer and consumer defaults, ISR, transactions, compaction, Streams, CDC, schemas, operations, Spring Kafka |

## Redis

| Sheet | Minutes | Focus |
|---|---|---|
| [Redis](redis/redis.md) | 10 | encodings, the single thread, caching and stampedes, eviction defaults, persistence, replication and cluster, Lua, locks, streams, Spring defaults |

## Spring Security

| Sheet | Minutes | Focus |
|---|---|---|
| [Spring Security](spring-security/spring-security.md) | 10 | filter chain responses, authentication, password costs, CSRF and CORS, JWT defaults, OAuth2 and PKCE, IDOR, chains, testing |

## Docker and Kubernetes

| Sheet | Minutes | Focus |
|---|---|---|
| [Docker and Kubernetes](kubernetes/kubernetes.md) | 10 | images, JVM heap and CPU in containers, rollouts, probes and shutdown, Services, QoS, secrets, autoscaling, debugging |

## AWS

| Sheet | Minutes | Focus |
|---|---|---|
| [AWS](aws/aws.md) | 10 | AZs and static stability, IAM, Lambda and Fargate, VPC, S3 and SigV4, DynamoDB, SQS, DR, SDK, cost |

## JVM Performance

| Sheet | Minutes | Focus |
|---|---|---|
| [JVM performance](jvm-performance/jvm-performance.md) | 10 | percentiles, coordinated omission, JMH, JIT, GC choice with observed pauses, JFR, leaks, NMT, pinning, startup |

## Design Patterns

| Sheet | Minutes | Focus |
|---|---|---|
| [Design patterns](design-patterns/design-patterns.md) | 10 | modern Java shapes, creational, structural, behavioural, Spring proxies, enterprise patterns, anti-patterns |

## DevOps and CI/CD

| Sheet | Minutes | Focus |
|---|---|---|
| [DevOps](devops/devops.md) | 10 | DORA, trunk-based CI, pipeline security, supply chain, flags and canaries, IaC, SLOs and incidents |

## JavaScript, React and Angular

| Sheet | Minutes | Focus |
|---|---|---|
| [Frontend](frontend/frontend.md) | 12 | JavaScript traps, event loop, TypeScript, Web Vitals, React, Angular signals and RxJS, SSR, CORS and CSRF |

## SQL and Databases

| Sheet | Minutes | Focus |
|---|---|---|
| [Databases](databases/databases.md) | 10 | SQL traps, indexing rules, isolation in PostgreSQL and MySQL, locking, operations |

## Data Structures and Algorithms

| Sheet | Minutes | Focus |
|---|---|---|
| [DSA](dsa/dsa.md) | 10 | signal-to-pattern table, templates, complexities, Java traps |

## Java Concurrency

| Sheet | Minutes | Focus |
|---|---|---|
| [Java Concurrency](java-concurrency/java-concurrency.md) | 10 | ConcurrentHashMap, fork/join, lock-free, patterns, structured concurrency, reactive streams, testing, scalability |

## Spring Boot

| Sheet | Minutes | Focus |
|---|---|---|
| [Spring Boot](spring-boot/spring-boot.md) | 10 | container, proxies, auto-configuration, properties, transactions, virtual threads, testing, Actuator |

## AI Engineering

| Sheet | Minutes | Focus |
|---|---|---|
| [AI engineering](ai/ai.md) | 10 | LLM basics, RAG, agents, inference numbers, LLMOps, safety, design checklist |

## Technical Leadership

| Sheet | Minutes | Focus |
|---|---|---|
| [Technical leadership](leadership/leadership.md) | 10 | role, design docs, decisions, strategy, projects, influence, operations, interview answers |
