---
level: Senior
priority: critical
summary: How Spring adds behaviour with proxies, JDK dynamic proxies versus CGLIB, advice and pointcuts, why self-invocation bypasses @Transactional, @Async and @Cacheable, rollback rules for checked exceptions, and the order of stacked proxies, with a runnable proxy model.
objectives:
  - Explain how proxy-based AOP implements @Transactional, @Async, @Cacheable and @Retryable
  - Predict when a proxied annotation does not apply (self-invocation, private or final methods)
  - Write a simple aspect and know its limits
related: [spring-boot/01-ioc-container-and-beans.md, spring-boot/06-transactions-and-data-access.md, lld/01-foundations/03-design-patterns-essentials.md]
refs: [framework-aop-proxying, framework-tx-annotations, framework-resilience]
---
# AOP and proxies

## The idea

Cross-cutting concerns such as transactions, caching, retries, security checks and metrics would otherwise be copied into every method. **Aspect-oriented programming** describes them once: **advice** (what to do, for example "begin a transaction, call, commit") applied at **join points** (method executions) selected by a **pointcut** (which methods).

Spring AOP implements this with **proxies**: during startup a `BeanPostProcessor` replaces your bean with a proxy object that has the same type. Callers hold the proxy; the proxy runs the advice and then calls your real object.

```mermaid
sequenceDiagram
    participant C as Controller
    participant P as OrderService proxy
    participant T as Transaction manager
    participant S as OrderService (target)
    C->>P: placeOrder(cmd)
    P->>T: begin transaction
    P->>S: placeOrder(cmd)
    S->>S: this.audit(order) (no proxy involved)
    S-->>P: return
    P->>T: commit (or roll back on RuntimeException)
    P-->>C: return
```

## JDK proxies and CGLIB

| | JDK dynamic proxy | CGLIB proxy |
|---|---|---|
| How | implements the bean's **interfaces** | generates a **subclass** of the bean's class |
| Proxies | interface methods only | non-final, non-private methods |
| Injecting by class type | fails (the proxy is not the class) | works |
| Default | plain Spring, if interfaces exist | **Spring Boot's default** (`spring.aop.proxy-target-class=true`) |

Consequences of CGLIB subclassing: `final` classes and `final` methods cannot be advised, and **private** methods are never intercepted.

## The self-invocation trap

Advice runs only when a call goes **through the proxy**. A call from one method of the bean to another uses `this`, the target object, so the second method's annotations are **ignored**. The Spring documentation states it directly: self-invocation does not lead to an actual transaction even if the invoked method is marked `@Transactional`. The same applies to `@Async`, `@Cacheable` and `@Retryable`.

A runnable model with a JDK proxy, including the rollback rules:

```java title="ProxyDemo.java"
import java.lang.annotation.*;
import java.lang.reflect.*;

public class ProxyDemo {
    @Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD) @interface Transactional {}

    interface OrderService {
        @Transactional void placeOrder(String id) throws Exception;
        @Transactional void writeAudit(String id);
        void importBatch(String... ids) throws Exception;
    }

    static class OrderServiceImpl implements OrderService {
        public void placeOrder(String id) throws Exception {
            System.out.println("    placeOrder(" + id + ")");
            if (id.equals("bad-unchecked")) throw new IllegalStateException("stock missing");
            if (id.equals("bad-checked")) throw new Exception("supplier timeout");
        }
        public void writeAudit(String id) { System.out.println("    writeAudit(" + id + ")"); }
        public void importBatch(String... ids) throws Exception {
            for (String id : ids) this.placeOrder(id);          // self-invocation: no proxy, no transaction
        }
    }

    static OrderService transactionalProxy(OrderService target) {
        return (OrderService) Proxy.newProxyInstance(OrderService.class.getClassLoader(), new Class<?>[]{OrderService.class},
            (proxy, method, args) -> {
                if (!method.isAnnotationPresent(Transactional.class)) return method.invoke(target, args);
                System.out.println("  BEGIN tx for " + method.getName());
                try {
                    Object result = method.invoke(target, args);
                    System.out.println("  COMMIT");
                    return result;
                } catch (InvocationTargetException e) {
                    Throwable cause = e.getCause();
                    // Spring's default: roll back on RuntimeException and Error, commit on checked exceptions
                    boolean rollback = cause instanceof RuntimeException || cause instanceof Error;
                    System.out.println("  " + (rollback ? "ROLLBACK" : "COMMIT despite") + " " + cause.getClass().getSimpleName() + ": " + cause.getMessage());
                    throw cause;
                }
            });
    }

    public static void main(String[] args) {
        OrderService service = transactionalProxy(new OrderServiceImpl());
        for (String id : new String[]{"ok-1", "bad-unchecked", "bad-checked"}) {
            System.out.println("service.placeOrder(\"" + id + "\")");
            try { service.placeOrder(id); } catch (Exception e) { System.out.println("  caller sees " + e.getClass().getSimpleName()); }
        }
        System.out.println("service.importBatch(\"a\", \"b\")   (not annotated, calls this.placeOrder)");
        try { service.importBatch("a", "b"); } catch (Exception e) { /* none */ }
        System.out.println("  -> no BEGIN/COMMIT: the inner @Transactional calls bypassed the proxy");
    }
}
```

```text title="Output"
service.placeOrder("ok-1")
  BEGIN tx for placeOrder
    placeOrder(ok-1)
  COMMIT
service.placeOrder("bad-unchecked")
  BEGIN tx for placeOrder
    placeOrder(bad-unchecked)
  ROLLBACK IllegalStateException: stock missing
  caller sees IllegalStateException
service.placeOrder("bad-checked")
  BEGIN tx for placeOrder
    placeOrder(bad-checked)
  COMMIT despite Exception: supplier timeout
  caller sees Exception
service.importBatch("a", "b")   (not annotated, calls this.placeOrder)
    placeOrder(a)
    placeOrder(b)
  -> no BEGIN/COMMIT: the inner @Transactional calls bypassed the proxy
```

Two lessons are visible:

1. `importBatch` ran both orders **without any transaction**, although `placeOrder` is annotated.
2. A **checked** exception **committed** the transaction. That is Spring's default (it follows EJB conventions); use `@Transactional(rollbackFor = Exception.class)` if checked exceptions must roll back.

Fixes for self-invocation, best first:

- Move the annotated method to **another bean** and inject it.
- Put the transaction on the **outer** method (`importBatch`) if one transaction for the batch is intended.
- Use `TransactionTemplate` programmatically for fine-grained boundaries.
- (Rarely) inject the bean's own proxy with `@Lazy` self-injection, or use AspectJ weaving, which modifies bytecode instead of using proxies.

## Writing an aspect

```java
@Aspect
@Component
class TimingAspect {
    private final MeterRegistry registry;

    TimingAspect(MeterRegistry registry) { this.registry = registry; }

    @Around("@annotation(com.example.Timed) || within(com.example.payments..*)")
    Object time(ProceedingJoinPoint pjp) throws Throwable {
        long start = System.nanoTime();
        try {
            return pjp.proceed();
        } finally {
            registry.timer("method.time", "method", pjp.getSignature().toShortString())
                    .record(System.nanoTime() - start, TimeUnit.NANOSECONDS);
        }
    }
}
```

Advice types: `@Before`, `@AfterReturning`, `@AfterThrowing`, `@After` (finally) and `@Around` (wraps the call; must call `proceed()`). Keep aspects few and obvious: behaviour hidden in pointcuts is hard for the next engineer to find.

## Stacked proxies and order

A method can carry several proxied annotations, for example `@Retryable` and `@Transactional`. The **order** of the advisors decides whether each retry gets a **new** transaction (retry outside, transaction inside: usually what you want) or the whole retry loop runs in one transaction. Transaction advice has the lowest precedence by default; set `@Order` or the `order` attribute of the enabling annotations (`@EnableTransactionManagement`, `@EnableResilientMethods`, `@EnableAsync`) when it matters, and test it.

Spring Framework 7 includes `@Retryable` and `@ConcurrencyLimit` in the core, enabled with `@EnableResilientMethods`; by default `@Retryable` retries any exception up to 3 times with a 1-second delay.

## Engineering scenario

A nightly job called `processAll()`, which looped over accounts and called `this.settle(account)`, annotated `@Transactional(propagation = REQUIRES_NEW)` so each account would commit separately. Nothing was transactional: a failure halfway left half-written settlements, and nobody noticed for weeks because tests called `settle` directly through the proxy. The team moved `settle` into a separate `SettlementWorker` bean and added a test that calls `processAll()` and asserts rollback of the failing account only.

## Common mistakes

- Expecting annotations to work on self-calls, private methods or final methods.
- Assuming checked exceptions roll back.
- Calling proxied methods from constructors or `@PostConstruct`.
- Injecting by implementation class when JDK proxies are used.
- Broad pointcuts (`execution(* *(..))`) that slow everything and surprise everyone.

## Interview questions

??? question "Why does @Transactional not work when I call the method from the same class?"
    Spring applies it through a proxy; an internal call uses `this`, the target object, so it never passes through the proxy's transaction advice. Move the method to another bean, annotate the caller, or use `TransactionTemplate`.

??? question "JDK dynamic proxy or CGLIB: what is the difference?"
    JDK proxies implement the bean's interfaces, so only interface methods are advised and injection by class fails. CGLIB subclasses the class, so it works without interfaces but cannot advise final or private methods. Spring Boot uses CGLIB by default.

??? question "Does @Transactional roll back on a checked exception?"
    Not by default: it rolls back on `RuntimeException` and `Error`. Configure `rollbackFor` (or `noRollbackFor`) to change it.

??? question "What else is implemented with proxies?"
    `@Async`, `@Cacheable` and the cache annotations, `@Retryable`, `@ConcurrencyLimit`, method security such as `@PreAuthorize`, `@Validated` method validation, and scoped proxies.

## Exercises

1. In `ProxyDemo`, add a `rollbackFor` option to the annotation and make checked exceptions roll back.
2. Add a second proxy layer that retries up to 2 times, and print the order of BEGIN and retry attempts with the retry proxy outside and then inside.

## Summary

Spring AOP wraps beans in proxies, JDK (interface) or CGLIB (subclass, Boot's default), that run advice before and after calls. Only calls through the proxy are advised: self-invocation, private and final methods bypass `@Transactional`, `@Async`, `@Cacheable` and `@Retryable`. By default transactions roll back on unchecked exceptions only. Order stacked proxies deliberately, and keep aspects few and visible.
