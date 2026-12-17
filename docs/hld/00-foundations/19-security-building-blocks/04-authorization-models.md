---
level: Senior
priority: critical
summary: RBAC, ABAC and relationship-based access control (ReBAC, Google Zanzibar), where to enforce decisions, policy engines, and a runnable relationship-graph permission check.
objectives:
  - Choose between RBAC, ABAC and ReBAC for a product
  - Explain how Zanzibar-style relation tuples answer "can user U view document D?"
  - Decide where authorization is enforced and how decisions stay fast
related: [hld/13-security/index.md, hld/00-foundations/19-security-building-blocks/07-zero-trust-and-tenant-isolation.md, hld/14-famous-system-designs/google-drive.md]
refs: [owasp-authz, zanzibar, opa, owasp-api]
---
# Authorization models

## Why it matters

Broken object-level authorization, "user A can read user B's order by changing the id", is the number one item in the OWASP API Security Top 10. Authentication tells you who is calling; **authorization** must be checked on every object, every time, and the model you pick decides how hard that is.

## RBAC: role-based

Users get **roles**; roles get **permissions**. `alice -> support-agent -> {tickets:read, tickets:reply}`.

- Simple, auditable, fits most internal tools and admin consoles.
- Breaks down with per-object rules ("only the owner", "only my team's projects"): you end up with **role explosion** (`project-42-editor`).

## ABAC: attribute-based

A policy evaluates attributes of the **subject**, **resource**, **action** and **environment**:

```text
allow if subject.department == resource.department
     and action in ["read"]
     and environment.time within business hours
```

- Very expressive; good for regulated rules (data residency, clearance levels).
- Harder to answer the reverse question "who can see this?" and to audit.
- Usually run in a policy engine such as Open Policy Agent (Rego) or AWS Cedar.

## ReBAC: relationship-based (Zanzibar)

Permissions follow **relationships** in a graph: a user can view a document if they are its viewer, or an editor (editors can view), or a member of a group that is a viewer, or can view the parent folder. Google's Zanzibar stores **relation tuples** `object#relation@subject`:

```text
doc:plan#parent@folder:q4
folder:q4#viewer@group:eng#member
group:eng#member@user:alice
```

```mermaid
flowchart LR
    A["user alice"] -->|"member of"| G["group eng"]
    G -->|"viewer of"| F["folder q4"]
    F -->|"parent of"| D["doc plan"]
    B["user bob"] -->|"editor of"| D
```

Can alice view `doc:plan`? Walk the graph: viewers of `doc:plan` include viewers of its parent `folder:q4`, which includes members of `group:eng`, which includes alice. This program does that walk:

```java title="Rebac.java"
import java.util.*;

public class Rebac {
    record Tuple(String object, String relation, String subject) {}
    static final List<Tuple> TUPLES = List.of(
            new Tuple("doc:plan", "parent", "folder:q4"),
            new Tuple("doc:plan", "editor", "user:bob"),
            new Tuple("folder:q4", "viewer", "group:eng#member"),
            new Tuple("group:eng", "member", "user:alice"),
            new Tuple("group:eng", "member", "group:sre#member"),
            new Tuple("group:sre", "member", "user:carol"));

    /** Schema rules: editors can view; viewers of the parent can view. */
    static boolean check(String object, String relation, String user, Set<String> seen) {
        if (!seen.add(object + "#" + relation)) return false; // cycle guard
        for (Tuple t : TUPLES) {
            if (!t.object().equals(object)) continue;
            if (t.relation().equals(relation)) {
                if (t.subject().equals(user)) return true;
                if (t.subject().contains("#")) {             // userset, e.g. group:eng#member
                    String[] us = t.subject().split("#");
                    if (check(us[0], us[1], user, seen)) return true;
                }
            }
            if (relation.equals("viewer") && t.relation().equals("parent")
                    && check(t.subject(), "viewer", user, seen)) return true;
        }
        if (relation.equals("viewer")) return check(object, "editor", user, seen);
        return false;
    }

    public static void main(String[] args) {
        for (String u : List.of("user:alice", "user:bob", "user:carol", "user:mallory"))
            System.out.printf("%-13s view doc:plan? %-5s  edit? %s%n", u,
                    check("doc:plan", "viewer", u, new HashSet<>()), check("doc:plan", "editor", u, new HashSet<>()));
    }
}
```

```text title="Output"
user:alice    view doc:plan? true   edit? false
user:bob      view doc:plan? true   edit? true
user:carol    view doc:plan? true   edit? false
user:mallory  view doc:plan? false  edit? false
```

Zanzibar adds what makes this work at Google scale: tuples are stored in Spanner, checks are cached and fanned out, and every check takes a **zookie** (a consistency token) so a permission removed before content was added is never ignored (the "new enemy" problem). OpenFGA, SpiceDB and Ory Keto are open-source implementations.

## Comparison

| | RBAC | ABAC | ReBAC |
|---|---|---|---|
| Rule shape | role has permission | predicate over attributes | path in a relationship graph |
| Best for | internal tools, coarse access | compliance rules, context | sharing, hierarchies, multi-tenant SaaS |
| "Who can access X?" | easy | hard | possible (expand the graph) |
| Typical tools | IdP groups, Spring Security | OPA, Cedar | Zanzibar, SpiceDB, OpenFGA |

Real systems mix them: RBAC for admin functions, ReBAC for sharing, ABAC conditions for context.

## Where to enforce

```mermaid
flowchart LR
    C["client"] --> GW["gateway: authenticate, coarse scopes"]
    GW --> S["service: object-level check"]
    S --> PDP["policy decision point (OPA or authz service)"]
    S --> DB[("data, queries filtered by tenant and owner")]
```

- The **gateway** checks authentication and coarse scopes.
- The **service** owns object-level decisions, because only it knows the object. A central decision service (PDP) can answer, but the service must ask.
- Filter **lists** in the query (`WHERE tenant_id = ? AND ...`), not after loading everything.
- Deny by default, and log decisions for audit.

## Common mistakes

- Checking only at the gateway ("they're authenticated, so fine").
- Trusting ids in the request body (`userId`) instead of the token's subject.
- Caching decisions without invalidation after a permission is revoked.
- Hiding the button in the UI but not checking on the server.

## Interview questions

??? question "Design permissions for a Google Drive-like product."
    ReBAC: tuples for owner, editor, viewer on files and folders, inheritance from parent folders, groups as usersets. A permission service evaluates checks with caching; consistency tokens ensure revocations are respected; listing uses reverse indexes or the search index filtered by ACL. **Follow-up:** "How do you make a check fast for a deep folder tree?" Cache sub-results, denormalise frequently used paths (Zanzibar's Leopard index for groups), and bound the depth.

??? question "RBAC or ABAC?"
    RBAC when permissions depend on the job function; ABAC when they depend on properties of the data or context. Many systems use roles as one attribute inside an ABAC policy.

## Summary

RBAC is simple but coarse, ABAC is expressive but hard to audit, and ReBAC models sharing and hierarchies naturally. Check authorization on every object inside the service that owns it, deny by default, filter queries, and keep decisions consistent with revocations.
