---
level: Intermediate
priority: critical
objectives:
  - Separate authentication, authorization and session handling
  - Walk through OAuth 2.0 authorization code flow with PKCE and OpenID Connect
  - Choose between JWTs and opaque tokens
related: [hld/13-security/api-and-data.md, hld/03-networking/index.md, hld/10-microservices/communication-deployment.md, hld/00-foundations/19-security-building-blocks/index.md]
refs: [rfc6749, rfc9700, rfc7636, rfc7519, rfc8725, oidc, owasp-tm]
---
# Authentication and authorization

!!! tip "Build it in Spring"
    The [Spring Security course](../../spring-security/index.md) applies this chapter with Spring Security 7: the filter chain, passwords, CSRF and CORS, JWT resource servers, OAuth2 with PKCE, object-level authorization and testing, all observed in-process.

## Why architects need this

Security added later means rebuilding trust boundaries. The decisive questions are architectural: where does trust end, who proves what to whom, and what happens if one part is taken over?

- **Authentication (AuthN)**: who are you? Failure: 401.
- **Authorization (AuthZ)**: what may you do? Failure: 403.

## Sessions or tokens

| | Server-side session | Self-contained token (JWT) |
|---|---|---|
| Content | random ID, data on the server | signed claims in the token |
| Verification | lookup | signature, local |
| **Revocation** | immediately | only at expiry, or with extra effort |
| Scaling | shared store | no state |
| Suits | web applications | between services, short lived |

## OAuth 2.0 and OpenID Connect

OAuth solves **delegation**: an application may access resources for a user without knowing their password. It is *not* a login protocol. **OpenID Connect** adds identity: the **ID token** states who logged in.

```mermaid
sequenceDiagram
    participant U as User in browser
    participant A as Application
    participant I as Authorization server
    participant R as API
    A->>A: create random code_verifier, hash it to code_challenge
    A->>U: redirect to /authorize with code_challenge, state
    U->>I: log in, consent
    I->>U: redirect back with code, state
    U->>A: code, state
    A->>A: compare state
    A->>I: /token with code and code_verifier
    I->>I: hash verifier, compare with challenge
    I-->>A: access token, refresh token, ID token
    A->>R: request with access token
    R->>R: check signature, issuer, audience, expiry, scope
    R-->>A: data
```

**Why the detour with a code?** The browser is an insecure channel: the URL appears in histories and logs. So only a short-lived, single-use code passes through it, and the tokens come through the direct channel.

**PKCE**: if someone intercepts the code, they lack the `code_verifier`. Originally for mobile apps, now recommended for **all** clients (RFC 9700). **state** protects against CSRF, and `nonce` binds the ID token to the login.

| Situation | Flow |
|---|---|
| Web, mobile, single-page app | authorization code with PKCE |
| Service to service, no user | client credentials |
| TV, command line | device authorization |
| ~~Implicit~~, ~~password grant~~ | no longer use |

### Token types

| | For whom | Life |
|---|---|---|
| ID token | the *application* | minutes; **not** for calling APIs |
| Access token | the *API* | 5 to 15 minutes |
| Refresh token | authorization server only | days; rotate on use, detect re-use |

## JWT

`header.payload.signature`, base64url encoded. The content is **signed, not encrypted**: anyone can read it.

Verification, complete: signature with a key of the expected issuer; algorithm from an **allow list** (never trust the header, see `alg: none` and RS256/HS256 confusion); `iss`, `aud`, `exp`, `nbf`. A missing `aud` check permits using another service's token with yours.

**Revocation**: short life plus refresh; a block list of `jti` until expiry; a `token_version` per user. Keys are distributed through JWKS with a `kid`, so you can rotate: publish new, sign with new, remove old once all old tokens have expired.

**Storage in the browser.** `localStorage` can be read by any XSS. Better a `HttpOnly; Secure; SameSite` cookie, ideally through a BFF that keeps tokens on the server.

## Authorization models

| Model | Rule | Suits |
|---|---|---|
| **RBAC** | user → role → permission | internal applications; risk of role explosion |
| **ABAC** | condition on attributes: "department is the same and amount below 1,000" | fine-grained rules |
| **ReBAC** | relationships: "editor of the folder that contains the document" | sharing, as with files |

Separate **decision** and **enforcement**: central policy (e.g. OPA, or a Zanzibar-like service), checked in the service itself. The gateway can check roughly (token valid, scope present), but only the service knows whether order 91 belongs to this user.

!!! danger "The most common API vulnerability"
    `GET /orders/92` returns someone else's order, because only the login was checked. OWASP calls it *Broken Object Level Authorization* and lists it first. Check **every** object access, preferably in the query: `WHERE id = ? AND customer_id = ?`.

## Service identities

No shared API keys in configuration files. Use workload identity from the platform (IAM roles, SPIFFE, Kubernetes service accounts) with short-lived credentials. When a service acts for a user, pass on both identities or exchange the token for a narrower one.

## Interview questions

??? question "Why is OAuth alone not login?"
    An access token proves that someone granted access, not *who* is present and *for which application* it was issued. A malicious app could present a token obtained elsewhere. OIDC's ID token has audience, issuer and nonce.

??? question "How do you log out a user on all devices at once?"
    Revoke all refresh tokens and raise `token_version`. Access tokens remain valid until expiry, so keep them short, or check a block list for sensitive operations. With server sessions: delete them. State the trade-off: immediate effect needs a lookup.

??? question "Where do you check authorization in a microservice system?"
    In several layers: gateway (token valid, coarse scope), service (object and business rule), database (row-level security as a last line for multi-tenancy). Never only at the gateway, since then every internal path is open.

## Exercises

1. Find all endpoints with an ID in the path in one service. Which of them check ownership?
2. Plan a key rotation for JWTs with zero failed requests.

## Summary

Code flow with PKCE for users, client credentials for services. Access tokens short and fully verified. Check permission for every object, inside the service.
