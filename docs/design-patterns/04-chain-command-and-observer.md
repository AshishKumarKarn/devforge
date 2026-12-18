---
level: Senior
summary: Behavioural patterns for request processing and events, chain of responsibility as used by servlet filters and Spring Security with a runnable logging, auth and rate-limit chain, command with undo, and observer with an event bus that isolates failing listeners and returns an unsubscribe handle.
objectives:
  - Build a handler chain where each step may stop or pass the request
  - Represent operations as commands that can be undone or queued
  - Design in-process events without hidden coupling or leaks
related: [spring-security/01-the-filter-chain.md, design-patterns/05-state-strategy-and-template-method.md, kafka/index.md]
refs: [gof-book, fowler-eaa]
---
# Chain, command and observer

## Chain of responsibility

Each handler does its part and decides whether to call the next. Servlet filters, Spring Security's [filter chain](../spring-security/01-the-filter-chain.md), Netty pipelines and OkHttp interceptors all work this way.

```java title="Chain.java"
import java.util.*;

/** Chain of responsibility: each handler does its part and decides whether to pass the request on. Servlet filters and Spring Security work this way. */
public class Chain {
    record Request(String path, Map<String, String> headers) {}
    interface Handler { String handle(Request r, Next next); }
    interface Next { String proceed(Request r); }

    static String run(List<Handler> handlers, Request r, Handler endpoint) {
        return new Object() {
            String at(int i, Request req) {
                if (i == handlers.size()) return endpoint.handle(req, x -> { throw new IllegalStateException(); });
                return handlers.get(i).handle(req, next -> at(i + 1, next));
            }
        }.at(0, r);
    }

    public static void main(String[] args) {
        List<String> log = new ArrayList<>();
        Handler logging = (r, n) -> { log.add("log " + r.path()); String res = n.proceed(r); log.add("log done " + res); return res; };
        Handler auth = (r, n) -> r.headers().containsKey("Authorization") ? n.proceed(r) : "401";
        Handler rateLimit = new Handler() { int count; public String handle(Request r, Next n) { return ++count > 2 ? "429" : n.proceed(r); } };
        Handler endpoint = (r, n) -> "200 " + r.path();
        List<Handler> chain = List.of(logging, auth, rateLimit);
        Map<String, String> token = Map.of("Authorization", "Bearer t");
        for (Request r : List.of(new Request("/orders", token), new Request("/orders", Map.of()), new Request("/orders/7", token), new Request("/orders/8", token)))
            System.out.println(r.path() + (r.headers().isEmpty() ? " (no token)" : "") + " -> " + run(chain, r, endpoint));
        System.out.println(log);
    }
}
```

```text title="Output"
/orders -> 200 /orders
/orders (no token) -> 401
/orders/7 -> 200 /orders/7
/orders/8 -> 429
[log /orders, log done 200 /orders, log /orders, log done 401, log /orders/7, log done 200 /orders/7, log /orders/8, log done 429]
```

- **Order is behaviour**: authentication before rate limiting means unauthenticated requests do not consume quota. Swap them and they do.
- A handler can act **before and after** the rest (`logging` wraps the whole call), short-circuit (`auth` returns 401) or modify the request it passes on.

```mermaid
sequenceDiagram
    %% narration: A request enters the logging handler, which passes it to authentication. Without a token authentication
    %% narration: returns 401 and the rate limiter and endpoint never run. With a token, the rate limiter counts it and passes it
    %% narration: to the endpoint, and the response travels back through each handler.
    participant L as logging
    participant A as auth
    participant R as rate limit
    participant E as endpoint
    L->>A: proceed /orders/7
    A->>R: token present, proceed
    R->>E: count 2 of 2, proceed
    E-->>R: 200 /orders/7
    R-->>A: 200
    A-->>L: 200, log done
    Note over L,A: a request without a token stops at auth with 401
```

## Command

A command turns a request into an object: it can be **queued, logged, retried, sent elsewhere or undone**.

```java title="CommandUndo.java"
import java.util.*;

/** Command: a request as an object, so it can be queued, logged, retried or undone. */
public class CommandUndo {
    static final class Cart { final Map<String, Integer> lines = new TreeMap<>(); public String toString() { return lines.toString(); } }
    interface Command { void apply(Cart c); void undo(Cart c); }
    record Add(String sku, int qty) implements Command {
        public void apply(Cart c) { c.lines.merge(sku, qty, Integer::sum); }
        public void undo(Cart c) { c.lines.computeIfPresent(sku, (k, v) -> v - qty == 0 ? null : v - qty); }
    }
    record Remove(String sku, int[] removed) implements Command {
        Remove(String sku) { this(sku, new int[1]); }
        public void apply(Cart c) { removed[0] = Optional.ofNullable(c.lines.remove(sku)).orElse(0); }
        public void undo(Cart c) { if (removed[0] > 0) c.lines.put(sku, removed[0]); }
    }

    public static void main(String[] args) {
        Cart cart = new Cart(); Deque<Command> history = new ArrayDeque<>();
        for (Command cmd : List.of(new Add("book", 1), new Add("pen", 3), new Add("book", 1), new Remove("pen"))) {
            cmd.apply(cart); history.push(cmd); System.out.println("do   " + cmd.getClass().getSimpleName() + " -> " + cart);
        }
        while (history.size() > 1) { Command c = history.pop(); c.undo(cart); System.out.println("undo " + c.getClass().getSimpleName() + " -> " + cart); }
    }
}
```

```text title="Output"
do   Add -> {book=1}
do   Add -> {book=1, pen=3}
do   Add -> {book=2, pen=3}
do   Remove -> {book=2}
undo Remove -> {book=2, pen=3}
undo Add -> {book=1, pen=3}
undo Add -> {book=1}
```

`Remove` remembers what it removed so undo can restore it. The same idea, at system scale, is a **job queue** (each message is a command) and **event sourcing** (an append-only log of what happened, replayable). For a simple callback, a `Runnable` is enough; use command objects when you need the extra capabilities.

## Observer

Publishers announce events; subscribers react, and the publisher does not know who they are. Swing listeners, Spring's `ApplicationEventPublisher` and `@EventListener`, and reactive streams all build on it.

```java title="ObserverEvents.java"
import java.util.*;
import java.util.function.Consumer;

/** Observer: publishers do not know their subscribers. In-process events are synchronous by default, so one slow or failing listener affects the publisher. */
public class ObserverEvents {
    record OrderPlaced(String orderId, long cents) {}
    static final class EventBus {
        private final Map<Class<?>, List<Consumer<Object>>> listeners = new HashMap<>();
        @SuppressWarnings("unchecked") <T> Runnable subscribe(Class<T> type, Consumer<T> l) {
            listeners.computeIfAbsent(type, k -> new ArrayList<>()).add((Consumer<Object>) l);
            return () -> listeners.get(type).remove(l);                // keep the handle: forgotten listeners leak
        }
        void publish(Object event) {
            for (Consumer<Object> l : List.copyOf(listeners.getOrDefault(event.getClass(), List.of()))) {
                try { l.accept(event); } catch (RuntimeException e) { System.out.println("  listener failed: " + e.getMessage() + " (others still run)"); }
            }
        }
    }

    public static void main(String[] args) {
        EventBus bus = new EventBus();
        bus.subscribe(OrderPlaced.class, e -> System.out.println("  email: confirmation for " + e.orderId()));
        Runnable unsubscribe = bus.subscribe(OrderPlaced.class, e -> System.out.println("  loyalty: +" + e.cents() / 100 + " points"));
        bus.subscribe(OrderPlaced.class, e -> { if (e.cents() > 100_000) throw new IllegalStateException("fraud service down"); });
        System.out.println("publish o-1"); bus.publish(new OrderPlaced("o-1", 4_999));
        System.out.println("publish o-2"); bus.publish(new OrderPlaced("o-2", 250_000));
        unsubscribe.run();
        System.out.println("publish o-3 after loyalty unsubscribed"); bus.publish(new OrderPlaced("o-3", 1_000));
    }
}
```

```text title="Output"
publish o-1
  email: confirmation for o-1
  loyalty: +49 points
publish o-2
  email: confirmation for o-2
  loyalty: +2500 points
  listener failed: fraud service down (others still run)
publish o-3 after loyalty unsubscribed
  email: confirmation for o-3
```

Things that bite in real systems:

- **In-process events are synchronous by default**: a slow listener slows the publisher, and an exception can abort the publisher's transaction unless isolated (as here).
- **Forgotten subscriptions leak** memory and keep doing work. Return an unsubscribe handle, or tie subscriptions to a lifecycle.
- **Hidden control flow**: "what happens when an order is placed?" is no longer answerable by reading one method. Keep events for genuinely independent reactions.
- Spring: `@TransactionalEventListener(phase = AFTER_COMMIT)` runs only if the transaction commits, so emails are not sent for rolled-back orders. Across services, events go through a broker ([Kafka](../kafka/index.md)) with the outbox pattern.

## Interview angle

??? question "Where do you see chain of responsibility in Java frameworks?"
    Servlet filters and Spring Security's SecurityFilterChain, Spring MVC interceptors, Netty channel pipelines, OkHttp interceptors. Each handler can process the request, short-circuit with a response, or pass it on, and order determines behaviour.

??? question "What are the risks of the observer pattern?"
    Synchronous listeners slowing or breaking the publisher, exceptions propagating into the publisher's transaction, memory leaks from listeners never removed, and control flow that is hard to follow. Isolate failures, manage subscription lifecycles, and use after-commit or asynchronous delivery where appropriate.
