---
level: Senior
priority: critical
summary: Finding service boundaries from evidence, team ownership and Conway's law, a modular monolith first, measuring change coupling from version control with a runnable program, data ownership, and the signs that a split is wrong.
objectives:
  - Use change history and team ownership to propose boundaries
  - Explain why a modular monolith is the usual first step
  - Recognise a distributed monolith before it is built
related: [hld/10-microservices/index.md, hld/00-foundations/18-microservice-data-patterns/01-database-per-service.md, lld/index.md]
refs: [conway, monofirst, bc, spring-modulith, fowler-microservices]
---
# Finding service boundaries

## Start with the reason

A service boundary is expensive: every call across it can fail, every change across it needs two releases, and every query across it needs an API. Pay that price only for a benefit you can name:

| Reason | Real when |
|---|---|
| teams release independently | several teams are blocked by one release train |
| different scaling | one part needs 20 instances and the rest needs 2 |
| fault isolation | a failing part must not take down checkout |
| different technology or compliance | payments must sit in a PCI-scoped network |

If none applies, a **modular monolith** gives the structure without the network (see [the HLD decision](../hld/10-microservices/index.md#the-modular-monolith)).

## Conway's law, used on purpose

*Organisations design systems that copy their communication structure* ([Conway](https://www.melconway.com/Home/Committees_Paper.html)). Two consequences for boundaries:

- A service owned by two teams becomes a negotiation; a team owning ten services cannot keep them all healthy. Aim for **one owning team per service**, and a team owning a few related services.
- If the org chart and the proposed boundaries disagree, one of them will change. Decide which.

## Evidence: what changes together

Diagrams show what the system *should* be; version control shows how it *behaves*. Modules that usually change in the same commit belong in the same service, or every such change becomes a coordinated multi-service release. This program measures it from a list of commits, as you would get from `git log --name-only`:

```java title="ChangeCoupling.java"
import java.util.*;

public class ChangeCoupling {
    public static void main(String[] args) {
        // Which modules each of 20 recent commits touched (from git log --name-only, grouped by package)
        List<Set<String>> commits = List.of(
            Set.of("cart", "pricing"), Set.of("catalog"), Set.of("cart", "pricing"), Set.of("orders", "payments"),
            Set.of("shipping"), Set.of("cart", "pricing", "orders"), Set.of("catalog"), Set.of("notifications"),
            Set.of("orders", "payments"), Set.of("cart", "pricing"), Set.of("catalog", "search"), Set.of("shipping", "notifications"),
            Set.of("orders"), Set.of("cart", "pricing"), Set.of("catalog", "search"), Set.of("payments"),
            Set.of("orders", "shipping"), Set.of("pricing"), Set.of("catalog", "search"), Set.of("orders", "payments"));

        Map<String, Integer> changes = new TreeMap<>();
        Map<String, Integer> together = new TreeMap<>();
        for (Set<String> c : commits) {
            List<String> m = new ArrayList<>(c); Collections.sort(m);
            for (String a : m) changes.merge(a, 1, Integer::sum);
            for (int i = 0; i < m.size(); i++)
                for (int j = i + 1; j < m.size(); j++) together.merge(m.get(i) + "+" + m.get(j), 1, Integer::sum);
        }
        System.out.println("Pairs that change together (co-changes / changes of the less active module):");
        together.entrySet().stream()
            .map(e -> { String[] p = e.getKey().split("\\+");
                        return Map.entry(e.getKey(), e.getValue() / (double) Math.min(changes.get(p[0]), changes.get(p[1]))); })
            .filter(e -> e.getValue() >= 0.5)
            .sorted(Map.Entry.<String, Double>comparingByValue().reversed().thenComparing(Map.Entry.comparingByKey()))
            .forEach(e -> System.out.printf("  %-22s %.0f%%%n", e.getKey(), e.getValue() * 100));

        Map<String, Map<String, String>> splits = new LinkedHashMap<>();
        splits.put("by technical layer", Map.of("catalog", "read-svc", "search", "read-svc", "pricing", "rules-svc",
            "cart", "web-svc", "orders", "web-svc", "payments", "rules-svc", "shipping", "ops-svc", "notifications", "ops-svc"));
        splits.put("by co-change", Map.of("catalog", "catalog-svc", "search", "catalog-svc", "pricing", "cart-svc",
            "cart", "cart-svc", "orders", "order-svc", "payments", "order-svc", "shipping", "fulfilment-svc", "notifications", "fulfilment-svc"));
        for (var s : splits.entrySet()) {
            long cross = commits.stream().filter(c -> c.stream().map(s.getValue()::get).distinct().count() > 1).count();
            System.out.printf("Split %-19s: %d of %d commits need more than one service deployed%n", s.getKey(), cross, commits.size());
        }
    }
}
```

```text title="Output"
Pairs that change together (co-changes / changes of the less active module):
  cart+pricing           100%
  catalog+search         100%
  orders+payments        75%
  notifications+shipping 50%
Split by technical layer : 9 of 20 commits need more than one service deployed
Split by co-change       : 2 of 20 commits need more than one service deployed
```

`cart` and `pricing` always change together, and so do `catalog` and `search`. Splitting by technical layer puts them in different services, so 9 of 20 changes would need coordinated deploys; splitting along co-change needs 2. Use real history (months, not days), ignore bulk refactors and dependency bumps, and treat the result as evidence for a discussion, not an answer.

## Data decides more than code

A boundary is only real if **each service owns its data**: no other service reads or writes its tables ([database per service](../hld/00-foundations/18-microservice-data-patterns/01-database-per-service.md)). Before splitting, list every query that would cross the new line:

- **Reads across the line** become API calls, events with a local copy, or a query service.
- **Writes across the line in one transaction** become a [saga](06-sagas-and-the-outbox-in-code.md). If the business truly needs them atomic, the line is in the wrong place.
- **Foreign keys across the line** disappear; references become ids that may point at something deleted.

## A modular monolith first

Spring Modulith makes the modules of one Spring Boot application explicit and **verifies** them in a test: each top-level package under the application package is a module, and other modules may use only its public API.

```java
class ModularityTests {
    @Test
    void modulesRespectTheirBoundaries() {
        ApplicationModules.of(ShopApplication.class).verify();   // fails on cycles and on access to internals
    }
}
```

Modules talk through Spring application events, and Spring Modulith can persist those events (an event publication registry, essentially an outbox), so a module can later become a service with its events moved to a broker. Extracting a well-kept module is a small step; untangling a big ball of mud is the large one.

## Signs of a wrong split

| Symptom | Diagnosis |
|---|---|
| a feature needs releases of three services in a fixed order | a distributed monolith; boundaries follow layers, not capabilities |
| service A calls B, which calls A | a cycle; one capability split in two |
| a "common" library with domain classes every service must upgrade | shared model; each context needs its own |
| two services write the same table | not separated at all |
| a service has no data of its own and only forwards calls | a layer, not a service |

```mermaid
flowchart LR
    subgraph Wrong["split by layer"]
        W1["web service"] --> W2["business service"] --> W3["data service"]
    end
    subgraph Right["split by capability"]
        R1["catalog"]
        R2["cart and pricing"]
        R3["orders and payments"]
    end
```

## Engineering scenario

A team proposes nine services for a monolith with three teams. The change-coupling analysis shows four clusters, and two of the proposed services share 70 percent of their commits. The plan becomes four modules enforced in the monolith, then extracting only the cluster that needs independent scaling (search), with its data replicated by events. A year later, one more module is extracted when a new team takes it over.

## Common mistakes

- Splitting by technical layer (web, business, data) instead of business capability.
- Choosing boundaries from a whiteboard without looking at how the code changes.
- More services than teams can own, operate and be on call for.
- Sharing a database "for now", which becomes forever.
- A shared domain library that couples every release.

## Interview questions

??? question "How do you decide where to split a monolith?"
    Start from the reason (independent teams, scaling, isolation), then look for business capabilities with their own data and language (bounded contexts), confirm with change history that the modules change independently, and check that the cross-boundary queries and transactions are few. Extract one at a time, starting with the one with the clearest payoff.

??? question "What is a distributed monolith?"
    Services that must be changed and released together, usually because boundaries follow technical layers or shared data. You get network costs without independent deployment.

??? question "Why is a modular monolith often the better first step?"
    It gives enforced module boundaries and separate data ownership without network calls, partial failures or distributed transactions, and a well-kept module can be extracted later along a seam that has been tested.

## Exercises

1. Run `git log --name-only --since="6 months ago"` on a project you know, group files by package and feed the result into `ChangeCoupling`.
2. Add a commit `Set.of("orders", "shipping")` five times. Which split gets worse, and what would you change?

## Summary

Split for a named reason. Let team ownership and change history, not diagrams, propose boundaries; each service must own its data, and cross-boundary transactions are a warning. Enforce modules inside a monolith first (Spring Modulith verifies them) and extract one module at a time.
