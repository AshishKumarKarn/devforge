---
level: Intermediate
priority: critical
summary: The patterns that matter in interviews and real code, strategy, factory, builder, observer, state, decorator, adapter, command, chain of responsibility and singleton, with when to use each and a runnable example combining several.
objectives:
  - Recognise which pattern a problem calls for
  - Implement the core patterns idiomatically in modern Java
  - Avoid pattern overuse
related: [lld/01-foundations/01-solid-principles.md, lld/02-problems/05-vending-machine.md, lld/02-problems/04-elevator-system.md]
refs: [gof-refactoring-guru, effective-java]
---
# Design patterns essentials

!!! tip "Go deeper"
    The [Design Patterns course](../../design-patterns/index.md) covers each pattern as a runnable modern-Java program, the patterns inside Spring and the JDK, enterprise patterns and refactoring.

A pattern is a named solution to a recurring design problem. Naming it in an interview ("the pricing rules are a strategy") communicates a whole design in one word. Use patterns to solve problems you have, not to decorate code.

## The ones that matter most

| Pattern | Problem it solves | Appears in |
|---|---|---|
| **Strategy** | interchangeable algorithms chosen at runtime | pricing, spot allocation, elevator scheduling, split rules |
| **Factory** | creating the right subtype without `new` everywhere | vehicles, notifications, parsers |
| **Builder** | objects with many optional parameters, readable and immutable | requests, configurations |
| **Observer** | notify many listeners of events without coupling | display boards, notifications, UI |
| **State** | behaviour that changes with internal state | vending machine, order lifecycle, TCP |
| **Decorator** | add behaviour by wrapping (logging, caching, retries) | `BufferedInputStream`, middleware |
| **Adapter** | make an incompatible interface fit | third-party payment SDKs |
| **Command** | requests as objects: queue, log, undo | job queues, editors, transactions |
| **Chain of responsibility** | pass a request along handlers until one handles it | filters, validation, approval, cash dispensing |
| **Singleton** | exactly one instance | prefer dependency injection; use an `enum` if you must |

## A combined example

A notification system: a **factory** creates channels, **decorators** add retry and logging, a **builder** constructs messages, and **observers** react to order events.

```java title="Patterns.java"
import java.util.*;
import java.util.function.*;

public class Patterns {
    // Builder: immutable message with optional fields
    record Message(String to, String subject, String body, boolean urgent) {
        static Builder to(String to) { return new Builder(to); }
        static final class Builder {
            private final String to; private String subject = "", body = ""; private boolean urgent;
            Builder(String to) { this.to = to; }
            Builder subject(String s) { subject = s; return this; }
            Builder body(String b) { body = b; return this; }
            Builder urgent() { urgent = true; return this; }
            Message build() { return new Message(to, subject, body, urgent); }
        }
    }

    // Strategy-like channel interface
    interface Channel { void send(Message m); }
    record Email() implements Channel { public void send(Message m) { System.out.println("  email to " + m.to() + ": " + m.subject()); } }
    record Sms() implements Channel { public void send(Message m) { System.out.println("  sms to " + m.to() + ": " + m.body()); } }

    // Decorators: wrap a channel to add behaviour
    record Logged(Channel inner) implements Channel {
        public void send(Message m) { System.out.println("  [log] sending via " + inner.getClass().getSimpleName()); inner.send(m); }
    }
    static final class Retrying implements Channel {
        private final Channel inner; private int failuresLeft;
        Retrying(Channel inner, int simulatedFailures) { this.inner = inner; this.failuresLeft = simulatedFailures; }
        public void send(Message m) {
            for (int attempt = 1; ; attempt++) {
                try {
                    if (failuresLeft-- > 0) throw new RuntimeException("timeout");
                    inner.send(m); return;
                } catch (RuntimeException e) {
                    System.out.println("  attempt " + attempt + " failed: " + e.getMessage());
                    if (attempt == 3) throw e;
                }
            }
        }
    }

    // Factory: one place decides how channels are built
    static Channel channelFor(String kind) {
        return switch (kind) {
            case "email" -> new Logged(new Email());
            case "sms" -> new Logged(new Retrying(new Sms(), 1));
            default -> throw new IllegalArgumentException(kind);
        };
    }

    // Observer: listeners subscribe to events
    static final class OrderEvents {
        private final List<Consumer<String>> listeners = new ArrayList<>();
        void subscribe(Consumer<String> l) { listeners.add(l); }
        void publish(String event) { listeners.forEach(l -> l.accept(event)); }
    }

    public static void main(String[] args) {
        OrderEvents events = new OrderEvents();
        events.subscribe(e -> { System.out.println("customer listener: " + e);
            channelFor("email").send(Message.to("ana@example.com").subject("Order " + e).build()); });
        events.subscribe(e -> { if (e.contains("SHIPPED")) { System.out.println("sms listener: " + e);
            channelFor("sms").send(Message.to("+1555").body("Your order shipped").urgent().build()); } });

        events.publish("1001 CONFIRMED");
        events.publish("1001 SHIPPED");
    }
}
```

```text title="Output"
customer listener: 1001 CONFIRMED
  [log] sending via Email
  email to ana@example.com: Order 1001 CONFIRMED
customer listener: 1001 SHIPPED
  [log] sending via Email
  email to ana@example.com: Order 1001 SHIPPED
sms listener: 1001 SHIPPED
  [log] sending via Retrying
  attempt 1 failed: timeout
  sms to +1555: Your order shipped
```

## Notes on specific patterns

- **Singleton**: hidden global state, hard to test. If one instance is required, let the container create one; otherwise `enum Registry { INSTANCE; }` is the safest Java form (serialisation and reflection safe).
- **Strategy with lambdas**: for one-method strategies, a functional interface and a lambda replace a class hierarchy.
- **State versus strategy**: same structure; in state, the object **switches its own** behaviour object as it transitions, while a strategy is chosen by the client.
- **Decorator versus inheritance**: decorators combine at runtime (`Logged(Retrying(Sms))`) without a class for each combination.
- **Observer pitfalls**: listeners that throw, slow listeners blocking publishers, and memory leaks from listeners never unsubscribed.

## Common mistakes

- Pattern for its own sake: an `AbstractFactoryFactory` for one implementation.
- Singletons for everything, making tests depend on order.
- Observers doing heavy work synchronously in the publisher's thread.

## Interview questions

??? question "Strategy or state?"
    Both delegate to an interchangeable object. In strategy the client chooses the algorithm and it usually stays fixed; in state the context changes its current state object itself as events occur, and each state decides the next. **Follow-up:** "Where would you use each in a vending machine?" State for idle, has-money, dispensing; strategy for payment methods or change-making.

??? question "Why is singleton considered an anti-pattern?"
    It is global mutable state: it hides dependencies, couples tests and makes substitution hard. Single instances are fine when created and injected by the composition root.

## Summary

Know strategy, factory, builder, observer, state, decorator, adapter, command and chain of responsibility well enough to recognise and code them quickly; avoid singletons in favour of injection, and use patterns only where they remove real duplication or coupling.
