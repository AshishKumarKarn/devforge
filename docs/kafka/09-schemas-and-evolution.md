---
level: Senior
summary: Why events need schemas, Avro, Protobuf and JSON Schema, how a schema registry stores versions and puts a schema id in each record, backward, forward and full compatibility with a runnable checker that applies Avro's resolution rules, safe evolution steps and deployment order.
objectives:
  - Explain how producers and consumers use a schema registry
  - Classify a schema change as backward, forward or fully compatible
  - Plan the deployment order for a schema change
related: [kafka/08-kafka-connect-and-cdc.md, microservices/02-api-contracts-and-versioning.md, kafka/02-producers-batching-acks-and-idempotence.md]
refs: [avro, schema-evolution]
---
# Schemas and evolution

## Why schemas

A topic outlives every producer version. Without an enforced schema, one deploy that renames a field breaks every consumer, and the bad records stay in the log until retention removes them. A schema makes the contract explicit, lets a registry reject incompatible changes **before** they are produced, and makes records compact (field names are not repeated in every record).

| Format | Strengths | Watch out for |
|---|---|---|
| **Avro** | compact, rich resolution rules, defaults, the long-time Kafka standard | needs the writer's schema to decode |
| **Protobuf** | compact, familiar from gRPC, field numbers make renames safe | no defaults beyond zero values; never reuse field numbers |
| **JSON Schema** | readable, easy for teams already on JSON | large records, looser evolution rules |

## The registry flow

```mermaid
sequenceDiagram
    autonumber
    participant P as Producer serializer
    participant R as Schema registry
    participant K as Kafka
    participant C as Consumer deserializer
    P->>R: register schema for subject orders-value
    R->>R: check compatibility against earlier versions
    alt compatible
        R-->>P: schema id 42
    else incompatible
        R-->>P: 409 conflict, the deploy fails before anything is produced
    end
    P->>K: magic byte, schema id 42, binary payload
    C->>K: fetch
    K-->>C: record with schema id 42
    C->>R: schema 42, cached after the first lookup
    R-->>C: writer schema
    C->>C: resolve writer schema against its own reader schema
```

- Steps 2 to 5 move the failure to build or deploy time, which is the whole point.
- Step 6: each record carries a 5-byte header (a magic byte and a 4-byte schema id), not the schema.
- Step 12: the consumer decodes with the **writer's** schema and maps the fields to its own **reader** schema. That resolution is what makes evolution possible.

## Compatibility, as rules

```java title="SchemaCompatibility.java"
import java.util.*;

/** Avro-style schema resolution rules, reduced to fields with types and optional defaults, as a registry checks them. */
public class SchemaCompatibility {
    record Field(String name, String type, boolean hasDefault) {}
    record Schema(int version, List<Field> fields) {
        Optional<Field> get(String n) { return fields.stream().filter(f -> f.name().equals(n)).findFirst(); }
    }

    /** Can a consumer using 'reader' decode data written with 'writer'? */
    static List<String> canRead(Schema reader, Schema writer) {
        List<String> problems = new ArrayList<>();
        for (Field rf : reader.fields()) {
            Optional<Field> wf = writer.get(rf.name());
            if (wf.isEmpty() && !rf.hasDefault()) problems.add("reader field '" + rf.name() + "' is missing in the data and has no default");
            if (wf.isPresent() && !promotable(wf.get().type(), rf.type()))
                problems.add("'" + rf.name() + "' changed " + wf.get().type() + " -> " + rf.type());
        }
        return problems;   // writer fields unknown to the reader are simply skipped
    }

    static boolean promotable(String from, String to) {
        return from.equals(to) || from.equals("int") && (to.equals("long") || to.equals("double")) || from.equals("long") && to.equals("double");
    }

    static String check(Schema oldS, Schema newS) {
        boolean backward = canRead(newS, oldS).isEmpty();   // new consumers read old data: upgrade consumers first
        boolean forward = canRead(oldS, newS).isEmpty();    // old consumers read new data: upgrade producers first
        String mode = backward && forward ? "FULL" : backward ? "BACKWARD only" : forward ? "FORWARD only" : "NONE";
        List<String> why = new ArrayList<>(canRead(newS, oldS)); why.addAll(canRead(oldS, newS));
        return mode + (why.isEmpty() ? "" : "  " + new LinkedHashSet<>(why));
    }

    static Field f(String n, String t) { return new Field(n, t, false); }
    static Field d(String n, String t) { return new Field(n, t, true); }

    public static void main(String[] args) {
        Schema v1 = new Schema(1, List.of(f("orderId", "string"), f("amount", "int"), d("currency", "string")));
        Map<String, Schema> changes = new LinkedHashMap<>();
        changes.put("add optional field with default", new Schema(2, List.of(f("orderId", "string"), f("amount", "int"), d("currency", "string"), d("channel", "string"))));
        changes.put("add required field, no default", new Schema(2, List.of(f("orderId", "string"), f("amount", "int"), d("currency", "string"), f("channel", "string"))));
        changes.put("remove field that had a default", new Schema(2, List.of(f("orderId", "string"), f("amount", "int"))));
        changes.put("remove required field", new Schema(2, List.of(f("orderId", "string"), d("currency", "string"))));
        changes.put("widen amount int -> long", new Schema(2, List.of(f("orderId", "string"), f("amount", "long"), d("currency", "string"))));
        changes.put("rename amount -> total", new Schema(2, List.of(f("orderId", "string"), f("total", "int"), d("currency", "string"))));
        changes.forEach((what, v2) -> System.out.printf("%-34s %s%n", what, check(v1, v2)));
    }
}
```

```text title="Output"
add optional field with default    FULL
add required field, no default     FORWARD only  [reader field 'channel' is missing in the data and has no default]
remove field that had a default    FULL
remove required field              BACKWARD only  [reader field 'amount' is missing in the data and has no default]
widen amount int -> long           BACKWARD only  ['amount' changed long -> int]
rename amount -> total             NONE  [reader field 'total' is missing in the data and has no default, reader field 'amount' is missing in the data and has no default]
```

| Mode | Guarantees | Deploy order | Allowed changes |
|---|---|---|---|
| **BACKWARD** (registry default) | new consumers read old data | consumers first, then producers | delete fields, add fields **with defaults** |
| **FORWARD** | old consumers read new data | producers first | add fields, delete fields that **had defaults** |
| **FULL** | both | any order | add or delete only fields with defaults |
| `*_TRANSITIVE` | the same, against all earlier versions, not just the last | | needed when consumers may replay old data |

- The safe default habit: **every new field gets a default**, and only fields with defaults are ever removed. That keeps changes FULL.
- Widening `int` to `long` is backward only: old consumers cannot read a `long`.
- A **rename** is never compatible. Do it in steps: add the new field with a default, write both, move consumers, then stop writing and remove the old one ("expand and contract", as for [APIs](../microservices/02-api-contracts-and-versioning.md)). Avro aliases can help readers.
- When a change is truly breaking, publish to a **new topic** (`orders.v2`) and migrate consumers, rather than forcing it into the old one.

## Engineering scenario

A producer team added a required `channel` field with no default and registered it with compatibility set to NONE "to unblock the release". Consumers on the old schema were fine, but a newly deployed analytics consumer that replayed the topic from the beginning failed on every old record: the reader schema required `channel`, the old data lacked it. The registry was set back to BACKWARD_TRANSITIVE, and the field got a default of `"unknown"`.

## Common mistakes

- Setting compatibility to NONE to get a change through.
- Required fields without defaults.
- Renaming fields in place.
- Reusing a deleted Protobuf field number.
- Plain JSON with no registry on topics shared between teams.

## Interview questions

??? question "What is the difference between backward and forward compatibility?"
    Backward: consumers with the new schema can read data written with the old one, so upgrade consumers first. Forward: consumers with the old schema can read data written with the new one, so upgrade producers first. Full means both.

??? question "How does a consumer know which schema a record was written with?"
    The serializer prefixes each record with a schema id from the registry. The deserializer fetches and caches that writer schema and resolves it against its own reader schema.

??? question "How do you rename a field in an event?"
    Expand and contract: add the new field with a default, produce both, migrate consumers to the new one, then stop producing and remove the old one. Or use a new topic for a breaking redesign.

## Exercises

1. Add enum handling to `SchemaCompatibility`: adding a symbol is safe for which readers, given Avro's enum default?
2. Your consumers replay 30 days of history on deploy. Which compatibility mode do you need, and why?

## Summary

Schemas turn the topic's implicit contract into an enforced one. A registry checks each new version and stamps records with a schema id; consumers resolve the writer schema against their reader schema. Give every field a default, never rename in place, and pick the compatibility mode from your deployment order and replay needs.
