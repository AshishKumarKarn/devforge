---
level: Staff
summary: Zero-trust principles, identity-aware access instead of network perimeters, and how to isolate tenants in a SaaS system from shared tables to dedicated cells, with noisy-neighbour controls.
objectives:
  - Explain what zero trust changes compared with a network perimeter
  - Choose a tenant isolation model (silo, pool, bridge) and defend the trade-offs
  - Enforce tenant boundaries in data access, compute and limits
related: [hld/00-foundations/19-security-building-blocks/04-authorization-models.md, hld/00-foundations/20-operating-at-scale/04-cell-based-architecture.md, hld/13-security/api-and-data.md]
refs: [nist-zta, beyondcorp, aws-tenant, pg-rls]
---
# Zero trust and tenant isolation

## Zero trust

The perimeter model trusts anything inside the corporate network or VPC. Attackers who get one foothold (a phished laptop, a vulnerable service) then move laterally. **Zero trust** (NIST SP 800-207, Google BeyondCorp) removes implicit trust from location:

1. **Every request is authenticated and authorized**, for users and for services, regardless of network.
2. **Least privilege**, per request, as narrow as possible.
3. **Decisions use context**: identity, device health, location, behaviour, sensitivity of the resource.
4. **Assume breach**: segment, encrypt everything, log and monitor every access.

```mermaid
flowchart LR
    U["user on any network"] --> P["identity-aware proxy"]
    D["device posture: managed, patched?"] --> PE["policy engine"]
    I["identity provider: who, MFA?"] --> PE
    P --> PE
    PE -->|"allow, per request"| APP["internal app"]
    S1["service A (mTLS identity)"] -->|"authorized call"| S2["service B"]
```

In practice for system design: mTLS with [workload identity](05-mtls-and-workload-identity.md) between services, token-based authorization on every hop, an identity-aware proxy instead of a VPN for staff tools, and no "internal endpoints are unauthenticated" exceptions.

## Tenant isolation in SaaS

A multi-tenant system serves many customers from shared infrastructure. Two things must hold: tenant A never sees tenant B's data (**security isolation**), and tenant A's load never degrades tenant B (**performance isolation**).

### Isolation models

| Model | What is shared | Isolation | Cost per tenant | Fits |
|---|---|---|---|---|
| **Pool** | everything; rows carry `tenant_id` | logical, enforced in code and database | lowest | many small tenants |
| **Bridge** | compute shared; schema or database per tenant | stronger data isolation | medium | mid-size tenants |
| **Silo** | dedicated stack or [cell](../20-operating-at-scale/04-cell-based-architecture.md) per tenant | strongest, separate blast radius | highest | large or regulated tenants |

Most SaaS platforms mix them: pooled for the free and standard tiers, silos for enterprise customers who pay for them or whose regulators require them.

### Enforcing the boundary in a pooled database

Relying on every developer to add `WHERE tenant_id = ?` fails eventually. Add layers:

```sql
-- PostgreSQL row-level security: the database enforces the filter
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoices
  USING (tenant_id = current_setting('app.tenant_id')::uuid);
-- per request, from the verified token, never from the request body:
SET LOCAL app.tenant_id = '6f1c...';
```

- The tenant id comes from the **verified token**, set once per request in a context that the data-access layer reads.
- Row-level security or a repository layer that always adds the filter.
- Unique keys include the tenant (`UNIQUE (tenant_id, email)`).
- Caches, object storage prefixes, search indexes and queues are partitioned by tenant too; a cache key without the tenant is a classic leak.
- Per-tenant encryption keys allow [crypto-shredding](06-secrets-and-envelope-encryption.md#key-rotation) on offboarding.

### Noisy neighbours

- **Per-tenant rate limits and quotas** at the gateway, by plan.
- **Fair queuing**: per-tenant queues or weighted scheduling so one tenant's batch job does not starve others.
- **Bulkheads**: separate worker pools or partitions for the largest tenants.
- **Shuffle sharding**: each tenant on a random subset of workers, so one bad tenant affects few others ([cells](../20-operating-at-scale/04-cell-based-architecture.md#shuffle-sharding)).
- Per-tenant metrics, so you can see who is consuming what.

## Common mistakes

- Taking the tenant id from a header or body field the client controls.
- Admin and support tools that bypass tenant checks without audit.
- Background jobs and analytics exports that forget the tenant filter.
- One tenant's huge export blocking every other tenant's queue.

## Interview questions

??? question "How would you guarantee tenant isolation in a shared database?"
    Derive the tenant from the verified token, set it in a request context, enforce it with row-level security or a mandatory repository filter, include the tenant in every unique key, cache key and storage prefix, and add automated tests that try cross-tenant access. Offer silo deployments for tenants that need physical isolation. **Follow-up:** "How do you find leaks?" Audit logs with tenant ids, canary tenants with planted data, and tests that run every endpoint as tenant A against tenant B's ids.

??? question "What does zero trust mean for service-to-service calls?"
    No call is trusted because it comes from inside the network. Each call is authenticated (mTLS identity), authorized against policy, encrypted, and logged; services get only the permissions they need.

## Summary

Zero trust replaces network location with per-request identity, context and least privilege. In SaaS, choose pool, bridge or silo per tier, enforce the tenant boundary from the verified token down to the database, and protect performance with per-tenant limits, fair queuing, bulkheads and shuffle sharding.
