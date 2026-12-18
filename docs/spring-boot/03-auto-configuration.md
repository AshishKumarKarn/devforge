---
level: Senior
priority: critical
summary: How Spring Boot auto-configuration works, starters, the AutoConfiguration.imports file, conditions such as OnClass, OnMissingBean and OnProperty, why your beans win, the conditions report, excluding and writing your own auto-configuration, with a runnable model.
objectives:
  - Explain how Boot decides which beans to create from the classpath, properties and existing beans
  - Debug auto-configuration with the conditions report
  - Override, exclude or write auto-configuration correctly
related: [spring-boot/01-ioc-container-and-beans.md, spring-boot/04-configuration-and-profiles.md]
refs: [boot-autoconfig, boot-dev-autoconfig, boot-build-systems]
---
# Auto-configuration

## What @SpringBootApplication does

```java
@SpringBootApplication           // = @SpringBootConfiguration + @EnableAutoConfiguration + @ComponentScan
public class ShopApplication {
    public static void main(String[] args) {
        SpringApplication.run(ShopApplication.class, args);
    }
}
```

- `@ComponentScan` finds your beans in this package and below.
- `@EnableAutoConfiguration` loads **auto-configuration classes** that create infrastructure beans (a `DataSource`, a JSON mapper, a web server, a transaction manager) based on what is on the classpath, what properties are set, and what beans **you** already defined.

## Starters

A **starter** is a dependency that brings a coherent set of libraries plus their auto-configuration, for example `spring-boot-starter-webmvc` (Spring MVC, embedded Tomcat, Jackson) or `spring-boot-starter-data-jpa`. In Boot 4 the codebase is split into smaller modules, and some starters were renamed accordingly: the long-standing `spring-boot-starter-web` is now deprecated in favour of `spring-boot-starter-webmvc`. Versions come from Boot's dependency management (the parent POM or BOM), so you rarely write version numbers.

## How candidates are found and filtered

Each auto-configuration jar lists its classes in `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`. Each class is annotated `@AutoConfiguration` and guarded by **conditions**:

| Condition | Applies the configuration when |
|---|---|
| `@ConditionalOnClass` | a class is on the classpath (the library is present) |
| `@ConditionalOnMissingClass` | a class is absent |
| `@ConditionalOnBean` / `@ConditionalOnMissingBean` | a bean of a type exists / does **not** exist yet |
| `@ConditionalOnProperty` | a property has a value (`havingValue`, `matchIfMissing`) |
| `@ConditionalOnWebApplication` | it is a servlet or reactive web application |
| `@ConditionalOnResource`, `@ConditionalOnExpression`, `@ConditionalOnThreading` | resource exists, expression is true, virtual threads on or off |

**Why your beans win:** your configuration is processed **before** auto-configuration, and auto-configured beans are almost always `@ConditionalOnMissingBean`. Define your own `DataSource` or `JsonMapper` and Boot's backs off.

```java
@AutoConfiguration(after = DataSourceAutoConfiguration.class)
@ConditionalOnClass(AuditClient.class)
@ConditionalOnProperty(prefix = "audit", name = "enabled", havingValue = "true", matchIfMissing = true)
@EnableConfigurationProperties(AuditProperties.class)
public class AuditAutoConfiguration {

    @Bean
    @ConditionalOnMissingBean
    AuditClient auditClient(AuditProperties props) {
        return new AuditClient(props.url(), props.timeout());
    }
}
```

## A runnable model of the conditions report

Starting an application with `--debug` (or `debug=true`) logs a **conditions report**: every auto-configuration with whether it matched and why. This model evaluates conditions the same way, using real class lookups:

```java title="AutoConfigDemo.java"
import java.util.*;
import java.util.function.Predicate;

public class AutoConfigDemo {
    record Context(Set<String> userBeans, Map<String, String> properties) {}
    record Condition(String description, Predicate<Context> test) {}
    record AutoConfig(String name, String createsBean, List<Condition> conditions) {}

    static boolean onClasspath(String className) {
        try { Class.forName(className, false, AutoConfigDemo.class.getClassLoader()); return true; }
        catch (ClassNotFoundException e) { return false; }
    }
    static Condition onClass(String cls) { return new Condition("@ConditionalOnClass " + cls, c -> onClasspath(cls)); }
    static Condition onMissingBean(String bean) { return new Condition("@ConditionalOnMissingBean " + bean, c -> !c.userBeans().contains(bean)); }
    static Condition onProperty(String key, String value, boolean matchIfMissing) {
        return new Condition("@ConditionalOnProperty " + key + "=" + value,
            c -> c.properties().containsKey(key) ? c.properties().get(key).equals(value) : matchIfMissing);
    }

    public static void main(String[] args) {
        List<AutoConfig> candidates = List.of(
            new AutoConfig("HttpClientAutoConfiguration", "httpClient",
                List.of(onClass("java.net.http.HttpClient"), onMissingBean("httpClient"))),
            new AutoConfig("DataSourceAutoConfiguration", "dataSource",
                List.of(onClass("com.zaxxer.hikari.HikariDataSource"), onMissingBean("dataSource"))),
            new AutoConfig("JsonMapperAutoConfiguration", "jsonMapper",
                List.of(onClass("java.util.logging.Logger"), onMissingBean("jsonMapper"))),
            new AutoConfig("AuditAutoConfiguration", "auditClient",
                List.of(onClass("java.sql.Connection"), onProperty("audit.enabled", "true", true), onMissingBean("auditClient"))),
            new AutoConfig("MetricsExportAutoConfiguration", "prometheusRegistry",
                List.of(onClass("java.lang.management.ManagementFactory"), onProperty("metrics.export.enabled", "true", false))));

        Context ctx = new Context(Set.of("jsonMapper"), Map.of("audit.enabled", "true"));   // user defined their own jsonMapper

        List<String> created = new ArrayList<>(ctx.userBeans());
        StringBuilder positive = new StringBuilder(), negative = new StringBuilder();
        for (AutoConfig ac : candidates) {
            Optional<Condition> failed = ac.conditions().stream().filter(c -> !c.test().test(ctx)).findFirst();
            if (failed.isEmpty()) {
                created.add(ac.createsBean());
                positive.append("   ").append(ac.name()).append(" matched: creates ").append(ac.createsBean()).append('\n');
            } else {
                negative.append("   ").append(ac.name()).append(" did not match: ").append(failed.get().description()).append('\n');
            }
        }
        System.out.println("Positive matches:\n" + positive + "Negative matches:\n" + negative + "Beans: " + created);
    }
}
```

```text title="Output"
Positive matches:
   HttpClientAutoConfiguration matched: creates httpClient
   AuditAutoConfiguration matched: creates auditClient
Negative matches:
   DataSourceAutoConfiguration did not match: @ConditionalOnClass com.zaxxer.hikari.HikariDataSource
   JsonMapperAutoConfiguration did not match: @ConditionalOnMissingBean jsonMapper
   MetricsExportAutoConfiguration did not match: @ConditionalOnProperty metrics.export.enabled=true
Beans: [jsonMapper, httpClient, auditClient]
```

Reading a real report is the fastest way to answer "why is (or isn't) this bean here?". In a running application the Actuator `conditions` endpoint shows the same data.

## Controlling auto-configuration

| Need | How |
|---|---|
| replace a bean | define your own bean of that type; the auto-configured one backs off |
| tune a bean | set its properties (`spring.datasource.hikari.maximum-pool-size=20`) or a customizer bean (`RestClientCustomizer`, `JsonMapperBuilderCustomizer`) |
| switch one off | `@SpringBootApplication(exclude = DataSourceAutoConfiguration.class)` or `spring.autoconfigure.exclude` |
| see what happened | `--debug` conditions report, Actuator `conditions` and `beans` endpoints |

Prefer **customizers and properties** to replacing beans: replacing a bean also drops the sensible defaults Boot applied to it.

## Writing your own

For a shared library used by many services (an internal audit or tracing client):

1. Put the configuration in a separate `...-autoconfigure` module with `@AutoConfiguration`, conditions, and `@ConditionalOnMissingBean` on every bean so applications can override it.
2. List it in `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`.
3. Bind settings with `@ConfigurationProperties` under your own prefix.
4. Offer a starter module that depends on the library and the auto-configure module.
5. Test it with `ApplicationContextRunner`, covering each condition.

Never put auto-configuration classes in a package that component scanning picks up, or they will be loaded as ordinary configuration, without their ordering and conditions.

## Engineering scenario

After adding a reporting library, a service started connecting to an in-memory H2 database in production instead of PostgreSQL. The library had pulled in H2 transitively, and the service's own `DataSource` bean was defined only under a `prod` profile that the new deployment did not activate. The conditions report showed `DataSourceAutoConfiguration` matched with an embedded database. The fix: exclude H2 from the dependency, configure the data source through `spring.datasource.*` properties instead of a profile-specific bean, and fail startup when the URL is missing.

## Common mistakes

- Defining beans that silently disable Boot's defaults when a property or customizer would do.
- Guessing instead of reading the conditions report.
- Auto-configuration classes picked up by component scanning.
- Missing `@ConditionalOnMissingBean` in a shared library, so applications cannot override it.
- Transitive dependencies that trigger unexpected auto-configuration.

## Interview questions

??? question "How does Spring Boot auto-configuration work?"
    `@EnableAutoConfiguration` loads candidate classes listed in `AutoConfiguration.imports` files on the classpath. Each is a configuration class guarded by conditions such as `@ConditionalOnClass`, `@ConditionalOnProperty` and `@ConditionalOnMissingBean`. User configuration is processed first, so auto-configured beans back off when you define your own.

??? question "How do you find out why a bean was or was not created?"
    Run with `--debug` to print the conditions report, or use the Actuator `conditions` and `beans` endpoints.

??? question "How would you build a starter for an internal library?"
    An auto-configure module with `@AutoConfiguration`, conditions and `@ConditionalOnMissingBean` beans, `@ConfigurationProperties` for settings, registration in `AutoConfiguration.imports`, a starter module that aggregates dependencies, and tests with `ApplicationContextRunner`.

## Exercises

1. In `AutoConfigDemo`, remove `jsonMapper` from the user beans. What changes in the report?
2. Add an auto-configuration for a cache that requires both a class and the absence of a `cacheManager` bean, and test both outcomes.

## Summary

Starters bring libraries and their auto-configuration. Boot loads candidate auto-configurations from `AutoConfiguration.imports` and applies those whose conditions match the classpath, properties and existing beans; your own beans come first, so `@ConditionalOnMissingBean` lets them win. Tune with properties and customizers, exclude when needed, and debug with the conditions report. Shared libraries should ship as auto-configuration plus a starter, with overridable beans.
