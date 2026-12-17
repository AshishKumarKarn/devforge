---
level: Staff
priority: critical
objectives:
  - Choose the right diagnostic tool for a symptom
  - Read thread dumps for deadlock, starvation and pool exhaustion
  - Keep a flag baseline that makes the next incident diagnosable
prereqs: [core-java/11-jvm/memory.md, core-java/11-jvm/execution-engine.md]
related: [core-java/12-garbage-collection/troubleshooting.md, core-java/14-interview-preparation/scenarios.md, hld/12-observability/index.md]
refs: [troubleshoot, jcmd, java-cmd, mat]
---
# JVM configuration and troubleshooting

## Why method beats memory

Under pressure people guess, restart and lose the evidence. A method works every time: **classify the symptom, capture evidence cheaply, form one hypothesis, test it.**

```mermaid
flowchart TD
    S{"Symptom"} --> C["CPU high"]
    S --> L["Slow, CPU low"]
    S --> M["Memory grows"]
    S --> X["Process disappears"]
    C --> C1{"GC threads or app threads?"}
    C1 -- GC --> GC["GC log: heap too small or a leak"]
    C1 -- App --> JFR["JFR or async-profiler flame graph"]
    L --> TD["3 thread dumps, 10 s apart"]
    TD --> TD1["BLOCKED: lock. WAITING: pool or remote call"]
    M --> M1{"Heap after full GC grows?"}
    M1 -- yes --> HD["heap dump, dominator tree"]
    M1 -- no --> NMT["native memory tracking"]
    X --> X1["hs_err file, dmesg for OOM killer, exit code 137"]
```

## Toolbox

| Tool | Answers | Overhead |
|---|---|---|
| `jcmd <pid> help` | lists everything the running JVM can tell you | none |
| `jcmd <pid> Thread.print` | what threads are doing now | short safepoint |
| `jcmd <pid> Thread.dump_to_file -format=json f` | including virtual threads | small |
| `jcmd <pid> GC.class_histogram` | which classes fill the heap | **full GC pause** |
| `jcmd <pid> GC.heap_dump f.hprof` | who retains the memory | long pause, large file |
| `jcmd <pid> VM.native_memory` | memory outside the heap | 5 to 10% if enabled |
| JFR: `jcmd <pid> JFR.start` | CPU, allocation, locks, I/O, GC over time | around 1% with default settings |
| `-Xlog:gc*` | GC behaviour | negligible |

Prefer JFR in production: run a continuous recording and dump the last minutes *after* something happened.

## Reading a thread dump

```text
"http-nio-8080-exec-42" #87 daemon prio=5 cpu=812.5ms elapsed=904.1s tid=0x... waiting on condition
   java.lang.Thread.State: TIMED_WAITING (parking)
        at jdk.internal.misc.Unsafe.park(java.base/Native Method)
        - parking to wait for  <0x00000000e1b2c3d8> (a java.util.concurrent.locks...ConditionObject)
        at com.zaxxer.hikari.util.ConcurrentBag.borrow(ConcurrentBag.java:151)
        at com.zaxxer.hikari.pool.HikariPool.getConnection(HikariPool.java:180)
        at com.shop.OrderRepository.find(OrderRepository.java:41)
```

Do not read 300 stacks. **Group them.** If 180 request threads wait in `HikariPool.getConnection`, the pool is exhausted. The next question is who *holds* the connections: look for threads inside a driver read, or for code that calls a remote service while a transaction is open.

| State | Meaning | Beware |
|---|---|---|
| `RUNNABLE` | running **or** in a native call such as a socket read | not proof of CPU use; compare `cpu=` between dumps |
| `BLOCKED` | waiting to enter a `synchronized` block | find the owner of the monitor address |
| `WAITING` / `TIMED_WAITING` | parked or waiting | idle pool threads are normal |

`Thread.print` detects deadlocks on monitors and on `ReentrantLock`. It cannot detect a *pool* deadlock: tasks that wait for subtasks queued in the same exhausted pool.

## Finding the hot thread

```text
top -H -p <pid>            # find the thread id, e.g. 21734
printf '%x\n' 21734        # 54e6
jcmd <pid> Thread.print | grep -A 20 'nid=0x54e6'     # newer JDKs print nid in decimal
```

A profile is better: `jcmd <pid> JFR.start duration=60s filename=/tmp/r.jfr`, then open it in JDK Mission Control.

## A production baseline

```text
-XX:MaxRAMPercentage=65
-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps
-XX:+ExitOnOutOfMemoryError
-XX:MaxMetaspaceSize=256m
-Xlog:gc*,safepoint:file=/logs/gc.log:time,uptime,level,tags:filecount=5,filesize=20m
-XX:StartFlightRecording=maxage=1h,maxsize=200m,settings=default
-XX:NativeMemoryTracking=summary
```

Every extra flag needs a reason and a date. Flags copied from a blog for Java 8 can be removed, ignored or harmful now. Check the dump directory has room for a file as large as the heap, and treat heap dumps as **sensitive data**, because they contain tokens and personal information.

## Engineering scenario: CPU low, everything slow

Latency went from 80 ms to 9 s at 14:05, with CPU at 15% and normal GC logs. Three thread dumps showed 197 of 200 Tomcat threads in `HikariPool.getConnection`, and three in `SocketInputStream.read` beneath `PricingClient.fetch`, *inside* a `@Transactional` method. The pricing service had slowed to 10 s. Each call kept a database connection while waiting, and a pool of 3 idle-looking connections stopped a service with 200 threads. Fixes: move the remote call outside the transaction, add a 500 ms timeout, and alert on connection acquisition time.

## Interview questions

??? question "How do you diagnose 100% CPU?"
    First separate GC from application threads with `top -H` or the GC log. If GC: the heap is too small or leaking. If application: take a flame graph. Typical causes are a regular expression with catastrophic backtracking, an accidental O(n^2), a busy-wait loop, or serialization of huge payloads. Do not rely on a single thread dump, because it shows one instant.

??? question "What is a safepoint bias, and why does async-profiler exist?"
    Traditional sampling profilers take stacks only at safepoints, so hot code without polls is attributed to the wrong place. async-profiler uses OS signals and `AsyncGetCallTrace`. JFR samples without needing a safepoint poll too, and JDK 25 reworked its stack walking to be safer.

??? question "The process vanished. How do you find out why?"
    Exit code 137 means SIGKILL, often the kernel's or container's OOM killer: check `dmesg` or the pod's last state. A `hs_err_pid.log` means that the JVM itself crashed, usually because of native code. A clean exit with a heap dump points to `ExitOnOutOfMemoryError`.

## Exercises

1. Write a program with a pool deadlock, dump its threads and explain why no tool reports it.
2. Record a service with JFR for five minutes and list the top three allocation sites.

## Summary

Classify, capture, hypothesize, test. Thread dumps in threes, grouped. JFR always on. NMT when RSS exceeds expectations. Configure for diagnosis before you need it.
