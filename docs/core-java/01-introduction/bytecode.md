---
level: Intermediate
objectives:
  - Read simple bytecode and connect it to the source that produced it
  - Explain the operand stack and local variable array
  - Use javap to settle arguments about what the compiler does
prereqs: [core-java/01-introduction/index.md]
related: [core-java/11-jvm/execution-engine.md, core-java/11-jvm/class-loading.md]
refs: [jvms2, jvms4, jvms6, jep280]
---
# Bytecode and execution

## Why learn to read bytecode

You rarely need to write it, but reading it answers questions the source cannot: does this loop box integers, does this `+` allocate, is this call virtual, why does `i++` lose updates. `javap` gives facts where a discussion gives opinions.

## The machine model

The JVM is a **stack machine**. Each method call gets a frame with a *local variable array* and an *operand stack*, both sized at compile time. Instructions push, pop and combine.

Why a stack and not registers? Stack code is compact, easy to generate, and assumes nothing about how many registers the real CPU has. The JIT converts it into register-based code anyway, so run-time speed is not affected.

```java title="Sum.java"
public class Sum {
    static int total;

    static int addUp(int[] values) {
        int sum = 0;
        for (int v : values) sum += v;
        return sum;
    }

    static void increment() { total++; }

    public static void main(String[] args) {
        System.out.println(addUp(new int[] {1, 2, 3}));
    }
}
```

`javap -c Sum` shows the static increment as four instructions:

```text
static void increment();
   0: getstatic     #7   // push the current value of total
   3: iconst_1           // push 1
   4: iadd               // pop two, push the sum
   5: putstatic     #7   // pop and store
   8: return
```

That listing is the entire explanation of the lost-update bug. Two threads can both execute `getstatic` before either executes `putstatic`. Marking the field `volatile` changes the ordering and visibility of the read and the write, but does not merge them into one step.

## Reading the enhanced for loop

| Bytecode | Stack after | Meaning |
|---|---|---|
| `aload_0` | array | load argument 0 |
| `astore_2` | empty | hidden copy of the array reference |
| `arraylength`, `istore_3` | empty | length is read once and cached |
| `iload 4`, `iload_3`, `if_icmpge` | empty | hidden index compared with length |
| `iaload`, `istore 5` | empty | bounds-checked element read |

For arrays, the compiler generates an index loop. For an `Iterable`, it generates `iterator()`, `hasNext()` and `next()` calls. That is why modifying a list inside for-each can throw `ConcurrentModificationException` while the array version cannot.

## The five invoke instructions

| Instruction | Used for | Target chosen |
|---|---|---|
| `invokestatic` | static methods | at link time |
| `invokespecial` | constructors, `super.m()` | at link time |
| `invokevirtual` | instance methods via a class type | at run time, vtable |
| `invokeinterface` | methods via an interface type | at run time, itable or inline cache |
| `invokedynamic` | lambdas, string concatenation, record methods, pattern switches | by a bootstrap method on first execution, then cached |

!!! tip "invokedynamic in one sentence"
    It lets the *library* decide at run time how a call site is implemented, so the JDK can improve lambda or concatenation strategy without you recompiling your code.

String concatenation is a good example. Until Java 8, `a + b` compiled to a `StringBuilder` chain baked into your class file. Since JDK 9 (JEP 280), it compiles to one `invokedynamic` and the runtime picks the strategy.

## What javac does and does not do

It **does** fold compile-time constants (`"a" + "b"`, `60 * 60`), inline `static final` constants into *other classes*, erase generics and insert casts, and desugar enums, inner classes and for-each.

It **does not** inline methods, hoist loop invariants or eliminate dead allocations. Those are JIT jobs.

!!! danger "Constant inlining bites in production"
    If library class `Limits` has `public static final int MAX = 10` and your code uses `Limits.MAX`, the literal 10 is copied into *your* class file. Upgrading the library jar to `MAX = 20` without recompiling leaves you on 10. Use a method, or a value that is not a constant expression, for anything that may change.

## Interview questions

??? question "What is the operand stack's maximum depth and who decides it?"
    `javac` computes `max_stack` and `max_locals` and writes them in the method's `Code` attribute. The verifier proves that no path exceeds them. Frame size is therefore known when the method is invoked, which makes frame allocation cheap.

??? question "Why does String in a switch work if the JVM only switches on ints?"
    The compiler desugars it to a `lookupswitch` on `hashCode()` followed by `equals()` checks, because different strings can share a hash. The generated code relies on `String.hashCode` being specified exactly, so it can never change.

??? question "How are lambdas compiled, compared with anonymous classes?"
    An anonymous class becomes a separate class file that is loaded and verified. A lambda's body becomes a private synthetic method, and the creation site becomes `invokedynamic`. `LambdaMetafactory` spins a hidden class on first use. A non-capturing lambda is normally a cached single instance; a capturing one allocates unless escape analysis removes it.

    **Trap:** the language does not guarantee that identity, so never synchronize on or compare lambdas by reference.

## Exercises

1. Compile `s += x` in a loop and find the concatenation call site. Then explain why hoisting a `StringBuilder` still matters despite `invokedynamic`.
2. Compare `javap -c -p` output for a lambda and an equivalent anonymous class.
3. Find the hidden cast the compiler inserts for `String s = list.get(0)`.

## Summary

Bytecode is a compact, verifiable stack language. `javac` translates faithfully and the JIT optimizes. When a question is about atomicity, boxing, dispatch or concatenation, `javap -c` is the fastest authority.
