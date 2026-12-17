---
level: Senior
priority: critical
objectives:
  - Recognise deadlock, livelock, starvation and check-then-act races
  - Detect a deadlock from a thread dump or programmatically
  - Prevent deadlock with lock ordering, timeouts and less shared state
related: [core-java/11-jvm/troubleshooting.md, core-java/17-concurrency/locks-and-synchronizers.md, core-java/13-java-memory-model/index.md]
refs: [api-threadmx, jcmd, troubleshoot, jcstress]
---
# Concurrency bugs

## Deadlock

Four conditions must all hold (Coffman): mutual exclusion, **hold and wait**, no preemption, and a **circular wait**. The classic case: thread 1 locks A then B, thread 2 locks B then A.

```mermaid
flowchart LR
    T1["thread transfer-1"] -->|"holds"| A["lock account A"]
    T1 -.->|"waits for"| B["lock account B"]
    T2["thread transfer-2"] -->|"holds"| B
    T2 -.->|"waits for"| A
```

The JVM can find monitor and `ReentrantLock` deadlocks itself; `jstack` or `jcmd <pid> Thread.print` prints "Found one Java-level deadlock". This program creates one and detects it with `ThreadMXBean`:

```java title="DeadlockDetect.java"
import java.lang.management.*;
import java.util.*;
import java.util.concurrent.CountDownLatch;

public class DeadlockDetect {
    record Account(String id) {}

    public static void main(String[] args) throws Exception {
        Account a = new Account("A"), b = new Account("B");
        CountDownLatch bothHoldFirstLock = new CountDownLatch(2);

        Thread t1 = transfer("transfer-1", a, b, bothHoldFirstLock);
        Thread t2 = transfer("transfer-2", b, a, bothHoldFirstLock);
        t1.start(); t2.start();

        ThreadMXBean mx = ManagementFactory.getThreadMXBean();
        long[] ids;
        while ((ids = mx.findDeadlockedThreads()) == null) Thread.sleep(10);

        List<String> report = new ArrayList<>();
        for (ThreadInfo info : mx.getThreadInfo(ids))
            report.add(info.getThreadName() + " is BLOCKED on " + info.getLockName().replaceAll("@.*", "")
                    + " owned by " + info.getLockOwnerName());
        Collections.sort(report);
        System.out.println("deadlocked threads: " + ids.length);
        report.forEach(System.out::println);
    }

    static Thread transfer(String name, Account from, Account to, CountDownLatch latch) {
        Thread t = new Thread(() -> {
            synchronized (from) {
                latch.countDown();
                try { latch.await(); } catch (InterruptedException e) { return; }
                synchronized (to) { System.out.println("never printed"); }
            }
        }, name);
        t.setDaemon(true);   // lets the JVM exit although they are stuck forever
        return t;
    }
}
```

```text title="Output"
deadlocked threads: 2
transfer-1 is BLOCKED on DeadlockDetect$Account owned by transfer-2
transfer-2 is BLOCKED on DeadlockDetect$Account owned by transfer-1
```

### Preventing deadlock

- **Global lock ordering**: always lock accounts in id order, whatever the transfer direction. This breaks circular wait.
- **`tryLock` with timeout**: back off and retry (add random jitter to avoid livelock).
- **Hold one lock at a time**; never call unknown code (callbacks, listeners) while holding a lock.
- **Less shared mutable state**: confinement, immutability, message passing (an actor or a single-writer queue).

```java
void transfer(Account x, Account y, long amount) {
    Account first = x.id().compareTo(y.id()) < 0 ? x : y;
    Account second = first == x ? y : x;
    synchronized (first) { synchronized (second) { /* move money */ } }
}
```

Deadlocks also happen without locks in your code: a task in a bounded pool waiting for another task submitted **to the same pool** (thread-starvation deadlock), or two services calling each other synchronously with exhausted pools.

## Livelock and starvation

- **Livelock**: threads keep reacting to each other and make no progress, like two people stepping aside in a corridor in the same direction. Common with naive retry-on-conflict; fix with randomised backoff.
- **Starvation**: a thread never gets the resource: low priority, unfair locks under constant contention, writers starved by readers, or long tasks hogging a shared pool.

## Check-then-act and compound actions

Thread-safe classes do not make **sequences** of calls atomic:

```java
// Broken even with ConcurrentHashMap: two threads can both see null and both put
if (!map.containsKey(key)) map.put(key, create(key));

// Correct: one atomic operation
map.computeIfAbsent(key, k -> create(k));
```

The same applies to lazy initialisation (use a holder class or `volatile` with double-checked locking), `if (list.size() > 0) list.get(0)` on a synchronized list, and "check balance, then withdraw".

## Other common bugs

| Bug | Symptom | Fix |
|---|---|---|
| Non-volatile stop flag | loop never ends on another thread | `volatile` or `AtomicBoolean`, see [JMM](../13-java-memory-model/index.md) |
| Unsafe publication | other threads see partly constructed objects | final fields, volatile, or publish through a concurrent collection |
| `SimpleDateFormat` or `HashMap` shared between threads | garbage results, infinite loops, lost entries | immutable `DateTimeFormatter`, `ConcurrentHashMap` |
| Swallowed `InterruptedException` | threads that cannot be stopped | restore the flag or rethrow |
| `ThreadLocal` in pools | data leaking between requests, memory leaks | `remove()` in `finally`; scoped values |

## Diagnosing

1. Take **three thread dumps** a few seconds apart (`jcmd <pid> Thread.print`, or `jcmd <pid> Thread.dump_to_file -format=json` for virtual threads).
2. Look for "Found one Java-level deadlock", many threads `BLOCKED` on the same lock (contention), or threads stuck `WAITING` in the same pool (starvation).
3. Java Flight Recorder's lock and thread-park events show where time goes.
4. Test with **jcstress**, which runs racing actions millions of times and reports surprising outcomes; ordinary unit tests rarely expose races.

## Interview questions

??? question "How do you prevent deadlock in a money transfer?"
    Lock both accounts in a global order (by id), so no circular wait can form; or use `tryLock` with a timeout and randomised retry; or avoid locks by handling all updates for an account on one thread or in a database transaction with row locks taken in a consistent order. **Follow-up:** "How would you detect it in production?" Thread dumps show "Found one Java-level deadlock"; `ThreadMXBean.findDeadlockedThreads` can feed a health check.

??? question "Is ConcurrentHashMap enough to make my cache thread-safe?"
    Each method is atomic, but a get-then-put sequence is not. Use `computeIfAbsent`, `merge` or `compute` for compound updates, and keep the function short because it runs while holding a bin lock.

??? question "Difference between deadlock and livelock?"
    In a deadlock threads are blocked waiting forever; in a livelock they are running, changing state in response to each other, but no one progresses.

## Exercises

1. Fix `DeadlockDetect` with lock ordering and confirm `findDeadlockedThreads` returns null.
2. Create a thread-starvation deadlock with a fixed pool of 2 and nested `submit(...).get()` calls; then fix it.

## Summary

Deadlock needs a circular wait; break it with lock ordering, timeouts or fewer locks. Livelock and starvation are progress failures without blocking. Compound actions on thread-safe objects still race; use atomic methods. Diagnose with repeated thread dumps, JFR and `ThreadMXBean`, and test with jcstress.
