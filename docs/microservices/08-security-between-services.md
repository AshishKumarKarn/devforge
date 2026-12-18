---
level: Senior
priority: critical
summary: Securing calls between services, authenticating users at the edge and passing identity on, what a resource server checks in a JWT with a runnable verifier, audience and scopes, token relay versus token exchange, client credentials for service identity, mTLS and workload identity, and Spring Security configuration.
objectives:
  - Explain which checks a service must perform on every incoming token
  - Choose between forwarding a user's token, exchanging it, and using service credentials
  - Combine mTLS workload identity with token-based authorisation
related: [hld/00-foundations/19-security-building-blocks/03-jwt-internals.md, hld/00-foundations/19-security-building-blocks/05-mtls-and-workload-identity.md, hld/00-foundations/19-security-building-blocks/02-oauth2-and-oidc.md]
refs: [security-jwt-rs, rfc9068, rfc8693, owasp-jwt, spiffe, rfc8705, nist-zta]
---
# Security between services

## Trust nothing inside the network

"Internal" is not a security boundary: one compromised pod, a misrouted request or a server-side request forgery bug reaches every service that trusts the network. **Every service authenticates every call and authorises it** ([zero trust](../hld/00-foundations/19-security-building-blocks/07-zero-trust-and-tenant-isolation.md)). Two identities are involved:

| Identity | Question | Typical mechanism |
|---|---|---|
| the **workload** | which service is calling me? | mTLS certificates (SPIFFE IDs), or client-credentials tokens |
| the **user** (if any) | on whose behalf? | an access token (JWT) from the identity provider |

## What a service checks in a token

Each service is an OAuth 2.0 **resource server**: it validates the access token itself, with the identity provider's public keys, without calling anyone. This program performs the checks in order (with an HMAC key to stay self-contained; real deployments use RS256 or ES256 and the provider's published keys):

```java title="JwtCheck.java"
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.regex.*;

public class JwtCheck {
    static final byte[] KEY = "demo-key-of-at-least-32-bytes-long!!".getBytes(StandardCharsets.UTF_8);
    static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();

    static String sign(String header, String payload) throws Exception {
        String data = B64.encodeToString(header.getBytes()) + "." + B64.encodeToString(payload.getBytes());
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(KEY, "HmacSHA256"));
        return data + "." + B64.encodeToString(mac.doFinal(data.getBytes()));
    }

    // What a resource server checks on every request, in this order.
    static String verify(String token, String expectedAud, long now) throws Exception {
        String[] p = token.split("\\.");
        if (p.length != 3) return "reject: malformed";
        String header = new String(Base64.getUrlDecoder().decode(p[0]));
        if (!header.contains("\"alg\":\"HS256\"")) return "reject: algorithm not allowed " + header;
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(KEY, "HmacSHA256"));
        byte[] expected = mac.doFinal((p[0] + "." + p[1]).getBytes());
        if (!MessageDigest.isEqual(expected, Base64.getUrlDecoder().decode(p[2]))) return "reject: bad signature";
        String claims = new String(Base64.getUrlDecoder().decode(p[1]));
        if (now >= Long.parseLong(claim(claims, "exp"))) return "reject: expired";
        if (!expectedAud.equals(claim(claims, "aud"))) return "reject: wrong audience " + claim(claims, "aud");
        return "accept: sub=" + claim(claims, "sub") + " scope=" + claim(claims, "scope");
    }

    static String claim(String json, String name) {
        Matcher m = Pattern.compile("\"" + name + "\":\"?([^\",}]*)").matcher(json);
        return m.find() ? m.group(1) : "";
    }

    public static void main(String[] args) throws Exception {
        long now = 1_800_000_000L;
        String h = "{\"alg\":\"HS256\",\"typ\":\"JWT\"}";
        String good = sign(h, "{\"sub\":\"order-service\",\"aud\":\"payments\",\"scope\":\"payments:write\",\"exp\":1800000300}");
        String[] parts = good.split("\\.");
        String tampered = parts[0] + "." + B64.encodeToString(
            "{\"sub\":\"order-service\",\"aud\":\"payments\",\"scope\":\"payments:admin\",\"exp\":1800000300}".getBytes()) + "." + parts[2];
        String none = B64.encodeToString("{\"alg\":\"none\"}".getBytes()) + "." + parts[1] + ".";
        String otherAud = sign(h, "{\"sub\":\"order-service\",\"aud\":\"inventory\",\"scope\":\"inventory:read\",\"exp\":1800000300}");

        System.out.println("valid token         -> " + verify(good, "payments", now));
        System.out.println("scope edited        -> " + verify(tampered, "payments", now));
        System.out.println("alg none            -> " + verify(none + "x", "payments", now));
        System.out.println("token for inventory -> " + verify(otherAud, "payments", now));
        System.out.println("6 minutes later     -> " + verify(good, "payments", now + 360));
    }
}
```

```text title="Output"
valid token         -> accept: sub=order-service scope=payments:write
scope edited        -> reject: bad signature
alg none            -> reject: algorithm not allowed {"alg":"none"}
token for inventory -> reject: wrong audience inventory
6 minutes later     -> reject: expired
```

The checks, and why each exists:

1. **Algorithm from an allow-list**, never from the token's header alone: `alg: none` and algorithm-confusion attacks rely on servers that trust the header.
2. **Signature**, compared in constant time (`MessageDigest.isEqual`): editing a single claim (the scope here) invalidates it.
3. **Expiry** (`exp`), with small clock-skew tolerance. Keep access tokens short-lived (minutes).
4. **Issuer** (`iss`) is the identity provider you trust.
5. **Audience** (`aud`): a token minted for inventory must not work at payments. Without this check, any service that receives a token can replay it against every other service.
6. **Scopes or roles** for the operation.

## In Spring Boot

```yaml
spring:
  security:
    oauth2:
      resourceserver:
        jwt:
          issuer-uri: https://login.shop.example/realms/shop
          audiences: [payments]
```

```java
@Configuration
class SecurityConfig {
    @Bean
    SecurityFilterChain api(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(a -> a
                .requestMatchers(HttpMethod.POST, "/payments/**").hasAuthority("SCOPE_payments:write")
                .requestMatchers("/actuator/health/**").permitAll()
                .anyRequest().authenticated())
            .oauth2ResourceServer(o -> o.jwt(Customizer.withDefaults()));
        return http.build();
    }
}
```

With `issuer-uri`, Spring Security discovers the provider's keys, checks signature, expiry and issuer; `audiences` adds the audience check (Boot property `spring.security.oauth2.resourceserver.jwt.audiences`, which has no default, so **no audience is checked unless you set it**). Scopes become `SCOPE_` authorities.

## Passing identity downstream

When orders calls payments for a user's request, three options:

| Option | How | Trade-off |
|---|---|---|
| **token relay** | forward the user's token | simple; the token must list every downstream audience, and a leaked token works everywhere it lists |
| **token exchange** (RFC 8693) | trade the user's token for one scoped to payments, issued to orders on behalf of the user | least privilege and a clear audit trail; one more call to the identity provider (cache the result) |
| **service credentials** (client credentials) plus a user id claim or header | orders authenticates as itself and states the user | right for background work; payments must trust orders to say who the user is |

Background jobs and event consumers have no user token: they use **client credentials**, and authorise by the service's identity and the data's ownership.

## Workload identity with mTLS

In a mesh, every pod gets a short-lived certificate for its identity (`spiffe://shop/ns/prod/sa/orders`), and sidecars run mutual TLS between services: encryption, and proof of **which service** is calling. Policy can then say "only orders may call `POST /payments`". Combine both layers: mTLS answers *which service*, the token answers *which user and which permission*. Certificate-bound tokens (RFC 8705) tie a token to the client's certificate, so a stolen token is useless without the key.

## Engineering scenario

A penetration test finds that a token issued for the internal reporting tool, which has read access to orders, also works against payments' refund endpoint: payments validated signature and expiry but not the audience, and both scopes lived in one broad token. Fix: an audience per service, checked by every resource server; token exchange in the reporting tool's backend; refunds require a specific scope; mesh policy allows only the support service to call refunds.

## Common mistakes

- Trusting calls because they come from inside the cluster.
- Validating the signature but not the audience or issuer.
- Long-lived access tokens, or tokens in logs.
- Relaying one broad user token through every hop.
- Services that accept a user id header from anyone.

## Interview questions

??? question "What must a service check when it receives a JWT?"
    That the algorithm is on its allow-list, the signature is valid with the issuer's current key, the token has not expired (and is already valid), the issuer is trusted, the audience includes this service, and the scopes or roles allow the operation.

??? question "Token relay or token exchange between services?"
    Relay forwards the user's token unchanged: simple, but the token must be valid for every downstream service. Exchange obtains a new token scoped to the next service on behalf of the user, giving least privilege and auditability at the cost of a call to the identity provider.

??? question "Why use both mTLS and tokens?"
    mTLS authenticates the calling workload and encrypts traffic; tokens carry the end user's identity and permissions. Policies can require both: the right service, acting for a user with the right scope.

## Exercises

1. Add an issuer check to `JwtCheck` and a test token from another issuer.
2. Design identity propagation for a nightly job that refunds expired reservations on customers' behalf.

## Summary

Every service authenticates and authorises every call. As a resource server it validates the token locally: algorithm, signature, expiry, issuer, audience, scopes; Spring Boot checks audience only when you configure it. Prefer token exchange or service credentials to relaying broad tokens, and add mTLS workload identity for which-service-may-call-what policies.
