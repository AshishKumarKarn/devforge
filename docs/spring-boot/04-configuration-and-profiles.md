---
level: Senior
priority: critical
summary: Externalized configuration in Spring Boot, the order in which property sources override each other, relaxed binding of environment variables, type-safe ConfigurationProperties with records and validation, profiles and profile groups, and secrets, with a runnable property-resolution model.
objectives:
  - Predict which property value wins across files, environment variables and arguments
  - Bind configuration safely with @ConfigurationProperties and validation
  - Use profiles without creating environment-specific code paths
related: [spring-boot/03-auto-configuration.md, hld/00-foundations/19-security-building-blocks/06-secrets-and-envelope-encryption.md]
refs: [boot-external-config, twelve-factor-config]
---
# Configuration and profiles

## Externalized configuration

Boot reads properties from many sources and merges them into the `Environment`. **Later sources override earlier ones.** The documented order, lowest to highest precedence, abbreviated:

| # | Source |
|---|---|
| 1 | default properties (`SpringApplication.setDefaultProperties`) |
| 2 | `@PropertySource` on configuration classes |
| 3 | **config data**: `application.properties` / `.yml` (see below) |
| 4 | `random.*` values |
| 5 | **OS environment variables** |
| 6 | **Java system properties** (`-Dkey=value`) |
| 7 | JNDI, servlet context and config parameters |
| 8 | `SPRING_APPLICATION_JSON` |
| 9 | **command-line arguments** (`--key=value`) |
| 10 | test properties (`@SpringBootTest(properties=...)`, `@DynamicPropertySource`, `@TestPropertySource`) |
| 11 | devtools global settings |

Within config data, files **outside** the jar beat files **inside** it, and **profile-specific** files (`application-prod.yml`) beat the plain ones at the same location.

The practical rule: **package defaults in `application.yml`, override per environment with environment variables** (or a mounted config file), and keep command-line arguments for one-off overrides.

## Relaxed binding

Environment variables cannot contain dots or dashes, so Boot maps them: uppercase, dots become underscores, dashes are removed. `SPRING_DATASOURCE_URL` sets `spring.datasource.url`; `SERVER_PORT` sets `server.port`; `MYSERVICE_RETRYMAXATTEMPTS` sets `my-service.retry-max-attempts` (the dash disappears). List indexes become numbers between underscores: `MY_HOSTS_0` for `my.hosts[0]`, `MY_SERVICE_0_OTHER` for `my.service[0].other`.

A runnable model of precedence and relaxed binding:

```java title="PropertyResolution.java"
import java.util.*;

public class PropertyResolution {
    record Source(String name, Map<String, String> values) {}

    /** Environment variable name for a property, following Boot's relaxed-binding rules. */
    static String envName(String key) {
        return key.replace("-", "").replace('.', '_').replace("[", "_").replace("]", "").toUpperCase();
    }

    public static void main(String[] args) {
        Map<String, String> env = Map.of("SPRING_DATASOURCE_URL", "jdbc:postgresql://prod-db:5432/shop",
                                         "SERVER_PORT", "8081");
        Map<String, String> envAsProperties = new HashMap<>();
        for (String key : List.of("spring.datasource.url", "server.port", "app.feature.new-checkout", "app.page-size"))
            if (env.containsKey(envName(key))) envAsProperties.put(key, env.get(envName(key)));

        List<Source> sources = List.of(                     // lowest to highest precedence
            new Source("application.yml (in jar)", Map.of("server.port", "8080", "app.page-size", "20",
                    "spring.datasource.url", "jdbc:h2:mem:dev", "app.feature.new-checkout", "false")),
            new Source("application-prod.yml (in jar)", Map.of("app.page-size", "50")),
            new Source("OS environment variables", envAsProperties),
            new Source("Java system properties", Map.of("app.feature.new-checkout", "true")),
            new Source("command line", Map.of("server.port", "9090")));

        for (String key : List.of("server.port", "app.page-size", "spring.datasource.url", "app.feature.new-checkout")) {
            String value = null, from = null;
            for (Source s : sources) if (s.values().containsKey(key)) { value = s.values().get(key); from = s.name(); }
            System.out.printf("%-26s = %-36s <- %s%n", key, value, from);
        }
        System.out.println();
        for (String key : List.of("spring.datasource.url", "app.feature.new-checkout", "my-service.retry-max-attempts", "my.hosts[0]"))
            System.out.printf("env var for %-30s -> %s%n", key, envName(key));
    }
}
```

```text title="Output"
server.port                = 9090                                 <- command line
app.page-size              = 50                                   <- application-prod.yml (in jar)
spring.datasource.url      = jdbc:postgresql://prod-db:5432/shop  <- OS environment variables
app.feature.new-checkout   = true                                 <- Java system properties

env var for spring.datasource.url          -> SPRING_DATASOURCE_URL
env var for app.feature.new-checkout       -> APP_FEATURE_NEWCHECKOUT
env var for my-service.retry-max-attempts  -> MYSERVICE_RETRYMAXATTEMPTS
env var for my.hosts[0]                    -> MY_HOSTS_0
```

## Type-safe configuration properties

Avoid scattering `@Value("${...}")` across the code. Bind a group of settings to an immutable record, validated at startup:

```java
@ConfigurationProperties(prefix = "payments")
@Validated
public record PaymentProperties(
        @NotNull URI baseUrl,
        @DefaultValue("2s") Duration timeout,
        @Min(0) @Max(5) @DefaultValue("2") int maxRetries,
        Map<String, String> merchantIds) {}

@SpringBootApplication
@ConfigurationPropertiesScan
public class ShopApplication { /* ... */ }
```

```yaml
payments:
  base-url: https://payments.internal
  timeout: 1500ms
  max-retries: 3
  merchant-ids:
    eu: M-1001
    us: M-2001
```

Benefits: one place to see all settings, type conversion (`Duration`, `DataSize`, `URI`), **fail-fast** validation (a missing URL stops startup instead of failing on the first request), and IDE completion when the configuration processor is on the annotation path.

## Profiles

A **profile** names an environment or a capability: `dev`, `test`, `prod`, `kafka`. Activate with `spring.profiles.active=prod` (often via `SPRING_PROFILES_ACTIVE`).

- `application-{profile}.yml` files and `---` documents with `spring.config.activate.on-profile` load only when active.
- `@Profile("dev")` registers a bean only for that profile.
- **Profile groups** combine profiles: `spring.profiles.group.prod=postgres,kafka,json-logs`.

Keep profiles for **configuration differences**, not different code paths: a bean that exists only in `prod` is code that never runs in tests. Prefer the same beans everywhere with different property values.

## Secrets

- Never commit secrets in `application.yml`.
- Inject them as environment variables or files mounted by the platform (Kubernetes secrets, a secrets manager agent), and import mounted directories with `spring.config.import=configtree:/run/secrets/`.
- Rotate without redeploying where possible (short-lived credentials from a vault).
- Make sure Actuator's `env` and `configprops` endpoints are not exposed publicly; they sanitise values by default, but do not rely on that alone.

## Engineering scenario

A service in production used `server.port=8080` although the deployment set `SERVER_PORT=8081`, and health checks failed. The team had added `--server.port=8080` to the container's start command months earlier for local testing. Command-line arguments beat environment variables, so the variable was ignored. The fix removed the argument, and the team added a startup log line printing the effective port and active profiles.

## Common mistakes

- Not knowing that command-line arguments and system properties beat environment variables.
- `@Value` strings everywhere instead of validated `@ConfigurationProperties`.
- Profile-only beans that are never exercised in tests.
- Secrets in source control or in images.
- Relying on defaults that differ between environments without tests that start the context with production-like configuration.

## Interview questions

??? question "The same property is in application.yml, an environment variable and a command-line argument. Which wins?"
    The command-line argument, then the environment variable, then the file. Profile-specific files beat plain files, and files outside the jar beat files inside it.

??? question "Why use @ConfigurationProperties instead of @Value?"
    Grouped, type-safe, immutable binding with conversion and validation at startup, discoverable in one class, easier to test and document.

??? question "How do you manage configuration across dev, test and prod?"
    Defaults in `application.yml`, environment-specific values through environment variables or mounted config, profiles only for genuine differences, secrets from the platform or a vault, and a startup test with production-like settings.

## Exercises

1. In `PropertyResolution`, remove the command-line source. Which values change, and why?
2. Write a `@ConfigurationProperties` record for a Kafka consumer (topics, group id, concurrency, poll timeout) with validation.

## Summary

Boot merges many property sources; later ones win, with command-line arguments above system properties above environment variables above config files, and profile-specific and external files above packaged ones. Environment variables bind through relaxed naming. Use validated `@ConfigurationProperties` records, keep profiles for configuration differences, and supply secrets from the platform, never from source control.
