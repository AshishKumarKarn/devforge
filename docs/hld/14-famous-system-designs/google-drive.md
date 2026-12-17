---
level: Senior
objectives:
  - Store files and folders with sharing permissions that scale
  - Check permissions through inheritance efficiently
  - Outline real-time collaborative editing
prereqs: [hld/13-security/index.md]
related: [hld/14-famous-system-designs/dropbox.md, hld/14-famous-system-designs/search-engine.md]
refs: [zanzibar, s3-presign, s3-mpu, owasp-api]
---
# Google Drive-like file storage and sharing

## Problem statement

Users store files in folders, share them with people, groups or by link, and edit documents together. While [Dropbox](dropbox.md) focuses on **synchronising** a local folder, this design focuses on the **metadata**: hierarchy, permissions, search and collaboration.

## Functional requirements

- Upload, download, folders, move, rename, trash
- Share with users, groups, domain, link; roles viewer, commenter, editor, owner
- Search by name and content
- Version history; real-time co-editing for native documents

## Non-functional requirements

- Listing a folder p99 below 300 ms
- Permission changes effective within seconds, everywhere
- Files durable (11 nines target), 99.9% availability
- Never show a file to someone without permission

## Assumptions

1 billion users, 200 million DAU, 50 billion files, average 1 MB (median much smaller), 10 metadata operations per user per day, 100 permission checks per operation (listing).

## Capacity estimation

| Quantity | Calculation | Result |
|---|---|---|
| Content | 50B × 1 MB | 50 PB, before redundancy |
| Metadata | 50B × 1 KB | 50 TB |
| Metadata operations | 2B / 86,400 | 23,000/s, peak 70,000 |
| Permission checks | 23,000 × 100 | **2.3M/s** |

**Conclusion**: permission checks dominate. They must be answered from a fast, specialised service.

## API design

```text
POST  /v1/files                { name, parentId, mimeType }  -> { fileId, uploadUrl }
GET   /v1/files?parentId=...&cursor=
PATCH /v1/files/{id}           { name, parentId }
POST  /v1/files/{id}/permissions   { principal: "user:7" | "group:g" | "anyone", role: "reader" }
GET   /v1/files/{id}/content   -> 302 to a signed URL
GET   /v1/search?q=
```

## Data model

- `files(id, owner, parent_id, name, mime, size, content_ref, version, trashed, modified_at)` sharded by `id`, with `children(parent_id, name, id)` for listings
- `relations(object, relation, subject)`: e.g. `folder:9#editor@user:7`, `doc:5#parent@folder:9`, `group:g#member@user:8`
- `blobs(content_hash, location, refcount)`

## High-level architecture

```mermaid
flowchart LR
    C["clients"] --> GW["gateway"]
    GW --> MD["metadata service"] --> MDB[("files, children")]
    GW --> AZ["authorization service"] --> RDB[("relations, cached graph")]
    MD --> AZ
    GW --> UP["upload, download: signed URLs"] --> OS[("object storage")]
    MD -->|"events"| K["Kafka"]
    K --> IX["indexer: names, extracted text"] --> SI[("search index")]
    K --> AZ
    GW --> CO["collaboration servers, per document"]
```

## Component details

### Permissions as relations

Instead of an access list on each file, store **relationships** and derive access: a user can read a document if they are a reader of the document, *or* an editor (editors can read), *or* a reader of the parent folder, recursively, *or* member of a group with access.

```mermaid
flowchart BT
    U["user:7"] -->|"member"| G["group:design"]
    G -->|"editor"| F["folder:projects"]
    F -->|"parent of"| D["doc:spec"]
    U -. "derived: can edit" .-> D
```

The authorisation service evaluates such rules with caching and with a consistency token, so that a check is at least as fresh as a known permission change (avoiding the "new enemy" problem: removing someone and then adding sensitive content must not leak). This approach is modelled on Google's published Zanzibar design; open source systems such as SpiceDB and OpenFGA implement it.

### Search with permissions

Index documents with their *readers*' expanded groups is expensive when groups change. Common practice: search first in the index with a coarse filter (owner, shared with my principals), then check the top results with the authorisation service before display.

### Collaboration

A document has one server responsible for it at a time. Clients send operations; the server orders them, transforms concurrent ones (operational transformation) or the document uses CRDTs, and broadcasts. Periodic snapshots plus the operation log give version history.

## Database selection

Metadata: distributed SQL or sharded relational (move and rename need transactions on parent and child). Relations: specialised store with heavy caching. Content: object storage, deduplicated by hash.

## Caching strategy

Folder listings for active users, relation graph segments, check results keyed by consistency token.

## Messaging strategy

Kafka for file events (index, previews, virus scan, quota accounting) and permission changes (cache invalidation).

## Scalability

Metadata sharded by file ID with listings co-located by parent. Authorization replicated widely, as it is read-heavy. Collaboration servers by document.

## Consistency

Metadata strongly consistent per operation. Permission checks bounded-stale with tokens. Search eventual (seconds).

## Failure scenarios

| Failure | Reaction |
|---|---|
| Authorization service slow | fail closed: deny, show "try again" |
| Index behind | newest files missing from search, listing still correct |
| Collaboration server dies | clients reconnect, server reloads snapshot plus log |
| Move of a large folder | metadata only (parent pointer), not the content |

## Security

Fail closed on authorisation, signed short-lived download URLs, link sharing with optional domain restriction, malware scan, audit of sharing, data loss prevention for enterprises.

## Monitoring

Check latency and cache hit ratio, denied requests, index lag, upload errors, quota accuracy.

## Bottlenecks

Huge groups and deep hierarchies (flatten, cache), folders with millions of children (pagination by name), search with permissions.

## Trade-offs

Inherited permissions are convenient, but evaluation is expensive and moving a file changes who can see it. Relation-based authorization is flexible, and needs its own consistency model.

## Possible improvements

Offline mode, smart suggestions, retention policies for enterprises, client-side encryption.

## Interview follow-up questions

??? question "Moving a folder with 1 million files: what changes?"
    One `parent_id`. Permissions are derived through the parent relation, so nothing else changes on disk. Caches for the affected subtree must be invalidated.

??? question "How do you count quota fairly with deduplication?"
    Charge each user for the logical size of their files, regardless of physical sharing. Deduplication is a saving for the provider, not for the user.

??? question "How do you prevent a removed user from still opening a cached link?"
    Signed URLs expire in minutes; each new request rechecks permissions with a token newer than the removal.
