---
level: Intermediate
priority: critical
summary: The five SOLID principles with a before-and-after example each, plus composition over inheritance, DRY, KISS and YAGNI, and how to talk about them without dogma.
objectives:
  - Explain each SOLID principle with a concrete violation and its fix
  - Apply composition over inheritance
  - Judge when a principle is worth its cost
related: [lld/01-foundations/03-design-patterns-essentials.md, core-java/03-oop/abstraction-composition.md]
refs: [solid-uncle-bob, lsp-paper]
---
# SOLID principles

SOLID is five heuristics for code that is easy to change. They are not laws: each adds indirection, so apply them where change is likely.

## S: single responsibility

> A class should have one reason to change.

"Reason to change" means one **actor** or concern. An `Invoice` that calculates totals, formats a PDF and saves itself to the database changes when tax rules, the PDF layout or the schema change.

```java
// Before: three reasons to change
class Invoice { Money total() { /* ... */ } byte[] toPdf() { /* ... */ } void save() { /* ... */ } }

// After: each class changes for one reason
class Invoice { Money total() { /* ... */ } }
class InvoicePdfRenderer { byte[] render(Invoice i) { /* ... */ } }
class InvoiceRepository { void save(Invoice i) { /* ... */ } }
```

## O: open/closed

> Open for extension, closed for modification.

Adding a new case should mean adding a class, not editing a `switch` in five places.

```java title="OpenClosed.java"
import java.util.*;

public class OpenClosed {
    interface DiscountRule { long apply(long cents, String customerTier); }

    record PercentOff(int percent) implements DiscountRule {
        public long apply(long cents, String tier) { return cents * (100 - percent) / 100; }
    }
    record GoldMemberOff(long centsOff) implements DiscountRule {
        public long apply(long cents, String tier) { return tier.equals("gold") ? Math.max(0, cents - centsOff) : cents; }
    }

    static long price(long cents, String tier, List<DiscountRule> rules) {
        for (DiscountRule r : rules) cents = r.apply(cents, tier);  // never changes when rules are added
        return cents;
    }

    public static void main(String[] args) {
        List<DiscountRule> rules = List.of(new PercentOff(10), new GoldMemberOff(500));
        System.out.println("silver pays " + price(10_000, "silver", rules));
        System.out.println("gold pays   " + price(10_000, "gold", rules));
    }
}
```

```text title="Output"
silver pays 9000
gold pays   8500
```

## L: Liskov substitution

> Subtypes must be usable wherever the base type is expected, without surprises.

The classic violation: `Square extends Rectangle`. Code that sets width 5 and height 4 on a `Rectangle` expects area 20; a `Square` gives 16. A subtype must not strengthen preconditions, weaken postconditions, or throw `UnsupportedOperationException` for inherited operations (as `Collections.unmodifiableList` does, a known compromise in the JDK).

Fix by modelling what is really shared: `Shape` with `area()`, and `Rectangle` and `Square` as separate immutable implementations.

## I: interface segregation

> Clients should not depend on methods they do not use.

A `Machine` interface with `print`, `scan` and `fax` forces a simple printer to implement `fax` by throwing. Split into `Printer`, `Scanner`, `Fax`; a multifunction device implements all three.

## D: dependency inversion

> High-level policy should depend on abstractions, not on low-level details.

```java
// Before: OrderService is welded to one payment provider and hard to test
class OrderService { private final StripeClient stripe = new StripeClient(); }

// After: depend on an interface, inject the implementation
interface PaymentGateway { PaymentResult charge(Money amount, String token); }
class OrderService {
    private final PaymentGateway payments;
    OrderService(PaymentGateway payments) { this.payments = payments; }
}
```

Dependency **injection** (passing collaborators in through the constructor) is the technique; Spring is one container that automates it.

## Beyond SOLID

| Principle | Meaning | Watch out for |
|---|---|---|
| Composition over inheritance | build behaviour from parts (`has-a`) rather than deep class trees (`is-a`) | inheritance is fine for true, stable is-a relationships |
| DRY | one source of truth for each piece of knowledge | merging code that only looks similar couples unrelated things |
| KISS | the simplest design that works | |
| YAGNI | do not build for imagined requirements | interfaces "for the future" with one implementation |
| Law of Demeter | talk to immediate collaborators, not `a.getB().getC().doIt()` | |
| Tell, don't ask | ask objects to act rather than pulling their data out | |

## Interview questions

??? question "Give an example where you would not apply open/closed."
    When the set of cases is closed and stable, such as days of the week or the states of a TCP connection, a `switch` over a sealed type or enum is simpler and the compiler checks exhaustiveness. Abstractions pay off where new variants are expected. **Follow-up:** "How do sealed types change this?" A sealed interface with pattern matching makes adding an *operation* easy and adding a *type* a compile error everywhere, the opposite trade-off to polymorphism.

??? question "What is the difference between dependency inversion and dependency injection?"
    Inversion is the principle: high-level code depends on abstractions that low-level code implements. Injection is a technique for supplying those implementations from outside, usually through constructors.

## Summary

Single responsibility separates reasons to change; open/closed makes new cases additive; Liskov keeps subtypes honest; interface segregation keeps interfaces small; dependency inversion points dependencies at abstractions. Apply them where change is likely, and prefer composition, simplicity and no speculative generality.
