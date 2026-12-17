---
level: Intermediate
objectives:
  - Treat encapsulation as protection of invariants, not as getters and setters
  - Explain how HotSpot dispatches a virtual call and why that usually costs nothing
  - Predict initialization order and the danger of calling overridable methods in constructors
  - Separate overriding, overloading and hiding
related: [core-java/03-oop/abstraction-composition.md, core-java/03-oop/object-contracts.md, core-java/11-jvm/execution-engine.md]
refs: [jls8, jls12, jls15, jep513]
---
# Classes, inheritance and polymorphism

## Why objects

The problem objects solve is **change**. If any code can modify any data, then a rule such as "an order total equals the sum of its lines" must be upheld by the whole program. A class draws a boundary: the rule is enforced in one place and everything outside depends only on behaviour.

## Encapsulation is about invariants

A class with a private field plus a public getter and setter encapsulates nothing. Compare:

```java title="Order.java"
import java.util.*;

public final class Order {
    private final List<Line> lines = new ArrayList<>();
    private Status status = Status.DRAFT;

    public enum Status { DRAFT, PLACED, CANCELLED }
    public record Line(String sku, int quantity, long unitPriceMinor) {
        public Line {
            if (quantity <= 0) throw new IllegalArgumentException("quantity must be positive");
        }
    }

    public void add(Line line) {
        requireDraft();
        lines.add(Objects.requireNonNull(line));
    }

    public void place() {
        requireDraft();
        if (lines.isEmpty()) throw new IllegalStateException("cannot place an empty order");
        status = Status.PLACED;
    }

    public long totalMinor() {
        return lines.stream().mapToLong(l -> l.quantity() * l.unitPriceMinor()).sum();
    }

    public List<Line> lines() { return List.copyOf(lines); }

    private void requireDraft() {
        if (status != Status.DRAFT) throw new IllegalStateException("order is " + status);
    }
}
```

No caller can create a placed-but-empty order or edit a placed one. There is no `setStatus`, because a status change is an operation with rules.

## Inheritance and dispatch

Inheritance gives two things at once: *subtyping* (a `Dog` is usable as an `Animal`) and *code reuse*. Subtyping is valuable; reuse alone is a poor reason to inherit, as the [next lesson](abstraction-composition.md) argues.

### How a virtual call works

Every class has a **vtable**, an array of method entry points in its metadata. A subclass copies its parent's table, replaces the entries it overrides and appends new ones. A method keeps the same index all the way down the hierarchy.

```mermaid
flowchart LR
    R["reference"] --> O["object header"]
    O -- "class pointer" --> K["Klass metadata of EmailSender"]
    K --> V["vtable slot 5: send"]
    V --> M["EmailSender.send code"]
```

So a call costs: load class pointer, load slot, jump. In hot code the JIT usually does better:

- **Class hierarchy analysis.** If only one loaded class implements the method, call it directly and inline it. If a second implementation is loaded later, the compiled code is thrown away.
- **Inline caches.** The profile shows one receiver type (*monomorphic*) or two (*bimorphic*): emit a type check and the inlined body.
- **Megamorphic** sites, with three or more common types, use the real table lookup and cannot be inlined. Losing inlining is the true cost, since it also blocks the optimizations that inlining enables.

This is why "make it `final` for speed" is outdated advice. Use `final` to express design intent.

### Overriding, overloading, hiding

```java title="Dispatch.java"
public class Dispatch {
    static class Base {
        String name = "base";
        static String kind() { return "Base.kind"; }
        String who() { return "Base.who"; }
        void accept(Object o) { System.out.println("Base.accept(Object)"); }
    }
    static class Derived extends Base {
        String name = "derived";
        static String kind() { return "Derived.kind"; }
        @Override String who() { return "Derived.who"; }
        void accept(String s) { System.out.println("Derived.accept(String)"); }
    }

    public static void main(String[] args) {
        Base b = new Derived();
        System.out.println(b.name + " " + ((Derived) b).name);
        System.out.println(b.kind());
        System.out.println(b.who());
        b.accept("text");
        ((Derived) b).accept("text");
    }
}
```

```text title="Output"
base derived
Base.kind
Derived.who
Base.accept(Object)
Derived.accept(String)
```

| Member | Chosen by | When |
|---|---|---|
| Instance method | run-time class of the object | run time |
| Overload signature | static types of the arguments | compile time |
| Field | static type of the expression | compile time |
| Static method | static type of the expression | compile time |

Rules for a legal override: same signature; return type the same or a subtype; access no narrower; no new broader checked exceptions. Always write `@Override`, which turns accidental overloads such as `equals(Order o)` into compile errors.

## Construction order

For `new Derived()`: parent static init, child static init (each once, at class initialization), then parent field initializers and constructor body, then child field initializers and constructor body.

```java title="InitOrder.java"
public class InitOrder {
    static abstract class Parent {
        Parent() { System.out.println("describe: " + describe()); }
        abstract String describe();
    }
    static class Child extends Parent {
        private final String name = new String("child");
        private final int size = 7;
        @Override String describe() { return name + "/" + size; }
    }
    public static void main(String[] args) { new Child(); }
}
```

```text title="Output"
describe: null/7
```

`describe` ran before `Child`'s field initializers, so `name` is still null. `size` prints 7 because it is a compile-time constant that `javac` inlined at the use site. The rule: **never call an overridable method from a constructor.**

JDK 25 finalized *flexible constructor bodies* (JEP 513). Statements may now appear before `super(...)` provided they do not read the instance under construction. You can validate arguments early, or assign subclass fields before the parent constructor runs, which removes this very trap.

## Engineering scenario

A payment service had `abstract class BaseProcessor` whose constructor called `registerHandlers()`. A new subclass kept its handler list in a field, and the list was null during registration. Tests passed because they used a subclass without fields. The team replaced the constructor call with an explicit factory that constructs first and registers second. Frameworks provide the same separation with `@PostConstruct`.

## Interview questions

??? question "Can you override a private, static or final method?"
    No for all three. A private method is invisible to the subclass, so a same-named method there is unrelated. A static method is hidden, resolved by static type. A final method is a compile error to override.

??? question "What are covariant return types and how does the JVM, which matches descriptors exactly, support them?"
    An override may return a subtype. The descriptor then differs from the parent's, so `javac` emits a synthetic **bridge method** with the parent's descriptor that calls the real one. The same mechanism makes generic overrides work after erasure.

??? question "Does polymorphism make Java slow?"
    Rarely. Monomorphic and bimorphic sites are inlined behind a cheap check. Only megamorphic sites in very hot loops show measurable cost. Prove it with a profiler, then consider splitting the loop per type.

    **Follow-up: how could a test suite make production-like benchmarks misleading?** Running several implementations through the same call site in one JVM pollutes its type profile and makes it megamorphic. JMH forks a new JVM per benchmark for that reason.

## Exercises

1. Remove the null from `InitOrder` in two ways: with a factory method, and with a JDK 25 flexible constructor.
2. Write a class where `equals(Order)` is overloaded and not overridden, then show a `HashSet` misbehaving.

## Summary

Encapsulation protects invariants. Overrides are selected by the object, everything else by static type. The JIT removes most dispatch cost. Constructors must not call code that a subclass can replace.
