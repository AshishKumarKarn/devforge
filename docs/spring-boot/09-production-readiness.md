---
level: Senior
priority: critical
summary: Running Spring Boot in production, Actuator endpoints and their exposure, health groups and Kubernetes probes, metrics and tracing with Micrometer, structured logs, graceful shutdown, resilience annotations, packaging with layered jars, buildpacks, AOT cache and native images.
objectives:
  - Expose health, metrics and traces safely with Actuator and Micrometer
  - Configure probes and graceful shutdown for zero-downtime deployments
  - Choose a packaging and startup strategy (JVM, AOT cache, native image)
related: [hld/12-observability/index.md, spring-boot/07-virtual-threads-and-webflux.md, hld/00-foundations/20-operating-at-scale/index.md]
refs: [boot-actuator-endpoints, boot-graceful-shutdown, boot-efficient-packaging, framework-resilience, micrometer]
---
# Production readiness

## Actuator

`spring-boot-starter-actuator` adds operational endpoints under `/actuator`: `health`, `info`, `metrics`, `prometheus`, `loggers` (change log levels at run time), `env`, `configprops`, `beans`, `conditions`, `threaddump`, `heapdump`, and more.

By default **only `health` is exposed** over HTTP and JMX. Expose deliberately:

```properties
management.endpoints.web.exposure.include=health,info,prometheus
management.server.port=8081
management.endpoint.health.show-details=when-authorized
```

Serve Actuator on a separate management port that is not reachable from the internet, and secure anything beyond health. `env`, `heapdump` and `threaddump` can leak secrets and data.

## Health, liveness and readiness

Health aggregates indicators (database, disk space, message broker, your own `HealthIndicator`s). For Kubernetes, Boot exposes two groups:

| Probe | Endpoint | Question | Should include |
|---|---|---|---|
| **Liveness** | `/actuator/health/liveness` | is the process broken beyond repair? restart it | only the application's internal state |
| **Readiness** | `/actuator/health/readiness` | can it take traffic now? | startup completion, and dependencies it cannot work without |

Do **not** put shared dependencies (the database) in **liveness**: a database outage would make Kubernetes restart every pod, turning a dependency problem into a full outage.

## Metrics and tracing with Micrometer

Boot instruments HTTP server and client requests, JVM memory and GC, thread pools, connection pools, caches and more through **Micrometer**, and exports to Prometheus, OTLP and others. Add business metrics with the same API:

```java
@Component
class CheckoutMetrics {
    private final Counter placed;
    private final Timer paymentTime;

    CheckoutMetrics(MeterRegistry registry) {
        this.placed = Counter.builder("orders.placed").tag("channel", "web").register(registry);
        this.paymentTime = Timer.builder("payment.authorise").publishPercentileHistogram().register(registry);
    }

    void recordPlaced() { placed.increment(); }
    <T> T timePayment(Supplier<T> call) { return paymentTime.record(call); }
}
```

The **Observation API** gives metrics and **traces** from one instrumentation point; Micrometer Tracing propagates trace context across HTTP calls and messaging and exports spans (for example through OpenTelemetry). Put the trace id in every log line so logs, metrics and traces connect. Keep tag cardinality low: never tag with user ids or order ids.

## Logging

- Log in **structured JSON** in production (Boot supports structured logging formats such as ECS and Logstash via `logging.structured.format.console`).
- Include trace and span ids; Boot adds them to the logging context when tracing is on.
- Change levels at run time through the `loggers` endpoint instead of redeploying.

## Graceful shutdown

Graceful shutdown is **enabled by default** for Tomcat, Jetty and Reactor Netty: on shutdown the server stops accepting new requests and waits for active ones, up to `spring.lifecycle.timeout-per-shutdown-phase` (30 seconds by default). In Kubernetes, also:

- set readiness to refusing traffic first (Boot does this when the context starts closing), and allow a short delay for the load balancer to notice (a `preStop` sleep of a few seconds);
- keep `terminationGracePeriodSeconds` longer than the shutdown timeout;
- make consumers stop polling and commit offsets on shutdown.

## Resilience built into the framework

Spring Framework 7 includes method-level resilience:

```java
@Configuration
@EnableResilientMethods
class ResilienceConfig {}

@Service
class NotificationService {
    @Retryable(maxRetries = 3, includes = SmsGatewayException.class)
    public void sendSms(String phone, String text) { /* ... */ }

    @ConcurrencyLimit(10)                 // at most 10 concurrent calls, important with virtual threads
    public Report heavyReport(ReportQuery q) { /* ... */ return null; }
}
```

By default `@Retryable` retries any exception up to 3 times with a 1-second delay; restrict it to transient exceptions and idempotent operations. For circuit breakers, rate limiters and bulkheads with metrics, Resilience4j remains the usual choice. These annotations are proxy-based (see [AOP and proxies](02-aop-and-proxies.md)).

## Packaging and startup

| Option | How | Startup and memory | Trade-offs |
|---|---|---|---|
| **Executable jar** | `java -jar app.jar` | JVM warm-up, seconds | simplest |
| **Extracted jar + AOT cache / CDS** | `java -Djarmode=tools -jar app.jar extract`, then train and run with the JVM's AOT cache | noticeably faster startup | extra build step; the extracted layout is the efficient one |
| **Container image with buildpacks** | `mvn spring-boot:build-image` or `gradle bootBuildImage` | as the JVM | no Dockerfile; layered, cache-friendly images |
| **GraalVM native image** | Boot's AOT processing + native compilation | milliseconds, low memory | slow builds, closed-world limits on reflection and dynamic proxies, lower peak throughput for some workloads |

Native images suit scale-to-zero functions and CLIs; long-running high-throughput services usually stay on the JVM, with the AOT cache improving startup.

## A production checklist

- [ ] Actuator on a management port; only needed endpoints exposed; secured.
- [ ] Liveness without shared dependencies; readiness with essential ones.
- [ ] Metrics exported; dashboards for latency, errors, saturation (pools, threads); SLO alerts.
- [ ] Tracing on with sensible sampling; trace ids in JSON logs.
- [ ] Timeouts on every outgoing call; retries only for idempotent operations; concurrency limits.
- [ ] Graceful shutdown tested with a rolling deployment under load.
- [ ] `spring.jpa.open-in-view=false`; connection pool sized and monitored.
- [ ] Secrets from the platform; no sensitive data in logs.

## Engineering scenario

During every rolling deployment, a service returned a burst of 502 errors. The pods received SIGTERM and closed connections while the load balancer still routed to them for several seconds. Graceful shutdown waited for active requests, but new ones kept arriving. Adding a 10-second `preStop` sleep so the load balancer removed the pod before shutdown started, and setting the termination grace period to 45 seconds, removed the errors.

## Common mistakes

- Exposing all Actuator endpoints publicly.
- Database checks in the liveness probe.
- High-cardinality metric tags.
- Retrying non-idempotent operations.
- Choosing native images for a long-running service without measuring throughput.

## Interview questions

??? question "What is the difference between liveness and readiness probes, and what goes in each?"
    Liveness asks whether to restart the process and should reflect only internal state; readiness asks whether to send traffic and can include essential dependencies and startup. Putting the database in liveness causes restart storms during a database outage.

??? question "How do you make a Spring Boot service shut down without dropping requests?"
    Graceful shutdown (on by default) with a timeout, readiness reporting not-ready, a pre-stop delay so the load balancer stops routing first, a termination grace period longer than the timeout, and consumers that stop and commit cleanly.

??? question "When would you build a native image?"
    When startup time and memory dominate: scale-to-zero, serverless, CLIs, many small instances. Not by default for long-running high-throughput services, where JVM JIT and an AOT cache are usually better.

## Exercises

1. Write the Actuator and probe configuration for a service on Kubernetes, with a separate management port.
2. List five metrics you would alert on for a checkout service, with thresholds.

## Summary

Expose Actuator deliberately on a management port; design liveness for internal state and readiness for traffic. Use Micrometer for metrics and traces, structured logs with trace ids, and low-cardinality tags. Graceful shutdown is on by default; pair it with a pre-stop delay. Use Framework 7's `@Retryable` and `@ConcurrencyLimit` for simple resilience, and choose between plain jars, the AOT cache, buildpack images and native images by startup and throughput needs.
