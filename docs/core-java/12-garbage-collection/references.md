---
level: Senior
objectives:
  - Order the reference strengths and say when each is cleared
  - Use WeakHashMap, SoftReference and Cleaner correctly
  - Explain why finalization failed
prereqs: [core-java/12-garbage-collection/index.md]
related: [core-java/12-garbage-collection/troubleshooting.md, core-java/13-java-memory-model/safe-publication.md]
refs: [api-refpkg, api-cleaner, jep421, gc-ref]
---
# Reference types and cleanup

## Why more than one kind

A strong reference says "I need this". Sometimes you want to say "keep it if memory allows", "I only want to know about it while others use it", or "tell me when it is gone". Java 1.2 added objects for these.

```mermaid
stateDiagram-v2
    Strong: Strongly reachable
    Soft: Softly reachable
    Weak: Weakly reachable
    Phantom: Phantom reachable
    [*] --> Strong
    Strong --> Soft: only soft refs left
    Strong --> Weak: only weak refs left
    Soft --> Weak: cleared under memory pressure
    Weak --> Phantom: cleared at next GC that covers it
    Phantom --> [*]: cleaned, memory reclaimed
```

| Kind | Cleared | `get()` | Typical use |
|---|---|---|---|
| Strong | never while reachable | direct | everything |
| `SoftReference` | before an `OutOfMemoryError`, by an LRU-like policy | object or null | memory-sensitive cache, rarely a good idea |
| `WeakReference` | when a GC finds no stronger reference | object or null | canonical maps, listeners, metadata |
| `PhantomReference` | enqueued after the object is no longer reachable in any other way | **always null** | releasing native resources |

```java title="Weak.java"
import java.lang.ref.*;
import java.util.*;

public class Weak {
    public static void main(String[] args) throws Exception {
        var queue = new ReferenceQueue<Object>();
        Object key = new Object();
        var weak = new WeakReference<>(key, queue);
        var map = new WeakHashMap<Object, String>();
        map.put(key, "meta");
        System.gc();
        System.out.println((weak.get() != null) + " " + map.size());
        Reference.reachabilityFence(key);

        key = null;
        for (int i = 0; i < 50 && weak.get() != null; i++) { System.gc(); Thread.sleep(10); }
        System.out.println((weak.get() == null) + " enqueued " + (queue.remove(1000) == weak));
        System.out.println(map.size());
    }
}
```

```text title="Output"
true 1
true enqueued true
0
```

## Why soft references disappoint

HotSpot keeps a softly reachable object for about one second per free megabyte since last use (`SoftRefLRUPolicyMSPerMB=1000`). With a large, mostly free heap, soft references effectively never clear, so they fill the old generation, and then all clear at once under pressure, just when the system can least afford cache misses. Prefer a cache with explicit size and TTL, such as Caffeine.

## WeakHashMap: the value trap

Only **keys** are weak. If a value refers strongly to its own key, the entry never goes away. Comparison uses `equals`, so interned strings or small `Integer` keys, which are referenced elsewhere, make the weak behaviour meaningless.

`ThreadLocalMap` uses the same design. The `ThreadLocal` key is weak, the **value is strong**. After the `ThreadLocal` object dies, the value stays until the thread dies or the map happens to purge stale slots. Always call `remove()` in `finally` on pooled threads.

## Why finalization failed

- No guarantee if or when it runs.
- An object with a finalizer survives at least one more GC cycle, because it must be kept for the finalizer.
- The finalizer may *resurrect* the object.
- One slow finalizer blocks the single finalizer thread, and the queue grows until memory is exhausted.
- Finalizer attacks: a subclass gets hold of an object whose constructor threw.

Finalization is deprecated for removal (JEP 421). The replacement is **try-with-resources** as the primary mechanism and `Cleaner` as a safety net:

```java title="NativeBuffer.java"
import java.lang.ref.Cleaner;

public class NativeBuffer implements AutoCloseable {
    private static final Cleaner CLEANER = Cleaner.create();

    private static final class State implements Runnable {       // must not refer to NativeBuffer
        private final long address;
        State(long address) { this.address = address; }
        @Override public void run() { System.out.println("freed " + address); }
    }
    private final Cleaner.Cleanable cleanable;

    NativeBuffer(long address) { this.cleanable = CLEANER.register(this, new State(address)); }
    @Override public void close() { cleanable.clean(); }        // runs at most once

    public static void main(String[] args) {
        try (var b = new NativeBuffer(4096)) { System.out.println("in use"); }
    }
}
```

```text title="Output"
in use
freed 4096
```

If `State` were a lambda or inner class capturing `this`, the buffer would stay strongly reachable from the cleaner for ever.

## Engineering scenario: direct buffers

Direct `ByteBuffer`s hold native memory that is freed when the small Java object is collected. With a large, quiet heap, GC runs rarely, so native memory keeps growing although the buffers are dead, and the container is killed. Allocate few, pool them, cap with `-XX:MaxDirectMemorySize`, or use an `Arena` from the FFM API with an explicit lifetime.

## Interview questions

??? question "Weak or soft references for a cache?"
    Weak ones vanish at the next young GC if nobody else holds the value, so they make no useful cache. Soft ones live too long and then vanish together. Use a bounded cache with a proper eviction policy.

??? question "Why does PhantomReference.get() always return null?"
    It guarantees that cleanup cannot resurrect the object. You keep the information needed for cleanup in the reference subclass or in separate state.

??? question "Can an object be collected while one of its methods is running?"
    Yes. If `this` is not used any more, compiled code treats it as dead. A cleaner may then free native memory that the method is still using. `Reference.reachabilityFence(this)` at the end prevents it.

## Exercises

1. Cause a leak with `WeakHashMap` by letting the value refer to the key. Then fix it.
2. Use `ReferenceQueue` to build a small map that reports evictions.

## Summary

Weak for metadata, phantom or `Cleaner` for native resources, soft almost never. Explicit `close()` first, and never finalizers.
