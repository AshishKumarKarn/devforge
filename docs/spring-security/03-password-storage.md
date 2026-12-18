---
level: Intermediate
summary: Storing passwords safely, the DelegatingPasswordEncoder's {id} format, bcrypt costs measured at 76, 294 and 585 ms per check for strengths 10, 12 and 13, PBKDF2 defaults, bcrypt's 72-byte limit now rejected in Spring Security 7, a runnable JDK implementation of salted slow hashing with upgrade on login, and protecting login from brute force and credential stuffing.
objectives:
  - Store passwords with an adaptive, salted hash and migrate old ones
  - Choose a work factor from measured cost
  - Defend login against guessing and stuffing
related: [spring-security/02-authentication-and-the-security-context.md, hld/00-foundations/19-security-building-blocks/01-sessions-and-tokens.md, spring-security/10-production-hardening.md]
refs: [ss-password-storage, owasp-pwstorage]
---
# Password storage

Store a password so that a stolen database does not give attackers the passwords: a **unique salt** per user (identical passwords get different hashes), and a **deliberately slow** function (each guess is expensive). Never encrypt passwords (keys leak) and never use a fast hash such as SHA-256 alone.

## What Spring does

```text title="Observed: PasswordEncoderFactories.createDelegatingPasswordEncoder(), Spring Security 7.2.1"
encode("correct horse battery staple")
  {bcrypt}$2a$10$ZcjfexB4QcuLAgJ4FnoiU.yKGWmmRkb8oGluQmGqdfcNZ5JAmT1uG
matches right password: true, wrong: false
"{noop}secret" matches "secret": true, upgradeEncoding: true
"secret" with no {id} prefix: IllegalArgumentException, each password must have a password encoding prefix
```

- The `{id}` prefix names the algorithm, so one store can hold several during a migration. New hashes use bcrypt.
- In `$2a$10$...`, `10` is the cost: 2^10 rounds. The next 22 characters are the salt, the rest the hash.
- `upgradeEncoding` tells Spring the stored value uses an outdated encoder; with a `UserDetailsPasswordService` bean, Spring re-hashes the password on the next successful login.

```text title="Observed: cost per check on this laptop, Spring Security 7.2.1"
bcrypt strength 10:  76 ms per check
bcrypt strength 12: 294 ms per check
bcrypt strength 13: 585 ms per check
pbkdf2 (v5.8 defaults, 310,000 iterations): 51 ms per check
bcrypt with a 75-byte password: IllegalArgumentException, password cannot be more than 72 bytes
```

Each strength step doubles the cost. Pick the highest your login capacity allows (a check of a few hundred milliseconds is common), and remember the cost is paid on every login: 50 logins per second at 300 ms uses 15 CPU cores. Spring Security 7 **rejects** passwords over bcrypt's 72-byte input limit instead of silently ignoring the rest; limit password length in validation, or use Argon2 or PBKDF2 if you need longer ones. Argon2 (memory-hard, OWASP's first choice) needs the BouncyCastle library on the classpath.

## The mechanism, on the JDK

```java title="PasswordStorage.java"
import java.security.*;
import java.security.spec.KeySpec;
import java.util.*;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/** How a delegating password store works: {id}hash, a salt per user, slow hashing, constant-time compare, upgrade on login. */
public class PasswordStorage {
    static final SecureRandom RANDOM = new SecureRandom();
    static final int ITERATIONS = 310_000;                         // Spring's PBKDF2 defaults for 5.8 and later

    static String pbkdf2(String password) throws Exception {
        byte[] salt = new byte[16]; RANDOM.nextBytes(salt);
        return "{pbkdf2}" + Base64.getEncoder().encodeToString(salt) + "$" + Base64.getEncoder().encodeToString(derive(password, salt));
    }

    static byte[] derive(String password, byte[] salt) throws Exception {
        KeySpec spec = new PBEKeySpec(password.toCharArray(), salt, ITERATIONS, 256);
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
    }

    static boolean matches(String password, String stored) throws Exception {
        String id = stored.substring(1, stored.indexOf('}')), rest = stored.substring(stored.indexOf('}') + 1);
        return switch (id) {
            case "noop" -> MessageDigest.isEqual(password.getBytes(), rest.getBytes());
            case "pbkdf2" -> {
                String[] p = rest.split("\\$");
                byte[] expected = Base64.getDecoder().decode(p[1]);
                yield MessageDigest.isEqual(expected, derive(password, Base64.getDecoder().decode(p[0])));   // constant time
            }
            default -> throw new IllegalArgumentException("no encoder for id " + id);
        };
    }

    public static void main(String[] args) throws Exception {
        Map<String, String> users = new LinkedHashMap<>();
        users.put("asha", pbkdf2("correct horse battery staple"));
        users.put("ravi", "{noop}letmein");                          // legacy row from an old system

        String a1 = users.get("asha"), a2 = pbkdf2("correct horse battery staple");
        System.out.println("same password, different stored values (salt): " + !a1.equals(a2));
        System.out.println("asha, right password: " + matches("correct horse battery staple", a1));
        System.out.println("asha, wrong password: " + matches("Tr0ub4dor&3", a1));

        // Login for ravi: check with the old encoder, then re-hash with the current one (upgrade on login).
        if (matches("letmein", users.get("ravi")) && !users.get("ravi").startsWith("{pbkdf2}")) {
            users.put("ravi", pbkdf2("letmein"));
            System.out.println("ravi logged in, stored value upgraded to " + users.get("ravi").substring(0, 8) + "...");
        }
        System.out.println("ravi, right password after upgrade: " + matches("letmein", users.get("ravi")));

        long t = System.nanoTime(); matches("guess", a1);
        System.out.println("one check costs tens of milliseconds by design: " + ((System.nanoTime() - t) > 5_000_000));
    }
}
```

```text title="Output"
same password, different stored values (salt): true
asha, right password: true
asha, wrong password: false
ravi logged in, stored value upgraded to {pbkdf2}...
ravi, right password after upgrade: true
one check costs tens of milliseconds by design: true
```

- `MessageDigest.isEqual` compares in constant time, so response time does not leak how many bytes matched.
- The upgrade happens only at login, because that is the only time the plain password is available. Old `{noop}` or `{MD5}` rows remain weak until each user logs in; for very old hashes, wrap them (`bcrypt(md5)`) in a one-off migration instead of waiting.

## Engineering scenario

A breached competitor's password list started appearing in login attempts against a team's site. Their passwords were bcrypt at strength 10, but some users had reused passwords from the breached site, and attackers logged in with them directly: slow hashing does not help when the attacker already knows the password. The team added breached-password checks at registration and login and MFA prompts for suspicious logins ([hardening](10-production-hardening.md)).

## Common mistakes

- Fast hashes (SHA-256, MD5) with or without salt.
- One global salt, or no salt.
- A work factor chosen once in 2015 and never revisited.
- Passwords in logs, error messages or analytics events.
- Truncating long passwords silently.

## Interview questions

??? question "How should passwords be stored?"
    With a slow, salted, adaptive function: Argon2id, bcrypt or PBKDF2 with a high work factor, a unique random salt per password stored alongside, and a version or algorithm id so the scheme can be upgraded on login. Compare in constant time.

??? question "What is DelegatingPasswordEncoder for?"
    It prefixes each hash with {id} for the algorithm and dispatches matches to the right encoder, so a system can migrate from old encodings to bcrypt or Argon2 gradually, re-hashing on successful login.

## Exercises

1. Measure `PasswordStorage` at 600,000 iterations on your machine. What login rate can one core sustain?
2. Design a migration for 5 million passwords stored as unsalted SHA-1 without waiting for users to log in.

## Summary

Use the delegating encoder: bcrypt by default with a measured cost, `{id}` prefixes for migration and re-hash on login. Salt every password, compare in constant time, respect bcrypt's 72-byte limit, and remember that slow hashing does not stop reuse of passwords leaked elsewhere.
