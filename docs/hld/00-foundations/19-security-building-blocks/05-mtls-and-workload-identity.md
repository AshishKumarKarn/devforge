---
level: Senior
summary: How mutual TLS authenticates both sides, workload identity with SPIFFE, short-lived certificates and automatic rotation, and how service meshes make mTLS invisible to application code.
objectives:
  - Explain the extra steps mutual TLS adds to a TLS handshake
  - Design workload identity with short-lived, automatically rotated certificates
  - Combine mTLS service identity with user tokens for authorization
related: [hld/00-foundations/18-microservice-data-patterns/04-sidecar-and-service-mesh.md, hld/00-foundations/17-networking-for-designers/index.md, hld/00-foundations/19-security-building-blocks/07-zero-trust-and-tenant-isolation.md]
refs: [rfc8446, spiffe, istio, rfc8705]
---
# Mutual TLS and workload identity

## Why it matters

Inside a data centre, "the request came from the internal network" used to be the identity check. One compromised host then talks to everything. **Mutual TLS** makes every service prove who it is with a certificate on every connection, so the network stops being the trust boundary.

## TLS versus mutual TLS

In ordinary TLS only the **server** presents a certificate. In mTLS the server also asks the **client** for one, and both sides verify the other against a trusted certificate authority (CA).

```mermaid
sequenceDiagram
    participant C as Client service (orders)
    participant S as Server service (payments)
    C->>S: ClientHello (key share, supported ciphers)
    S-->>C: ServerHello, server certificate, CertificateRequest, Finished
    C->>C: verify server certificate chain and identity (payments)
    C->>S: client certificate, CertificateVerify (signature with its private key), Finished
    S->>S: verify client chain and identity (orders) against policy
    C->>S: encrypted application data
```

The **CertificateVerify** message proves the client owns the private key; a copied certificate alone is useless.

## Workload identity

A certificate is only as good as the identity inside it. **SPIFFE** standardises that identity as a URI in the certificate's Subject Alternative Name:

```text
spiffe://prod.example.com/ns/payments/sa/payments-api
```

A SPIFFE implementation (SPIRE, Istio's CA, Linkerd's identity service) issues each workload an **SVID**: a certificate for that URI, after **attesting** the workload (which Kubernetes service account, which node, which image).

```mermaid
flowchart LR
    W["workload starts"] --> AG["node agent attests it: namespace, service account, image"]
    AG --> CA["identity CA signs a 24-hour certificate"]
    CA --> W2["workload uses the certificate for mTLS"]
    W2 -->|"before expiry"| AG
```

### Short-lived certificates

Certificates valid for hours, rotated automatically, remove the two worst problems of PKI:

- **Revocation**: certificate revocation lists and OCSP are slow and often ignored; a certificate that expires tomorrow barely needs revoking.
- **Expiry outages**: a manually renewed yearly certificate eventually expires on a holiday. Automated rotation runs every few hours, so it is tested constantly.

## Service mesh: mTLS without code

A mesh sidecar (Envoy in Istio) or node proxy terminates and originates mTLS for the application, fetches certificates, rotates them and enforces policy:

```yaml
# Istio: payments accepts only the orders service account
apiVersion: security.istio.io/v1
kind: AuthorizationPolicy
metadata: {name: payments-allow-orders, namespace: payments}
spec:
  action: ALLOW
  rules:
    - from:
        - source: {principals: ["cluster.local/ns/orders/sa/orders-api"]}
      to:
        - operation: {methods: ["POST"], paths: ["/v1/charges"]}
```

## Service identity plus user identity

mTLS says **which service** is calling. It says nothing about **which user** the request is for. Carry both:

| Layer | Proves | Mechanism |
|---|---|---|
| Transport | caller is the orders service | mTLS certificate |
| Request | acting for user 42 with scope `payments:create` | OAuth access token (or a token-exchange token) |

Tokens can also be **bound** to the client certificate (RFC 8705): the token contains the certificate's thumbprint, so a stolen token is useless without the private key.

## Pros and cons

- Strong, automatic, per-connection authentication; encryption in transit for free.
- Needs a reliable CA and rotation; the CA becomes critical infrastructure.
- TLS termination at load balancers breaks end-to-end mTLS unless the balancer re-originates it.
- Debugging failed handshakes ("certificate signed by unknown authority") needs good tooling.

## Common mistakes

- Verifying that the client has *a* valid certificate, but not *which* identity it is.
- Year-long certificates renewed by hand.
- Allowing plaintext fallback ("permissive mode") forever after migration.
- Treating mTLS as authorization for user data.

## Interview questions

??? question "How do services authenticate each other in your design?"
    mTLS with workload identities: each service gets a short-lived certificate for a SPIFFE ID after attestation, a mesh or library handles rotation, and authorization policies list which identities may call which endpoints. User context travels separately in a token. **Follow-up:** "What if the CA is down?" Certificates are valid for hours and renewed well before expiry, so a CA outage shorter than the remaining lifetime has no effect; run the CA highly available.

??? question "Why not use API keys between services?"
    Keys are long-lived shared secrets that leak into logs and config, are rarely rotated and do not encrypt traffic. Short-lived certificates bound to attested workloads rotate automatically and cannot be replayed without the private key.

## Summary

mTLS authenticates both ends of every connection. Combined with attested, short-lived workload certificates (SPIFFE), automatic rotation and identity-based policies, it replaces network location as the basis of trust; user identity still travels in tokens.
