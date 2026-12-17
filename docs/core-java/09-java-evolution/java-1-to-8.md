---
level: Intermediate
objectives:
  - Explain the problem each feature of Java 5, 7 and 8 solved
  - Show before and after code for the key changes
prereqs: [core-java/09-java-evolution/index.md]
related: [core-java/06-generics/index.md, core-java/08-functional-programming/index.md, core-java/13-java-memory-model/index.md]
refs: [jdk7, jdk8, jep122, jep126, jep180, jsr133faq]
---
# Java 1.0 to Java 8

## 1.0 to 1.4: finding its place

- **1.0 (1996)**: the language, threads and monitors, AWT, applets.
- **1.1 (1997)**: inner classes, reflection, JDBC, RMI, serialization.
- **1.2 (1998)**: Collections, `strictfp`, Swing, `ThreadLocal`, and reference objects (`SoftReference` and friends).
- **1.3 (2000)**: HotSpot as the default JVM, dynamic proxies. Spring AOP still relies on them.
- **1.4 (2002)**: NIO with channels and selectors, `assert`, regular expressions, logging, chained exceptions. Selectors allowed one thread to serve thousands of connections, the basis of Netty.

## Java 5 (2004): the modern language begins

| Feature | Problem | Before |
|---|---|---|
| Generics | casts and late failures | `(String) list.get(0)` |
| Annotations | XML far away from the code it described | XDoclet, XML |
| Enums | `int` constants without type safety | `public static final int RED = 0` |
| For-each, varargs, autoboxing | ceremony | iterators, arrays, `new Integer(1)` |
| `java.util.concurrent` | hand-written `wait` and `notify` | home-made thread pools |
| **JSR-133 memory model** | `volatile` and `final` had weak, partly broken semantics | double-checked locking could not be made correct |

The memory model is the least visible and most important item: it turned concurrent Java from folklore into something that can be proved. See [chapter 13](../13-java-memory-model/index.md).

## Java 6 (2006)

No language changes. Compiler API, scripting, JDBC 4 driver auto-loading, and much better lock and JIT performance.

## Java 7 (2011)

Try-with-resources, multi-catch, the diamond `<>`, strings in `switch`, binary literals and underscores, **NIO.2** (`Path`, `Files`, `WatchService`), **fork/join** with work stealing, and **`invokedynamic`**.

```java title="Java7.java"
import java.io.*;
import java.nio.file.*;

public class Java7 {
    static String before(File f) throws IOException {
        BufferedReader r = null;
        try {
            r = new BufferedReader(new FileReader(f));
            return r.readLine();
        } finally {
            if (r != null) r.close();      // if this throws, the original exception is lost
        }
    }
    static String after(Path p) throws IOException {
        try (BufferedReader r = Files.newBufferedReader(p)) {
            return r.readLine();
        }
    }
    public static void main(String[] args) throws IOException {
        Path p = Files.createTempFile("demo", ".txt");
        Files.writeString(p, "first line\n");
        System.out.println(before(p.toFile()).equals(after(p)));
        Files.delete(p);
    }
}
```

```text title="Output"
true
```

## Java 8 (2014): the functional shift

**Language**: lambdas, method references, default and static interface methods, repeatable and type annotations.

**Library**: streams, `Optional`, `java.time`, `CompletableFuture`, `LongAdder`, `StampedLock`, `Map.merge` and `computeIfAbsent`.

**JVM**: PermGen replaced by Metaspace in native memory (JEP 122). `HashMap` buckets treeify (JEP 180).

```java title="Java8.java"
import java.util.*;
import java.util.stream.*;

public class Java8 {
    public static void main(String[] args) {
        List<String> words = Arrays.asList("beta", "alpha", "gamma", "pi");

        List<String> before = new ArrayList<>();
        for (String w : words) if (w.length() > 2) before.add(w.toUpperCase());
        Collections.sort(before, new Comparator<String>() {
            @Override public int compare(String a, String b) { return a.compareTo(b); }
        });

        List<String> after = words.stream().filter(w -> w.length() > 2)
            .map(String::toUpperCase).sorted().collect(Collectors.toList());
        System.out.println(after + " " + before.equals(after));
    }
}
```

```text title="Output"
[ALPHA, BETA, GAMMA] true
```

### Why Java 8 stayed so long

It was the last release before modules, and it was good enough. Many frameworks kept a Java 8 baseline until Spring Framework 6 and Spring Boot 3 required 17 in 2022. That requirement did more to move the industry than any language feature.

## Interview questions

??? question "What was wrong with PermGen, and did Metaspace fix leaks?"
    PermGen had a fixed maximum inside JVM-managed memory. Applications that generated many classes or redeployed often hit `OutOfMemoryError: PermGen space`. Metaspace uses native memory and by default grows as needed. Class-loader leaks still exist; they now consume native memory until the host or container limit kills the process. Set `-XX:MaxMetaspaceSize` so that failure is diagnosable.

??? question "Which Java 5 feature is compile-time only?"
    Generics (erased), autoboxing, for-each, varargs and static import are compiler features. Enums are real classes with compiler support. Annotations may be retained until run time.

??? question "Why were default methods necessary for lambdas to be useful?"
    Streams had to hang off existing collections, and adding an abstract `stream()` to `Collection` would have broken every implementation outside the JDK.

## Exercises

1. Rewrite the `before` method above so that it keeps both exceptions without try-with-resources.
2. List five Java 8 idioms in your code that later releases replaced.

## Summary

Java 5 made it type-safe and concurrent, 7 cleaned up resources and added `invokedynamic`, and 8 used both to bring functional programming to the mainstream.
