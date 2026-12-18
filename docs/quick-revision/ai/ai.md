---
level: Senior
priority: critical
objectives:
  - Recall the core numbers, patterns and trade-offs of LLM systems
  - Answer common AI engineering interview questions quickly
related: [ai/15-ai-rapid-fire-and-coding-drills.md, ai/index.md, ai/13-ai-system-design-interviews.md, ai/10-llm-inference-internals.md]
refs: [building-effective-agents, paged-attention, rag-paper, owasp-llm]
---
# AI engineering in ten minutes

## How LLMs work

- Text → **tokens** → embeddings → transformer layers (self-attention + feed-forward) → probabilities for the next token → **sampling** (temperature, top-p).
- Trained by next-token prediction, then aligned (instruction tuning, preference optimisation).
- Hallucination: it predicts plausible text, not facts; fix with grounding, citations and "I don't know".

## Building blocks

| Need | Use |
|---|---|
| private or fresh knowledge | **RAG**: chunk, embed, hybrid search (vector + BM25), rerank, cite |
| new behaviour or format at scale | fine-tuning (LoRA) or distillation, after prompting and RAG |
| actions in other systems | tools; **MCP** to connect tools and data |
| reliability | evaluation sets, guardrails, human approval |

## Architectures (simplest first)

One call → **workflows** (chaining, routing, parallelisation, orchestrator-workers, evaluator-optimizer) → single **agent** → **multi-agent** (about 15x chat tokens; for parallel, breadth-first, high-value tasks).

**Context engineering**: stable cached prefix, just-in-time retrieval, compaction, notes, subagents, trimmed tool results.

## Inference numbers

| Fact | Value |
|---|---|
| Prefill | compute-bound, sets **TTFT** |
| Decode | memory-bandwidth-bound, sets **TPOT**; each step reads all weights + KV cache |
| Weights | params × bytes (8B fp16 = 16 GB) |
| KV per token | 2 × layers × KV heads × head dim × bytes (8B GQA fp16 = 128 KiB) |
| Throughput levers | continuous batching, paged KV, prefix caching, fp8/int4, speculative decoding |
| Capacity | **goodput**: the largest batch that still meets TTFT and TPOT targets |

## Production (LLMOps)

- Trace every call: model + **prompt version**, tokens, latency, cost, finish reason, retrieved ids.
- Release: offline eval gate → shadow → canary → rollout; rollback by config.
- Cost: limit by **tokens** per tenant, cap outputs, route to small models, cache.
- Turn production failures into evaluation cases.

## Safety

Prompt injection (direct and **indirect** via documents and tool output), data leakage, excessive agency. Defences: treat model input as data, **least privilege**, permission checks in code, output validation, human approval for irreversible actions (OWASP LLM Top 10).

## AI system design checklist

Good answer defined? Wrong answer cost? Estimates (tokens, cost, concurrency, GPUs)? Simplest design first? **ACLs enforced in retrieval**? Grounding and citations? Evaluation set and gates? Guardrails and approval? Tracing and versioning? Fallbacks?

## Rapid-fire questions

??? question "Why stream responses?"
    Users see output after TTFT instead of waiting for the whole decode; total time is the same, perceived latency is much lower.

??? question "RAG or fine-tuning for company knowledge?"
    RAG: fresh, citable, permission-aware. Fine-tune for style, format or narrow skills, usually alongside RAG.

??? question "What limits concurrency on a GPU?"
    KV cache memory: per-token cache × context length × sequences, after weights.

??? question "How do you evaluate an LLM feature?"
    A set of real cases with expected outcomes; code checks first, then model-graded metrics calibrated against humans; run in CI and on sampled production traffic.

??? question "Agent with write access: what controls?"
    Narrow idempotent tools, policy checks in code, user-scoped authorisation, budgets, human approval above thresholds, full tracing.

Full course: [AI Engineering](../../ai/index.md).
