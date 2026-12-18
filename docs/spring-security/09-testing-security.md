---
level: Senior
summary: Testing security in Spring, the test matrix every protected endpoint needs, MockMvc with spring-security-test request post-processors (jwt, httpBasic, csrf, user) compiled against 7.2.1, @WithMockUser for method security, two-user tests for object-level authorization, and testing the chain itself.
objectives:
  - Write a security test matrix for an endpoint
  - Test JWT, session and method security without a real identity provider
  - Catch broken object level authorization in tests
related: [spring-security/07-authorization.md, spring-boot/index.md, microservices/10-testing-microservices.md]
refs: [ss-testing]
---
# Testing security

## The matrix

For each protected endpoint, test at least:

| Caller | Expect |
|---|---|
| anonymous | 401 (API) or redirect to login (browser) |
| authenticated, missing scope or role | 403 |
| authenticated, allowed, own resource | 200 |
| authenticated, allowed, **someone else's** resource | 404 (or 403) |
| state-changing request without CSRF token (cookie-based chains) | 403 |
| public endpoint, anonymous | 200 |

The fourth row catches the most serious bugs and is the one most often missing.

## MockMvc with security post-processors

`spring-security-test` adds request post-processors that put an authentication into the request without a real identity provider. This compiles against Spring Security 7.2.1 and Spring Framework 7.1.1:

```java
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.web.servlet.MockMvc;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

// In a Spring Boot app: annotate with @WebMvcTest(OrderController.class) and @Import(SecurityConfig.class).
class OrderApiSecurityTest {
    @Autowired MockMvc mvc;

    @Test void anonymousGets401() throws Exception {
        mvc.perform(get("/api/orders/o-1")).andExpect(status().isUnauthorized());
    }

    @Test void wrongScopeGets403() throws Exception {
        mvc.perform(get("/api/orders/o-1").with(jwt().authorities(new SimpleGrantedAuthority("SCOPE_profile"))))
           .andExpect(status().isForbidden());
    }

    @Test void readScopeGets200() throws Exception {
        mvc.perform(get("/api/orders/o-1").with(jwt().jwt(j -> j.subject("asha")).authorities(new SimpleGrantedAuthority("SCOPE_orders.read"))))
           .andExpect(status().isOk());
    }

    @Test void adminPathNeedsRole() throws Exception {
        mvc.perform(delete("/api/admin/users/7").with(jwt().authorities(new SimpleGrantedAuthority("SCOPE_orders.read"))))
           .andExpect(status().isForbidden());
    }

    @Test void productsArePublic() throws Exception {
        mvc.perform(get("/api/products/42")).andExpect(status().isOk());
    }
}
```

- `jwt()` creates a `JwtAuthenticationToken` directly, **bypassing the decoder**: it tests authorization rules, not token validation. Test the decoder's validators separately (expired, wrong audience, wrong issuer), as in the [verifier model](05-jwt-resource-servers.md).
- `httpBasic(user, password)`, `user("asha").roles("USER")`, `csrf()` and `oidcLogin()` cover the other chain types. The observed responses throughout this course came from exactly these post-processors.
- `@WithMockUser(roles = "SUPPORT")` on a test method sets the security context for method security tests that call a service directly.

## Two users, one resource

```java
@Test
void customerCannotReadAnotherCustomersOrder() throws Exception {
    // o-2 belongs to ravi
    mvc.perform(get("/api/orders/o-2").with(jwt().jwt(j -> j.subject("asha"))
            .authorities(new SimpleGrantedAuthority("SCOPE_orders.read"))))
       .andExpect(status().isNotFound());
}
```

Generate these for every endpoint that takes an id: a small parameterised test over all such routes is cheap insurance against IDOR regressions.

## Testing the configuration itself

- Assert the chain's filters and order with `FilterChainProxy.getFilterChains()`.
- Assert that an unknown path (`/api/new-endpoint`) is denied, proving deny by default.
- Assert response headers (HSTS over HTTPS, `X-Frame-Options`, CSP) on one representative endpoint.
- Run one end-to-end test against a real identity provider (Keycloak in Testcontainers) to check discovery, keys and claim mapping together.

## Engineering scenario

A refactor moved `/api/orders/{id}` to a new controller and dropped the ownership check. Unit tests passed because they mocked the service. A parameterised "second user" test over all id-taking routes, added after an earlier incident, failed in CI: ravi's order returned 200 for asha. The regression never reached production.

## Common mistakes

- Only happy-path tests with an admin user.
- Using `jwt()` and believing token validation is tested.
- Disabling security in tests (`@AutoConfigureMockMvc(addFilters = false)`) and testing nothing.
- No test that new endpoints are denied by default.

## Interview questions

??? question "How do you test Spring Security rules without an identity provider?"
    With MockMvc and spring-security-test post-processors such as jwt(), user(), httpBasic() and csrf(), or @WithMockUser for method security. They inject an authentication directly, so they test authorization; token validation needs separate tests of the decoder or an end-to-end test with a real provider.

??? question "Which security test do teams most often miss?"
    The second-user test: an authenticated, authorized user requesting another user's resource. It is the test that catches broken object level authorization.

## Exercises

1. Write the parameterised second-user test over a list of id-taking routes.
2. Write a test that `/api/does-not-exist` returns 401 anonymously and 404 or 403 when authenticated, never 200.

## Summary

Test every protected endpoint against the matrix, especially another user's resource. Use spring-security-test post-processors for authorization rules, separate tests for token validation, and tests for the configuration itself: chain order, deny by default and headers.
