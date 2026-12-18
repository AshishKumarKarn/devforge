---
level: Intermediate
summary: Structural patterns, an adapter around a legacy payment client, a retrying decorator, and a JDK dynamic proxy that traces any interface in one runnable program, how to tell the three wrappers apart, plus composite and facade.
objectives:
  - Distinguish adapter, decorator and proxy by intent
  - Write a decorator and a dynamic proxy
  - Use composite and facade to simplify client code
related: [design-patterns/06-patterns-in-spring-and-the-jdk.md, spring-boot/02-aop-and-proxies.md, hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md]
refs: [gof-book, java-proxy]
---
# Structural patterns

Adapter, decorator and proxy all wrap an object. They differ in **why**:

| Pattern | Interface | Purpose |
|---|---|---|
| **Adapter** | Different from the wrapped object's | Make an incompatible class fit the interface you need |
| **Decorator** | Same as the wrapped object's | Add behaviour (retries, caching, metrics), stackable |
| **Proxy** | Same | Control access: lazy loading, security, remote calls, transactions |

## The program

```java title="Structural.java"
import java.lang.reflect.*;
import java.util.*;

/** Adapter, decorator and a JDK dynamic proxy: three ways to wrap an object, for three different reasons. */
public class Structural {
    interface PaymentGateway { String charge(String orderId, long cents); }

    // A third-party SDK with a different shape.
    static final class LegacyPayClient { int pay(double amountEuros, String ref) { return ref.hashCode() & 0xffff; } }

    // Adapter: make the legacy client fit our interface.
    record LegacyPayAdapter(LegacyPayClient client) implements PaymentGateway {
        public String charge(String orderId, long cents) { return "legacy-tx-" + client.pay(cents / 100.0, orderId); }
    }

    // Decorator: same interface, added behaviour, stackable.
    record Retrying(PaymentGateway inner, int attempts) implements PaymentGateway {
        public String charge(String orderId, long cents) {
            for (int i = 1; ; i++) { try { return inner.charge(orderId, cents); } catch (RuntimeException e) { if (i == attempts) throw e; System.out.println("  retry " + i + " after " + e.getMessage()); } }
        }
    }
    static final class Flaky implements PaymentGateway { int calls; public String charge(String o, long c) { if (++calls < 3) throw new IllegalStateException("timeout"); return "tx-" + o; } }

    // Dynamic proxy: one handler for every method of any interface (how Spring AOP, Mockito and JDK RPC work).
    @SuppressWarnings("unchecked")
    static <T> T timed(T target, Class<T> type, List<String> log) {
        return (T) Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, (proxy, method, args) -> {
            log.add("-> " + method.getName() + Arrays.toString(args));
            Object result = method.invoke(target, args);
            log.add("<- " + result);
            return result;
        });
    }

    public static void main(String[] args) {
        System.out.println(new LegacyPayAdapter(new LegacyPayClient()).charge("o-1", 1999));
        System.out.println(new Retrying(new Flaky(), 3).charge("o-2", 500));
        List<String> log = new ArrayList<>();
        PaymentGateway g = timed(new LegacyPayAdapter(new LegacyPayClient()), PaymentGateway.class, log);
        g.charge("o-3", 100);
        log.forEach(System.out::println);
        System.out.println("proxy class: " + g.getClass().getSimpleName().replaceAll("\\d+", "N") + ", is a Proxy: " + Proxy.isProxyClass(g.getClass()));
    }
}
```

```text title="Output"
legacy-tx-42579
  retry 1 after timeout
  retry 2 after timeout
tx-o-2
-> charge[o-3, 100]
<- legacy-tx-42581
proxy class: $ProxyN, is a Proxy: true
```

- The **adapter** converts cents to euros and the legacy integer result to our transaction id. The rest of the code depends only on `PaymentGateway`, so replacing the vendor touches one class. This is also the "anti-corruption layer" in domain-driven design.
- The **decorator** adds retries without changing the gateway or its callers. Stack them: `new Metrics(new Retrying(new CircuitBreaker(gateway)))`. Order matters (should metrics count each retry or each call?).
- The **dynamic proxy** handles every method of any interface with one `InvocationHandler`. This is how Spring AOP adds `@Transactional`, how Mockito creates mocks and how RPC clients turn interface calls into network calls.

```mermaid
sequenceDiagram
    %% narration: The caller calls charge on what it thinks is a gateway. The proxy's handler logs, then calls the retrying decorator,
    %% narration: which calls the adapter, which translates the call for the legacy client. Results flow back through each wrapper.
    participant C as caller
    participant P as dynamic proxy, tracing
    participant D as Retrying decorator
    participant A as LegacyPayAdapter
    participant L as LegacyPayClient
    C->>P: charge("o-3", 100)
    P->>P: log the call
    P->>D: invoke charge
    D->>A: charge, attempt 1
    A->>L: pay(1.00 euros, "o-3")
    L-->>A: 42581
    A-->>D: "legacy-tx-42581"
    D-->>P: result
    P->>P: log the result
    P-->>C: "legacy-tx-42581"
```

## Composite and facade

- **Composite** treats a tree of objects and single objects the same way: a `PriceRule` that is either one rule or a group of rules, a UI component tree, a file system. A sealed interface with a `Group(List<Node>)` record is the modern shape.
- **Facade** gives a simple interface over a subsystem: one `CheckoutService.placeOrder` call that coordinates inventory, payment and shipping clients. Facades are good; facades that grow into god classes are not ([lesson 8](08-anti-patterns-and-refactoring.md)).

## Interview angle

??? question "Adapter, decorator and proxy all wrap objects. How are they different?"
    By intent and interface. An adapter changes the interface to fit what clients expect. A decorator keeps the interface and adds behaviour, and decorators stack. A proxy keeps the interface and controls access: lazy loading, security, remote access, transactions.

??? question "How does a JDK dynamic proxy work?"
    Proxy.newProxyInstance generates a class at runtime that implements the given interfaces and forwards every call to an InvocationHandler with the Method and arguments. The handler can add behaviour and invoke the real target. It only works for interfaces; class-based proxies need bytecode generation such as CGLIB or ByteBuddy.
