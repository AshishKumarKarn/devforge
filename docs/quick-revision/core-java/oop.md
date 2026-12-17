---
level: Intermediate
objectives:
  - Separate compile-time overload resolution from runtime dispatch
  - State the equals and hashCode contract and the immutability recipe
related: [core-java/03-oop/index.md, core-java/03-oop/object-contracts.md, core-java/03-oop/abstraction-composition.md]
refs: [jls8, jls9, api-object, api-record]
---
# OOP in eight minutes

## In one minute

- **Overloading** is chosen at compile time from static types. **Overriding** is chosen at run time from the object's class.
- Fields, static methods and private methods are **not** polymorphic.
- `equals` and `hashCode` go together: equal objects must have equal hash codes.
- Prefer composition to inheritance; inherit only for a true "is-a" with a designed extension point.
- Records give value semantics for free; sealed types give closed hierarchies that `switch` can check exhaustively.

## Dispatch table

| Member | Chosen by | Overridable |
|---|---|---|
| Instance method | runtime class | yes |
| Static method | declared type | hidden, not overridden |
| Field | declared type | hidden |
| Private method | declaring class | no |
| Overload choice | compile time: exact, widening, boxing, varargs | |

## Contracts

- `equals`: reflexive, symmetric, transitive, consistent, `x.equals(null)` is false.
- `hashCode`: equal objects → equal codes; unequal objects may collide.
- `compareTo` should be consistent with `equals`, or sorted sets and maps behave differently from hash ones (`BigDecimal("1.0")` vs `"1.00"`).
- Symmetry breaks with `instanceof` checks across subclasses: prefer `getClass()` comparison, or make classes final.

## Immutability recipe

1. `final` class (or private constructor).
2. All fields `private final`.
3. Defensive copies of mutable inputs and outputs (`List.copyOf`).
4. No setters; no `this` escaping from the constructor.

Records do 2 automatically, but not 3: a record holding a `List` is only as immutable as the list.

## Traps

- Calling an overridable method from a constructor runs the subclass version before the subclass fields are initialised.
- `protected` also grants access to the whole package.
- A default method conflicts when two interfaces provide it: the class must override and pick, e.g. `A.super.m()`.
- Mutable fields used in `hashCode` make objects disappear from hash sets after mutation.

## Rapid-fire questions

??? question "Can you override a static method?"
    No. A static method with the same signature in a subclass hides the parent's; the call is resolved by the reference's declared type.

??? question "Abstract class or interface?"
    Interface for a capability many unrelated types share, with default methods for evolution. Abstract class when sharing state and constructor logic in a hierarchy you control.

??? question "Which overload is chosen for `m(5)` with `m(long)` and `m(Integer)`?"
    `m(long)`: widening is preferred to boxing.

??? question "Why make a class final?"
    To keep its contracts (equality, immutability, security) under your control. Extension must be designed, otherwise it is a liability.

## Say it in an interview

"Overloads are resolved by the compiler, overrides by the JVM through virtual dispatch. For value types I use records, keep them deeply immutable with copies, and remember that equals, hashCode and compareTo must agree, or collections disagree with each other."
