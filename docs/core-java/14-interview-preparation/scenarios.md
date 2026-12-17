---
level: Staff
priority: critical
objectives:
  - Work through production scenarios in a structured way
  - Say what you would measure before what you would change
related: [core-java/11-jvm/troubleshooting.md, core-java/12-garbage-collection/troubleshooting.md, core-java/16-exercises/debugging.md]
refs: [troubleshoot, jcmd, jep491]
---
# Scenario questions

## A framework for "what would you do if..."

1. **Clarify**: since when, how many users, what changed?
2. **Mitigate** first if users suffer: rollback, scale, isolate one instance for analysis.
3. **Classify**: CPU, memory, lock, pool, downstream, network.
4. **Evidence**: name the tool and what result would confirm or refute the hypothesis.
5. **Fix and prevent**: code, limit, alert, test.

Interviewers notice candidates who jump to 5.

## Scenarios

??? question "p99 latency rises from 100 ms to 3 s every few minutes. CPU moderate."
    **Hypotheses**: GC pauses, a periodic job, pool exhaustion, a slow dependency with retries.

    **Evidence**: compare timestamps with the GC log. If there is a match, look at the cause (humongous, mixed, full). If not: thread dumps during a spike, pool metrics, traces of slow requests.

    **Typical result**: every five minutes a cache reload replaces 500 MB. Old and new coexist, get promoted, and mixed collections follow. Fix: incremental refresh, or off-heap or external cache.

    **Follow-up: GC shows 80 ms pauses, but users see 3 s.** Then GC is not the main cause. Perhaps the pause triggers client time-outs with retries, or a queue behind a saturated pool amplifies it. Check coordinated omission in the measurement.

??? question "After a deployment, the service runs out of memory every six hours."
    Roll back, keep one instance with the new version. Histograms an hour apart show the growing class. Then one heap dump, dominator tree, path to root. Check the diff for new statics, caches, listeners, `ThreadLocal`s and metric tags. Prevention: soak test, and an alert on heap after GC.

??? question "An inventory counter is sometimes wrong. The code uses a volatile int."
    `stock--` is not atomic, and `if (stock > 0) stock--` is also check-then-act. In one JVM: `AtomicInteger.updateAndGet` with a condition, or a lock. With several instances none of this suffices. The invariant belongs in the database: `UPDATE stock SET qty = qty - 1 WHERE id = ? AND qty > 0` and check the row count.

    The second part is the point. Seniors ask how many instances there are.

??? question "A thread pool with 10 threads stops processing. No errors, CPU zero."
    Pool deadlock: tasks submit subtasks to the same pool and wait for them. Ten parents occupy all threads, the children remain in the queue. A thread dump shows ten threads in `FutureTask.get`. Deadlock detection stays silent, since no lock is involved. Fix: separate pools, compose without blocking, or virtual threads. Another cause: calls without a timeout to a dead peer.

??? question "Two services deadlock in the database but not in Java."
    Transactions lock the same rows in different orders. The database kills one. Fix: consistent lock order (sort by primary key), shorter transactions, and retry on the deadlock error, since the victim may be safely repeated. In Java, the same rule applies to nested monitors.

??? question "SimpleDateFormat is static and dates are occasionally wrong."
    It keeps mutable state during parsing. Concurrent use mixes it up, mostly without exception. Replace with `DateTimeFormatter`, which is immutable. Then clean the corrupted data and search for other shared mutable helpers (`MessageDigest`, `Cipher`, `Matcher`).

??? question "After moving to ARM instances, one request in a million fails with impossible state."
    ARM reorders more, so a latent data race became visible. Look for unsafe publication: plain fields assigned after construction, hand-written double-checked locking, "immutable" maps published without volatile. Fix the happens-before chain. Do not go back to x86, because the JIT may expose the same bug there.

??? question "Startup takes 90 seconds in Kubernetes and pods are killed."
    Use a startup probe so that liveness does not kill the pod. Then reduce time: check CPU limits at start, class loading (AOT cache or CDS), classpath scanning, eager connections, migrations at start. Measure with startup events or JFR rather than guessing.

??? question "How would you migrate 60 services from Java 11 to 25?"
    Inventory with `jdeps` and `jdeprscan`, central version management for agents and bytecode libraries, two pilot services of different type, run on 25 with old bytecode first, compare GC and latency under production load, then waves with automated pull requests. Define how exceptions are handled, with an end date. Measure success by memory and latency, not only by version number.

## Summary

Clarify, mitigate, classify, prove, prevent. Say the instance count aloud. Name the tool *and* the expected finding.
