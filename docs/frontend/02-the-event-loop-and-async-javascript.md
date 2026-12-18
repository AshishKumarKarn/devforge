---
level: Intermediate
summary: The JavaScript event loop and asynchronous code, the order of synchronous code, microtasks and tasks observed on Node, how one long task blocks everything, sequential versus parallel awaits, Promise.all, allSettled and any, fetch timeouts with AbortSignal, and dropping stale responses.
objectives:
  - Predict execution order across sync code, microtasks and tasks
  - Run independent requests in parallel and handle partial failure
  - Cancel requests and ignore stale responses
related: [frontend/01-javascript-for-java-developers.md, frontend/06-react-hooks-and-effects.md, java-concurrency/06-reactive-streams-and-backpressure.md]
refs: [mdn-execution-model, html-event-loop, mdn-microtasks, mdn-abort-timeout]
---
# The event loop and async JavaScript

A browser page runs your JavaScript on **one main thread**, which also handles input and rendering. There are no threads to block on I/O, so everything slow is asynchronous: callbacks, promises and `async`/`await`.

## Execution order

```javascript title="eventloop.mjs"
// The order in which JavaScript runs synchronous code, microtasks and tasks
const log = [];
log.push('1 sync start');
setTimeout(() => log.push('6 setTimeout 0 (task)'), 0);
Promise.resolve().then(() => log.push('3 promise.then (microtask)'));
queueMicrotask(() => log.push('4 queueMicrotask (microtask)'));
(async () => {
  log.push('2 async fn runs synchronously until its first await');
  await null;
  log.push('5 code after await (microtask)');
})();
log.push('2b sync end');
setTimeout(() => {
  console.log(log.join('\n'));

  // A long synchronous loop blocks everything: timers, clicks, rendering
  const t0 = performance.now();
  setTimeout(() => console.log(`\ntimer scheduled for 0 ms fired after ${Math.round(performance.now() - t0)} ms`), 0);
  const end = Date.now() + 200; while (Date.now() < end) {}   // 200 ms of blocking work
  console.log('blocking loop finished');
}, 10);
```

```text title="Observed: Node 20.20"
1 sync start
2 async fn runs synchronously until its first await
2b sync end
3 promise.then (microtask)
4 queueMicrotask (microtask)
5 code after await (microtask)
6 setTimeout 0 (task)
blocking loop finished

timer scheduled for 0 ms fired after 200 ms
```

The rules:

1. Run the current **task** (a script, an event handler, a timer callback) to completion. Nothing interrupts it.
2. Then drain the **microtask queue** completely: promise reactions, `queueMicrotask`, code after `await`.
3. The browser may **render** (style, layout, paint).
4. Take the next **task**: a timer, a click, a network response.

```mermaid
sequenceDiagram
    %% narration: The main thread runs one task to completion, then drains all microtasks, then lets the browser render, then takes
    %% narration: the next task. A long task delays rendering and input handling, which users feel as a frozen page.
    participant T as task queue
    participant JS as main thread
    participant MQ as microtask queue
    participant R as rendering
    T->>JS: run task: script, click handler or timer
    JS->>MQ: promise.then and await continuations queued
    JS->>MQ: drain every microtask, including new ones
    MQ-->>JS: queue empty
    JS->>R: style, layout, paint if needed
    R-->>T: take the next task
    Note over JS,R: a 200 ms task delays clicks and paint by 200 ms
```

The second part of the output is the important one: a timer due in 0 ms fired after about 200 ms because a synchronous loop held the thread. In a browser the same loop freezes clicks and painting; Interaction to Next Paint ([lesson 4](04-how-browsers-render-and-web-vitals.md)) measures exactly that. Break long work into chunks (`await scheduler.yield()` where supported, or `setTimeout`), or move it to a **Web Worker**.

## Async patterns

```javascript title="async.mjs"
// Async patterns: sequential vs parallel, failure handling, timeouts, races
const sleep = (ms, value, fail) => new Promise((res, rej) => setTimeout(() => fail ? rej(new Error(value)) : res(value), ms));
const time = async (label, fn) => { const t = performance.now(); const r = await fn(); console.log(`${label.padEnd(34)} ${String(Math.round(performance.now() - t)).padStart(4)} ms  ${JSON.stringify(r)}`); };

await time('sequential awaits (3 x 100 ms)', async () => [await sleep(100, 'user'), await sleep(100, 'orders'), await sleep(100, 'prefs')]);
await time('Promise.all (parallel)', () => Promise.all([sleep(100, 'user'), sleep(100, 'orders'), sleep(100, 'prefs')]));
await time('Promise.all, one fails', () => Promise.all([sleep(100, 'user'), sleep(30, 'orders down', true)]).catch(e => 'rejected: ' + e.message));
await time('Promise.allSettled, one fails', async () => (await Promise.allSettled([sleep(100, 'user'), sleep(30, 'orders down', true)])).map(r => r.status));
await time('Promise.any, first success', () => Promise.any([sleep(80, 'replica-b'), sleep(40, 'replica-a down', true), sleep(120, 'replica-c')]));

// fetch with a timeout: AbortSignal.timeout cancels the request itself, not just the wait
const server = (await import('node:http')).createServer((req, res) => setTimeout(() => res.end('slow'), 500)).listen(0);
const url = `http://localhost:${server.address().port}/`;
await time('fetch with AbortSignal.timeout(100)', () => fetch(url, { signal: AbortSignal.timeout(100) }).then(r => r.text()).catch(e => e.name));
server.close();

// Out-of-order responses: a typeahead must ignore stale results
let shown = null, latest = 0;
async function search(q, delay) { const id = ++latest; const r = await sleep(delay, `results for "${q}"`); if (id === latest) shown = r; else console.log(`  dropped stale ${r}`); }
await Promise.all([search('ja', 120), search('jav', 60), search('java', 30)]);
console.log('  shown:', shown);
```

```text title="Observed: Node 20.20"
sequential awaits (3 x 100 ms)      307 ms  ["user","orders","prefs"]
Promise.all (parallel)              102 ms  ["user","orders","prefs"]
Promise.all, one fails               33 ms  "rejected: orders down"
Promise.allSettled, one fails       102 ms  ["fulfilled","rejected"]
Promise.any, first success           82 ms  "replica-b"
fetch with AbortSignal.timeout(100)  106 ms  "TimeoutError"
  dropped stale results for "jav"
  dropped stale results for "ja"
  shown: results for "java"
```

- **Awaiting in sequence** what does not depend on each other triples the latency. Start them together with `Promise.all`, the equivalent of `CompletableFuture.allOf`.
- `Promise.all` rejects on the **first** failure; `allSettled` waits for all and reports each; `any` takes the first success (hedged reads).
- `fetch` has **no default timeout**. `AbortSignal.timeout(ms)` aborts the request itself; combine signals with `AbortSignal.any` for user cancellation plus timeout.
- Responses can arrive **out of order**. A typeahead that shows whatever arrives last shows wrong results; keep a request id (or abort the previous request) and ignore stale responses. React effects and RxJS `switchMap` do the same ([lesson 6](06-react-hooks-and-effects.md), [lesson 7](07-angular-signals-components-and-di.md)).
- An unhandled rejected promise is a bug: always `await` or attach `catch`.

## Interview angle

??? question "What is the difference between microtasks and tasks?"
    After each task (script, event, timer) the engine drains the whole microtask queue (promise reactions, await continuations, queueMicrotask) before rendering or the next task. So promise callbacks run before a setTimeout 0 scheduled earlier, and an endless chain of microtasks can starve rendering.

??? question "Why does a long synchronous function freeze the page?"
    JavaScript runs on the main thread, which also handles input and rendering, and a task runs to completion. Until it returns, no clicks are processed and nothing paints. Split the work, yield to the event loop, or move it to a Web Worker.

??? question "How do you add a timeout to fetch?"
    Pass a signal: `fetch(url, { signal: AbortSignal.timeout(3000) })`. It aborts the request and rejects with a TimeoutError. Combine with a user's AbortController via AbortSignal.any.
