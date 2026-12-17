---
level: Senior
priority: critical
summary: Short polling, long polling, server-sent events and WebSockets compared, with a working SSE server, plus scaling persistent connections and fan-out.
objectives:
  - Compare polling, long polling, SSE and WebSockets for latency, cost and complexity
  - Implement server-sent events with reconnection using Last-Event-ID
  - Design a connection tier that scales to millions of clients with pub/sub fan-out
related: [hld/14-famous-system-designs/chat-application.md, hld/14-famous-system-designs/whatsapp.md, hld/14-famous-system-designs/notification-service.md]
refs: [rfc6455, sse-spec, mdn-sse, mdn-ws, rfc8441]
---
# Real-time communication: polling, SSE and WebSockets

## The problem

HTTP is request-response: the client asks, the server answers. Chat messages, notifications, live scores, dashboards and collaborative editing need the **server to push** data when it happens.

## The options

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: Short polling
    C->>S: anything new?
    S-->>C: no
    C->>S: anything new? (every N s)
    S-->>C: 1 message
    Note over C,S: Long polling
    C->>S: anything new? (held open)
    S-->>C: message, when it happens
    C->>S: next long poll
    Note over C,S: SSE or WebSocket
    C->>S: open stream once
    S-->>C: event
    S-->>C: event
```

| | Short polling | Long polling | Server-sent events | WebSockets |
|---|---|---|---|---|
| Direction | client pulls | client pulls, server answers when ready | **server → client** | **both directions** |
| Latency | up to the poll interval | near real time | real time | real time |
| Cost | many empty requests | one request per message, held connections | one connection per client | one connection per client |
| Protocol | plain HTTP | plain HTTP | HTTP response with `text/event-stream` | upgrade from HTTP to its own framing (RFC 6455) |
| Reconnect and resume | n/a | client re-polls | **built into browsers**, with `Last-Event-ID` | your code |
| Data | any | any | UTF-8 text events | text and binary frames |
| Works through proxies and HTTP/2 | yes | yes | yes, multiplexed on HTTP/2 | needs upgrade support; over HTTP/2 via RFC 8441 |
| Use for | rare updates, simple clients | fallback | notifications, feeds, dashboards, AI token streaming | chat, games, collaborative editing |

Over HTTP/1.1, browsers allow only about **6 connections per domain**, which also limits SSE streams across tabs; over HTTP/2 this limit does not bite.

## Each mechanism, step by step

### Short polling

The client asks on a fixed interval. Use `ETag` and `If-None-Match` so unchanged answers cost a `304` with no body.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: GET /orders/42/status
    S-->>C: 200 status=PLACED, ETag "v1"
    Note over C: wait 5 s
    C->>S: GET /orders/42/status, If-None-Match "v1"
    S-->>C: 304 Not Modified (no body)
    Note over C: wait 5 s
    C->>S: GET /orders/42/status, If-None-Match "v1"
    S-->>C: 200 status=SHIPPED, ETag "v2"
```

```java
// short polling with conditional requests (HttpClient, ScheduledExecutorService)
String[] etag = {null};
scheduler.scheduleWithFixedDelay(() -> {
    HttpRequest.Builder req = HttpRequest.newBuilder(URI.create("https://api.example.com/orders/42/status"))
            .timeout(Duration.ofSeconds(3));
    if (etag[0] != null) req.header("If-None-Match", etag[0]);
    try {
        HttpResponse<String> res = client.send(req.build(), HttpResponse.BodyHandlers.ofString());
        if (res.statusCode() == 200) {
            etag[0] = res.headers().firstValue("ETag").orElse(null);
            render(res.body());
        }                                            // 304: nothing changed
    } catch (Exception e) {
        log.warn("poll failed, will retry on the next tick", e);
    }
}, 0, 5, TimeUnit.SECONDS);
```

### Long polling

The server **holds** the request until there is news or a timeout (typically 20 to 30 seconds, below proxy idle timeouts); the client immediately polls again. The client passes the last version it has, so nothing is missed between polls.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: GET /events?after=17 (held open)
    Note over S: nothing new yet, request waits
    S-->>C: 200 event 18 (as soon as it happens)
    C->>S: GET /events?after=18 (held open)
    Note over S: no event within 25 s
    S-->>C: 204 No Content (timeout)
    C->>S: GET /events?after=18 (held open)
```

The program below runs a long-polling server and client in one process: the first poll is held until an event is published 300 ms later; the second poll finds nothing and times out with 204.

```java title="LongPollDemo.java"
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

public class LongPollDemo {
    static final List<String> events = new CopyOnWriteArrayList<>();
    static final Object signal = new Object();

    public static void main(String[] args) throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.setExecutor(Executors.newVirtualThreadPerTaskExecutor());
        server.createContext("/events", exchange -> {
            int after = Integer.parseInt(exchange.getRequestURI().getQuery().split("=")[1]);
            long deadline = System.currentTimeMillis() + 1_000;             // hold for up to 1 s (25 s in production)
            synchronized (signal) {
                while (events.size() <= after && System.currentTimeMillis() < deadline) {
                    try { signal.wait(Math.max(1, deadline - System.currentTimeMillis())); }
                    catch (InterruptedException e) { Thread.currentThread().interrupt(); break; }
                }
            }
            if (events.size() > after) {
                byte[] body = (after + 1 + ":" + events.get(after)).getBytes(StandardCharsets.UTF_8);
                exchange.sendResponseHeaders(200, body.length);
                exchange.getResponseBody().write(body);
            } else exchange.sendResponseHeaders(204, -1);                   // timeout: nothing new
            exchange.close();
        });
        server.start();
        String base = "http://127.0.0.1:" + server.getAddress().getPort() + "/events?after=";

        Thread.ofVirtual().start(() -> {                                     // an event happens 300 ms from now
            try { Thread.sleep(300); } catch (InterruptedException ignored) { }
            synchronized (signal) { events.add("order shipped"); signal.notifyAll(); }
        });

        try (HttpClient client = HttpClient.newHttpClient()) {
            int lastSeen = 0;
            for (int poll = 1; poll <= 2; poll++) {
                HttpResponse<String> res = client.send(HttpRequest.newBuilder(URI.create(base + lastSeen)).build(),
                        HttpResponse.BodyHandlers.ofString());
                if (res.statusCode() == 200) {
                    lastSeen = Integer.parseInt(res.body().split(":")[0]);
                    System.out.println("poll " + poll + ": 200, event " + res.body() + " (the request was held until it happened)");
                } else {
                    System.out.println("poll " + poll + ": " + res.statusCode() + ", no news before the hold timeout, poll again");
                }
            }
        } finally {
            server.stop(0);
        }
    }
}
```

```text title="Output"
poll 1: 200, event 1:order shipped (the request was held until it happened)
poll 2: 204, no news before the hold timeout, poll again
```

### Server-sent events

One long HTTP response whose body is a stream of events. The browser's `EventSource` parses it, reconnects automatically (after the `retry:` delay the server suggests) and sends `Last-Event-ID`.

```mermaid
sequenceDiagram
    participant B as Browser (EventSource)
    participant S as Server
    B->>S: GET /orders/42/events, Accept: text/event-stream
    S-->>B: 200, Content-Type: text/event-stream (response stays open)
    S-->>B: id: 0, event: status, data: order placed
    S-->>B: id: 1, event: status, data: payment captured
    S-->>B: ": ping" comment every 15 s keeps proxies from closing it
    Note over B,S: connection drops (deploy, network change)
    B->>S: GET /orders/42/events, Last-Event-ID: 1 (after the retry delay)
    S-->>B: 200, replays from id 2
    S-->>B: id: 2, event: status, data: order shipped
```

On the wire, each event is a few `field: value` lines ended by a blank line:

```text
retry: 3000

id: 2
event: status
data: {"orderId": 42, "status": "SHIPPED"}

: ping

```

In the browser:

```js
const source = new EventSource("/orders/42/events");      // reconnects by itself, sends Last-Event-ID
source.addEventListener("status", (e) => render(JSON.parse(e.data)));
source.onerror = () => showBanner("Reconnecting...");
```

### WebSockets

The connection starts as an HTTP/1.1 request asking to **upgrade**; after `101 Switching Protocols`, both sides exchange framed messages over the same TCP connection until one sends a close frame.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: GET /chat, Upgrade: websocket, Connection: Upgrade, Sec-WebSocket-Key: dGhl...
    S-->>C: 101 Switching Protocols, Sec-WebSocket-Accept: s3pP...
    Note over C,S: no more HTTP, only WebSocket frames
    C->>S: text frame: join room 7
    S-->>C: text frame: Asha joined
    S-->>C: text frame: message from Ravi
    S->>C: ping frame
    C-->>S: pong frame
    C->>S: close frame (1000 normal closure)
    S-->>C: close frame
```

The server proves it understood the WebSocket handshake by hashing the client's key with a fixed GUID from RFC 6455. This program reproduces the example from the RFC:

```java title="WebSocketAccept.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;

public class WebSocketAccept {
    static final String GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";   // fixed by RFC 6455

    public static void main(String[] args) throws Exception {
        String key = "dGhlIHNhbXBsZSBub25jZQ==";                        // the sample key from the RFC
        byte[] sha1 = MessageDigest.getInstance("SHA-1").digest((key + GUID).getBytes(StandardCharsets.US_ASCII));
        System.out.println("Sec-WebSocket-Key:    " + key);
        System.out.println("Sec-WebSocket-Accept: " + Base64.getEncoder().encodeToString(sha1));
    }
}
```

```text title="Output"
Sec-WebSocket-Key:    dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
```

A Java client with the JDK's built-in `java.net.http.WebSocket`:

```java
WebSocket ws = HttpClient.newHttpClient().newWebSocketBuilder()
        .connectTimeout(Duration.ofSeconds(5))
        .buildAsync(URI.create("wss://chat.example.com/rooms/7"), new WebSocket.Listener() {
            @Override
            public CompletionStage<?> onText(WebSocket webSocket, CharSequence data, boolean last) {
                System.out.println("received: " + data);
                webSocket.request(1);                        // backpressure: ask for the next message
                return null;
            }

            @Override
            public CompletionStage<?> onClose(WebSocket webSocket, int status, String reason) {
                scheduleReconnectWithJitter();               // resume from the last message ID on reconnect
                return null;
            }
        }).join();
ws.sendText("{\"type\":\"join\",\"room\":7,\"lastSeen\":1042}", true);
```

And in the browser:

```js
const ws = new WebSocket("wss://chat.example.com/rooms/7");
ws.onopen = () => ws.send(JSON.stringify({ type: "join", room: 7, lastSeen: 1042 }));
ws.onmessage = (e) => render(JSON.parse(e.data));
ws.onclose = () => setTimeout(connect, 1000 + Math.random() * 4000);   // jittered reconnect
```

## Server-sent events in practice

The format is plain text: lines `id:`, `event:`, `data:` and a blank line per event. If the connection drops, the browser's `EventSource` reconnects automatically and sends the last ID it received in a `Last-Event-ID` header, so the server can resume.

```java title="SseDemo.java"
import com.sun.net.httpserver.HttpServer;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.List;

public class SseDemo {
    static final List<String> EVENTS = List.of("order placed", "payment captured", "order shipped", "out for delivery");

    public static void main(String[] args) throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/orders/42/events", exchange -> {
            String lastId = exchange.getRequestHeaders().getFirst("Last-Event-ID");
            int from = lastId == null ? 0 : Integer.parseInt(lastId) + 1;          // resume after the last seen event
            exchange.getResponseHeaders().add("Content-Type", "text/event-stream");
            exchange.getResponseHeaders().add("Cache-Control", "no-cache");
            exchange.sendResponseHeaders(200, 0);
            try (OutputStream out = exchange.getResponseBody()) {
                int until = lastId == null ? 2 : EVENTS.size();                     // first connection drops after 2 events
                for (int i = from; i < until; i++) {
                    out.write(("id: " + i + "\nevent: status\ndata: " + EVENTS.get(i) + "\n\n").getBytes(StandardCharsets.UTF_8));
                    out.flush();
                }
            }
        });
        server.start();
        String url = "http://127.0.0.1:" + server.getAddress().getPort() + "/orders/42/events";

        try (HttpClient client = HttpClient.newHttpClient()) {
            String lastSeen = null;
            for (int attempt = 1; attempt <= 2; attempt++) {
                HttpRequest.Builder req = HttpRequest.newBuilder(URI.create(url)).header("Accept", "text/event-stream");
                if (lastSeen != null) req.header("Last-Event-ID", lastSeen);
                System.out.println("connect #" + attempt + (lastSeen == null ? "" : " with Last-Event-ID: " + lastSeen));
                List<String> lines = client.send(req.build(), HttpResponse.BodyHandlers.ofLines()).body().toList();
                for (String line : lines) {
                    if (line.startsWith("id: ")) lastSeen = line.substring(4);
                    if (line.startsWith("data: ")) System.out.println("  event " + lastSeen + ": " + line.substring(6));
                }
                System.out.println("  stream closed");
            }
        } finally {
            server.stop(0);
        }
    }
}
```

```text title="Output"
connect #1
  event 0: order placed
  event 1: payment captured
  stream closed
connect #2 with Last-Event-ID: 1
  event 2: order shipped
  event 3: out for delivery
  stream closed
```

The first stream drops after two events; the client reconnects with `Last-Event-ID: 1` and receives exactly the events it missed. The server must be able to replay recent events from storage (a log, a Redis stream, a database), not just from memory.

## Scaling persistent connections

```mermaid
flowchart LR
    C1["clients"] --> LB["L4 / L7 balancer"]
    LB --> G1["connection server 1"]
    LB --> G2["connection server 2"]
    G1 & G2 <--> PS["pub/sub: Redis, Kafka, NATS"]
    SVC["chat / notification services"] --> PS
    G1 & G2 --> REG[("presence registry: user → server")]
```

- **Separate connection servers** (gateways) that only hold connections from the services that hold business logic. They are long-lived and stateful; the services behind them stay stateless.
- A server can hold hundreds of thousands of idle connections with event-driven I/O (Netty, virtual threads, Go); tune file descriptor limits and per-connection memory.
- **Fan-out**: a message for user X goes to a pub/sub channel or is routed via a **presence registry** (user → connection server).
- **Reconnect storms**: when a server restarts, all its clients reconnect at once. Add jitter to client reconnects, drain servers gradually during deploys, and keep the reconnect path cheap.
- Heartbeats (pings) detect dead connections; proxies and NAT devices close idle connections, often after 60 seconds or more.
- Offline users get messages from storage when they reconnect, or through mobile push (FCM, APNs).

## Engineering scenario

A trading dashboard polled prices every second from 40,000 browser tabs: 40,000 requests per second, almost all returning unchanged data. Switching to SSE over HTTP/2, with one stream per tab subscribing to the instruments on screen, cut request volume to near zero and latency from up to a second to under 100 ms. Deploys initially caused reconnect storms; adding a random 0 to 5 second reconnect delay and draining one gateway at a time fixed them.

## Common mistakes

- WebSockets where one-way SSE would do.
- Business logic in the connection servers.
- No resume mechanism, so events are lost across reconnects.
- No jitter on reconnects.

## Interview questions

??? question "Polling, long polling, SSE or WebSockets?"
    Short polling for rare updates and simplicity; long polling as a universally compatible fallback; SSE for server-to-client streams with built-in reconnect and resume (notifications, feeds, streaming responses); WebSockets for frequent two-way traffic (chat, games, collaboration). **Follow-up:** "How do you scale WebSockets to millions of users?" A tier of connection servers, a presence registry and pub/sub for fan-out, jittered reconnects and graceful draining.

??? question "How do you avoid losing messages when a client reconnects?"
    Give events sequence IDs, persist recent events, and let the client send the last ID it received (`Last-Event-ID` for SSE, or a resume token over WebSockets) so the server replays what was missed.

## Exercises

1. Extend `SseDemo` with a heartbeat comment line (`: ping`) every 15 seconds and explain why it helps.
2. Estimate the number of connection servers for 5 million concurrent users at 200,000 connections per server, with N+2 redundancy per zone in 3 zones.

## Summary

Polling is simple but wasteful; long polling is a compatible fallback; SSE gives one-way server push with automatic reconnect and resume; WebSockets give two-way, low-latency messaging. Scale persistent connections with a dedicated connection tier, pub/sub fan-out, presence tracking and jittered reconnects.
