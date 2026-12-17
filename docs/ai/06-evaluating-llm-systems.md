---
level: Senior
priority: critical
summary: Building evaluation sets, code-based and model-graded metrics, LLM-as-judge and its biases, retrieval metrics (recall@k and MRR, runnable), online evaluation and regression testing in CI.
objectives:
  - Build an evaluation set and choose metrics for a task
  - Use LLM-as-judge responsibly
  - Measure retrieval quality and run evaluations as regression tests
related: [ai/04-retrieval-augmented-generation.md, ai/02-prompt-engineering.md, hld/12-observability/index.md]
refs: [llm-judge, ragas, mrr]
---
# Evaluating LLM systems

## Why it matters

LLM outputs vary, and a change that fixes one example often breaks others. Without evaluation, every prompt edit, model upgrade or retrieval tweak is a guess. With it, quality becomes a number you can track, gate releases on and improve deliberately. Evaluation is the main difference between a demo and a product.

## Build an evaluation set

- Start with **50 to 200 real examples**: production queries (anonymised), support tickets, cases that failed before.
- For each: the input, the expected output or the properties a good output must have, and tags (category, difficulty, language).
- Cover the edges deliberately: ambiguous questions, unanswerable questions, adversarial inputs, long inputs.
- Grow it continuously: every reported failure becomes a new case.

## Metrics, from cheapest to most expensive

| Kind | Examples | Use for |
|---|---|---|
| Code-based, exact | exact match, valid JSON, schema conformance, regex, contains required id | classification, extraction, format |
| Code-based, fuzzy | token F1, edit distance, numeric tolerance | extraction with minor variation |
| Model-graded | rubric scoring by an LLM judge, pairwise comparison | summaries, answers, tone |
| Human | expert review, side-by-side preference | calibrating the judge, high-stakes outputs |
| Online | thumbs up or down, task completion, escalation rate, A/B tests | real-world impact |

Prefer code-based checks wherever possible; they are fast, cheap and deterministic.

## LLM-as-judge

A capable model grades outputs against a rubric ("Is every claim supported by the context? Answer yes or no, then explain"). It scales well and correlates reasonably with human judgement **when designed carefully**:

- Use **specific rubrics** and binary or small-scale scores, not "rate 1 to 10".
- Ask for the reasoning **before** the verdict.
- Known biases: **position** (prefers the first answer in pairwise comparisons: swap and average), **verbosity** (prefers longer answers), **self-preference** (prefers outputs of its own model family).
- **Calibrate** against a set of human-labelled examples and measure agreement before trusting it.

## Retrieval metrics

For RAG, measure retrieval separately. With a set of questions whose relevant documents are known:

- **recall@k**: share of questions with at least one relevant document in the top k.
- **MRR** (mean reciprocal rank): average of 1 / rank of the first relevant document.

```java title="RetrievalMetrics.java"
import java.util.*;

public class RetrievalMetrics {
    record Case(String question, Set<String> relevant, List<String> retrieved) {}

    public static void main(String[] args) {
        List<Case> cases = List.of(
                new Case("refund time",        Set.of("refunds/limits"), List.of("refunds/limits", "refunds/how-to", "cards/declines")),
                new Case("error E1042",        Set.of("errors/E1042"),   List.of("refunds/how-to", "errors/E1042", "api/changelog")),
                new Case("reset 2FA device",   Set.of("auth/2fa-reset"), List.of("auth/password", "auth/sessions", "cards/pin", "auth/2fa-reset")),
                new Case("close my account",   Set.of("account/close"),  List.of("account/export", "billing/plans", "auth/password", "cards/pin")));

        for (int k : new int[]{1, 3, 5}) {
            long hits = cases.stream().filter(c -> c.retrieved().stream().limit(k).anyMatch(c.relevant()::contains)).count();
            System.out.printf("recall@%d = %.2f%n", k, (double) hits / cases.size());
        }
        double mrr = 0;
        for (Case c : cases) {
            for (int r = 0; r < c.retrieved().size(); r++)
                if (c.relevant().contains(c.retrieved().get(r))) { mrr += 1.0 / (r + 1); break; }
        }
        System.out.printf("MRR      = %.3f%n", mrr / cases.size());
        cases.stream().filter(c -> c.retrieved().stream().noneMatch(c.relevant()::contains))
             .forEach(c -> System.out.println("retrieval miss: \"" + c.question() + "\" -> fix retrieval before blaming the model"));
    }
}
```

```text title="Output"
recall@1 = 0.25
recall@3 = 0.50
recall@5 = 0.75
MRR      = 0.438
retrieval miss: "close my account" -> fix retrieval before blaming the model
```

## Evaluation in the delivery pipeline

```mermaid
flowchart LR
    C["change: prompt, model, retrieval, code"] --> O["offline eval on the full set"]
    O --> G{"no regression beyond threshold?"}
    G -->|"no"| X["block and inspect failures"]
    G -->|"yes"| S["shadow or canary on live traffic"]
    S --> M["online metrics: feedback, escalations, cost, latency"]
    M --> F["new failures become eval cases"]
    F --> O
```

- Run the offline suite in CI on every change to prompts, models or retrieval; compare against the current baseline per category, not just the average.
- Track **cost and latency** alongside quality; a 1% quality gain at three times the cost may not be worth it.
- Read failures, not only scores: patterns in the failures tell you what to fix.

## Common mistakes

- Vibe checks on five examples.
- One aggregate score hiding a collapse in one category.
- Trusting an uncalibrated judge.
- Evaluating the final answer only, so retrieval and generation problems are confused.

## Interview questions

??? question "How would you know whether a new model version is better for your product?"
    Run the offline evaluation set with both, compare per category with code-based checks and a calibrated judge, check cost and latency, inspect the regressions, then canary it on live traffic with online metrics (feedback, task success, escalations) before switching fully. **Follow-up:** "The judge prefers the new model but users don't." The judge may be biased (verbosity, self-preference) or measuring the wrong thing; recalibrate against human labels and online outcomes.

??? question "How do you evaluate a RAG system?"
    Retrieval with recall@k and MRR on questions with known relevant chunks; generation with faithfulness to the retrieved context and correctness against reference answers; end to end with user feedback and resolution rate.

## Summary

Build an evaluation set from real cases and grow it with every failure. Prefer code-based metrics, use LLM judges with specific rubrics and calibration, measure retrieval separately with recall@k and MRR, and run evaluations in CI and on live traffic, tracking cost and latency with quality.
