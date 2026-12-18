---
level: Intermediate
summary: What design patterns are for and how modern Java changes them, patterns as names for recurring solutions, strategy as a lambda, visitor as a sealed switch and value objects as records in one runnable program, the three GoF families, and when not to use a pattern.
objectives:
  - Explain what a design pattern is and what it is not
  - Recognise patterns that modern Java turns into language features
  - Decide when a pattern adds value and when it adds ceremony
related: [lld/01-foundations/03-design-patterns-essentials.md, core-java/index.md, design-patterns/02-creational-patterns.md]
refs: [gof-book, gof-refactoring-guru, jep409, jep441]
---
# Patterns in modern Java

A design pattern is a **named, recurring solution to a design problem in a context**. The 1994 "Gang of Four" catalogue gave 23 of them names that every developer still uses: "put a decorator around the client", "this is a strategy". The name is most of the value: it compresses a design discussion into a word.

Patterns are not goals. Code with no pattern names in it can be well designed, and code that uses five patterns to send an email is not. Use a pattern when you have its problem.

## The three families

| Family | Problem | Patterns in this course |
|---|---|---|
| **Creational** | Who creates objects, and how | Builder, static factory, factory method, singleton ([lesson 2](02-creational-patterns.md)) |
| **Structural** | How objects are composed and wrapped | Adapter, decorator, proxy, composite, facade ([lesson 3](03-structural-patterns.md)) |
| **Behavioural** | How objects divide work and communicate | Chain of responsibility, command, observer ([lesson 4](04-chain-command-and-observer.md)); state, strategy, template method ([lesson 5](05-state-strategy-and-template-method.md)) |

Beyond the GoF: **enterprise patterns** for applications with databases ([lesson 7](07-enterprise-patterns.md)) and the patterns frameworks like Spring are built from ([lesson 6](06-patterns-in-spring-and-the-jdk.md)).

## What modern Java absorbed

Many patterns existed to work around missing language features. Java 8 to 21 added those features:

```java title="ModernJava.java"
import java.util.*;
import java.util.function.*;

/** Several classic patterns shrink to a language feature in modern Java: strategy to a lambda, visitor to a sealed switch, value object to a record. */
public class ModernJava {
    // Strategy: was an interface plus one class per algorithm. Now a function.
    static final Map<String, DoubleUnaryOperator> DISCOUNTS = Map.of(
        "none", p -> p, "black-friday", p -> p * 0.7, "loyal", p -> Math.max(0, p - 10));

    // Visitor: was accept/visit double dispatch. Now a sealed hierarchy and an exhaustive switch.
    sealed interface Shape permits Circle, Rect, Triangle {}
    record Circle(double r) implements Shape {}
    record Rect(double w, double h) implements Shape {}
    record Triangle(double b, double h) implements Shape {}
    static double area(Shape s) {
        return switch (s) {                       // adding a Shape breaks compilation here until handled
            case Circle c -> Math.PI * c.r() * c.r();
            case Rect r -> r.w() * r.h();
            case Triangle t -> t.b() * t.h() / 2;
        };
    }

    // Value object: was a class with equals, hashCode, toString. Now a record with validation.
    record Money(long cents, String currency) {
        Money { if (cents < 0) throw new IllegalArgumentException("negative"); Objects.requireNonNull(currency); }
        Money plus(Money o) { if (!currency.equals(o.currency)) throw new IllegalArgumentException("currency"); return new Money(cents + o.cents, currency); }
    }

    public static void main(String[] args) {
        DISCOUNTS.keySet().stream().sorted().forEach(k -> System.out.printf("%-13s 100.00 -> %.2f%n", k, DISCOUNTS.get(k).applyAsDouble(100)));
        for (Shape s : List.<Shape>of(new Circle(1), new Rect(2, 3), new Triangle(4, 5))) System.out.printf("%s area %.2f%n", s, area(s));
        Money a = new Money(1050, "EUR"), b = new Money(250, "EUR");
        System.out.println(a.plus(b) + ", equal by value: " + a.equals(new Money(1050, "EUR")));
    }
}
```

```text title="Output"
black-friday  100.00 -> 70.00
loyal         100.00 -> 90.00
none          100.00 -> 100.00
Circle[r=1.0] area 3.14
Rect[w=2.0, h=3.0] area 6.00
Triangle[b=4.0, h=5.0] area 10.00
Money[cents=1300, currency=EUR], equal by value: true
```

| Classic pattern | Modern Java | Still use the full pattern when |
|---|---|---|
| Strategy (interface + classes) | A lambda or method reference, `Function`, `Map<String, Function>` | Strategies have several methods, state or need names in logs and config |
| Visitor (double dispatch) | Sealed interface + exhaustive `switch` with record patterns | The set of operations is closed but types are open (libraries) |
| Value object | `record` | Rarely: records cover it |
| Iterator | `Iterable`, streams, generators via `Stream.iterate` | Custom traversal of your own structure |
| Command | A `Runnable` or lambda | You need undo, serialisation, or a queue of inspectable commands ([lesson 4](04-chain-command-and-observer.md)) |
| Singleton | An `enum`, or one bean in a DI container | Almost never by hand |

The **exhaustive switch** is the important one: add a `Shape` and every switch over `Shape` stops compiling until it handles it. The classic visitor gave the same guarantee with far more code.

```mermaid
flowchart LR
    %% narration: A design problem, such as varying an algorithm, first goes to the simplest language feature that solves it,
    %% narration: here a lambda. Only if the variation has several methods, state or needs naming does it become a full pattern.
    P["design problem: vary an algorithm"] --> L{"one function, no state?"}
    L -->|yes| F["lambda or method reference"]
    L -->|no| S["Strategy interface with named classes"]
    P2["design problem: operation per type"] --> C{"closed set of types?"}
    C -->|yes| SW["sealed interface + switch"]
    C -->|no| V["polymorphic method or visitor"]
```

## When patterns hurt

- **Speculative generality**: a factory for one implementation, an interface for one class "in case". Add the abstraction when the second case arrives.
- **Pattern names as design**: "use the strategy pattern" does not say what varies or why.
- **Deep inheritance for reuse** (template method everywhere). Composition is usually easier to change and test ([lesson 5](05-state-strategy-and-template-method.md)).

## Interview angle

??? question "What is a design pattern?"
    A named, reusable solution to a recurring design problem in a given context, with known trade-offs. Its value is shared vocabulary and proven structure, not the pattern itself. Use one when you have its problem.

??? question "Which GoF patterns has modern Java made lighter?"
    Strategy and command became lambdas; visitor became sealed hierarchies with exhaustive switch and record patterns; value objects became records; iterators became streams; singletons became enums or container-managed beans.
