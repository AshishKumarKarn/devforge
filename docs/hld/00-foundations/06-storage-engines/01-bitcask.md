---
level: Senior
summary: An append-only log with an in-memory hash index (keydir), merging, hint files and crash recovery, with a working implementation.
objectives:
  - Explain how Bitcask writes, reads, deletes and compacts data
  - Implement a minimal Bitcask with CRC-checked records and crash recovery
  - State when a hash-indexed log is the right design and when it is not
related: [hld/00-foundations/06-storage-engines/02-sstables-and-lsm-trees.md, hld/00-foundations/03-data-guarantees/02-durability-and-wal.md, hld/06-databases/storage-indexing.md]
refs: [bitcask, ddia]
---
# Bitcask: a log-structured hash table

## The idea

Bitcask was designed by Basho as a storage engine for the Riak database. It is the simplest storage engine that is fast for both reads and writes:

- **Writes** only **append** to the end of the current data file. No random writes, no in-place updates.
- **An in-memory hash table**, the **keydir**, maps every key to the file, offset and size of its latest value.
- **Reads** look up the keydir and do **one disk seek**.

```mermaid
flowchart LR
    subgraph mem["Memory"]
        KD["keydir: key -> (file id, value offset, size, timestamp)"]
    end
    subgraph disk["Disk"]
        F1["1.data (immutable)"]
        F2["2.data (immutable)"]
        F3["3.data (active, append only)"]
    end
    W["put(k, v)"] -->|"1 append"| F3
    W -->|"2 update"| KD
    R["get(k)"] -->|"lookup"| KD -->|"1 seek + read"| F2
```

## Record format

Each entry on disk is self-describing:

```text
| CRC | timestamp | key size | value size | key | value |
```

The CRC lets recovery detect a record that was only partly written when the machine crashed. A **delete** appends a special **tombstone** value; the keydir entry is removed.

## Files, merging and hint files

The active file is closed when it reaches a size threshold, becomes **immutable**, and a new active file is opened. Old files accumulate dead data: overwritten values and deleted keys. **Merging** (compaction) reads the immutable files and writes new files containing only the **live** value of each key, then deletes the old ones. Writes continue to the active file during a merge.

When merging, Bitcask also writes a **hint file** next to each data file: the same entries without the values (key, position, size). On startup, the keydir is rebuilt by reading the hint files instead of scanning all the data, which makes restart fast.

## Trade-offs

| Strengths | Limits |
|---|---|
| predictable low latency: one seek per read, one append per write | **all keys must fit in RAM** (values do not) |
| high write throughput (sequential I/O) | **no range queries**: a hash index has no order |
| simple crash recovery: the log is the database | disk space amplification until merges run |
| easy backup: immutable files can be copied | restart time grows with the number of keys unless hint files exist |

Bitcask suits workloads with a moderate number of keys that are updated often, such as counters, sessions and per-user state. For huge key counts or range scans, an [LSM tree](02-sstables-and-lsm-trees.md) or a B-tree is the better choice.

## A working implementation

The program below implements the core of Bitcask: CRC-checked append-only records, a keydir, tombstones, file rotation, merging, and recovery that rebuilds the keydir by replaying the files and ignores a torn record at the tail.

```java title="MiniBitcask.java"
import java.io.Closeable;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.util.*;
import java.util.zip.CRC32;
import static java.nio.charset.StandardCharsets.UTF_8;
import static java.nio.file.StandardOpenOption.*;

public class MiniBitcask implements Closeable {
    /** keydir entry: where the latest value of a key lives. */
    record Location(Path file, long valueOffset, int size) {}

    private static final int HEADER = 12;               // crc, key length, value length
    private final Path dir;
    private final Map<String, Location> keydir = new HashMap<>();
    private Path active;
    private FileChannel out;
    int tornRecords;

    MiniBitcask(Path dir) throws IOException {
        this.dir = dir;
        List<Path> files = dataFiles();
        for (Path f : files) replay(f);                   // rebuild the keydir, oldest file first
        openActive(files.isEmpty() ? 1 : id(files.get(files.size() - 1)) + 1);
    }

    public void put(String key, String value) throws IOException {
        byte[] v = value.getBytes(UTF_8);
        keydir.put(key, new Location(active, append(out, key, v), v.length));
    }

    public void delete(String key) throws IOException {
        append(out, key, null);                           // tombstone
        keydir.remove(key);
    }

    public String get(String key) throws IOException {
        Location loc = keydir.get(key);
        if (loc == null) return null;
        try (FileChannel ch = FileChannel.open(loc.file(), READ)) {
            ByteBuffer b = ByteBuffer.allocate(loc.size());
            ch.read(b, loc.valueOffset());                // one seek, one read
            return new String(b.array(), UTF_8);
        }
    }

    /** Close the active file (it becomes immutable) and start a new one. */
    public void rotate() throws IOException { openActive(id(active) + 1); }

    /** Rewrite the immutable files so they contain only the live value of each key. */
    public void merge() throws IOException {
        List<Path> immutable = dataFiles().stream().filter(p -> !p.equals(active)).toList();
        if (immutable.isEmpty()) return;
        Path target = immutable.get(immutable.size() - 1);
        Path tmp = dir.resolve(id(target) + ".merging");
        Map<String, Location> moved = new HashMap<>();
        try (FileChannel ch = FileChannel.open(tmp, CREATE_NEW, WRITE, READ)) {
            for (String key : new TreeSet<>(keydir.keySet())) {
                if (!immutable.contains(keydir.get(key).file())) continue;
                byte[] v = get(key).getBytes(UTF_8);
                moved.put(key, new Location(target, append(ch, key, v), v.length));
            }
        }
        for (Path p : immutable) Files.delete(p);
        Files.move(tmp, target, StandardCopyOption.ATOMIC_MOVE);
        keydir.putAll(moved);
    }

    private long append(FileChannel ch, String key, byte[] value) throws IOException {
        byte[] k = key.getBytes(UTF_8);
        int valueLength = value == null ? -1 : value.length;   // -1 marks a tombstone
        ByteBuffer body = ByteBuffer.allocate(8 + k.length + Math.max(valueLength, 0));
        body.putInt(k.length).putInt(valueLength).put(k);
        if (value != null) body.put(value);
        CRC32 crc = new CRC32();
        crc.update(body.array());
        ByteBuffer record = ByteBuffer.allocate(4 + body.capacity());
        record.putInt((int) crc.getValue()).put(body.array()).flip();
        long start = ch.size();
        ch.write(record, start);
        ch.force(false);                                  // fsync before acknowledging
        return start + HEADER + k.length;
    }

    private void replay(Path f) throws IOException {
        try (FileChannel ch = FileChannel.open(f, READ)) {
            long pos = 0, size = ch.size();
            while (pos < size) {
                if (pos + HEADER > size) { tornRecords++; break; }   // not even a full header
                ByteBuffer h = ByteBuffer.allocate(HEADER);
                ch.read(h, pos);
                h.flip();
                int crc = h.getInt(), keyLength = h.getInt(), valueLength = h.getInt();
                long bodyLength = 8L + keyLength + Math.max(valueLength, 0);
                if (keyLength < 0 || pos + 4 + bodyLength > size) { tornRecords++; break; }
                ByteBuffer body = ByteBuffer.allocate((int) bodyLength);
                ch.read(body, pos + 4);
                CRC32 check = new CRC32();
                check.update(body.array());
                if ((int) check.getValue() != crc) { tornRecords++; break; }
                String key = new String(body.array(), 8, keyLength, UTF_8);
                if (valueLength < 0) keydir.remove(key);
                else keydir.put(key, new Location(f, pos + HEADER + keyLength, valueLength));
                pos += 4 + bodyLength;
            }
        }
    }

    private List<Path> dataFiles() throws IOException {
        try (var files = Files.list(dir)) {
            return files.filter(p -> p.toString().endsWith(".data"))
                        .sorted(Comparator.comparingInt(MiniBitcask::id)).toList();
        }
    }

    private void openActive(int id) throws IOException {
        if (out != null) out.close();
        active = dir.resolve(id + ".data");
        out = FileChannel.open(active, CREATE, WRITE, READ);
    }

    private static int id(Path p) {
        String name = p.getFileName().toString();
        return Integer.parseInt(name.substring(0, name.indexOf('.')));
    }

    String describe() throws IOException {
        StringBuilder sb = new StringBuilder();
        for (Path p : dataFiles()) sb.append(p.getFileName()).append('=').append(Files.size(p)).append("B ");
        return sb.toString().trim();
    }

    @Override public void close() throws IOException { out.close(); }

    public static void main(String[] args) throws IOException {
        Path dir = Files.createTempDirectory("bitcask");
        try (MiniBitcask db = new MiniBitcask(dir)) {
            db.put("user:1", "alice");
            db.put("user:2", "bob");
            db.put("user:1", "alice@new-mail");          // an update is just another append
            db.rotate();                                 // 1.data is now immutable
            db.delete("user:2");                         // tombstone in 2.data
            db.put("user:3", "carol");
            System.out.println("user:1 = " + db.get("user:1") + ", user:2 = " + db.get("user:2"));
            System.out.println("before merge: " + db.describe());
            db.merge();
            System.out.println("after merge:  " + db.describe());
        }
        // Simulate a crash in the middle of a write: half a record at the end of 2.data.
        Files.write(dir.resolve("2.data"), new byte[] {0, 0, 0, 1, 0, 0}, APPEND);
        try (MiniBitcask db = new MiniBitcask(dir)) {
            System.out.println("after restart: user:1 = " + db.get("user:1") + ", user:3 = " + db.get("user:3")
                    + ", torn records ignored = " + db.tornRecords);
        }
    }
}
```

```text title="Output"
user:1 = alice@new-mail, user:2 = null
before merge: 1.data=76B 2.data=41B
after merge:  1.data=32B 2.data=41B
after restart: user:1 = alice@new-mail, user:3 = carol, torn records ignored = 1
```

`1.data` held three records (76 bytes), two of them dead. After merging it holds only the live value of `user:1` (32 bytes). On restart the keydir is rebuilt from the files, and the half-written record is detected by its length and CRC and ignored. In real Bitcask, a hint file would let the restart skip reading the values.

## Engineering scenario

A team used a Bitcask-style store for 40 million session tokens. Writes were fast, but restarts took 9 minutes because each node scanned 60 GB of data files to rebuild its keydir, and memory for the keydir grew with every new session. Hint files cut restart to under a minute; a TTL with periodic merges cleared expired sessions so that the key count, and therefore RAM, stopped growing.

## Common mistakes

- Choosing a hash-indexed log when range queries ("all sessions of user X") are needed.
- Forgetting that every key lives in RAM: key count, not data size, is the limit.
- Never merging, so disk usage grows with every update.
- Treating an append as durable without fsync.

## Interview questions

??? question "How does Bitcask read a value with a single disk seek?"
    The in-memory keydir holds, for every key, the file id, offset and size of its latest value. A read is a hash lookup followed by one positioned read. **Follow-up:** "What is the limit?" All keys must fit in memory.

??? question "How are deletes and updates handled in an append-only log?"
    Updates append a new record and repoint the keydir; deletes append a tombstone and remove the key. Merging later removes the old values and tombstones.

??? question "How does Bitcask recover after a crash?"
    It rebuilds the keydir by reading hint files where present, or the data files otherwise. CRCs detect a partly written last record, which is discarded.

## Exercises

1. Add a hint file to `MiniBitcask` during `merge` and use it in the constructor.
2. Add a size threshold so that `put` rotates the active file automatically.

## Summary

Bitcask = append-only data files + an in-memory hash index of every key. One append per write, one seek per read, simple recovery. Merging reclaims space and hint files speed restarts. It needs all keys in RAM and cannot do range queries.
