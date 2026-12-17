---
level: Senior
objectives:
  - Protect APIs against the most frequent attacks
  - Design encryption and secrets management
  - Model threats and secure a multi-tenant system
prereqs: [hld/13-security/index.md]
related: [hld/04-load-balancing/rate-limiting.md, hld/14-famous-system-designs/payment-gateway.md, hld/00-foundations/19-security-building-blocks/06-secrets-and-envelope-encryption.md]
refs: [owasp-api, owasp-tm, owasp-secrets, owasp-ssrf, rfc8446, pci, stripe-idem]
---
# API security, encryption and secrets

## Why defence in depth

Every single protective measure fails at some point: a library has a hole, a key leaks, someone clicks. So the question is not "Is it secure?" but "**What can an attacker reach after the first layer has fallen?**"

```mermaid
flowchart LR
    E["edge: DDoS protection, WAF"] --> G["gateway: TLS, token, limits"] --> S["service: validation, object rights"] --> D["data: encryption, least privilege"] --> A["audit, detection"]
```

**Zero trust**: network location gives no permission. Each call is authenticated, even inside.

## Threat modelling in one hour

Draw the data flows and mark trust boundaries. At each crossing ask using **STRIDE**:

| Threat | Question | Typical remedy |
|---|---|---|
| Spoofing | can someone pretend to be another? | strong authentication, mTLS |
| Tampering | can data be altered? | signatures, TLS, constraints |
| Repudiation | can someone deny it? | audit log, append-only |
| Information disclosure | can data leak? | encryption, minimization |
| Denial of service | can it be overloaded? | limits, quotas |
| Elevation of privilege | can someone gain rights? | least privilege, object checks |

## Frequent API vulnerabilities

| Vulnerability | Example | Protection |
|---|---|---|
| Object level authorization | other people's ID in the path | check ownership in the query |
| Property level | `PATCH {"role":"admin"}` is accepted | explicit request types, allow list |
| Excessive data | the whole entity as JSON | response types per use |
| Resource consumption | `?limit=1000000` | upper bounds, cost-based limits |
| Injection | SQL built from strings | parameters, always |
| **SSRF** | "load image from URL": `http://169.254.169.254/` | allow list, block internal addresses *after* name resolution, egress proxy |
| Replay | intercepted webhook sent again | signature with timestamp, short window, ID |

### Webhook signature

Sign `timestamp + "." + body` with HMAC-SHA-256. The recipient compares in **constant time** (`MessageDigest.isEqual`) and rejects times older than five minutes. Sign the *raw bytes*, since parsed and re-serialized JSON may differ.

## Encryption

**In transit**: TLS 1.2 or higher, preferably 1.3, inside as well.

**At rest**, by threat:

| Level | Protects against | Not against |
|---|---|---|
| Disk, volume | stolen disks | anyone with database access |
| Database, tablespace | access to files, backups | SQL access |
| **Field in the application** | database administrators, SQL injection, dumps | a compromised application |

### Envelope encryption

```mermaid
flowchart LR
    K["KMS: master key, never leaves"] -->|"wraps"| D["data key"]
    D -->|"AES-256-GCM"| C["ciphertext"]
    C --> ST["stored: ciphertext, nonce, wrapped data key, key id"]
    D --> ST
```

The KMS encrypts only small data keys, so large data stays local, and rotating the master key requires only re-wrapping the data keys. One data key per tenant enables deletion by destroying the key.

Use authenticated encryption (AES-GCM), **never reuse a nonce** with the same key, and do not invent your own schemes. Searching on encrypted fields: store an additional HMAC for equality.

**Passwords** are *hashed*, not encrypted: Argon2id, or bcrypt, with a salt per user and deliberately slow.

## Secrets

Not in the repository, not in images, not in logs. A secrets manager (Vault, AWS Secrets Manager) with access by workload identity, audit and rotation. Best are **dynamic** secrets: database credentials valid for one hour. Rotation without an outage needs two valid values at the same time. If a secret has reached Git, rotate it; deleting the commit does not suffice.

## Multi-tenancy

| Model | Isolation | Cost | Danger |
|---|---|---|---|
| Shared tables with `tenant_id` | weak | low | one forgotten `WHERE` |
| Schema per tenant | medium | medium | thousands of schemas, migrations |
| Database or cell per tenant | strong | high | operations |

With shared tables, enforce the filter centrally: PostgreSQL row-level security, with the tenant taken from the verified token and never from a request parameter. Include the tenant in **cache keys**; forgetting this is a classic leak.

## Privacy

Collect less, keep for a limited time, classify. Deletion must reach copies, caches, search, logs, events and backups. Draw this path *before* the first request arrives. For card data: do not touch it; use the provider's tokenization and reduce PCI DSS scope.

## Engineering scenario

A cached endpoint `/api/me/invoices` used the path as key. At the CDN, a new rule cached all `GET` responses for 60 s. For 11 minutes, customers saw the invoices of others. Several layers could have prevented it: `Cache-Control: private, no-store` on personal responses, caching only for explicitly allowed paths, an automated test with two users. All three were introduced.

## Interview questions

??? question "How do you protect a file upload feature?"
    Presigned URL directly to object storage, limited size, type and duration; separate bucket without execution; check content rather than file name; malware scan before release; delivery from a separate domain with `Content-Disposition`; process images in an isolated environment.

??? question "How do you store credit cards?"
    Best not at all: the provider's hosted fields or tokens. If you must: separate network segment, tokenization service as the only place with the number, HSM or KMS, strict access, audit. The CVV is never stored after authorization.

??? question "An API key appeared on GitHub. What are your steps?"
    Revoke or rotate **immediately**, then investigate: access logs since publication, affected data, possibly notification duties. Then prevention: secret scanning before commit, short-lived credentials, minimal rights per key.

## Exercises

1. Carry out STRIDE for the password reset function. At least eight threats.
2. Design webhook signing with key rotation, without rejecting valid messages.

## Summary

Assume that layers fall. Check objects and properties, limit resources, wrap data keys, rotate secrets, enforce tenancy centrally. Design deletion from the start.
