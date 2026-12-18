---
level: Senior
summary: Configuration, secrets, state and pod security on Kubernetes, ConfigMaps and why changing one does not restart pods, Secrets as base64 with a runnable model and how to actually protect them, StatefulSets with stable identity and volumes validated against the 1.38 schema, and security contexts and Pod Security Standards.
objectives:
  - Deliver configuration and secrets to Spring Boot pods safely
  - Decide when a workload needs a StatefulSet
  - Harden pods with security contexts and Pod Security Standards
related: [hld/00-foundations/19-security-building-blocks/06-secrets-and-envelope-encryption.md, kubernetes/05-pods-deployments-and-rollouts.md, spring-security/10-production-hardening.md]
refs: [k8s-configmap, k8s-secret, k8s-secret-practices, k8s-statefulset, k8s-security-context, k8s-pss, twelve-factor-config]
---
# Config, secrets and StatefulSets

## ConfigMaps

A ConfigMap holds non-secret settings, delivered as environment variables (`envFrom`) or as files in a volume. Spring Boot reads both: environment variables through relaxed binding (`ORDERS_PAYMENT_TIMEOUT_MS` binds to `orders.payment-timeout-ms`), files through `spring.config.import=configtree:/etc/config/`.

- **Environment variables are read once**, at container start. Changing the ConfigMap changes nothing in running pods.
- **Mounted files update** (eventually, within about a minute) unless mounted with `subPath`, but the app must re-read them.
- A pod restarts only when its **pod template** changes. So deploy tools add a hash of the config as a template annotation, and a config change becomes a rollout, with readiness and rollback, like any other change:

```java title="SecretsAreEncoded.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** A Secret's data is base64, which anyone with read access decodes. And changing a mounted ConfigMap does not restart pods. */
public class SecretsAreEncoded {
    static String sha(String s) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8))).substring(0, 12);
    }

    public static void main(String[] args) throws Exception {
        String stored = Base64.getEncoder().encodeToString("s3cr3t-db-password".getBytes(StandardCharsets.UTF_8));
        System.out.println("data.password in the Secret: " + stored);
        System.out.println("kubectl get secret -o yaml, then base64 -d: " + new String(Base64.getDecoder().decode(stored), StandardCharsets.UTF_8));

        // Pods restart only when the pod template changes. A checksum annotation of the config makes a config change a template change.
        String configV1 = "featureX=false\ntimeoutMs=500", configV2 = "featureX=true\ntimeoutMs=500";
        String template = "image: shop:1.4.2";
        System.out.println("template hash without checksum, config v1 -> v2: " + sha(template) + " -> " + sha(template) + " (no rollout)");
        System.out.println("template hash with checksum/config annotation:  " + sha(template + sha(configV1)) + " -> " + sha(template + sha(configV2)) + " (rollout)");
    }
}
```

```text title="Output"
data.password in the Secret: czNjcjN0LWRiLXBhc3N3b3Jk
kubectl get secret -o yaml, then base64 -d: s3cr3t-db-password
template hash without checksum, config v1 -> v2: dd192cc58f1a -> dd192cc58f1a (no rollout)
template hash with checksum/config annotation:  c2b54f27016a -> 4408e50a9906 (rollout)
```

The first two lines are the other lesson of this model: **a Secret is base64, not encryption**.

## Protecting Secrets

Anyone who can `get` Secrets in a namespace, or create a pod there (which can mount any Secret), can read them. In etcd they are plain unless you turn on encryption at rest. What actually protects them:

| Layer | Measure |
|---|---|
| etcd | Encryption at rest with a KMS provider (managed clusters usually offer it) |
| API access | RBAC: few principals with `get/list/watch` on Secrets; `list` returns values too |
| Source of truth | An external manager (Vault, AWS Secrets Manager, GCP Secret Manager), synced by the External Secrets Operator or mounted by the Secrets Store CSI driver |
| Git | Never plain Secrets in Git. Sealed Secrets or SOPS if they must live there |
| In the pod | Prefer mounted files over environment variables (env leaks into crash dumps, `/proc`, child processes and some error pages); rotate, and let the app reload |
| Cloud access | Workload identity (IRSA, GKE Workload Identity) instead of long-lived cloud keys in Secrets |

## StatefulSets

A Deployment's pods are interchangeable. A **StatefulSet** gives each pod a **stable identity**: a fixed name (`ledger-db-0`, `-1`, `-2`), a stable DNS name through a headless Service (`ledger-db-0.ledger-db`), and **its own PersistentVolumeClaim** that follows it across rescheduling.

```yaml title="ledger-db.yaml"
apiVersion: v1
kind: Service
metadata: {name: ledger-db}
spec:
  clusterIP: None                       # headless: stable DNS per pod, ledger-db-0.ledger-db
  selector: {app: ledger-db}
  ports: [{port: 5432, name: pg}]
---
apiVersion: apps/v1
kind: StatefulSet
metadata: {name: ledger-db}
spec:
  serviceName: ledger-db
  replicas: 3
  podManagementPolicy: OrderedReady
  updateStrategy:
    type: RollingUpdate
    rollingUpdate: {partition: 2}        # canary: only ordinal 2 gets the new version
  selector: {matchLabels: {app: ledger-db}}
  template:
    metadata: {labels: {app: ledger-db}}
    spec:
      containers:
        - name: postgres
          image: postgres:18.1
          ports: [{containerPort: 5432, name: pg}]
          resources:
            requests: {cpu: "1", memory: 4Gi}
            limits: {memory: 4Gi}
          volumeMounts: [{name: data, mountPath: /var/lib/postgresql}]
  volumeClaimTemplates:
    - metadata: {name: data}
      spec:
        accessModes: [ReadWriteOnce]
        storageClassName: fast-ssd
        resources: {requests: {storage: 100Gi}}
  persistentVolumeClaimRetentionPolicy: {whenDeleted: Retain, whenScaled: Retain}
```

- Pods start in order (0, 1, 2) and stop in reverse with `OrderedReady`, which suits primaries that must exist before replicas.
- `partition: 2` updates only ordinals 2 and up: a built-in canary for stateful systems.
- Deleting the StatefulSet **keeps** the volumes by default (`Retain`): deliberate, since the data is the point.
- A `ReadWriteOnce` volume is tied to one zone in most clouds, so the pod can only be rescheduled in that zone.

```mermaid
flowchart LR
    %% narration: Each StatefulSet pod has a fixed name, its own DNS record through the headless Service, and its own volume claim.
    %% narration: If pod 1 is rescheduled to another node, it comes back with the same name and reattaches the same volume.
    HS["headless Service ledger-db"] --> P0["ledger-db-0"]
    HS --> P1["ledger-db-1"]
    HS --> P2["ledger-db-2"]
    P0 --> V0["PVC data-ledger-db-0"]
    P1 --> V1["PVC data-ledger-db-1"]
    P2 --> V2["PVC data-ledger-db-2"]
    P1 -.->|"rescheduled: same name, same volume"| V1
```

**Should you run your database on Kubernetes?** A StatefulSet gives identity and storage, not database operations: failover, backups, upgrades and replication still need an **operator** (CloudNativePG, Strimzi for Kafka) or a team that knows the database deeply. A managed database is usually the better default; run stateful systems in-cluster when an operator is mature and you have the skills.

## Pod security

```yaml title="Container hardening, from the orders Deployment"
securityContext:                 # pod level
  runAsNonRoot: true
  seccompProfile: {type: RuntimeDefault}
containers:
  - securityContext:             # container level
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: [ALL]}
```

`readOnlyRootFilesystem` needs a writable `emptyDir` at `/tmp` for the JVM and Tomcat (as in the manifest). Enforce these cluster-wide with **Pod Security Admission**: label namespaces `pod-security.kubernetes.io/enforce: restricted`, and non-compliant pods are rejected. Add RBAC with one ServiceAccount per app, and `automountServiceAccountToken: false` for apps that never call the Kubernetes API.

## Common pitfalls

- **Assuming Secrets are encrypted.** base64 is encoding. Check encryption at rest and RBAC.
- **Config change, no rollout.** Environment variables are fixed at start. Use a checksum annotation or a reloader.
- **`subPath` mounts.** They never receive updates.
- **Scaling a StatefulSet down to save money.** The volumes and their cost stay (`whenScaled: Retain`).

## Interview angle

??? question "Are Kubernetes Secrets secure?"
    Not by themselves. They are base64 in the API and plain in etcd unless encryption at rest is on, and anyone who can read Secrets or create pods in the namespace can get them. Secure them with KMS-backed encryption at rest, tight RBAC, an external secret manager as source of truth, files instead of env vars, rotation, and workload identity instead of stored cloud keys.

??? question "Deployment or StatefulSet?"
    A Deployment for interchangeable replicas that keep state elsewhere. A StatefulSet when each replica needs a stable name, a stable network identity and its own persistent volume, such as database, Kafka or ZooKeeper nodes. Usually you run it with an operator that handles failover, backups and upgrades.
