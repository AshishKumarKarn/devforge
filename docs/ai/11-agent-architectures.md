---
level: Senior
priority: critical
summary: Choosing between workflows and agents, the five workflow patterns, single-agent and multi-agent designs, context engineering with a runnable context packer, tool design, durable execution and human approval, and the failure modes of agent systems.
objectives:
  - Choose the simplest architecture that solves the task, from one call to multi-agent
  - Apply the five common workflow patterns and know when each fits
  - Engineer the context window and tools so agents stay accurate, bounded and affordable
prereqs: [ai/05-agents-tools-and-mcp.md]
related: [ai/05-agents-tools-and-mcp.md, ai/12-llmops-and-observability.md, ai/08-safety-and-guardrails.md]
refs: [building-effective-agents, context-engineering, multi-agent-research, react-paper, mcp]
---
# Agent architectures and context engineering

[Agents, tools and MCP](05-agents-tools-and-mcp.md) explains the agent loop. This page is about **architecture**: how much autonomy to give, how to compose model calls, and how to manage the one resource every design competes for, the context window.

## Start simple

Anthropic's guide *Building effective agents* makes a point that applies to every provider: the most successful production systems use **simple, composable patterns**, not complex frameworks. Climb the ladder only when the step below fails your evaluation:

```mermaid
flowchart LR
    A["one call with good context"] --> B["workflow: fixed code paths around LLM calls"]
    B --> C["single agent: model chooses tools in a loop"]
    C --> D["multi-agent: several agents with separate contexts"]
```

| | Workflow | Agent |
|---|---|---|
| Control flow | defined in code | chosen by the model at run time |
| Predictability, cost, latency | high, bounded | lower, variable |
| Fits | known steps (extract, classify, transform, draft) | open-ended tasks where steps cannot be predicted (research, coding, troubleshooting) |

## Five workflow patterns

| Pattern | How | Use when |
|---|---|---|
| **Prompt chaining** | output of step 1 feeds step 2; checks between steps | the task splits into fixed stages (outline, check, write) |
| **Routing** | classify the input, send it to a specialised prompt or model | inputs fall into distinct categories; send easy ones to a small model |
| **Parallelisation** | **sectioning**: independent subtasks at once; **voting**: same task several times | speed, or several perspectives or votes for confidence |
| **Orchestrator-workers** | an LLM breaks the task into subtasks at run time and delegates them | subtasks cannot be known in advance (changes across many files) |
| **Evaluator-optimizer** | one call generates, another critiques against criteria, loop | clear evaluation criteria and iterative refinement adds value (translation, writing) |

## Single agent or multi-agent?

A **multi-agent** design gives subagents their own context windows: a lead agent plans, spawns subagents that explore in parallel and return condensed findings. Anthropic reports their multi-agent research system outperformed a single agent by 90.2% on an internal research evaluation, but used about **15 times more tokens than chat** (single agents about 4 times).

| Multi-agent fits | Single agent fits |
|---|---|
| breadth-first work that parallelises (research across many sources) | tightly coupled steps that need shared context (most coding) |
| information exceeding one context window | tasks where agents would need constant coordination |
| high-value tasks that justify the token cost | cost-sensitive, high-volume tasks |

Common multi-agent shapes: **orchestrator with subagents** (most common), **handoffs** between specialist agents (triage → billing agent), and **debate or review** pairs. Keep communication structured: subagents return concise, cited results, not their whole transcript.

## Context engineering

The model only knows what is in its context window, and quality drops as the window fills with irrelevant material (sometimes called *context rot*). **Context engineering** is choosing the smallest set of high-signal tokens for each step:

| Technique | What it does |
|---|---|
| **Stable prefix** | system prompt and tool definitions first and unchanged, so they are prefix-cached |
| **Just-in-time retrieval** | give the agent tools to fetch documents when needed, instead of stuffing everything upfront |
| **Compaction** | summarise old turns and tool outputs when the window fills; keep decisions and open issues |
| **Structured notes / memory** | the agent writes progress to a file or store outside the window and reads it back |
| **Subagents** | delegate exploration to fresh contexts that return summaries |
| **Trim tool results** | return the relevant fields, not 5,000-line raw payloads |

A context packer that fills a token budget by priority, dropping or summarising what does not fit:

```java title="ContextPacker.java"
import java.util.*;

public class ContextPacker {
    enum Kind { SYSTEM, TOOLS, TASK, RECENT_TURN, RETRIEVED, OLD_TURN }
    record Part(Kind kind, String label, int tokens, double relevance) {}

    static int priority(Kind k) {
        return switch (k) { case SYSTEM, TOOLS, TASK -> 0; case RECENT_TURN -> 1; case RETRIEVED -> 2; case OLD_TURN -> 3; };
    }

    public static void main(String[] args) {
        int budget = 12_000, reserveForOutput = 2_000, limit = budget - reserveForOutput;
        List<Part> parts = new ArrayList<>(List.of(
            new Part(Kind.SYSTEM, "system prompt", 900, 1),
            new Part(Kind.TOOLS, "tool definitions (6 tools)", 1_400, 1),
            new Part(Kind.TASK, "user's current question", 120, 1),
            new Part(Kind.RECENT_TURN, "last 3 turns", 1_800, 1),
            new Part(Kind.RETRIEVED, "refund policy, section 4", 1_100, 0.91),
            new Part(Kind.RETRIEVED, "order #8812 details", 600, 0.88),
            new Part(Kind.RETRIEVED, "shipping FAQ", 2_400, 0.52),
            new Part(Kind.RETRIEVED, "old refund policy (2023)", 1_900, 0.47),
            new Part(Kind.OLD_TURN, "turns 1-14", 6_500, 0.30)));
        parts.sort(Comparator.comparingInt((Part p) -> priority(p.kind()))
                .thenComparing(Comparator.comparingDouble(Part::relevance).reversed()));

        int used = 0;
        List<String> dropped = new ArrayList<>();
        for (Part p : parts) {
            if (used + p.tokens() <= limit) {
                used += p.tokens();
                System.out.printf("  keep    %-28s %,6d  (total %,6d)%n", p.label(), p.tokens(), used);
            } else if (p.kind() == Kind.OLD_TURN && used + 400 <= limit) {
                used += 400;   // compaction: replace old turns with a short summary
                System.out.printf("  summary %-28s %,6d  (total %,6d)%n", p.label() + " -> 400", 400, used);
            } else {
                dropped.add(p.label());
            }
        }
        System.out.printf("%nused %,d of %,d input tokens, %,d reserved for the answer%n", used, limit, reserveForOutput);
        System.out.println("dropped: " + dropped);
    }
}
```

```text title="Output"
  keep    system prompt                   900  (total    900)
  keep    tool definitions (6 tools)    1,400  (total  2,300)
  keep    user's current question         120  (total  2,420)
  keep    last 3 turns                  1,800  (total  4,220)
  keep    refund policy, section 4      1,100  (total  5,320)
  keep    order #8812 details             600  (total  5,920)
  keep    shipping FAQ                  2,400  (total  8,320)
  summary turns 1-14 -> 400               400  (total  8,720)

used 8,720 of 10,000 input tokens, 2,000 reserved for the answer
dropped: [old refund policy (2023)]
```

Note what got dropped: the **outdated policy**, which would have been worse than useless. Relevance scores and freshness belong in retrieval metadata for exactly this reason.

## Designing tools for agents

Tools are the agent's interface to the world, and the model reads their descriptions like documentation:

- **Few, distinct tools** with clear names and boundaries; overlapping tools confuse the choice.
- Descriptions that say **when** to use the tool, the format of arguments, and examples.
- **Return what the model needs**: concise, relevant fields, and helpful error messages ("customer_id must look like C-12345") so the agent can correct itself.
- **Idempotent** and safe to retry; side-effecting tools need approval (below).
- Paginate or truncate large results, with a way to ask for more.

## Durable execution and human approval

Long-running agents fail midway: timeouts, rate limits, crashes, deployments. Production agents need:

- **Checkpoints** of state after each step, so a run resumes instead of restarting (a workflow engine or durable execution framework, or a simple state store).
- **Budgets**: maximum steps, tokens, wall-clock time and money per run; stop and report when exceeded.
- **Human approval** before irreversible or high-impact actions (payments, emails to customers, deletes, production changes), with the proposed action shown clearly.
- **Escalation** to a human when confidence is low or the agent loops.

## Failure modes

| Failure | Mitigation |
|---|---|
| infinite or repetitive loops | step and token budgets, loop detection on repeated tool calls |
| wrong tool or wrong arguments | fewer, clearer tools, validation with useful errors |
| context overflow and forgetting | compaction, notes, subagents |
| cost explosion | budgets per run and per tenant, cheaper models for subtasks |
| prompt injection through tool results | treat tool output as data, least privilege, approval for actions (see [Safety](08-safety-and-guardrails.md)) |
| silent partial failure | structured final report: done, not done, why |

## Engineering scenario

A team built a multi-agent "support resolver" with five specialist agents. It scored well in demos, but in production it cost 12 times the budget per ticket and contradicted itself across handoffs. Evaluation on 300 real tickets showed 80% were simple and could be resolved by a **routing workflow**: classify, then one call with the right retrieved policy and one tool. They kept a single agent with four tools for the remaining 20%, added a 15-step budget and human approval for refunds above a threshold. Cost per ticket fell by 85% and resolution accuracy rose from 71% to 84%.

## Common mistakes

- Starting with a multi-agent framework before trying one well-prompted call.
- Stuffing the context with everything "just in case".
- Many overlapping tools with vague descriptions.
- No budgets, checkpoints or approval for side effects.
- Passing full transcripts between agents instead of concise results.

## Interview questions

??? question "When would you use an agent rather than a workflow?"
    When the steps cannot be predicted in advance and the task benefits from the model choosing tools based on what it finds, and when the value justifies higher, variable cost and latency. Otherwise a workflow is more reliable, cheaper and easier to test.

??? question "What is context engineering?"
    Deciding what goes into the context window for each step: a stable cached prefix, just-in-time retrieval, compaction of old turns, external notes, subagents and trimmed tool results, so the model sees the fewest, most relevant tokens.

??? question "How do you make a long-running agent reliable in production?"
    Checkpoint state, set step, token, time and money budgets, make tools idempotent, require approval for irreversible actions, escalate to humans, trace every step, and evaluate on real tasks.

??? question "What are the trade-offs of multi-agent systems?"
    Parallel exploration and more total context, at several times the tokens, harder coordination and debugging. Good for breadth-first, high-value research; poor for tightly coupled tasks.

## Exercises

1. In `ContextPacker`, lower the budget to 8,000. What is dropped, and would you rather summarise retrieved documents or drop them?
2. Take a feature you would build with an agent. Design it first as a workflow from the five patterns. What would the agent add?

## Summary

Use the simplest design that passes your evaluation: a single call, then workflows (chaining, routing, parallelisation, orchestrator-workers, evaluator-optimizer), then a single agent, then multi-agent for parallel, high-value, breadth-first tasks that justify about 15 times the tokens. Engineer the context: stable cached prefix, just-in-time retrieval, compaction, notes and subagents. Design few, clear, idempotent tools. Add checkpoints, budgets, human approval and escalation, and watch for loops, injection and silent failure.
