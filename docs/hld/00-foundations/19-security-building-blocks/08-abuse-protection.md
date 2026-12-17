---
level: Senior
summary: Rate limiting for abuse versus fairness, credential stuffing and bot defences, WAFs, and signed requests with timestamps and nonces to stop tampering and replay (with a runnable HMAC request signer).
objectives:
  - Separate abuse protection from fair-usage limits
  - Defend login and signup endpoints against credential stuffing and fake accounts
  - Sign requests so they cannot be modified or replayed
related: [hld/04-load-balancing/rate-limiting.md, hld/14-famous-system-designs/rate-limiter.md, hld/00-foundations/15-resilience-patterns/03-load-shedding-and-backpressure.md]
refs: [owasp-cred-stuffing, owasp-api, aws-sigv4, stripe-rl]
---
# Abuse protection

## Two different jobs for rate limits

| | Fairness limits | Abuse limits |
|---|---|---|
| Goal | share capacity between well-behaved customers | stop attackers and scrapers |
| Key | API key, tenant, plan | IP, device fingerprint, account, card, phone number, ASN |
| Response | 429 with `Retry-After`, documented | often silent: delay, challenge, fake success, block |
| Tuning | generous, predictable | adaptive, kept secret |

Fairness limits are a product feature (see [rate limiting](../../04-load-balancing/rate-limiting.md)). Abuse limits are a security control: the attacker adapts, so you combine many signals.

## Credential stuffing and account takeover

Attackers replay username and password pairs leaked from other sites, at low rates from thousands of residential IPs.

```mermaid
flowchart LR
    R["login request"] --> E["edge: WAF, bot score, IP reputation"]
    E --> L["limits per IP, per account, per device, globally on failures"]
    L --> RISK{"risk score"}
    RISK -->|"low"| OK["password check"]
    RISK -->|"medium"| CH["challenge: CAPTCHA or proof of work"]
    RISK -->|"high"| MFA["step-up MFA or block"]
    OK --> BR["check password against breached-password list"]
```

Defences that work together:

- **MFA and passkeys** (WebAuthn): the strongest defence; stolen passwords stop being enough.
- Limits per **account** as well as per IP, since distributed attacks use one attempt per IP.
- A **global** failed-login rate alarm: a fleet-wide spike in failures is the signal.
- Check new passwords against breached-password corpora.
- Uniform responses and timing for "unknown user" and "wrong password" to prevent account enumeration.
- Notify users of new-device logins.

## Bots and fake accounts

Signals: request rate, header order and TLS fingerprint, JavaScript challenge results, device attestation on mobile, email and phone reputation, velocity (accounts per device or card). Responses range from invisible scoring to challenges to **shadow banning** (accept but ignore), which stops the attacker learning what tripped the detector.

## WAF

A web application firewall at the edge blocks known attack patterns (SQL injection, path traversal), applies managed bot rules and geo or IP blocks, and absorbs volumetric attacks with the CDN. It is a **filter**, not a fix: the application must still validate input and authorize every request.

## Signed requests and replay protection

For server-to-server APIs and webhooks, a bearer token proves who you are but does not stop someone who captures a request from replaying it or a proxy from altering it. **Request signing** (AWS SigV4, Stripe and GitHub webhook signatures) signs the method, path, body hash and a timestamp with a shared secret:

```java title="SignedRequest.java"
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

public class SignedRequest {
    static final byte[] SECRET = "whsec_demo_shared_secret".getBytes(StandardCharsets.UTF_8);
    static final long WINDOW_SECONDS = 300;
    static final Set<String> seenNonces = new HashSet<>();

    static String sign(String method, String path, String body, long ts, String nonce) throws Exception {
        String bodyHash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(body.getBytes(StandardCharsets.UTF_8)));
        String canonical = String.join("\n", method, path, bodyHash, Long.toString(ts), nonce);
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(SECRET, "HmacSHA256"));
        return HexFormat.of().formatHex(mac.doFinal(canonical.getBytes(StandardCharsets.UTF_8)));
    }

    static String verify(String method, String path, String body, long ts, String nonce, String sig, long now) throws Exception {
        if (Math.abs(now - ts) > WINDOW_SECONDS) return "rejected: outside time window";
        byte[] expected = sign(method, path, body, ts, nonce).getBytes(StandardCharsets.US_ASCII);
        if (!MessageDigest.isEqual(expected, sig.getBytes(StandardCharsets.US_ASCII))) return "rejected: bad signature";
        if (!seenNonces.add(nonce)) return "rejected: replayed nonce";
        return "accepted";
    }

    public static void main(String[] args) throws Exception {
        long now = 1_800_000_000L;
        String body = "{\"amount\":500,\"currency\":\"EUR\"}";
        String sig = sign("POST", "/v1/transfers", body, now, "n-81f2");

        System.out.println("original:        " + verify("POST", "/v1/transfers", body, now, "n-81f2", sig, now + 2));
        System.out.println("replayed:        " + verify("POST", "/v1/transfers", body, now, "n-81f2", sig, now + 40));
        System.out.println("amount changed:  " + verify("POST", "/v1/transfers", body.replace("500", "50000"), now, "n-9a10", sig, now + 2));
        System.out.println("captured old:    " + verify("POST", "/v1/transfers", body, now, "n-77c3", sig, now + 3600));
    }
}
```

```text title="Output"
original:        accepted
replayed:        rejected: replayed nonce
amount changed:  rejected: bad signature
captured old:    rejected: outside time window
```

- The **timestamp window** bounds how long a captured request is useful; the **nonce** store only needs to remember nonces for that window (a Redis set with a TTL).
- Signing the **body hash** stops tampering in transit or in a misbehaving proxy.
- Compare signatures in constant time.

## Common mistakes

- Only per-IP limits on login.
- Different error messages for unknown accounts and wrong passwords.
- Webhook receivers that do not verify signatures, or verify them but accept any timestamp.
- Treating the WAF as the input validation layer.

## Interview questions

??? question "How do you protect a login endpoint?"
    MFA or passkeys first; then layered limits per account, IP, device and globally on failures; risk scoring that escalates to challenges or step-up MFA; breached-password checks; uniform responses; alerts on fleet-wide failure spikes. **Follow-up:** "The attack uses 50,000 residential IPs, one attempt each." Per-account limits, device and TLS fingerprints, global failure-rate detection, and forcing MFA for risky logins handle what per-IP limits cannot.

??? question "How do you make webhooks safe for the receiver?"
    Sign each delivery with an HMAC over the timestamp and body using a per-endpoint secret; the receiver verifies in constant time, rejects timestamps outside a few minutes, deduplicates by event id, and rotates secrets with two valid versions during rotation.

## Summary

Fairness limits share capacity; abuse limits fight adaptive attackers with many signals and quiet responses. Protect logins with MFA, multi-key limits and risk-based challenges, use a WAF as a filter rather than a fix, and sign machine-to-machine requests with timestamps and nonces to stop tampering and replay.
