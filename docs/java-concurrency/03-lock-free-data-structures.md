---
level: Staff
priority: critical
summary: Lock-free programming in Java, progress guarantees from blocking to wait-free, the Treiber stack, the Michael-Scott queue and helping, the ABA problem and stamped references, contention and backoff, and when not to write lock-free code, with a runnable stack, queue and ABA demonstration.
objectives:
  - Explain lock-free and wait-free progress and why they matter
  - Implement a Treiber stack and read the Michael-Scott queue algorithm
  - Recognise the ABA problem and how Java code avoids or triggers it
related: [core-java/17-concurrency/atomics-and-cas.md, core-java/13-java-memory-model/barriers.md, java-concurrency/01-concurrent-collections-internals.md]
refs: [ms-queue, api-concurrent, jcstress]
---
# Lock-free data structures

## Progress guarantees

| Guarantee | Meaning | Example |
|---|---|---|
| Blocking | a thread holding a lock can stop everyone (if it is descheduled, paused by GC, or dies) | `synchronized`, `ReentrantLock` |
| Obstruction-free | a thread running alone finishes in finite steps | some transactional memory designs |
| **Lock-free** | **some** thread always makes progress; individual threads may retry | CAS loops: Treiber stack, `ConcurrentLinkedQueue` |
| **Wait-free** | **every** thread finishes in a bounded number of steps | `AtomicInteger.getAndAdd` on hardware with fetch-and-add |

Lock-free does not mean faster. It means no thread can block others by being slow, which matters for latency tails, interrupt handlers and real-time paths. Under heavy contention, CAS retries can cost more than a well-implemented lock.

## The Treiber stack

The simplest lock-free structure: the stack is a single `AtomicReference` to the top node.

- **push**: create a node pointing at the current top; CAS the top from old to the new node; retry if another thread changed it.
- **pop**: read the top; CAS the top from it to its `next`; retry on failure.

## The Michael-Scott queue

A lock-free FIFO queue (1996), and the algorithm behind `ConcurrentLinkedQueue`. It keeps `head` and `tail` references and a dummy node:

1. **enqueue**: read `tail` and `tail.next`. If `next` is not null, the tail is **lagging**: CAS `tail` forward (help the other thread) and retry. Otherwise CAS `tail.next` from null to the new node, then try to swing `tail` to it (if that CAS fails, someone else already helped).
2. **dequeue**: read `head`, `tail` and `head.next`. If the queue is empty, return null. If `head == tail` but `next` exists, help move the tail. Otherwise CAS `head` to `next` and return `next`'s value.

**Helping** is the key idea: a thread that finds an operation half-finished completes it instead of waiting, so no thread can block the others.

```java title="LockFreeDemo.java"
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public class LockFreeDemo {
    static final class TreiberStack<T> {
        private record Node<T>(T value, Node<T> next) {}
        private final AtomicReference<Node<T>> top = new AtomicReference<>();
        void push(T v) { Node<T> old; do { old = top.get(); } while (!top.compareAndSet(old, new Node<>(v, old))); }
        T pop() {
            Node<T> old;
            do { old = top.get(); if (old == null) return null; } while (!top.compareAndSet(old, old.next()));
            return old.value();
        }
    }

    static final class MSQueue<T> {
        private static final class Node<T> { final T value; final AtomicReference<Node<T>> next = new AtomicReference<>(); Node(T v) { value = v; } }
        private final AtomicReference<Node<T>> head, tail;
        MSQueue() { Node<T> dummy = new Node<>(null); head = new AtomicReference<>(dummy); tail = new AtomicReference<>(dummy); }
        void enqueue(T v) {
            Node<T> node = new Node<>(v);
            while (true) {
                Node<T> last = tail.get(), next = last.next.get();
                if (last != tail.get()) continue;
                if (next != null) { tail.compareAndSet(last, next); continue; }          // tail lagging: help
                if (last.next.compareAndSet(null, node)) { tail.compareAndSet(last, node); return; }
            }
        }
        T dequeue() {
            while (true) {
                Node<T> first = head.get(), last = tail.get(), next = first.next.get();
                if (first != head.get()) continue;
                if (next == null) return null;                                          // empty
                if (first == last) { tail.compareAndSet(last, next); continue; }         // help
                if (head.compareAndSet(first, next)) return next.value;
            }
        }
    }

    /** 4 producers add 25,000 distinct numbers each while 4 consumers remove until all 100,000 are taken. */
    static String stress(java.util.function.Consumer<Integer> add, java.util.function.Supplier<Integer> remove) throws Exception {
        int producers = 4, perProducer = 25_000, total = producers * perProducer;
        Set<Integer> taken = ConcurrentHashMap.newKeySet();
        AtomicInteger removed = new AtomicInteger(), duplicates = new AtomicInteger();
        try (ExecutorService pool = Executors.newFixedThreadPool(8)) {
            for (int p = 0; p < producers; p++) {
                int base = p * perProducer;
                pool.submit(() -> { for (int i = 0; i < perProducer; i++) add.accept(base + i); });
            }
            for (int c = 0; c < 4; c++)
                pool.submit(() -> {
                    while (removed.get() < total) {
                        Integer v = remove.get();
                        if (v == null) { Thread.onSpinWait(); continue; }
                        if (!taken.add(v)) duplicates.incrementAndGet();
                        removed.incrementAndGet();
                    }
                });
        }
        return "removed " + removed.get() + ", distinct " + taken.size() + ", duplicates " + duplicates.get();
    }

    static final class Node { final String name; Node next; Node(String name, Node next) { this.name = name; this.next = next; } }

    public static void main(String[] args) throws Exception {
        TreiberStack<Integer> stack = new TreiberStack<>();
        MSQueue<Integer> queue = new MSQueue<>();
        System.out.println("Treiber stack:        " + stress(stack::push, stack::pop));
        System.out.println("Michael-Scott queue:  " + stress(queue::enqueue, queue::dequeue));

        // Single-threaded FIFO check
        MSQueue<String> q = new MSQueue<>();
        for (String s : List.of("a", "b", "c")) q.enqueue(s);
        System.out.println("queue order:          " + q.dequeue() + q.dequeue() + q.dequeue() + ", then empty: " + (q.dequeue() == null));

        // ABA with a reused node: thread 1 reads top=A (next=B) and is paused.
        // Meanwhile thread 2 pops A, pops B, then pushes the SAME node A back (as an object pool would): A.next = C.
        Node c = new Node("C", null), b = new Node("B", c), a = new Node("A", b);
        AtomicReference<Node> top = new AtomicReference<>(a);
        Node seen = top.get(), seenNext = seen.next;                          // thread 1: top A, next B
        top.set(b); top.set(c);                                               // thread 2: pop A, pop B
        a.next = c; top.set(a);                                               // thread 2: push reused A
        boolean plain = top.compareAndSet(seen, seenNext);                    // thread 1 resumes: CAS A -> B
        System.out.println("\nABA with AtomicReference: CAS succeeded = " + plain + ", top is now " + top.get().name + " (B was already removed!)");

        // Same scenario with a version stamp
        AtomicStampedReference<Node> stamped = new AtomicStampedReference<>(a, 0);
        int[] stampHolder = new int[1];
        Node seen2 = stamped.get(stampHolder); int stamp = stampHolder[0];    // thread 1 reads A with stamp 0
        stamped.set(b, 1); stamped.set(c, 2); stamped.set(a, 3);              // thread 2: three changes, three stamps
        boolean withStamp = stamped.compareAndSet(seen2, b, stamp, stamp + 1);
        System.out.println("ABA with AtomicStampedReference: CAS succeeded = " + withStamp + " (stamp is " + stamped.getStamp() + ", expected 0)");
    }
}
```

```text title="Output"
Treiber stack:        removed 100000, distinct 100000, duplicates 0
Michael-Scott queue:  removed 100000, distinct 100000, duplicates 0
queue order:          abc, then empty: true

ABA with AtomicReference: CAS succeeded = true, top is now B (B was already removed!)
ABA with AtomicStampedReference: CAS succeeded = false (stamp is 3, expected 0)
```

## The ABA problem in Java

A CAS checks that a reference is **the same object**, not that nothing happened in between. If the top changes from A to B and back to the **same** A, a stale CAS succeeds and can link in nodes that were removed. In C and C++ this usually happens when memory is freed and reused. In Java, the garbage collector cannot reuse a node while a thread still references it, so **fresh nodes per operation** (as in the Treiber stack above) avoid ABA. It reappears when code **reuses** nodes (object pools), uses values rather than identity, or compares indexes into arrays.

Fixes: allocate new nodes; add a version (`AtomicStampedReference`, or pack a counter into a `long`); or use `AtomicMarkableReference` for logical deletion marks.

## Contention, backoff and VarHandles

- Under heavy contention, many CAS attempts fail and retry, burning CPU and cache-line transfers. Spread updates (`LongAdder`, striping), add **backoff** (`Thread.onSpinWait()`, then exponential pauses), or fall back to a lock.
- `VarHandle` gives CAS and memory-ordering modes (plain, opaque, acquire/release, volatile) on ordinary fields and array elements, avoiding one `AtomicReference` object per field. The JDK's own classes use it. See [barriers](../core-java/13-java-memory-model/barriers.md).

## When not to write lock-free code

Almost always use the JDK's structures (`ConcurrentLinkedQueue`, `ConcurrentHashMap`, `ConcurrentSkipListMap`, `LongAdder`) or a proven library (JCTools for specialised queues). Custom lock-free code needs a proof of correctness, jcstress tests (see [testing](07-testing-concurrent-code.md)) and careful review; a lock is often simpler and fast enough.

## Engineering scenario

A trading gateway's order queue used a pool of reusable node objects to avoid allocation in a custom lock-free queue. Under load, rare orders appeared twice and others vanished. The cause was ABA: a consumer's stale CAS succeeded after a node had been dequeued, returned to the pool and enqueued again. The team replaced the queue with JCTools' bounded MPSC array queue, designed for that producer-consumer shape, and removed the node pool; allocation of short-lived nodes turned out to be cheap with a modern GC.

## Common mistakes

- Assuming lock-free is automatically faster.
- Reusing nodes or comparing values in CAS loops (ABA).
- Testing lock-free code with a few unit tests instead of stress tests and jcstress.
- CAS loops without backoff under heavy contention.
- Writing your own when the JDK already has the structure.

## Interview questions

??? question "What is the difference between lock-free and wait-free?"
    Lock-free guarantees that some thread makes progress in a finite number of steps; individual threads may starve while retrying. Wait-free guarantees every thread completes in a bounded number of steps.

??? question "Implement a lock-free stack."
    Keep the top in an `AtomicReference`. Push: create a node pointing to the read top and CAS top to it, retrying on failure. Pop: read top, return null if empty, CAS top to `top.next`, retrying on failure.

??? question "What is the ABA problem and does it happen in Java?"
    A CAS succeeds because a value went from A to B and back to A, although the structure changed. Garbage collection prevents it for freshly allocated nodes, but it appears with node reuse, value comparisons or array indexes. Fix with versioned references such as `AtomicStampedReference`.

??? question "What is helping in the Michael-Scott queue?"
    A thread that finds the tail lagging behind the last node advances it with a CAS before continuing, completing another thread's half-done enqueue instead of waiting for it.

## Exercises

1. Add an exponential backoff to the Treiber stack's retry loop and explain how you would measure whether it helps.
2. Which line in `MSQueue.enqueue` is the linearisation point (where the enqueue takes effect)?

## Summary

Lock-free structures guarantee system-wide progress with CAS loops: the Treiber stack CASes a single top, and the Michael-Scott queue CASes `next` and `tail` with helping. ABA makes stale CASes succeed; fresh nodes and garbage collection prevent it in Java, versioned references fix it when nodes are reused. Prefer the JDK's and proven libraries' structures, and test any custom one with stress tests and jcstress.
