---
level: Senior
priority: critical
objectives:
  - State the equals and hashCode contracts and show what breaks when they are violated
  - Implement both correctly for hierarchies, entities and records
  - Explain identity hash codes and the Object methods still worth knowing
prereqs: [core-java/03-oop/index.md]
related: [core-java/07-collections/hashmap.md, core-java/07-collections/sorted-and-heaps.md]
refs: [api-object, api-record, jep421, api-comparator]
---
# Object, equals and hashCode

## Why a contract

Hash collections locate an object in two steps: the hash picks a bucket, then `equals` confirms the match. The collection cannot verify your methods. It trusts them, and when the trust is broken the result is not an exception but an element that is present and cannot be found.

## The rules

`equals` must be **reflexive**, **symmetric**, **transitive**, **consistent**, and `x.equals(null)` must be false.

`hashCode` must be consistent while the fields used in `equals` do not change, and **equal objects must have equal hash codes**. Unequal objects may collide.

```mermaid
flowchart LR
    G["get(key)"] --> H["key.hashCode()"] --> B["choose bucket"]
    B --> C{"same stored hash?"}
    C -- no --> N["next node or null"]
    C -- yes --> E{"same reference or equals?"}
    E -- yes --> V["return value"]
    E -- no --> N
```

## Breaking it

```java title="LostKey.java"
import java.util.*;

public class LostKey {
    static class Point {
        int x, y;
        Point(int x, int y) { this.x = x; this.y = y; }
        @Override public boolean equals(Object o) {
            return o instanceof Point p && p.x == x && p.y == y;
        }
        @Override public int hashCode() { return 31 * x + y; }
    }

    public static void main(String[] args) {
        Set<Point> set = new HashSet<>();
        Point p = new Point(1, 2);
        set.add(p);
        p.x = 99;
        System.out.println(set.contains(p));
        System.out.println(set.contains(new Point(1, 2)));
        System.out.println(set.iterator().next() == p);
        System.out.println(set.remove(p) + " size=" + set.size());
    }
}
```

```text title="Output"
false
false
true
false size=1
```

The element is stranded. The new hash leads to the wrong bucket. The old coordinates lead to the right bucket, but `equals` now fails. It is reachable only through iteration, which makes this a memory leak as well as a logic bug. **Keys must be effectively immutable.**

## A correct implementation

```java
@Override public boolean equals(Object o) {
    if (this == o) return true;
    if (!(o instanceof Money other)) return false;   // also handles null
    return amountMinor == other.amountMinor && currency.equals(other.currency);
}
@Override public int hashCode() {
    return 31 * Long.hashCode(amountMinor) + currency.hashCode();
}
```

For plain data, use a `record` and write neither method. `Objects.hash(...)` is readable, but it allocates a varargs array and boxes primitives, so avoid it in keys on very hot paths.

### instanceof or getClass?

If `ColorPoint extends Point` adds a field to `equals`, you cannot keep both symmetry and transitivity:

- With `instanceof`, `point.equals(colorPoint)` is true while the reverse is false. Ignoring colour in mixed comparisons restores symmetry but breaks transitivity.
- With `getClass()`, the contract holds, but a trivial subclass, including a Hibernate proxy, never equals its parent. That violates substitutability.

There is no way to extend an instantiable class, add a value component and preserve the contract. Make value classes `final` (records are), or use composition.

### JPA entities

A generated ID is null before persisting, so hashing it changes the hash after `save`. Two workable strategies:

1. Use a stable business key if one exists.
2. Compare by ID when non-null, and return a **constant** `hashCode`, for example `getClass().hashCode()` adjusted for proxies. Collections of one entity type degrade, which is tolerable for the small sets that associations should contain. Assigning a UUID in the constructor avoids the issue entirely.

## compareTo consistency

`TreeSet` and `TreeMap` use only `compareTo` or the comparator, never `equals`. `new BigDecimal("1.0")` and `new BigDecimal("1.00")` are two elements in a `HashSet` and one in a `TreeSet`. Never implement `compareTo` by subtraction, since it overflows; use `Integer.compare` or `Comparator.comparingInt`.

## The rest of Object

| Method | What to remember |
|---|---|
| `hashCode` default | *Identity hash*, generated lazily on first call and stored in the object header. It is not the address, because objects move |
| `toString` | Override for diagnostics. Never include secrets. Beware of lazy associations |
| `clone` | Shallow, bypasses constructors, throws a checked exception. Prefer copy constructors. `array.clone()` is fine |
| `finalize` | Deprecated for removal (JEP 421). Use try-with-resources, or `Cleaner` as a safety net |
| `wait`, `notify` | Call only while holding the monitor, always in a loop. Prefer `java.util.concurrent` |
| `getClass` | Exact run-time class |

## Interview questions

??? question "What happens if hashCode always returns 1?"
    It is legal and correct, but every entry lands in one bucket. Since Java 8 such a bucket becomes a red-black tree, so lookups are O(log n) if the keys are `Comparable`. If they are not, the tree is ordered by class name and identity hash, and a failed search may have to visit both subtrees, approaching O(n).

??? question "Two objects are equal but have different hash codes. What do you observe?"
    `HashSet` can hold both, `map.get(equalKey)` may return null, and `distinct()` keeps duplicates. It is *intermittent*, since two hashes may still fall in the same bucket. But `HashMap` compares the stored hash before calling `equals`, so it usually fails even then.

??? question "Why 31 in hash computations?"
    It is an odd prime, so multiplication does not discard information the way an even factor does on overflow, and `31 * h` can be computed as `(h << 5) - h`. The spread is adequate and cheap. For `String` the formula is specified, so it can never change.

??? question "What do records generate, and what is the trap?"
    `equals`, `hashCode` and `toString` from all components. Array components are compared by reference, so `record Key(byte[] bytes)` is broken as a map key. `float` and `double` components are compared the way `Float.compare` and `Double.compare` do.

## Exercises

1. Write a property-style test that checks reflexivity, symmetry and hash consistency for any list of sample objects.
2. Show that `HashSet` and `TreeSet` disagree for `String.CASE_INSENSITIVE_ORDER`, and say which `Set` contract is violated.

## Summary

Equal objects need equal hashes, keys must not change, and you cannot extend a value class with more value state. Use records for data, constant or business-key hashes for entities, and library comparators for ordering.
