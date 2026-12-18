---
level: Senior
summary: OAuth2 and OpenID Connect from a Spring application's side, the authorization code flow with PKCE in a commented sequence diagram, a runnable PKCE implementation checked against RFC 7636, oauth2Login configuration, the backend-for-frontend pattern for SPAs, and service-to-service calls with client credentials through RestClient, compiled against Spring Security 7.2.1.
objectives:
  - Explain the authorization code flow with PKCE and what each step protects
  - Configure login with an OpenID Connect provider and choose where tokens live
  - Call other services with client credentials safely
related: [hld/00-foundations/19-security-building-blocks/02-oauth2-and-oidc.md, spring-security/05-jwt-resource-servers.md, microservices/08-security-between-services.md]
refs: [ss-oauth2-client, rfc6749, rfc7636, rfc9700]
---
# OAuth2 login and clients

## Authorization code with PKCE

```mermaid
sequenceDiagram
    autonumber
    participant U as Browser
    participant App as Spring app, OAuth2 client
    participant AS as Authorization server
    U->>App: GET /orders, not logged in
    App->>App: create state, nonce and a PKCE verifier, store them in the session
    App-->>U: 302 to /authorize with client id, redirect uri, scope openid, state, code challenge
    U->>AS: login and consent
    AS-->>U: 302 back to /login/oauth2/code/idp with code and state
    U->>App: code and state
    App->>App: state must match the session, stops login CSRF
    App->>AS: POST /token with code, client secret and the PKCE verifier
    AS->>AS: SHA-256 of the verifier must equal the challenge
    AS-->>App: ID token, access token, refresh token
    App->>App: validate the ID token signature, issuer, audience and nonce, create the session
    App-->>U: 302 to /orders with a session cookie, tokens never reach the browser
```

- **state** ties the callback to the browser that started it.
- **PKCE** ties the token request to the client that started it, so a stolen authorization code is useless. Required for public clients and recommended for all (RFC 9700).
- **nonce** ties the ID token to the login attempt.

```java title="Pkce.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;

/** PKCE (RFC 7636): the client proves at the token endpoint that it started the authorization request. */
public class Pkce {
    static String challenge(String verifier) throws Exception {
        byte[] hash = MessageDigest.getInstance("SHA-256").digest(verifier.getBytes(StandardCharsets.US_ASCII));
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hash);
    }

    public static void main(String[] args) throws Exception {
        // The example from RFC 7636, appendix B.
        String rfcVerifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
        String c = challenge(rfcVerifier);
        System.out.println("RFC 7636 verifier  " + rfcVerifier);
        System.out.println("S256 challenge     " + c + "  matches RFC: " + c.equals("E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"));

        // A fresh verifier: 32 random bytes, base64url, 43 characters.
        byte[] b = new byte[32]; new SecureRandom().nextBytes(b);
        String verifier = Base64.getUrlEncoder().withoutPadding().encodeToString(b);
        String sent = challenge(verifier);                       // goes in the /authorize redirect
        System.out.println("fresh verifier length " + verifier.length());

        // At the token endpoint the server recomputes the challenge from the verifier.
        System.out.println("legitimate client, real verifier:      " + sent.equals(challenge(verifier)));
        System.out.println("attacker with a stolen code, no verifier: " + sent.equals(challenge("guess-" + verifier)));
    }
}
```

```text title="Output"
RFC 7636 verifier  dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk
S256 challenge     E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM  matches RFC: true
fresh verifier length 43
legitimate client, real verifier:      true
attacker with a stolen code, no verifier: false
```

## Login with an OpenID Connect provider

```yaml
spring:
  security:
    oauth2:
      client:
        registration:
          idp:
            client-id: shop-web
            client-secret: ${IDP_CLIENT_SECRET}
            scope: [openid, profile, email]
        provider:
          idp:
            issuer-uri: https://idp.example.com/realms/shop
```

With `http.oauth2Login(Customizer.withDefaults())`, Spring handles the redirect, callback (`/login/oauth2/code/{registrationId}`), token exchange and ID token validation, and stores the tokens server-side in the `OAuth2AuthorizedClientService`. Users are mapped to `OidcUser` with `OIDC_USER` and `SCOPE_` authorities; map provider groups to your own roles with a `GrantedAuthoritiesMapper`.

## Single-page applications: keep tokens out of the browser

Tokens in `localStorage` can be stolen by any XSS. The **backend-for-frontend** pattern keeps them on the server: the SPA talks to its own backend with a `HttpOnly`, `Secure`, `SameSite` session cookie (plus CSRF protection), and the backend, an OAuth2 client, attaches access tokens when calling APIs (Spring Cloud Gateway's `TokenRelay` filter does this).

## Service to service: client credentials

When a service calls another on its own behalf, it uses the **client credentials** grant. This compiles against Spring Security 7.2.1:

```java
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.oauth2.client.*;
import org.springframework.security.oauth2.client.registration.ClientRegistrationRepository;
import org.springframework.security.oauth2.client.web.client.OAuth2ClientHttpRequestInterceptor;
import org.springframework.web.client.RestClient;
import static org.springframework.security.oauth2.client.web.client.RequestAttributeClientRegistrationIdResolver.clientRegistrationId;

@Configuration
public class InventoryClient {
    // Service-to-service: the client credentials grant, token cached and refreshed by the manager.
    @Bean
    OAuth2AuthorizedClientManager clientManager(ClientRegistrationRepository registrations, OAuth2AuthorizedClientService clients) {
        var manager = new AuthorizedClientServiceOAuth2AuthorizedClientManager(registrations, clients);
        manager.setAuthorizedClientProvider(OAuth2AuthorizedClientProviderBuilder.builder().clientCredentials().build());
        return manager;
    }

    @Bean
    RestClient inventory(RestClient.Builder builder, OAuth2AuthorizedClientManager manager) {
        return builder.baseUrl("https://inventory.internal")
            .requestInterceptor(new OAuth2ClientHttpRequestInterceptor(manager))   // adds Authorization: Bearer ...
            .build();
    }

    int stock(RestClient inventory, String sku) {
        return inventory.get().uri("/stock/{sku}", sku)
            .attributes(clientRegistrationId("inventory"))          // which registration's token to use
            .retrieve().body(Integer.class);
    }
}
```

The manager caches the token and fetches a new one shortly before expiry. Give each service its own client and only the scopes it needs; for calls on behalf of a user, pass the user's token (or exchange it, RFC 8693) instead of using the service's broad credentials ([security between services](../microservices/08-security-between-services.md)).

## Engineering scenario

A team's SPA stored access and refresh tokens in `localStorage` for convenience. A third-party analytics script was compromised and exfiltrated tokens from thousands of browsers; the refresh tokens kept working for days. They moved to a backend-for-frontend with session cookies, rotated all refresh tokens, and added a Content Security Policy that only allows their own scripts.

## Common mistakes

- The implicit flow or tokens in URLs.
- Skipping state or PKCE in a hand-written flow.
- Refresh tokens in browser storage.
- One shared client for many services.
- Using the service's own credentials for user requests, losing the user's identity and permissions.

## Interview questions

??? question "Why does the authorization code flow need PKCE?"
    The authorization code passes through the browser and can be intercepted. With PKCE, the client sends a hash of a random verifier with the authorization request and the verifier itself with the token request, so only the client that started the flow can redeem the code.

??? question "Where should an SPA keep its tokens?"
    Preferably nowhere: a backend-for-frontend holds the tokens and the SPA uses an HttpOnly session cookie with CSRF protection. If the SPA must hold tokens, keep access tokens in memory only, short-lived, with refresh token rotation.

## Exercises

1. In `Pkce`, what happens if a client uses the `plain` method instead of `S256`, and an attacker can read the authorization request?
2. Configure a second registration for a partner API that uses client credentials with a different scope.

## Summary

The authorization code flow with state, PKCE and nonce logs users in safely; Spring's `oauth2Login` implements it and keeps tokens server-side. SPAs should use a backend-for-frontend. Services call each other with per-service client credentials through `OAuth2ClientHttpRequestInterceptor`, and pass the user's token when acting for a user.
