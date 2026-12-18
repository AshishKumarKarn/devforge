---
level: Senior
priority: critical
summary: Spring Security interview questions with model answers on the filter chain, authentication, passwords, sessions and CSRF, CORS, JWT resource servers, OAuth2 and OIDC, authorization and IDOR, configuration and testing, plus a design question on securing a multi-tenant platform.
objectives:
  - Answer Spring Security interview questions precisely, with defaults and trade-offs
  - Design the security of a Spring-based platform under follow-up questions
related: [spring-security/index.md, hld/13-security/index.md, spring-boot/10-interview-questions.md]
refs: [ss-architecture, ss-jwt, owasp-api]
---
# Spring Security interview questions

## Architecture

??? question "Explain the Spring Security filter chain."
    DelegatingFilterProxy hands requests to FilterChainProxy, which selects the first matching SecurityFilterChain. Its filters load the security context, write headers, check CSRF, authenticate (form, Basic, bearer token), add an anonymous token, translate security exceptions into 401, redirect or 403, and finally authorize. The default chain has 16 filters in Spring Security 7.

??? question "Where is the current user stored?"
    In the SecurityContext held by SecurityContextHolder, a thread-local by default. Between requests it is saved by a SecurityContextRepository, the HTTP session for logins, nothing for stateless APIs. Other threads need propagation, for example DelegatingSecurityContextExecutorService.

## Authentication and passwords

??? question "How do you store passwords in Spring?"
    The DelegatingPasswordEncoder, bcrypt by default with an {id} prefix so encodings can be upgraded on login; choose the cost from measured time (bcrypt 12 took about 300 ms per check here). Spring Security 7 rejects bcrypt inputs over 72 bytes.

??? question "Why does Spring change the session id at login?"
    Session fixation protection: an attacker who planted a session id in the victim's browser before login must not inherit the authenticated session.

## Web security

??? question "When do you need CSRF protection?"
    Whenever the browser sends credentials automatically, which means cookies. Bearer-token APIs that accept no cookie authentication can disable it; SPAs with cookie sessions use csrf().spa() with the XSRF-TOKEN cookie and header.

??? question "Why does my API call fail with a CORS error while Postman works?"
    CORS is enforced by browsers. The preflight or response lacked Access-Control-Allow-Origin for the page's origin. Configure an explicit CorsConfigurationSource and enable http.cors(); never reflect arbitrary origins with credentials.

## Tokens and OAuth2

??? question "What does Spring's resource server validate by default, and what must you add?"
    Signature with an allow-listed algorithm (RS256 in Boot), expiry and not-before with 60 seconds of skew, and the issuer when configured from issuer-uri. Audience is not checked unless configured; add it so tokens for other APIs are rejected.

??? question "Describe the authorization code flow with PKCE."
    The client redirects to the authorization server with state, nonce and a code challenge; the user logs in; the server redirects back with a code; the client exchanges the code with its credentials and the code verifier; it validates the ID token and creates a session. State stops login CSRF, PKCE makes stolen codes useless, nonce binds the ID token.

## Authorization

??? question "How do you prevent IDOR?"
    Check the specific object, not just the operation: scope queries by owner or tenant, use @PostAuthorize or policy beans for ownership, return 404 for objects the caller may not see, and test every id-taking endpoint with a second user.

??? question "@PreAuthorize does not work on one method. Why?"
    Method security uses proxies: self-invocation from the same class, private or final methods, or objects not created by Spring bypass it. Also check @EnableMethodSecurity and, for #param references, compilation with -parameters.

## Design question: multi-tenant SaaS

??? question "Secure a multi-tenant B2B platform with a web app, a public API and internal services."
    An identity provider (OIDC) with tenant-aware users and MFA for admins. The web app is a backend-for-frontend with oauth2Login, session cookies, CSRF and a CSP. The public API is a resource server validating issuer, audience and a tenant claim, with scopes per client and per-tenant rate limits at the gateway. Internal services use client credentials (or token exchange to carry the user) and mTLS in the mesh. Every query is scoped by tenant through a mandatory repository filter; object checks and second-user and second-tenant tests on all id-taking endpoints; audit logs of admin actions; secrets in a vault.

```mermaid
flowchart LR
    U["users"] --> BFF["web BFF, oauth2Login, session cookie"]
    P["partner apps"] --> GW["API gateway, rate limits per tenant"]
    BFF --> API["resource servers, JWT issuer and audience and tenant"]
    GW --> API
    API --> S["internal services, client credentials or token exchange, mTLS"]
    IDP["OIDC provider, MFA"] -.-> BFF
    IDP -.-> API
```

Follow-ups: how a tenant admin's permissions are bounded to their tenant (tenant claim plus role, checked on every object), how to revoke a compromised partner token quickly (short lifetimes, client disablement, introspection for high-risk scopes), and how to prove isolation (automated cross-tenant tests).

## Summary

Know the chain and where the context lives, password storage and session fixation, when CSRF and CORS apply, what the resource server validates (and that audience is opt-in), the code flow with PKCE, and object-level authorization with second-user tests.
