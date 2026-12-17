---
level: Senior
priority: critical
summary: RPO and RTO, the four disaster recovery strategies and their cost, backups that survive ransomware and operator error, point-in-time recovery, and restore testing.
objectives:
  - Map business requirements to RPO and RTO and to a recovery strategy
  - Design backups that protect against deletion, corruption and ransomware, not only hardware failure
  - Prove that restores work
related: [hld/02-scalability-reliability/availability-dr.md, hld/00-foundations/20-operating-at-scale/01-multi-region-architectures.md, hld/00-foundations/01-reliability/03-redundancy-and-failover.md]
refs: [aws-dr, pg-pitr, sre-risk, s3-object-lock]
---
# Disaster recovery and backups

## RPO and RTO

- **Recovery point objective (RPO)**: how much data, measured in time, you can lose. "RPO 5 minutes" means after a disaster you restore to at most 5 minutes before it.
- **Recovery time objective (RTO)**: how long until service is back.

```mermaid
flowchart LR
    B["last good copy"] -->|"RPO: data lost"| D["disaster"]
    D -->|"RTO: downtime"| R["service restored"]
```

Both cost money as they approach zero. Set them **per system**, from the business impact: a payment ledger might need RPO 0 and RTO 15 minutes; an analytics warehouse, RPO 24 hours and RTO 2 days.

## Replication is not a backup

Replication copies **every** change, including `DELETE FROM orders` without a `WHERE`, a buggy migration and ransomware encryption, to every replica within seconds. Redundancy protects against hardware and site loss; **backups** protect against **logical** corruption, mistakes and attacks. You need both.

## Four disaster recovery strategies

| Strategy | Standby state | Typical RPO | Typical RTO | Cost |
|---|---|---|---|---|
| Backup and restore | backups in another region only | hours | hours to a day | lowest |
| Pilot light | data replicated, core infrastructure off or minimal | minutes | tens of minutes | low |
| Warm standby | scaled-down full copy running | seconds to minutes | minutes | medium |
| Active-active | full capacity in each region | near zero | near zero | highest |

These are the AWS disaster recovery whitepaper's categories; they apply on any platform. Choose per system, not one for the company.

## Backups that work when you need them

- **3-2-1**: three copies, on two kinds of storage, one off-site (another region or account).
- **Immutable and isolated**: write-once storage (S3 Object Lock, retention locks) in a **separate account** with separate credentials. Ransomware and a compromised admin account must not be able to delete backups.
- **Point-in-time recovery (PITR)**: a full base backup plus the continuous write-ahead log lets you restore to any second, for example just before the bad migration at 14:03:12.
- **Retention**: long enough to notice slow corruption (30 to 90 days), and check what retention law requires and forbids.
- **Encrypted**, with keys that are themselves backed up and not only in the account being protected.
- **Everything, not just databases**: object storage, configuration, secrets, infrastructure as code, DNS, the CI system.

## Restore testing

"Backups succeed" proves nothing; restores are what matter. Automate them:

```mermaid
flowchart LR
    S["scheduled job, weekly"] --> R["restore latest backup to an isolated environment"]
    R --> V["verify: row counts, checksums, app smoke tests"]
    V --> M["record restore time vs RTO"]
    M --> A{"within targets?"}
    A -->|"no"| P["page owners"]
```

Measure the **restore duration**: a 20 TB database restored at 200 MB/s takes over a day, which may exceed the RTO by itself. That calculation often forces a different strategy.

## Runbooks and game days

A DR plan is a runbook: who declares a disaster, the steps in order, how to verify each step, how to fail back. Rehearse it in **game days**, ideally failing over production for real on a schedule ([chaos engineering](06-chaos-engineering-and-game-days.md)). Plans that are never exercised fail on dependencies nobody remembered: a DNS zone, a certificate, a secret only stored in the dead region.

## Common mistakes

- Treating replicas or RAID as backups.
- Backups in the same account, deletable with the same credentials.
- Never restoring; discovering the backup job has silently failed for months.
- RTO promised without measuring restore speed.
- Forgetting the key needed to decrypt the backup.

## Interview questions

??? question "An engineer ran a migration that corrupted 10% of orders an hour ago. Replication is synchronous. How do you recover?"
    Replicas have the corruption too. Restore a point-in-time copy to just before the migration into a separate instance, extract the affected rows, and repair the live table with a reviewed script, rather than rolling the whole database back and losing an hour of valid orders. **Follow-up:** "How would you prevent it?" Migrations reviewed and tested on a production-sized copy, run in batches with checks, and a delayed replica (for example one hour behind) as a fast source of pre-change data.

??? question "How do you choose RPO and RTO?"
    From the cost of downtime and of lost data for that system, balanced against the cost of the strategy. Then verify that the design and measured restore times actually meet them.

## Summary

RPO bounds data loss and RTO bounds downtime; pick them per system and choose backup and restore, pilot light, warm standby or active-active accordingly. Replication is not backup: keep immutable, isolated, encrypted, point-in-time backups, restore them automatically and often, and rehearse the runbook.
