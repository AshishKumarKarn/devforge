---
level: Senior
summary: State, strategy and template method, an order state machine with sealed states and events where illegal transitions are rejected, strategies as functions, and template method compared with composition in runnable programs.
objectives:
  - Model lifecycles as explicit state machines
  - Choose strategy objects or functions for varying behaviour
  - Prefer composition over template-method inheritance where it helps
related: [design-patterns/01-patterns-in-modern-java.md, lld/01-foundations/02-object-modelling.md, microservices/index.md]
refs: [gof-book, jep441, effective-java]
---
# State, strategy and template method

## State: make illegal states unrepresentable

An order is pending, paid, shipped or cancelled, and what you may do depends on which. Booleans (`paid`, `shipped`, `cancelled`) allow nonsense like paid and cancelled and not paid but shipped. A sealed hierarchy of states, each carrying only the data valid in that state, does not:

```java title="OrderState.java"
import java.util.*;

/** State: behaviour depends on state, and only legal transitions exist. A sealed hierarchy makes illegal states unrepresentable. */
public class OrderState {
    sealed interface State permits Pending, Paid, Shipped, Cancelled {}
    record Pending() implements State {}
    record Paid(String paymentId) implements State {}
    record Shipped(String paymentId, String tracking) implements State {}
    record Cancelled(String reason) implements State {}

    sealed interface Event permits Pay, Ship, Cancel {}
    record Pay(String paymentId) implements Event {}
    record Ship(String tracking) implements Event {}
    record Cancel(String reason) implements Event {}

    static State on(State s, Event e) {
        return switch (s) {
            case Pending p -> switch (e) {
                case Pay pay -> new Paid(pay.paymentId());
                case Cancel c -> new Cancelled(c.reason());
                case Ship sh -> throw new IllegalStateException("cannot ship an unpaid order");
            };
            case Paid p -> switch (e) {
                case Ship sh -> new Shipped(p.paymentId(), sh.tracking());
                case Cancel c -> new Cancelled(c.reason() + ", refund " + p.paymentId());
                case Pay pay -> throw new IllegalStateException("already paid");
            };
            case Shipped sh -> throw new IllegalStateException("shipped orders are final, use a return");
            case Cancelled c -> throw new IllegalStateException("cancelled orders are final");
        };
    }

    public static void main(String[] args) {
        State s = new Pending();
        for (Event e : List.of(new Ship("T1"), new Pay("pay-9"), new Pay("pay-10"), new Ship("T1"), new Cancel("customer"))) {
            try { s = on(s, e); System.out.println(e + " -> " + s); }
            catch (IllegalStateException ex) { System.out.println(e + " rejected: " + ex.getMessage()); }
        }
    }
}
```

```text title="Output"
Ship[tracking=T1] rejected: cannot ship an unpaid order
Pay[paymentId=pay-9] -> Paid[paymentId=pay-9]
Pay[paymentId=pay-10] rejected: already paid
Ship[tracking=T1] -> Shipped[paymentId=pay-9, tracking=T1]
Cancel[reason=customer] rejected: shipped orders are final, use a return
```

```mermaid
stateDiagram-v2
    %% narration: An order starts pending. Paying moves it to paid, and cancelling a pending order cancels it. A paid order can be
    %% narration: shipped or cancelled with a refund. Shipped and cancelled are final states. Any other event is rejected.
    [*] --> Pending
    Pending --> Paid: Pay
    Pending --> Cancelled: Cancel
    Paid --> Shipped: Ship
    Paid --> Cancelled: Cancel, refund
    Shipped --> [*]
    Cancelled --> [*]
```

- The transition function is **total and checked by the compiler**: a new state or event forces every switch to handle it.
- `Shipped` carries a tracking number; `Pending` cannot have one. The data model matches the lifecycle.
- The classic GoF version gives each state class its own methods (`pay()`, `ship()`); the switch version keeps all transitions in one readable place. Both are the state pattern.
- In persistence, store the state name and its fields, and guard transitions with optimistic locking ([DynamoDB conditions](../aws/06-databases-aurora-and-dynamodb.md) or a version column).

## Strategy

Varying an algorithm behind one interface: pricing rules, retry policies, routing. With one method and no state, a **function** is the strategy (`Map<String, DoubleUnaryOperator>` in [lesson 1](01-patterns-in-modern-java.md)). Use named strategy classes when they have several methods, configuration, or need to be listed and described (for example selectable pricing plans).

Strategy and state look alike in code. The difference is who chooses: the **client** picks a strategy; a **state** changes itself as events arrive.

## Template method versus composition

```java title="TemplateVsComposition.java"
import java.util.*;
import java.util.function.*;

/** Template method fixes the algorithm's skeleton in a base class. Composition passes the varying steps in, which is easier to test and combine. */
public class TemplateVsComposition {
    abstract static class ReportJob {                                   // template method
        final String run() { List<String> rows = fetch(); return header() + "\n" + String.join("\n", rows.stream().map(this::format).toList()); }
        abstract List<String> fetch();
        abstract String format(String row);
        String header() { return "REPORT"; }                            // hook with a default
    }
    static final class SalesReport extends ReportJob {
        List<String> fetch() { return List.of("book:12", "pen:30"); }
        String format(String row) { return " * " + row.replace(":", " x"); }
    }

    record Report(Supplier<List<String>> fetch, UnaryOperator<String> format, String header) {   // composition
        String run() { return header + "\n" + String.join("\n", fetch.get().stream().map(format).toList()); }
    }

    public static void main(String[] args) {
        System.out.println(new SalesReport().run());
        System.out.println(new Report(() -> List.of("book:12", "pen:30"), r -> " - " + r.toUpperCase(), "SALES (composed)").run());
    }
}
```

```text title="Output"
REPORT
 * book x12
 * pen x30
SALES (composed)
 - BOOK:12
 - PEN:30
```

The template method fixes the algorithm in a base class and lets subclasses fill in steps. It works, and Spring uses it widely (`JdbcTemplate` takes callbacks, `AbstractRoutingDataSource` takes subclasses), but inheritance couples subclasses to the base class's internals, and a report cannot combine one class's fetch with another's format. Passing the steps in as functions or objects (composition) gives the same structure, combines freely and tests without subclassing.

## Interview angle

??? question "How would you implement an order lifecycle?"
    As an explicit state machine: a closed set of states, each holding only the data valid in it, and a transition function from state and event to new state that rejects illegal moves. In modern Java, sealed interfaces with records and an exhaustive switch. Persist the state with a version for optimistic concurrency.

??? question "Strategy versus state?"
    Same structure, different control. With strategy, the client chooses the behaviour (a pricing algorithm). With state, the object switches its own behaviour as its state changes in response to events (an order moving from paid to shipped).
