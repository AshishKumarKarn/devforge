---
level: Senior
priority: critical
summary: Protecting a REST API with JWT bearer tokens in Spring Security 7, the resource server chain observed in-process, what the default decoder checks and what it does not (60-second clock skew, no audience check), invalid_token and insufficient_scope errors as observed, a runnable JDK verifier for the same checks, JWKS key rotation and mapping scopes and roles to authorities.
objectives:
  - Configure a stateless resource server that validates issuer and audience
  - Predict which tokens are accepted and why
  - Map token claims to authorities and handle key rotation
related: [hld/00-foundations/19-security-building-blocks/03-jwt-internals.md, spring-security/06-oauth2-login-and-clients.md, spring-security/07-authorization.md]
refs: [ss-jwt, rfc6750, rfc8725, rfc9068, owasp-jwt]
---
# JWT resource servers

A **resource server** is an API that accepts access tokens issued by an authorization server (Keycloak, Okta, Entra ID, Cognito, Spring Authorization Server). It does not log users in; it validates the token on every request.

## The flow

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant B as BearerTokenAuthenticationFilter
    participant D as JwtDecoder
    participant K as Authorization server JWKS endpoint
    participant A as AuthorizationFilter and controller
    C->>B: GET /orders/1, Authorization Bearer token
    B->>D: decode and validate
    D->>K: fetch signing keys, first time or unknown key id only
    K-->>D: JSON Web Key Set, cached
    D->>D: verify signature, algorithm, exp and nbf with skew, issuer, audience
    D-->>B: Jwt
    B->>B: convert claims to authorities, SCOPE_orders.read
    B->>A: authenticated request
    A-->>C: 200, or 403 insufficient_scope
    Note over C,K: no session is created, every request carries and re-validates its token
```

## The chain and the responses, observed

A stateless chain (`oauth2ResourceServer(jwt)`, `STATELESS` sessions, CSRF disabled) with a decoder built from a public key:

```text title="Observed: resource server chain, Spring Security 7.2.1"
 1. DisableEncodeUrlFilter            7. BearerTokenAuthenticationFilter
 2. WebAsyncManagerIntegrationFilter  8. RequestCacheAwareFilter
 3. SecurityContextHolderFilter       9. SecurityContextHolderAwareRequestFilter
 4. HeaderWriterFilter               10. AnonymousAuthenticationFilter
 5. LogoutFilter                     11. SessionManagementFilter
 6. OAuth2ProtectedResourceMetadataFilter   12. ExceptionTranslationFilter   13. AuthorizationFilter
```

```text title="Observed: token checks, Spring Security 7.2.1, NimbusJwtDecoder.withPublicKey"
no token                         401 Bearer resource_metadata="http://localhost/.well-known/oauth-protected-resource"
valid, scope orders.read         200
valid, scope 'profile' only      403 Bearer error="insufficient_scope"
DELETE needing orders.write      403 Bearer error="insufficient_scope"   (@PreAuthorize)
expired 30 s ago                 200   <- accepted: 60 s default clock skew
expired 90 s ago                 401 Bearer error="invalid_token", error_description="... Jwt expired at ..."
signed by another key            401 invalid_token, "Signed JWT rejected: Invalid signature"
audience 'billing-api'           200   <- accepted: audience is not checked by default
alg none                         401 invalid_token, "Unsupported algorithm of none"
/me with scope 'orders.read profile'
    authorities [FACTOR_BEARER, SCOPE_orders.read, SCOPE_profile]
```

- `scope` (or `scp`) becomes `SCOPE_` authorities by default. Spring Security 7 also adds a **factor authority**, `FACTOR_BEARER`, recording how the user authenticated, which multi-factor rules can require.
- New in 7: `OAuth2ProtectedResourceMetadataFilter` serves RFC 9728 metadata, and 401s point clients to it.
- **Audience is not checked** unless you configure it, so a token minted for another API of the same issuer works on yours. Set `spring.security.oauth2.resourceserver.jwt.audiences` in Boot, or add a validator ([full config](08-multiple-chains-and-configuration.md)).
- **Issuer** is validated when the decoder is built from an issuer (`issuer-uri` in Boot), not when built from a bare public key, as here.

## The same checks on the JDK

```java title="JwtVerifier.java"
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import java.util.regex.*;

/** What a JWT resource server checks, in order, using only the JDK: format, algorithm, signature, time, issuer, audience. */
public class JwtVerifier {
    static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();
    static final Base64.Decoder D64 = Base64.getUrlDecoder();

    static String sign(PrivateKey key, String header, String payload) throws Exception {
        String input = B64.encodeToString(header.getBytes(StandardCharsets.UTF_8)) + "." + B64.encodeToString(payload.getBytes(StandardCharsets.UTF_8));
        Signature s = Signature.getInstance("SHA256withRSA"); s.initSign(key); s.update(input.getBytes(StandardCharsets.US_ASCII));
        return input + "." + B64.encodeToString(s.sign());
    }

    static String claim(String json, String name) {
        Matcher m = Pattern.compile("\"" + name + "\"\\s*:\\s*(\"([^\"]*)\"|(\\d+))").matcher(json);
        return m.find() ? (m.group(2) != null ? m.group(2) : m.group(3)) : null;
    }

    /** Returns null if valid, otherwise the reason. */
    static String verify(String token, PublicKey key, long now, String issuer, String audience) throws Exception {
        String[] parts = token.split("\\.", -1);
        if (parts.length != 3) return "malformed";
        String header = new String(D64.decode(parts[0]), StandardCharsets.UTF_8);
        if (!"RS256".equals(claim(header, "alg"))) return "unsupported algorithm " + claim(header, "alg");   // allow-list, never trust the header
        Signature s = Signature.getInstance("SHA256withRSA"); s.initVerify(key);
        s.update((parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII));
        if (parts[2].isEmpty() || !s.verify(D64.decode(parts[2]))) return "invalid signature";
        String payload = new String(D64.decode(parts[1]), StandardCharsets.UTF_8);
        long skew = 60;                                                    // Spring's default clock skew
        if (now - skew >= Long.parseLong(claim(payload, "exp"))) return "expired";
        String nbf = claim(payload, "nbf");
        if (nbf != null && now + skew < Long.parseLong(nbf)) return "not yet valid";
        if (issuer != null && !issuer.equals(claim(payload, "iss"))) return "wrong issuer";
        if (audience != null && !audience.equals(claim(payload, "aud"))) return "wrong audience";
        return null;
    }

    public static void main(String[] args) throws Exception {
        KeyPairGenerator g = KeyPairGenerator.getInstance("RSA"); g.initialize(2048);
        KeyPair idp = g.generateKeyPair(), attacker = g.generateKeyPair();
        long now = 1_800_000_000L;
        String h = "{\"alg\":\"RS256\",\"kid\":\"k1\"}";
        String iss = "https://idp.example.com";
        Map<String, String> tokens = new LinkedHashMap<>();
        tokens.put("valid", sign(idp.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"" + iss + "\",\"aud\":\"orders-api\",\"exp\":" + (now + 600) + ",\"scope\":\"orders.read\"}"));
        tokens.put("expired 30 s ago", sign(idp.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"" + iss + "\",\"aud\":\"orders-api\",\"exp\":" + (now - 30) + "}"));
        tokens.put("expired 90 s ago", sign(idp.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"" + iss + "\",\"aud\":\"orders-api\",\"exp\":" + (now - 90) + "}"));
        tokens.put("signed by another key", sign(attacker.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"" + iss + "\",\"aud\":\"orders-api\",\"exp\":" + (now + 600) + "}"));
        tokens.put("audience billing-api", sign(idp.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"" + iss + "\",\"aud\":\"billing-api\",\"exp\":" + (now + 600) + "}"));
        tokens.put("other issuer", sign(idp.getPrivate(), h, "{\"sub\":\"asha\",\"iss\":\"https://evil.example\",\"aud\":\"orders-api\",\"exp\":" + (now + 600) + "}"));
        String noneHeader = B64.encodeToString("{\"alg\":\"none\"}".getBytes());
        tokens.put("alg none", noneHeader + "." + B64.encodeToString(("{\"sub\":\"mallory\",\"exp\":" + (now + 600) + "}").getBytes()) + ".");
        String valid = tokens.get("valid"), body = valid.split("\\.")[1];
        String edited = B64.encodeToString(new String(D64.decode(body)).replace("orders.read", "orders.admin").getBytes());
        tokens.put("payload edited", valid.split("\\.")[0] + "." + edited + "." + valid.split("\\.")[2]);

        System.out.printf("%-24s %-34s %s%n", "token", "defaults (no iss/aud)", "with issuer and audience");
        for (var e : tokens.entrySet()) {
            String d = verify(e.getValue(), idp.getPublic(), now, null, null);
            String strict = verify(e.getValue(), idp.getPublic(), now, iss, "orders-api");
            System.out.printf("%-24s %-34s %s%n", e.getKey(), d == null ? "accepted" : "rejected: " + d, strict == null ? "accepted" : "rejected: " + strict);
        }
    }
}
```

```text title="Output"
token                    defaults (no iss/aud)              with issuer and audience
valid                    accepted                           accepted
expired 30 s ago         accepted                           accepted
expired 90 s ago         rejected: expired                  rejected: expired
signed by another key    rejected: invalid signature        rejected: invalid signature
audience billing-api     accepted                           rejected: wrong audience
other issuer             accepted                           rejected: wrong issuer
alg none                 rejected: unsupported algorithm none rejected: unsupported algorithm none
payload edited           rejected: invalid signature        rejected: invalid signature
```

Note the order: the algorithm comes from an **allow-list** (Boot's default is `RS256` only), never from the token header, which is how "alg none" and algorithm-confusion attacks are stopped. The signature is checked before any claim is trusted.

## Boot configuration

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: https://idp.example.com/realms/shop     # discovery, JWKS and issuer validation
          audiences: [orders-api]                             # reject tokens for other APIs
          authorities-claim-name: roles                       # read authorities from "roles" instead of "scope"
          authority-prefix: ROLE_
```

With `issuer-uri`, the decoder is created lazily on first use from the provider's discovery document and fetches its keys from `jwks_uri`. Keys are cached; an unknown `kid` triggers a refetch, which is how **key rotation** works without restarts: the provider publishes the new key before signing with it.

## Revocation and lifetime

A JWT is valid until it expires; the resource server does not call the issuer. Keep access tokens short (5 to 15 minutes) and refresh them. If you need immediate revocation, use **opaque tokens** with introspection (`oauth2ResourceServer(o -> o.opaqueToken(...))`), at the cost of a call per request (cache briefly), or a denylist of token ids for the remaining lifetime.

## Engineering scenario

Two internal APIs, `orders` and `payroll`, used the same Keycloak realm. A token issued to the orders front end was replayed against payroll and accepted: both checked signature and issuer, neither checked audience. Adding `audiences` to each service and giving each client only the audiences it needs closed the gap.

## Common mistakes

- No audience validation.
- Long-lived access tokens with no revocation strategy.
- Trusting the `alg` header or accepting symmetric and asymmetric algorithms together.
- Putting personal data in tokens (they are only encoded, not encrypted).
- Calling the issuer on every request when the token is a JWT.

## Interview questions

??? question "What does a resource server check in a JWT?"
    Its structure, that the algorithm is on the allow-list, the signature against the issuer's published keys, expiry and not-before with a small clock skew, the issuer, and (when configured) the audience. Then it maps scopes or roles to authorities for authorization.

??? question "How do you revoke a JWT?"
    You cannot change an issued JWT. Keep lifetimes short and rely on refresh tokens that can be revoked; for immediate revocation use opaque tokens with introspection or keep a denylist of token ids until they expire.

## Exercises

1. Add `nbf` and `iat` checks for tokens issued in the future to `JwtVerifier`. What skew would you allow?
2. Write the authorities converter for tokens that carry roles in `realm_access.roles` (Keycloak).

## Summary

A resource server validates each bearer token locally: allow-listed algorithm, signature from cached JWKS keys, time with 60 s skew, issuer, and audience only if you configure it. Scopes become `SCOPE_` authorities; Spring Security 7 adds factor authorities. Keep tokens short-lived and validate the audience.
