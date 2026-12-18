---
level: Senior
priority: critical
summary: Tool calling, the agent loop, workflows versus autonomous agents, the Model Context Protocol (MCP) architecture, memory, and keeping agents bounded, observable and safe, with a runnable agent loop.
objectives:
  - Explain how tool calling works and implement the agent loop
  - Choose between a fixed workflow and an autonomous agent
  - Describe MCP's hosts, clients and servers and what servers expose
related: [ai/11-agent-architectures.md, ai/08-safety-and-guardrails.md, ai/02-prompt-engineering.md, ai/07-llm-system-design.md]
refs: [react-paper, mcp, building-agents]
---
# Agents, tools and MCP

## Tool calling

A model cannot query your database or call an API by itself. With **tool calling** (function calling), you describe tools with a name, a description and a JSON schema for the arguments. The model may answer with a structured request to call a tool; **your code** executes it and sends back the result; the model continues.

```mermaid
sequenceDiagram
    participant U as User
    participant App as Your application
    participant M as Model
    participant T as Tool (orders API)
    U->>App: Where is my order 1001?
    App->>M: messages and tool definitions
    M-->>App: tool call get_order with order_id 1001
    App->>T: GET /orders/1001 (with the user's permissions)
    T-->>App: status shipped, carrier, tracking
    App->>M: tool result
    M-->>App: Your order shipped yesterday with tracking ...
    App-->>U: answer
```

The model only **proposes** calls. Your code decides whether to run them, with which credentials, and validates arguments. That is where authorization and safety live.

## The agent loop

An **agent** is a model using tools in a loop until the task is done: observe, decide, act, repeat (the ReAct pattern: reasoning and acting interleaved).

```java title="AgentLoop.java"
import java.util.*;
import java.util.function.Function;

public class AgentLoop {
    record ToolCall(String tool, String argument) {}
    record Step(String thought, ToolCall call, String finalAnswer) {}

    /** Stand-in for the model: a scripted policy so the loop runs deterministically without an API. */
    static Step fakeModel(List<String> transcript) {
        String last = transcript.get(transcript.size() - 1);
        if (last.startsWith("user:")) return new Step("I need the order status", new ToolCall("get_order", "1001"), null);
        if (last.contains("status=SHIPPED")) return new Step("I need the tracking events", new ToolCall("track_parcel", "ZX9"), null);
        if (last.contains("tracking:")) return new Step("I have enough to answer", null,
                "Order 1001 shipped and is out for delivery today (parcel ZX9).");
        return new Step("unexpected state", null, "Sorry, I could not complete that.");
    }

    public static void main(String[] args) {
        Map<String, Function<String, String>> tools = Map.of(
                "get_order", id -> "order " + id + ": status=SHIPPED parcel=ZX9",
                "track_parcel", p -> "tracking: " + p + " out for delivery, ETA today 14:00-16:00");
        int maxSteps = 5;                                    // always bound the loop

        List<String> transcript = new ArrayList<>(List.of("user: where is my order 1001?"));
        for (int step = 1; step <= maxSteps; step++) {
            Step s = fakeModel(transcript);
            System.out.println("step " + step + " thought: " + s.thought());
            if (s.finalAnswer() != null) { System.out.println("answer: " + s.finalAnswer()); return; }
            Function<String, String> tool = tools.get(s.call().tool());
            if (tool == null) { transcript.add("error: unknown tool " + s.call().tool()); continue; }  // never execute unknown tools
            String result = tool.apply(s.call().argument());
            System.out.println("  call " + s.call().tool() + "(" + s.call().argument() + ") -> " + result);
            transcript.add("tool: " + result);
        }
        System.out.println("stopped: step limit reached");
    }
}
```

```text title="Output"
step 1 thought: I need the order status
  call get_order(1001) -> order 1001: status=SHIPPED parcel=ZX9
step 2 thought: I need the tracking events
  call track_parcel(ZX9) -> tracking: ZX9 out for delivery, ETA today 14:00-16:00
step 3 thought: I have enough to answer
answer: Order 1001 shipped and is out for delivery today (parcel ZX9).
```

A real implementation replaces `fakeModel` with an API call that sends the transcript and tool schemas; the loop, the step limit, the tool whitelist and the error handling stay the same.

## Workflows or agents?

| | Workflow | Agent |
|---|---|---|
| Control flow | written by you: fixed steps, perhaps with model calls at some of them | chosen by the model at runtime |
| Predictability | high; easy to test | lower; paths vary |
| Cost and latency | bounded | variable, can loop |
| Fits | known processes: classify, extract, route, summarise | open-ended tasks: research, coding, multi-system troubleshooting |

Start with the simplest thing: one well-prompted call, then a workflow (chaining, routing, parallel calls), and use an autonomous agent only where the steps genuinely cannot be known in advance. Common workflow shapes are **prompt chaining**, **routing** (classify then send to a specialised prompt or model), **parallelisation** (several calls, then aggregate or vote) and **evaluator-optimiser** (one call drafts, another critiques).

## The Model Context Protocol (MCP)

Every application integrating every tool by hand does not scale. **MCP** is an open protocol that standardises how AI applications connect to tools and data sources: build a server once, use it from any MCP-capable application.

```mermaid
flowchart LR
    H["host application (IDE, chat app, agent)"] --> C1["MCP client"]
    H --> C2["MCP client"]
    C1 <-->|"JSON-RPC over stdio"| S1["MCP server: local files, git"]
    C2 <-->|"JSON-RPC over HTTP"| S2["MCP server: ticketing system API"]
```

- **Host**: the application the user interacts with; it contains the model integration.
- **Client**: one connection from the host to one server.
- **Server**: exposes capabilities:
    - **tools**: functions the model can call (create a ticket, run a query);
    - **resources**: data the application can read into context (files, records);
    - **prompts**: reusable prompt templates.
- Transports: standard input and output for local servers, HTTP (with streaming) for remote ones; remote servers use OAuth for authorization.

MCP solves integration, not trust: a server's tool descriptions and results are text the model reads, so a malicious or compromised server can inject instructions. Install servers from trusted sources, scope their permissions, and require confirmation for consequential actions.

## Memory

- **Short-term**: the conversation in the context window; summarise or trim old turns as it grows.
- **Long-term**: facts saved to a store (key-value, vector index) and retrieved when relevant. Treat it like any user data: retention, deletion, privacy, and the risk of stored injected instructions.

## Keeping agents safe and reliable

- **Bound everything**: maximum steps, time, tokens and money per task.
- **Least privilege**: tools act with the end user's permissions, not a superuser key; read-only where possible.
- **Human confirmation** for irreversible or external actions (payments, emails, deletes, production changes).
- **Validate tool arguments** against schemas and business rules; never pass model output straight into SQL or a shell.
- **Idempotent tools**, because agents retry.
- **Trace every step** (prompt, tool call, result, cost) for debugging and evaluation.

## Interview questions

??? question "Design an agent that resolves customer support tickets."
    A router classifies the ticket; simple categories go through fixed workflows (refund status, address change) using tools with the customer's scope; open-ended ones go to an agent with read tools (orders, tracking, knowledge base RAG) and write tools gated by policy (refunds under a limit automatically, larger ones queued for a human). Bounded steps, full tracing, evaluation on historical tickets, and escalation to a human when confidence is low. **Follow-up:** "How do you stop it issuing wrong refunds?" Business rules enforced in the tool, not the prompt; limits; confirmation; audit; and evaluation of the refund decision on labelled cases.

??? question "What problem does MCP solve?"
    The N-by-M integration problem: without a standard, each AI application builds its own integration with each tool. MCP defines one protocol for hosts to discover and use tools, resources and prompts from servers.

## Summary

Tool calling lets the model request actions that your code executes and controls. An agent is a bounded loop of model decisions and tool calls; use fixed workflows when the steps are known. MCP standardises tool and data integration through hosts, clients and servers. Bound, scope, confirm, validate and trace everything an agent does.
