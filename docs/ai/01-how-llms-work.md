---
level: Intermediate
priority: critical
summary: Tokens, embeddings, the transformer and self-attention, pre-training and alignment, autoregressive decoding, temperature and top-p sampling (with a runnable sampler), context windows and why models hallucinate.
objectives:
  - Explain what a token is and why it matters for cost, limits and odd behaviour
  - Describe self-attention and autoregressive generation at a level that predicts latency and failure modes
  - Control output randomness with temperature, top-k and top-p
related: [ai/02-prompt-engineering.md, ai/07-llm-system-design.md, ai/03-embeddings-and-vector-search.md]
refs: [attention-paper, bpe-paper, instructgpt, nucleus-sampling]
---
# How LLMs work

## The one-sentence version

An LLM is a function that takes a sequence of **tokens** and returns a probability for every possible **next token**. Text generation is calling it in a loop: pick a token, append it, repeat.

## Tokens

Models do not read characters or words. A **tokenizer** (usually byte-pair encoding, BPE) splits text into sub-word pieces from a fixed vocabulary of tens of thousands to a few hundred thousand entries. Frequent words are one token, rare words several:

```text
"The cat sat"          -> ["The", " cat", " sat"]            3 tokens
"unbelievability"      -> ["un", "belie", "v", "ability"]    4 tokens (varies by tokenizer)
"ConcurrentHashMap"    -> ["Concurrent", "Hash", "Map"]
```

Why engineers care:

- **Limits and prices are in tokens.** English averages roughly 4 characters per token; code, non-Latin scripts and numbers use more tokens per character.
- **Character-level tasks are hard** (counting letters, reversing strings), because the model never sees letters directly.
- Numbers split into arbitrary chunks, one reason arithmetic is unreliable without tools.

## From tokens to predictions: the transformer

```mermaid
flowchart LR
    T["token ids"] --> E["embedding: each token becomes a vector"]
    E --> P["plus position information"]
    P --> L["N transformer layers: self-attention then feed-forward"]
    L --> O["output: a score for every vocabulary token"]
    O --> S["softmax: probabilities for the next token"]
```

- An **embedding** turns each token id into a vector of a few thousand numbers.
- **Self-attention** lets every token look at every earlier token and decide how much each matters: in "the trophy didn't fit in the suitcase because **it** was too big", attention links "it" to "trophy". Each token produces a query, a key and a value; the weight of token j for token i is the softmax of `query_i · key_j`, and the output is the weighted sum of values. Many **heads** do this in parallel, learning different relationships.
- **Feed-forward** layers transform each position; they hold much of the model's factual "memory".
- Dozens of layers are stacked. Parameters (the learned numbers) range from a few billion to more than a trillion.

Attention compares every token with every other, so its cost grows with the **square** of the sequence length in the prompt-processing phase. That is why long contexts are slow and expensive.

## How models are trained

1. **Pre-training**: predict the next token over trillions of tokens of text and code. The model learns language, facts, reasoning patterns and also errors and biases in the data.
2. **Supervised fine-tuning (SFT)**: train on example conversations so it follows instructions.
3. **Preference tuning**: RLHF (reinforcement learning from human feedback), DPO or similar methods push the model towards answers people prefer: helpful, honest, harmless. Reasoning models are also trained with reinforcement learning on verifiable tasks (maths, code) to think step by step before answering.

The model's knowledge stops at its **training cutoff**. Anything newer, private or changing must come from the prompt ([RAG](04-retrieval-augmented-generation.md), tools).

## Generation and sampling

Generation is **autoregressive**: one token per step, each step running the whole model. Two phases:

- **Prefill**: process the whole prompt at once (parallel, compute-bound). Determines time to first token.
- **Decode**: generate tokens one by one (sequential, memory-bandwidth-bound). Determines tokens per second.

At each step the model gives scores (logits); a **sampler** picks the next token:

- **Temperature** divides the logits before softmax: below 1 sharpens the distribution (more deterministic), above 1 flattens it (more varied). Temperature 0 means always take the most likely token (greedy).
- **Top-k** keeps only the k most likely tokens.
- **Top-p (nucleus)** keeps the smallest set of tokens whose probabilities add up to p.

```java title="Sampling.java"
import java.util.*;

public class Sampling {
    static double[] softmax(double[] logits, double temperature) {
        double max = Arrays.stream(logits).max().orElseThrow(), sum = 0;
        double[] p = new double[logits.length];
        for (int i = 0; i < p.length; i++) { p[i] = Math.exp((logits[i] - max) / temperature); sum += p[i]; }
        for (int i = 0; i < p.length; i++) p[i] /= sum;
        return p;
    }

    /** Indices kept by nucleus (top-p) filtering, most likely first. */
    static List<Integer> topP(double[] probs, double p) {
        Integer[] idx = new Integer[probs.length];
        for (int i = 0; i < idx.length; i++) idx[i] = i;
        Arrays.sort(idx, (a, b) -> Double.compare(probs[b], probs[a]));
        List<Integer> kept = new ArrayList<>();
        double cumulative = 0;
        for (int i : idx) { kept.add(i); cumulative += probs[i]; if (cumulative >= p) break; }
        return kept;
    }

    public static void main(String[] args) {
        String[] next = {"Paris", "the", "a", "located", "France", "banana"};
        double[] logits = {6.0, 3.5, 3.0, 2.5, 2.0, -2.0};   // "The capital of France is ..."

        for (double t : new double[]{0.2, 0.7, 1.0, 1.5}) {
            double[] p = softmax(logits, t);
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < next.length; i++) sb.append(String.format("%s %.3f  ", next[i], p[i]));
            System.out.printf("T=%.1f  %s%n", t, sb.toString().trim());
        }
        double[] p = softmax(logits, 1.0);
        List<String> nucleus = topP(p, 0.95).stream().map(i -> next[i]).toList();
        System.out.println("top-p 0.95 at T=1.0 keeps: " + nucleus);

        Random rng = new Random(7);                          // fixed seed for a reproducible demo
        Map<String, Integer> counts = new TreeMap<>();
        for (int n = 0; n < 1_000; n++) {
            double r = rng.nextDouble(), acc = 0;
            for (int i = 0; i < p.length; i++) { acc += p[i]; if (r < acc) { counts.merge(next[i], 1, Integer::sum); break; } }
        }
        System.out.println("1,000 samples at T=1.0: " + counts);
    }
}
```

```text title="Output"
T=0.2  Paris 1.000  the 0.000  a 0.000  located 0.000  France 0.000  banana 0.000
T=0.7  Paris 0.951  the 0.027  a 0.013  located 0.006  France 0.003  banana 0.000
T=1.0  Paris 0.847  the 0.070  a 0.042  located 0.026  France 0.016  banana 0.000
T=1.5  Paris 0.669  the 0.126  a 0.090  located 0.065  France 0.046  banana 0.003
top-p 0.95 at T=1.0 keeps: [Paris, the, a]
1,000 samples at T=1.0: {France=14, Paris=846, a=41, located=21, the=78}
```

Use low temperature for extraction, classification and code; moderate temperature for writing and brainstorming. Even at temperature 0, outputs may vary slightly between runs because of batching and floating-point non-determinism on GPUs, so do not rely on exact repeatability.

## Context window

The context window is the maximum number of tokens (prompt plus output) the model can attend to. It includes the system prompt, conversation history, retrieved documents, tool results and the answer. Longer is not free: cost and latency grow, and models use information in the middle of very long contexts less reliably than information at the start or end. Put the most important instructions and evidence where they will be used, and retrieve rather than paste everything.

## Why models hallucinate

The model produces the most plausible continuation, not a looked-up fact. When the training data is thin, the question is ambiguous, or the answer is not in the context, a fluent but wrong answer can still be the most likely one. Mitigations are engineering, not hope: ground answers in retrieved sources, ask for citations and check them, let the model say "I don't know", use tools for facts and arithmetic, and evaluate ([evaluation](06-evaluating-llm-systems.md)).

## Interview questions

??? question "Why does a long prompt increase latency even for a short answer?"
    The prefill phase processes every prompt token through every layer, and attention cost grows with sequence length, so time to first token rises with prompt size. Decode speed per token also falls slightly as the KV cache grows. **Follow-up:** "How do you reduce it?" Shorter prompts, retrieving only relevant chunks, and prompt or prefix caching for repeated prefixes.

??? question "What does temperature do?"
    It scales the logits before softmax. Low temperature concentrates probability on the top tokens (consistent, less creative); high temperature spreads it out (more varied, more errors). Temperature 0 is greedy decoding.

??? question "Why can't the model count the r's in strawberry reliably?"
    It sees tokens, not letters; the word may be one or two tokens, and the letter count is not directly represented. Tools (code execution) or spelling the word out first help.

## Summary

LLMs predict the next token with stacked self-attention layers trained on huge text corpora, then tuned to follow instructions. Generation is a loop of prefill then token-by-token decode with sampling controlled by temperature and top-p. Tokens drive cost and limits, context is finite and unevenly used, and hallucination is expected behaviour that engineering must contain.
