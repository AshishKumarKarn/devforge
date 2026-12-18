---
level: Senior
priority: critical
summary: A 20-minute rapid-fire concept round with model answers, two coding drills with runnable Java solutions (filtered top-k vector search with a heap, and structure-aware chunking with overlap), and a prompt to practise with an AI interviewer.
objectives:
  - Answer core AI engineering concept questions in under a minute each
  - Implement retrieval building blocks in an interview coding round
  - Practise mock interviews with an AI interviewer
prereqs: [ai/03-embeddings-and-vector-search.md, ai/04-retrieval-augmented-generation.md]
related: [ai/14-ai-mock-interviews.md, quick-revision/ai/ai.md, ai/13-ai-system-design-interviews.md]
refs: [attention-paper, rag-paper, lora-paper, paged-attention, owasp-llm]
---
# Rapid-fire and coding drills

## Round 1: 20 questions in 20 minutes

Cover the answers, answer aloud in under a minute each, then compare. Mark each **known**, **shaky** or **missed**, and revisit the linked lessons for anything shaky.

??? question "1. What is a token, and why does it matter for cost and limits?"
    A unit of text from the model's tokenizer, often a word piece; English averages roughly three-quarters of a word per token. Prices, context windows, rate limits and latency are all measured in tokens, and other languages and code can use more tokens per word.

??? question "2. Explain self-attention in two sentences."
    Each token builds a query, key and value; it compares its query with every other token's key to get weights, and takes the weighted sum of their values. This lets every position use information from any other position in the context, in parallel.

??? question "3. What do temperature and top-p do?"
    Temperature scales the logits before softmax: low makes output more deterministic, high more varied. Top-p samples only from the smallest set of tokens whose probabilities sum to p, cutting off the unlikely tail.

??? question "4. Why do LLMs hallucinate?"
    They are trained to produce likely text, not true text, and have no built-in signal for "I don't know". Missing, outdated or conflicting knowledge produces fluent guesses. Grounding with retrieval, citations and permission to abstain reduce it.

??? question "5. What is an embedding, and how do you compare two?"
    A vector that represents meaning, so similar texts are close. Compare with cosine similarity (or dot product on normalised vectors).

??? question "6. Why approximate nearest-neighbour search?"
    Exact search compares the query with every vector, which is too slow at millions. ANN indexes (HNSW, IVF, product quantisation) trade a little recall for orders of magnitude faster search.

??? question "7. Walk through a RAG pipeline."
    Ingest: parse, chunk, embed, index with metadata. Query: rewrite if needed, hybrid retrieval (vectors and keywords), rerank, build a prompt with the top chunks, generate an answer with citations, evaluate.

??? question "8. Why hybrid search instead of vectors only?"
    Vectors capture meaning but miss exact terms: error codes, product names, ids. Keyword search (BM25) catches those. Fusing both, for example with reciprocal rank fusion, is more robust.

??? question "9. RAG or fine-tuning?"
    RAG for knowledge that changes, must be cited or is permissioned. Fine-tuning for behaviour, format, style or a narrow task at lower cost and latency. Often both.

??? question "10. What is LoRA?"
    Low-rank adaptation: freeze the base model and train small low-rank matrices added to some layers. Far fewer trainable parameters, cheaper training, and adapters can be swapped per task.

??? question "11. What is the KV cache, and what limits it?"
    Stored keys and values of previous tokens so decoding does not recompute them. Its size per token is 2 × layers × KV heads × head dimension × bytes, so GPU memory limits context length times concurrent sequences.

??? question "12. TTFT versus TPOT?"
    Time to first token: queueing plus prefill of the prompt. Time per output token: the decode loop. Long prompts hurt TTFT, long outputs hurt total time.

??? question "13. How do you evaluate an LLM feature?"
    An evaluation set of representative and tricky cases with expected outcomes; cheap code-based checks first, then model-graded metrics calibrated against human labels; run in CI and on sampled production traffic.

??? question "14. What are the biases of LLM-as-judge?"
    Position bias, preference for longer answers, preference for its own model family's style, and leniency. Mitigate with clear rubrics, swapping order, reference answers and calibration against humans.

??? question "15. What is prompt injection, and what is the indirect kind?"
    Input that makes the model follow attacker instructions. Indirect injection arrives through content the system processes, such as web pages, documents, emails or tool results, rather than from the user.

??? question "16. How do you defend an agent that can take actions?"
    Least-privilege, narrow tools; permission and policy checks in code; treat all model inputs as data; validate outputs; human approval for irreversible actions; budgets; tracing.

??? question "17. Workflow or agent?"
    Workflow when steps are known: predictable, cheaper, testable. Agent when steps cannot be predicted and the task benefits from the model choosing tools.

??? question "18. What is MCP?"
    The Model Context Protocol: an open protocol for connecting AI applications to tools, data and prompts through servers, so one integration works with many clients.

??? question "19. How do you reduce LLM cost by half?"
    Measure per feature; route easy requests to smaller models; cap output length; prompt and response caching; shorter prompts and fewer retrieved chunks; batch offline work; and check quality on the evaluation set after each change.

??? question "20. What is context engineering?"
    Choosing the smallest set of high-signal tokens for each model call: stable cached prefix, just-in-time retrieval, compaction, notes outside the window, subagents, trimmed tool output.

## Round 2: coding drills

AI engineering coding rounds rarely ask you to train models; they ask you to build the plumbing around them. Four common tasks, with solutions you can run.

### Drill 1: top-k vector search with a metadata filter

**Task** (25 minutes): "Given documents with embeddings and a `tenant` field, return the k most similar documents for a query vector, only from the caller's tenant. Do it in O(n log k)."

Talk through: normalise vectors once so cosine is a dot product; filter **before** scoring (and in a real index, filtering inside the index search, or results may be empty after filtering); keep a **min-heap** of size k so the smallest of the current top k is evicted.

```java title="TopKSearch.java"
import java.util.*;

public class TopKSearch {
    record Doc(String id, String tenant, float[] vec) {}
    record Hit(String id, double score) {}

    static float[] normalise(float[] v) {
        double n = 0; for (float x : v) n += x * x;
        n = Math.sqrt(n);
        float[] out = new float[v.length];
        for (int i = 0; i < v.length; i++) out[i] = (float) (v[i] / n);
        return out;
    }

    static double dot(float[] a, float[] b) { double s = 0; for (int i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

    static List<Hit> topK(List<Doc> docs, float[] query, String tenant, int k) {
        float[] q = normalise(query);
        PriorityQueue<Hit> heap = new PriorityQueue<>(Comparator.comparingDouble(Hit::score)); // min-heap
        for (Doc d : docs) {
            if (!d.tenant().equals(tenant)) continue;          // permission filter first
            double s = dot(q, d.vec());                        // vectors stored normalised
            if (heap.size() < k) heap.add(new Hit(d.id(), s));
            else if (s > heap.peek().score()) { heap.poll(); heap.add(new Hit(d.id(), s)); }
        }
        List<Hit> out = new ArrayList<>(heap);
        out.sort(Comparator.comparingDouble(Hit::score).reversed());
        return out;
    }

    public static void main(String[] args) {
        List<Doc> docs = new ArrayList<>();
        String[][] data = {
            {"refund-policy", "acme", "0.9,0.1,0.0"}, {"shipping-faq", "acme", "0.2,0.9,0.1"},
            {"refund-howto", "acme", "0.8,0.3,0.1"}, {"globex-refunds", "globex", "1.0,0.2,0.0"},
            {"warranty", "acme", "0.5,0.2,0.8"},     {"returns-label", "acme", "0.7,0.6,0.0"}};
        for (String[] r : data) {
            String[] p = r[2].split(",");
            float[] v = {Float.parseFloat(p[0]), Float.parseFloat(p[1]), Float.parseFloat(p[2])};
            docs.add(new Doc(r[0], r[1], normalise(v)));
        }
        float[] query = {1.0f, 0.2f, 0.0f};   // "how do I get a refund?"
        for (Hit h : topK(docs, query, "acme", 3)) System.out.printf("%-14s %.3f%n", h.id(), h.score());
        System.out.println("globex-refunds is the closest vector overall, but belongs to another tenant");
    }
}
```

```text title="Output"
refund-policy  0.996
refund-howto   0.980
returns-label  0.872
globex-refunds is the closest vector overall, but belongs to another tenant
```

Follow-ups to expect: "What if there are 100 million vectors?" (ANN index such as HNSW, sharded by tenant or with filtered search); "What if one tenant is tiny?" (exact search on its subset is fast and has perfect recall); "How do you add keyword search?" (score with BM25 separately and fuse with reciprocal rank fusion).

### Drill 2: structure-aware chunking with overlap

**Task** (25 minutes): "Split a document into chunks of at most N words with some overlap, but never split a heading from its first paragraph, and keep numbered steps together when possible."

The insight interviewers look for: chunk on **structure** (sections, paragraphs, lists) first and on size second, and repeat the **section heading** in every chunk so each chunk makes sense alone. This is exactly the bug in [Mock 3](14-ai-mock-interviews.md#mock-3-debugging-a-rag-quality-drop-30-minutes-troubleshooting).

```java title="Chunker.java"
import java.util.*;

public class Chunker {
    static int words(String s) { return s.isBlank() ? 0 : s.trim().split("\\s+").length; }

    /** Splits on blank lines into blocks, packs blocks into chunks <= maxWords, prefixes each chunk with its heading. */
    static List<String> chunk(String doc, int maxWords, int overlapBlocks) {
        List<String> chunks = new ArrayList<>();
        String heading = "";
        List<String> current = new ArrayList<>();
        int size = 0;
        for (String block : doc.split("\\n\\s*\\n")) {
            block = block.strip();
            if (block.startsWith("#")) {                       // new section: flush, remember the heading
                if (!current.isEmpty()) chunks.add(heading + "\n" + String.join("\n", current));
                int nl = block.indexOf('\n');
                heading = nl < 0 ? block : block.substring(0, nl);
                current = new ArrayList<>(); size = 0;
                if (nl < 0) continue;
                block = block.substring(nl + 1).strip();       // text right under the heading is a normal block
            }
            int w = words(block);
            if (size + w > maxWords && !current.isEmpty()) {
                chunks.add(heading + "\n" + String.join("\n", current));
                List<String> keep = new ArrayList<>(current.subList(Math.max(0, current.size() - overlapBlocks), current.size()));
                int keepWords = keep.stream().mapToInt(Chunker::words).sum();
                if (keepWords + w > maxWords) { keep.clear(); keepWords = 0; }   // overlap only if it still fits
                current = keep; size = keepWords;
            }
            current.add(block); size += w;   // a single block larger than maxWords stays whole: never cut a list or table
        }
        if (!current.isEmpty()) chunks.add(heading + "\n" + String.join("\n", current));
        return chunks;
    }

    public static void main(String[] args) {
        String doc = """
            # Refunds
            Customers can request a refund within 30 days of delivery.

            Refunds go back to the original payment method within 5 working days.

            # Requesting a refund
            1. Open Orders and choose the order.
            2. Select Request refund and pick a reason.
            3. Print the return label and attach it to the parcel.
            4. Drop the parcel at any partner location.

            Refunds above 500 EUR need approval from a team lead.

            Damaged items do not need to be returned; upload a photo instead.

            Gift cards and vouchers cannot be refunded.
            """;
        List<String> chunks = chunk(doc, 25, 1);
        for (int i = 0; i < chunks.size(); i++)
            System.out.printf("--- chunk %d (%d words + heading)%n%s%n", i + 1,
                    words(chunks.get(i).substring(chunks.get(i).indexOf('\n') + 1)), chunks.get(i));
    }
}
```

```text title="Output"
--- chunk 1 (22 words + heading)
# Refunds
Customers can request a refund within 30 days of delivery.
Refunds go back to the original payment method within 5 working days.
--- chunk 2 (34 words + heading)
# Requesting a refund
1. Open Orders and choose the order.
2. Select Request refund and pick a reason.
3. Print the return label and attach it to the parcel.
4. Drop the parcel at any partner location.
--- chunk 3 (22 words + heading)
# Requesting a refund
Refunds above 500 EUR need approval from a team lead.
Damaged items do not need to be returned; upload a photo instead.
--- chunk 4 (19 words + heading)
# Requesting a refund
Damaged items do not need to be returned; upload a photo instead.
Gift cards and vouchers cannot be refunded.
```

Every chunk carries its heading; the numbered steps stay together even though they exceed the limit on their own; and the overlap repeats the previous block (the damaged-items rule) when it fits, so context is not lost at the boundary. Overlap is skipped when repeating a block would break the size limit. Follow-ups: "How would you handle tables?" (keep a table as one block, or convert rows to sentences that repeat the column headers); "How do you choose the size?" (evaluate retrieval recall on real questions for several sizes; there is no universal best).

### Drill 3: parse a streamed response

**Task** (25 minutes): "The model API streams Server-Sent Events. Rebuild the text and any tool call arguments. Network reads can split an event anywhere."

```mermaid
sequenceDiagram
    participant API as Model API
    participant P as Your parser
    participant UI as Browser
    API-->>P: message start
    API-->>P: content block start, index 0, text
    API-->>P: text delta, Checking order
    P-->>UI: render text as it arrives
    API-->>P: content block start, index 1, tool use get_order
    API-->>P: input json delta, partial arguments
    Note over P: buffer tool arguments, they are not valid JSON until the block stops
    API-->>P: message delta, stop reason tool use
    API-->>P: message stop
    P->>P: parse complete arguments, validate, then run the tool
```

Talk through: buffer bytes until a blank line ends an event; route deltas by block **index**; text can be shown immediately, but tool arguments are only parseable once the block is complete. In production use the SDK's streaming helpers and a JSON library; the event names below are the Anthropic Messages API stream events.

```java title="SseStreamParser.java"
import java.util.*;
import java.util.regex.*;

/** Drill: rebuild text and tool calls from a streamed model response whose bytes arrive in arbitrary network chunks. */
public class SseStreamParser {
    private final StringBuilder buffer = new StringBuilder();
    private final Map<Integer, StringBuilder> blocks = new TreeMap<>();
    private final Map<Integer, String> blockKind = new TreeMap<>();
    private String stopReason = "(none)";
    private static final Pattern FIELD = Pattern.compile("\"(type|text|partial_json|stop_reason|name)\":\"((?:[^\"\\\\]|\\\\.)*)\"");
    private static final Pattern INDEX = Pattern.compile("\"index\":(\\d+)");

    /** Network chunks can split a line, or an event, anywhere. Only complete events (ending in a blank line) are parsed. */
    void feed(String chunk) {
        buffer.append(chunk);
        int end;
        while ((end = buffer.indexOf("\n\n")) >= 0) {
            String event = buffer.substring(0, end);
            buffer.delete(0, end + 2);
            for (String line : event.split("\n")) if (line.startsWith("data: ")) onData(line.substring(6));
        }
    }

    private void onData(String json) {
        Map<String, String> f = new LinkedHashMap<>();
        Matcher m = FIELD.matcher(json);
        while (m.find()) f.putIfAbsent(m.group(1) + (f.containsKey(m.group(1)) ? "2" : ""), unescape(m.group(2)));
        Matcher im = INDEX.matcher(json);
        int index = im.find() ? Integer.parseInt(im.group(1)) : -1;
        switch (f.getOrDefault("type", "")) {
            case "content_block_start" -> {
                blocks.put(index, new StringBuilder());
                blockKind.put(index, "tool_use".equals(f.get("type2")) ? "tool " + f.get("name") : "text");
            }
            case "content_block_delta" -> blocks.get(index).append(f.containsKey("text") ? f.get("text") : f.getOrDefault("partial_json", ""));
            case "message_delta" -> stopReason = f.getOrDefault("stop_reason", stopReason);
            default -> { }   // message_start, content_block_stop, ping, message_stop
        }
    }

    private static String unescape(String s) { return s.replace("\\\"", "\"").replace("\\n", "\n").replace("\\\\", "\\"); }

    public static void main(String[] args) {
        String wire = """
            event: message_start
            data: {"type":"message_start","message":{"id":"msg_1","role":"assistant"}}

            event: content_block_start
            data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}

            event: content_block_delta
            data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Checking order "}}

            event: content_block_delta
            data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"A-1001 now."}}

            event: content_block_stop
            data: {"type":"content_block_stop","index":0}

            event: content_block_start
            data: {"type":"content_block_start","index":1,"content_block":{"type":"tool_use","id":"toolu_1","name":"get_order","input":{}}}

            event: content_block_delta
            data: {"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"{\\"order_id\\": "}}

            event: content_block_delta
            data: {"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"\\"A-1001\\"}"}}

            event: message_delta
            data: {"type":"message_delta","delta":{"stop_reason":"tool_use"}}

            event: message_stop
            data: {"type":"message_stop"}

            """;
        SseStreamParser p = new SseStreamParser();
        Random rnd = new Random(1);
        int chunks = 0;
        for (int i = 0; i < wire.length(); ) {          // deliver in random 1 to 40 character pieces, like a real socket
            int n = 1 + rnd.nextInt(40);
            p.feed(wire.substring(i, Math.min(wire.length(), i + n)));
            i += n; chunks++;
        }
        System.out.println("network chunks: " + chunks);
        p.blocks.forEach((i, b) -> System.out.println("block " + i + " [" + p.blockKind.get(i) + "]: " + b));
        System.out.println("stop reason: " + p.stopReason);
    }
}
```

```text title="Output"
network chunks: 48
block 0 [text]: Checking order A-1001 now.
block 1 [tool get_order]: {"order_id": "A-1001"}
stop reason: tool_use
```

### Drill 4: retries with backoff and jitter

**Task** (15 minutes): "Wrap a model call so overload and rate-limit errors are retried safely."

Talk through: retry only retryable statuses (a 400 will fail the same way forever); exponential growth with a cap; **full jitter** so thousands of clients that failed together do not retry together; honour `retry-after`; a total attempt limit. Official SDKs already retry a couple of times by default, so do not stack another loop on top without accounting for it.

```java title="RetryWithBackoff.java"
import java.util.*;
import java.util.function.IntFunction;

/** Drill: retry a model call on 429 and 5xx with capped exponential backoff, full jitter, and the server's retry-after. */
public class RetryWithBackoff {
    record Response(int status, OptionalLong retryAfterMs, String body) {}

    static final Set<Integer> RETRYABLE = Set.of(408, 429, 500, 502, 503, 529);

    static Response call(IntFunction<Response> attemptFn, int maxAttempts, long baseMs, long capMs, Random rnd, List<String> log) {
        for (int attempt = 1; ; attempt++) {
            Response r = attemptFn.apply(attempt);
            if (r.status() < 400) return r;
            if (!RETRYABLE.contains(r.status()) || attempt == maxAttempts) {
                log.add("attempt " + attempt + ": " + r.status() + ", giving up");
                return r;                               // 400 (bad request) or 401 will not get better by waiting
            }
            long backoff = (long) (rnd.nextDouble() * Math.min(capMs, baseMs << (attempt - 1)));   // full jitter spreads synchronised clients
            long wait = Math.max(backoff, r.retryAfterMs().orElse(0));                            // never retry earlier than the server asked
            log.add("attempt " + attempt + ": " + r.status() + ", waiting " + wait + " ms");
        }
    }

    public static void main(String[] args) {
        Random rnd = new Random(9);
        List<String> log = new ArrayList<>();
        Response ok = call(a -> switch (a) {
            case 1 -> new Response(529, OptionalLong.empty(), "overloaded");
            case 2 -> new Response(429, OptionalLong.of(2_000), "rate limited");
            case 3 -> new Response(503, OptionalLong.empty(), "unavailable");
            default -> new Response(200, OptionalLong.empty(), "answer");
        }, 5, 500, 8_000, rnd, log);
        log.forEach(System.out::println);
        System.out.println("result: " + ok.status() + " " + ok.body());

        log.clear();
        Response bad = call(a -> new Response(400, OptionalLong.empty(), "max_tokens too large"), 5, 500, 8_000, rnd, log);
        log.forEach(System.out::println);
        System.out.println("result: " + bad.status() + " " + bad.body());
    }
}
```

```text title="Output"
attempt 1: 529, waiting 365 ms
attempt 2: 429, waiting 2000 ms
attempt 3: 503, waiting 1540 ms
result: 200 answer
attempt 1: 400, giving up
result: 400 max_tokens too large
```

## Practise with an AI interviewer

Paste this into any capable chat assistant to run a mock. Replace the bracketed parts.

```text
You are a senior interviewer at a technology company running a 45-minute
[AI system design] interview for a [staff] engineer.

Problem: [Design an AI assistant that reviews pull requests and posts comments.]

Rules:
- Give me only the one-line problem first. Reveal requirements (scale, latency,
  constraints, data, cost limits) only when I ask a question that would uncover them.
- Ask one question at a time. Push back on vague answers and ask for numbers.
- Around minute 30, ask two deep-dive follow-ups on evaluation and safety.
- Do not give me hints or the answer.
- When I say "end", score me 1-4 on: problem framing, estimation, simplicity,
  quality and evaluation, safety and permissions, operations, communication.
  For each, quote what I said that justified the score and what a strong answer
  would have included. Then list the three most important improvements.
```

Practise one mock from [AI mock interviews](14-ai-mock-interviews.md) with it, then a new problem of your own choice: the real interview will not be one you prepared.

## Summary

Drill concepts aloud until each answer takes under a minute; coding rounds test the plumbing (filtered top-k with a heap, structure-aware chunking), with follow-ups about scale and evaluation. Practise full mocks with a partner or an AI interviewer that hides requirements, pushes for numbers and scores you on the rubric.
