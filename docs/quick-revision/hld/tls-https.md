---
level: Senior
priority: critical
objectives:
  - Explain step by step how HTTPS sets up a secure connection with TLS 1.3
  - Explain how a browser decides to trust a certificate
  - Recall the design choices TLS drives (termination, mTLS, round trips) and its common failures
related: [hld/00-foundations/17-networking-for-designers/02-tls-and-https.md, hld/00-foundations/19-security-building-blocks/05-mtls-and-workload-identity.md, hld/00-foundations/17-networking-for-designers/03-http-versions.md, hld/13-security/api-and-data.md]
refs: [rfc8446, rfc5280, rfc6066, rfc7301, rfc6797, rfc8996, cabforum-sc081, letsencrypt-ocsp, rfc9110]
---
# TLS and HTTPS in eight minutes

## SSL, TLS and HTTPS

- **HTTPS** = HTTP sent inside a **TLS** connection (default port 443).
- **SSL** is the old name. SSL 2.0 and 3.0 are broken and prohibited; TLS 1.0 and 1.1 are deprecated (RFC 8996). Use **TLS 1.3**, with TLS 1.2 only for old clients. "SSL certificate" in everyday speech means a TLS certificate.

| TLS gives | How |
|---|---|
| **Confidentiality** | symmetric encryption (AES-GCM or ChaCha20-Poly1305) with keys agreed per connection |
| **Integrity** | authenticated encryption: any modified byte fails the check |
| **Server authentication** | a certificate signed by a trusted CA, plus a signature proving the server holds the private key |

**Core idea:** asymmetric cryptography is slow, so it is used only to **authenticate** the server and **agree on keys** (ECDHE). All data then flows with fast **symmetric** keys derived from that agreement.

## The HTTPS connection, step by step (TLS 1.3)

```mermaid
sequenceDiagram
    participant C as Browser
    participant S as Server
    Note over C,S: 0. DNS lookup, then TCP handshake (1 RTT)
    C->>S: 1. ClientHello: TLS versions, cipher suites, key share (ECDHE public value), SNI host name, ALPN h2/http1.1
    S-->>C: 2. ServerHello: chosen suite + server key share
    Note over C,S: both compute the same shared secret, derive handshake keys
    S-->>C: 3. Encrypted: Certificate chain, CertificateVerify (signature), Finished
    Note over C: 4. verify chain to a trusted root, host name, dates, signature
    C->>S: 5. Finished + first HTTP request (encrypted with application keys)
    S-->>C: 6. HTTP response (encrypted)
```

1. **ClientHello**: the client lists what it supports and **guesses** the key-exchange group (usually X25519, increasingly a hybrid post-quantum group), sending its key share up front. **SNI** names the host, so one IP can serve many certificates. **ALPN** negotiates HTTP/2 or HTTP/1.1.
2. **ServerHello**: the server picks the cipher suite and sends its own key share. Each side combines its private value with the other's public value (**Diffie-Hellman**) and gets the same secret without ever sending it.
3. Everything after ServerHello is **encrypted**. The server sends its certificate chain, a **CertificateVerify** signature over the handshake (proves it owns the certificate's private key), and **Finished** (a MAC over the whole handshake, so tampering with the negotiation is detected).
4. The client **validates the certificate** (next section). Any failure aborts the connection.
5. The client sends **Finished** and immediately its first HTTP request.
6. Data flows in encrypted **records**; keys come from the shared secret via HKDF.

**Cost:** TLS 1.3 needs **1 round trip** (TLS 1.2 needed 2). Total before the first response byte: TCP 1 + TLS 1 + request 1 = **3 RTT**; HTTP/3 over QUIC combines transport and TLS: **2 RTT**.

## TLS 1.2 versus 1.3

| | TLS 1.2 | TLS 1.3 |
|---|---|---|
| Handshake | 2 RTT | 1 RTT (0-RTT on resumption) |
| Key exchange | RSA key transport or (EC)DHE | **ephemeral (EC)DHE only** |
| Forward secrecy | optional (none with RSA key exchange) | always |
| Certificate | sent in clear | encrypted |
| Cipher suites | many, some weak (CBC, RC4, SHA-1) | five, all AEAD |

**Forward secrecy:** keys are ephemeral per connection, so stealing the server's private key later does not decrypt recorded traffic.

## How the client trusts the certificate

A certificate (X.509) binds a **public key** to **names** (Subject Alternative Names, e.g. `api.example.com`, `*.example.com`), signed by a **certificate authority**.

The client checks:

1. **Chain of trust**: server certificate → intermediate(s) → a **root** in the OS or browser trust store. The server must send the intermediates.
2. **Signatures** along the chain are valid.
3. **Host name** matches a SAN entry.
4. **Validity dates** (not expired, not yet valid).
5. **Key usage** allows TLS server authentication.
6. **Revocation**: CRLs (browsers push compact CRL sets) or OCSP stapling. Let's Encrypt shut down OCSP in 2025 in favour of CRLs.
7. **Certificate Transparency**: browsers require proof that the certificate is publicly logged.

**Lifetimes are shrinking** (CA/Browser Forum ballot SC-081): 398 days → 200 days (March 2026) → 100 (2027) → **47 days (March 2029)**. Manual renewal no longer works; automate with **ACME** (Let's Encrypt, cloud certificate managers).

## Speed-ups and hardening

| Feature | What it does | Watch out |
|---|---|---|
| Session resumption (PSK) | skip certificate exchange on reconnect | ticket key rotation |
| **0-RTT** early data | request in the first flight on resumption | **replayable**: only idempotent requests, or disable |
| Keep-alive, HTTP/2, HTTP/3 | reuse one connection for many requests | connection pooling in clients |
| **HSTS** header | browser always uses HTTPS for the domain | `Strict-Transport-Security: max-age=...; includeSubDomains`, consider preload |
| Edge termination (CDN) | handshake close to the user: fewer ms per RTT | the CDN sees plaintext |
| OCSP stapling | server attaches revocation status | where OCSP is still used |

## Design choices in system design

| Where to terminate | Pros | Cons |
|---|---|---|
| Load balancer, plain HTTP inside | simple, L7 routing | unencrypted internal traffic, often non-compliant |
| Load balancer, **re-encrypt** to services | L7 routing + encryption in transit | certificates on both hops |
| **Passthrough** (L4) to the service | end-to-end, the service holds the key | no L7 routing at the balancer |
| **mTLS** between services | both sides authenticated: zero trust | certificate issuance and rotation per workload, usually a service mesh (SPIFFE) |

**mTLS**: the server also requests a client certificate (CertificateRequest), and the client sends Certificate + CertificateVerify. It authenticates **workloads**, not users; users still use tokens (OAuth/OIDC).

## Common failures

| Symptom | Usual cause |
|---|---|
| Whole site down at once | **expired certificate**; no automation or expiry alerts |
| Works in browsers, fails in Java/curl/mobile | server does not send the **intermediate** certificate (browsers sometimes fetch it themselves) |
| `PKIX path building failed` (Java) | CA missing from the JVM trust store, or a corporate proxy re-signing traffic |
| Host name mismatch | certificate lacks the SAN, wrong SNI, or connecting by IP |
| Handshake failure after an upgrade | protocol or cipher mismatch with an old client or server |
| Slow first requests | new TLS connection per request: no keep-alive or pooling |

## Rapid-fire questions

??? question "Walk me through what happens when you type https://example.com."
    DNS resolves the name; TCP handshake; TLS ClientHello with key share, SNI and ALPN; ServerHello with key share; both derive keys by ECDHE; server sends encrypted certificate, signature and Finished; browser validates the chain, host name and dates; browser sends Finished and the HTTP request; encrypted response. Three round trips before the first byte with TCP and TLS 1.3.

??? question "If asymmetric encryption is secure, why not encrypt everything with it?"
    It is orders of magnitude slower and limited in message size. TLS uses it only to authenticate and agree on keys, then switches to symmetric AEAD encryption.

??? question "How does the client know it is talking to the real server and not a man in the middle?"
    The certificate chains to a trusted root and names the host, and CertificateVerify proves the server holds that certificate's private key. An attacker can copy the certificate but cannot produce the signature.

??? question "What is forward secrecy and why does TLS 1.3 require it?"
    Session keys come from ephemeral Diffie-Hellman values discarded after the connection, so a later leak of the server's long-term key cannot decrypt recorded traffic. TLS 1.3 removed RSA key transport, which lacked this.

??? question "Why is 0-RTT dangerous?"
    Early data has no protection against replay: an attacker can resend it. Allow it only for idempotent requests, or turn it off.

??? question "Where would you terminate TLS in a microservices system?"
    At the edge or load balancer for L7 routing, then re-encrypt or use mTLS through a service mesh inside, so internal traffic is encrypted and workloads are authenticated. **Follow-up:** "Cost?" Certificate automation and some CPU and latency per hop, usually small with connection reuse.

Details, the Java client and an outage scenario: [TLS and HTTPS](../../hld/00-foundations/17-networking-for-designers/02-tls-and-https.md).
