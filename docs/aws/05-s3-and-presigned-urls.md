---
level: Intermediate
summary: Amazon S3 for application engineers, buckets, keys and strong read-after-write consistency, storage classes and lifecycle rules, presigned URLs with a runnable SigV4 signer that reproduces the signature from the S3 documentation, multipart upload, encryption and access control.
objectives:
  - Use S3 correctly for application data and user uploads
  - Explain how presigned URLs and SigV4 work
  - Choose storage classes, encryption and access controls
related: [hld/00-foundations/04-building-blocks/09-object-storage.md, aws/02-iam-and-policy-evaluation.md, aws/09-java-on-aws.md]
refs: [aws-s3, s3-consistency, aws-sigv4-query, s3-presign, s3-mpu]
---
# S3 and presigned URLs

## The model

- A **bucket** (globally unique name, in one Region) holds **objects** under **keys**. The "folders" are just key prefixes.
- Objects are immutable blobs up to 5 TB, written whole. To change a byte, write a new object (or version).
- **Strong read-after-write consistency** since December 2020: after a successful PUT, every GET and LIST sees it. There are no conditional appends, but conditional writes (`If-None-Match`, `If-Match` on ETags) let you build create-if-absent and compare-and-swap.
- Designed for 11 nines of durability across at least three AZs (except One Zone classes).
- Throughput scales per prefix: at least 3,500 writes and 5,500 reads per second per prefix, so spread hot workloads across prefixes.

## Presigned URLs, and SigV4 by hand

A presigned URL lets a browser upload or download one object directly from S3 for a limited time, without credentials and without the bytes passing through your service. Your service signs the URL with its role's credentials. The signature is AWS Signature Version 4, the same scheme every AWS API call uses. This program implements it with only the JDK, using the example from the S3 documentation:

```java title="PresignedUrl.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** AWS Signature Version 4 for an S3 presigned GET, with only the JDK. Inputs are the example from the S3 documentation. */
public class PresignedUrl {
    static byte[] hmac(byte[] key, String data) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(data.getBytes(StandardCharsets.UTF_8));
    }
    static String sha256Hex(String s) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));
    }

    public static void main(String[] args) throws Exception {
        String accessKey = "AKIAIOSFODNN7EXAMPLE", secretKey = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY";
        String region = "us-east-1", service = "s3", date = "20130524", time = "20130524T000000Z";
        String host = "examplebucket.s3.amazonaws.com", path = "/test.txt";
        String scope = date + "/" + region + "/" + service + "/aws4_request";

        // 1. Canonical request: method, path, sorted query, headers, signed headers, payload hash
        String query = "X-Amz-Algorithm=AWS4-HMAC-SHA256"
            + "&X-Amz-Credential=" + accessKey + "%2F" + scope.replace("/", "%2F")
            + "&X-Amz-Date=" + time + "&X-Amz-Expires=86400&X-Amz-SignedHeaders=host";
        String canonical = "GET\n" + path + "\n" + query + "\nhost:" + host + "\n\nhost\nUNSIGNED-PAYLOAD";

        // 2. String to sign: algorithm, time, scope, hash of the canonical request
        String toSign = "AWS4-HMAC-SHA256\n" + time + "\n" + scope + "\n" + sha256Hex(canonical);

        // 3. Signing key: derived per date, region and service, so a leaked derived key is narrowly scoped
        byte[] kDate = hmac(("AWS4" + secretKey).getBytes(StandardCharsets.UTF_8), date);
        byte[] kSigning = hmac(hmac(hmac(kDate, region), service), "aws4_request");
        String signature = HexFormat.of().formatHex(hmac(kSigning, toSign));

        System.out.println("signature " + signature);
        System.out.println("matches the S3 documentation example: "
            + signature.equals("aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"));
        System.out.println("https://" + host + path + "?" + query + "&X-Amz-Signature=" + signature.substring(0, 16) + "...");
    }
}
```

```text title="Output"
signature aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404
matches the S3 documentation example: true
https://examplebucket.s3.amazonaws.com/test.txt?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIAIOSFODNN7EXAMPLE%2F20130524%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20130524T000000Z&X-Amz-Expires=86400&X-Amz-SignedHeaders=host&X-Amz-Signature=aeeed9bbccd4d02e...
```

The signature matches the documented value, so the steps are exactly AWS's: a canonical request, a string to sign that includes the time and **scope** (date, Region, service), and a signing key derived through a chain of HMACs. S3 recomputes the same signature with the secret it knows and compares. Changing any signed part (key, expiry, method) invalidates the URL. In real code, use the SDK's `S3Presigner` ([lesson 9](09-java-on-aws.md)).

```mermaid
sequenceDiagram
    %% narration: The browser asks the service for an upload URL. The service checks the user may upload, signs a short-lived URL
    %% narration: for one key with its role credentials, and returns it. The browser uploads directly to S3, which verifies the
    %% narration: signature and expiry. S3 then emits an event so the service can process the new object.
    participant B as browser
    participant S as orders service
    participant S3 as Amazon S3
    participant Q as SQS, object-created events
    B->>S: POST /invoices/upload-url
    S->>S: authorize the user, choose key orders/123/inv.pdf
    S->>S: SigV4 presign PUT, 10 minutes, content-type fixed
    S-->>B: presigned URL
    B->>S3: PUT the file bytes to the URL
    S3->>S3: recompute signature, check expiry and scope
    S3-->>B: 200, ETag
    S3->>Q: ObjectCreated event
    Q-->>S: process, virus scan, record metadata
```

- A presigned URL is valid for at most the lifetime of the credentials that signed it. A URL signed with temporary role credentials dies when they expire, even if you asked for 7 days.
- Anyone with the URL can use it until it expires. Keep expiry short, and fix the key and content type in the signature.
- For large uploads, presign **multipart upload** parts (5 MB to 5 GB each, up to 10,000 parts), and add a lifecycle rule that aborts incomplete multipart uploads, which are otherwise billed forever.

## Storage classes and lifecycle

| Class | Use |
|---|---|
| Standard | Frequently accessed data |
| Intelligent-Tiering | Unknown or changing access patterns; moves objects between tiers automatically |
| Standard-IA, One Zone-IA | Infrequent access, retrieval fee; One Zone loses data if the AZ is lost |
| Glacier Instant, Flexible, Deep Archive | Archives; retrieval from milliseconds to hours |

Lifecycle rules move objects between classes and expire them (old logs, old versions, incomplete uploads).

## Security

- **Block Public Access** on at the account level. Public content goes through CloudFront with origin access control.
- Encryption at rest is always on (SSE-S3 by default since 2023); use **SSE-KMS** for key-level access control and audit.
- **Bucket policies** for cross-account access and to require TLS (`aws:SecureTransport`) or a VPC endpoint (`aws:SourceVpce`).
- **Versioning** and **Object Lock** protect against deletes and ransomware.

## Interview angle

??? question "How do you let users upload large files without them passing through your servers?"
    The service authorizes the user and returns a short-lived presigned PUT (or multipart upload part URLs) for one specific key. The browser uploads straight to S3, which validates the SigV4 signature and expiry. An S3 event then triggers processing. Add a lifecycle rule to abort incomplete multipart uploads.

??? question "Is S3 eventually consistent?"
    Not since December 2020. S3 gives strong read-after-write consistency for PUTs and DELETEs, including LIST. Conditional writes on ETags or `If-None-Match` add create-if-absent and compare-and-swap.
