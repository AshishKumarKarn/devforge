---
level: Senior
summary: React hooks and effects in depth, stale closures in effects and how refs fix them, StrictMode's double effect run that exposes missing cleanup, and race conditions when fetching in effects fixed with AbortController, all observed on React 19.3, plus when not to use an effect at all.
objectives:
  - Write effects with correct dependencies and cleanup
  - Avoid stale closures and fetch race conditions
  - Replace unnecessary effects with derived state or event handlers
related: [frontend/05-react-rendering-and-state.md, frontend/02-the-event-loop-and-async-javascript.md, frontend/07-angular-signals-components-and-di.md]
refs: [react-use-effect, react-strict-mode, react-no-effect]
---
# React hooks and effects

`useEffect` synchronises a component with something outside React: a subscription, a timer, a WebSocket, a non-React widget. Most effect bugs come from three things this program reproduces.

```jsx title="hooks.jsx"
import './setup.js';
import { useState, useEffect, useRef, StrictMode, act } from 'react';
import { createRoot } from 'react-dom/client';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const mount = async (el) => { const root = createRoot(document.body.appendChild(document.createElement('div'))); await act(() => root.render(el)); return root; };

console.log('1. stale closure: an effect with [] deps sees only the first render');
let setCount;
function Ticker({ fixed }) {
  const [count, sc] = useState(0); setCount = sc;
  const latest = useRef(count); latest.current = count;
  useEffect(() => {
    const id = setInterval(() => console.log(`   tick sees count=${fixed ? latest.current : count}`), 20);
    return () => clearInterval(id);
  }, []);                                               // eslint react-hooks/exhaustive-deps would warn about 'count'
  return null;
}
for (const fixed of [false, true]) {
  console.log(fixed ? '   with a ref:' : '   capturing state:');
  const root = await mount(<Ticker fixed={fixed} />);
  await act(() => setCount(5));
  await act(() => sleep(30));
  await act(() => root.unmount());
}

console.log('2. StrictMode runs effects twice in development to expose missing cleanup');
const events = [];
function Chat({ room }) {
  useEffect(() => { events.push(`connect ${room}`); return () => events.push(`disconnect ${room}`); }, [room]);
  return null;
}
let root = createRoot(document.body.appendChild(document.createElement('div')));
await act(() => root.render(<StrictMode><Chat room="general" /></StrictMode>));
await act(() => root.render(<StrictMode><Chat room="java" /></StrictMode>));
await act(() => root.unmount());
console.log('   ' + events.join(', '));

console.log('3. fetching in an effect: ignore responses for an old id');
const api = { 1: 120, 2: 20 };                            // user 1 responds slowly, user 2 quickly
const fakeFetch = (id, signal) => new Promise((res, rej) => {
  const t = setTimeout(() => res(`profile of user ${id}`), api[id]);
  signal?.addEventListener('abort', () => { clearTimeout(t); rej(new DOMException('aborted', 'AbortError')); });
});
let setId, shown = [];
function Profile({ safe }) {
  const [id, si] = useState(1); setId = si; const [data, setData] = useState('loading');
  useEffect(() => {
    if (!safe) { fakeFetch(id).then(setData); return; }
    const ctrl = new AbortController();
    fakeFetch(id, ctrl.signal).then(setData).catch(e => { if (e.name !== 'AbortError') throw e; });
    return () => ctrl.abort();                             // cancel the request for the previous id
  }, [id, safe]);
  shown.push(data); return <p>{data}</p>;
}
for (const safe of [false, true]) {
  shown = [];
  const r = await mount(<Profile safe={safe} />);
  await act(() => setId(2));                               // user switches to profile 2 before 1 has loaded
  await act(() => sleep(200));
  console.log(`   ${safe ? 'with abort  ' : 'no cleanup  '} final screen: "${document.body.lastChild.textContent}"`);
  await act(() => r.unmount());
}
```

```text title="Observed: React 19.3.1, jsdom, Node 20.20"
1. stale closure: an effect with [] deps sees only the first render
   capturing state:
   tick sees count=0
   with a ref:
   tick sees count=5
2. StrictMode runs effects twice in development to expose missing cleanup
   connect general, disconnect general, connect general, disconnect general, connect java, disconnect java
3. fetching in an effect: ignore responses for an old id
   no cleanup   final screen: "profile of user 1"
   with abort   final screen: "profile of user 2"
```

## 1. Stale closures

Each render is a function call with its own `count`. An effect with `[]` dependencies runs once and its interval keeps the **first render's** `count = 0` forever, a closure over a variable that never changes ([closures](01-javascript-for-java-developers.md)). Fixes, in order of preference: list the dependency so the effect re-subscribes, use a functional update (`setCount(c => c + 1)`) that does not read the closure, or read the latest value from a **ref** as shown. Enable the `react-hooks/exhaustive-deps` lint rule; it catches this at write time.

## 2. Cleanup, and StrictMode's double run

In development, `<StrictMode>` mounts, unmounts and remounts every component once, so each effect runs **setup, cleanup, setup**. The log shows `connect general, disconnect general, connect general`. If an effect had no cleanup, you would see two connections, the same leak that real unmounts and dependency changes would cause in production. Changing `room` cleaned up the old connection before connecting the new one.

## 3. Fetch races

Without cleanup, the slow response for user 1 arrived after user 2's and overwrote it: the screen shows the wrong profile. Aborting the previous request in the cleanup (or setting an `ignore` flag) fixes it.

```mermaid
sequenceDiagram
    %% narration: The component fetches profile 1. The user switches to profile 2, so React runs the cleanup, which aborts request 1, and
    %% narration: starts request 2. Request 2 returns and is shown. Without the abort, request 1's slow response would arrive last and
    %% narration: overwrite the screen with the wrong profile.
    participant U as user
    participant C as Profile component
    participant A as API
    C->>A: effect for id 1: fetch, slow
    U->>C: switch to id 2
    C->>C: cleanup for id 1: controller.abort()
    C->>A: effect for id 2: fetch, fast
    A-->>C: profile 2, setData
    A--xC: profile 1 aborted, never applied
```

In real applications, prefer a data library (TanStack Query, SWR, or your framework's loaders) that handles caching, deduplication, cancellation and races for you.

## You might not need an effect

| Instead of an effect that... | Do this |
|---|---|
| Computes a value from props or state and stores it | Compute it during render (`useMemo` if expensive) |
| Resets state when a prop changes | Give the component a `key` |
| Reacts to a user action (submit, click) | Do it in the event handler |
| Fetches data on mount | A data library or framework loader |
| Notifies a parent of a change | Call the parent's callback in the same event |

## Interview angle

??? question "What is a stale closure in React?"
    A callback created in one render keeps that render's props and state. If an effect or interval is not re-created when those values change, it keeps using old values. Fix with correct dependencies, functional state updates, or a ref holding the latest value.

??? question "Why does my effect run twice in development?"
    StrictMode deliberately mounts, unmounts and remounts components in development to check that effects clean up after themselves. If running setup twice causes a problem, the effect is missing cleanup that production remounts and dependency changes would also need.

??? question "How do you avoid race conditions when fetching in useEffect?"
    Return a cleanup function that aborts the request with an AbortController or sets an ignore flag, so a response for a previous id is never applied. Better, use a data-fetching library that handles cancellation and caching.
