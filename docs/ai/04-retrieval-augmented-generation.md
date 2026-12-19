---
level: Senior
priority: critical
summary: The RAG pipeline end to end, chunking, hybrid retrieval with reciprocal rank fusion (runnable), reranking, query rewriting, grounding and citations, typical failure modes and how to evaluate retrieval.
objectives:
  - Design an ingestion and query pipeline for retrieval-augmented generation
  - Combine keyword and vector retrieval and rerank the results
  - Diagnose whether a bad answer is a retrieval or a generation problem
related: [ai/03-embeddings-and-vector-search.md, ai/06-evaluating-llm-systems.md, hld/14-famous-system-designs/search-engine.md]
refs: [rag-paper, rrf-paper, lost-in-middle, claude-citations, anthropic-java-sdk]
---
# Retrieval-augmented generation

## Why it matters

The model does not know your documents, your customers or anything after its training cutoff. **RAG** retrieves relevant passages at question time and puts them in the prompt, so the model answers from evidence you control. It is the default architecture for "chat with our documentation", support assistants and internal knowledge search.

## The pipeline

```mermaid
flowchart LR
    subgraph Ingest["ingestion (offline)"]
        D["documents"] --> X["extract text, clean"]
        X --> C["chunk with metadata"]
        C --> EM["embed"]
        EM --> VI[("vector index")]
        C --> KI[("keyword index")]
    end
    subgraph Query["query (online)"]
        Q["question"] --> QR["rewrite query"]
        QR --> H["hybrid retrieve: top 50"]
        H --> RR["rerank: top 5"]
        RR --> G["generate answer with citations"]
    end
    VI --> H
    KI --> H
```

## Chunking

Documents are split into chunks that are embedded and retrieved individually.

- **Size**: a few hundred tokens is a common starting point. Too small loses context ("it" refers to what?); too large dilutes the embedding and wastes context.
- **Boundaries**: split on structure (headings, paragraphs, code blocks), not every N characters; keep tables and code intact.
- **Overlap** of 10 to 20% avoids cutting a fact in half.
- **Metadata**: source, title, section path, date, tenant, permissions. Prepending the document title and section headings to each chunk's text before embedding helps a lot.

## Retrieval

**Hybrid retrieval** runs keyword search (BM25, good at exact terms, codes and names) and vector search (good at meaning) and merges the lists. **Reciprocal rank fusion (RRF)** merges by rank, so you do not need to calibrate incompatible scores: each document scores `Σ 1 / (k + rank)` over the lists it appears in, with k usually 60.

```java title="ReciprocalRankFusion.java"
import java.util.*;

public class ReciprocalRankFusion {
    static List<Map.Entry<String, Double>> fuse(int k, List<List<String>> rankings) {
        Map<String, Double> score = new HashMap<>();
        for (List<String> ranking : rankings)
            for (int r = 0; r < ranking.size(); r++)
                score.merge(ranking.get(r), 1.0 / (k + r + 1), Double::sum);
        List<Map.Entry<String, Double>> out = new ArrayList<>(score.entrySet());
        out.sort(Map.Entry.<String, Double>comparingByValue().reversed().thenComparing(Map.Entry.comparingByKey()));
        return out;
    }

    public static void main(String[] args) {
        // query: "error E1042 when refunding a card payment"
        List<String> keyword = List.of("errors/E1042", "refunds/limits", "cards/declines", "api/changelog");
        List<String> vector  = List.of("refunds/how-to", "refunds/limits", "cards/chargebacks", "errors/E1042");
        int rank = 1;
        for (var e : fuse(60, List.of(keyword, vector)))
            System.out.printf("%d. %-18s %.5f%n", rank++, e.getKey(), e.getValue());
    }
}
```

```text title="Output"
1. refunds/limits     0.03226
2. errors/E1042       0.03202
3. refunds/how-to     0.01639
4. cards/chargebacks  0.01587
5. cards/declines     0.01587
6. api/changelog      0.01563
```

Documents found by both retrievers rise to the top; the exact error code page, found by keywords, is not lost even though the vector search ranked it low.

### Reranking

A **cross-encoder reranker** reads the query and each candidate together and scores relevance much more accurately than embedding similarity, but is too slow for millions of documents. Retrieve broadly (top 50 to 100 cheaply), rerank to the best 5 to 10, and put only those in the prompt.

### Query transformation

- **Rewrite** conversational questions into standalone queries ("what about for business accounts?" becomes "refund time for business accounts").
- **Decompose** multi-part questions into several searches.
- **Hypothetical answer embedding** (HyDE): embed a drafted answer instead of the question, since answers look more like documents than questions do.

## Generation and grounding

```text
Answer the question using only the sources below. Cite sources as [n] after each claim.
If the sources do not contain the answer, say you could not find it.

<sources>
[1] refunds/limits: Refunds to cards take up to 5 business days ...
[2] errors/E1042: E1042 means the refund exceeds the original captured amount ...
</sources>

<question>Why do I get E1042 when refunding?</question>
```

- Ask for **citations**, then verify them in code (each cited id exists; optionally check that the cited passage supports the claim).
- Order evidence deliberately: models use the beginning and end of long contexts better than the middle.
- Enforce **permissions at retrieval time**: filter by the user's tenant and access rights before anything reaches the prompt. The model cannot be trusted to keep secrets it has been shown.

### Build it: the whole pipeline in one file

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant App as RAG service
    participant IX as Index
    participant M as Model
    Note over App,IX: offline, documents are chunked with overlap, embedded and stored with their access group
    U->>App: question with the user's identity
    App->>IX: similar chunks, only groups the user belongs to
    IX-->>App: top k chunks with document ids
    App->>App: number the sources and build the prompt
    App->>M: instructions, numbered sources, question
    M-->>App: answer with citations
    App->>App: every cited number must exist, weak support goes to review
    App-->>U: answer with links to the cited documents
```

- Step 2 carries the **user's identity**, not the service's: the finance chunk below is invisible to a support agent because it is never retrieved, not because the model is told to keep it secret.
- Step 4 numbers the sources so citations can be checked mechanically in step 7.

```java title="RagPipeline.java"
import java.util.*;
import java.util.function.Function;
import java.util.regex.*;
import java.util.stream.*;

/** RAG end to end in one file: chunk, embed, index with permissions, retrieve, assemble a cited prompt, verify citations. */
public class RagPipeline {
    record Document(String id, String group, String text) {}
    record Chunk(String docId, int seq, String group, String text, double[] vec) {}

    // ---- Ingestion ----
    static List<String> chunk(String text, int maxWords, int overlapWords) {
        String[] w = text.split("\\s+");
        List<String> out = new ArrayList<>();
        for (int start = 0; start < w.length; start += maxWords - overlapWords) {
            out.add(String.join(" ", Arrays.copyOfRange(w, start, Math.min(w.length, start + maxWords))));
            if (start + maxWords >= w.length) break;
        }
        return out;
    }

    /** Stand-in embedding: hashed bag of words. Swap for a real embedding model; the pipeline does not change. */
    static double[] embed(String text) {
        double[] v = new double[256];
        for (String t : text.toLowerCase().split("[^a-z0-9]+"))
            if (t.length() > 2) v[Math.floorMod(t.hashCode(), v.length)] += 1;
        double n = Math.sqrt(Arrays.stream(v).map(x -> x * x).sum());
        for (int i = 0; i < v.length; i++) v[i] = n == 0 ? 0 : v[i] / n;
        return v;
    }

    final List<Chunk> index = new ArrayList<>();

    void ingest(Document d) {
        List<String> parts = chunk(d.text(), 24, 6);
        for (int i = 0; i < parts.size(); i++) index.add(new Chunk(d.id(), i, d.group(), parts.get(i), embed(parts.get(i))));
    }

    // ---- Query ----
    List<Chunk> retrieve(String question, Set<String> userGroups, int k) {
        double[] q = embed(question);
        return index.stream()
            .filter(c -> userGroups.contains(c.group()))          // permission filter BEFORE ranking: unseen text cannot leak
            .sorted(Comparator.comparingDouble((Chunk c) -> -dot(q, c.vec())))
            .limit(k).toList();
    }

    static double dot(double[] a, double[] b) { double s = 0; for (int i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }

    static String prompt(String question, List<Chunk> sources) {
        StringBuilder sb = new StringBuilder("""
            Answer using only the sources. Cite each claim as [n]. If the sources do not contain the answer, say so.
            <sources>
            """);
        for (int i = 0; i < sources.size(); i++)
            sb.append("[").append(i + 1).append("] ").append(sources.get(i).docId()).append(": ").append(sources.get(i).text()).append("\n");
        return sb.append("</sources>\n<question>").append(question).append("</question>").toString();
    }

    static List<String> verifyCitations(String answer, int sourceCount) {
        List<String> problems = new ArrayList<>();
        Matcher m = Pattern.compile("\\[(\\d+)]").matcher(answer);
        Set<Integer> cited = new TreeSet<>();
        while (m.find()) cited.add(Integer.parseInt(m.group(1)));
        if (cited.isEmpty()) problems.add("no citations");
        cited.stream().filter(n -> n < 1 || n > sourceCount).forEach(n -> problems.add("cites missing source [" + n + "]"));
        return problems;
    }

    public static void main(String[] args) {
        RagPipeline rag = new RagPipeline();
        rag.ingest(new Document("refunds/limits", "support",
            "Refunds to cards take up to 5 business days. Refunds to wallets are instant. A refund cannot exceed the captured amount of the original payment, and partial refunds are allowed."));
        rag.ingest(new Document("errors/E1042", "support",
            "Error E1042 means the refund amount exceeds the original captured amount. Check earlier partial refunds before retrying."));
        rag.ingest(new Document("finance/margins", "finance",
            "Refund fraud losses this quarter were 2.1 percent of revenue. Margin targets for next year are confidential."));
        System.out.println("indexed chunks: " + rag.index.size());

        String q = "Why do I get E1042 when I refund?";
        List<Chunk> support = rag.retrieve(q, Set.of("support"), 3);
        System.out.println("support agent sees: " + support.stream().map(c -> c.docId() + "#" + c.seq()).toList());
        System.out.println("finance analyst sees: " + rag.retrieve("refund losses", Set.of("support", "finance"), 2).stream().map(c -> c.docId() + "#" + c.seq()).toList());

        String p = prompt(q, support);
        System.out.println(p.lines().filter(l -> l.startsWith("[")).map(l -> l.length() > 70 ? l.substring(0, 70) + "..." : l).collect(Collectors.joining("\n")));

        Function<String, String> model = prompt -> "E1042 means the refund is larger than the captured amount [1]. Earlier partial refunds count towards it [1][4].";
        String answer = model.apply(p);
        System.out.println("answer: " + answer);
        System.out.println("citation check: " + RagPipeline.verifyCitations(answer, support.size()));
    }
}
```

```text title="Output"
indexed chunks: 4
support agent sees: [errors/E1042#0, refunds/limits#0, refunds/limits#1]
finance analyst sees: [finance/margins#0, refunds/limits#0]
[1] errors/E1042: Error E1042 means the refund amount exceeds the orig...
[2] refunds/limits: Refunds to cards take up to 5 business days. Refun...
[3] refunds/limits: the captured amount of the original payment, and p...
answer: E1042 means the refund is larger than the captured amount [1]. Earlier partial refunds count towards it [1][4].
citation check: [cites missing source [4]]
```

The fake model cites a source `[4]` that does not exist, and the check catches it. Overlap matters too: `refunds/limits` splits into two chunks that share six words, so a sentence cut at a boundary still appears whole in one of them.

**With Claude's citations feature** the model returns the exact quoted span and its document for each claim, so step 7 checks real character ranges instead of bracketed numbers. Each retrieved chunk is sent as a document block (this compiles against `com.anthropic:anthropic-java` 3.24.0):

```java
import com.anthropic.client.AnthropicClient;
import com.anthropic.client.okhttp.AnthropicOkHttpClient;
import com.anthropic.models.messages.*;
import java.util.*;

public class ClaudeCitedAnswer {
    record Passage(String title, String text) {}

    static void answer(AnthropicClient client, String question, List<Passage> retrieved) {
        List<ContentBlockParam> content = new ArrayList<>();
        for (Passage p : retrieved)                                    // each retrieved chunk becomes a citable document
            content.add(ContentBlockParam.ofDocument(DocumentBlockParam.builder()
                .source(PlainTextSource.builder().data(p.text()).build())
                .title(p.title())
                .citations(CitationsConfigParam.builder().enabled(true).build())
                .build()));
        content.add(ContentBlockParam.ofText(TextBlockParam.builder().text(question).build()));

        Message msg = client.messages().create(MessageCreateParams.builder()
            .model("claude-opus-5-5")
            .maxTokens(2048L)
            .system("Answer only from the documents. If they do not contain the answer, say so.")
            .addUserMessageOfContentBlockParams(content)
            .build());

        for (ContentBlock block : msg.content()) {
            block.text().ifPresent(text -> {
                System.out.print(text.text());
                // The API returns the exact quoted span and which document it came from: no regex over "[n]" needed.
                text.citations().ifPresent(cites -> cites.forEach(c -> c.charLocation().ifPresent(loc ->
                    System.out.print(" [" + loc.documentTitle().orElse("doc " + loc.documentIndex()) + ": \"" + loc.citedText() + "\"]"))));
            });
        }
    }

    public static void main(String[] args) {
        answer(AnthropicOkHttpClient.fromEnv(), "Why do I get E1042 when I refund?", List.of(
            new Passage("errors/E1042", "Error E1042 means the refund amount exceeds the original captured amount."),
            new Passage("refunds/limits", "A refund cannot exceed the captured amount; partial refunds are allowed.")));
    }
}
```

## Failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| "I couldn't find it" although the doc exists | retrieval missed it | hybrid search, better chunking, query rewriting, more candidates |
| Right documents retrieved, wrong answer | generation | clearer instructions, fewer but better chunks, stronger model |
| Confident answer not in the sources | ungrounded generation | require citations, "not found" path, faithfulness checks |
| Outdated answer | stale index | incremental re-indexing on document change, dates in metadata |
| Answer from a document the user may not see | missing access filter | filter at retrieval by user permissions |

## Evaluating RAG

Evaluate **retrieval** and **generation** separately:

- Retrieval: build questions with known relevant chunks; measure **hit rate@k** (was a relevant chunk in the top k?), **recall@k** (what share of all the relevant chunks made the top k?) and **MRR** (how high was the first one?).
- Generation: **faithfulness** (is every claim supported by the retrieved context?), **answer relevance**, and correctness against reference answers.

Details are in [evaluating LLM systems](06-evaluating-llm-systems.md).

## Interview questions

??? question "Design a chatbot that answers questions from 50,000 internal documents."
    Ingestion: extract, chunk by structure with title and section metadata, embed, index in both a vector and a keyword index, with permissions on every chunk, updated incrementally on change. Query: rewrite the question, hybrid retrieve top 50 filtered by the user's permissions, rerank to 5, generate with citations and a not-found path, verify citations. Evaluate with a labelled question set measuring recall@k and faithfulness; monitor feedback and "not found" rates. **Follow-up:** "Users say answers are wrong. Where do you start?" Check whether the right chunk was retrieved; that splits the problem into retrieval and generation.

??? question "Why not put all documents in a huge context window instead?"
    Cost and latency grow with tokens on every request, attention to the middle of long contexts is weaker, permissions are harder to enforce, and the corpus may not fit. Long contexts help for a handful of large documents; retrieval scales.

## Summary

RAG retrieves evidence and makes the model answer from it. Chunk by structure with metadata, retrieve with keywords and vectors fused by RRF, rerank, generate with citations and a not-found path, enforce permissions at retrieval, and evaluate retrieval and generation separately so you know which one to fix.
