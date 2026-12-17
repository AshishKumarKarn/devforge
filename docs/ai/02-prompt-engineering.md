---
level: Intermediate
priority: critical
summary: Structuring prompts (role, task, context, examples, output format), few-shot examples, letting the model reason, structured JSON output, prompt chaining, and treating prompts as versioned, tested code.
objectives:
  - Write prompts that are clear, specific and testable
  - Get reliably structured output that code can parse
  - Decompose complex tasks into chains and manage prompts like code
related: [ai/01-how-llms-work.md, ai/06-evaluating-llm-systems.md, ai/08-safety-and-guardrails.md]
refs: [cot-paper, openai-structured, owasp-llm]
---
# Prompt engineering

Prompt engineering is writing the specification for a very capable, very literal colleague who has no context except what you give them. Most bad outputs come from **missing information or ambiguous instructions**, not from missing magic words.

## Anatomy of a good prompt

| Part | Purpose | Example |
|---|---|---|
| Role and audience | sets expertise and tone | "You are a support assistant for a payments API. Answer developers." |
| Task | what to do, precisely | "Classify the ticket into exactly one category." |
| Context | the facts the model needs | product docs, the user's account plan, retrieved passages |
| Constraints | rules and boundaries | "Use only the provided documents. If the answer is not there, say so." |
| Examples | show, do not only tell | two or three input and output pairs |
| Output format | how code will consume it | "Return JSON matching this schema." |

Delimit sections clearly (headings or XML-style tags such as `<documents>` and `<question>`), so the model can tell instructions from data, and so injected text inside data is less likely to be read as instructions.

```text
You are a support triage assistant for an online bank.

<categories>
card_lost, payment_failed, login_problem, fees_question, other
</categories>

<rules>
- Choose exactly one category.
- If the customer mentions fraud or an unauthorised payment, set urgent to true.
- Do not answer the customer; only classify.
</rules>

<examples>
Ticket: "My card was declined at the supermarket twice." -> {"category":"payment_failed","urgent":false}
Ticket: "There is a payment I didn't make on my statement!" -> {"category":"payment_failed","urgent":true}
</examples>

<ticket>
{ticket_text}
</ticket>

Return only JSON: {"category": string, "urgent": boolean}
```

## Techniques that work

- **Be specific about success**: length, audience, what to include and exclude, what to do when unsure.
- **Few-shot examples**: a handful of diverse, correct examples fix format and edge cases better than paragraphs of rules. Vary them so the model does not copy surface features.
- **Let the model reason before answering** for multi-step problems: ask it to think step by step, or use a reasoning model. Keep the reasoning separate from the final answer that code parses.
- **Give it an out**: "If the documents do not contain the answer, reply `NOT_FOUND`" reduces invented answers.
- **Positive instructions**: "write in plain prose paragraphs" works better than a list of things not to do.
- **Order**: long documents first, the question and instructions after them, tends to work better for long contexts.

## Structured output

Code needs parseable output. In order of reliability:

1. **Native structured output or tool calling** with a JSON schema: the API constrains generation to the schema.
2. Ask for JSON with a schema and an example, then **validate** and retry once with the validation error on failure.
3. Never parse free text with regular expressions if you can avoid it.

Validate even with constrained decoding: the JSON may be valid but the *values* wrong (an unknown category, an impossible date).

## Prompt chaining

Split a complex task into steps, each with a focused prompt and a checkable output:

```mermaid
flowchart LR
    Q["user question"] --> R["1 rewrite into a search query"]
    R --> S["2 retrieve documents"]
    S --> A["3 answer with citations"]
    A --> C["4 check: is every claim supported?"]
    C -->|"no"| A
    C -->|"yes"| U["answer to user"]
```

Each step is easier to evaluate, cheaper models can handle simple steps, and failures are visible at the step where they happen.

## Prompts are code

- Keep prompts in version control, with templates and typed variables, not string concatenation scattered across services.
- Every prompt change runs against an **evaluation set** before release ([evaluation](06-evaluating-llm-systems.md)); a wording tweak that fixes one case often breaks three others.
- Log prompt version, model version and parameters with every response, so you can reproduce and compare.
- Pin model versions; a model upgrade is a change that needs the same evaluation.

## Common mistakes

- Vague tasks ("summarise this") with no audience, length or purpose.
- Instructions and untrusted user data mixed without delimiters ([prompt injection](08-safety-and-guardrails.md)).
- Parsing free text instead of asking for structured output.
- Tuning prompts by eyeballing a few examples, with no regression set.

## Interview questions

??? question "Your classifier prompt returns invalid categories 3% of the time. What do you do?"
    Use structured output with an enum in the schema, add few-shot examples near the confusing boundaries, validate the result and retry once with the error, and measure on a labelled evaluation set to confirm the fix. **Follow-up:** "And if it is still wrong on some inputs?" Look at the failures: they usually reveal an ambiguous category definition, which is a specification problem.

??? question "Why separate instructions from data with tags?"
    The model can tell what is a rule and what is material to process, which improves accuracy and reduces the chance that text inside a document is treated as an instruction. It is not a complete defence against prompt injection.

## Summary

A good prompt states role, task, context, constraints, examples and output format, with clear delimiters. Use few-shot examples, room to reason, an explicit "not found" path and structured output with validation. Chain complex tasks into checkable steps, and manage prompts as versioned, evaluated code.
