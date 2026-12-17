---
level: Senior
objectives:
  - Predict program output by applying rules, not intuition
  - Explain each result with the rule behind it
related: [core-java/02-fundamentals/index.md, core-java/03-oop/index.md, core-java/05-exceptions/index.md]
refs: [jls12, jls15, jls8]
---
# Output prediction

Cover the output, write your prediction *and the reason*, then compare. All programs were executed.

## 1. Initialization order

```java title="P1.java"
public class P1 {
    static { System.out.print("A "); }
    { System.out.print("B "); }
    P1() { this(1); System.out.print("C "); }
    P1(int x) { System.out.print("D "); }
    static class Sub extends P1 {
        static { System.out.print("E "); }
        { System.out.print("F "); }
        Sub() { System.out.print("G "); }
    }
    public static void main(String[] args) { new Sub(); new Sub(); System.out.println(); }
}
```

```text title="Output"
A E B D C F G B D C F G 
```

Statics once, parent first. Instance initializers run after `super()` and before the constructor body, and only once, in the constructor that calls `super` rather than `this`.

## 2. Singleton with a surprise

```java title="P2.java"
public class P2 {
    private static final P2 INSTANCE = new P2();
    private static int count = 10;
    private static final int LIMIT = 5;
    private final int seen;
    private P2() { count++; seen = count + LIMIT; }
    public static void main(String[] args) { System.out.println(INSTANCE.seen + " " + count); }
}
```

```text title="Output"
6 10
```

Static initializers run in textual order. The constructor sees `count` as 0, makes it 1, and `LIMIT` is a compile-time constant, so 1 + 5 = 6. Then `count = 10` overwrites the increment.

## 3. Nested finally

```java title="P3.java"
public class P3 {
    static int f() {
        int x = 0;
        try { x = 1; throw new IllegalStateException(); }
        catch (IllegalStateException e) { x = 2; return x; }
        finally { x = 3; System.out.print("finally " + x + ", "); }
    }
    public static void main(String[] args) { System.out.println("returned " + f()); }
}
```

```text title="Output"
finally 3, returned 2
```

The return value was saved before `finally` ran.

## 4. Overloads with null and char

```java title="P4.java"
public class P4 {
    static void p(Object o) { System.out.print("Object "); }
    static void p(char[] c) { System.out.print("char[] "); }
    static void q(int i) { System.out.print("int "); }
    static void q(double d) { System.out.print("double "); }
    static void q(Character c) { System.out.print("Character "); }
    public static void main(String[] args) {
        p(null); p((Object) null); q('a'); q(5L);
        System.out.println();
    }
}
```

```text title="Output"
char[] Object int double 
```

`q('a')` widens to `int` before boxing is considered. `q(5L)` cannot narrow to `int`, so it widens to `double`.

## 5. Strings and +=

```java title="P5.java"
public class P5 {
    public static void main(String[] args) {
        String s = "x";
        s += 1 + 2;
        s += 'a' + 1;
        s = s + 1 + 2;
        System.out.println(s);
        System.out.println(1 + 2 + "y" + 1 + 2);
        String a = null;
        a += "b";
        System.out.println(a);
    }
}
```

```text title="Output"
x39812
3y12
nullb
```

The right side of `+=` is evaluated first as a number: 3, then 98.

## 6. Streams and peek

```java title="P6.java"
import java.util.stream.*;

public class P6 {
    public static void main(String[] args) {
        long n = Stream.of(1, 2, 3).peek(System.out::print).count();
        System.out.println(" count " + n);
        int sum = Stream.of(3, 1, 2).peek(System.out::print).sorted().limit(1).mapToInt(i -> i).sum();
        System.out.println(" sum " + sum);
    }
}
```

```text title="Output"
 count 3
312 sum 1
```

The size of the first stream is known, so `count` skips the pipeline. `sorted` is a barrier, so all elements pass `peek` before `limit` can act.

## 7. Generic remove

```java title="P7.java"
import java.util.*;

public class P7 {
    public static void main(String[] args) {
        Set<Short> set = new HashSet<>();
        for (short i = 0; i < 5; i++) { set.add(i); set.remove(i - 1); }
        System.out.println(set.size());
        List<Integer> list = new ArrayList<>(List.of(3, 2, 1));
        list.remove(2); list.remove((Integer) 3);
        System.out.println(list);
    }
}
```

```text title="Output"
5
[2]
```

`i - 1` is an `int`, boxed to `Integer`, which never equals a `Short`. `remove(Object)` accepts anything, so the compiler stays silent.

## 8. Threads and interruption

```java title="P8.java"
public class P8 {
    public static void main(String[] args) throws Exception {
        Thread t = new Thread(() -> {
            try { Thread.sleep(10_000); }
            catch (InterruptedException e) { System.out.println("caught, flag " + Thread.currentThread().isInterrupted()); }
        });
        t.start();
        t.interrupt();
        t.join();
        System.out.println(t.getState());
    }
}
```

```text title="Output"
caught, flag false
TERMINATED
```

Throwing `InterruptedException` clears the flag. Restore it if you do not end the thread.

## 9. The ternary trap

```java title="P9.java"
public class P9 {
    public static void main(String[] args) {
        Integer missing = null;
        boolean use = true;
        try { Integer r = use ? missing : 0; System.out.println(r); }
        catch (NullPointerException e) { System.out.println("NPE from a conditional"); }
        char x = 'X';
        System.out.println(false ? 0 : x);
        int zero = 0;
        System.out.println(false ? zero : x);
    }
}
```

```text title="Output"
NPE from a conditional
X
88
```

`Integer` with `int` gives type `int`, so null is unboxed. The constant `0` fits in `char`, so the type stays `char`; the variable `zero` does not count as a constant, so the result is promoted to `int`.

## 10. Inner state

```java title="P10.java"
import java.util.*;

public class P10 {
    record Box(int[] data) {}
    public static void main(String[] args) {
        int[] a = {1};
        var one = new Box(a);
        var two = new Box(new int[] {1});
        System.out.println(one.equals(two) + " " + one.equals(new Box(a)));
        a[0] = 9;
        System.out.println(one.data()[0]);
        System.out.println(Arrays.asList(1, 2).getClass() == new ArrayList<>().getClass());
    }
}
```

```text title="Output"
false true
9
false
```

Record equality compares array components by reference. `Arrays.asList` returns a private fixed-size class that happens to be called `ArrayList` too.

## Summary

Nearly every puzzle comes down to: initialization order, static versus dynamic binding, numeric promotion before boxing, evaluation before assignment, or laziness. Name the rule, and the output follows.
