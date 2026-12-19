---
level: Senior
priority: critical
summary: Tool calling, the agent loop, workflows versus autonomous agents, the Model Context Protocol (MCP) architecture, memory, and keeping agents bounded, observable and safe, with a runnable agent loop.
objectives:
  - Explain how tool calling works and implement the agent loop
  - Choose between a fixed workflow and an autonomous agent
  - Describe MCP's hosts, clients and servers and what servers expose
related: [ai/11-agent-architectures.md, ai/08-safety-and-guardrails.md, ai/02-prompt-engineering.md, ai/07-llm-system-design.md]
refs: [react-paper, mcp, building-agents, mcp-java-sdk, claude-handle-tool-calls]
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

### Build it: an MCP server's core

```mermaid
sequenceDiagram
    autonumber
    participant H as Host and model
    participant C as MCP client
    participant S as MCP server
    participant API as Orders API
    C->>S: initialize, protocol version and client capabilities
    S-->>C: server capabilities, tools supported
    C-)S: notifications initialized
    Note over C,S: handshake done, from here both sides know what the other supports
    C->>S: tools list
    S-->>C: name, description and input schema per tool
    C-->>H: tool definitions added to the model request
    H->>C: model proposes get_order with order_id A-1001
    Note over H,C: the host decides whether to run it, approval rules live here
    C->>S: tools call get_order
    S->>S: validate arguments
    S->>API: GET order A-1001 with the server's scoped credentials
    API-->>S: shipped
    S-->>C: content text, isError false
    C-->>H: tool result for the model
```

- Steps 1 to 3 negotiate the protocol version and capabilities; a server that only offers tools says so, and the client never asks it for resources.
- Step 7 is why tool **descriptions are an attack surface**: they are pasted into the model's context, so a malicious server can hide instructions in them.
- Step 11: validation belongs in the server, the only component that knows what a valid order id is.

The protocol is JSON-RPC 2.0, so the heart of a server is one dispatch method. This version keeps the wire format visible:

```java title="TinyMcpServer.java"
import java.util.*;
import java.util.function.Function;

/** The core of an MCP server: JSON-RPC 2.0 requests in, results out. Transport (stdio lines or HTTP) is a thin layer around handle(). */
public class TinyMcpServer {
    record Request(Object id, String method, Map<String, Object> params) {}
    record ToolDef(String name, String description, String inputSchema, Function<Map<String, Object>, String> impl) {}

    final Map<String, ToolDef> tools = new LinkedHashMap<>();
    boolean initialized = false;

    static String q(String s) { return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""; }

    String handle(Request r) {
        if (r.id() == null) {                                      // a notification: no response
            if (r.method().equals("notifications/initialized")) initialized = true;
            return null;
        }
        String result;
        switch (r.method()) {
            case "initialize" -> result = """
                {"protocolVersion":"2025-06-18","capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"orders-mcp","version":"1.0.0"}}""";
            case "tools/list" -> {
                if (!initialized) return error(r.id(), -32002, "server not initialized");
                StringJoiner list = new StringJoiner(",", "{\"tools\":[", "]}");
                tools.values().forEach(t -> list.add("{\"name\":" + q(t.name()) + ",\"description\":" + q(t.description()) + ",\"inputSchema\":" + t.inputSchema() + "}"));
                result = list.toString();
            }
            case "tools/call" -> {
                ToolDef t = tools.get((String) r.params().get("name"));
                if (t == null) return error(r.id(), -32602, "unknown tool " + r.params().get("name"));
                @SuppressWarnings("unchecked") Map<String, Object> args = (Map<String, Object>) r.params().getOrDefault("arguments", Map.of());
                String text; boolean isError = false;
                try { text = t.impl().apply(args); } catch (RuntimeException e) { text = e.getMessage(); isError = true; }   // tool failures are results, not protocol errors
                result = "{\"content\":[{\"type\":\"text\",\"text\":" + q(text) + "}],\"isError\":" + isError + "}";
            }
            default -> { return error(r.id(), -32601, "method not found " + r.method()); }
        }
        return "{\"jsonrpc\":\"2.0\",\"id\":" + r.id() + ",\"result\":" + result.strip() + "}";
    }

    static String error(Object id, int code, String msg) {
        return "{\"jsonrpc\":\"2.0\",\"id\":" + id + ",\"error\":{\"code\":" + code + ",\"message\":" + q(msg) + "}}";
    }

    public static void main(String[] args) {
        TinyMcpServer server = new TinyMcpServer();
        Map<String, String> orders = Map.of("A-1001", "SHIPPED via BlueDart, tracking ZX9");
        server.tools.put("get_order", new ToolDef("get_order", "Look up an order's status by id",
            "{\"type\":\"object\",\"properties\":{\"order_id\":{\"type\":\"string\"}},\"required\":[\"order_id\"]}",
            a -> {
                String id = String.valueOf(a.get("order_id"));
                if (!id.matches("A-\\d+")) throw new IllegalArgumentException("order_id must look like A-1234");
                return orders.getOrDefault(id, "no such order");
            }));

        List<Request> session = List.of(
            new Request(1, "initialize", Map.of("protocolVersion", "2025-06-18")),
            new Request(null, "notifications/initialized", Map.of()),
            new Request(2, "tools/list", Map.of()),
            new Request(3, "tools/call", Map.of("name", "get_order", "arguments", Map.of("order_id", "A-1001"))),
            new Request(4, "tools/call", Map.of("name", "get_order", "arguments", Map.of("order_id", "1001; rm -rf /"))),
            new Request(5, "resources/read", Map.of()));
        for (Request r : session) {
            System.out.println("-> " + r.method() + (r.id() == null ? " (notification)" : " id=" + r.id()));
            String resp = server.handle(r);
            if (resp != null) System.out.println("<- " + resp);
        }
    }
}
```

```text title="Output"
-> initialize id=1
<- {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18","capabilities":{"tools":{"listChanged":false}},"serverInfo":{"name":"orders-mcp","version":"1.0.0"}}}
-> notifications/initialized (notification)
-> tools/list id=2
<- {"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"get_order","description":"Look up an order's status by id","inputSchema":{"type":"object","properties":{"order_id":{"type":"string"}},"required":["order_id"]}}]}}
-> tools/call id=3
<- {"jsonrpc":"2.0","id":3,"result":{"content":[{"type":"text","text":"SHIPPED via BlueDart, tracking ZX9"}],"isError":false}}
-> tools/call id=4
<- {"jsonrpc":"2.0","id":4,"result":{"content":[{"type":"text","text":"order_id must look like A-1234"}],"isError":true}}
-> resources/read id=5
<- {"jsonrpc":"2.0","id":5,"error":{"code":-32601,"message":"method not found resources/read"}}
```

Note the two kinds of failure: a bad argument is a **tool result** with `isError: true` (the model reads it and can correct itself), while an unknown method is a **protocol error** for the client. For production use the official MCP Java SDK (`io.modelcontextprotocol.sdk`), which adds the stdio and streamable HTTP transports, OAuth for remote servers and the full schema; Spring AI builds its MCP server starter on it. Your tool functions and their validation stay the same.

The version string `2025-06-18` is just one published revision of the MCP specification, used here as a sample; newer revisions exist and more will follow. In `initialize` the client proposes the latest version it supports and the server answers with the one it will use, so a real server should take the version from the request when it supports it, rather than hard-coding one. Check the specification's changelog for the current revision.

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
