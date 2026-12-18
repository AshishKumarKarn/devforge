---
level: Senior
summary: The patterns inside Spring and the JDK, dependency injection and the container as factory and singleton registry, JDK and CGLIB proxies observed with Spring Framework 7.1.1 including the self-invocation trap, template callbacks, and a table of where GoF patterns appear in the JDK.
objectives:
  - Recognise the patterns Spring and the JDK are built from
  - Predict when Spring uses JDK or CGLIB proxies and when advice is skipped
  - Use framework patterns instead of re-implementing them
related: [spring-boot/01-ioc-container-and-beans.md, spring-boot/02-aop-and-proxies.md, design-patterns/03-structural-patterns.md]
refs: [framework-aop-proxying, framework-beans, java-proxy]
---
# Patterns in Spring and the JDK

## Observed in Spring Framework 7.1.1

```java
import org.aopalliance.intercept.MethodInterceptor;
import org.springframework.aop.framework.ProxyFactory;
import org.springframework.aop.support.AopUtils;
import org.springframework.context.annotation.*;

public class SpringPatterns {
    public interface Greeter { String greet(String n); }
    public static class PlainGreeter implements Greeter { public String greet(String n) { return "hi " + n; } }
    public static class Billing {
        public String charge() { return "charged, then " + audit(); }   // self-invocation: does not go through the proxy
        public String audit() { return "audited"; }
    }

    @Configuration static class Config {
        @Bean Billing billing() { return new Billing(); }
        @Bean @Scope("prototype") StringBuilder buffer() { return new StringBuilder(); }
    }

    public static void main(String[] args) {
        MethodInterceptor tracing = inv -> "[" + inv.getMethod().getName() + "] " + inv.proceed();

        ProxyFactory pf = new ProxyFactory(new PlainGreeter()); pf.addInterface(Greeter.class); pf.addAdvice(tracing);
        Greeter g = (Greeter) pf.getProxy();
        System.out.println("interface target: " + g.greet("ana") + " | JDK proxy " + AopUtils.isJdkDynamicProxy(g) + ", CGLIB " + AopUtils.isCglibProxy(g));

        ProxyFactory pf2 = new ProxyFactory(new Billing()); pf2.setProxyTargetClass(true); pf2.addAdvice(tracing);
        Billing b = (Billing) pf2.getProxy();
        System.out.println("class target:     " + b.charge() + " | CGLIB " + AopUtils.isCglibProxy(b));
        System.out.println("  note: audit() was called from inside charge(), so it was not traced");

        try (var ctx = new AnnotationConfigApplicationContext(Config.class)) {
            System.out.println("singleton scope: same instance " + (ctx.getBean(Billing.class) == ctx.getBean(Billing.class)));
            System.out.println("prototype scope: same instance " + (ctx.getBean(StringBuilder.class) == ctx.getBean(StringBuilder.class)));
            System.out.println("@Configuration class proxied by CGLIB: " + ctx.getBean(Config.class).getClass().getName().contains("$$SpringCGLIB$$"));
        }
    }
}
```

```text title="Observed: Spring Framework 7.1.1, JDK 26"
interface target: [greet] hi ana | JDK proxy true, CGLIB false
class target:     [charge] charged, then audited | CGLIB true
  note: audit() was called from inside charge(), so it was not traced
singleton scope: same instance true
prototype scope: same instance false
@Configuration class proxied by CGLIB: true
```

- **Proxy**: Spring AOP wraps beans in a JDK dynamic proxy when advising through an interface and a CGLIB subclass when proxying the class (Spring Boot defaults to class proxies). That proxy is how `@Transactional`, `@Cacheable`, `@Async` and method security work.
- **Self-invocation bypasses the proxy**: `charge()` calling `audit()` uses `this`, not the proxy, so the advice on `audit()` did not run. The classic bug: a `@Transactional` method called from another method of the same class runs without a transaction ([AOP and proxies](../spring-boot/02-aop-and-proxies.md)).
- **Singleton and prototype** are bean scopes: the container is the factory and the singleton registry, so you never write either pattern by hand.
- `@Configuration` classes are CGLIB-enhanced so that calling one `@Bean` method from another returns the container's singleton instead of a new object.

```mermaid
sequenceDiagram
    %% narration: A caller invokes charge on the proxy, which runs the advice, then calls the real Billing object. Inside,
    %% narration: charge calls audit directly on this, the real object, so audit's advice does not run.
    participant C as caller
    participant P as CGLIB proxy of Billing
    participant B as real Billing
    C->>P: charge()
    P->>P: advice, for example begin transaction or trace
    P->>B: charge()
    B->>B: this.audit(), plain method call, no proxy
    B-->>P: result
    P->>P: advice after, commit or log
    P-->>C: result
```

## Where the GoF patterns live

| Pattern | Spring | JDK |
|---|---|---|
| Factory / abstract factory | `BeanFactory`, `FactoryBean`, `@Bean` methods | `Calendar.getInstance`, `DocumentBuilderFactory`, `HttpClient.newBuilder` |
| Builder | `UriComponentsBuilder`, `WebClient.builder`, `RestClient.builder` | `StringBuilder`, `HttpRequest.newBuilder`, `Stream.Builder` |
| Singleton | Default bean scope | `Runtime.getRuntime()` |
| Proxy | AOP proxies, `@Lazy` injection points, Spring Data repositories | `java.lang.reflect.Proxy` |
| Decorator | `BeanPostProcessor` wrapping beans, `ContentCachingRequestWrapper` | `BufferedInputStream`, `Collections.unmodifiableList`, `synchronizedMap` |
| Adapter | `HandlerAdapter` in Spring MVC, `MessageListenerAdapter` | `InputStreamReader` (bytes to chars), `Arrays.asList` |
| Template method / callback | `JdbcTemplate`, `RestTemplate`, `TransactionTemplate` | `AbstractList`, `HttpServlet.doGet` |
| Chain of responsibility | `SecurityFilterChain`, `HandlerInterceptor` chains | Servlet `FilterChain`, `java.util.logging` handlers |
| Observer | `ApplicationEvent` and `@EventListener` | `Flow.Subscriber`, `PropertyChangeListener` |
| Strategy | `PasswordEncoder`, `ConversionService`, `ResourceLoader` | `Comparator`, `ThreadPoolExecutor`'s `RejectedExecutionHandler` |
| Iterator | `RowMapper` streams | `Iterator`, `Spliterator` |

Knowing these lets you extend frameworks at the designed seams (a `BeanPostProcessor`, a `Filter`, a custom `PasswordEncoder`) instead of fighting them.

## Interview angle

??? question "Why doesn't @Transactional work when called from the same class?"
    Spring implements it with a proxy around the bean. A call from another bean goes through the proxy, which starts the transaction. A call from inside the bean goes to `this`, the real object, bypassing the proxy and its advice. Move the method to another bean, inject the proxy, or use TransactionTemplate.

??? question "Name design patterns used by Spring."
    Factory and singleton registry (the container), proxy (AOP, transactions, repositories), template method and callbacks (JdbcTemplate, TransactionTemplate), chain of responsibility (filter chains, interceptors), observer (application events), strategy (PasswordEncoder, ConversionService), adapter (HandlerAdapter) and decorator (bean post-processors wrapping beans).
