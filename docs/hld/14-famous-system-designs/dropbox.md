---
level: Senior
objectives:
  - Synchronise folders across devices with minimal transfer
  - Use content-defined chunking and hashes for deduplication
  - Handle conflicts and offline edits
prereqs: [hld/14-famous-system-designs/google-drive.md]
related: [hld/07-distributed-systems/clocks.md, hld/08-messaging/index.md]
refs: [dropbox-magic, dropbox-sync, s3-mpu, gfs]
---
# Dropbox-like file synchronisation

## Problem statement

Keep a folder identical on all of a user's devices, with edits offline and online, using little bandwidth. The core is the **sync protocol**: what changed, what must be transferred, and what if two devices changed the same file.

## Functional requirements

- Desktop and mobile clients synchronise a folder tree
- Upload only changed parts of large files
- Conflict handling, version history, restore
- Share folders between users

## Non-functional requirements

- A change appears on other online devices within 10 s
- Never lose a version that one device had saved
- Minimise transferred bytes and server storage

## Assumptions

500 million users, 100 million DAU, 2 TB per heavy user, 2 GB average, 10 file changes per user per day, average change 100 KB on files of 10 MB.

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Logical storage | 500M × 2 GB | 1 EB |
| Changes | 1B / 86,400 | 11,600/s |
| Upload, whole files | 11,600 × 10 MB | 116 GB/s |
| Upload, changed blocks only | 11,600 × ~4 MB block | 46 GB/s |
| With content-defined chunks of ~1 MB | 11,600 × 1 MB | 12 GB/s |

**Conclusion**: transferring whole files is ten times more expensive than chunk-level sync. Dedup across users also lowers storage.

## API design

```text
POST /v1/blocks/check       { hashes: [...] }           -> { missing: [...] }
PUT  /v1/blocks/{sha256}    bytes
POST /v1/commit             { namespaceId, path, blockList: [...], parentRevision }  -> { revision } | 409 conflict
GET  /v1/changes?namespace=&cursor=     -> { entries: [...], cursor, hasMore }
GET  /v1/longpoll?cursor=               -> { changes: true }
```

## Data model

- `blocks(hash → location)`: content-addressed, immutable
- `file_versions(namespace, path, revision, block_list, size, modified_by, at)`
- `journal(namespace, seq, path, revision)`: change log per namespace; a client's cursor is a `seq`

## High-level architecture

```mermaid
flowchart LR
    C["client: watcher, local DB, chunker"] --> API["metadata API"]
    C -->|"missing blocks"| BS["block service"] --> OS[("block storage")]
    API --> MDB[("metadata, journal")]
    API --> NS["notification: long poll"]
    C2["other device"] --> NS
    C2 --> API
    C2 --> BS
```

## Component details

### Chunking

Fixed 4 MB blocks: inserting one byte at the start shifts all boundaries, and every block looks changed. **Content-defined chunking** (rolling hash, e.g. boundaries where the low bits of a Rabin hash are zero) puts boundaries at content positions, so an insertion changes one or two chunks only.

!!! info "Documented fact"
    Dropbox describes its storage system Magic Pocket as storing blocks of up to 4 MB, named by SHA-256 hash, compressed and encrypted, aggregated into 1 GB buckets, and erasure-coded across regions. It describes rewriting its sync engine ("Nucleus") and shipping it to all users.

### Upload protocol

1. Client chunks, hashes, asks which hashes the server lacks.
2. Uploads only those.
3. Commits the file version as a list of hashes with the revision it was based on.

The commit is the atomic step. Blocks without a committed reference are collected later.

### Download protocol

The client keeps a cursor into the journal. It long-polls for "something changed", fetches entries after its cursor, downloads missing blocks, and applies changes locally.

### Conflicts

Commit with `parentRevision`. If the server has a newer revision: conflict. Do not merge binary files; save the second version as "file (conflicted copy from laptop).ext". Both are kept, nothing is lost.

## Database selection

Metadata: sharded relational by namespace (journal ordering, conditional commits). Blocks: own or cloud object storage with erasure coding.

## Caching strategy

Hot block metadata, journal heads per namespace. Clients keep a local database of the synced state, which is itself the most important cache.

## Messaging strategy

Notification service with long polling or WebSocket only signals "changes exist". Events into Kafka for previews, search, malware scan.

## Scalability

Shard by namespace. Block service horizontally. Deduplication across users with care (see security).

## Consistency

Per namespace linear journal. Clients converge to the journal. Conflicts explicit.

## Failure scenarios

| Failure | Reaction |
|---|---|
| Upload interrupted | uploaded blocks remain, commit later |
| Client crash during apply | local DB marks progress; resumes |
| Clock skew between devices | ordering by server revision, not device time |
| Rename storm (moving a large folder) | journal entries for a subtree, batched |

## Security

Cross-user dedup reveals whether a file exists elsewhere (a side channel): restrict dedup to within an account, or accept and document it. Encryption at rest, sharing links with expiry, device management.

## Monitoring

Time from save to visible on another device, bytes uploaded per change, conflict rate, journal lag, orphaned blocks.

## Bottlenecks

Initial sync of large folders, many small files (metadata overhead: batch commits), shared folders with many members.

## Trade-offs

Smaller chunks dedupe better but cost more metadata. Long polling is simple, WebSockets faster. Conflicted copies are safe but annoying.

## Possible improvements

LAN sync between devices, smart sync with placeholders (files downloaded on demand), delta compression within chunks.

## Interview follow-up questions

??? question "Why hash content and not use file names?"
    Identical content is stored once, unchanged chunks are never re-sent, and integrity is verifiable.

??? question "A user renames a 50 GB folder. What is transferred?"
    Only metadata: new paths referencing the same block lists.

??? question "How is this different from Google Drive?"
    Drive centres on the server and permissions; Dropbox centres on a client folder that must converge. The sync engine, local state and conflict handling are the core here.
