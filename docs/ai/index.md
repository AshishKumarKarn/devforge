---
level: Intermediate
priority: critical
summary: How large language models work and how to build reliable products on them, from tokens and attention to RAG, agents, evaluation, serving and safety, plus inference internals, agent architectures, LLMOps and AI system design interviews.
objectives:
  - Understand LLMs well enough to reason about their failure modes
  - Design, evaluate and operate LLM-powered features as an engineer
related: [hld/index.md, hld/00-foundations/16-data-structures-at-scale/index.md]
---
# AI Engineering

This course is for software engineers who build **with** large language models (LLMs) rather than train them. It explains enough of the internals to predict behaviour, then focuses on the engineering: retrieval, tools and agents, evaluation, latency and cost, and safety. These topics now appear in system design interviews ("design a support chatbot over our documents") and in everyday backend work.

```mermaid
flowchart LR
    F["How LLMs work"] --> P["Prompting"]
    P --> E["Embeddings and vector search"]
    E --> R["Retrieval-augmented generation"]
    R --> A["Agents, tools and MCP"]
    A --> V["Evaluation"]
    V --> S["Serving: latency and cost"]
    S --> G["Safety and guardrails"]
    G --> T["Fine-tuning or RAG?"]
```

The pages stay vendor-neutral: the ideas apply to hosted model APIs and to self-hosted open-weight models alike. Numbers such as context sizes and prices change every few months, so the pages teach how to reason about them rather than quoting a snapshot.

## Topic map

<!-- topic-map -->
