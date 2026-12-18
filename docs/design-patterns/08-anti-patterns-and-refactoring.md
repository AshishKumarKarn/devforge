---
level: Senior
summary: Anti-patterns and refactoring toward patterns, god classes, type switches spread through code, boolean flag parameters, singleton abuse, speculative generality and pattern overuse, with a runnable refactoring of string-keyed shipping rules into a sealed hierarchy that keeps identical output.
objectives:
  - Recognise common design anti-patterns in Java code
  - Refactor in small, behaviour-preserving steps
  - Know when removing a pattern is the improvement
related: [lld/01-foundations/01-solid-principles.md, design-patterns/05-state-strategy-and-template-method.md, leadership/index.md]
refs: [refactoring-catalog, fowler-anemic, effective-java]
---
# Anti-patterns and refactoring

## Common anti-patterns

| Anti-pattern | Smell | Refactor toward |
|---|---|---|
| **God class** | `OrderService` with 3,000 lines and 40 dependencies | Split by responsibility; facade over focused services |
| **Type switch everywhere** | `if (type.equals("parcel"))` repeated in pricing, labels and tracking | Polymorphism or a sealed hierarchy with exhaustive switches |
| **Boolean flag parameters** | `cost(type, kg, true)` | Two named methods, or an enum |
| **Primitive obsession** | `String currency`, `long cents`, `String email` everywhere | Value objects (records with validation) |
| **Singleton abuse** | Static `getInstance()` calls deep in business code | Constructor injection |
| **Speculative generality** | Interfaces, factories and strategy hierarchies with one implementation | Inline until a second case appears |
| **Pattern overuse** | `AbstractOrderProcessorFactoryBean` | Plain code |
| **Anemic model with complex rules** | Same validation copied in five services | Move behaviour into the domain objects |

## A refactoring, with proof

```java title="Refactor.java"
import java.util.*;

/** A type switch spread through the code becomes one sealed hierarchy; a boolean-flag method becomes two named methods. Same output, fewer places to change. */
public class Refactor {
    // Before: shipping rules keyed by strings, duplicated wherever shipping is needed.
    static long costBefore(String type, double kg, boolean express) {
        long base;
        if (type.equals("letter")) base = 120; else if (type.equals("parcel")) base = 500 + Math.round(kg * 150); else if (type.equals("freight")) base = 9000 + Math.round(kg * 40); else throw new IllegalArgumentException(type);
        return express ? base * 2 : base;
    }

    // After: one closed set of types; the compiler finds every place a new type must be handled.
    sealed interface Shipment permits Letter, Parcel, Freight { long base(); }
    record Letter() implements Shipment { public long base() { return 120; } }
    record Parcel(double kg) implements Shipment { public long base() { return 500 + Math.round(kg * 150); } }
    record Freight(double kg) implements Shipment { public long base() { return 9000 + Math.round(kg * 40); } }
    static long standard(Shipment s) { return s.base(); }
    static long express(Shipment s) { return s.base() * 2; }

    public static void main(String[] args) {
        System.out.println("before: " + costBefore("letter", 0, false) + " " + costBefore("parcel", 2.5, true) + " " + costBefore("freight", 300, false));
        System.out.println("after:  " + standard(new Letter()) + " " + express(new Parcel(2.5)) + " " + standard(new Freight(300)));
    }
}
```

```text title="Output"
before: 120 1750 21000
after:  120 1750 21000
```

Identical numbers before and after is the point: **refactoring changes structure, not behaviour**. In a real codebase the proof is a test suite (characterisation tests first if there are none), and the steps are small enough that each one keeps the tests green.

```mermaid
flowchart LR
    %% narration: Refactoring is a loop. Pin the current behaviour with tests, make one small structural change, run the tests,
    %% narration: and commit when green. If a step breaks a test, revert it rather than debug a large change.
    T["characterisation tests pin behaviour"] --> S["one small step: extract, rename, move, replace conditional"]
    S --> R{"tests green?"}
    R -->|yes| C["commit"]
    C --> S
    R -->|no| U["revert the step"]
    U --> S
```

Useful named refactorings (from Fowler's catalogue): *Replace Conditional with Polymorphism*, *Replace Type Code with Subclasses*, *Introduce Parameter Object*, *Remove Flag Argument*, *Extract Class*, *Inline Class* (yes, removing an abstraction is a refactoring too).

## When to stop

- A switch over a closed set of types in **one** place is fine; the problem is the same switch in many places.
- Not every class needs an interface. Mocking frameworks can mock classes; add an interface when a second implementation or a module boundary needs it.
- Readability for the next developer is the measure. If the pattern needs a diagram to understand a 50-line feature, it is too much.

## Interview angle

??? question "How do you refactor a large legacy class safely?"
    Write characterisation tests that pin current behaviour, then make small named refactorings (extract method and class, introduce parameter objects, replace conditionals with polymorphism), running tests after each step and committing when green. Separate refactoring commits from behaviour changes, and prioritise the code that changes most often.

??? question "Give an example of overusing design patterns."
    Factories and strategy interfaces with a single implementation, abstract base classes for one subclass, an event bus for two calls in the same method. Each adds indirection without a varying need. Inline them until a real second case appears.
