---
level: Senior
objectives:
  - Find defects in plausible production code
  - Name the rule violated and the smallest safe fix
prereqs: [core-java/13-java-memory-model/happens-before.md, core-java/12-garbage-collection/troubleshooting.md]
related: [core-java/14-interview-preparation/scenarios.md, core-java/16-exercises/index.md]
refs: [jls17, troubleshoot]
---
# Debugging scenarios

Each snippet passed code review somewhere. Find the bug before opening the answer.

## 1. The scheduled job that stopped

```java
ScheduledExecutorService scheduler = Executors.newScheduledThreadPool(1);
scheduler.scheduleAtFixedRate(() -> syncPrices(), 0, 1, TimeUnit.MINUTES);
```

Prices were last updated nine days ago. Nothing in the logs.

??? success "Answer"
    An exception from a periodic task **cancels all future runs** and is stored in a `ScheduledFuture` nobody reads. Catch and log inside the task, and alert on "time since last success". The absence of success is a better signal than the presence of errors.

## 2. The cache that is never hit

```java
record Query(String sql, Object[] params) {}
Map<Query, Result> cache = new ConcurrentHashMap<>();
```

??? success "Answer"
    Arrays use identity for `equals` and `hashCode`, so equal parameters never match and the map grows without limit. Use `List<Object>` with `List.copyOf`, and a bounded cache.

## 3. The configuration that is sometimes empty

```java
class Features {
    private Map<String, Boolean> flags = new HashMap<>();
    void reload() {                       // called by a timer thread
        flags.clear();
        flags.putAll(loadFromDb());
    }
    boolean enabled(String f) { return flags.getOrDefault(f, false); }
}
```

??? success "Answer"
    Two bugs. A data race on a `HashMap`, and even with a concurrent map, readers see an empty map between `clear` and `putAll`. Fix: `volatile Map<String, Boolean> flags`, and `flags = Map.copyOf(loadFromDb())`. If loading fails, the old value survives, too.

## 4. The lock that does not lock

```java
private Integer balance = 0;
void deposit(int amount) {
    synchronized (balance) { balance += amount; }
}
```

??? success "Answer"
    `balance += amount` assigns a *new* `Integer`, so threads lock different objects. Small values are cached and shared with unrelated code as well. Use a `private final Object lock`, or `AtomicInteger`.

## 5. The transfer that hangs twice a year

```java
void transfer(Account from, Account to, long amount) {
    synchronized (from) {
        synchronized (to) { from.debit(amount); to.credit(amount); }
    }
}
```

??? success "Answer"
    Two opposite transfers deadlock. Impose an order: lock the account with the smaller ID first. With equal IDs, reject the transfer. In a real system the database does this, with rows locked in sorted order.

## 6. The slow endpoint with low CPU

```java
@Transactional
public Invoice create(Order order) {
    Invoice invoice = repository.save(new Invoice(order));
    byte[] pdf = pdfClient.render(invoice);       // HTTP, p99 4 s
    storage.upload(pdf);
    return invoice;
}
```

??? success "Answer"
    A database connection is held for the duration of two remote calls. With 10 connections and 4 s, the maximum is 2.5 invoices per second. If the upload fails, the transaction rolls back, yet the rendering already happened. Commit first, then process rendering asynchronously through an [outbox](../../hld/09-distributed-transactions/outbox-cdc.md).

## 7. Read a GC log

```text
[3601.2s] GC(912) Pause Young (Concurrent Start) (G1 Humongous Allocation) 3010M->2950M(4096M) 38ms
[3602.9s] GC(914) Pause Young (Normal) (G1 Evacuation Pause) (Evacuation Failure: Allocation) 4010M->3990M(4096M) 210ms
[3603.4s] GC(915) Pause Full (G1 Compaction Pause) 4080M->2890M(4096M) 2890ms
```

What happened, and is this a leak?

??? success "Answer"
    Large arrays were allocated directly in old regions and started marking. Marking could not finish before the heap filled. Evacuation found no free regions, and a full GC took 2.9 s. It is **not necessarily a leak**: the full GC returned to 2890 MB, similar to before. The live set is simply about 70% of the heap. Remove the large arrays, and give the heap more room.

## 8. The stream that corrupts data

```java
List<Long> ids = new ArrayList<>();
orders.parallelStream().filter(Order::open).forEach(o -> ids.add(o.id()));
```

??? success "Answer"
    Unsynchronized `ArrayList` from several threads: lost elements, nulls or `ArrayIndexOutOfBoundsException`. Use `orders.stream().filter(Order::open).map(Order::id).toList()`. Parallelism was pointless here in any case.

## Summary

The recurring causes: swallowed failures, identity instead of equality, non-atomic replacement, wrong lock object, inconsistent lock order, remote calls inside transactions. Keep this list as a review checklist.
