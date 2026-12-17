---
level: Senior
priority: critical
summary: HTTP/1.1 keep-alive and its limits, HTTP/2 multiplexing and TCP head-of-line blocking, HTTP/3 over QUIC, with a simulation of a lost packet.
objectives:
  - Explain what each HTTP version changed and why
  - Explain head-of-line blocking at the HTTP and TCP layers, using a simulation
  - Choose HTTP versions for browsers, mobile clients and service-to-service traffic
related: [hld/00-foundations/17-networking-for-designers/02-tls-and-https.md, hld/00-foundations/17-networking-for-designers/05-api-styles.md, hld/03-networking/protocols.md]
refs: [rfc9112, rfc9113, rfc9114, rfc9000, rfc7541, rfc9110]
---
# HTTP/1.1, HTTP/2 and HTTP/3

All three versions share the same **semantics** (RFC 9110): methods, status codes, headers, caching. What changed is how messages are put on the wire.

## HTTP/1.1

- Text protocol; **persistent connections** (keep-alive) reuse a TCP connection for several requests.
- **One request at a time per connection**: the next request waits for the previous response. Pipelining existed but was effectively never usable.
- Browsers therefore open **about 6 connections per host**, and sites used workarounds: domain sharding, sprites, concatenated bundles.
- Repetitive, uncompressed headers on every request.

## HTTP/2

- **Binary framing**: each request/response is a **stream**; frames of many streams are **interleaved** on one TCP connection (multiplexing).
- **HPACK** header compression (RFC 7541): repeated headers become small indexes.
- Stream priorities and flow control per stream.
- One connection per origin is enough, so the HTTP/1.1 workarounds become counter-productive.

**But TCP still delivers bytes strictly in order.** If one TCP packet is lost, every stream on the connection waits for its retransmission, even streams whose data has arrived: **TCP head-of-line blocking**. On lossy networks (mobile), HTTP/2 can do worse than several HTTP/1.1 connections.

## HTTP/3

HTTP/3 (RFC 9114) runs over **QUIC** (RFC 9000), a transport built on UDP:

- **Streams are independent at the transport layer**: a lost packet delays only the streams whose data it carried.
- **TLS 1.3 is built in**: connection setup in one round trip, 0-RTT on resumption.
- **Connection migration**: a connection is identified by a connection ID, not by the IP and port, so it survives a phone switching from Wi-Fi to mobile data.
- Runs in user space, so it evolves faster than kernel TCP; costs more CPU, and some networks block or throttle UDP, so clients fall back to HTTP/2.

## The same three requests, on the wire

**HTTP/1.1** on one keep-alive connection: each request waits for the previous response.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: TCP + TLS handshake
    C->>S: GET /app.js
    S-->>C: 200 app.js (whole body)
    C->>S: GET /style.css
    S-->>C: 200 style.css
    C->>S: GET /logo.png
    S-->>C: 200 logo.png
    Note over C,S: three request-response round trips, in order
```

**HTTP/2**: all three requests go out at once as streams 1, 3 and 5 (client streams use odd numbers), and response frames from different streams are interleaved on the same connection.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: TCP + TLS handshake, ALPN selects h2
    C->>S: HEADERS stream 1 GET /app.js
    C->>S: HEADERS stream 3 GET /style.css
    C->>S: HEADERS stream 5 GET /logo.png
    S-->>C: HEADERS stream 3 (200)
    S-->>C: DATA stream 3 (style.css, END_STREAM)
    S-->>C: HEADERS stream 1 (200)
    S-->>C: DATA stream 5 (first part of logo.png)
    S-->>C: DATA stream 1 (app.js, END_STREAM)
    S-->>C: DATA stream 5 (rest of logo.png, END_STREAM)
    Note over C,S: one round trip for all three, responses in any order
```

**HTTP/3** sends the same streams as independent QUIC streams over UDP, so a lost packet in stream 5 does not delay streams 1 and 3.

With the JDK's `HttpClient`, HTTP/2 is negotiated through TLS ALPN, and asynchronous requests share one connection:

```java
HttpClient client = HttpClient.newBuilder()
        .version(HttpClient.Version.HTTP_2)              // falls back to HTTP/1.1 if the server cannot do h2
        .connectTimeout(Duration.ofSeconds(2))
        .build();

List<CompletableFuture<HttpResponse<String>>> responses = Stream.of("/app.js", "/style.css", "/logo.png")
        .map(path -> HttpRequest.newBuilder(URI.create("https://static.example.com" + path))
                .timeout(Duration.ofSeconds(5)).build())
        .map(req -> client.sendAsync(req, HttpResponse.BodyHandlers.ofString()))   // multiplexed as streams
        .toList();

responses.forEach(f -> {
    HttpResponse<String> r = f.join();
    System.out.println(r.uri().getPath() + " " + r.statusCode() + " over " + r.version());   // HTTP_2
});
```

## Simulation: one lost packet

Six resources of 10 packets each; one packet per millisecond on the link; 50 ms RTT. One packet in the last round, carrying the final part of resource 0, is lost and arrives one RTT late.

```java title="HeadOfLineDemo.java"
public class HeadOfLineDemo {
    static final int RESOURCES = 6, PACKETS = 10, RTT = 50;
    static final int LOST = RESOURCES * PACKETS - RESOURCES;            // index 54: first packet of the last round

    public static void main(String[] args) {
        int[] h1 = new int[RESOURCES], h2 = new int[RESOURCES], h3 = new int[RESOURCES];

        // HTTP/1.1, one keep-alive connection: request, wait for the full response, next request
        int clock = 0, wire = 0, delivered = 0;
        for (int r = 0; r < RESOURCES; r++) {
            clock = Math.max(clock, delivered) + RTT;                     // send request, first byte after 1 RTT
            for (int p = 0; p < PACKETS; p++, wire++) {
                clock++;
                int arrival = wire == LOST ? clock + RTT : clock;
                delivered = Math.max(delivered, arrival);                  // TCP delivers in order
            }
            h1[r] = delivered;
        }

        // HTTP/2 over TCP and HTTP/3 over QUIC: all requests at once, packets interleaved round-robin
        int total = RESOURCES * PACKETS, tcpDelivered = 0;
        int[] streamDelivered = new int[RESOURCES];
        for (int i = 0; i < total; i++) {
            int r = i % RESOURCES;
            int arrival = RTT + i + 1 + (i == LOST ? RTT : 0);
            tcpDelivered = Math.max(tcpDelivered, arrival);              // one ordered byte stream for everything
            streamDelivered[r] = Math.max(streamDelivered[r], arrival);  // QUIC orders each stream separately
            h2[r] = Math.max(h2[r], tcpDelivered);
            h3[r] = Math.max(h3[r], streamDelivered[r]);
        }

        System.out.println("resource   HTTP/1.1   HTTP/2 (TCP)   HTTP/3 (QUIC)   completion time in ms");
        for (int r = 0; r < RESOURCES; r++)
            System.out.printf("   %d       %5d       %5d          %5d%n", r, h1[r], h2[r], h3[r]);
        System.out.printf("page       %5d       %5d          %5d%n",
                h1[RESOURCES - 1], java.util.Arrays.stream(h2).max().getAsInt(), java.util.Arrays.stream(h3).max().getAsInt());
    }
}
```

```text title="Output"
resource   HTTP/1.1   HTTP/2 (TCP)   HTTP/3 (QUIC)   completion time in ms
   0          60         155            155
   1         120         155            106
   2         180         155            107
   3         240         155            108
   4         300         155            109
   5         405         155            110
page         405         155            155
```

HTTP/1.1 pays a round trip per resource, so the page takes 405 ms. HTTP/2 sends everything at once, but TCP delivers bytes in order, so the single lost packet holds back **every** resource whose data came after it: all six finish only after the retransmission. With HTTP/3, only resource 0, whose data was in the lost packet, waits; the other five complete about 50 ms earlier (106 to 110 ms instead of 155), so the browser can parse and render them while resource 0 is recovered. The page as a whole still waits for resource 0 in both cases. With a real page of dozens of resources on a lossy mobile link, these stalls happen repeatedly.

## Choosing

| Traffic | Recommendation |
|---|---|
| Browsers and mobile apps to the edge | HTTP/2 and HTTP/3 (with fallback), terminated at the CDN or load balancer |
| Service to service | HTTP/2 (gRPC requires it) over pooled connections; HTTP/1.1 is fine for simple cases |
| Long-lived streams | HTTP/2 or WebSockets; see [real-time communication](04-real-time-communication.md) |

One HTTP/2 connection carrying everything also concentrates load: a client with a single connection always lands on the same backend behind an L4 balancer. Use L7 (request-level) load balancing, or several connections, for gRPC and HTTP/2 between services.

## Engineering scenario

A team moved internal gRPC traffic behind a Kubernetes Service (L4). After scaling the server from 3 to 12 pods, three pods still took all the load: each client held one long-lived HTTP/2 connection, balanced once at connect time. Switching to client-side load balancing over a headless Service (gRPC's round-robin policy) and setting a maximum connection age on the server spread requests across all pods.

## Common mistakes

- Keeping HTTP/1.1 workarounds (sharding, sprites) on HTTP/2.
- Expecting HTTP/2 to fix lossy mobile networks.
- L4 load balancing for long-lived HTTP/2 connections.
- No fallback when UDP (QUIC) is blocked.

## Interview questions

??? question "What did HTTP/2 and HTTP/3 change?"
    HTTP/2 multiplexes many streams on one TCP connection with binary framing and header compression, removing HTTP-level head-of-line blocking. HTTP/3 moves to QUIC over UDP, so a lost packet only delays its own streams, setup is faster with built-in TLS 1.3, and connections survive network changes. **Follow-up:** "When can HTTP/2 be slower than HTTP/1.1?" On lossy links, because one lost TCP packet stalls all streams.

??? question "Why do gRPC services often load-balance badly in Kubernetes?"
    HTTP/2 keeps one long-lived connection; an L4 Service balances connections, not requests, so load sticks to the pods chosen at connect time. Use L7 or client-side balancing and connection age limits.

## Exercises

1. Set `LOST = 7` (a packet early in the transfer). Why does the difference between HTTP/2 and HTTP/3 almost disappear here, and when would it not?
2. Your mobile app's p99 is poor in regions with high packet loss. What would you measure, and would HTTP/3 help?

## Summary

HTTP/1.1 serialises requests per connection; HTTP/2 multiplexes streams over one TCP connection but suffers TCP head-of-line blocking; HTTP/3 over QUIC isolates streams, speeds up setup and survives network changes. Balance HTTP/2 per request, not per connection.
