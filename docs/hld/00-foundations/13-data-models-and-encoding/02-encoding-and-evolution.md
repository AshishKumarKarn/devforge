---
level: Senior
priority: critical
summary: Text versus binary encodings, Protocol Buffers and Avro, backward and forward compatibility, and the three ways data flows between processes.
objectives:
  - Define backward and forward compatibility and why rolling upgrades need both
  - Explain how Protocol Buffers and Avro evolve schemas, with a working wire-format example
  - Apply compatibility rules to databases, APIs and message streams
related: [hld/08-messaging/index.md, hld/03-networking/protocols.md, hld/00-foundations/02-scalability-and-qualities/02-maintainability-evolvability.md]
refs: [ddia, protobuf, avro, parquet]
---
# Encoding and schema evolution

## Why compatibility matters

Data written by one version of code is read by another. During a **rolling upgrade** old and new code run side by side; mobile clients update whenever users feel like it; a database row written five years ago is still read today. Two directions matter:

| Compatibility | Meaning | Needed when |
|---|---|---|
| **Backward** | new code can read data written by old code | always: data outlives code |
| **Forward** | old code can read data written by new code | rolling upgrades, old clients, consumers upgraded after producers |

Backward compatibility is usually easy (the new code knows the old format). Forward compatibility requires old code to **ignore what it does not understand**, and ideally to **preserve** it when it rewrites a record.

## Encoding formats

| Format | Schema | Size | Evolution | Typical use |
|---|---|---|---|---|
| JSON, XML, CSV | optional (JSON Schema, XSD) | large: field names in every record | loose; numbers and binary data are ambiguous (JSON cannot represent integers above 2^53 exactly in JavaScript; no binary type) | public APIs, configuration |
| Java serialisation, pickle | language-specific | varies | poor; security problems with deserialising untrusted input | avoid for anything persisted or shared |
| **Protocol Buffers**, Thrift | required (IDL), **field numbers** | compact | by field number | RPC (gRPC), events |
| **Avro** | required, matched by **field name**; writer's and reader's schemas | most compact | by name with defaults | data pipelines, Kafka with a schema registry, Hadoop |
| Parquet, ORC | required | columnar, compressed | by column | analytics files |

For one example record, the first edition of DDIA measures 81 bytes as JSON, 59 bytes with Thrift's binary protocol, 34 with Thrift's compact protocol, 33 with Protocol Buffers and 32 with Avro.

## Protocol Buffers: how field numbers make evolution work

Each field is encoded as a **tag** (field number and wire type) followed by its value; field names are not in the data. The wire type tells a reader how many bytes to skip for a field it does not know.

```java title="WireFormatDemo.java"
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** A minimal Protocol Buffers wire-format encoder and decoder (varint and length-delimited fields). */
public class WireFormatDemo {
    static void varint(ByteArrayOutputStream out, long v) {
        while ((v & ~0x7FL) != 0) { out.write((int) ((v & 0x7F) | 0x80)); v >>>= 7; }
        out.write((int) v);
    }
    static void tag(ByteArrayOutputStream out, int field, int wireType) { varint(out, ((long) field << 3) | wireType); }
    static void string(ByteArrayOutputStream out, int field, String s) {
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        tag(out, field, 2);
        varint(out, b.length);
        out.writeBytes(b);
    }

    /** Version 2 of the schema: 1 = name, 2 = favourite_number, 3 = interests (new, repeated). */
    static byte[] encodeV2() {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        string(out, 1, "Asha");
        tag(out, 2, 0);
        varint(out, 1337);
        string(out, 3, "systems");
        string(out, 3, "chess");
        return out.toByteArray();
    }

    /** An old reader that only knows fields 1 and 2 and skips anything else by wire type. */
    static Map<String, Object> decodeV1(byte[] data) {
        Map<String, Object> result = new LinkedHashMap<>();
        int[] pos = {0};
        List<Integer> skipped = new ArrayList<>();
        while (pos[0] < data.length) {
            long key = readVarint(data, pos);
            int field = (int) (key >>> 3), wireType = (int) (key & 7);
            if (wireType == 0) {
                long v = readVarint(data, pos);
                if (field == 2) result.put("favourite_number", v); else skipped.add(field);
            } else if (wireType == 2) {
                int len = (int) readVarint(data, pos);
                String s = new String(data, pos[0], len, StandardCharsets.UTF_8);
                pos[0] += len;
                if (field == 1) result.put("name", s); else skipped.add(field);
            } else throw new IllegalStateException("unsupported wire type " + wireType);
        }
        result.put("skipped unknown fields", skipped);
        return result;
    }

    static long readVarint(byte[] d, int[] pos) {
        long v = 0;
        for (int shift = 0; ; shift += 7) {
            int b = d[pos[0]++] & 0xFF;
            v |= (long) (b & 0x7F) << shift;
            if ((b & 0x80) == 0) return v;
        }
    }

    public static void main(String[] args) {
        byte[] binary = encodeV2();
        String json = "{\"name\":\"Asha\",\"favourite_number\":1337,\"interests\":[\"systems\",\"chess\"]}";
        System.out.println("JSON:     " + json.getBytes(StandardCharsets.UTF_8).length + " bytes");
        System.out.println("protobuf: " + binary.length + " bytes  " + HexFormat.ofDelimiter(" ").formatHex(binary));
        System.out.println("old reader decodes: " + decodeV1(binary));
    }
}
```

```text title="Output"
JSON:     71 bytes
protobuf: 25 bytes  0a 04 41 73 68 61 10 b9 0a 1a 07 73 79 73 74 65 6d 73 1a 05 63 68 65 73 73
old reader decodes: {name=Asha, favourite_number=1337, skipped unknown fields=[3, 3]}
```

`0a` is field 1 with wire type 2 (length-delimited), `10` is field 2 as a varint, and 1337 is the two-byte varint `b9 0a`. The old reader has never heard of field 3, but the wire type tells it the length, so it skips both entries and keeps working: **forward compatibility**.

**Protocol Buffers rules**:

- Never change a field's **number**; names can change freely.
- New fields get new numbers; old code ignores them.
- Remove a field only if it is optional, and **reserve** its number so it is never reused.
- Changing types is possible only between compatible encodings (for example `int32` and `int64`, with truncation if old code reads a large value).

## Avro: writer's and reader's schema

Avro data contains **no field numbers and no names**: just values in schema order. It can only be decoded with the **writer's schema**. The reader resolves the writer's schema against its own **reader's schema**, matching fields **by name**:

| Situation | Resolution |
|---|---|
| field in writer's schema, not in reader's | ignored |
| field in reader's schema, not in writer's | filled with the reader's **default** |
| field order differs | irrelevant, matched by name |

So fields may only be added or removed **with defaults**; nullable fields are unions with `null`. The writer's schema travels **once per file** (Avro container files), as a **version number in each record** looked up in a **schema registry** (the usual Kafka setup), or once per connection. Because there are no hand-assigned numbers, Avro schemas can be generated automatically from database schemas, which makes it popular in data pipelines.

## The three ways data flows

| Dataflow | Who encodes and decodes | Compatibility concern |
|---|---|---|
| **Through databases** | a process writes, a later (possibly newer or older) process reads | data outlives code: backward always; forward during rollouts; **preserve unknown fields** when old code rewrites a record |
| **Through services** (REST, gRPC) | clients and servers deploy independently | servers upgrade first, so requests need backward compatibility and responses forward compatibility; version public APIs |
| **Through messages** (queues, logs, actors) | producers and consumers deploy independently; old messages are replayed | both directions; a schema registry enforces compatibility rules at publish time |

**Preserve unknown fields**: a classic bug is old code reading a record into a model object, dropping the field it does not know, and writing the record back. The new field is silently lost.

## Engineering scenario

A team added a `discount_code` field to an order event and deployed the producer first. One consumer used a strict JSON deserialiser configured to fail on unknown properties; it crashed on every new event and its partition lag grew for an hour. Moving the topic to Avro with a schema registry in `FULL` compatibility mode made such changes checkable at build time, and every deserialiser was configured to ignore unknown fields.

## Common mistakes

- Reusing a deleted Protocol Buffers field number.
- Adding a required field: old writers will not set it.
- Strict deserialisers that reject unknown fields.
- Java serialisation or pickle for persisted or shared data.

## Interview questions

??? question "What are backward and forward compatibility, and why are both needed?"
    Backward: new code reads old data. Forward: old code reads new data. Rolling upgrades and independently deployed producers and consumers mean both versions are live together, and stored data outlives code. **Follow-up:** "How does Protocol Buffers achieve forward compatibility?" Unknown field numbers are skipped using the wire type.

??? question "How does Avro differ from Protocol Buffers?"
    Avro has no field tags; values are decoded with the writer's schema and resolved against the reader's schema by field name, with defaults filling gaps. Protocol Buffers uses field numbers embedded in the data. Avro is better for schemas generated dynamically; Protocol Buffers for hand-written RPC contracts.

## Exercises

1. Add a field 4 (`email`) to `WireFormatDemo` and confirm the old reader still works. Then make the old reader preserve unknown fields when re-encoding.
2. Write compatibility rules for your team's event schemas.

## Summary

Data outlives code, and rollouts mix versions, so encodings must be backward and forward compatible. Binary schema-based formats are compact and evolvable: Protocol Buffers by field number, Avro by name with writer and reader schemas. Apply the rules to databases, APIs and messages alike, and never drop unknown fields.
