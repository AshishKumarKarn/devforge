---
level: Staff
summary: Hardening a Spring application, login abuse with a runnable model showing that lockouts stop brute force but not credential stuffing while breached-password checks and MFA do, secrets and actuator exposure, error and logging hygiene, dependency and header checks, and a production checklist.
objectives:
  - Defend login against brute force and credential stuffing
  - Remove common exposure in Spring Boot applications
  - Run a security review of a Spring service
related: [hld/00-foundations/19-security-building-blocks/08-abuse-protection.md, spring-security/03-password-storage.md, hld/00-foundations/19-security-building-blocks/06-secrets-and-envelope-encryption.md]
refs: [owasp-cred-stuffing, owasp-secrets, owasp-api]
---
# Production hardening

## Login abuse

```java title="LoginThrottle.java"
import java.util.*;

/** Brute force hits one account from one place; credential stuffing tries many accounts from many places. One counter is not enough. */
public class LoginThrottle {
    static final int PER_ACCOUNT = 5, PER_IP = 20;     // failures allowed per 15 minutes

    record Attempt(String ip, String user, boolean correct) {}

    static int[] run(List<Attempt> attempts, boolean perAccount, boolean perIp, boolean breachedCheck, Set<String> breached) {
        Map<String, Integer> failsByUser = new HashMap<>(), failsByIp = new HashMap<>();
        int blocked = 0, compromised = 0;
        for (Attempt a : attempts) {
            if ((perAccount && failsByUser.getOrDefault(a.user(), 0) >= PER_ACCOUNT) || (perIp && failsByIp.getOrDefault(a.ip(), 0) >= PER_IP)) { blocked++; continue; }
            if (a.correct()) {
                if (breachedCheck && breached.contains(a.user())) { blocked++; continue; }   // known-breached password: force a reset
                compromised++;
            } else { failsByUser.merge(a.user(), 1, Integer::sum); failsByIp.merge(a.ip(), 1, Integer::sum); }
        }
        return new int[] {blocked, compromised};
    }

    public static void main(String[] args) {
        Random r = new Random(5);
        List<Attempt> bruteForce = new ArrayList<>();
        for (int i = 0; i < 1000; i++) bruteForce.add(new Attempt("203.0.113.9", "asha", i == 999));   // the 1000th guess is right

        // Stuffing: 20,000 leaked username/password pairs from another site, 2,000 rotating IPs, 1 try per account.
        // 1% of users reused the same password here.
        List<Attempt> stuffing = new ArrayList<>(); Set<String> breached = new HashSet<>();
        for (int i = 0; i < 20_000; i++) {
            boolean reused = r.nextInt(100) == 0;
            if (reused) breached.add("user" + i);
            stuffing.add(new Attempt("198.51.100." + r.nextInt(2000), "user" + i, reused));
        }
        String[] names = {"no limits", "per-account lockout", "per-account + per-IP", "+ breached-password check"};
        boolean[][] cfg = {{false, false, false}, {true, false, false}, {true, true, false}, {true, true, true}};
        System.out.printf("%-26s %-28s %s%n", "defence", "brute force on one account", "credential stuffing, 20,000 accounts");
        for (int i = 0; i < names.length; i++) {
            int[] b = run(bruteForce, cfg[i][0], cfg[i][1], cfg[i][2], Set.of());
            int[] s = run(stuffing, cfg[i][0], cfg[i][1], cfg[i][2], breached);
            System.out.printf("%-26s %-28s %d accounts taken over%n", names[i], b[1] == 1 ? "account taken over" : "blocked", s[1]);
        }
    }
}
```

```text title="Output"
defence                    brute force on one account   credential stuffing, 20,000 accounts
no limits                  account taken over           194 accounts taken over
per-account lockout        blocked                      194 accounts taken over
per-account + per-IP       blocked                      194 accounts taken over
+ breached-password check  blocked                      0 accounts taken over
```

- Per-account limits stop **brute force** on one account. Lock temporarily with increasing delays, not permanently, or attackers can lock users out on purpose.
- **Credential stuffing** tries each leaked pair once, from thousands of addresses, so neither per-account nor per-IP limits trigger. What helps: checking passwords against known breaches (k-anonymity range queries to a breach database), **multi-factor authentication** (Spring Security 7 has one-time tokens and passkeys built in, plus factor authorities to require them), device and risk signals, and bot detection at the edge.
- Return the same response for every failure, and log failures with the username hashed and the source address for detection.

## Exposure in Spring Boot

- **Actuator**: only `health` is exposed over HTTP by default; keep it that way (`management.endpoints.web.exposure.include=health,info`), run management on a separate port if possible, and secure anything else with a role. `env`, `heapdump` and `configprops` leak secrets.
- **Error responses**: Boot's default error page excludes stack traces and messages (`server.error.include-stacktrace=never`, `include-message=never`); do not turn them on in production.
- **Secrets**: from a secret manager or environment, never in `application.yml` in the repository. Rotate them; Spring Cloud Vault or the platform's secret mounts help.
- **Mass assignment**: bind requests to DTOs that contain only writable fields, never directly to entities with `role` or `ownerId` fields.
- **SSRF**: validate any URL a user provides before your server fetches it; block internal addresses and metadata endpoints.

## Logging and monitoring

Log authentication successes and failures, authorization denials, token validation errors and admin actions with the user id and request id, never passwords, tokens or full card numbers. Alert on spikes in 401s, 403s and login failures; publish `AuthenticationFailureBadCredentialsEvent` and `AuthorizationDeniedEvent` listeners to metrics.

## Dependencies and platform

Keep Spring Boot on a supported line and update patch releases promptly; scan dependencies in CI (OWASP Dependency-Check, GitHub Dependabot, Snyk). Run as a non-root user in the container, with a read-only filesystem where possible, behind TLS everywhere.

## A review checklist

| Area | Check |
|---|---|
| Chains | deny by default, specific chains first, CSRF where cookies are used |
| Authentication | strong password hashing, MFA for sensitive accounts, uniform failures, rate limits |
| Tokens | issuer and audience validated, short lifetimes, no tokens in browser storage |
| Authorization | object-level checks and second-user tests on every id-taking endpoint |
| Headers | HSTS, CSP, frame options, no-store on authenticated pages |
| Exposure | actuator limited, no stack traces, secrets out of the repository |
| Operations | security events logged and alerted, dependencies scanned |

## Engineering scenario

A scan of a company's public IP ranges by an external researcher found an internal admin service with `management.endpoints.web.exposure.include=*` reachable through a misconfigured load balancer. `/actuator/env` showed masked values, but `/actuator/heapdump` returned the heap, and with it the database password. The fixes: management on a separate port bound to the internal network, exposure limited to health and metrics, a rotated password, and a CI check that fails on `exposure.include=*`.

## Common mistakes

- Permanent lockouts that let attackers deny service to users.
- Exposing all actuator endpoints.
- Secrets in configuration files in Git.
- Binding request bodies to entities.
- No alerts on authentication failures.

## Interview questions

??? question "How do you protect a login endpoint?"
    Uniform responses and timing, per-account throttling with temporary lockout, per-source rate limits, breached-password checks, MFA (especially for privileged accounts), bot detection at the edge, and monitoring of failure rates. Lockouts alone do not stop credential stuffing.

??? question "What Spring Boot settings would you review before going to production?"
    Actuator exposure and management port, error detail settings, CORS and CSRF configuration, session cookie flags, the JWT issuer and audience, password encoder strength, secrets sources and logging of sensitive data.

## Exercises

1. Add MFA to `LoginThrottle`: what share of stuffed accounts is still taken over if 60% of users enrolled?
2. Write a CI check that fails the build if any `application*.yml` exposes more than `health`, `info` and `metrics`.

## Summary

Lockouts stop brute force; breached-password checks and MFA stop credential stuffing. Keep actuator and error details closed, secrets out of the repository and request binding narrow. Log and alert on security events, scan dependencies, and review every service against a short checklist.
