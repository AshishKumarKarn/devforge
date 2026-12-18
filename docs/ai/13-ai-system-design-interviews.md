---
level: Staff
priority: critical
summary: A framework for AI and LLM system design interviews, the questions to ask, estimating tokens and cost, and three worked designs - an enterprise knowledge assistant, a customer-support agent that takes actions, and a self-hosted chat service at scale.
objectives:
  - Run an AI system design interview with a clear structure
  - Estimate tokens, cost and GPU capacity for an LLM feature
  - Design RAG assistants, action-taking agents and self-hosted serving end to end
prereqs: [ai/04-retrieval-augmented-generation.md, ai/07-llm-system-design.md]
related: [ai/14-ai-mock-interviews.md, hld/15-interview-preparation/index.md, ai/10-llm-inference-internals.md, ai/11-agent-architectures.md, ai/12-llmops-and-observability.md]
refs: [building-effective-agents, paged-attention, owasp-llm, rag-paper]
---
# AI system design interviews

"Design a chatbot over our company documents" and "design a support agent that can issue refunds" are now common system design questions. The usual [interview framework](../hld/15-interview-preparation/index.md) applies, with extra parts that interviewers specifically probe: **quality and evaluation**, **cost**, **safety** and **what happens when the model is wrong**.

## The framework

| Step | Minutes | AI-specific questions to cover |
|---|---|---|
| 1. Requirements | 5 | Who uses it, for what tasks? What does a **good answer** look like? What is the cost of a wrong answer? Latency target? Data sensitivity, tenants, permissions? |
| 2. Estimates | 5 | requests per day, tokens in and out, cost per month, peak concurrency; GPUs if self-hosted |
| 3. High-level design | 10 | ingestion, retrieval, orchestration, model layer (gateway), tools, storage |
| 4. Deep dives | 15 | retrieval quality, grounding, agent control, serving, caching |
| 5. Quality and safety | 5 | evaluation set, online metrics, guardrails, prompt injection, human approval |
| 6. Operations | 5 | tracing, versioning, rollout, cost controls, fallbacks |

Say early: "I'll start with the simplest design that could work, a single call with retrieval, and add agentic behaviour only where needed." Interviewers reward this judgement.

## Estimating

| Quantity | How |
|---|---|
| Tokens per request | system prompt + retrieved context + history + question (input), answer (output) |
| Cost | requests × (input tokens × input price + output tokens × output price); use the provider's current prices |
| Peak concurrency | peak requests per second × average request duration (Little's law) |
| Self-hosted GPUs | concurrency × context length × KV bytes per token + weights, against GPU memory; then throughput against the latency target (see [inference internals](10-llm-inference-internals.md)) |

Example: 20,000 employees, 5 questions each per working day = 100,000 requests/day: about 3.5 per second averaged over an 8-hour working day, about 7 per second at a 2x peak. Each request: 3,000 input tokens (instructions and 5 chunks), 300 output tokens, about 8 seconds including streaming. Peak concurrency ≈ 7 × 8 = about 56 sequences. Monthly tokens ≈ 22 working days × 100,000 = 2.2 million requests × 3,300 = about 7.3 billion tokens; multiply by your provider's prices, and note that output tokens usually cost several times more per token.

### Build it: the estimate as a script

Interviewers care less about the exact figures than about a method you can rerun when an assumption changes. The example above, as code:

```java title="CapacityPlan.java"
/** The estimating table as code: load, concurrency, tokens, cost with and without prompt caching, and self-hosted KV memory. */
public class CapacityPlan {
    public static void main(String[] args) {
        int users = 20_000, questionsPerDay = 5, workingDays = 22;
        double workingHours = 8, peakFactor = 2;
        int inputTokens = 3_000, outputTokens = 300, cachedPrefix = 1_500;   // instructions and tool definitions repeat on every call
        double secondsPerRequest = 8;
        double inPrice = 2.0, outPrice = 10.0, cacheReadPrice = 0.2;         // per million tokens, illustrative: use your provider's prices

        long perDay = (long) users * questionsPerDay;
        double avgRps = perDay / (workingHours * 3600);
        double peakRps = avgRps * peakFactor;
        double concurrency = peakRps * secondsPerRequest;                     // Little's law: L = lambda x W
        long perMonth = perDay * workingDays;
        double monthlyTokens = perMonth * (double) (inputTokens + outputTokens);

        double costPlain = perMonth * (inputTokens * inPrice + outputTokens * outPrice) / 1e6;
        double costCached = perMonth * ((inputTokens - cachedPrefix) * inPrice + cachedPrefix * cacheReadPrice + outputTokens * outPrice) / 1e6;

        System.out.printf("requests/day %,d, average %.1f/s, peak %.1f/s, peak concurrency %.0f%n", perDay, avgRps, peakRps, concurrency);
        System.out.printf("requests/month %,d, tokens/month %.1f billion%n", perMonth, monthlyTokens / 1e9);
        System.out.printf("monthly cost %,.0f; with the %,d-token prefix cached %,.0f (%.0f%% less)%n",
            costPlain, cachedPrefix, costCached, 100 * (1 - costCached / costPlain));
        System.out.printf("output tokens are %.0f%% of tokens but %.0f%% of the uncached bill%n",
            100.0 * outputTokens / (inputTokens + outputTokens), 100 * (outputTokens * outPrice) / (inputTokens * inPrice + outputTokens * outPrice));

        // Self-hosting check: KV cache for the peak concurrency, on a 70B-class model with grouped-query attention.
        int layers = 80, kvHeads = 8, headDim = 128, bytesPerValue = 2;
        long kvPerToken = 2L * layers * kvHeads * headDim * bytesPerValue;    // keys and values
        double kvGb = concurrency * (inputTokens + outputTokens) * kvPerToken / 1e9;
        System.out.printf("KV cache: %,d bytes per token, %.0f GB at peak, plus about 140 GB of fp16 weights%n", kvPerToken, kvGb);
    }
}
```

```text title="Output"
requests/day 100,000, average 3.5/s, peak 6.9/s, peak concurrency 56
requests/month 2,200,000, tokens/month 7.3 billion
monthly cost 19,800; with the 1,500-token prefix cached 13,860 (30% less)
output tokens are 9% of tokens but 33% of the uncached bill
KV cache: 327,680 bytes per token, 60 GB at peak, plus about 140 GB of fp16 weights
```

Three things to say aloud: concurrency comes from Little's law, not from user counts; **output tokens are a small share of volume but a large share of cost**; and caching the repeated prefix is the cheapest saving available, before any model change. The KV line is the self-hosting sanity check: at this load, the cache alone needs most of one large GPU on top of the weights.

## Design 1: enterprise knowledge assistant

"Employees ask questions over Confluence, Google Drive and Jira, with answers that cite sources and respect permissions."

```mermaid
flowchart LR
    subgraph Ingestion
      SRC["connectors: wiki, drive, tickets"] --> PARSE["parse, clean, chunk"]
      PARSE --> EMB["embed"]
      EMB --> IDX["vector + keyword index, with ACL and freshness metadata"]
    end
    U["employee"] --> API["assistant API"]
    API --> AUTH["resolve user's groups"]
    AUTH --> RET["hybrid retrieval filtered by ACL"]
    IDX --> RET
    RET --> RR["rerank top 20 to 5"]
    RR --> GW["LLM gateway: model routing, caching, limits"]
    GW --> ANS["answer with citations, streamed"]
    ANS --> FB["feedback and traces"]
```

Deep dives interviewers expect:

- **Permissions**: filter retrieval by the user's groups **at query time** using ACL metadata on every chunk; never rely on the model to hide content. Sync ACL changes quickly (events from source systems, plus periodic full sync).
- **Freshness**: incremental ingestion from change events; store `updated_at`; prefer newer documents; delete removed documents from the index.
- **Retrieval quality**: hybrid search (vectors plus BM25) with reciprocal rank fusion, reranking, query rewriting for follow-ups (see [RAG](04-retrieval-augmented-generation.md)).
- **Grounding**: instruct to answer only from sources, cite chunk ids, and say "I don't know" when retrieval is weak; check citations automatically on a sample.
- **Evaluation**: 300 or more real questions with expected sources; track recall@k, groundedness and answer quality per release.
- **Cost and latency**: cache embeddings, prefix-cache instructions, route simple questions to a small model, stream answers.

## Design 2: customer-support agent that takes actions

"Resolve customer tickets automatically, including refunds and address changes."

```mermaid
sequenceDiagram
    participant C as Customer
    participant R as Router
    participant A as Support agent
    participant T as Tools (orders, refunds)
    participant H as Human agent
    C->>R: message
    R->>R: classify intent and risk
    R->>A: refund request, order 8812
    A->>T: get_order(8812)
    T-->>A: delivered, 49 EUR, within 30 days
    A->>A: check refund policy (retrieved)
    A->>T: propose_refund(8812, 49 EUR)
    T-->>A: needs approval above 30 EUR
    A->>H: approval request with summary
    H-->>A: approved
    A->>T: issue_refund(8812, idempotency key)
    A-->>C: refund confirmed, reference RF-551
```

Points to make:

- **Routing first**: most tickets are simple FAQ answers; send them through a cheap workflow, and only complex cases to the agent.
- **Tools with guard rails**: read tools are open; write tools are narrow (`issue_refund(order, amount)`, not "run SQL"), validated against policy in **code**, idempotent, and above thresholds require **human approval**.
- **Authentication**: the agent acts as the authenticated customer; tools check ownership of the order, never trusting ids from the conversation alone.
- **Prompt injection**: customer messages and retrieved content are data; the model cannot raise its own permissions.
- **Escalation**: hand over to a human with a summary when confidence is low, the customer asks, or loops are detected.
- **Metrics**: resolution rate without human, escalation rate, wrong-action rate (audited sample), customer satisfaction, cost per ticket.

## Design 3: self-hosted chat at scale

"Serve an open-weight chat model to 1 million daily users with p95 TTFT under 1 second."

- **Estimate**: 1M users × 10 messages = 10M requests/day, about 115 per second on average, about 350 per second at a 3x peak. With 400 output tokens at 40 tokens per second per user, each request lasts about 10 seconds, so about **3,500 concurrent sequences** at peak.
- **Capacity**: with an 8B model in fp8 and 4k-token contexts, one 80 GB GPU holds about 100 sequences in memory ([KvCacheSizing](10-llm-inference-internals.md#the-kv-cache)), but the TPOT target caps the useful batch. If load testing shows about 60 sequences per GPU at 40 tokens per second each, you need about 60 GPUs plus headroom for failures and deploys.
- **Architecture**: API gateway (auth, token-based rate limits) → request router (least-loaded or cache-aware routing that sends conversations to replicas holding their prefix cache) → serving engine replicas with continuous batching and paged KV cache → conversation store.
- **Latency levers**: prefix caching of system prompts, chunked prefill, separate pools for long-context requests, streaming, speculative decoding.
- **Reliability**: health checks on TTFT, queue-depth based autoscaling (GPU nodes start slowly, so keep warm capacity), graceful degradation to a smaller model when overloaded.
- **Safety and abuse**: input and output moderation, per-user limits, logging with retention controls.

## What interviewers listen for

| Strong signal | Weak signal |
|---|---|
| asks what a good answer is and how it will be measured | jumps to "use GPT and a vector DB" |
| starts simple, justifies each added component | multi-agent framework for a FAQ bot |
| permissions enforced in retrieval and tools, not prompts | "the prompt tells it not to reveal secrets" |
| numbers: tokens, cost, concurrency, GPUs | no estimates |
| evaluation set, release gates, tracing | "we'll test it manually" |
| human approval for irreversible actions | agent with unrestricted write access |

Practise these under time pressure with the four timed rounds in [AI mock interviews](14-ai-mock-interviews.md).

## Interview questions

??? question "Design a chatbot over internal documents. How do you stop it leaking documents users cannot access?"
    Store ACLs with every chunk, resolve the user's groups at query time and filter retrieval by them, keep ACLs in sync with source systems, and never rely on the prompt for access control. Audit with tests that query as restricted users.

??? question "How do you know your RAG assistant is good enough to launch?"
    An evaluation set of real questions with expected sources and answers; retrieval recall@k, groundedness and answer quality above agreed thresholds; red-team tests for injection and leakage; then a limited rollout with feedback and sampled grading.

??? question "Your support agent issued a wrong refund. How do you prevent it from happening again?"
    Trace it to find the cause (bad retrieval, wrong tool arguments, missing policy check). Move the policy check into code in the tool, require approval above a threshold, add the case to the evaluation set, and monitor the wrong-action rate on an audited sample.

??? question "How many GPUs do you need to serve this model?"
    Peak concurrency from requests per second times request duration; memory per sequence from KV cache per token times context; throughput per GPU at the latency target from load tests; divide, then add headroom for failures, deployments and growth.

## Exercises

1. Redo the knowledge-assistant estimate for 100,000 employees and 8,000 input tokens per request. What changes in the design?
2. Draw the support-agent design with your own company's three most common ticket types. Which need an agent, and which a workflow?

## Summary

Use the standard framework plus AI-specific parts: define what a good answer is and what a wrong one costs, estimate tokens, cost and concurrency, start simple and justify each component. Enforce permissions in retrieval and tools, not prompts. Ground answers with citations, evaluate before launch and continuously after, gate irreversible actions with code checks and human approval, and plan serving capacity from concurrency, KV cache and latency targets.
