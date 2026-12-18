---
level: Senior
priority: critical
summary: One-page revision of Spring Security 7, the filter chain and responses, authentication and the context, password storage costs, CSRF, headers and CORS, JWT validation defaults, OAuth2 with PKCE, authorization and IDOR, multiple chains, testing and hardening.
related: [spring-security/index.md, spring-security/11-spring-security-interview-questions.md, quick-revision/hld/tls-https.md]
refs: [ss-architecture, ss-jwt]
---
# Spring Security revision sheet

Versions: Spring Security 7.2.1, Spring Boot 4.2.1.

## Filter chain

- DelegatingFilterProxy → FilterChainProxy → first matching SecurityFilterChain. Default chain: 16 filters, AuthorizationFilter last.
- Anonymous: browser 302 to /login, API 401 with WWW-Authenticate. Authenticated but not allowed: 403.
- Place custom filters relative to named filters, before AuthorizationFilter.

## Authentication

- ProviderManager → AuthenticationProvider (DaoAuthenticationProvider + UserDetailsService + PasswordEncoder).
- SecurityContextHolder is thread-local; propagate with DelegatingSecurityContext executors.
- Login rotates the session id (ChangeSessionIdAuthenticationStrategy); unknown user and bad password look identical.

## Passwords

- DelegatingPasswordEncoder: `{bcrypt}$2a$10$...`; `{id}` enables upgrade on login.
- Measured: bcrypt 10 = 76 ms, 12 = 294 ms, 13 = 585 ms; PBKDF2 310,000 iterations = 51 ms.
- Bcrypt input over 72 bytes is rejected in 7.x. Argon2 needs BouncyCastle.

## Web

- CSRF on by default; POST without token = 403. Disable only for bearer-token chains; SPAs: `csrf(c -> c.spa())`.
- Default headers: nosniff, X-XSS-Protection 0, no-store, X-Frame-Options DENY; HSTS only over HTTPS; CSP is yours to add.
- CORS: explicit origins, `http.cors()`; browsers only. Logout is POST.

## JWT resource server

- Validates signature (RS256 allow-list), exp and nbf with 60 s skew, issuer from issuer-uri. **Audience is not checked** unless configured.
- Errors: 401 invalid_token, 403 insufficient_scope. Scopes → SCOPE_x; 7.x adds FACTOR_BEARER.
- Short-lived tokens; opaque tokens or denylists for revocation.

## OAuth2

- Authorization code + PKCE + state + nonce; `oauth2Login()` keeps tokens server-side.
- SPAs: backend-for-frontend. Services: client credentials via OAuth2ClientHttpRequestInterceptor; user context via token relay or exchange.

## Authorization

- URL rules first-match, end with anyRequest denied or authenticated.
- `@EnableMethodSecurity`: @PreAuthorize, @PostAuthorize; proxies skip self-invocation; `#param` needs -parameters.
- IDOR: scope queries by owner or tenant, return 404, second-user tests.

## Configuration, testing, hardening

- One chain per client type, specific first; a catch-all before others throws UnreachableFilterChainException.
- Test matrix: anonymous, wrong scope, own resource, other user's resource, missing CSRF, public. `jwt()` skips decoding.
- Lockouts stop brute force, not stuffing: breached-password checks and MFA. Actuator: health only. No secrets in Git.
