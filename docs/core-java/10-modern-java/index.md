---
level: Senior
priority: critical
objectives:
  - Combine records, sealed types and patterns into data-oriented code
  - Explain exhaustiveness, dominance and null handling in switch
  - Use var, text blocks and unnamed variables with judgement
related: [core-java/10-modern-java/virtual-threads.md, core-java/10-modern-java/modules.md, core-java/03-oop/abstraction-composition.md]
refs: [jep395, jep409, jep441, jep440, jep456, jep378, jep286, dop, jep532]
---
# Data-oriented Java

## Why these features belong together

Object orientation hides data behind behaviour, which is right for stateful components. Much modern code is different: a message arrives, is validated, transformed and sent on. The data *is* the interface. Records describe the data, sealed types describe the alternatives, and patterns take both apart. Together they give Java **algebraic data types**.

## Records

A record declares its state in the header, and the compiler derives a canonical constructor, accessors, `equals`, `hashCode` and `toString`.

- Fields are final; the class is implicitly final; it extends `java.lang.Record`.
- No extra instance fields, so the header is the whole truth.
- A **compact constructor** validates or normalizes parameters before assignment.
- They may implement interfaces and have methods and static factories.
- Deserialization goes **through the canonical constructor**, so invariants hold, unlike ordinary serialized classes.

Records are not suitable as JPA entities, which need a no-argument constructor, mutability and proxies. They are excellent as projections, DTOs, map keys and configuration.

## Sealed types

A sealed type lists its permitted subtypes. Each must be `final`, `sealed` or `non-sealed`. The benefit is knowledge: the compiler can check that a switch covers everything.

```java title="Payment.java"
import java.math.BigDecimal;

public class Payment {
    sealed interface Result permits Approved, Declined, NeedsReview {}
    record Approved(String authCode, BigDecimal amount) implements Result {}
    record Declined(Reason reason) implements Result {}
    record NeedsReview(int riskScore) implements Result {}
    enum Reason { INSUFFICIENT_FUNDS, EXPIRED }

    static String handle(Result r) {
        return switch (r) {
            case Approved(var code, var amt) when amt.signum() == 0 -> "zero-value auth " + code;
            case Approved(var code, _) -> "capture " + code;
            case Declined(Reason reason) when reason == Reason.EXPIRED -> "ask for a new card";
            case Declined _ -> "ask for another method";
            case NeedsReview(int score) -> "queue, risk " + score;
        };
    }
    public static void main(String[] args) {
        System.out.println(handle(new Approved("A1", BigDecimal.TEN)));
        System.out.println(handle(new Declined(Reason.EXPIRED)));
        System.out.println(handle(new NeedsReview(81)));
    }
}
```

```text title="Output"
capture A1
ask for a new card
queue, risk 81
```

Add a fourth result, and every `switch` without it **stops compiling**. That turns "find all places to update" into a build error.

### Expression problem: sealed or polymorphic?

| You expect to add | Prefer |
|---|---|
| New **types** often, operations rarely | interface with polymorphic methods |
| New **operations** often, types rarely | sealed type with `switch` |

Visitor was the old way to add operations to a closed hierarchy. Sealed types with patterns replace it with far less code.

## Pattern rules worth knowing

- **Dominance.** A general case before a specific one is a compile error. Order from specific to general.
- **Guards do not count** for exhaustiveness: `case Circle c when c.r() > 0` does not cover `Circle`.
- **Null.** A switch without `case null` throws `NullPointerException`, as ever. `case null, default ->` handles both.
- **MatchException.** If a sealed hierarchy gains a subtype and your class is not recompiled, the switch throws it at run time.
- **Scope follows flow.** `if (!(o instanceof String s)) return; use(s);` is valid because `s` is definitely matched after the `if`.

Primitive types in patterns are still in **preview** (fifth round in JDK 27), so do not present `case int i` on arbitrary types as standard Java.

## Text blocks, var and underscore

```java title="Small.java"
import java.util.*;

public class Small {
    public static void main(String[] args) {
        String json = """
            {
              "name": "%s",
              "path": "C:\\\\tmp"
            }""".formatted("asha");
        System.out.println(json);
        int count = 0;
        for (var _ : List.of(1, 2, 3)) count++;
        try { Integer.parseInt("x"); } catch (NumberFormatException _) { System.out.println("bad, " + count); }
    }
}
```

```text title="Output"
{
  "name": "asha",
  "path": "C:\\tmp"
}
bad, 3
```

Indentation is stripped relative to the leftmost line, **including the closing delimiter**. Escapes are still processed. Never build SQL or JSON from user input by formatting text blocks; use parameters and a serializer.

`var` is good when the type is visible or irrelevant, and bad for `var result = service.process()`.

## Engineering scenario

An event consumer had `switch (event.getType())` on strings, with a `default` that only logged. A new event type was introduced upstream and silently ignored for two weeks. With a sealed `Event` interface, parsed once at the boundary, unknown types fail at parsing and known ones are checked by the compiler. The principle is *parse, don't validate*: convert loose input into precise types at the edge.

## Interview questions

??? question "Record or Lombok @Value?"
    Records are a language feature: transparent to tools, usable in patterns, with safe serialization. `@Value` classes may extend others, hide fields and offer builders. Choose records unless you need one of those. They are not equivalent, because a record's components *are* its API.

??? question "Can sealed subtypes be in another package?"
    In a named module yes, anywhere within the same module. In the unnamed module they must be in the same package. The restriction guarantees that the hierarchy is compiled and maintained together.

??? question "Should you always omit default with sealed types?"
    For types you own, yes, to get the compile error. For a type from a library that may grow, a `default` can be the more robust choice, with an explicit decision about unknown values.

## Exercises

1. Model an arithmetic expression as a sealed type, and write `eval` and `simplify` with nested record patterns.
2. Replace a visitor in an existing codebase and compare line counts and readability.

## Summary

Records hold data, sealed types enumerate alternatives, patterns deconstruct both with compiler-checked completeness. Use polymorphism where types vary, and this style where operations vary.
