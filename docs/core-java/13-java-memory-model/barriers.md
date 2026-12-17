---
level: Staff
priority: critical
objectives:
  - Relate JMM rules to memory barriers on x86 and ARM
  - Use VarHandle access modes and say what each guarantees
  - Explain false sharing and contention on shared counters
  - Analyse a lock-free structure
prereqs: [core-java/13-java-memory-model/happens-before.md]
related: [core-java/13-java-memory-model/safe-publication.md, core-java/12-garbage-collection/low-latency.md]
refs: [cookbook, opaque, api-varhandle, jcstress, jls17]
---
# Barriers, access modes and lock-free code

## Why go below happens-before

You should *reason* with happens-before. The level below helps you understand cost, read low-level library code, and answer the follow-up "but how does the hardware do it?".

## Barriers

A memory barrier forbids certain reorderings. There are four classical kinds, named after what comes before and after:

| Barrier | Keeps in order |
|---|---|
| LoadLoad | earlier loads before later loads |
| LoadStore | earlier loads before later stores |
| StoreStore | earlier stores before later stores |
| **StoreLoad** | earlier stores before later loads; the expensive one |

Conceptually, a volatile write is `StoreStore + LoadStore; store; StoreLoad`, and a volatile read is `load; LoadLoad + LoadStore`.

| Architecture | Can reorder by itself | Volatile read | Volatile write |
|---|---|---|---|
| x86-64 (TSO) | only store followed by load | ordinary load | store plus a locked instruction |
| AArch64 | most combinations | load-acquire `ldar` | store-release `stlr` |

Consequences:

- A volatile **read** on x86 costs about as much as a normal one. It still prevents compiler optimizations.
- Code with missing synchronization often works on x86 and fails on ARM.
- "Works on my machine" carries no weight here. Note that the *compiler* can reorder on every architecture.

## Barriers are an implementation, not the model

The JMM does not mention barriers. Explaining correctness as "the barrier flushes the cache" leads to wrong conclusions, for example that a barrier in *one* thread is enough. **Both** sides must participate: release on the writer's side, acquire on the reader's.

## VarHandle access modes

Since Java 9, you can choose weaker and cheaper guarantees:

| Mode | Guarantees | Use |
|---|---|---|
| plain | atomic for references and 32-bit | thread-confined or otherwise protected data |
| opaque | coherent per variable, eventually visible, no order with other variables | progress counters, stop flags |
| release / acquire | release write HB the acquire read that sees it | handing over data, single-producer queues |
| volatile | acquire/release plus one total order | default choice for shared variables |

```java title="Publisher.java"
import java.lang.invoke.*;

public class Publisher {
    private int data;
    private boolean ready;
    private static final VarHandle READY;
    static {
        try { READY = MethodHandles.lookup().findVarHandle(Publisher.class, "ready", boolean.class); }
        catch (ReflectiveOperationException e) { throw new ExceptionInInitializerError(e); }
    }
    void publish(int v) { data = v; READY.setRelease(this, true); }
    Integer tryRead() { return (boolean) READY.getAcquire(this) ? data : null; }

    public static void main(String[] args) throws Exception {
        var p = new Publisher();
        Thread t = new Thread(() -> p.publish(9));
        t.start();
        Integer v;
        while ((v = p.tryRead()) == null) Thread.onSpinWait();
        System.out.println(v);
    }
}
```

```text title="Output"
9
```

**Where acquire/release is not enough:** the store-buffering example from [the first lesson](index.md#surprise-2-reordering-you-can-count). There, each thread writes one variable and reads the other. Release does not order a write with a *later read* of a different variable. Only volatile's total order excludes 0/0. Algorithms such as Dekker's and Peterson's depend on this.

Use weaker modes only with a profile that shows the need and jcstress tests that support correctness.

## Compare-and-set and lock-free structures

```java title="TreiberStack.java"
import java.util.concurrent.atomic.AtomicReference;

public class TreiberStack<E> {
    private record Node<E>(E item, Node<E> next) {}
    private final AtomicReference<Node<E>> top = new AtomicReference<>();

    public void push(E item) {
        Node<E> old, fresh;
        do { old = top.get(); fresh = new Node<>(item, old); }
        while (!top.compareAndSet(old, fresh));
    }
    public E pop() {
        Node<E> old;
        do { old = top.get(); if (old == null) return null; }
        while (!top.compareAndSet(old, old.next()));
        return old.item();
    }
    public static void main(String[] args) throws Exception {
        var s = new TreiberStack<Integer>();
        Thread[] ts = new Thread[4];
        for (int t = 0; t < 4; t++) { ts[t] = new Thread(() -> { for (int i = 0; i < 10_000; i++) s.push(i); }); ts[t].start(); }
        for (Thread t : ts) t.join();
        int n = 0; while (s.pop() != null) n++;
        System.out.println(n);
    }
}
```

```text title="Output"
40000
```

- **Lock-free** means that some thread always makes progress. It does not mean faster. Under strong contention, most CAS attempts fail and burn CPU.
- **ABA problem**: the value changes from A to B and back to A, and the CAS does not notice. With freshly allocated nodes and garbage collection, a node cannot be reused while someone holds a reference, so this stack is safe. With *recycled* nodes it would not be; use `AtomicStampedReference`.

## False sharing

Caches work with lines, usually 64 bytes (128 on Apple Silicon). If two threads write *different* variables in the same line, the line travels back and forth between cores, although logically nothing is shared.

```mermaid
flowchart LR
    subgraph Line["one cache line"]
        A["counterA, written by core 1"]
        B["counterB, written by core 2"]
    end
    C1["core 1"] -->|"invalidates the line"| Line
    C2["core 2"] -->|"invalidates the line"| Line
```

`LongAdder` addresses contention *and* false sharing: it spreads increments over several padded cells and sums them on reading. It beats `AtomicLong` by a wide margin with many writers, but `sum()` is not a snapshot, so it cannot serve for sequence numbers or limits.

## Interview questions

??? question "What does a volatile write compile to on x86 and why not for reads?"
    A store followed by a locked instruction, which acts as a full barrier. x86 already keeps the other orders, so only StoreLoad must be enforced. Putting the cost on writes is reasonable, since reads are much more frequent.

??? question "When would you choose LongAdder over AtomicLong?"
    For counters written by many threads and read rarely, such as metrics. Not if you need the value of each increment, such as IDs or rate-limit decisions.

??? question "Is compareAndSet with retry always better than a lock?"
    No. It suits short updates of one variable with moderate contention. For longer sections or several variables, a lock is simpler and can be faster, because waiting threads sleep and do not repeat work.

??? question "How do you test concurrent code?"
    First by argument, with happens-before. Then with jcstress, which runs small tests billions of times and lists observed outcomes, on ARM as well as x86. Ordinary unit tests with threads prove very little. Reducing shared mutable state helps more than any test.

## Exercises

1. Write a single-producer, single-consumer ring buffer with acquire/release. State the HB edge for each element.
2. Show false sharing with JMH: two counters in one object, then with `@Contended` or manual padding.

## Summary

Barriers implement the JMM; StoreLoad is the costly one. Weaker access modes exist for experts. CAS suits small hot updates. Watch for ABA with recycled nodes and for false sharing with hot neighbours.
