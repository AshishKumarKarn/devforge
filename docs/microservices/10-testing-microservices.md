---
level: Senior
priority: critical
summary: Testing services that are released independently, what to test at each level, consumer-driven contracts with a runnable verifier that catches a breaking provider change, Pact and Spring Cloud Contract, stubbing dependencies with WireMock, component tests with Testcontainers, and why shared end-to-end environments fail.
objectives:
  - Design a test suite that lets one service release without the others
  - Use consumer-driven contracts to catch breaking API changes before deploy
  - Choose between stubs, containers and end-to-end tests
related: [spring-boot/08-testing.md, hibernate-jpa/09-migrations-and-testing.md, microservices/02-api-contracts-and-versioning.md]
refs: [ms-testing, fowler-cdc, pact, spring-cloud-contract, wiremock, boot-testcontainers]
---
# Testing microservices

## The goal decides the tests

The point of services is releasing one without the others, so the test suite must answer, for one service: **is it correct, and does it still honour every contract with its neighbours?** A full end-to-end run of all services answers neither cheaply.

| Level | Scope | Dependencies | Catches |
|---|---|---|---|
| unit | a class | none | logic |
| integration | adapters: repository, HTTP client, Kafka listener | real database or broker in a container, stubbed HTTP | mapping, SQL, serialisation |
| component | the whole service, from its API | containers for its own infrastructure, stubs for other services | wiring, configuration, behaviour |
| **contract** | the interface between two services | none at run time | breaking API or event changes |
| end-to-end | several services together | everything | a few critical journeys only |

## Consumer-driven contracts

A provider cannot know which fields its consumers use. In **consumer-driven contracts**, each consumer publishes the interactions it relies on; the provider's build verifies every one of them before it can release:

```java title="ContractCheck.java"
import java.util.*;

public class ContractCheck {
    // A consumer-driven contract: each consumer records the request it sends and the fields it reads.
    record Contract(String consumer, String request, Map<String, String> fieldsUsed) {}

    // The provider's response for GET /orders/o-1, as its build produces it (v1, then a proposed v2)
    static final Map<String, Object> V1 = Map.of("id", "o-1", "status", "PAID", "total", 40.0, "items", 2);
    static final Map<String, Object> V2 = Map.of("id", "o-1", "status", "PAID", "totalCents", 4000, "items", 2, "currency", "EUR");

    static List<String> verify(Contract c, Map<String, Object> response) {
        List<String> problems = new ArrayList<>();
        c.fieldsUsed().forEach((field, type) -> {
            Object v = response.get(field);
            if (v == null) problems.add("missing " + field);
            else if (!v.getClass().getSimpleName().equals(type)) problems.add(field + " is " + v.getClass().getSimpleName() + ", expected " + type);
        });
        return problems;
    }

    public static void main(String[] args) {
        List<Contract> contracts = List.of(
            new Contract("billing", "GET /orders/o-1", Map.of("id", "String", "total", "Double")),
            new Contract("shipping", "GET /orders/o-1", Map.of("id", "String", "items", "Integer")),
            new Contract("analytics", "GET /orders/o-1", Map.of("status", "String")));
        for (var version : List.of(Map.entry("provider v1", V1), Map.entry("provider v2", V2))) {
            System.out.println(version.getKey() + ":");
            for (Contract c : contracts) {
                List<String> p = verify(c, version.getValue());
                System.out.printf("  %-10s %s%n", c.consumer(), p.isEmpty() ? "pass" : "FAIL " + p);
            }
        }
    }
}
```

```text title="Output"
provider v1:
  billing    pass
  shipping   pass
  analytics  pass
provider v2:
  billing    FAIL [missing total]
  shipping   pass
  analytics  pass
```

Provider v2 replaced `total` with `totalCents`. Two consumers would never notice; **billing would break**, and the provider's build now says so, naming the consumer, before deployment. That also answers the question from [expand and contract](02-api-contracts-and-versioning.md#expand-and-contract-across-services): a field can be removed once no consumer's contract mentions it.

```mermaid
sequenceDiagram
    participant C as consumer build
    participant B as contract broker
    participant P as provider build
    C->>C: tests against a mock provider record the interactions
    C->>B: publish contract, tagged with the consumer version
    P->>B: fetch contracts of consumers deployed in production
    P->>P: replay each request against the real provider
    P->>B: publish verification results
    C->>B: can I deploy? checks the provider version in production
```

Two tools:

| | Pact | Spring Cloud Contract |
|---|---|---|
| contracts written by | the consumer, in its tests | usually the provider, in a Groovy, YAML or Java DSL |
| languages | many (JVM, JavaScript, Go, .NET, ...) | JVM-centred |
| sharing | Pact Broker or PactFlow, with "can I deploy" checks | stubs published as jars to a Maven repository |
| messaging | supported | supported |

Contracts should state what the consumer **needs** (fields, types, status codes), not the provider's whole response, or every harmless addition breaks them.

## Stubbing other services

In component tests, other services are replaced by HTTP stubs. WireMock is the common choice, and works well with Spring Boot's test support:

```java
class InventoryClientTest {
    @RegisterExtension
    static WireMockExtension inventory = WireMockExtension.newInstance().options(wireMockConfig().dynamicPort()).build();

    @Test
    void timesOutOnSlowInventory() {
        inventory.stubFor(get("/api/inventory/stock/SKU-1")
                .willReturn(okJson("{\"sku\":\"SKU-1\",\"available\":3}").withFixedDelay(3_000)));
        assertThrows(ResourceAccessException.class, () -> client().stock("SKU-1"));
    }
}
```

Stubs make failure testing easy: delays, 503s, malformed bodies, connection resets. Test the [timeouts](03-synchronous-communication.md#defaults-you-must-override) and [fallbacks](04-resilience-with-resilience4j.md#fallbacks-that-help) here, because production is a bad place to find out they do not work. A stub that drifts from the real service gives false confidence; generate stubs from contracts where you can.

## Component tests with real infrastructure

The service's own database and broker should be real, in containers, with Spring Boot's Testcontainers support (`@ServiceConnection`), as shown in [Spring Boot testing](../spring-boot/08-testing.md) and [Hibernate testing](../hibernate-jpa/09-migrations-and-testing.md). For messaging, assert on the outbox table or consume from the test container's topic; for consumers, publish a duplicate and assert that the effect happened once.

## End-to-end: few, and not as a gate for everything

Shared end-to-end environments are slow, flaky and always broken by someone else's deploy, and a failure rarely says which service is wrong. Keep a handful of end-to-end journeys (place an order, pay, cancel) as smoke tests after deploy, and rely on contracts and component tests to gate releases.

Testing in production complements them: canary releases with automatic rollback on SLO regression, synthetic checks of critical journeys, and feature flags for exposure.

## Engineering scenario

A company gated every release on a 90-minute end-to-end suite across 30 services; it failed half the time for reasons unrelated to the change, so engineers re-ran it until it passed. They replaced the gate with component tests per service, Pact contracts verified in each provider's build with "can I deploy" checks, and ten post-deploy smoke journeys. Lead time fell from days to hours, and two breaking API changes were caught in provider builds in the first month.

## Common mistakes

- Relying on a shared end-to-end environment as the main gate.
- Contracts that copy the full provider response.
- Mocks of other services written by hand and never checked against them.
- Not testing failure paths: timeouts, retries, duplicates, breaker open.
- In-memory replacements (H2, an embedded broker) that behave differently from production.

## Interview questions

??? question "What is consumer-driven contract testing?"
    Each consumer records the requests it makes and the parts of the response it relies on; these contracts are shared with the provider, whose build replays them against the real implementation. A provider change that breaks any deployed consumer fails the provider's build before release.

??? question "Why are end-to-end tests a poor release gate for microservices?"
    They need every service deployed together, are slow and flaky, fail for reasons unrelated to the change, and do not show which service is at fault, so they couple releases again. Contracts and component tests give faster, more specific feedback.

??? question "How do you test a service's resilience behaviour?"
    In component tests with HTTP stubs that inject delays, errors and resets, asserting timeouts, retries, circuit-breaker states and fallbacks; and in production with canaries, synthetic checks and controlled chaos experiments.

## Exercises

1. Add a consumer `refunds` to `ContractCheck` that reads `total` as a `String`. What does v1 report, and is the contract or the provider wrong?
2. List the component tests for the orders service, including its saga failure paths.

## Summary

Test so one service can release alone: unit and integration tests inside, component tests with real infrastructure in containers and stubbed neighbours, and consumer-driven contracts (Pact or Spring Cloud Contract) to catch breaking changes in the provider's build. Test failure paths with stubs. Keep end-to-end tests few and post-deploy.
