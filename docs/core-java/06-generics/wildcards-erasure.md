---
level: Senior
objectives:
  - Apply PECS and explain why it works
  - Describe erasure, bridge methods and heap pollution
  - List what erasure forbids and the standard workarounds
prereqs: [core-java/06-generics/index.md]
related: [core-java/07-collections/index.md, core-java/08-functional-programming/streams.md]
refs: [jls4, jls5, jls8, api-comparator]
---
# Wildcards, PECS and erasure

## Why wildcards

Invariance is safe but rigid. A method that only *reads* numbers should accept `List<Integer>`. One that only *adds* integers should accept `List<Object>`. Wildcards express variance **at the point of use**.

## PECS: producer extends, consumer super

```java title="Pecs.java"
import java.util.*;

public class Pecs {
    static <T> void copy(List<? super T> dst, List<? extends T> src) {
        for (T item : src) dst.add(item);
    }
    static double sum(Collection<? extends Number> numbers) {
        double total = 0;
        for (Number n : numbers) total += n.doubleValue();
        return total;
    }
    public static void main(String[] args) {
        List<Integer> ints = List.of(1, 2, 3);
        List<Number> numbers = new ArrayList<>(List.of(0.5));
        copy(numbers, ints);
        System.out.println(numbers + " " + sum(numbers) + " " + sum(ints));
    }
}
```

```text title="Output"
[0.5, 1, 2, 3] 6.5 6.0
```

| Declaration | Could actually be | Read as | Add |
|---|---|---|---|
| `List<? extends Number>` | `List<Integer>`, `List<Double>`, ... | `Number` | only `null` |
| `List<? super Integer>` | `List<Integer>`, `List<Number>`, `List<Object>` | `Object` | `Integer` |
| `List<Integer>` | exactly that | `Integer` | `Integer` |

Why can you not add to `? extends Number`? The compiler knows only that there is *some* element type below `Number`. Adding an `Integer` would corrupt a `List<Double>`.

Two habits follow. If a parameter both produces and consumes, use an exact type. And **do not return wildcard types**, because they force the wildcard on every caller. `Comparator<? super T>` and `Function<? super T, ? extends R>` throughout the JDK are PECS applied to functions: inputs are consumed, results are produced.

## Type erasure

The compiler checks generics, then removes them. `T` becomes its first bound, or `Object`, and casts are inserted at use sites.

```mermaid
flowchart LR
    S["Box of String, source"] --> C["javac checks types"]
    C --> E["one class: Box with Object field"]
    E --> U["call site: checkcast String"]
    C --> M["Signature attribute keeps generics for reflection"]
```

**Why erase?** Migration. In 2004 billions of lines used raw collections. Erasure let a library become generic while old binaries kept linking, in either order. C# chose reified generics and needed parallel collection classes.

What erasure forbids: `new T()`, `T.class`, `x instanceof List<String>` for an unrelated static type, generic array creation, overloads that differ only in type arguments, catching a `T`, and primitives as type arguments.

### Bridge methods

```java
class Version implements Comparable<Version> {
    public int compareTo(Version other) { return 0; }
    // javac also emits: public synthetic bridge int compareTo(Object o) { return compareTo((Version) o); }
}
```

The erased interface method takes `Object`. Without the bridge, the JVM would not see `compareTo(Version)` as an implementation.

### Heap pollution

```java title="Pollution.java"
import java.util.*;

public class Pollution {
    @SuppressWarnings({"unchecked", "rawtypes"})
    public static void main(String[] args) {
        List<String> names = new ArrayList<>();
        List raw = names;
        raw.add(42);                                  // unchecked, no failure here
        System.out.println("size " + names.size());
        Object first = names.get(0);
        System.out.println("as Object " + first);
        try {
            String s = names.get(0);                  // hidden checkcast fails here
        } catch (ClassCastException e) {
            System.out.println("ClassCastException on read");
        }
    }
}
```

```text title="Output"
size 1
as Object 42
ClassCastException on read
```

The failure appears far from the bug, at a line with no visible cast. To find the culprit, wrap the list in `Collections.checkedList(list, String.class)` during debugging: the bad **insert** then fails.

`@SafeVarargs` is a promise that a generic varargs method neither stores into nor leaks its array. It suppresses the warning; it does not make anything safe.

## Engineering scenario

A deserialization helper declared `<T> List<T> parseList(String json)` and returned a list of `LinkedHashMap`. The calling code compiled, the list was cached, and a `ClassCastException` surfaced in an unrelated report hours later. Passing `TypeReference<List<T>>` fixed it. An unchecked warning is a compiler statement that it cannot prove safety; treat it as an unanswered review comment.

## Interview questions

??? question "If generics are erased, how can reflection read List<String> from a field?"
    Declarations are kept in `Signature` attributes: fields, method signatures, superclasses. What is gone is the type argument of an **instance**. `field.getGenericType()` works; asking an `ArrayList` object what it holds cannot.

??? question "Why does Collections.max have the signature T extends Object & Comparable<? super T>?"
    The leading `Object &` makes the erasure `Object`, matching the pre-generic method `Object max(Collection)`, so old binaries still link. It is a rare case in which the order of bounds is there only for binary compatibility.

??? question "What is wildcard capture?"
    When `swap(List<?> l)` needs to write back an element it just read, the compiler cannot name the unknown type. A private helper `<T> void swapHelper(List<T> l)` captures it as `T`. The public API stays simple and the implementation type-checks.

??? question "Does Valhalla end erasure?"
    Not immediately. Value objects (JEP 401) concern identity. Specialized generics over primitives and value types are a separate, later goal. Avoid claiming `List<int>` is coming in a particular release.

## Exercises

1. Give the most flexible signature for `void addAllMatching(source, predicate, sink)`.
2. Compile a class with overloads `f(List<String>)` and `f(List<Integer>)`, read the error and explain it in terms of descriptors.

## Summary

Wildcards add variance where a method uses a type; PECS tells you which. Erasure preserved compatibility at the cost of run-time type information, and it explains bridges, heap pollution and every restriction on `T`.
