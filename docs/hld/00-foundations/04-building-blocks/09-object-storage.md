---
level: Senior
summary: Objects, buckets and keys, how object stores achieve durability with replication and erasure coding, consistency, multipart and presigned uploads, and small-file storage.
objectives:
  - Explain the object storage model and when to use it instead of block or file storage
  - Explain replication versus erasure coding for durability and cost
  - Design uploads and downloads with multipart uploads, presigned URLs and a metadata database
related: [hld/14-famous-system-designs/dropbox.md, hld/14-famous-system-designs/google-drive.md, hld/14-famous-system-designs/youtube.md, hld/00-foundations/04-building-blocks/08-cdn.md]
refs: [s3-consistency, s3-durability, s3-mpu, s3-presign, haystack, gfs]
---
# Object storage

## The model

Object storage (Amazon S3, Google Cloud Storage, Azure Blob Storage, MinIO, Ceph) stores **objects**: a blob of bytes plus metadata, addressed by a **key** inside a **bucket**, through an HTTP API (`PUT`, `GET`, `DELETE`, `LIST`). There are no directories (slashes in keys are just characters), no in-place partial updates (an object is replaced as a whole), and capacity is practically unlimited.

| | Block storage | File storage | Object storage |
|---|---|---|---|
| Interface | disk blocks (EBS, SAN) | POSIX files and directories (NFS, EFS) | HTTP API, whole objects |
| Attached to | one server | many servers via a network file system | anything with network access |
| Good for | databases, boot volumes | shared files, legacy apps | media, backups, logs, data lakes, static websites |
| Scale and cost | limited, expensive | moderate | massive, cheapest per GB |

## How durability is achieved

S3 Standard is designed for **99.999999999% (eleven nines)** durability and 99.99% availability per year. Object stores reach such figures by storing data redundantly across devices and facilities, verifying checksums continuously, and repairing lost copies quickly.

| Method | How | Overhead | Trade-off |
|---|---|---|---|
| **Replication** | 3 full copies on different machines or zones (the GFS and HDFS default) | 200% | simple, fast reads and repairs |
| **Erasure coding** | split into k data fragments, compute m parity fragments; any k of k + m rebuild the object (for example 6 + 3) | m / k, here 50% | far cheaper storage; repairs and some reads need several fragments |

```mermaid
flowchart LR
    O["object"] --> S["split into 6 data fragments"]
    S --> P["compute 3 parity fragments"]
    P --> D["9 fragments on 9 disks across 3 zones"]
    D --> R["any 6 fragments rebuild the object: survives 3 lost disks or one zone"]
```

## Consistency

Since December 2020 S3 provides **strong read-after-write consistency** for all `PUT` and `DELETE` operations, including overwrites and `LIST`: a successful write is visible to every subsequent read. Before that, overwrites and listings were eventually consistent, and many older designs (and some other stores) still assume so. Concurrent writers to the same key still race: the last completed write wins, so use conditional writes (`If-Match` or `If-None-Match` with ETags) where supported, or a database for coordination.

## Uploading and downloading

```mermaid
sequenceDiagram
    participant C as Client
    participant A as App server
    participant DB as Metadata DB
    participant S as Object store
    C->>A: request upload (name, size, type)
    A->>DB: create file record, status PENDING
    A-->>C: presigned PUT URLs for parts (expire in 15 min)
    C->>S: upload parts in parallel, directly
    C->>A: complete upload
    A->>S: complete multipart upload
    A->>DB: status READY, size, checksum
```

- **Presigned URLs**: the app grants time-limited permission for one operation on one key, so large uploads and downloads bypass the app servers entirely.
- **Multipart upload**: split large files into parts uploaded in parallel and retried individually; required above 5 GB, recommended from about 100 MB.
- **Metadata in a database**: names, owners, folders, permissions and sharing live in a database; the object store holds bytes under opaque keys (for example a UUID or content hash). Listing a user's files queries the database, not the bucket.
- **Content-addressed keys** (key = hash of the content) give deduplication for free, as Dropbox-style systems do with blocks.
- Serve downloads through a **CDN** in front of the bucket.

## Many small files

Object stores and file systems handle billions of tiny objects poorly: per-object metadata and per-request overheads dominate. Facebook's **Haystack** (2010) addressed this for photos by packing many photos into large append-only files and keeping a compact in-memory index from photo ID to file offset, so serving a photo needs a single disk read. The same idea, packing small items into large immutable files with an index, appears in log-structured storage and in data lakes (compacting small Parquet files).

## Engineering scenario

A document app uploaded files through its API servers: each 500 MB upload held a server thread and memory for minutes, and deploys interrupted uploads. Switching to presigned multipart uploads straight to the bucket, with a metadata record created before and completed after, removed upload traffic from the API tier completely. Failed parts were retried individually; a lifecycle rule aborted incomplete multipart uploads after 7 days, which had been quietly costing storage.

## Common mistakes

- Streaming large uploads through application servers.
- Listing a bucket to build user-facing folder views.
- Forgetting lifecycle rules for incomplete uploads and old versions.
- Public buckets for private data.

## Interview questions

??? question "How would you store and serve user-uploaded videos?"
    Presigned multipart uploads straight to object storage, metadata in a database, asynchronous transcoding jobs triggered by the upload event writing renditions back to the store, and delivery through a CDN. **Follow-up:** "How is durability achieved?" Redundant copies or erasure-coded fragments across devices and zones, continuous checksum verification and repair.

??? question "Replication or erasure coding?"
    Replication costs 200% extra for three copies but reads and repairs simply; erasure coding (for example 6 + 3) costs 50% extra with similar or better fault tolerance, at the cost of CPU and multi-fragment repair. Large object stores use erasure coding for most data.

## Exercises

1. Compare the raw storage needed for 1 PB with 3-way replication and with 10 + 4 erasure coding.
2. Design the key layout and metadata schema for a photo-sharing app with albums.

## Summary

Object stores hold immutable blobs under keys via HTTP, at massive scale and low cost. Durability comes from replication or erasure coding plus constant verification; S3 is strongly consistent for reads after writes. Upload directly with presigned multipart URLs, keep metadata in a database and serve through a CDN.
