---
level: Senior
summary: Infrastructure as code and GitOps, declarative desired state, how terraform plan compares configuration with refreshed state in a runnable model that finds creates, updates, data-destroying replacements and drift, state files and locking, modules and environments, and GitOps reconciliation with Argo CD.
objectives:
  - Manage infrastructure declaratively and review plans safely
  - Handle state, locking, drift and environments
  - Apply GitOps to Kubernetes deployments
related: [kubernetes/04-kubernetes-architecture-and-reconciliation.md, aws/index.md, devops/03-pipelines-in-practice.md]
refs: [terraform-plan, terraform-state, opentofu, argo-cd]
---
# Infrastructure as code and GitOps

Clicking resources into existence in a console gives you infrastructure nobody can review, reproduce or roll back. **Infrastructure as code** (Terraform and OpenTofu, AWS CDK, Pulumi, CloudFormation) describes it in files, reviewed like application code.

## What a plan does

Terraform keeps a **state** file mapping resources in code to real resource IDs. `plan` refreshes that state from the cloud APIs, compares it with the configuration and prints what it would do:

```java title="IacPlan.java"
import java.util.*;

/** What 'terraform plan' does: compare desired configuration with recorded state and real infrastructure, then list creates, updates, replacements and deletes. */
public class IacPlan {
    record Res(String type, Map<String, String> attrs) {}
    static final Set<String> FORCES_REPLACEMENT = Set.of("engine", "availability_zone");

    public static void main(String[] args) {
        Map<String, Res> desired = new TreeMap<>(Map.of(
            "aws_sqs_queue.orders", new Res("aws_sqs_queue", Map.of("visibility_timeout", "60")),
            "aws_db_instance.main", new Res("aws_db_instance", Map.of("engine", "postgres", "instance_class", "db.r7g.large")),
            "aws_s3_bucket.invoices", new Res("aws_s3_bucket", Map.of("versioning", "true"))));
        Map<String, Res> actual = new TreeMap<>(Map.of(                     // state refreshed from the cloud APIs
            "aws_sqs_queue.orders", new Res("aws_sqs_queue", Map.of("visibility_timeout", "300")),       // someone changed it in the console
            "aws_db_instance.main", new Res("aws_db_instance", Map.of("engine", "mysql", "instance_class", "db.r7g.large")),
            "aws_sns_topic.legacy", new Res("aws_sns_topic", Map.of())));    // removed from code, still exists

        TreeSet<String> all = new TreeSet<>(desired.keySet()); all.addAll(actual.keySet());
        for (String addr : all) {
            Res want = desired.get(addr), have = actual.get(addr);
            if (have == null) { System.out.println("  + create  " + addr + " " + want.attrs()); continue; }
            if (want == null) { System.out.println("  - destroy " + addr); continue; }
            List<String> changes = new ArrayList<>(); boolean replace = false;
            for (var e : want.attrs().entrySet()) if (!e.getValue().equals(have.attrs().get(e.getKey()))) {
                changes.add(e.getKey() + ": " + have.attrs().get(e.getKey()) + " -> " + e.getValue());
                replace |= FORCES_REPLACEMENT.contains(e.getKey());
            }
            if (changes.isEmpty()) System.out.println("    no-op   " + addr);
            else System.out.println((replace ? "-/+ replace " : "  ~ update  ") + addr + " " + changes + (replace ? "  <- destroys data" : ""));
        }
    }
}
```

```text title="Output"
-/+ replace aws_db_instance.main [engine: mysql -> postgres]  <- destroys data
  + create  aws_s3_bucket.invoices {versioning=true}
  - destroy aws_sns_topic.legacy
  ~ update  aws_sqs_queue.orders [visibility_timeout: 300 -> 60]
```

- `~ update` the queue: someone changed the visibility timeout in the console. That is **drift**; applying puts the code's value back. Run plans on a schedule to detect drift.
- `-/+ replace` the database: changing the engine cannot be done in place, so Terraform would **destroy and recreate it, losing the data**. Always read plans for replacements and deletes; protect critical resources with `prevent_destroy` and deletion protection.
- `- destroy` the topic: it was removed from code but still exists. Deleting code deletes infrastructure.

```mermaid
sequenceDiagram
    %% narration: A pull request changes infrastructure code. CI runs plan with read-only credentials and posts the plan for review.
    %% narration: After approval and merge, the pipeline takes the state lock, applies exactly the reviewed plan, writes the new state
    %% narration: and releases the lock.
    participant Dev as engineer
    participant PR as pull request
    participant CI as pipeline
    participant S as remote state, with lock
    participant C as cloud APIs
    Dev->>PR: change to .tf files
    PR->>CI: plan job, read-only role
    CI->>S: read state
    CI->>C: refresh real resources
    CI-->>PR: plan posted: 1 update, 0 destroy
    PR->>CI: approved and merged
    CI->>S: acquire lock
    CI->>C: apply the saved plan
    CI->>S: write new state, release lock
```

## State, locking and environments

- Store state **remotely** (S3 with locking, Terraform Cloud) and never in Git: it contains resource IDs and often secrets. Encrypt it and restrict access.
- **Lock** state so two applies cannot run at once.
- Split state by blast radius: network, data, and each service separately, so one apply cannot touch everything.
- Reuse with **modules**; give each environment its own state and variables, promoting the same module versions from staging to production.
- Apply from the pipeline only. People get read access; the pipeline's role can write, through OIDC ([lesson 3](03-pipelines-in-practice.md)).

## GitOps

For Kubernetes, **GitOps** controllers (Argo CD, Flux) run the [reconciliation loop](../kubernetes/04-kubernetes-architecture-and-reconciliation.md) against Git: the cluster continuously converges to the manifests in a repository.

- Deployment is a commit (often an automated image-digest bump); rollback is a revert.
- Drift is corrected automatically, and manual `kubectl edit` changes are undone.
- The cluster pulls from Git, so CI needs no cluster credentials.

## Interview angle

??? question "What does terraform plan protect you from?"
    It shows exactly which resources will be created, updated in place, replaced (destroyed and recreated) or deleted before anything happens, including drift from manual changes. Reviewing it catches data-destroying replacements and accidental deletions. Apply the saved, reviewed plan from the pipeline under a state lock.

??? question "What is GitOps?"
    Git is the source of truth for the desired state of the cluster, and an in-cluster controller such as Argo CD or Flux continuously reconciles the cluster to it. Deployments and rollbacks are commits and reverts, drift is corrected automatically, and CI does not need cluster credentials.
