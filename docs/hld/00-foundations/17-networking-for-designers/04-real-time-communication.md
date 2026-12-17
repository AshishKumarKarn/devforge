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
