---
level: Intermediate
objectives:
  - Write generic classes and methods with meaningful bounds
  - Explain what generics prove at compile time
  - Use recursive bounds and typesafe heterogeneous containers
related: [core-java/06-generics/wildcards-erasure.md, core-java/07-collections/index.md]
refs: [jls4, jls8, jls15]
---
# Generic classes and methods

## Why generics

Before Java 5 a list held `Object`. Every read needed a cast and a wrong insert failed somewhere else, possibly days later. Generics move that failure to the **line that inserts the wrong element**, at compile time. They add no run-time capability; they are a proof system on top of the same bytecode.

## Generic class and method

```java title="Repo.java"
import java.util.*;
import java.util.function.*;

public class Repo<K, V> {
    private final Map<K, V> store = new HashMap<>();
    private final Function<? super V, ? extends K> idOf;

    public Repo(Function<? super V, ? extends K> idOf) { this.idOf = idOf; }
    public void save(V value) { store.put(idOf.apply(value), value); }
    public Optional<V> find(K key) { return Optional.ofNullable(store.get(key)); }

    static <T extends Comparable<? super T>> T max(Collection<? extends T> items) {
        Iterator<? extends T> it = items.iterator();
        T best = it.next();
        while (it.hasNext()) { T next = it.next(); if (next.compareTo(best) > 0) best = next; }
        return best;
    }

    record User(int id, String name) {}

    public static void main(String[] args) {
        var users = new Repo<Integer, User>(User::id);
        users.save(new User(7, "asha"));
        System.out.println(users.find(7).map(User::name).orElse("none"));
        System.out.println(max(List.of(3, 9, 4)));
    }
}
```

```text title="Output"
asha
9
```

The class parameters `K, V` are fixed per instance. The method parameter `<T>` is inferred per call. A static method cannot use the class's type parameters, since there is only one copy of it for all instantiations.

## Bounded types

`<T extends Comparable<T>>` gives the body something to call and rejects wrong callers. Multiple bounds use `&`, with the class first: `<T extends Number & Comparable<T>>`. Erasure uses the **first** bound.

Why `Comparable<? super T>` in `max`? `java.sql.Timestamp` implements `Comparable<java.util.Date>`, inherited from its parent. With the strict bound `T extends Comparable<T>`, a list of timestamps would be rejected although it is perfectly comparable.

### Recursive bounds

`class Enum<E extends Enum<E>>` lets methods in the parent refer to the concrete subtype, so `compareTo(E other)` accepts only the same enum. Fluent builders use the same idea:

```java
abstract class Builder<T extends Builder<T>> {
    abstract T self();
    T name(String n) { /* store n */ return self(); }   // subclass methods remain chainable
}
```

## Typesafe heterogeneous container

A `Map<Class<?>, Object>` can hold many types safely if the *key* is the type token:

```java title="Context.java"
import java.util.*;

public class Context {
    private final Map<Class<?>, Object> values = new HashMap<>();
    public <T> void put(Class<T> type, T value) { values.put(type, type.cast(value)); }
    public <T> T get(Class<T> type) { return type.cast(values.get(type)); }

    public static void main(String[] args) {
        var ctx = new Context();
        ctx.put(String.class, "tenant-a");
        ctx.put(Integer.class, 42);
        String tenant = ctx.get(String.class);
        System.out.println(tenant + " " + ctx.get(Integer.class));
    }
}
```

```text title="Output"
tenant-a 42
```

The limit is that `List<String>.class` does not exist. Libraries work around it with *super type tokens*: `new TypeReference<List<String>>() {}` creates an anonymous subclass, and a subclass's generic superclass **is** recorded in the class file and readable by reflection. Jackson and Spring use exactly this.

## Common mistakes

- **Raw types**. `List list` switches off checking for the whole expression, not just the argument.
- A type parameter used only once in a signature. `<T> void print(List<T> l)` gains nothing over `List<?>`.
- `<T> T get(String key)` with an unchecked cast inside. It compiles for any `T` and fails at the caller.

## Interview questions

??? question "Why is List<String> not a subtype of List<Object>?"
    If it were, you could write `List<Object> o = strings; o.add(42);` and a later read of a `String` would fail. Arrays allow this and pay with a run-time store check. Generics have no element type at run time, so they must forbid it at compile time.

??? question "What is the difference between List, List<?> and List<Object>?"
    `List` is raw, with checks off. `List<?>` is a list of some unknown type: you can read `Object` and add only `null`. `List<Object>` is a list that truly accepts anything, and a `List<String>` cannot be assigned to it.

??? question "Can you create an array of a type parameter?"
    Not with `new T[n]`, since `T` is unknown at run time. Use `(T[]) new Object[n]` kept strictly private, as `ArrayList` effectively does, or `Array.newInstance(componentType, n)` when the array escapes and its real type matters. That is why `toArray(T[] a)` takes an array argument.

## Exercises

1. Write `<T> Map<Boolean, List<T>> split(Collection<? extends T> in, Predicate<? super T> p)` and justify each wildcard.
2. Implement a type token that captures `Map<String, List<Integer>>` and prints it.

## Summary

Generics are compile-time proofs. Bounds tell the compiler what a type can do, `? super T` in `Comparable` admits inherited comparison, and class tokens carry types to run time when you need them.
