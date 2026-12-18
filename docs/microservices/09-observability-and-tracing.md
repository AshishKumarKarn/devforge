---
level: Senior
priority: critical
summary: Observing a system of services, the W3C traceparent header and a runnable program that propagates it and draws the span tree, Spring Boot 4.2's tracing defaults read from its jars including 10 percent sampling, correlated logs, RED metrics and SLOs per service, and debugging a slow request across services.
objectives:
  - Explain how a trace is stitched together across services
  - Configure tracing, sampling and log correlation in Spring Boot
  - Choose the metrics and alerts each service needs
related: [hld/12-observability/index.md, hld/12-observability/slo-incidents.md, spring-boot/09-production-readiness.md]
refs: [tracectx, otel, boot-tracing, boot-observability, micrometer, sre-slo, dapper]
---
# Observability and tracing

## One request, many processes

In a monolith a stack trace shows the whole story. Across services, one user request is spread over many processes, logs and clocks. Three signals, joined by one id:

| Signal | Answers | Example |
|---|---|---|
| **traces** | where did this request spend its time, and where did it fail? | checkout took 182 ms, 136 of them in payments |
| **metrics** | is the service healthy right now, and is it getting worse? | payments p99 latency, error rate |
| **logs** | what exactly happened in this step? | "card declined, code 51", with `traceId` |

## How a trace is stitched together

Each service creates a **span** (an operation with a start and end) and passes the trace context to the next service in the W3C `traceparent` header: `version-traceid-parentid-flags`. The trace id stays the same for the whole request; the parent id is the caller's span; the flags carry the sampling decision.

```java title="TraceContext.java"
import java.util.*;

public class TraceContext {
    record Span(String traceId, String spanId, String parentId, String service, int start, int end) {}

    static final Random ids = new Random(42);
    static final List<Span> collector = new ArrayList<>();

    static String hex(int bytes) {
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < bytes; i++) s.append(String.format("%02x", ids.nextInt(256)));
        return s.toString();
    }

    // W3C Trace Context: traceparent = version-traceid-parentid-flags
    static String[] parse(String traceparent) {
        String[] f = traceparent.split("-");
        if (f.length != 4 || f[1].length() != 32 || f[2].length() != 16) throw new IllegalArgumentException(traceparent);
        return f;
    }

    // A service receives a header, starts its own span as a child, and records it.
    static String handle(String incoming, String service, int start, int end) {
        String[] f = parse(incoming);
        String spanId = hex(8);
        collector.add(new Span(f[1], spanId, f[2], service, start, end));
        String outgoing = "00-" + f[1] + "-" + spanId + "-" + f[3];
        System.out.printf("%-10s received %s%n", service, incoming);
        return outgoing;
    }

    public static void main(String[] args) {
        String traceId = hex(16), root = hex(8);
        collector.add(new Span(traceId, root, null, "gateway", 0, 182));
        String toOrders = "00-" + traceId + "-" + root + "-01";            // 01 = sampled
        String fromOrders = handle(toOrders, "orders", 3, 180);
        handle(fromOrders, "inventory", 10, 32);
        handle(fromOrders, "payments", 35, 171);
        System.out.println();
        print(root, 0);
    }

    static void print(String spanId, int depth) {
        for (Span s : collector) {
            if (!s.spanId().equals(spanId)) continue;
            String bar = " ".repeat(s.start() / 6) + "#".repeat(Math.max(1, (s.end() - s.start()) / 6));
            System.out.printf("%-14s %4d ms  |%-31s|%n", "  ".repeat(depth) + s.service(), s.end() - s.start(), bar);
            collector.stream().filter(c -> spanId.equals(c.parentId())).forEach(c -> print(c.spanId(), depth + 1));
        }
    }
}
```

```text title="Output"
orders     received 00-ba0dae0c4ff146b5aa17e7735e6146b0-76c3c8ffeb266f70-01
inventory  received 00-ba0dae0c4ff146b5aa17e7735e6146b0-bfee62cc2d269856-01
payments   received 00-ba0dae0c4ff146b5aa17e7735e6146b0-bfee62cc2d269856-01

gateway         182 ms  |############################## |
  orders        177 ms  |#############################  |
    inventory    22 ms  | ###                           |
    payments    136 ms  |     ######################    |
```

Every hop received the **same trace id** and the **caller's span id** as parent, so a tracing backend can rebuild the tree. The tree shows at a glance that payments, not inventory, is where the time goes. Anything that drops the header (a hand-built HTTP client, a message without headers, a thread hand-off that loses context) **breaks the trace** at that point.

## Spring Boot 4.2's defaults

From the Spring Boot 4.2.1 jars' configuration metadata:

| Property | Default | Meaning |
|---|---|---|
| `management.tracing.sampling.probability` | **0.1** | only 10 percent of traces are recorded |
| `management.tracing.propagation.produce` | **W3C** | outgoing calls carry `traceparent` |
| `management.tracing.propagation.consume` | W3C, B3, B3 multi | incoming calls may use either |
| `management.tracing.mdc.trace-id-key` / `span-id-key` | `traceId` / `spanId` | put into the logging MDC |
| `management.opentelemetry.tracing.export.otlp.endpoint` | none | where to send spans (OTLP over HTTP by default) |

Tracing needs the Micrometer Tracing bridge for OpenTelemetry (or Boot's OpenTelemetry starter) and an exporter. Clients built from Boot's `RestClient.Builder`, `WebClient.Builder` and `KafkaTemplate` (with observation enabled) propagate context automatically; a client created with `new` does not.

```yaml
management:
  tracing:
    sampling:
      probability: 1.0          # in development; in production keep a rate you can afford
  opentelemetry:
    tracing:
      export:
        otlp:
          endpoint: http://otel-collector:4318/v1/traces
```

**Sampling is decided at the start** of the trace and carried in the flags, so a trace is complete or absent, never half there. With 10 percent sampling, the one slow request a customer complains about has a 90 percent chance of not being recorded; tail-based sampling in an OpenTelemetry Collector (keep all errors and slow traces) solves that at the collector's cost.

## Logs that join up

- **Structured logs** (JSON), one event per line, with `traceId` and `spanId` from the MDC. Spring Boot supports structured logging formats out of the box (`logging.structured.format.console=ecs` or `logstash`).
- Log **events with context**, not narration: `payment declined orderId=o-1 code=51`.
- Never log tokens, card numbers or personal data; mask them at the logging layer.

## Metrics per service

For every service and every dependency, the **RED** metrics: **R**ate, **E**rrors, **D**uration (as a histogram, so percentiles can be computed). Boot's `http.server.requests` and `http.client.requests` observations give them for HTTP; add them for consumers (lag, processing time) and for pools (connections in use, waiting threads).

Alert on **symptoms users feel**, against an SLO: "99.5 percent of checkout requests succeed within 800 ms over 30 days", with burn-rate alerts ([SLOs](../hld/12-observability/slo-incidents.md)). Causes (CPU, a breaker opening) belong on dashboards and in tickets, not in pages at 3 a.m.

## Debugging a slow request, step by step

```mermaid
flowchart TD
    A["SLO burn alert: checkout latency"] --> B["dashboard: which endpoint, since when, which version?"]
    B --> C["exemplar or trace search: slow traces for that endpoint"]
    C --> D["span tree: which service and which span dominate?"]
    D --> E["logs filtered by traceId in that service"]
    E --> F["metrics of that dependency: pool waits, breaker state, GC"]
```

Exemplars connect the two: Boot attaches a sampled trace id to histogram buckets (`management.tracing.exemplars.include` defaults to sampled traces), so a latency spike on a graph links to a real trace.

## Engineering scenario

Checkout's p99 doubled after a release, but every service's own p99 looked normal. Traces showed orders now called inventory once per cart line, in sequence: 12 calls of 15 ms each. Each call was fast; the sum was not. The fix was a batch endpoint. The lesson: per-service metrics cannot show fan-out; traces can.

## Common mistakes

- Creating HTTP clients with `new`, so the trace stops at that service.
- Sampling 100 percent in production without budgeting for it, or 1 percent and expecting to find individual slow requests.
- Logs without trace ids, or unstructured text.
- Averages instead of percentiles from histograms.
- Alerting on every cause instead of on SLO symptoms.

## Interview questions

??? question "How does distributed tracing work across services?"
    Each service records spans and propagates the trace context (trace id, parent span id, sampling flag) in headers such as W3C traceparent, on HTTP calls and in message headers. A backend collects the spans and rebuilds the tree from the parent links.

??? question "What does head-based sampling mean, and what is its weakness?"
    The decision to record a trace is made at its first span and propagated, so traces are complete or absent. Rare slow or failing requests are often not sampled; tail-based sampling in a collector keeps traces after seeing their outcome.

??? question "Which metrics would you put on every service?"
    Request rate, error rate and latency histograms for inbound and outbound calls, saturation of pools and queues, consumer lag for messaging, and the SLIs that feed the service's SLOs.

## Exercises

1. Extend `TraceContext` so payments calls a fraud service, and print the new tree.
2. Write the SLO and two burn-rate alerts for the payments service.

## Summary

A trace id carried in traceparent headers stitches one request's spans across services; anything that drops the header breaks the trace. Spring Boot 4.2 samples 10 percent by default, produces W3C headers and puts trace ids in the MDC. Use structured, correlated logs, RED metrics with histograms, SLO-based alerts, and traces to find fan-out and the slow hop.
