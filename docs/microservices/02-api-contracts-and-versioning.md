---
level: Senior
priority: critical
summary: API contracts between services, contract-first design with OpenAPI and AsyncAPI, which changes are compatible for REST, JSON, Protobuf and events, a runnable tolerant reader showing which changes break which consumers, versioning and deprecation, errors as Problem Details, and expand and contract across services.
objectives:
  - Classify an API change as compatible or breaking for existing consumers
  - Write consumers that survive additive changes
  - Version and retire an API without breaking callers
related: [hld/00-foundations/13-data-models-and-encoding/02-encoding-and-evolution.md, spring-boot/05-spring-mvc-and-rest.md, hld/10-microservices/communication-deployment.md]
refs: [openapi, asyncapi, fowler-tolerant-reader, protobuf, rfc9457, framework-api-versioning, semver]
---
# API contracts and versioning

## The contract is the boundary

Independent deployment has one precondition: **a service can release without its consumers releasing too.** That holds only if each release keeps the contract that running consumers depend on. Everything in this lesson serves that rule.

A contract has more parts than the request and response shapes:

| Part | Example of a silent break |
|---|---|
| fields and types | `total` renamed, or a number becomes a string |
| allowed values | a new enum value an old consumer cannot parse |
| semantics | `total` now excludes tax |
| errors | 404 becomes 200 with an empty body |
| performance | p99 goes from 50 ms to 2 s, and callers' timeouts fire |
| ordering and delivery (events) | events for one order arrive on different partitions |

## Contract first

Write the contract before the code, review it like code, and generate from it:

- **OpenAPI** for HTTP APIs: generate client and server stubs, lint it, and diff it in CI.
- **AsyncAPI** for events: channels (topics), message schemas and headers.
- **Protobuf** (gRPC or events) and **Avro** (events with a schema registry) carry their own compatibility rules.

The diff in CI is the important part: a pull request that removes a field or narrows a type fails before review.

## Compatible and breaking changes

| Change | Old consumers | Notes |
|---|---|---|
| add an optional response field | safe **if consumers ignore unknown fields** | the tolerant reader rule |
| add an optional request field | safe | the server must default it |
| add a required request field | **breaking** | old clients do not send it |
| remove or rename a field | **breaking** | expand and contract instead |
| change a type (`40.0` to `"40.00"`) | **breaking** | add a new field |
| add an enum value | **breaking for exhaustive consumers** | consumers need a fallback |
| narrow validation (max length 100 to 50) | **breaking** for callers | widen freely |
| Protobuf: new field number | safe | never reuse a number; mark removed ones `reserved` |

## Tolerant readers, demonstrated

A consumer should read only the fields it needs and ignore the rest ([Tolerant Reader](https://martinfowler.com/bliki/TolerantReader.html)). This program shows what that does and does not protect against:

```java title="TolerantReader.java"
import java.util.*;

public class TolerantReader {
    enum Status { PLACED, PAID, SHIPPED, UNKNOWN }

    // A strict reader rejects anything it does not know; a tolerant reader takes only what it needs.
    static String strict(Map<String, String> json) {
        Set<String> known = Set.of("id", "status", "total");
        for (String k : json.keySet()) if (!known.contains(k)) return "FAIL unknown field " + k;
        return read(json);
    }
    static String tolerant(Map<String, String> json) { return read(json); }

    // Tolerant, and maps enum values it has never seen to UNKNOWN instead of failing
    static String withFallback(Map<String, String> json) {
        Map<String, String> copy = new HashMap<>(json);
        boolean known = Arrays.stream(Status.values()).anyMatch(s -> s.name().equals(json.get("status")));
        if (!known) copy.put("status", "UNKNOWN");
        return read(copy);
    }

    static String read(Map<String, String> json) {
        if (!json.containsKey("total")) return "FAIL missing total";
        try {
            Status s = Status.valueOf(json.get("status"));
            return "ok " + json.get("id") + " " + s + " " + json.get("total");
        } catch (IllegalArgumentException e) {
            return "FAIL unknown status " + json.get("status");
        }
    }

    public static void main(String[] args) {
        Map<String, Map<String, String>> changes = new LinkedHashMap<>();
        changes.put("v1 as agreed", Map.of("id", "o-1", "status", "PAID", "total", "40.00"));
        changes.put("add optional field", Map.of("id", "o-1", "status", "PAID", "total", "40.00", "currency", "EUR"));
        changes.put("rename total->amount", Map.of("id", "o-1", "status", "PAID", "amount", "40.00"));
        changes.put("new enum value", Map.of("id", "o-1", "status", "REFUNDED", "total", "40.00"));
        System.out.printf("%-21s %-30s %-30s %s%n", "provider change", "strict reader", "tolerant reader", "tolerant + enum fallback");
        changes.forEach((name, json) -> System.out.printf("%-21s %-30s %-30s %s%n", name, strict(json), tolerant(json), withFallback(json)));
    }
}
```

```text title="Output"
provider change       strict reader                  tolerant reader                tolerant + enum fallback
v1 as agreed          ok o-1 PAID 40.00              ok o-1 PAID 40.00              ok o-1 PAID 40.00
add optional field    FAIL unknown field currency    ok o-1 PAID 40.00              ok o-1 PAID 40.00
rename total->amount  FAIL unknown field amount      FAIL missing total             FAIL missing total
new enum value        FAIL unknown status REFUNDED   FAIL unknown status REFUNDED   ok o-1 UNKNOWN 40.00
```

The tolerant reader survives an added field; only a fallback survives a new enum value; **nothing on the consumer side survives a rename**. With Jackson 3 (the version Spring Boot 4.2 manages, 3.1), `DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES` is **off by default** (checked in jackson-databind 3.1.9), so unknown fields are ignored unless someone turns it on. The enum fallback is not on by default: enable `EnumFeature.READ_UNKNOWN_ENUM_VALUES_USING_DEFAULT_VALUE` and mark a constant with `@JsonEnumDefaultValue`.

## Expand and contract across services

Renaming `total` to `totalCents` without breaking anyone takes several releases:

```mermaid
sequenceDiagram
    participant P as provider
    participant C as consumers
    P->>C: release 1 sends total and totalCents
    C->>C: each consumer switches to totalCents, at its own pace
    P->>P: logs or metrics show nobody reads total
    P->>C: release 2 stops sending total
```

Knowing *who still reads* a field is the hard part: consumer-driven contracts ([testing](10-testing-microservices.md#consumer-driven-contracts)) answer it before release instead of after an incident.

## Versioning

Prefer compatible evolution of one version. When a breaking change is unavoidable, run two versions side by side:

| Where the version lives | Example | Notes |
|---|---|---|
| path | `/v2/orders` | visible, cache-friendly, crude (whole API) |
| header | `API-Version: 2` | clean URLs; easy to forget in tests |
| media type | `Accept: application/vnd.shop.order.v2+json` | precise, verbose |

Spring Framework 7 supports all of these natively, mapping one path to different handler methods by version ([API versioning](../spring-boot/05-spring-mvc-and-rest.md#api-versioning-spring-framework-7)). Whatever the scheme:

- **Announce retirement in the response.** The `Deprecation` header (RFC 9745) and the `Sunset` header (RFC 8594) tell clients when a version goes away; log which callers still use it.
- **Version events in the payload type** (`OrderPlaced.v2`) or by a new topic, and keep old consumers running until they move.
- **Semantic versioning** fits libraries better than services; for a service the useful promise is "no breaking change within a major version".

## Errors are part of the contract

Return errors in one format across services, **Problem Details** ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)), with a stable `type` that clients can switch on:

```json
{
  "type": "https://shop.example/problems/insufficient-stock",
  "title": "Insufficient stock",
  "status": 409,
  "detail": "Only 2 of SKU-7 are available",
  "sku": "SKU-7",
  "available": 2
}
```

Spring's `ProblemDetail` produces this format. Callers branch on `type` and `status`, never on the text of `detail`.

## Engineering scenario

Payments changes `amount` from a decimal to integer minor units in place. The billing service, deployed months earlier, starts charging 100 times too little for a few minutes before the error rate alarm fires. The fix: the OpenAPI diff check in CI (it would have flagged a type change), a new field `amountMinor` added beside `amount`, consumers migrated one by one, and a contract test per consumer so the provider's build knows who reads what.

## Common mistakes

- Strict deserialisation that fails on unknown fields.
- Exhaustive `switch` over an external enum with no default branch.
- Renaming a field "because it is clearer" in one release.
- Versioning every change instead of evolving compatibly.
- Error responses that differ per service, or carry meaning only in human-readable text.

## Interview questions

??? question "Which API changes are backward compatible?"
    Adding optional fields to responses (if consumers ignore unknown fields), adding optional request fields with server defaults, and widening validation. Removing, renaming or retyping fields, adding required inputs, narrowing validation, and adding enum values that consumers cannot handle are breaking.

??? question "How do you rename a field in a public API without downtime?"
    Expand and contract: add the new field alongside the old, move every consumer to the new field, verify nobody reads the old one, then remove it in a later release.

??? question "URL versioning or header versioning?"
    URLs are explicit and simple to route and cache; headers keep resource URLs stable and allow finer-grained versions. Either works if it is consistent, documented, and paired with deprecation signals; most effort should go into not needing a new version.

## Exercises

1. Add a field `discount` (optional) to the `V1` payload in `TolerantReader`. Which readers still pass?
2. Write the OpenAPI diff rules your CI should enforce for an internal API.

## Summary

The contract is what lets services deploy independently: fields, values, semantics, errors and latency. Evolve compatibly (tolerant readers, enum fallbacks, expand and contract), check contracts in CI, and version only when you must, with explicit deprecation and sunset dates. Use Problem Details for errors.
