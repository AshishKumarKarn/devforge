---
level: Intermediate
priority: critical
summary: How Spring Security 7 sits in front of your application as a chain of servlet filters, the default chain observed in-process (16 filters), how ExceptionTranslationFilter turns failures into a login redirect, a 401 or a 403, and a runnable plain-Java chain that shows why filter order matters.
objectives:
  - Trace a request through DelegatingFilterProxy, FilterChainProxy and the security filters
  - Predict the response for anonymous, authenticated and forbidden requests
  - Read the filter list of any configuration
related: [spring-security/02-authentication-and-the-security-context.md, spring-boot/index.md, hld/13-security/index.md]
refs: [ss-architecture, ss-authorize-requests]
---
# The filter chain

Spring Security is not woven into your controllers. It is a set of **servlet filters** that run before the request reaches Spring MVC, and decide whether it gets there at all.

## From the servlet container to your controller

```mermaid
sequenceDiagram
    autonumber
    participant T as Tomcat
    participant D as DelegatingFilterProxy
    participant P as FilterChainProxy
    participant C as Matching SecurityFilterChain
    participant M as DispatcherServlet and controller
    T->>D: request enters the servlet filter chain
    D->>P: delegate to the springSecurityFilterChain bean
    P->>P: pick the first SecurityFilterChain whose matcher matches
    P->>C: run its filters in order
    Note over C: headers, CSRF, authentication, exception translation, authorization
    alt allowed
        C->>M: continue to the application
        M-->>T: response
    else rejected
        C-->>T: 302 to login, 401 or 403, the controller never runs
    end
```

- **DelegatingFilterProxy** is a plain servlet filter registered with the container; it hands over to a Spring bean, so security filters can use dependency injection.
- **FilterChainProxy** holds one or more `SecurityFilterChain`s and picks the first that matches the request ([multiple chains](08-multiple-chains-and-configuration.md)).

## The default chain, observed

With `@EnableWebSecurity`, one user and no other configuration (the same defaults Spring Boot applies), Spring Security 7.2.1 built this chain:

```text title="Observed: default SecurityFilterChain, Spring Security 7.2.1"
 1. DisableEncodeUrlFilter               session ids never go into URLs
 2. WebAsyncManagerIntegrationFilter     security context for async requests
 3. SecurityContextHolderFilter          loads the context (from the session) for this request
 4. HeaderWriterFilter                   security response headers
 5. CsrfFilter                           rejects unsafe requests without a valid token
 6. LogoutFilter                         handles POST /logout
 7. UsernamePasswordAuthenticationFilter handles POST /login
 8. DefaultResourcesFilter               CSS for the generated pages
 9. DefaultLoginPageGeneratingFilter     the generated GET /login page
10. DefaultLogoutPageGeneratingFilter    the generated GET /logout page
11. BasicAuthenticationFilter            Authorization: Basic
12. RequestCacheAwareFilter              resumes the request saved before login
13. SecurityContextHolderAwareRequestFilter  request.isUserInRole() and friends
14. AnonymousAuthenticationFilter        an anonymous token if nobody authenticated
15. ExceptionTranslationFilter           turns security exceptions into responses
16. AuthorizationFilter                  allows or denies the request
```

And how it answered, through MockMvc:

```text title="Observed: default chain responses, Spring Security 7.2.1"
GET /hello, anonymous, browser             302 -> /login
GET /hello, anonymous, API client          401 WWW-Authenticate: Basic realm="Realm", charset="UTF-8"
GET /hello, basic auth                     200
GET /hello, wrong password                 401 WWW-Authenticate: Basic realm="Realm", charset="UTF-8"
POST /orders, basic auth, no CSRF token    403
POST /orders, basic auth, CSRF token       200
```

The same anonymous request got a redirect when the client accepted HTML and a 401 otherwise: `ExceptionTranslationFilter` chooses the **authentication entry point** by content negotiation. A logged-in user who lacks permission gets **403**; an anonymous one is sent to authenticate first.

## The mechanism in plain Java

```java title="MiniFilterChain.java"
import java.util.*;

/** The shape of Spring Security's filter chain in plain Java: each filter can act, pass on, or stop the request. */
public class MiniFilterChain {
    record Request(String method, String path, Map<String, String> headers) {}
    static final class Response { int status = 200; final Map<String, String> headers = new TreeMap<>(); String body = ""; }
    static final class Context { String user; List<String> authorities = List.of(); }      // the SecurityContext
    interface Filter { void doFilter(Request rq, Response rs, Context ctx, Runnable next); }

    static final class AccessDenied extends RuntimeException { final boolean anonymous; AccessDenied(boolean a) { anonymous = a; } }

    static final Map<String, String> PASSWORDS = Map.of("asha", "pw");
    static final Map<String, List<String>> ROLES = Map.of("asha", List.of("ROLE_USER"));

    static final Filter HEADERS = (rq, rs, ctx, next) -> {
        next.run();
        rs.headers.put("X-Content-Type-Options", "nosniff"); rs.headers.put("X-Frame-Options", "DENY");
        rs.headers.put("Cache-Control", "no-cache, no-store, max-age=0, must-revalidate");
    };
    static final Filter CSRF = (rq, rs, ctx, next) -> {
        boolean unsafe = !Set.of("GET", "HEAD", "OPTIONS", "TRACE").contains(rq.method());
        if (unsafe && !"token-123".equals(rq.headers().get("X-CSRF-TOKEN"))) { rs.status = 403; rs.body = "invalid CSRF token"; return; }
        next.run();
    };
    static final Filter BASIC_AUTH = (rq, rs, ctx, next) -> {
        String h = rq.headers().get("Authorization");
        if (h != null && h.startsWith("Basic ")) {
            String[] up = new String(Base64.getDecoder().decode(h.substring(6))).split(":", 2);
            if (!up[1].equals(PASSWORDS.get(up[0]))) { rs.status = 401; rs.headers.put("WWW-Authenticate", "Basic realm=\"Realm\""); return; }
            ctx.user = up[0]; ctx.authorities = ROLES.get(up[0]);
        }
        next.run();
    };
    static final Filter EXCEPTION_TRANSLATION = (rq, rs, ctx, next) -> {
        try { next.run(); }
        catch (AccessDenied e) {
            if (e.anonymous) {                                   // not logged in: start authentication
                if (rq.headers().getOrDefault("Accept", "").contains("text/html")) { rs.status = 302; rs.headers.put("Location", "/login"); }
                else { rs.status = 401; rs.headers.put("WWW-Authenticate", "Basic realm=\"Realm\""); }
            } else rs.status = 403;                              // logged in but not allowed
        }
    };
    static final Filter AUTHORIZATION = (rq, rs, ctx, next) -> {
        boolean admin = rq.path().startsWith("/admin");
        if (ctx.user == null) throw new AccessDenied(true);
        if (admin && !ctx.authorities.contains("ROLE_ADMIN")) throw new AccessDenied(false);
        next.run();
    };

    static Response handle(List<Filter> chain, Request rq) {
        Response rs = new Response(); Context ctx = new Context();
        Runnable[] steps = new Runnable[chain.size() + 1];
        steps[chain.size()] = () -> rs.body = "hello " + ctx.user;            // the controller
        for (int i = chain.size() - 1; i >= 0; i--) { Filter f = chain.get(i); Runnable n = steps[i + 1]; steps[i] = () -> f.doFilter(rq, rs, ctx, n); }
        steps[0].run();
        return rs;
    }

    public static void main(String[] args) {
        List<Filter> chain = List.of(HEADERS, CSRF, BASIC_AUTH, EXCEPTION_TRANSLATION, AUTHORIZATION);
        String basic = "Basic " + Base64.getEncoder().encodeToString("asha:pw".getBytes());
        Map<String, Request> cases = new LinkedHashMap<>();
        cases.put("browser, anonymous", new Request("GET", "/hello", Map.of("Accept", "text/html")));
        cases.put("API client, anonymous", new Request("GET", "/hello", Map.of("Accept", "application/json")));
        cases.put("basic auth", new Request("GET", "/hello", Map.of("Authorization", basic)));
        cases.put("basic auth, /admin", new Request("GET", "/admin/users", Map.of("Authorization", basic)));
        cases.put("POST without CSRF token", new Request("POST", "/orders", Map.of("Authorization", basic)));
        cases.put("POST with CSRF token", new Request("POST", "/orders", Map.of("Authorization", basic, "X-CSRF-TOKEN", "token-123")));
        cases.forEach((name, rq) -> {
            Response rs = handle(chain, rq);
            System.out.printf("%-26s %d %s%n", name, rs.status, rs.status == 200 ? rs.body : rs.headers.getOrDefault("Location", rs.headers.getOrDefault("WWW-Authenticate", rs.body)));
        });

        List<Filter> wrongOrder = List.of(HEADERS, CSRF, EXCEPTION_TRANSLATION, AUTHORIZATION, BASIC_AUTH);
        System.out.println("authentication after authorization: basic auth -> " + handle(wrongOrder, cases.get("basic auth")).status);
    }
}
```

```text title="Output"
browser, anonymous         302 /login
API client, anonymous      401 Basic realm="Realm"
basic auth                 200 hello asha
basic auth, /admin         403 
POST without CSRF token    403 invalid CSRF token
POST with CSRF token       200 hello asha
authentication after authorization: basic auth -> 401
```

The last line is the point: put authentication after authorization and even a valid user is rejected, because the authorization filter sees an empty security context. Spring Security fixes the order of its own filters; when you add your own (`addFilterBefore`, `addFilterAfter`), place them relative to a named filter deliberately.

## Debugging the chain

- `logging.level.org.springframework.security=TRACE` logs every filter invoked and every decision.
- `@EnableWebSecurity(debug = true)` prints the chain and request details (never in production).
- In tests, inject `FilterChainProxy` and list `getFilterChains()`, as the probe above did.

## Engineering scenario

A team added a custom API-key filter with `addFilterAfter(apiKeyFilter, AuthorizationFilter.class)`. Requests with a valid key still got 401, because authorization had already rejected the anonymous request. Moving it to `addFilterBefore(apiKeyFilter, AuthorizationFilter.class)` (in practice next to `BearerTokenAuthenticationFilter`) fixed it, and a test now asserts the chain's filter order.

## Common mistakes

- Custom filters placed after `AuthorizationFilter`.
- Registering a custom filter as a plain `@Bean` too, so Boot also adds it to the servlet chain and it runs twice (disable with a `FilterRegistrationBean` with `setEnabled(false)`).
- Expecting 403 for anonymous users, or 401 for forbidden ones.
- Debug mode in production logs.

## Interview questions

??? question "How does Spring Security intercept requests?"
    A servlet filter, DelegatingFilterProxy, delegates to the FilterChainProxy bean, which picks the first matching SecurityFilterChain and runs its filters: context loading, headers, CSRF, authentication filters, anonymous authentication, exception translation and authorization. Only if they pass does the request reach the DispatcherServlet.

??? question "What is the difference between 401 and 403 in Spring Security?"
    401 means not authenticated: ExceptionTranslationFilter starts authentication through the entry point (401 with WWW-Authenticate, or a login redirect for browsers). 403 means authenticated but not allowed: the access denied handler responds.

## Exercises

1. Add a request-logging filter to `MiniFilterChain` that must see the authenticated user name. Where must it go?
2. Make the API client case return a JSON problem body with the 401 instead of an empty one.

## Summary

Spring Security is a chain of servlet filters selected by `FilterChainProxy`. The default chain has 16 filters; `ExceptionTranslationFilter` turns failures into a login redirect, 401 or 403; `AuthorizationFilter` decides last. Order matters, so place custom filters relative to named ones and check the chain in tests.
