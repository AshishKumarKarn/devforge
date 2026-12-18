---
level: Senior
priority: critical
summary: Inversion of control and dependency injection, bean definitions, the full bean lifecycle with post-processors, scopes, constructor injection, resolving ambiguity, and circular dependencies, with a runnable mini container.
objectives:
  - Explain what the container does from bean definition to destruction
  - Choose injection style, scope and qualifiers correctly
  - Diagnose circular dependencies and scope mismatches
related: [spring-boot/02-aop-and-proxies.md, spring-boot/03-auto-configuration.md, lld/01-foundations/01-solid-principles.md]
refs: [framework-beans, framework-docs]
---
# The IoC container and beans

## Inversion of control

Without a container, objects create their own dependencies (`new JdbcOrderRepository(new HikariDataSource(...))`), so they are hard to test and to reconfigure. With **inversion of control**, objects declare what they need and the **container** creates and wires them: **dependency injection**. In Spring the container is the `ApplicationContext`; the objects it manages are **beans**.

```java
@Service
public class OrderService {
    private final OrderRepository orders;
    private final PaymentClient payments;

    public OrderService(OrderRepository orders, PaymentClient payments) {   // constructor injection
        this.orders = orders;
        this.payments = payments;
    }
}
```

## From definition to bean

The container works in two phases:

1. **Collect bean definitions**: component scanning (`@Component`, `@Service`, `@Repository`, `@Controller`), `@Bean` methods in `@Configuration` classes, and auto-configuration. A definition is metadata: class, scope, dependencies, init and destroy methods. **BeanFactoryPostProcessors** may change definitions before any bean exists (this is how `${...}` placeholders are resolved).
2. **Instantiate singletons** at startup, in dependency order.

Each bean then goes through a lifecycle:

```mermaid
flowchart TD
    I["instantiate (constructor injection)"] --> P["populate: field and setter injection"]
    P --> AW["Aware callbacks (BeanNameAware, ApplicationContextAware)"]
    AW --> B1["BeanPostProcessor: before initialisation"]
    B1 --> PC["@PostConstruct, afterPropertiesSet, init-method"]
    PC --> B2["BeanPostProcessor: after initialisation (proxies are created here)"]
    B2 --> R["ready: the bean, or its proxy, is injected elsewhere"]
    R --> D["context closes: @PreDestroy, destroy-method"]
```

The most important line is **after initialisation**: `BeanPostProcessor`s may **replace** the bean with a **proxy**. That is how `@Transactional`, `@Async`, `@Cacheable`, `@Retryable` and security annotations work (see [AOP and proxies](02-aop-and-proxies.md)).

## A runnable model

This mini container shows the essential mechanics: registered classes, constructor injection by type, singleton and prototype scopes, an init callback, and a post-processor that wraps a bean.

```java title="MiniContainer.java"
import java.lang.reflect.*;
import java.util.*;
import java.util.function.UnaryOperator;

public class MiniContainer {
    enum Scope { SINGLETON, PROTOTYPE }
    interface Init { void init(); }

    private final Map<Class<?>, Scope> definitions = new LinkedHashMap<>();
    private final Map<Class<?>, Object> singletons = new HashMap<>();
    private final List<UnaryOperator<Object>> postProcessors = new ArrayList<>();
    private final Deque<Class<?>> creating = new ArrayDeque<>();

    void register(Class<?> type, Scope scope) { definitions.put(type, scope); }
    void addPostProcessor(UnaryOperator<Object> pp) { postProcessors.add(pp); }

    @SuppressWarnings("unchecked")
    <T> T getBean(Class<T> type) {
        Class<?> impl = definitions.keySet().stream().filter(type::isAssignableFrom).findFirst()
                .orElseThrow(() -> new IllegalStateException("No bean of type " + type.getSimpleName()));
        if (definitions.get(impl) == Scope.SINGLETON && singletons.containsKey(impl)) return (T) singletons.get(impl);
        if (creating.contains(impl))
            throw new IllegalStateException("Circular dependency: " + String.join(" -> ", creating.reversed().stream().map(Class::getSimpleName).toList()) + " -> " + impl.getSimpleName());
        creating.push(impl);
        try {
            Constructor<?> ctor = impl.getDeclaredConstructors()[0];
            Object[] args = Arrays.stream(ctor.getParameterTypes()).map(this::getBean).toArray();   // inject by type
            Object bean = ctor.newInstance(args);
            System.out.println("  created " + impl.getSimpleName() + (args.length > 0 ? " with " + args.length + " dependencies" : ""));
            if (bean instanceof Init i) i.init();                                                    // init callback
            for (UnaryOperator<Object> pp : postProcessors) bean = pp.apply(bean);                   // may wrap
            if (definitions.get(impl) == Scope.SINGLETON) singletons.put(impl, bean);
            return (T) bean;
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException(e);
        } finally {
            creating.pop();
        }
    }

    // ---- application classes
    interface Repo { String find(int id); }
    public static class JdbcRepo implements Repo, Init {
        public JdbcRepo() {}
        public void init() { System.out.println("  init JdbcRepo: connection pool ready"); }
        public String find(int id) { return "order-" + id; }
    }
    public static class Clock { public Clock() {} }
    public static class OrderService {
        final Repo repo; final Clock clock;
        public OrderService(Repo repo, Clock clock) { this.repo = repo; this.clock = clock; }
    }
    public static class A { public A(B b) {} }
    public static class B { public B(A a) {} }

    public static void main(String[] args) {
        MiniContainer ctx = new MiniContainer();
        ctx.register(JdbcRepo.class, Scope.SINGLETON);
        ctx.register(Clock.class, Scope.PROTOTYPE);
        ctx.register(OrderService.class, Scope.SINGLETON);
        ctx.addPostProcessor(bean -> {
            if (bean instanceof Repo r) {                       // like a proxy for @Transactional or metrics
                System.out.println("  post-processor wraps " + bean.getClass().getSimpleName() + " in a timing proxy");
                return (Repo) id -> "[timed] " + r.find(id);
            }
            return bean;
        });

        System.out.println("getBean(OrderService):");
        OrderService s1 = ctx.getBean(OrderService.class);
        System.out.println("  service.repo.find(7) = " + s1.repo.find(7));
        System.out.println("getBean(OrderService) again:");
        OrderService s2 = ctx.getBean(OrderService.class);
        System.out.println("  same singleton: " + (s1 == s2));
        System.out.println("  prototype Clock: new instance each time: " + (ctx.getBean(Clock.class) != ctx.getBean(Clock.class)));

        ctx.register(A.class, Scope.SINGLETON);
        ctx.register(B.class, Scope.SINGLETON);
        try { ctx.getBean(A.class); } catch (IllegalStateException e) { System.out.println("getBean(A): " + e.getMessage()); }
    }
}
```

```text title="Output"
getBean(OrderService):
  created JdbcRepo
  init JdbcRepo: connection pool ready
  post-processor wraps JdbcRepo in a timing proxy
  created Clock
  created OrderService with 2 dependencies
  service.repo.find(7) = [timed] order-7
getBean(OrderService) again:
  same singleton: true
  created Clock
  created Clock
  prototype Clock: new instance each time: true
getBean(A): Circular dependency: A -> B -> A
```

Note that the service received the **wrapped** repository, not the original object: the same is true in Spring, which is why the class you see in a debugger is often `OrderRepository$$SpringCGLIB$$0`.

## Injection styles

| Style | Use |
|---|---|
| **Constructor** | the default: dependencies are explicit and `final`, the object is never half-built, tests just call `new` |
| Setter | optional dependencies with a sensible default |
| Field (`@Autowired` on a field) | avoid in production code: hides dependencies, needs reflection in tests |

With a single constructor, `@Autowired` is not needed.

## When several beans match

```java
@Configuration
class PaymentConfig {
    @Bean @Primary PaymentGateway stripe() { return new StripeGateway(); }
    @Bean PaymentGateway adyen() { return new AdyenGateway(); }
}

@Service
class RefundService {
    RefundService(@Qualifier("adyen") PaymentGateway gateway, List<PaymentGateway> all) { /* ... */ }
}
```

- `@Primary` marks the default; `@Qualifier` selects by name.
- Injecting `List<T>` or `Map<String, T>` gives **all** matching beans, ordered by `@Order`: the basis of plugin and strategy patterns.
- `ObjectProvider<T>` injects lazily and optionally (`getIfAvailable()`).

## Scopes

| Scope | One instance per |
|---|---|
| **singleton** (default) | application context; must be thread-safe (stateless services) |
| prototype | each injection or lookup; the container does not call destroy callbacks |
| request, session | HTTP request or session (web applications) |
| application, websocket | servlet context, WebSocket session |

**Scope mismatch**: injecting a request-scoped or prototype bean into a singleton gives the singleton **one** instance forever. Use a scoped proxy (`@Scope(value = "request", proxyMode = ScopedProxyMode.TARGET_CLASS)`), `ObjectProvider<T>`, or pass the value as a method argument.

## Circular dependencies

`A` needs `B` and `B` needs `A`. With constructor injection this **cannot** be built, as the model above shows. Spring Boot has **rejected circular references by default since 2.6**, even for field injection (`spring.main.allow-circular-references=false`). A cycle is a design smell: extract the shared part into a third bean, invert one dependency with an event, or merge the two classes.

## Engineering scenario

A singleton `PricingService` held a `@Autowired` field to a prototype `PriceCalculator` that cached a customer's discount. Under load, customers occasionally saw another customer's discount: the singleton had received one calculator instance at startup and all threads shared it. The fix was to make `PriceCalculator` stateless and pass the discount as a parameter; a code review rule now flags mutable fields in singleton beans.

## Common mistakes

- Mutable state in singleton beans (they are shared by all threads).
- Injecting a narrower-scoped bean into a singleton without a proxy or provider.
- Field injection, which hides dependencies and cycles.
- Calling `@Transactional` or other proxied methods from `@PostConstruct` (the proxy is not active yet).
- Enabling circular references instead of fixing the design.

## Interview questions

??? question "What happens when the Spring container starts?"
    It collects bean definitions (scanning, `@Bean` methods, auto-configuration), runs `BeanFactoryPostProcessor`s on the definitions, then creates singletons in dependency order: constructor, injection, aware callbacks, `BeanPostProcessor` before-init, init callbacks such as `@PostConstruct`, `BeanPostProcessor` after-init (which may return a proxy). On close it calls destroy callbacks.

??? question "Why prefer constructor injection?"
    Dependencies are explicit and can be `final`, the object is always fully initialised, cycles fail fast, and unit tests can construct the class without Spring.

??? question "How do you inject a request-scoped bean into a singleton?"
    With a scoped proxy, which resolves the current request's instance on each call, or with `ObjectProvider` and a lookup per use. Direct injection would freeze one instance.

??? question "What is the difference between BeanFactoryPostProcessor and BeanPostProcessor?"
    The first modifies bean **definitions** before beans are created (placeholders, conditional registration); the second processes bean **instances** around initialisation and can wrap them in proxies.

## Exercises

1. Add a destroy callback to `MiniContainer`: when the container closes, call `close()` on singletons in reverse creation order. Why reverse?
2. Change `Clock` to singleton scope. Which line of output changes?

## Summary

The container collects bean definitions, lets factory post-processors adjust them, then creates beans through a lifecycle in which bean post-processors can replace a bean with a proxy. Prefer constructor injection; use `@Primary`, `@Qualifier` and collection injection for multiple candidates. Singletons are shared and must be stateless; narrower scopes need proxies or providers. Circular dependencies are rejected by default and should be designed away.
