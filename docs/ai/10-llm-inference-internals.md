---
level: Staff
priority: critical
summary: What happens on the GPU when a model generates text, prefill versus decode, why decoding is memory-bound, sizing the KV cache and concurrency, grouped-query attention, continuous batching, paged and prefix caching, quantisation, speculative decoding and parallelism, with a runnable sizing calculator.
objectives:
  - Explain why prefill is compute-bound and decode is memory-bandwidth-bound
  - Size GPU memory for weights and KV cache and estimate concurrency and throughput
  - Choose among batching, caching, quantisation, speculative decoding and parallelism for a latency or cost goal
prereqs: [ai/01-how-llms-work.md, ai/07-llm-system-design.md]
related: [ai/07-llm-system-design.md, ai/13-ai-system-design-interviews.md, hld/00-foundations/20-operating-at-scale/03-capacity-planning.md]
refs: [paged-attention, orca, gqa-paper, flash-attention, speculative-decoding, distserve, awq, llama3-paper, h100, vllm-docs]
---
# LLM inference internals

[LLM system design](07-llm-system-design.md) treats the model as a service with a latency and a price. This page opens the box: what the GPU actually does, where the limits come from, and how serving engines such as vLLM, SGLang and TensorRT-LLM push them. It matters whenever you self-host open-weight models, and it explains the behaviour of hosted APIs too (why long outputs are slow, why cached prompts are cheap).

## Two phases with different bottlenecks

```mermaid
flowchart LR
    P["prompt: 2,000 tokens"] --> PF["PREFILL: all prompt tokens in parallel, builds the KV cache"]
    PF --> T1["first token (TTFT)"]
    T1 --> D["DECODE: one token per step, reads all weights + KV cache each step"]
    D --> D
    D --> E["end of sequence"]
```

| | Prefill | Decode |
|---|---|---|
| Work | the whole prompt at once, as large matrix multiplications | one new token per sequence per step |
| Bottleneck | **compute** (FLOPs) | **memory bandwidth**: every step reads all model weights and the sequence's KV cache |
| Shows up as | time to first token (TTFT), grows with prompt length | time per output token (TPOT) |
| Helped by | faster GPUs, prefix caching, chunked prefill | **batching**, smaller weights (quantisation), speculative decoding |

The key fact: in decode, the GPU reads **every weight** to produce **one token per sequence**. At batch size 1 it spends most of its time waiting for memory. Serving many sequences in the same step reads the weights once for all of them, which is why batching raises throughput so much.

## The KV cache

Attention needs the keys and values of all previous tokens. Recomputing them each step would be quadratic, so engines store them: the **KV cache**. Its size per token is:

`2 (K and V) × layers × KV heads × head dimension × bytes per value`

**Grouped-query attention (GQA)** shares each key/value head among several query heads. Llama 3 8B has 32 query heads but only **8 KV heads**, so its cache is four times smaller than with full multi-head attention. Cache size, not compute, usually limits how many requests a GPU can serve at once.

```java title="KvCacheSizing.java"
public class KvCacheSizing {
    record Model(String name, double paramsB, int layers, int kvHeads, int headDim) {
        double weightGB(double bytesPerParam) { return paramsB * bytesPerParam; }
        double kvBytesPerToken(double bytes) { return 2.0 * layers * kvHeads * headDim * bytes; }
    }

    public static void main(String[] args) {
        // Shapes from the Llama 3 paper: 8B = 32 layers, 8 KV heads; 70B = 80 layers, 8 KV heads; head dim 128
        Model gqa8b = new Model("8B, GQA (8 KV heads)", 8, 32, 8, 128);
        Model mha8b = new Model("8B, if full MHA (32)", 8, 32, 32, 128);
        Model gqa70b = new Model("70B, GQA (8 KV heads)", 70, 80, 8, 128);
        double gpuGB = 80, bandwidthTBs = 3.35;   // H100 SXM: 80 GB HBM3, 3.35 TB/s

        System.out.println("KV cache per token (16-bit values)");
        for (Model m : new Model[]{gqa8b, mha8b, gqa70b})
            System.out.printf("  %-22s %4.0f KiB%n", m.name(), m.kvBytesPerToken(2) / 1024);

        System.out.println("\nConcurrent sequences on one 80 GB GPU (10% reserved for activations)");
        System.out.println("  model                       weights   free     @4k ctx  @32k ctx");
        for (Model m : new Model[]{gqa8b, mha8b}) {
            for (double wBytes : new double[]{2, 1}) {
                double free = gpuGB * 0.9 - m.weightGB(wBytes);
                String label = m.name() + (wBytes == 2 ? " fp16" : " fp8");
                System.out.printf("  %-27s %3.0f GB  %4.1f GB  %6d  %7d%n", label, m.weightGB(wBytes), free,
                        (long) (free * 1e9 / (m.kvBytesPerToken(2) * 4096)),
                        (long) (free * 1e9 / (m.kvBytesPerToken(2) * 32768)));
            }
        }

        System.out.println("\nDecode speed upper bound, 8B fp16, 2k-token contexts (memory-bound, ideal bandwidth)");
        System.out.println("  batch   step time   tokens/s per user   tokens/s total");
        for (int batch : new int[]{1, 8, 32, 128}) {
            double bytesPerStep = gqa8b.weightGB(2) * 1e9 + batch * 2048 * gqa8b.kvBytesPerToken(2);
            double stepMs = bytesPerStep / (bandwidthTBs * 1e12) * 1000;
            System.out.printf("  %5d   %6.2f ms   %12.0f   %15.0f%n", batch, stepMs, 1000 / stepMs, batch * 1000 / stepMs);
        }
    }
}
```

```text title="Output"
KV cache per token (16-bit values)
  8B, GQA (8 KV heads)    128 KiB
  8B, if full MHA (32)    512 KiB
  70B, GQA (8 KV heads)   320 KiB

Concurrent sequences on one 80 GB GPU (10% reserved for activations)
  model                       weights   free     @4k ctx  @32k ctx
  8B, GQA (8 KV heads) fp16    16 GB  56.0 GB     104       13
  8B, GQA (8 KV heads) fp8      8 GB  64.0 GB     119       14
  8B, if full MHA (32) fp16    16 GB  56.0 GB      26        3
  8B, if full MHA (32) fp8      8 GB  64.0 GB      29        3

Decode speed upper bound, 8B fp16, 2k-token contexts (memory-bound, ideal bandwidth)
  batch   step time   tokens/s per user   tokens/s total
      1     4.86 ms            206               206
      8     5.42 ms            185              1477
     32     7.34 ms            136              4360
    128    15.03 ms             67              8515
```

What the numbers show:

- **GQA** cuts the cache by 4x, which directly multiplies concurrency.
- **Long contexts are expensive**: at 32k tokens each sequence holds 4 GiB of cache, so an 8B model serves only about 13 of them per GPU in 16 bits.
- **Batching** turns a GPU that writes about 200 tokens per second into one that writes thousands, while each user's speed drops only modestly, until the KV reads dominate. Real engines reach perhaps half to three-quarters of these ideal numbers.
- **Weights in 8 bits** free memory for more cache and halve the bytes read per step.

## Batching: static, continuous and chunked

- **Static batching** waits for a batch, then runs it until the longest sequence finishes; short requests wait for long ones and slots sit empty.
- **Continuous (iteration-level) batching**, introduced by the Orca paper, schedules at every decode step: finished sequences leave and new ones join immediately. All modern engines do this.
- **Chunked prefill** splits a long prompt's prefill into pieces mixed with decode steps, so one 100k-token prompt does not freeze every other user's token stream.
- **Disaggregated prefill and decode** (DistServe, and production systems since) run the two phases on different GPU pools, because they have different bottlenecks and different latency targets (TTFT versus TPOT).

## Memory management and caching

- **PagedAttention** (vLLM) stores the KV cache in fixed-size blocks, like virtual memory pages, instead of one contiguous buffer per sequence sized for the maximum length. Waste falls from large fractions to a few percent, so far more sequences fit.
- **Prefix caching** reuses the KV blocks of an identical prompt prefix (system prompt, tool definitions, a shared document) across requests: the prefill for that part is skipped. Hosted APIs expose the same idea as **prompt caching**, at a discount. Design prompts with the **stable part first** and the variable part last.
- **FlashAttention** computes attention in tiles that stay in fast on-chip memory, avoiding reading and writing the full attention matrix; it speeds up prefill and long contexts without changing results.

## Making each step cheaper

| Technique | Idea | Trade-off |
|---|---|---|
| **Quantisation** (fp8, int8, int4 weights; AWQ, GPTQ) | fewer bytes per weight: less memory, fewer bytes read per decode step | small quality loss, larger at 4 bits; measure on your evals |
| **KV cache quantisation** (fp8) | halve cache size: more concurrency, longer contexts | small quality risk at long contexts |
| **Speculative decoding** | a small draft model (or extra heads) proposes several tokens; the large model verifies them in one pass | same output distribution; speed-up depends on how often drafts are accepted (good for code, predictable text) |
| **Smaller or distilled model** | fewer weights to read | quality; route only easy requests there |

## Parallelism when one GPU is not enough

| Kind | Splits | Use |
|---|---|---|
| **Tensor parallelism** | each layer's matrices across GPUs; they communicate every layer | inside one server with fast links (NVLink); lowers latency for large models |
| **Pipeline parallelism** | consecutive layers on different GPUs | across servers; adds pipeline bubbles |
| **Data parallelism (replicas)** | whole model copies behind a load balancer | scale throughput; simplest |
| **Expert parallelism** | mixture-of-experts layers across GPUs | MoE models: only some experts are active per token |

A 70B model in 16 bits needs about 140 GB for weights alone, so at least two 80 GB GPUs with tensor parallelism, or one GPU with 8-bit or 4-bit weights.

## Metrics for serving

| Metric | Meaning |
|---|---|
| **TTFT** | queueing + prefill; what users feel before anything appears |
| **TPOT / inter-token latency** | decode speed per user; streaming smoothness |
| **Throughput** | total tokens per second per GPU; drives cost |
| **Goodput** | requests per second that meet **both** TTFT and TPOT targets; the honest capacity number |
| KV cache utilisation, preemptions | how close you are to the memory limit |

Raising the batch size raises throughput and lowers cost per token, but raises TPOT. Capacity planning means picking the **largest batch that still meets the latency SLO**.

## Engineering scenario

A team self-hosted an 8B model for a support assistant on four GPUs and saw p99 TTFT of 9 seconds at lunchtime, although GPU compute was only 40% used. The cause: every request carried a 6,000-token system prompt with policies and tool definitions, and long prefills blocked decoding for everyone. They enabled prefix caching (the shared prefix was now computed once), turned on chunked prefill, and moved weights to fp8 to free memory for cache. p99 TTFT fell below 1.5 seconds on the same four GPUs, and the planned purchase of four more was cancelled.

## Common mistakes

- Sizing GPUs by model weights alone and forgetting the KV cache.
- Advertising a long context window without budgeting its cache per concurrent user.
- Measuring throughput without latency targets (goodput).
- Putting the variable part of the prompt first, defeating prefix caching.
- Quantising to 4 bits without running the evaluation set.

## Interview questions

??? question "Why is LLM decoding memory-bound, and what follows from it?"
    Each step reads all weights and the KV cache to produce one token per sequence, so arithmetic per byte is low. Follows: batch many sequences per step, shrink bytes (quantisation, GQA, KV quantisation), and reduce steps (speculative decoding, shorter outputs). **Follow-up:** "Why is prefill different?" It processes all prompt tokens in parallel, so it is compute-bound.

??? question "How much GPU memory does serving a model need?"
    Weights (parameters × bytes per parameter) plus KV cache (2 × layers × KV heads × head dim × bytes, per token, times context length times concurrent sequences) plus activation and framework overhead. For an 8B model in 16 bits: 16 GB of weights and 128 KiB of cache per token.

??? question "What is continuous batching?"
    Scheduling at each decode step instead of per batch: completed sequences leave and new requests join immediately, keeping the GPU full and avoiding head-of-line blocking by long generations.

??? question "How would you cut the cost of a self-hosted model by half?"
    Measure first. Then: prefix caching for shared prompts, fp8 weights and KV cache, larger batches up to the latency SLO, routing easy requests to a smaller model, shorter outputs, and speculative decoding where acceptance is high. Validate quality on the evaluation set after each change.

## Exercises

1. In `KvCacheSizing`, add the 70B model in 8 bits on two GPUs (160 GB). How many 8k-token sequences fit?
2. At what batch size does KV reading take more bytes per step than the weights for 2k-token contexts? What does that imply for long-context serving?

## Summary

Prefill is compute-bound and sets TTFT; decode is memory-bound and sets TPOT, because every step reads all weights and the KV cache. The KV cache (2 × layers × KV heads × head dim × bytes per token) limits concurrency; GQA, paging, prefix caching and quantisation stretch it. Continuous and chunked batching keep GPUs full; speculative decoding cuts steps; tensor, pipeline and data parallelism spread large models. Plan capacity by goodput: the largest batch that still meets latency targets.
