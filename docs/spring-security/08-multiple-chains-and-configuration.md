---
level: Senior
summary: Structuring Spring Security configuration with several SecurityFilterChain beans, how FilterChainProxy picks the first match (a runnable model), the UnreachableFilterChainException Spring Security 7 throws for a misplaced catch-all chain (observed), and a complete configuration for a JSON API with JWTs plus a browser app with sessions, compiled against 7.2.1.
objectives:
  - Split security configuration into ordered chains by request type
  - Avoid unreachable and overlapping chains
  - Build a complete, reviewable security configuration
related: [spring-security/01-the-filter-chain.md, spring-security/05-jwt-resource-servers.md, spring-boot/index.md]
refs: [ss-architecture, ss-authorize-requests, ss-jwt]
---
# Multiple chains and configuration

## One chain per kind of client

Browser pages and JSON APIs need different security: sessions and CSRF for one, stateless bearer tokens for the other; a redirect to login for one, a 401 for the other. Define a `SecurityFilterChain` bean for each, each with a `securityMatcher`, and order them.

```java title="ChainSelection.java"
import java.util.*;
import java.util.function.Predicate;

/** FilterChainProxy picks the FIRST chain whose matcher matches. Order chains from most to least specific. */
public class ChainSelection {
    record Chain(String name, Predicate<String> matcher) {}

    static String select(List<Chain> chains, String path) {
        for (Chain c : chains) if (c.matcher().test(path)) return c.name();
        return "none (request not secured)";
    }

    public static void main(String[] args) {
        Chain api = new Chain("api: stateless JWT, no CSRF", p -> p.startsWith("/api/"));
        Chain actuator = new Chain("actuator: health open, rest admin", p -> p.startsWith("/actuator/"));
        Chain web = new Chain("web: session login, CSRF", p -> true);                 // matches everything

        List<String> paths = List.of("/api/orders/1", "/actuator/health", "/account", "/login");
        List<Chain> good = List.of(api, actuator, web), bad = List.of(web, api, actuator);
        System.out.println("@Order: api 1, actuator 2, web 3");
        for (String p : paths) System.out.printf("  %-18s -> %s%n", p, select(good, p));
        System.out.println("catch-all chain first:");
        for (String p : paths) System.out.printf("  %-18s -> %s%n", p, select(bad, p));
    }
}
```

```text title="Output"
@Order: api 1, actuator 2, web 3
  /api/orders/1      -> api: stateless JWT, no CSRF
  /actuator/health   -> actuator: health open, rest admin
  /account           -> web: session login, CSRF
  /login             -> web: session login, CSRF
catch-all chain first:
  /api/orders/1      -> web: session login, CSRF
  /actuator/health   -> web: session login, CSRF
  /account           -> web: session login, CSRF
  /login             -> web: session login, CSRF
```

In the real framework the catch-all-first mistake does not silently misroute: Spring Security 7 refuses to start.

```text title="Observed: catch-all chain ordered before /api/**, Spring Security 7.2.1"
UnreachableFilterChainException: A filter chain that matches any request [... 'web' ... matching [any request] ...]
has already been configured, which means that this filter chain [... 'api' ... matching [Or [PathPattern [/api/**]]] ...]
will never get invoked. Please use `HttpSecurity#securityMatcher` to ensure that there is only one filter chain
configured for 'any request' and that the 'any request' filter chain is published last.
```

Overlapping chains that are not catch-alls (`/api/**` before `/api/admin/**`) are **not** detected: the more specific one is silently unreachable. Order from most to least specific.

## A complete configuration

This compiles against Spring Security 7.2.1 (with Spring Boot, the decoder can come from properties instead):

```java
import java.util.*;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.annotation.Order;
import org.springframework.core.convert.converter.Converter;
import org.springframework.security.authentication.AbstractAuthenticationToken;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.oauth2.server.resource.authentication.JwtGrantedAuthoritiesConverter;
import org.springframework.security.web.SecurityFilterChain;

@Configuration
@EnableWebSecurity
@EnableMethodSecurity                                    // @PreAuthorize and @PostAuthorize on beans
public class SecurityConfig {
    static final String ISSUER = "https://idp.example.com/realms/shop";

    // Chain 1: the JSON API. Stateless, bearer tokens, no CSRF (no cookies to forge).
    @Bean @Order(1)
    SecurityFilterChain api(HttpSecurity http) throws Exception {
        http.securityMatcher("/api/**")
            .authorizeHttpRequests(a -> a
                .requestMatchers("GET", "/api/products/**").permitAll()
                .requestMatchers("/api/admin/**").hasRole("ADMIN")
                .requestMatchers("GET", "/api/orders/**").hasAuthority("SCOPE_orders.read")
                .anyRequest().authenticated())                         // deny unless a rule allows
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .csrf(c -> c.disable())
            .oauth2ResourceServer(o -> o.jwt(j -> j.jwtAuthenticationConverter(authenticationConverter())));
        return http.build();
    }

    // Chain 2: everything else, the browser app. Sessions, form login, CSRF on.
    @Bean @Order(2)
    SecurityFilterChain web(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(a -> a.requestMatchers("/", "/login", "/css/**").permitAll().anyRequest().authenticated())
            .formLogin(f -> f.loginPage("/login"))
            .logout(l -> l.logoutSuccessUrl("/"));
        return http.build();
    }

    // Validate issuer AND audience. The defaults check signature and time only.
    @Bean
    JwtDecoder jwtDecoder() {
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withIssuerLocation(ISSUER).build();
        decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
            JwtValidators.createDefaultWithIssuer(ISSUER),
            new JwtClaimValidator<List<String>>("aud", aud -> aud != null && aud.contains("orders-api"))));
        return decoder;
    }

    // Scopes become SCOPE_x (the default); roles from a "roles" claim become ROLE_x.
    Converter<Jwt, AbstractAuthenticationToken> authenticationConverter() {
        JwtGrantedAuthoritiesConverter scopes = new JwtGrantedAuthoritiesConverter();
        JwtAuthenticationConverter converter = new JwtAuthenticationConverter();
        converter.setJwtGrantedAuthoritiesConverter(jwt -> {
            List<GrantedAuthority> all = new ArrayList<>(scopes.convert(jwt));
            List<String> roles = jwt.getClaimAsStringList("roles");
            if (roles != null) roles.forEach(r -> all.add(new SimpleGrantedAuthority("ROLE_" + r)));
            return all;
        });
        converter.setPrincipalClaimName("sub");
        return converter;
    }
}
```

```mermaid
flowchart TD
    R["request"] --> M{"path starts with /api/?"}
    M -- yes --> A["api chain, order 1: bearer JWT, stateless, no CSRF, 401 JSON"]
    M -- no --> W["web chain, order 2: session login, CSRF, redirect to /login"]
    A --> AR["URL rules: products public, admin needs ROLE_ADMIN, orders need SCOPE_orders.read, rest authenticated"]
    W --> WR["URL rules: home, login and CSS public, rest authenticated"]
```

## Reviewing a security configuration

- Every chain ends with `anyRequest()` denying or requiring authentication.
- Each `permitAll` is intentional and listed; public endpoints are few.
- CSRF is disabled only on chains that do not accept cookies.
- The decoder validates issuer and audience.
- Actuator endpoints other than health are not public (Boot's `EndpointRequest` matchers help).
- A test lists the chains and asserts their order and filters.

## Engineering scenario

A team added `@Order(1)` to a new `/api/partner/**` chain using API keys, but an existing chain with `securityMatcher("/api/**")` also had `@Order(1)`. Equal orders are resolved unpredictably, and in production the generic API chain won, so partners got 401s with valid keys. Giving every chain a distinct order and a test asserting which chain handles a sample path of each kind prevented a repeat.

## Common mistakes

- One chain trying to serve browsers and APIs with conditional logic.
- Equal or missing `@Order` values.
- A broad matcher before a specific one.
- Disabling CSRF globally because the API chain needed it disabled.

## Interview questions

??? question "How do you secure a browser app and a REST API in the same Spring application?"
    Two SecurityFilterChain beans: an API chain with securityMatcher("/api/**"), ordered first, stateless with bearer JWT and CSRF disabled; and a web chain, ordered last, matching everything else, with form or OAuth2 login, sessions and CSRF. Each ends with a deny-by-default rule.

??? question "What happens if two chains match the same request?"
    FilterChainProxy uses the first matching chain in order; the other never sees the request. Spring Security 7 fails at startup if a match-everything chain comes before others, but other overlaps are silent, so order specific chains first and test the routing.

## Exercises

1. Add an `/actuator/**` chain: `/actuator/health` public, everything else requiring `ROLE_OPS` over HTTP Basic.
2. Write a test that sends one request of each kind and asserts which chain handled it.

## Summary

Use one `SecurityFilterChain` per kind of client, each with a `securityMatcher`, ordered from specific to general; the first match wins. Spring Security 7 rejects a misplaced catch-all chain but not other overlaps. Keep the configuration reviewable: deny by default, few `permitAll` rules, CSRF only where cookies are used.
