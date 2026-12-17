---
level: Intermediate
objectives:
  - Choose between interface, abstract class, sealed hierarchy and record
  - Explain the fragile base class problem with a concrete failure
  - Apply composition and forwarding instead of implementation inheritance
  - Use static and final deliberately
prereqs: [core-java/03-oop/index.md]
related: [core-java/10-modern-java/index.md, core-java/04-strings/immutability.md]
refs: [jls8, jls9, jep409]
---
# Abstraction, interfaces and composition

## Interface or abstract class?

| | Interface | Abstract class |
|---|---|---|
| Instance state | none | yes |
| Constructors | no | yes |
| How many can a class have | many | one |
| Method bodies | `default`, `static`, `private` | any |
| Expresses | a capability or role | a partial implementation with shared state |

Since Java 8 the real dividing line is **state**. Default to an interface. Add an abstract class only as an optional skeleton, the way `AbstractList` supports `List`.

**Why default methods exist.** Adding `stream()` to `Collection` in Java 8 would have broken every third-party implementation. Default methods let an interface evolve. They are an API evolution tool first, a reuse tool second.

### Resolving conflicts between defaults

1. A class's method beats any interface default.
2. A more specific interface beats a less specific one.
3. Otherwise the class must override, and may pick one with `Left.super.hello()`.

## The fragile base class

```java title="CountingSet.java"
import java.util.*;

public class CountingSet<E> extends HashSet<E> {
    private int added;
    @Override public boolean add(E e) { added++; return super.add(e); }
    @Override public boolean addAll(Collection<? extends E> c) { added += c.size(); return super.addAll(c); }

    public static void main(String[] args) {
        var set = new CountingSet<String>();
        set.addAll(List.of("a", "b", "c"));
        System.out.println(set.size() + " elements, counted " + set.added);
    }
}
```

```text title="Output"
3 elements, counted 6
```

`HashSet` inherits an `addAll` that calls `add` for each element, so each was counted twice. Whether `addAll` calls `add` is an **implementation detail** of the parent. Inheritance made your class depend on it, and a JDK update could change it in either direction.

Composition removes the dependency:

```java title="CountedSet.java"
import java.util.*;

public class CountedSet<E> {
    private final Set<E> delegate;
    private int added;

    public CountedSet(Set<E> delegate) { this.delegate = delegate; }
    public boolean add(E e) { added++; return delegate.add(e); }
    public void addAll(Collection<? extends E> c) { added += c.size(); delegate.addAll(c); }
    public int added() { return added; }

    public static void main(String[] args) {
        var set = new CountedSet<>(new TreeSet<String>());
        set.addAll(List.of("a", "b", "c"));
        System.out.println("counted " + set.added());
    }
}
```

```text title="Output"
counted 3
```

It also works with any `Set`, chosen at run time. That is the Decorator pattern, and how `Collections.unmodifiableList` works.

### When inheritance is right

Use it when all three hold: the subtype is genuinely substitutable, the parent was *designed and documented* for extension, and you control both or the contract is stable. Template methods in frameworks qualify. Otherwise make classes `final`, or `sealed` if you want a known set of variants.

```mermaid
flowchart TD
    Q1{"Do you need shared instance state?"} -- no --> Q2{"Is the set of variants closed?"}
    Q1 -- yes --> Q3{"Is the subtype substitutable?"}
    Q2 -- yes --> S["sealed interface plus records"]
    Q2 -- no --> I["interface"]
    Q3 -- no --> C["composition"]
    Q3 -- yes --> Q4{"Was the parent designed for extension?"}
    Q4 -- yes --> A["abstract class"]
    Q4 -- no --> C
```

## Liskov substitution in practice

A subtype must accept everything the parent accepts and promise at least what it promises. The JDK has well-known violations: `List.of().add(x)` throws, although `List` declares `add` as an *optional operation*. `java.sql.Timestamp` extends `java.util.Date`, yet `date.equals(timestamp)` and the reverse disagree. Be ready to name one; it shows you read contracts critically.

## static and final

- **static** members belong to the class. Static mutable state is global state per class loader: it breaks test isolation and is a common leak. Static nested classes hold no outer reference; inner classes do. If an inner class outlives its outer instance, it keeps that instance alive. (Since JDK 18, `javac` omits the outer reference when the inner class does not use it.)
- **final variable**: assigned once. A final reference does not make the object immutable.
- **final field**: additionally has special guarantees in the memory model. See [safe publication](../13-java-memory-model/safe-publication.md).
- **final method or class**: cannot be overridden or extended.

## Engineering scenario: plugin API

You publish a `PaymentProvider` interface to 30 teams and now need `refund`. Options: add an abstract method (breaks all 30 at compile time), add a `default` that throws `UnsupportedOperationException` (compiles, fails at run time), or add a separate `RefundCapable` interface that callers test for. The third makes the capability visible in the type system and is usually best.

## Interview questions

??? question "Why does Java forbid multiple class inheritance but allow multiple interfaces with default methods?"
    The hard part of the diamond problem is *state*: two copies of a field or one, and which constructor initializes it. Interfaces have no instance state, so only behaviour can conflict, and the compiler forces you to resolve that explicitly.

??? question "When would you still choose an abstract class in 2026?"
    When implementations share mutable state or an enforced algorithm skeleton with protected hooks, or when you need non-public members that subclasses must implement. Pair it with an interface so callers never depend on the skeleton.

??? question "Composition adds boilerplate. Is it worth it?"
    For a wide interface, forwarding is tedious, but IDEs generate it and it happens once. In exchange you are immune to parent changes, can swap the delegate and can test in isolation. If forwarding everything looks absurd, the interface is probably too wide.

## Exercises

1. Rework `CountedSet` to implement the full `Set<E>` through a reusable `ForwardingSet`.
2. Find a class in your codebase that extends a concrete class only to reuse methods, and refactor it.

## Summary

Interfaces for roles, sealed types for closed variants, abstract classes for shared state, composition for reuse. Implementation inheritance couples you to undocumented behaviour of the parent.
