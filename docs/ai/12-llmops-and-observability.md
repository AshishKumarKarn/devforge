---
level: Senior
priority: critical
summary: Running LLM features in production, tracing every model and tool call, the metrics that matter, versioning prompts and models, release gates with evaluations, canaries and shadow traffic, feedback loops, and per-tenant token budgets with a runnable limiter.
objectives:
  - Instrument an LLM application so any answer can be traced and explained
  - Release prompt and model changes safely with evaluation gates and canaries
  - Control cost with token-aware limits and budgets per tenant
prereqs: [ai/06-evaluating-llm-systems.md]
related: [ai/06-evaluating-llm-systems.md, hld/12-observability/index.md, ai/11-agent-architectures.md]
refs: [otel-genai, otel, building-effective-agents, owasp-llm]
---
# LLMOps and observability

Traditional services fail loudly: errors, timeouts, crashes. LLM features usually fail **quietly**: a confident wrong answer, a slowly drifting tone, a retrieval index that went stale, a cost that doubled because a prompt grew. LLMOps is the set of practices that make those failures visible and changes safe.

## Trace every request

A single user question can involve retrieval, several model calls and tools. Record each as a **span** in one trace:

```mermaid
flowchart TD
    R["request (user, tenant, feature, prompt version)"] --> Q["rewrite query: model call"]
    R --> S["retrieve: vector + keyword search, top 20"]
    S --> K["rerank: top 5 chunks with ids and scores"]
    K --> G["generate: model call, tokens in/out, latency, cost"]
    G --> T["tool: create_ticket, args, result"]
    G --> V["guardrail checks: PII, policy, grounding"]
    V --> A["answer + citations + user feedback"]
```

Record per model call: model and version, prompt template **version**, input and output token counts, latency (TTFT and total), finish reason (stop, length, tool use, content filter), cost, and the retrieved document ids. OpenTelemetry's **generative AI semantic conventions** standardise attribute names for model calls, token usage and agent operations, so traces work across vendors and tools.

Storing full prompts and responses is invaluable for debugging and evaluation but is sensitive data: apply retention limits, redaction and access control, and respect tenant agreements.

### Build it: spans for one request

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant App as Service
    participant M as Model API
    participant OT as Trace collector
    participant DB as Secure prompt store
    U->>App: question
    App->>App: open root span with tenant, feature, prompt version
    App->>M: rewrite call inside a child span
    M-->>App: text, token usage, stop reason
    App->>App: child spans for retrieval, answer call, guardrails
    App->>DB: full prompt and response, access controlled, short retention
    App->>OT: spans with token counts, cost, prompt fingerprints, no raw text
    Note over OT: dashboards slice cost and latency by tenant, feature, model and prompt version
    App-->>U: answer
```

- Step 2 puts the **business dimensions** on the root span; without them you can say the bill went up but not which feature did it.
- Steps 6 and 7 split the data by sensitivity: the trace system gets numbers and a fingerprint, the prompt text goes to a store with stricter access and retention.

```java title="TracedRequest.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** One RAG request as a trace: nested spans with GenAI-style attributes, cost per call, and prompts stored as hashes. */
public class TracedRequest {
    static final class Span {
        final String name, id, parentId; final long start; long end;
        final Map<String, Object> attrs = new LinkedHashMap<>();
        Span(String name, String id, String parentId, long start) { this.name = name; this.id = id; this.parentId = parentId; this.start = start; }
    }

    final List<Span> spans = new ArrayList<>();
    final Deque<Span> stack = new ArrayDeque<>();
    long clockMs = 0;                       // a fake clock keeps the example deterministic
    int nextId = 1;

    Span start(String name) {
        Span s = new Span(name, "s" + nextId++, stack.isEmpty() ? null : stack.peek().id, clockMs);
        spans.add(s); stack.push(s); return s;
    }
    void end(long durationMs) { clockMs += durationMs; stack.pop().end = clockMs; }

    static String fingerprint(String text) {   // enough to group identical prompts and join to a secure store, not enough to read them
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(d, 0, 6) + " (" + text.length() + " chars)";
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    void modelCall(String op, String model, String prompt, int in, int out, String finish, long ms, double inPrice, double outPrice) {
        Span s = start(op + " " + model);
        s.attrs.put("gen_ai.operation.name", op);
        s.attrs.put("gen_ai.request.model", model);
        s.attrs.put("gen_ai.usage.input_tokens", in);
        s.attrs.put("gen_ai.usage.output_tokens", out);
        s.attrs.put("gen_ai.response.finish_reasons", List.of(finish));
        s.attrs.put("app.prompt.fingerprint", fingerprint(prompt));
        s.attrs.put("app.cost_usd", String.format("%.5f", (in * inPrice + out * outPrice) / 1e6));
        end(ms);
    }

    public static void main(String[] args) {
        TracedRequest t = new TracedRequest();
        Span root = t.start("POST /ask");
        root.attrs.put("app.tenant", "t42");
        root.attrs.put("app.feature", "support-assistant");
        root.attrs.put("app.prompt.version", "answer-v7");

        t.modelCall("chat", "small-model", "rewrite: why E1042 on refund", 120, 18, "end_turn", 180, 0.10, 0.50);
        Span r = t.start("retrieve hybrid");
        r.attrs.put("app.retrieval.top_k", 20);
        r.attrs.put("app.retrieval.doc_ids", List.of("errors/E1042#0", "refunds/limits#1"));
        t.end(45);
        t.modelCall("chat", "large-model", "answer with sources ... E1042 ...", 3_200, 210, "end_turn", 2_400, 4.0, 20.0);
        Span g = t.start("guardrail output");
        g.attrs.put("app.guard.findings", List.of());
        t.end(12);
        t.end(0);

        Map<String, Integer> depth = new HashMap<>();
        double cost = 0; int tokens = 0;
        for (Span s : t.spans) {
            int d = s.parentId == null ? 0 : depth.get(s.parentId) + 1;
            depth.put(s.id, d);
            System.out.printf("%s%-22s %5d ms  %s%n", "  ".repeat(d), s.name, s.end - s.start, s.attrs);
            if (s.attrs.containsKey("app.cost_usd")) cost += Double.parseDouble((String) s.attrs.get("app.cost_usd"));
            if (s.attrs.containsKey("gen_ai.usage.input_tokens"))
                tokens += (int) s.attrs.get("gen_ai.usage.input_tokens") + (int) s.attrs.get("gen_ai.usage.output_tokens");
        }
        System.out.printf("request total: %d ms, %d tokens, %.5f USD, slowest span: %s%n", root.end - root.start, tokens, cost,
            t.spans.stream().filter(s -> s != root).max(Comparator.comparingLong(s -> s.end - s.start)).orElseThrow().name);
    }
}
```

```text title="Output"
POST /ask               2637 ms  {app.tenant=t42, app.feature=support-assistant, app.prompt.version=answer-v7}
  chat small-model         180 ms  {gen_ai.operation.name=chat, gen_ai.request.model=small-model, gen_ai.usage.input_tokens=120, gen_ai.usage.output_tokens=18, gen_ai.response.finish_reasons=[end_turn], app.prompt.fingerprint=2d5b4020beac (28 chars), app.cost_usd=0.00002}
  retrieve hybrid           45 ms  {app.retrieval.top_k=20, app.retrieval.doc_ids=[errors/E1042#0, refunds/limits#1]}
  chat large-model        2400 ms  {gen_ai.operation.name=chat, gen_ai.request.model=large-model, gen_ai.usage.input_tokens=3200, gen_ai.usage.output_tokens=210, gen_ai.response.finish_reasons=[end_turn], app.prompt.fingerprint=619b12cb6edc (33 chars), app.cost_usd=0.01700}
  guardrail output          12 ms  {app.guard.findings=[]}
request total: 2637 ms, 3548 tokens, 0.01702 USD, slowest span: chat large-model
```

The trace answers the usual questions straight away: the large-model call is 91% of the latency and nearly all the cost; the retrieved document ids show what the answer was based on. In a real service you would create these spans with the OpenTelemetry API, using the `gen_ai.*` attribute names shown. The Anthropic Java SDK can also emit its own spans for each API call through an `openTelemetry(...)` option on the client builder, nested under yours.

## Metrics that matter

| Group | Metrics |
|---|---|
| Latency | TTFT, total latency, tokens per second; p50 and p99 per feature |
| Cost | tokens in and out, cost per request, per feature, per tenant; cache hit rate |
| Reliability | provider errors, rate-limit responses, timeouts, fallbacks used, retries |
| Quality (online) | thumbs up/down, edits and regenerations, task completion, escalations to humans |
| Quality (sampled) | model-graded groundedness, relevance, policy compliance on a sample of traffic |
| Safety | guardrail triggers, refusals, PII detections, injection attempts |
| Retrieval | empty results, top-k scores, document freshness |

Alert on **changes** in these as well as thresholds: a 30% jump in output tokens or a drop in groundedness is an incident even if no request errored.

## Version everything

A response depends on: **prompt template**, **model and version**, **retrieval index** version, **tool definitions**, and **parameters** (temperature, max tokens). Treat each as versioned configuration:

- Prompts in source control or a prompt registry, with an id attached to every trace.
- Pin model versions; a provider's model update is a deployment that needs evaluation.
- Rebuilding an index is a release: evaluate retrieval before switching.

## Releasing changes safely

```mermaid
flowchart LR
    C["change: prompt, model, index"] --> O["offline eval suite (CI gate)"]
    O --> SH["shadow: run on live traffic, compare, do not show"]
    SH --> CA["canary: 5% of users, watch metrics"]
    CA --> F["full rollout"]
    CA -->|"regression"| RB["roll back by config"]
```

- **Offline gate**: every change runs the [evaluation set](06-evaluating-llm-systems.md) in CI; block on regressions in critical cases.
- **Shadow**: send live requests to the new version too, compare outputs with automatic graders, show users only the old one.
- **Canary and A/B**: expose a small share, compare quality, cost and latency metrics, then expand.
- **Instant rollback**: prompts and models switched by configuration, not deployment.

## Feedback loops

Production is the best source of evaluation cases. Collect explicit feedback (ratings, reasons) and implicit signals (regenerations, copy events, escalations), review a sample weekly, and **add failures to the evaluation set**, so each incident becomes a regression test.

## Cost control and rate limits

Requests vary by orders of magnitude in tokens, so **request-count** limits do not protect budgets. Limit **tokens** per tenant, with a monthly budget on top:

```java title="TenantTokenLimiter.java"
import java.util.*;

public class TenantTokenLimiter {
    static final class Bucket {
        final double capacity, refillPerSec; double tokens; double lastSec;
        long spentThisMonth; final long monthlyBudget;
        Bucket(double capacity, double refillPerSec, long monthlyBudget) {
            this.capacity = capacity; this.refillPerSec = refillPerSec; this.tokens = capacity; this.monthlyBudget = monthlyBudget;
        }
        String tryAcquire(double nowSec, int estimatedTokens) {
            tokens = Math.min(capacity, tokens + (nowSec - lastSec) * refillPerSec);
            lastSec = nowSec;
            if (spentThisMonth + estimatedTokens > monthlyBudget) return "REJECT monthly budget";
            if (tokens < estimatedTokens) return String.format("WAIT %.1f s", (estimatedTokens - tokens) / refillPerSec);
            tokens -= estimatedTokens;
            spentThisMonth += estimatedTokens;
            return "OK";
        }
    }

    public static void main(String[] args) {
        // 20k tokens burst, refill 500 tokens/s (30k per minute); monthly budget 60k for the demo
        Map<String, Bucket> tenants = new LinkedHashMap<>();
        tenants.put("acme", new Bucket(20_000, 500, 60_000));
        tenants.put("globex", new Bucket(20_000, 500, 1_000_000));
        Object[][] requests = {          // time (s), tenant, estimated input + max output tokens
            {0.0, "acme", 6_000}, {0.5, "acme", 9_000}, {1.0, "acme", 8_000}, {1.0, "globex", 3_000},
            {12.0, "acme", 8_000}, {40.0, "acme", 15_000}, {80.0, "acme", 18_000}, {120.0, "acme", 10_000}};
        for (Object[] r : requests) {
            double t = (double) r[0]; String tenant = (String) r[1]; int est = (int) r[2];
            Bucket b = tenants.get(tenant);
            String verdict = b.tryAcquire(t, est);
            System.out.printf("t=%5.1fs %-7s %,6d tokens -> %-22s bucket %,6.0f  month %,7d%n",
                    t, tenant, est, verdict, b.tokens, b.spentThisMonth);
        }
    }
}
```

```text title="Output"
t=  0.0s acme     6,000 tokens -> OK                     bucket 14,000  month   6,000
t=  0.5s acme     9,000 tokens -> OK                     bucket  5,250  month  15,000
t=  1.0s acme     8,000 tokens -> WAIT 5.0 s             bucket  5,500  month  15,000
t=  1.0s globex   3,000 tokens -> OK                     bucket 17,000  month   3,000
t= 12.0s acme     8,000 tokens -> OK                     bucket  3,000  month  23,000
t= 40.0s acme    15,000 tokens -> OK                     bucket  2,000  month  38,000
t= 80.0s acme    18,000 tokens -> OK                     bucket  2,000  month  56,000
t=120.0s acme    10,000 tokens -> REJECT monthly budget  bucket 20,000  month  56,000
```

Estimate tokens before the call (input tokens plus `max_tokens`), then **reconcile** with the actual usage the provider reports. Other cost levers: route easy requests to smaller models, cap output length, cache prompts and responses, and show cost per feature on a dashboard so product owners see it.

## Engineering scenario

A summarisation feature's monthly bill rose 2.4 times in three weeks with no traffic increase. Traces showed output tokens per request had tripled: a prompt change asking for "comprehensive" summaries had passed the quality evaluation, which did not check length. The team added output-token and cost-per-request checks to the CI gate, set `max_tokens` per feature, and alerted on week-over-week changes in tokens per request. The next prompt change that lengthened outputs was blocked in CI.

## Common mistakes

- Logging only errors, so quiet quality failures are invisible.
- No prompt or model version on traces, so regressions cannot be attributed.
- Letting providers update models underneath you without evaluation.
- Rate limiting by request count instead of tokens.
- Collecting feedback and never turning it into evaluation cases.

## Interview questions

??? question "How do you monitor an LLM feature in production?"
    Trace every request with spans for retrieval, model calls and tools, including versions, tokens, latency, cost and finish reasons. Track latency, cost, reliability, online quality signals, sampled model-graded quality and safety metrics, alerting on changes as well as thresholds.

??? question "How do you roll out a new prompt or model safely?"
    Offline evaluation gate in CI, shadow traffic with automatic comparison, a canary with quality, cost and latency metrics, then full rollout; rollback by configuration.

??? question "How do you stop one tenant from exhausting your LLM budget?"
    Token-based rate limits per tenant (token bucket on estimated tokens), monthly budgets, output caps, reconciliation with actual usage, and alerts; plus routing and caching to lower cost per request.

## Exercises

1. In `TenantTokenLimiter`, change acme's refill rate to 200 tokens per second. Which requests wait, and for how long?
2. List the attributes you would put on a trace span for a RAG answer. Which are sensitive, and how would you protect them?

## Summary

LLM features fail quietly, so trace every request end to end with versions, tokens, latency, cost and retrieved ids, and track latency, cost, reliability, quality and safety metrics, alerting on changes. Version prompts, models, indexes and tools; release through offline evaluation, shadow traffic and canaries with configuration rollback. Turn feedback into evaluation cases. Control cost with token-based limits and budgets per tenant.
