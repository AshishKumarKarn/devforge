---
level: Intermediate
priority: critical
summary: Server-side sessions versus self-contained tokens, refresh token rotation, cookie flags, CSRF, revocation and where each design fits.
objectives:
  - Compare server-side sessions and self-contained tokens on revocation, scale and latency
  - Design access and refresh tokens with rotation and reuse detection
  - Protect browser sessions against theft and cross-site request forgery
related: [hld/13-security/index.md, hld/00-foundations/19-security-building-blocks/03-jwt-internals.md, hld/00-foundations/19-security-building-blocks/02-oauth2-and-oidc.md]
refs: [owasp-session, owasp-csrf, rfc6265, rfc9700, owasp-pwstorage]
---
# Sessions and tokens

## Why it matters

After a user proves who they are once (password, passkey, SSO), every later request needs a cheap way to say "it is still me". There are two families of answers, and the choice decides how fast you can **log someone out**, how much state your servers keep, and what an attacker gets by stealing one value.

## Server-side sessions

The server creates a random **session id** (at least 128 bits from a cryptographic generator), stores `id -> {user, expiry, roles}` in a session store, and sends the id in a cookie.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as App server
    participant S as Session store
    B->>A: POST /login (credentials)
    A->>S: create session id -> user 42, expires 30 min
    A-->>B: Set-Cookie sid=random, HttpOnly, Secure, SameSite=Lax
    B->>A: GET /orders (cookie sid)
    A->>S: lookup sid
    S-->>A: user 42
    A-->>B: orders of user 42
```

- **Revocation is instant**: delete the entry.
- The id means nothing on its own; stealing the database of hashed ids gives nothing useful if you store a hash of the id.
- Every request costs one lookup. With Redis that is a sub-millisecond network hop, which is rarely the real problem; availability of the store is.

## Self-contained tokens

The server signs a token that **carries the claims** (user, roles, expiry). Any service with the verification key can check it without a lookup. A [JWT](03-jwt-internals.md) is the usual format.

- **No lookup**, so it scales across services and regions with no shared store.
- **Revocation is hard**: a valid signature stays valid until expiry. You must keep tokens short-lived or add a deny list, which reintroduces a lookup.
- Claims go stale: a role removed at 10:00 is still in a token issued at 09:58.

## Access and refresh tokens

The standard compromise: a short-lived **access token** (5 to 15 minutes) that services verify locally, and a long-lived **refresh token** that only the authorization server accepts, stored server-side so it can be revoked.

```mermaid
sequenceDiagram
    participant C as Client
    participant AS as Auth server
    participant API as API
    C->>API: request with access token (valid 10 min)
    API-->>C: 200
    Note over C,API: 10 minutes later
    C->>API: request with expired access token
    API-->>C: 401 token expired
    C->>AS: refresh token R1
    AS-->>C: new access token and new refresh token R2 (R1 invalidated)
    C->>API: request with new access token
```

**Rotation with reuse detection**: each refresh returns a new refresh token and invalidates the old one. If an old token is presented again, two parties hold it, so one is an attacker: revoke the whole token family and force a login. RFC 9700 recommends rotation or sender-constrained tokens for public clients.

## Browser specifics

| Cookie attribute | Protects against |
|---|---|
| `HttpOnly` | JavaScript (and therefore XSS) reading the cookie |
| `Secure` | sending the cookie over plain HTTP |
| `SameSite=Lax` or `Strict` | the browser attaching the cookie to cross-site requests (most CSRF) |
| `__Host-` prefix | subdomains setting or overwriting the cookie |

**Cross-site request forgery (CSRF)**: a malicious page makes the browser send a request to your site with the user's cookie attached. Defences: `SameSite`, a synchronizer or double-submit token for state-changing requests, and checking `Origin`. Tokens kept in JavaScript memory and sent in an `Authorization` header are not sent automatically, so they are immune to CSRF but exposed to XSS. A common modern design for single-page apps is the **backend for frontend** (BFF): the browser holds only an `HttpOnly` session cookie, and a server-side component holds the OAuth tokens.

## Choosing

| Need | Choose |
|---|---|
| Classic web app, one backend | server-side session in a cookie |
| Many services verifying identity | short-lived access token plus revocable refresh token |
| Instant logout or account lock is a hard requirement | sessions, or tokens plus a deny-list check on sensitive paths |
| Mobile and third-party clients | OAuth2 tokens ([next page](02-oauth2-and-oidc.md)) |

## Common mistakes

- Long-lived JWTs (days) with no way to revoke them.
- Storing tokens in `localStorage`, where any XSS can read them.
- Session ids that are predictable or not rotated after login (session fixation).
- Forgetting to invalidate sessions on password change.
- Storing passwords with a fast hash; use Argon2id, scrypt or bcrypt.

## Interview questions

??? question "How do you log out a user everywhere when you use JWTs?"
    Keep access tokens short-lived, store refresh tokens server-side and revoke them all for the user, and optionally keep a deny list (or a per-user "tokens issued before" timestamp) that the gateway checks. Within the access-token lifetime, a stolen token still works unless that check exists. **Follow-up:** "Why not make access tokens 24 hours?" Because the revocation gap becomes 24 hours.

??? question "Session cookies or tokens for a single-page app?"
    A BFF with an `HttpOnly`, `SameSite` session cookie keeps tokens away from JavaScript, so XSS cannot steal them; the BFF calls APIs with OAuth tokens. Tokens in the browser are simpler but rely entirely on preventing XSS.

??? question "What is refresh token reuse detection?"
    Each refresh rotates the token. A previously used refresh token appearing again means it was copied; the server revokes the entire chain, logging out both the attacker and the user.

## Summary

Sessions give instant revocation for one lookup per request; tokens remove the lookup but make revocation a matter of expiry. Combine short access tokens with rotated, revocable refresh tokens, protect browser cookies with `HttpOnly`, `Secure` and `SameSite`, and keep tokens out of reach of JavaScript where you can.
