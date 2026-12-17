---
level: Senior
summary: When to use prompting, RAG, fine-tuning or a combination, what fine-tuning actually changes, parameter-efficient methods such as LoRA, distillation into smaller models, and the data and evaluation each needs.
objectives:
  - Choose between prompting, RAG and fine-tuning for a requirement
  - Explain LoRA and why it makes fine-tuning cheap
  - Plan the data and evaluation a fine-tuning project needs
related: [ai/04-retrieval-augmented-generation.md, ai/06-evaluating-llm-systems.md, ai/02-prompt-engineering.md]
refs: [lora-paper, instructgpt]
---
# Fine-tuning or RAG?

## The decision

The most common mistake is fine-tuning to teach a model **facts**. Fine-tuning changes **behaviour**; retrieval supplies **knowledge**.

| Need | Best first tool |
|---|---|
| Answers about your documents, products, policies | RAG |
| Fresh or frequently changing information | RAG or tools |
| Per-user or permissioned data | RAG with access filters |
| A consistent format, tone or style | prompting with examples, then fine-tuning |
| A narrow task done cheaper and faster at high volume | fine-tune (or distil into) a small model |
| Specialised jargon or output structure the model keeps getting wrong | fine-tuning |
| Lower latency by shortening long prompts full of instructions | fine-tuning to bake instructions in |

```mermaid
flowchart TD
    S["start: strong model, good prompt, few-shot examples"] --> E{"meets the quality bar on your eval set?"}
    E -->|"yes"| D["ship, monitor"]
    E -->|"no, missing knowledge"| R["add RAG or tools"]
    E -->|"no, wrong behaviour or format"| F["fine-tune"]
    E -->|"yes, but too slow or costly"| DI["distil into a smaller fine-tuned model"]
    R --> E
    F --> E
    DI --> E
```

Fine-tuning and RAG combine well: fine-tune a model to use retrieved context faithfully and cite it, and keep the knowledge itself in the index.

## What fine-tuning is

Continuing training on your examples (input and ideal output pairs) so the model's weights shift towards your task:

- **Supervised fine-tuning**: hundreds to thousands of high-quality examples of the exact behaviour.
- **Preference tuning** (DPO and similar): pairs of better and worse answers, to steer style and judgement.
- **Distillation**: generate high-quality outputs with a large model, review them, and fine-tune a small model to imitate them, for cheaper and faster inference.

## LoRA and parameter-efficient fine-tuning

Updating every weight of a large model needs huge GPU memory and produces a full copy of the model per task. **LoRA** freezes the original weights and learns small low-rank matrices added to some layers: the update `ΔW` for a `d × d` weight matrix is written as `B × A` with `B` of size `d × r` and `A` of size `r × d`, where `r` is small (8 to 64). For d = 4,096 and r = 16 that is 131,072 trainable numbers instead of 16.8 million per matrix, roughly 0.8%.

- Training fits on far smaller hardware (QLoRA also quantises the frozen base model to 4 bits).
- Adapters are megabytes, so one base model can serve many tasks or customers by swapping adapters.

## What it takes

- **Data**: a clean, representative, de-duplicated set; quality beats quantity. Hold out a test split.
- **Evaluation**: the same evaluation set as for prompting, so you can prove the fine-tuned model is better; check for regressions in general abilities.
- **Operations**: versioned datasets and models, retraining when the base model is upgraded, serving infrastructure for custom models.
- **Risk**: fine-tuning on data containing personal or secret information can make the model reproduce it; it can also weaken safety behaviour, so re-run safety evaluations.

## Interview questions

??? question "Product wants the support bot to know our 2,000 help articles. Fine-tune or RAG?"
    RAG: the knowledge changes, answers need citations, and access may differ per user; fine-tuning would bake in a snapshot, hallucinate details it half-learned and need retraining on every edit. Fine-tuning could later improve tone or citation behaviour. **Follow-up:** "When would you fine-tune?" When prompting cannot achieve a consistent behaviour, or to distil a high-volume task into a smaller, cheaper model.

??? question "What is LoRA?"
    A parameter-efficient method that freezes the base model and trains small low-rank matrices added to selected layers, reducing trainable parameters by orders of magnitude and producing small, swappable adapters.

## Summary

Use retrieval for knowledge and fine-tuning for behaviour, format, cost and latency. Start with prompting and an evaluation set, add RAG for missing knowledge, fine-tune or distil when behaviour or economics require it, and use LoRA-style methods to make fine-tuning cheap, with versioned data and the same evaluations throughout.
