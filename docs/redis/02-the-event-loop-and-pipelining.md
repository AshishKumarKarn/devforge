---
level: Intermediate
summary: Why Redis executes commands on one thread, what that means for latency, a runnable simulation of one KEYS call stalling every client versus SCAN, I/O threads, round trips measured on a real server (10,000 SETs took 800 ms one by one and 6 ms pipelined), and when to pipeline, use MULTI or script.
objectives:
  - Explain the single-threaded execution model and its consequences
  - Spot commands that block the server and replace them
  - Use pipelining to cut round trips
related: [redis/01-data-structures-and-encodings.md, redis/08-transactions-lua-and-functions.md, redis/12-operating-redis.md]
refs: [redis-pipelining, redis-latency, redis-scan]
---
# The event loop and pipelining

## One thread runs your commands

Redis reads requests from many connections, but **executes commands one at a time on a single main thread**. Each command is atomic without locks, and most take microseconds. The flip side: while one command runs, every other client waits.

```mermaid
sequenceDiagram
    autonumber
    participant A as Client A
    participant B as Client B
    participant L as Redis main thread
    A->>L: KEYS user:*
    B->>L: GET session:42
    Note over L: KEYS walks all 10 million keys, about 250 ms
    L-->>A: matching keys
    L-->>B: value, 250 ms late although GET took 2 microseconds
```

```java title="EventLoopSim.java"
import java.util.*;

/** One thread executes every command in arrival order: a single slow command delays everyone queued behind it. */
public class EventLoopSim {
    record Cmd(String name, double arrivalMs, double costMs) {}

    static void run(String title, List<Cmd> cmds) {
        double clock = 0; List<Double> latencies = new ArrayList<>();
        for (Cmd c : cmds) {
            clock = Math.max(clock, c.arrivalMs()) + c.costMs();       // wait for the loop, then execute
            if (!c.name().equals("KEYS *")) latencies.add(clock - c.arrivalMs());
        }
        Collections.sort(latencies);
        System.out.printf("%-34s p50 %7.3f ms  p99 %7.3f ms  max %7.3f ms%n", title,
            latencies.get(latencies.size() / 2), latencies.get((int) (latencies.size() * 0.99)), latencies.get(latencies.size() - 1));
    }

    public static void main(String[] args) {
        List<Cmd> normal = new ArrayList<>();
        for (int i = 0; i < 20_000; i++) normal.add(new Cmd("GET", i * 0.05, 0.002));   // 20,000 ops/s, 2 microseconds each
        run("GETs only", normal);

        List<Cmd> withKeys = new ArrayList<>(normal);
        withKeys.add(new Cmd("KEYS *", 500.0, 250));                                   // scans 10 M keys: 250 ms
        withKeys.sort(Comparator.comparingDouble(Cmd::arrivalMs));
        run("GETs plus one KEYS * at 500 ms", withKeys);

        List<Cmd> withScan = new ArrayList<>(normal);
        for (int i = 0; i < 1000; i++) withScan.add(new Cmd("SCAN", 500.0 + i * 1.0, 0.25)); // same work in 1,000 small steps
        withScan.sort(Comparator.comparingDouble(Cmd::arrivalMs));
        run("GETs plus SCAN in 1,000 steps", withScan);
    }
}
```

```text title="Output"
GETs only                          p50   0.002 ms  p99   0.002 ms  max   0.002 ms
GETs plus one KEYS * at 500 ms     p50   0.002 ms  p99 240.402 ms  max 249.954 ms
GETs plus SCAN in 1,000 steps      p50   0.002 ms  p99   0.252 ms  max   0.252 ms
```

The same total work done as `SCAN` (a cursor that returns a small batch per call) lets other commands run between batches, so the worst delay drops from 250 ms to a quarter of a millisecond. Commands to treat with care on large data: `KEYS`, `SMEMBERS` / `HGETALL` / `LRANGE 0 -1` on big collections, `DEL` of a huge key (use `UNLINK`, [operations lesson](12-operating-redis.md)), `FLUSHALL` without `ASYNC`, and slow Lua scripts.

**I/O threads** (`io-threads`, default 1) can parallelise reading and writing sockets for very busy servers, but command execution stays on one thread. To use more cores for execution, run more Redis processes: shards in a cluster.

## Round trips dominate

A command that takes 2 µs inside Redis takes a full network round trip from your application, typically 0.1 to 1 ms within a data centre. Measured on a local Redis 8.8 with a minimal client written on the JDK socket API:

```java
import java.io.*;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/** A minimal RESP client: enough to show what pipelining changes. Run against a local Redis. */
public class PipelineBench {
    static byte[] command(String... parts) {
        StringBuilder sb = new StringBuilder("*" + parts.length + "\r\n");
        for (String p : parts) sb.append('$').append(p.getBytes(StandardCharsets.UTF_8).length).append("\r\n").append(p).append("\r\n");
        return sb.toString().getBytes(StandardCharsets.UTF_8);
    }

    static String readReply(BufferedInputStream in) throws IOException {
        StringBuilder line = new StringBuilder();
        int c;
        while ((c = in.read()) != '\r') line.append((char) c);
        in.read();                                   // '\n'
        if (line.charAt(0) == '$') {                 // bulk string: length, then bytes
            int len = Integer.parseInt(line.substring(1));
            if (len < 0) return null;
            byte[] b = in.readNBytes(len + 2);
            return new String(b, 0, len, StandardCharsets.UTF_8);
        }
        return line.toString();                      // +OK, :1, -ERR ...
    }

    public static void main(String[] args) throws Exception {
        int port = args.length > 0 ? Integer.parseInt(args[0]) : 6379, n = 10_000;
        try (Socket s = new Socket("localhost", port)) {
            s.setTcpNoDelay(true);
            OutputStream out = new BufferedOutputStream(s.getOutputStream());
            BufferedInputStream in = new BufferedInputStream(s.getInputStream());

            long t0 = System.nanoTime();
            for (int i = 0; i < n; i++) {             // one round trip per command
                out.write(command("SET", "k" + i, "v" + i)); out.flush();
                readReply(in);
            }
            long oneByOne = System.nanoTime() - t0;

            t0 = System.nanoTime();
            for (int i = 0; i < n; i++) out.write(command("SET", "k" + i, "v" + i));
            out.flush();                              // all commands in one go
            for (int i = 0; i < n; i++) readReply(in);
            long pipelined = System.nanoTime() - t0;

            System.out.printf("%d SETs one by one: %d ms%n", n, oneByOne / 1_000_000);
            System.out.printf("%d SETs pipelined:  %d ms (%.0fx faster)%n", n, pipelined / 1_000_000, (double) oneByOne / pipelined);
        }
    }
}
```

```text title="Observed: localhost, Redis 8.8.0, three runs"
10000 SETs one by one: 798 ms
10000 SETs pipelined:  6 ms (132x faster)
10000 SETs one by one: 849 ms
10000 SETs pipelined:  6 ms (138x faster)
10000 SETs one by one: 850 ms
10000 SETs pipelined:  6 ms (123x faster)
```

**Pipelining** sends many commands without waiting for each reply, then reads all replies. Redis still executes them one by one, and other clients' commands may run in between, so a pipeline is **not atomic**. Over a real network with a 0.5 ms round trip the gap is larger: 10,000 sequential commands cost at least 5 seconds.

| Need | Use |
|---|---|
| many independent commands, fewer round trips | pipeline |
| several commands applied together, no logic between them | `MULTI` / `EXEC` (often pipelined) |
| read, decide, write atomically | a Lua script or function ([lesson 8](08-transactions-lua-and-functions.md)) |
| the same command on many keys | multi-key commands: `MGET`, `MSET`, `HMGET` |

## Engineering scenario

A product page loaded 120 prices from Redis with one `GET` each. Each took 0.4 ms in the network, so the page spent 48 ms waiting on Redis although the server did microseconds of work. Replacing the loop with one `MGET` (or a pipeline) cut it to under 1 ms. The team added a check in code review: no Redis calls inside loops.

## Common mistakes

- `KEYS` in production code. Use `SCAN` with a `MATCH` pattern, or keep an index set.
- Redis calls in a loop instead of a pipeline or multi-key command.
- Expecting a pipeline to be atomic.
- Huge pipelines of millions of commands: replies are buffered in memory. Send in batches of a few thousand.

## Interview questions

??? question "Redis is single-threaded. How is it so fast?"
    Commands run in memory with efficient data structures and take microseconds; there is no locking or context switching between commands; network I/O is multiplexed with epoll or kqueue and can be offloaded to I/O threads. The usual bottleneck is the network round trip, not the CPU.

??? question "What is pipelining and is it atomic?"
    Sending several commands without waiting for each reply, which saves round trips. It is not atomic: other clients' commands can be interleaved. Use MULTI/EXEC or a script for atomicity.

## Exercises

1. Add 1,000 `HGETALL` calls on a 50,000-field hash (5 ms each) to `EventLoopSim`. What happens to p99?
2. With a 0.8 ms round trip, how long do 2,000 sequential `GET`s take, and how long one `MGET`?

## Summary

One thread executes every command, so commands are atomic and fast, and one slow command delays everyone. Replace `KEYS` and other O(n) calls on big data with cursors and smaller operations. The network round trip dominates latency: pipeline or batch, and remember that a pipeline is not a transaction.
