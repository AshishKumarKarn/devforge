---
level: Senior
priority: critical
summary: JWT structure, HMAC versus RSA and ECDSA signatures, key rotation with JWKS and kid, the full validation checklist, and the classic attacks, with a runnable HS256 signer and verifier.
objectives:
  - Build and verify a signed JWT by hand
  - List every check a resource server must perform
  - Explain the algorithm-confusion, none and kid attacks and how to prevent them
related: [hld/00-foundations/19-security-building-blocks/01-sessions-and-tokens.md, hld/00-foundations/19-security-building-blocks/02-oauth2-and-oidc.md, hld/13-security/index.md]
refs: [rfc7519, rfc8725, rfc7517, owasp-jwt]
---
# JWT internals

## Structure

A JSON Web Token is three Base64url parts joined by dots:

```text
header.payload.signature
eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiI0MiJ9.<signature over the first two parts>
```

- **Header**: `{"alg":"RS256","kid":"2026-12","typ":"JWT"}`
- **Payload (claims)**: `iss`, `sub`, `aud`, `exp`, `nbf`, `iat`, `jti`, plus your own (`scope`, `tenant`).
- **Signature**: computed over `base64url(header) + "." + base64url(payload)`.

The payload is **encoded, not encrypted**. Anyone holding the token can read it. Never put secrets or personal data in it you would not show the bearer. (JWE is the encrypted variant, rarely needed.)

## Signing algorithms

| Algorithm | Key | Who can verify | Who can forge |
|---|---|---|---|
| HS256 (HMAC-SHA256) | one shared secret | anyone with the secret | **anyone with the secret** |
| RS256 (RSA) | private key signs, public key verifies | anyone with the public key | only the private-key holder |
| ES256 (ECDSA P-256) | same as RSA, smaller keys and signatures | public key holders | private-key holder |
| EdDSA (Ed25519) | same, fast and deterministic | public key holders | private-key holder |

With many verifying services, use an **asymmetric** algorithm: services only get public keys, so a compromised API cannot mint tokens. HS256 suits a single service that both issues and verifies.

Here is HS256 end to end with only the JDK:

```java title="Hs256Jwt.java"
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Base64;

public class Hs256Jwt {
    static final Base64.Encoder B64 = Base64.getUrlEncoder().withoutPadding();

    static String sign(String headerJson, String payloadJson, byte[] key) throws Exception {
        String input = B64.encodeToString(headerJson.getBytes(StandardCharsets.UTF_8)) + "."
                + B64.encodeToString(payloadJson.getBytes(StandardCharsets.UTF_8));
        return input + "." + B64.encodeToString(hmac(input, key));
    }

    static byte[] hmac(String input, byte[] key) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(input.getBytes(StandardCharsets.US_ASCII));
    }

    static boolean verify(String token, byte[] key) throws Exception {
        String[] p = token.split("\\.");
        if (p.length != 3) return false;
        byte[] expected = hmac(p[0] + "." + p[1], key);
        byte[] actual = Base64.getUrlDecoder().decode(p[2]);
        return MessageDigest.isEqual(expected, actual); // constant-time comparison
    }

    public static void main(String[] args) throws Exception {
        byte[] key = "a-256-bit-secret-from-a-secret-manager!!".getBytes(StandardCharsets.UTF_8);
        String token = sign("{\"alg\":\"HS256\",\"typ\":\"JWT\"}",
                "{\"sub\":\"42\",\"scope\":\"orders:read\",\"exp\":1893456000}", key);
        System.out.println(token);
        System.out.println("valid signature:      " + verify(token, key));

        String[] p = token.split("\\.");
        String elevated = B64.encodeToString("{\"sub\":\"42\",\"scope\":\"admin\",\"exp\":1893456000}".getBytes(StandardCharsets.UTF_8));
        System.out.println("payload tampered:     " + verify(p[0] + "." + elevated + "." + p[2], key));
        System.out.println("wrong key:            " + verify(token, "guess".getBytes(StandardCharsets.UTF_8)));
    }
}
```

```text title="Output"
eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI0MiIsInNjb3BlIjoib3JkZXJzOnJlYWQiLCJleHAiOjE4OTM0NTYwMDB9.CRbUSaaCF0OSYDf0OjQeqspzhXNJtbUcNnNbPBZxw0U
valid signature:      true
payload tampered:     false
wrong key:            false
```

## Validation checklist for a resource server

1. Parse; reject if not exactly three parts.
2. **Pin the algorithm** you expect (from configuration, not from the token header).
3. Find the key by `kid` in the issuer's JWKS, **only** from the configured issuer's JWKS URL.
4. Verify the signature.
5. `iss` equals the expected issuer.
6. `aud` contains **this** API.
7. `exp` is in the future, `nbf` in the past, with a small clock-skew allowance (30 to 60 seconds).
8. Required scopes or roles are present.
9. Optionally, `jti` or the subject is not on a deny list.

Use a maintained library (Nimbus JOSE, jjwt, Spring Security's resource server) and configure these checks; do not write your own parser for production.

## Key rotation with JWKS

The issuer publishes public keys at a JWKS URL, each with a `kid`. Tokens carry the `kid` of the key that signed them.

```mermaid
sequenceDiagram
    participant IdP as Issuer
    participant API as API
    IdP->>IdP: day 0 publish keys k1 (signing) and k2 (next)
    API->>IdP: GET /jwks (cache for 1 hour)
    IdP->>IdP: day 30 start signing with k2, keep k1 published
    API->>API: token with kid k2 found in cache, verify
    IdP->>IdP: day 31 remove k1 once all k1 tokens expired
    API->>IdP: unknown kid triggers one rate-limited JWKS refresh
```

Publish the new key **before** signing with it, keep the old key until every token it signed has expired, and refetch the JWKS on an unknown `kid` (rate-limited, so attackers cannot force a fetch per request).

## Classic attacks

| Attack | How | Prevention |
|---|---|---|
| `alg: none` | attacker strips the signature and sets `alg` to `none` | reject `none`; pin the algorithm |
| Algorithm confusion | server expects RS256; attacker signs with HS256 **using the public key as the HMAC secret** | pin the algorithm per key; never let the header choose |
| `kid` injection | `kid` used in a file path or SQL query | treat `kid` as a lookup key in a fixed set only |
| `jku` / `x5u` header | header points to the attacker's key URL | ignore these headers; fetch keys only from configuration |
| Weak HMAC secret | short secret brute-forced offline from one token | 256 random bits from a secret manager |
| Token replay | stolen bearer token reused | short expiry; sender-constrained tokens (mTLS-bound or DPoP) |

## Common mistakes

- Decoding the payload and trusting it without verifying (common in API gateways written by hand).
- Comparing signatures with `equals`, which leaks timing; use `MessageDigest.isEqual`.
- Huge tokens (hundreds of permissions) sent on every request and logged everywhere.
- No `aud` check, so a token for service A works on service B.

## Interview questions

??? question "Why RS256 or ES256 instead of HS256 in a microservice platform?"
    With HMAC every verifier holds the signing secret, so any compromised service can mint tokens for every other. With asymmetric keys services hold only public keys; only the issuer can sign. **Follow-up:** "How do services get the keys?" From the issuer's JWKS endpoint, cached, refreshed on an unknown `kid`.

??? question "Explain algorithm confusion."
    A server using a library that picks the algorithm from the token header expects RS256. The attacker creates a token with `alg: HS256` and signs it with HMAC using the server's **public** key as the secret. A naive library verifies it with HMAC and the same public key, and it passes. Pin the algorithm per key.

??? question "Can you revoke a JWT?"
    Not by itself. Keep expiry short, revoke the refresh token, and add a deny-list or "not before" check at the gateway for urgent cases.

## Exercises

1. Extend `Hs256Jwt.verify` to check `exp` against a supplied clock and reject tokens with `alg` other than `HS256`.
2. Design a key rotation runbook for an issuer whose access tokens live 15 minutes and whose JWKS is cached for an hour.

## Summary

A JWT is a signed, readable claims set. Verify with a pinned algorithm and a key chosen by `kid` from the configured JWKS, check issuer, audience and time claims, prefer asymmetric signatures across services, rotate keys by publishing first and retiring last, and keep tokens short-lived because revocation is not built in.
