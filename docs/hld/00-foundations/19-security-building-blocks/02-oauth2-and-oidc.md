---
level: Senior
priority: critical
summary: OAuth2 roles and grants, authorization code with PKCE step by step (with a runnable PKCE program), client credentials, token exchange, and how OpenID Connect adds identity.
objectives:
  - Walk through the authorization code flow with PKCE and explain what each step defends against
  - Choose the right grant for users, services and devices
  - Distinguish an ID token from an access token
related: [hld/13-security/index.md, hld/00-foundations/19-security-building-blocks/01-sessions-and-tokens.md, hld/00-foundations/19-security-building-blocks/03-jwt-internals.md]
refs: [rfc6749, rfc7636, rfc9700, oidc, rfc8693, rfc8628]
---
# OAuth2 and OpenID Connect

## Why it matters

OAuth2 answers "may this **application** act on this user's behalf, for this purpose?" without giving the application the user's password. OpenID Connect (OIDC) is a thin layer on top that answers "**who** is the user?". Almost every login button, API platform and service-to-service setup uses one or both.

## Roles

| Role | Example |
|---|---|
| Resource owner | the user |
| Client | the mobile app or web app asking for access |
| Authorization server | Okta, Keycloak, Entra ID, your own IdP |
| Resource server | the API that accepts access tokens |

## Authorization code with PKCE

The default for any client with a user, including single-page and mobile apps.

```mermaid
sequenceDiagram
    participant U as User browser
    participant C as Client app
    participant AS as Authorization server
    participant RS as API
    C->>C: create code_verifier (random) and code_challenge = SHA-256(verifier)
    C->>U: redirect to /authorize?client_id, redirect_uri, scope, state, code_challenge
    U->>AS: user logs in and consents
    AS-->>U: redirect to redirect_uri?code=abc&state=...
    U->>C: code and state
    C->>C: check state matches
    C->>AS: POST /token with code and code_verifier
    AS->>AS: SHA-256(verifier) equals stored challenge?
    AS-->>C: access token, refresh token, ID token
    C->>RS: API call with access token
```

What each piece defends against:

- **`state`**: a random value bound to the browser session, so an attacker cannot inject their own authorization code into your login (CSRF on the redirect).
- **The code is short-lived and single-use**, and it travels through the browser, which is a leaky channel (history, logs, malicious apps registered for the same redirect scheme).
- **PKCE**: an attacker who intercepts the code cannot redeem it, because only the real client knows the `code_verifier` whose hash was sent at the start.
- **Exact redirect URI matching** stops codes being sent to an attacker's URL.

PKCE uses `S256`: the challenge is the Base64url-encoded SHA-256 of the verifier. This program reproduces the test vector from RFC 7636, Appendix B:

```java title="Pkce.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;

public class Pkce {
    static String challenge(String verifier) throws Exception {
        byte[] hash = MessageDigest.getInstance("SHA-256").digest(verifier.getBytes(StandardCharsets.US_ASCII));
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash);
    }

    public static void main(String[] args) throws Exception {
        String verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"; // RFC 7636 example
        String sent = challenge(verifier);
        System.out.println("code_challenge   = " + sent);
        // At /token the server recomputes the challenge from what the client sends.
        System.out.println("real client      -> " + (challenge(verifier).equals(sent) ? "token issued" : "rejected"));
        System.out.println("attacker guesses -> " + (challenge("stolen-code-but-no-verifier").equals(sent) ? "token issued" : "rejected"));
    }
}
```

```text title="Output"
code_challenge   = E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM
real client      -> token issued
attacker guesses -> rejected
```

## Other grants

| Grant | Use it for | Notes |
|---|---|---|
| Authorization code + PKCE | any user-facing app | the default |
| Client credentials | service to service, no user | the client authenticates with a secret, a private-key JWT or mTLS |
| Device authorization (RFC 8628) | TVs, CLIs | user approves on a second device with a short code |
| Refresh token | renewing access without the user | rotate for public clients |
| Token exchange (RFC 8693) | a service calling another on behalf of a user | swap a token for a narrower one with a new audience |
| ~~Implicit~~, ~~password~~ | nothing | deprecated by RFC 9700 |

## OpenID Connect

OIDC adds:

- the `openid` scope;
- an **ID token**, a JWT about the authentication event (`sub`, `iss`, `aud` = the client, `exp`, `nonce`, `auth_time`);
- a `/userinfo` endpoint and discovery (`/.well-known/openid-configuration`) that publishes endpoints and signing keys (JWKS).

| | ID token | Access token |
|---|---|---|
| Audience | the **client** | the **API** |
| Purpose | tell the client who logged in | let the API authorize a request |
| Who should read it | the client | the API (to the client it is opaque) |

The classic mistake is sending the ID token to an API as if it were an access token. The API must check that the `aud` claim names *itself*.

## Scopes versus permissions

Scopes limit what the **client** may do on the user's behalf (`orders:read`). They are not the user's permissions: a user who is not an admin does not become one because the client asked for an admin scope. The API checks both: the token's scopes and the user's own rights ([authorization models](04-authorization-models.md)).

## Common mistakes

- Using the implicit flow or putting tokens in URLs.
- Loose redirect URI matching (prefix or wildcard).
- Not validating `state` or `nonce`.
- Accepting tokens without checking `iss`, `aud` and `exp`.
- Giving every internal service a long-lived client secret shared across environments.

## Interview questions

??? question "Why does a single-page app need PKCE if it already uses HTTPS?"
    The authorization code travels through the browser and can leak through history, logs, referrers or a malicious app registered for the same redirect. A public client has no secret to prove it is the real client, so PKCE provides a one-time proof: only the party that created the verifier can redeem the code. **Follow-up:** "Do confidential clients need it?" RFC 9700 recommends PKCE for them too; it also protects against code injection.

??? question "How does service A call service B on behalf of a user?"
    Either forward the user's access token when B is in its audience, or better, use token exchange: A swaps the user's token for one whose audience is B and whose scopes are narrower. B then sees both the user and the calling service. For calls with no user, use client credentials.

??? question "What is the difference between OAuth2 and OIDC?"
    OAuth2 is delegated authorization: an access token for an API. OIDC adds authentication: an ID token that tells the client who the user is, plus discovery and userinfo.

## Summary

Use the authorization code flow with PKCE for anything with a user, client credentials for services, and token exchange to call downstream services on a user's behalf. OIDC adds an ID token for the client; access tokens are for APIs, which must check issuer, audience, expiry and scopes.
