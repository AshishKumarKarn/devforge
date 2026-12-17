---
level: Senior
summary: Sessions and tokens, OAuth2 and OIDC, JWT internals, authorization models, mTLS and workload identity, secrets and envelope encryption, zero trust and tenant isolation, and abuse protection.
objectives:
  - Navigate the security building blocks that appear in every system design
---
# Security building blocks

Security questions in system design interviews rarely ask you to break cryptography. They ask **who is calling, what they may do, how you know, and what happens when a secret leaks**. This group answers those questions one mechanism at a time. The chapter [Security](../../13-security/index.md) gives the architectural overview; these pages go one level deeper, with protocol flows, failure modes and small runnable programs.

```mermaid
flowchart LR
    U["user or service"] -->|"who are you?"| AN["authentication: sessions, tokens, OIDC, mTLS"]
    AN -->|"what may you do?"| AZ["authorization: RBAC, ABAC, ReBAC"]
    AZ --> D["data: encryption, keys, secrets"]
    D --> I["isolation: zero trust, tenants"]
    I --> AB["abuse: rate limits, bots, replay"]
```

A useful order: authentication (pages 1 to 3), authorization (4), service identity (5), protecting data (6), then the architecture that ties them together (7) and protection against misuse by authenticated or anonymous callers (8).

<!-- topic-map -->
