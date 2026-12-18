---
level: Senior
summary: Artifacts, versions and the software supply chain, semantic versioning with a runnable comparator and range check, lockfiles and reproducible builds, SBOMs, signing with Sigstore and provenance with SLSA, and dependency update hygiene.
objectives:
  - Version artifacts and APIs so consumers can upgrade safely
  - Make builds reproducible and dependencies pinned
  - Explain SBOMs, signing and provenance
related: [devops/03-pipelines-in-practice.md, kubernetes/01-containers-from-first-principles.md, spring-security/10-production-hardening.md]
refs: [semver, slsa, cyclonedx, sigstore]
---
# Artifacts, versions and the supply chain

## Semantic versioning

`MAJOR.MINOR.PATCH`: increment **MAJOR** for incompatible changes, **MINOR** for backward-compatible features, **PATCH** for backward-compatible fixes. Pre-releases (`2.0.0-rc.1`) sort before their release.

```java title="SemVer.java"
import java.util.*;
import java.util.stream.Stream;

/** Semantic versioning: MAJOR breaks compatibility, MINOR adds, PATCH fixes. Pre-releases sort before their release. */
public class SemVer {
    record V(int major, int minor, int patch, String pre) implements Comparable<V> {
        static V parse(String s) {
            String[] p = s.split("-", 2), n = p[0].split("\\.");
            return new V(Integer.parseInt(n[0]), Integer.parseInt(n[1]), Integer.parseInt(n[2]), p.length > 1 ? p[1] : "");
        }
        public int compareTo(V o) {
            int c = Comparator.comparingInt(V::major).thenComparingInt(V::minor).thenComparingInt(V::patch).compare(this, o);
            if (c != 0) return c;
            if (pre.isEmpty() || o.pre.isEmpty()) return pre.isEmpty() ? (o.pre.isEmpty() ? 0 : 1) : -1;
            return pre.compareTo(o.pre);                     // simplified: the spec compares dot-separated identifiers, numbers numerically
        }
        boolean caretAllows(V candidate) { return candidate.major == major && candidate.compareTo(this) >= 0 && candidate.pre.isEmpty(); }   // ^1.4.0
        public String toString() { return major + "." + minor + "." + patch + (pre.isEmpty() ? "" : "-" + pre); }
    }

    public static void main(String[] args) {
        List<V> vs = new ArrayList<>(Stream.of("1.10.0", "1.2.0", "2.0.0-rc.1", "1.4.2", "2.0.0", "1.4.10").map(V::parse).toList());
        Collections.sort(vs);
        System.out.println("sorted: " + vs + "   (a string sort would put 1.10.0 before 1.2.0)");
        V base = V.parse("1.4.0");
        for (V c : vs) System.out.println("^1.4.0 accepts " + c + ": " + base.caretAllows(c));
    }
}
```

```text title="Output"
sorted: [1.2.0, 1.4.2, 1.4.10, 1.10.0, 2.0.0-rc.1, 2.0.0]   (a string sort would put 1.10.0 before 1.2.0)
^1.4.0 accepts 1.2.0: false
^1.4.0 accepts 1.4.2: true
^1.4.0 accepts 1.4.10: true
^1.4.0 accepts 1.10.0: true
^1.4.0 accepts 2.0.0-rc.1: false
^1.4.0 accepts 2.0.0: false
```

- Versions compare **numerically per part**: `1.10.0` is newer than `1.2.0`, which string sorting gets wrong.
- A caret range (`^1.4.0`, npm's default) accepts any compatible 1.x from 1.4.0 up. Maven and Gradle have their own range syntax, but most Java builds pin exact versions, and should.
- Semver is a promise about your **API**. For services, the contract is the API itself ([versioning APIs](../microservices/02-api-contracts-and-versioning.md)); for libraries, the version tells consumers what they can upgrade blindly.

## Reproducible, pinned builds

- **Pin every dependency** exactly, including transitive ones: Gradle dependency locking, Maven with a managed BOM and enforcer rules, `package-lock.json` for npm.
- **Pin base images by digest** and tools by version. A build that pulls `latest` of anything is not reproducible.
- **Verify checksums** of downloaded artifacts (Gradle dependency verification, Maven's checksum policy).
- **Reproducible builds** (same source, same bytes) let anyone verify that a binary came from the claimed source.

## SBOMs, signing and provenance

```mermaid
flowchart LR
    %% narration: The pipeline builds from pinned sources, then produces three things with the artifact: an SBOM listing every component,
    %% narration: a signature proving who published it, and provenance describing how and from what it was built. The cluster's
    %% narration: admission policy verifies the signature and provenance before running the image.
    S["source at a commit, pinned dependencies"] --> B["CI build, isolated runner"]
    B --> A["image by digest"]
    B --> SB["SBOM: CycloneDX or SPDX"]
    B --> SG["signature: Sigstore cosign, keyless via OIDC"]
    B --> PV["provenance: SLSA attestation"]
    A --> V["admission policy verifies signature and provenance"]
    SG --> V
    PV --> V
    V --> R["runs in production"]
```

| Artefact | Answers | Tools |
|---|---|---|
| **SBOM** | What is inside this image or jar? When the next Log4Shell lands, which services are affected? | CycloneDX or SPDX, generated in the build (Syft, CycloneDX Maven plugin) |
| **Signature** | Did our pipeline publish this, unmodified? | Sigstore `cosign`, keyless signing with the CI's OIDC identity |
| **Provenance** | How, where and from which source was it built? | SLSA build provenance, GitHub artifact attestations |
| **Vulnerability scan** | Which known CVEs affect the components? | Trivy, Grype, Dependabot, OWASP Dependency-Check |

SLSA levels describe how hard the build is to tamper with, from documented provenance to hardened, isolated builders.

## Dependency hygiene

- Automated update pull requests (Dependabot, Renovate) in **small, frequent batches** with CI as the safety net. Falling years behind turns upgrades into projects.
- Prefer fewer, well-maintained dependencies. Every dependency is code you run.
- Watch for **typosquatting and dependency confusion**: use a private registry or proxy with explicit scopes for internal packages.

## Interview angle

??? question "How do you protect a build from supply-chain attacks?"
    Pin and verify dependencies and base images, build on isolated ephemeral runners from reviewed source, generate an SBOM, sign artifacts (Sigstore keyless with OIDC) and attach SLSA provenance, verify signatures and provenance at deploy time with an admission policy, scan continuously, and keep dependencies updated in small batches.

??? question "What does a major version bump mean?"
    Under semantic versioning, an incompatible API change: consumers may need code changes. Minor adds backward-compatible features, patch only fixes. Versions compare numerically per component, and pre-releases sort before the release.
