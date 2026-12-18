---
level: Senior
priority: critical
summary: Serving LLMs in production, time to first token and tokens per second, KV cache and batching, quantisation, model routing, caching, streaming, rate limits and cost, with a runnable latency and cost estimator.
objectives:
  - Estimate latency and cost of an LLM feature from token counts
  - Explain the KV cache, continuous batching and quantisation
  - Design an LLM gateway with routing, caching, fallbacks and observability
related: [ai/10-llm-inference-internals.md, ai/13-ai-system-design-interviews.md, ai/01-how-llms-work.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md, hld/00-foundations/17-networking-for-designers/04-real-time-communication.md]
refs: [paged-attention, speculative-decoding]
---
# LLM system design

## Latency has two parts

- **Time to first token (TTFT)**: queueing plus **prefill**, processing the whole prompt. Grows with prompt length.
- **Time per output token (TPOT)**: the **decode** loop. Total time ≈ TTFT + output tokens × TPOT.

Output tokens dominate total latency: generating 1,000 tokens at 50 tokens per second takes 20 seconds regardless of how fast the prompt was processed. Hence the most effective latency fixes: **shorter outputs**, **streaming** (users see progress after TTFT), smaller or faster models for simple steps, and parallel calls instead of sequential ones.

## Estimating cost and latency

Hosted APIs price input and output tokens separately (output usually several times more per token). Treat the numbers below as placeholders to replace with your provider's current figures:

```java title="LlmBudget.java"
public class LlmBudget {
    record Model(String name, double inPerMTok, double outPerMTok, double ttftMs, double tokensPerSec) {}
    record Feature(String name, int inputTokens, int outputTokens, long requestsPerDay) {}

    public static void main(String[] args) {
        Model large = new Model("large model", 3.00, 15.00, 600, 60);    // illustrative prices in $ per million tokens
        Model small = new Model("small model", 0.25, 1.25, 250, 150);
        Feature[] features = {
                new Feature("ticket classifier", 800, 20, 200_000),
                new Feature("RAG answer", 4_000, 350, 50_000),
                new Feature("report writer", 6_000, 2_000, 2_000)};

        for (Feature f : features) {
            for (Model m : new Model[]{large, small}) {
                double perCall = f.inputTokens() * m.inPerMTok() / 1e6 + f.outputTokens() * m.outPerMTok() / 1e6;
                double latencyS = (m.ttftMs() + f.outputTokens() / m.tokensPerSec() * 1000) / 1000;
                System.out.printf("%-18s %-12s $%.5f/call  $%,9.2f/month  ~%5.1f s%n",
                        f.name(), m.name(), perCall, perCall * f.requestsPerDay() * 30, latencyS);
            }
        }
        // Prompt caching: a 3,000-token shared prefix billed at 10% when cached (illustrative)
        double uncached = 4_000 * 3.00 / 1e6, cached = (3_000 * 0.30 + 1_000 * 3.00) / 1e6;
        System.out.printf("RAG input with cached prefix: $%.4f instead of $%.4f per call (%.0f%% less)%n",
                cached, uncached, 100 * (1 - cached / uncached));
    }
}
```

```text title="Output"
ticket classifier  large model  $0.00270/call  $16,200.00/month  ~  0.9 s
ticket classifier  small model  $0.00023/call  $ 1,350.00/month  ~  0.4 s
RAG answer         large model  $0.01725/call  $25,875.00/month  ~  6.4 s
RAG answer         small model  $0.00144/call  $ 2,156.25/month  ~  2.6 s
report writer      large model  $0.04800/call  $ 2,880.00/month  ~ 33.9 s
report writer      small model  $0.00400/call  $   240.00/month  ~ 13.6 s
RAG input with cached prefix: $0.0039 instead of $0.0120 per call (68% less)
```

Two lessons from such tables: high-volume simple tasks belong on small models, and long outputs dominate both cost and latency.

## Inside the serving engine

If you self-host open-weight models (vLLM, TensorRT-LLM, SGLang, TGI):

- **KV cache**: during decoding, the keys and values of all previous tokens are kept in GPU memory so each new token does not recompute them. It grows with context length × batch size and is usually what limits concurrency, not compute. PagedAttention (vLLM) allocates it in pages like virtual memory to avoid fragmentation.
- **Continuous batching**: new requests join the running batch at every decode step instead of waiting for a whole batch to finish, greatly raising GPU utilisation.
- **Quantisation**: storing weights in 8 or 4 bits instead of 16 halves or quarters memory, fitting larger models or bigger batches, with small quality loss to be measured.
- **Speculative decoding**: a small draft model proposes several tokens, the large model verifies them in one pass; same output distribution, fewer slow steps.
- **Prefix caching**: reuse the KV cache of a shared prompt prefix (system prompt, documents) across requests. Hosted APIs expose this as prompt caching, at a discount.

## An LLM gateway

```mermaid
flowchart LR
    S["services"] --> G["LLM gateway"]
    G --> AU["auth, per-team quotas, budgets"]
    G --> RC["response cache: exact and semantic"]
    G --> RT["router: task -> model"]
    RT --> P1["provider or model A"]
    RT --> P2["provider or model B (fallback)"]
    G --> GR["guardrails: input and output checks"]
    G --> OB["logging: prompts, tokens, cost, latency, versions"]
```

- **Routing**: cheap models for classification and extraction, stronger ones for complex reasoning; route by task or by a classifier's estimate of difficulty.
- **Fallbacks**: on provider errors or rate limits, retry with backoff, then fall back to another model or region, as with any [dependency](../hld/00-foundations/15-resilience-patterns/01-timeouts-and-retries.md).
- **Caching**: exact-match caching for repeated prompts (with temperature 0); **semantic caching** (embedding similarity of queries) only where a near-duplicate answer is acceptable and personalised data is not involved.
- **Rate limits and budgets**: providers limit requests and tokens per minute; the gateway queues, smooths and enforces per-team budgets.
- **Streaming**: Server-Sent Events from the model through the gateway to the browser; handle client disconnects by cancelling generation to save cost.
- **Observability**: log prompt and model versions, token counts, cost, TTFT, total latency, tool calls and user feedback, with privacy controls on stored prompts.
- **Asynchronous work**: long tasks (reports, batch summarisation) go through a queue and batch APIs, which are cheaper and not latency-bound.

### Build it: the gateway's request path

```mermaid
sequenceDiagram
    autonumber
    participant S as Service
    participant G as Gateway
    participant C as Cache
    participant A as Primary model
    participant F as Fallback model
    S->>G: team, task, prompt
    G->>G: team budget left?
    G->>C: exact key, then semantic match if not personalised
    alt cache hit
        C-->>G: stored reply
    else miss
        G->>A: prompt, if its circuit breaker is closed
        alt overloaded or timed out
            A-->>G: error, breaker counts the failure
            G->>F: same prompt
            F-->>G: reply
        else success
            A-->>G: reply
        end
        G->>C: store, semantic entry only for shared answers
    end
    G->>G: record tokens, cost, model, latency per team
    G-->>S: reply
```

- Step 3's **semantic cache** is skipped for personalised prompts: two users asking "explain my refund delay" must never share an answer.
- Steps 5 to 7: retries and fallbacks belong here, once, rather than in every calling service. The breaker stops hammering a provider that is already overloaded.
- Step 12 makes cost attributable, which is what makes budgets enforceable.

```java title="LlmGateway.java"
import java.util.*;

/** An LLM gateway's request path: budget check, exact and semantic cache, routing, fallback with a circuit breaker, cost log. */
public class LlmGateway {
    record Request(String team, String task, String prompt, boolean personalised) {}
    record Reply(String text, String model, int inTokens, int outTokens, String via) {}
    interface Provider { String name(); double inPrice(); double outPrice(); Reply call(String prompt); }

    static final class FakeProvider implements Provider {
        final String name; final double in, out; int failuresLeft;
        FakeProvider(String name, double in, double out, int failuresLeft) { this.name = name; this.in = in; this.out = out; this.failuresLeft = failuresLeft; }
        public String name() { return name; }
        public double inPrice() { return in; }
        public double outPrice() { return out; }
        public Reply call(String prompt) {
            if (failuresLeft-- > 0) throw new IllegalStateException(name + " 529 overloaded");
            return new Reply("[" + name + "] answer to: " + prompt, name, prompt.length() / 4 + 200, 150, "provider");
        }
    }

    static final class Breaker {               // open after 3 consecutive failures, skip the provider for 5 requests
        int consecutiveFailures = 0, skipRemaining = 0;
        boolean allow() { if (skipRemaining > 0) { skipRemaining--; return false; } return true; }
        void success() { consecutiveFailures = 0; }
        void failure() { if (++consecutiveFailures >= 3) { skipRemaining = 5; consecutiveFailures = 0; } }
    }

    final Map<String, List<Provider>> routes = new LinkedHashMap<>();   // task -> preferred provider, then fallbacks
    final Map<String, Breaker> breakers = new HashMap<>();
    final Map<String, Reply> exactCache = new HashMap<>();
    final List<Map.Entry<double[], Reply>> semanticCache = new ArrayList<>();
    final Map<String, Double> spent = new TreeMap<>(), budget = new TreeMap<>();

    static double[] embed(String s) {           // stand-in embedding: hashed bag of words, unit length
        double[] v = new double[128];
        for (String w : s.toLowerCase().split("[^a-z0-9]+")) if (w.length() > 2) v[Math.floorMod(w.hashCode(), 128)]++;
        double n = Math.sqrt(Arrays.stream(v).map(x -> x * x).sum());
        for (int i = 0; i < v.length; i++) v[i] /= n == 0 ? 1 : n;
        return v;
    }
    static double cos(double[] a, double[] b) { double s = 0; for (int i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

    Reply handle(Request r) {
        if (spent.getOrDefault(r.team(), 0.0) >= budget.getOrDefault(r.team(), 0.0))
            return new Reply("budget exhausted for " + r.team(), "-", 0, 0, "rejected");
        String key = r.task() + "|" + r.prompt();
        if (exactCache.containsKey(key)) return withVia(exactCache.get(key), "exact cache");
        double[] q = embed(r.prompt());
        if (!r.personalised())                  // never serve one user's personalised answer to another
            for (var e : semanticCache) if (cos(q, e.getKey()) > 0.85) return withVia(e.getValue(), "semantic cache");

        for (Provider p : routes.get(r.task())) {
            Breaker b = breakers.computeIfAbsent(p.name(), n -> new Breaker());
            if (!b.allow()) continue;
            try {
                Reply reply = p.call(r.prompt());
                b.success();
                double cost = (reply.inTokens() * p.inPrice() + reply.outTokens() * p.outPrice()) / 1e6;
                spent.merge(r.team(), cost, Double::sum);
                exactCache.put(key, reply);
                if (!r.personalised()) semanticCache.add(Map.entry(q, reply));
                return reply;
            } catch (IllegalStateException e) {
                b.failure();                    // fall through to the next provider in the route
            }
        }
        return new Reply("all providers unavailable, try later", "-", 0, 0, "failed");
    }

    static Reply withVia(Reply r, String via) { return new Reply(r.text(), r.model(), r.inTokens(), r.outTokens(), via); }

    public static void main(String[] args) {
        LlmGateway gw = new LlmGateway();
        Provider small = new FakeProvider("small-model", 0.10, 0.50, 0);
        Provider large = new FakeProvider("large-model", 4.00, 20.00, 3);          // overloaded for its first 3 calls
        Provider backup = new FakeProvider("backup-region", 4.00, 20.00, 0);
        gw.routes.put("classify", List.of(small, large));
        gw.routes.put("reason", List.of(large, backup));
        gw.budget.put("support", 0.02);
        gw.budget.put("growth", 0.000_01);

        List<Request> traffic = List.of(
            new Request("support", "classify", "Is this ticket about billing or delivery?", false),
            new Request("support", "classify", "Is this ticket about billing or delivery?", false),
            new Request("support", "classify", "Is this ticket about delivery or billing", false),
            new Request("support", "reason", "Draft a reply explaining the refund delay for order A-1", true),
            new Request("support", "reason", "Draft a reply explaining the refund delay for order A-2", true),
            new Request("support", "reason", "Summarise this week's escalations", false),
            new Request("growth", "classify", "Tag this review", false),
            new Request("growth", "classify", "Tag this other review", false));
        for (Request r : traffic) {
            Reply out = gw.handle(r);
            System.out.printf("%-8s %-8s %-15s %-14s %s%n", r.team(), r.task(), out.via(), out.model(),
                out.text().length() > 48 ? out.text().substring(0, 48) + "..." : out.text());
        }
        gw.spent.forEach((team, cost) -> System.out.printf("spent %-8s %.5f of %.5f%n", team, cost, gw.budget.get(team)));
    }
}
```

```text title="Output"
support  classify provider        small-model    [small-model] answer to: Is this ticket about bi...
support  classify exact cache     small-model    [small-model] answer to: Is this ticket about bi...
support  classify semantic cache  small-model    [small-model] answer to: Is this ticket about bi...
support  reason   provider        backup-region  [backup-region] answer to: Draft a reply explain...
support  reason   provider        backup-region  [backup-region] answer to: Draft a reply explain...
support  reason   provider        backup-region  [backup-region] answer to: Summarise this week's...
growth   classify provider        small-model    [small-model] answer to: Tag this review
growth   classify rejected        -              budget exhausted for growth
spent growth   0.00010 of 0.00001
spent support  0.01163 of 0.02000
```

Two details to notice. The third classify request is worded differently but still hits the semantic cache. The `growth` team overspent once, because the budget check happens before the cost is known: production gateways **reserve** an estimated cost (input tokens plus `max_tokens`) before the call and settle afterwards.

## Interview questions

??? question "Your chatbot's responses take 12 seconds. How do you make it feel faster?"
    Stream tokens so the first words appear after the TTFT; shorten outputs; trim the prompt and use prompt caching to cut TTFT; use a smaller model for simple turns; run retrieval and tool calls in parallel; precompute what you can. **Follow-up:** "What dominates the 12 seconds?" Usually output length divided by decode speed; measure TTFT and tokens per second separately.

??? question "How would you control LLM spend across 30 teams?"
    A central gateway with per-team API keys, quotas and budgets, cost attribution from token counts, routing to cheaper models by default, caching, alerts on anomalies, and dashboards of cost per feature and per successful outcome.

## Summary

Latency is TTFT plus output tokens times TPOT, so shorten outputs and stream. Cost is tokens times price, so route simple work to small models, cache prefixes and responses, and batch offline work. Self-hosting is about KV cache memory, continuous batching, quantisation and speculative decoding. A gateway centralises routing, fallbacks, limits, guardrails and observability.
