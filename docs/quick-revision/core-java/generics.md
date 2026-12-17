---
level: Intermediate
objectives:
  - Explain type erasure and what it forbids
  - Apply PECS to choose wildcards
related: [core-java/06-generics/index.md, core-java/06-generics/wildcards-erasure.md]
refs: [jls4, api-comparator]
---
# Generics in seven minutes

## In one minute

- Generics are checked at compile time and **erased** at run time: `List<String>` and `List<Integer>` share one class.
- Invariance: `List<Integer>` is **not** a `List<Number>`. Arrays are covariant and check at run time (`ArrayStoreException`).
- Wildcards add flexibility: **P**roducer `extends`, **C**onsumer `super` (PECS).
- Bridge methods keep overriding working after erasure.

## What erasure forbids

| You cannot | Because | Workaround |
|---|---|---|
| `new T()`, `new T[n]` | T is unknown at run time | pass `Supplier<T>`, `Class<T>`, or `IntFunction<T[]>` |
| `x instanceof List<String>` | only `List` exists | `instanceof List<?>` |
| overload `m(List<String>)` and `m(List<Integer>)` | same erasure | different names |
| primitives as type arguments | type arguments are references | boxing, or specialised types |
| static field of type T | shared by all parameterisations | |

```java title="Erasure.java"
import java.util.*;

public class Erasure {
    static double sum(Collection<? extends Number> producer) {
        double s = 0; for (Number n : producer) s += n.doubleValue(); return s;
    }
    static void fill(List<? super Integer> consumer) { for (int i = 1; i <= 3; i++) consumer.add(i); }
    public static void main(String[] args) {
        System.out.println(new ArrayList<String>().getClass() == new ArrayList<Integer>().getClass());
        List<Number> numbers = new ArrayList<>();
        fill(numbers);
        System.out.println(sum(numbers) + " " + sum(List.of(1.5, 2.5)));
    }
}
```

```text title="Output"
true
6.0 4.0
```

## PECS in practice

`Collections.copy(List<? super T> dest, List<? extends T> src)`. `Comparator<? super T>` in sorting APIs, so a `Comparator<Object>` can sort strings. Return types should not use wildcards: they burden every caller.

## Rapid-fire questions

??? question "What does `List<?>` let you add?"
    Only `null`. You do not know the element type.

??? question "Raw types: why avoid them?"
    They switch off generic checking for the expression, so errors move from compile time to `ClassCastException` at run time. They exist only for pre-Java 5 compatibility.

??? question "What is heap pollution?"
    A variable of a parameterised type refers to an object of another parameterisation, usually through raw types or generic varargs. `@SafeVarargs` asserts a method does not cause it.

## Say it in an interview

"Generics are compile-time only, erased to bounds at run time, which is why I can't create `T` arrays or test `instanceof List<String>`. I use PECS for parameters — extends for what I read, super for what I write — and avoid wildcards in return types."
