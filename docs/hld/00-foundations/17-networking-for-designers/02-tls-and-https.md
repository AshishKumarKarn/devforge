---
level: Senior
summary: What TLS guarantees, the TLS 1.3 handshake in one round trip, 0-RTT and replay, certificates and chains, mutual TLS, and where to terminate TLS.
objectives:
  - Explain the TLS 1.3 handshake and its cost in round trips
  - Explain certificates, chains of trust and automated renewal
  - Choose where to terminate TLS and when to use mutual TLS
related: [quick-revision/hld/tls-https.md, hld/13-security/api-and-data.md, hld/00-foundations/04-building-blocks/01-proxies.md, hld/00-foundations/17-networking-for-designers/03-http-versions.md]
refs: [rfc8446, letsencrypt, rfc9000]
---
# TLS and HTTPS

## What TLS gives you

| Guarantee | Meaning |
|---|---|
| **Confidentiality** | nobody on the path can read the traffic |
| **Integrity** | nobody can modify it undetected |
| **Authentication** | the client knows it is talking to the real server (and, with mutual TLS, the server knows the client) |

HTTPS is HTTP over TLS. TLS 1.3 (RFC 8446, 2018) is the current version; TLS 1.2 is still widely supported; anything older should be disabled.

## The TLS 1.3 handshake

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C,S: TCP handshake first (1 RTT)
    C->>S: ClientHello: versions, cipher suites, key share
    S-->>C: ServerHello + key share, certificate, signature, Finished (encrypted)
    Note over C: verify certificate chain and hostname, derive keys
    C->>S: Finished + first HTTP request (encrypted)
    S-->>C: HTTP response
```

- The client **guesses** the key-exchange group and sends its key share in the first message, so the handshake completes in **one round trip** (TLS 1.2 needed two).
- Every connection uses **ephemeral** keys (forward secrecy): stealing the server's private key later does not decrypt recorded traffic.
- **Session resumption** with pre-shared keys skips the certificate exchange on reconnects.
- **0-RTT** (early data) lets a resuming client send its request in the first flight, but that data **can be replayed** by an attacker. Allow it only for idempotent requests, or not at all.

Round trips before the first response byte (excluding DNS):

| Stack | Round trips |
|---|---|
| TCP + TLS 1.2 | 1 + 2, then the request: 4 |
| TCP + TLS 1.3 | 1 + 1, then the request: 3 |
| QUIC (HTTP/3), new connection | transport and TLS combined: 2 |
| QUIC with 0-RTT resumption | request in the first flight: 1 |

At 150 ms intercontinental RTT, the difference between 4 and 2 round trips is 300 ms: one reason to terminate connections close to users at a [CDN](../04-building-blocks/08-cdn.md) or edge.

A Java client restricted to TLS 1.3 that shows what was negotiated:

```java
SSLParameters tls = new SSLParameters();
tls.setProtocols(new String[] {"TLSv1.3"});                  // refuse anything older

HttpClient client = HttpClient.newBuilder()
        .sslParameters(tls)
        .connectTimeout(Duration.ofSeconds(2))
        .build();

HttpResponse<Void> res = client.send(HttpRequest.newBuilder(URI.create("https://api.example.com/health")).build(),
        HttpResponse.BodyHandlers.discarding());
res.sslSession().ifPresent(s -> System.out.println(s.getProtocol() + " " + s.getCipherSuite()));
// TLSv1.3 TLS_AES_128_GCM_SHA256 (for example)
```

## Certificates

A **certificate** binds a public key to names (`api.example.com`, wildcards), signed by a **certificate authority**. Clients trust a set of root CAs; servers send their certificate plus **intermediate** certificates, forming a chain up to a trusted root. The client checks the signatures, the validity dates, the name, and (with varying strictness) revocation.

- **Automate issuance and renewal** with ACME (Let's Encrypt, cloud certificate managers). Public certificate lifetimes keep getting shorter, and expired certificates are a classic cause of outages.
- Monitor expiry dates of every certificate, including internal ones and those in client trust stores.
- Keep private keys in a key management system or HSM where possible.

## Where to terminate TLS

```mermaid
flowchart LR
    C["client"] -->|"TLS"| E["edge / load balancer: terminate"]
    E -->|"plain HTTP or re-encrypted TLS"| S1["service"]
    E -->|"TLS passthrough"| S2["service terminates itself"]
```

| Option | Pros | Cons |
|---|---|---|
| Terminate at the load balancer, plain HTTP inside | simple; the balancer can route by path and header | internal traffic unencrypted: acceptable only in trusted networks, often not compliant |
| Terminate and **re-encrypt** | L7 routing plus encryption in transit | certificates on both sides |
| **Passthrough** (L4) | end-to-end encryption, the service holds the key | no L7 routing at the balancer |
| **Mutual TLS between services** | both sides authenticated; the basis of zero-trust networks | certificate distribution and rotation for every workload, usually automated by a service mesh |

## Mutual TLS

In **mTLS**, the client also presents a certificate, and the server verifies it. It authenticates **workloads** (service A may call service B), not users. Service meshes issue short-lived workload certificates automatically (SPIFFE identities in Istio and Linkerd) and rotate them, which makes mTLS practical across hundreds of services.

## Engineering scenario

A payments API's certificate expired on a Saturday because the renewal reminder went to a former employee's mailbox. Every client failed TLS verification for four hours. The fix moved all public certificates to automated ACME renewal through the cloud certificate manager, added expiry monitoring with alerts at 30, 14 and 7 days, and an inventory of internal certificates, two of which turned out to expire within the month.

## Common mistakes

- Manual certificate renewal.
- Accepting 0-RTT data for non-idempotent requests.
- Disabling certificate verification in internal clients "temporarily".
- Plain HTTP between services in shared or regulated networks.

## Interview questions

??? question "Walk through a TLS 1.3 handshake."
    The client sends supported versions, cipher suites and a key share; the server replies with its key share, certificate, a signature proving it holds the private key and a Finished message; both derive session keys from the ephemeral exchange; the client verifies the chain and hostname and sends Finished with its first request. One round trip, forward secret. **Follow-up:** "What is 0-RTT's risk?" Replay of early data; restrict it to idempotent requests.

??? question "Where would you terminate TLS in a microservices system?"
    At the edge for public traffic, with re-encryption or mutual TLS inside, typically automated by a service mesh, so that internal traffic is encrypted and workloads are authenticated.

## Exercises

1. Compute the time to first byte for a new HTTPS connection at 80 ms RTT with TCP + TLS 1.2, TCP + TLS 1.3 and QUIC.
2. Design certificate rotation for 300 internal services.

## Summary

TLS provides confidentiality, integrity and authentication; TLS 1.3 handshakes in one round trip with forward secrecy, and 0-RTT trades replay safety for latency. Automate certificates, terminate near users, and use mutual TLS, usually through a mesh, to authenticate services.
