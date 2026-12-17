---
level: Senior
priority: critical
summary: The RAG pipeline end to end, chunking, hybrid retrieval with reciprocal rank fusion (runnable), reranking, query rewriting, grounding and citations, typical failure modes and how to evaluate retrieval.
objectives:
  - Design an ingestion and query pipeline for retrieval-augmented generation
  - Combine keyword and vector retrieval and rerank the results
  - Diagnose whether a bad answer is a retrieval or a generation problem
related: [ai/03-embeddings-and-vector-search.md, ai/06-evaluating-llm-systems.md, hld/14-famous-system-designs/search-engine.md]
refs: [rag-paper, rrf-paper, lost-in-middle]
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

- Retrieval: build questions with known relevant chunks; measure **recall@k** (was a relevant chunk in the top k?) and **MRR** (how high was the first one?).
- Generation: **faithfulness** (is every claim supported by the retrieved context?), **answer relevance**, and correctness against reference answers.

Details are in [evaluating LLM systems](06-evaluating-llm-systems.md).

## Interview questions

??? question "Design a chatbot that answers questions from 50,000 internal documents."
    Ingestion: extract, chunk by structure with title and section metadata, embed, index in both a vector and a keyword index, with permissions on every chunk, updated incrementally on change. Query: rewrite the question, hybrid retrieve top 50 filtered by the user's permissions, rerank to 5, generate with citations and a not-found path, verify citations. Evaluate with a labelled question set measuring recall@k and faithfulness; monitor feedback and "not found" rates. **Follow-up:** "Users say answers are wrong. Where do you start?" Check whether the right chunk was retrieved; that splits the problem into retrieval and generation.

??? question "Why not put all documents in a huge context window instead?"
    Cost and latency grow with tokens on every request, attention to the middle of long contexts is weaker, permissions are harder to enforce, and the corpus may not fit. Long contexts help for a handful of large documents; retrieval scales.

## Summary

RAG retrieves evidence and makes the model answer from it. Chunk by structure with metadata, retrieve with keywords and vectors fused by RRF, rerank, generate with citations and a not-found path, enforce permissions at retrieval, and evaluate retrieval and generation separately so you know which one to fix.
