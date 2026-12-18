---
level: Senior
summary: Sessions, CSRF and CORS in Spring Security 7, why CSRF protection exists and when it can be disabled, the security headers observed on every response, HSTS only over HTTPS, SameSite cookies, CORS preflight in a commented sequence diagram, and the configuration for single-page applications.
objectives:
  - Decide when CSRF protection is needed and configure it for browsers and SPAs
  - Configure CORS correctly instead of disabling security to make it work
  - Explain each default security header
related: [spring-security/02-authentication-and-the-security-context.md, spring-security/05-jwt-resource-servers.md, hld/00-foundations/19-security-building-blocks/01-sessions-and-tokens.md]
refs: [ss-csrf, ss-headers, ss-cors, owasp-csrf, rfc6265]
---
# Sessions, CSRF, headers and CORS

!!! tip "Go deeper"
    The [JavaScript, React and Angular course](../frontend/index.md) shows the browser side: a CORS preflight run against a JDK server, XSS and CSP, and the backend-for-frontend pattern with Spring.

## Why CSRF protection exists

A browser attaches cookies to every request to a site, including requests triggered by **another** site. If you are logged in to your bank, a malicious page can submit a hidden form to `bank.example/transfer` and your session cookie goes with it. CSRF protection requires a secret token that the malicious page cannot read.

```mermaid
sequenceDiagram
    autonumber
    participant U as Victim's browser
    participant E as evil.example
    participant S as shop.example
    U->>S: GET /account, session cookie
    S-->>U: page with a hidden CSRF token
    U->>E: visits a malicious page
    E-->>U: auto-submitting form to shop.example/orders
    U->>S: POST /orders, cookie attached automatically, no token
    S-->>U: 403, CsrfFilter rejects the request
    Note over E,S: evil.example cannot read the token, same-origin policy blocks reading shop.example pages
```

Observed with the default chain: a `POST` with valid Basic credentials but no token got **403**; with a token, **200**. Safe methods (`GET`, `HEAD`, `OPTIONS`, `TRACE`) are not checked, so they must never change state.

**When can you disable it?** When the API authenticates with something the browser does **not** attach automatically, such as an `Authorization: Bearer` header, there is nothing to forge, and stateless APIs disable CSRF ([JWT lesson](05-jwt-resource-servers.md)). If the API uses cookies, including a token in a cookie, keep CSRF on.

## CSRF for single-page applications

An SPA cannot read a token rendered into server-side HTML. Spring Security 6.4+ has a one-line setup: `http.csrf(c -> c.spa())` stores the token in a `XSRF-TOKEN` cookie readable by JavaScript and accepts it back in the `X-XSRF-TOKEN` header, which Angular and Axios send automatically. Attackers' pages cannot read your cookies, so they cannot copy the value.

Add `SameSite=Lax` (or `Strict`) on the session cookie as defence in depth: the browser then omits it from cross-site POSTs. Spring Boot sets it with `server.servlet.session.cookie.same-site`. It is not a full replacement for tokens (same-site subdomains, older browsers).

## Security headers

```text title="Observed: response headers on every response, Spring Security 7.2.1"
X-Content-Type-Options: nosniff
X-XSS-Protection: 0
Cache-Control: no-cache, no-store, max-age=0, must-revalidate
Pragma: no-cache
Expires: 0
X-Frame-Options: DENY
over HTTPS only: Strict-Transport-Security: max-age=31536000 ; includeSubDomains
```

| Header | Protects against |
|---|---|
| `X-Content-Type-Options: nosniff` | browsers treating an upload as script |
| `X-XSS-Protection: 0` | disables the old browser XSS filter, which itself caused leaks |
| `Cache-Control: no-store` | authenticated pages kept in shared or browser caches; relax it for public static assets |
| `X-Frame-Options: DENY` | clickjacking by framing your pages |
| `Strict-Transport-Security` | downgrade to HTTP; sent only over HTTPS, one year, subdomains included |

Not set by default: **Content-Security-Policy**, the strongest defence against XSS, because it depends on your application. Add it with `headers(h -> h.contentSecurityPolicy(c -> c.policyDirectives("default-src 'self'")))` and tighten from there.

## CORS

CORS lets a page from one origin call an API on another. For "non-simple" requests (JSON bodies, `Authorization` headers), the browser first sends a **preflight** `OPTIONS` request.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser on app.example
    participant A as api.example
    B->>A: OPTIONS /orders, Origin app.example, Access-Control-Request-Method POST
    Note over A: CorsFilter answers before authentication, a preflight carries no credentials
    A-->>B: 200, Access-Control-Allow-Origin app.example, allowed methods and headers
    B->>A: POST /orders with Authorization and JSON body
    A-->>B: 201, Access-Control-Allow-Origin app.example
    Note over B: without the allow headers the browser hides the response from the page
```

```java
@Bean
CorsConfigurationSource corsConfigurationSource() {
    CorsConfiguration c = new CorsConfiguration();
    c.setAllowedOrigins(List.of("https://app.example"));          // explicit origins, never "*" with credentials
    c.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE"));
    c.setAllowedHeaders(List.of("Authorization", "Content-Type", "X-XSRF-TOKEN"));
    c.setAllowCredentials(true);
    c.setMaxAge(3600L);                                           // cache the preflight for an hour
    UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
    source.registerCorsConfiguration("/api/**", c);
    return source;
}
// and in the chain: http.cors(Customizer.withDefaults())
```

CORS is enforced by **browsers** only. It does not protect an API from curl, scripts or servers; authentication and authorization do.

## Engineering scenario

A front-end team's calls failed with CORS errors after moving the SPA to a new domain. Someone "fixed" it by allowing all origins with credentials through a reflected `Origin` header. A security review found that any site could now make authenticated calls and read the responses for logged-in users. The fix was an explicit allow-list of the two real origins and an automated test that a request from another origin gets no `Access-Control-Allow-Origin` header.

## Common mistakes

- Disabling CSRF on cookie-authenticated endpoints because it "breaks the SPA".
- State-changing `GET` endpoints.
- Reflecting any Origin with `allowCredentials(true)`.
- Turning off default headers instead of adjusting one.
- Expecting CORS to protect the API from non-browser clients.

## Interview questions

??? question "When is it safe to disable CSRF protection?"
    When requests are authenticated by credentials the browser does not send automatically, such as a bearer token in the Authorization header, and no cookie-based authentication is accepted on those endpoints. Cookie-based sessions need CSRF tokens.

??? question "What is a CORS preflight?"
    An OPTIONS request the browser sends before a non-simple cross-origin request, asking which origins, methods and headers are allowed. If the response does not allow them, the browser blocks the actual request or hides its response.

## Exercises

1. Write the chain configuration for an SPA on the same domain using session cookies: which CSRF and cookie settings?
2. Add a Content Security Policy for a page that loads scripts only from your domain and images from a CDN.

## Summary

CSRF protection is needed whenever the browser sends credentials automatically; disable it only for bearer-token APIs, and use `csrf(c -> c.spa())` for SPAs. Default headers block sniffing, framing and caching; HSTS appears only over HTTPS and CSP is yours to add. CORS relaxes the browser's same-origin rule and must be an explicit allow-list.
