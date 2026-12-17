---
level: Senior
priority: critical
summary: Encryption in transit and at rest, envelope encryption with a key management service (with a runnable AES-GCM program), key rotation, crypto-shredding, and managing application secrets.
objectives:
  - Explain envelope encryption and why a KMS never sees your data
  - Rotate keys without re-encrypting every record
  - Store, deliver and rotate application secrets safely
related: [hld/13-security/api-and-data.md, hld/13-security/index.md, hld/00-foundations/04-building-blocks/09-object-storage.md]
refs: [aws-envelope, nist-gcm, owasp-secrets, owasp-crypto]
---
# Secrets and envelope encryption

## Three layers of encryption

| Layer | Protects against | Typical mechanism |
|---|---|---|
| In transit | network eavesdropping, tampering | TLS 1.3, mTLS |
| At rest (storage level) | stolen disks, backups, decommissioned hardware | disk or volume encryption managed by the platform |
| Application level | a compromised database user, an operator, a leaked backup | the application encrypts fields before storing them |

Storage-level encryption is transparent to anyone who can query the database. Encrypt **sensitive fields** (card numbers, national ids, health data) at the application level too.

## Envelope encryption

You cannot send every record to a hardware security module: it would be slow and would expose data to the key service. Instead, use two levels of keys:

- A **key encryption key (KEK)** lives inside the KMS or HSM and never leaves it.
- A **data encryption key (DEK)** is generated per record, file or tenant, used locally with AES-GCM, then **wrapped** (encrypted) by the KEK. The wrapped DEK is stored next to the ciphertext.

```mermaid
sequenceDiagram
    participant App as Application
    participant KMS as KMS (holds KEK)
    participant DB as Storage
    App->>KMS: GenerateDataKey(kek-id)
    KMS-->>App: plaintext DEK and DEK wrapped by KEK
    App->>App: encrypt record with DEK (AES-GCM), then discard plaintext DEK
    App->>DB: store ciphertext, IV and wrapped DEK
    Note over App,DB: Reading
    App->>DB: load ciphertext, IV, wrapped DEK
    App->>KMS: Decrypt(wrapped DEK)
    KMS-->>App: plaintext DEK (if the caller is authorized)
    App->>App: decrypt record
```

The KMS only ever sees 32-byte keys, logs every unwrap (an audit trail of who decrypted what), and enforces access policies. This program simulates the flow with the JDK; the "KMS" is a local key here:

```java title="EnvelopeEncryption.java"
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.security.SecureRandom;
import java.util.Arrays;

public class EnvelopeEncryption {
    static final SecureRandom RNG = new SecureRandom();
    record Sealed(byte[] iv, byte[] ciphertext, byte[] wrappedDek) {}

    static SecretKey newAesKey() throws Exception {
        KeyGenerator g = KeyGenerator.getInstance("AES");
        g.init(256);
        return g.generateKey();
    }

    static byte[] gcm(int mode, Key key, byte[] iv, byte[] data, byte[] aad) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(mode, key, new GCMParameterSpec(128, iv));
        c.updateAAD(aad);              // authenticated but not encrypted: binds ciphertext to its record
        return c.doFinal(data);
    }

    static Sealed seal(SecretKey kek, String plaintext, byte[] recordId) throws Exception {
        SecretKey dek = newAesKey();
        byte[] iv = new byte[12], kiv = new byte[12];
        RNG.nextBytes(iv); RNG.nextBytes(kiv);
        byte[] ct = gcm(Cipher.ENCRYPT_MODE, dek, iv, plaintext.getBytes(StandardCharsets.UTF_8), recordId);
        byte[] wrapped = gcm(Cipher.ENCRYPT_MODE, kek, kiv, dek.getEncoded(), new byte[0]); // done inside the KMS
        byte[] wrappedWithIv = new byte[12 + wrapped.length];
        System.arraycopy(kiv, 0, wrappedWithIv, 0, 12);
        System.arraycopy(wrapped, 0, wrappedWithIv, 12, wrapped.length);
        return new Sealed(iv, ct, wrappedWithIv);
    }

    static String open(SecretKey kek, Sealed s, byte[] recordId) throws Exception {
        byte[] kiv = Arrays.copyOf(s.wrappedDek(), 12);
        byte[] dekBytes = gcm(Cipher.DECRYPT_MODE, kek, kiv, Arrays.copyOfRange(s.wrappedDek(), 12, s.wrappedDek().length), new byte[0]);
        SecretKey dek = new javax.crypto.spec.SecretKeySpec(dekBytes, "AES");
        return new String(gcm(Cipher.DECRYPT_MODE, dek, s.iv(), s.ciphertext(), recordId), StandardCharsets.UTF_8);
    }

    public static void main(String[] args) throws Exception {
        SecretKey kek = newAesKey();
        byte[] id = "customer:42".getBytes(StandardCharsets.UTF_8);
        Sealed s = seal(kek, "PAN 4111-1111-1111-1111", id);
        System.out.println("ciphertext bytes: " + s.ciphertext().length + " (23 plaintext + 16 tag)");
        System.out.println("wrapped DEK bytes: " + s.wrappedDek().length + " (12 IV + 32 key + 16 tag)");
        System.out.println("decrypted: " + open(kek, s, id));

        s.ciphertext()[0] ^= 1; // flip one bit
        try { open(kek, s, id); } catch (AEADBadTagException e) { System.out.println("tampered ciphertext rejected"); }
        s.ciphertext()[0] ^= 1;
        try { open(kek, s, "customer:43".getBytes(StandardCharsets.UTF_8)); }
        catch (AEADBadTagException e) { System.out.println("ciphertext moved to another record rejected"); }
        try { open(newAesKey(), s, id); } catch (AEADBadTagException e) { System.out.println("wrong KEK rejected"); }
    }
}
```

```text title="Output"
ciphertext bytes: 39 (23 plaintext + 16 tag)
wrapped DEK bytes: 60 (12 IV + 32 key + 16 tag)
decrypted: PAN 4111-1111-1111-1111
tampered ciphertext rejected
ciphertext moved to another record rejected
wrong KEK rejected
```

Notes on the code:

- **AES-GCM** gives confidentiality and integrity; any bit flip fails the tag check.
- **Never reuse an IV with the same key** in GCM; it breaks both confidentiality and integrity. A random 96-bit IV per message is fine for up to about 2^32 messages per key, which is another reason for per-record DEKs.
- **Additional authenticated data** (the record id) stops an attacker with database access from swapping ciphertexts between rows.

## Key rotation

- **Rotate the KEK**: the KMS keeps old versions for unwrapping and uses the new one for wrapping. Re-wrap DEKs lazily or in a background job; **records are not re-encrypted**, only 60-byte wrapped keys.
- **Rotate DEKs**: new data gets new DEKs; old data is re-encrypted only when a DEK may be compromised.
- **Crypto-shredding**: give each tenant or user their own DEK or KEK. Deleting the key makes all their data, including copies in backups, unreadable. Useful for erasure requests where backups cannot be edited.

## Application secrets

Database passwords, API keys and signing keys:

| Practice | Why |
|---|---|
| Keep them in a secret manager (Vault, AWS Secrets Manager, GCP Secret Manager) | access control, audit, versioning |
| Fetch at runtime with workload identity, not with another secret | removes "secret zero" |
| Prefer **dynamic** credentials (Vault issues a database user valid for 1 hour) | a leak expires by itself |
| Rotate automatically, with two valid versions during the overlap | no outage during rotation |
| Never in git, images, environment dumps or logs; scan for them in CI | the most common leak paths |

## Common mistakes

- "Encrypted at rest" as the only answer, when anyone with a query can read the data.
- A single static key for everything, never rotated.
- Hard-coded IVs or ECB mode.
- Secrets passed as plain environment variables that end up in crash reports.

## Interview questions

??? question "How do you store card numbers or national ids?"
    Minimise first (tokenise through a vault or payment provider so most systems never see them). Where stored, encrypt at the field level with envelope encryption: per-record or per-tenant DEKs with AES-GCM, KEK in a KMS or HSM, the record id as associated data, access to unwrap limited to the service that needs it, and every unwrap audited. **Follow-up:** "How do you search by card number?" Store a keyed hash (HMAC) of it in a separate column for equality lookups.

??? question "How do you rotate a KEK for a billion records?"
    You do not re-encrypt the records. The KMS creates a new key version; new DEKs are wrapped with it; a background job re-wraps old DEKs, which are tiny. The old key version stays available for unwrapping until the job finishes.

## Summary

Encrypt in transit, at rest and, for sensitive fields, in the application. Envelope encryption keeps the master key inside the KMS while data is encrypted locally with per-record keys; rotation re-wraps keys, not data; per-tenant keys enable crypto-shredding. Keep application secrets in a manager, fetched with workload identity and rotated automatically.
