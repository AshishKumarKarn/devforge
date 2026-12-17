---
level: Senior
objectives:
  - Implement classic interview components correctly, including concurrency
  - Compare your solution with a reviewed reference
related: [core-java/16-exercises/debugging.md, core-java/16-exercises/projects.md, core-java/07-collections/iteration-and-concurrent.md]
refs: [api-jucpkg, api-linkedhashmap]
---
# Coding exercises

Try each for 30 minutes before opening the solution. Say your invariants aloud, as you would in an interview.

## 1. Bounded blocking queue

**Task.** `put` blocks when full, `take` blocks when empty. Support interruption. No `java.util.concurrent` queues.

```mermaid
flowchart LR
    P["producers"] -->|"put, wait on notFull"| B["ring buffer, one lock"] -->|"take, wait on notEmpty"| C["consumers"]
```

??? success "Solution"

    ```java title="BoundedQueue.java"
    import java.util.concurrent.locks.*;

    public class BoundedQueue<E> {
        private final Object[] items;
        private int head, size;
        private final ReentrantLock lock = new ReentrantLock();
        private final Condition notFull = lock.newCondition(), notEmpty = lock.newCondition();

        public BoundedQueue(int capacity) { items = new Object[capacity]; }

        public void put(E e) throws InterruptedException {
            lock.lockInterruptibly();
            try {
                while (size == items.length) notFull.await();
                items[(head + size++) % items.length] = e;
                notEmpty.signal();
            } finally { lock.unlock(); }
        }
        @SuppressWarnings("unchecked")
        public E take() throws InterruptedException {
            lock.lockInterruptibly();
            try {
                while (size == 0) notEmpty.await();
                E e = (E) items[head];
                items[head] = null;                       // allow collection
                head = (head + 1) % items.length;
                size--;
                notFull.signal();
                return e;
            } finally { lock.unlock(); }
        }
        public static void main(String[] args) throws Exception {
            var q = new BoundedQueue<Integer>(8);
            long[] sum = new long[1];
            Thread consumer = new Thread(() -> { try { for (int i = 0; i < 10_000; i++) sum[0] += q.take(); } catch (InterruptedException e) { } });
            consumer.start();
            for (int i = 0; i < 10_000; i++) q.put(i);
            consumer.join();
            System.out.println(sum[0]);
        }
    }
    ```

    ```text title="Output"
    49995000
    ```

    **Review points.** `while`, not `if`. Two conditions, so `signal` wakes the right kind of thread; with a single monitor you need `notifyAll`. Null the slot. Reading `sum[0]` is safe because of `join`.

## 2. LRU cache in O(1)

**Task.** `get` and `put` in O(1), without `LinkedHashMap`.

??? success "Solution"

    ```java title="LruCache.java"
    import java.util.*;

    public class LruCache<K, V> {
        private static final class Node<K, V> { K key; V value; Node<K, V> prev, next; }
        private final Map<K, Node<K, V>> index = new HashMap<>();
        private final Node<K, V> head = new Node<>(), tail = new Node<>();      // sentinels
        private final int capacity;

        public LruCache(int capacity) { this.capacity = capacity; head.next = tail; tail.prev = head; }

        public V get(K key) {
            var n = index.get(key);
            if (n == null) return null;
            unlink(n); addFirst(n);
            return n.value;
        }
        public void put(K key, V value) {
            var n = index.get(key);
            if (n != null) { n.value = value; unlink(n); addFirst(n); return; }
            if (index.size() == capacity) { var lru = tail.prev; unlink(lru); index.remove(lru.key); }
            n = new Node<>(); n.key = key; n.value = value;
            addFirst(n); index.put(key, n);
        }
        private void unlink(Node<K, V> n) { n.prev.next = n.next; n.next.prev = n.prev; }
        private void addFirst(Node<K, V> n) { n.next = head.next; n.prev = head; head.next.prev = n; head.next = n; }

        public static void main(String[] args) {
            var c = new LruCache<String, Integer>(2);
            c.put("a", 1); c.put("b", 2); c.get("a"); c.put("c", 3);
            System.out.println(c.get("a") + " " + c.get("b") + " " + c.get("c"));
        }
    }
    ```

    ```text title="Output"
    1 null 3
    ```

    **Review points.** Sentinels remove all special cases. The node stores its key, otherwise eviction cannot update the index. **Follow-up**: thread safety needs a full lock, because `get` writes. For scale, shard by key hash.

## 3. Token bucket

**Task.** Allow on average `rate` permits per second with bursts up to `capacity`. Testable without sleeping.

??? success "Solution"

    ```java title="TokenBucket.java"
    import java.util.function.LongSupplier;

    public class TokenBucket {
        private final long capacity;
        private final double perNano;
        private final LongSupplier clock;
        private double tokens;
        private long last;

        public TokenBucket(long capacity, double perSecond, LongSupplier nanoClock) {
            this.capacity = capacity; this.perNano = perSecond / 1e9; this.clock = nanoClock;
            this.tokens = capacity; this.last = nanoClock.getAsLong();
        }
        public synchronized boolean tryAcquire() {
            long now = clock.getAsLong();
            tokens = Math.min(capacity, tokens + (now - last) * perNano);     // refill lazily, no timer
            last = now;
            if (tokens < 1) return false;
            tokens -= 1;
            return true;
        }
        public static void main(String[] args) {
            long[] now = {0};
            var b = new TokenBucket(2, 10, () -> now[0]);
            System.out.print(b.tryAcquire() + " " + b.tryAcquire() + " " + b.tryAcquire());
            now[0] += 100_000_000;
            System.out.println(" " + b.tryAcquire() + " " + b.tryAcquire());
        }
    }
    ```

    ```text title="Output"
    true true false true false
    ```

    **Review points.** Lazy refill needs no background thread. Inject the clock. Use a monotonic source in production (`System::nanoTime`). The distributed version is in [Rate limiting](../../hld/04-load-balancing/rate-limiting.md).

## 4. Memoizer without duplicate computation

**Task.** Compute an expensive value once per key, even if many threads ask at the same time. Failures must not be cached.

??? success "Solution"

    ```java title="Memoizer.java"
    import java.util.concurrent.*;
    import java.util.concurrent.atomic.AtomicInteger;
    import java.util.function.Function;

    public class Memoizer<K, V> {
        private final ConcurrentMap<K, CompletableFuture<V>> cache = new ConcurrentHashMap<>();
        private final Function<K, V> loader;
        public Memoizer(Function<K, V> loader) { this.loader = loader; }

        public V get(K key) {
            var mine = new CompletableFuture<V>();
            var existing = cache.putIfAbsent(key, mine);
            if (existing != null) return existing.join();
            try {
                V v = loader.apply(key);                  // outside any bucket lock
                mine.complete(v);
                return v;
            } catch (Throwable t) {
                cache.remove(key, mine);                  // the next caller may retry
                mine.completeExceptionally(t);
                throw t;
            }
        }
        public static void main(String[] args) {
            var calls = new AtomicInteger();
            var memo = new Memoizer<Integer, Integer>(k -> { calls.incrementAndGet(); sleep(); return k * k; });
            try (var pool = Executors.newVirtualThreadPerTaskExecutor()) {
                for (int i = 0; i < 100; i++) pool.submit(() -> memo.get(7));
            }
            System.out.println(memo.get(7) + " computed " + calls.get() + " time");
        }
        static void sleep() { try { Thread.sleep(50); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }
    }
    ```

    ```text title="Output"
    49 computed 1 time
    ```

    **Review points.** This is the solution to a cache stampede within one JVM. Add size limit and expiry for real use.

## 5. Conceptual questions

Answer in writing, three sentences each:

1. Why can `HashMap.get` not tell "absent" from "null", and what follows for concurrent maps?
2. Why does G1 need remembered sets while Serial manages with a card table?
3. Why is a class with only `final` fields safe under racy publication?
4. Why does increasing a thread pool sometimes reduce throughput?
5. Why must `wait` release the monitor?

## Summary

These components combine most of the course: invariants, locks, conditions, happens-before and API design. If you can write them without help and defend them, you are above the usual bar.
