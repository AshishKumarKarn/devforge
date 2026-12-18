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

## Build it: the data pipeline and the numbers

Most fine-tuning projects succeed or fail on the dataset, and on whether anyone measured the result against the prompting baseline.

```mermaid
sequenceDiagram
    autonumber
    participant L as Production logs
    participant P as Data pipeline
    participant H as Human reviewers
    participant T as Training job
    participant E as Evaluation
    L->>P: candidate input and output pairs
    Note over P: drop empty and duplicate rows, scrub or drop personal data
    P->>H: sample for review
    H-->>P: corrections and rejections
    P->>P: stable hash split into train and held-out eval
    P->>T: train JSONL, version tag
    Note over T: LoRA adapter on a frozen base model
    T-->>E: adapter
    E->>E: same eval set as the prompted baseline, plus safety and general-skill checks
    alt beats baseline with no regressions
        E-->>P: promote adapter with dataset and base model versions
    else no clear gain
        E-->>P: keep prompting or RAG, record why
    end
```

- Step 5 uses a **hash of the normalised input**, not a random shuffle, so an example never hops between train and eval when the dataset is rebuilt; otherwise eval scores quietly inflate.
- Steps 9 to 11: the comparison is against the best **prompted** system, not against the untuned model. Many projects stop here because prompting plus retrieval was already as good.

```java title="FineTuneData.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.regex.Pattern;

/** The unglamorous 80% of fine-tuning: clean, de-duplicate, scrub, split, size, and cost the dataset before any GPU is booked. */
public class FineTuneData {
    record Example(String input, String output) {}

    static final Pattern PII = Pattern.compile("[\\w.+-]+@[\\w-]+\\.[\\w.]+|\\b\\d{10}\\b");

    static String normalise(String s) { return s.toLowerCase().replaceAll("[^a-z0-9 ]", "").replaceAll("\\s+", " ").strip(); }

    static long stableHash(String s) {      // the same example always lands in the same split, run after run
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
            long h = 0; for (int i = 0; i < 8; i++) h = (h << 8) | (d[i] & 0xff);
            return h & Long.MAX_VALUE;
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    static String json(String s) { return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\""; }

    static String toJsonl(Example e) {      // the chat format most fine-tuning APIs accept
        return "{\"messages\":[{\"role\":\"user\",\"content\":" + json(e.input()) + "},{\"role\":\"assistant\",\"content\":" + json(e.output()) + "}]}";
    }

    static int tokens(String s) { return Math.max(1, s.length() / 4); }   // rough rule: about 4 characters per English token

    /** LoRA adds B (d_out x r) and A (r x d_in) beside each adapted matrix. */
    static long loraParams(int layers, int dModel, int dKv, int dFfn, int rank, boolean includeMlp) {
        long attention = 2L * rank * (dModel + dModel) + 2L * rank * (dModel + dKv); // q and o are d x d; k and v are d x d_kv (grouped-query attention)
        long mlp = includeMlp ? 3L * rank * (dModel + dFfn) : 0;                     // gate, up, down
        return layers * (attention + mlp);
    }

    public static void main(String[] args) {
        List<Example> raw = List.of(
            new Example("Refund for order A-1?", "Refunds go to the original payment method within 5 business days."),
            new Example("refund for order A-1 ??", "Refunds go to the original payment method within 5 business days."),
            new Example("Change my email to asha@example.com", "Done. Your email is updated."),
            new Example("Where is my parcel?", ""),
            new Example("Do you ship to Pune?", "Yes, we ship across India; Pune orders arrive in 2 to 4 days."),
            new Example("Can I cancel after dispatch?", "Not after dispatch, but you can return it within 10 days of delivery."),
            new Example("Is COD available?", "Cash on delivery is available for orders under 5,000 rupees."),
            new Example("How do I reset my password?", "Use Forgot password on the sign-in page; the link is valid for 30 minutes."));

        Map<String, Integer> dropped = new TreeMap<>();
        Set<String> seen = new HashSet<>();
        List<Example> clean = new ArrayList<>();
        for (Example e : raw) {
            String reason = null;
            if (e.output().isBlank()) reason = "empty output";
            else if (PII.matcher(e.input() + " " + e.output()).find()) reason = "personal data";
            else if (!seen.add(normalise(e.input()))) reason = "duplicate";
            if (reason != null) dropped.merge(reason, 1, Integer::sum); else clean.add(e);
        }
        List<Example> train = new ArrayList<>(), eval = new ArrayList<>();
        for (Example e : clean) (stableHash(normalise(e.input())) % 100 < 30 ? eval : train).add(e);

        System.out.println("raw " + raw.size() + ", clean " + clean.size() + ", dropped " + dropped);
        System.out.println("train " + train.size() + ", eval " + eval.size());
        System.out.println("first JSONL line: " + toJsonl(train.get(0)));

        // Sizing for a realistic run: 20,000 examples of about 300 tokens, 3 epochs.
        long trainingTokens = 20_000L * 300 * 3;
        double pricePerMillion = 8.0;   // illustrative training price per million tokens; check your provider
        System.out.printf("training tokens %,d, estimated cost %.0f%n", trainingTokens, trainingTokens / 1e6 * pricePerMillion);

        // An 8B model shaped like Llama 3 8B: 32 layers, d_model 4096, key/value width 1024, MLP width 14336.
        for (int r : new int[] {8, 16, 64}) {
            long attnOnly = loraParams(32, 4096, 1024, 14336, r, false), all = loraParams(32, 4096, 1024, 14336, r, true);
            System.out.printf("rank %2d: attention-only %,11d params (%.2f%% of 8B), +MLP %,11d (%.2f%%), adapter %4.0f MB in fp16%n",
                r, attnOnly, attnOnly / 8e9 * 100, all, all / 8e9 * 100, all * 2 / 1e6);
        }
    }
}
```

```text title="Output"
raw 8, clean 5, dropped {duplicate=1, empty output=1, personal data=1}
train 4, eval 1
first JSONL line: {"messages":[{"role":"user","content":"Refund for order A-1?"},{"role":"assistant","content":"Refunds go to the original payment method within 5 business days."}]}
training tokens 18,000,000, estimated cost 144
rank  8: attention-only   6,815,744 params (0.09% of 8B), +MLP  20,971,520 (0.26%), adapter   42 MB in fp16
rank 16: attention-only  13,631,488 params (0.17% of 8B), +MLP  41,943,040 (0.52%), adapter   84 MB in fp16
rank 64: attention-only  54,525,952 params (0.68% of 8B), +MLP 167,772,160 (2.10%), adapter  336 MB in fp16
```

Read the numbers: even rank 64 across every projection trains about 2% of the weights, and the adapter is a few hundred megabytes, which is why one base model can serve many adapters. The cost line is the other point: a dataset-sized training run is cheap next to the engineering time spent building and reviewing the data.

## Interview questions

??? question "Product wants the support bot to know our 2,000 help articles. Fine-tune or RAG?"
    RAG: the knowledge changes, answers need citations, and access may differ per user; fine-tuning would bake in a snapshot, hallucinate details it half-learned and need retraining on every edit. Fine-tuning could later improve tone or citation behaviour. **Follow-up:** "When would you fine-tune?" When prompting cannot achieve a consistent behaviour, or to distil a high-volume task into a smaller, cheaper model.

??? question "What is LoRA?"
    A parameter-efficient method that freezes the base model and trains small low-rank matrices added to selected layers, reducing trainable parameters by orders of magnitude and producing small, swappable adapters.

## Summary

Use retrieval for knowledge and fine-tuning for behaviour, format, cost and latency. Start with prompting and an evaluation set, add RAG for missing knowledge, fine-tune or distil when behaviour or economics require it, and use LoRA-style methods to make fine-tuning cheap, with versioned data and the same evaluations throughout.
