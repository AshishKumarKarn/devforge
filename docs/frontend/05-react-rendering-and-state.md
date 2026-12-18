---
level: Intermediate
summary: How React renders, components as functions of props and state, render and commit, batching and bail-outs, memo and stable callbacks with re-render counts observed on React 19.3, and why list keys must be stable ids, shown by a runnable demo where index keys move state to the wrong row.
objectives:
  - Predict when React components re-render
  - Use memo and stable callbacks only where they help
  - Choose keys that keep state attached to the right item
related: [frontend/06-react-hooks-and-effects.md, frontend/08-rendering-strategies-ssr-and-hydration.md, frontend/01-javascript-for-java-developers.md]
refs: [react-render-commit, react-state-identity, react-memo]
---
# React rendering and state

A React component is a function from props and state to a description of UI. React calls it (**render**), compares the result with the previous one (**reconciliation**) and applies the differences to the DOM (**commit**).

```mermaid
sequenceDiagram
    %% narration: A state update is queued and batched with others from the same event. React re-renders the component and its children,
    %% narration: skipping memoised children whose props are unchanged, diffs the new tree against the old one, and commits only the
    %% narration: changed DOM nodes. Effects run after the commit.
    participant E as event handler
    participant Q as update queue
    participant R as render phase
    participant D as DOM, commit phase
    E->>Q: setQty(2), setNote("gift"), batched
    Q->>R: one render for all queued updates
    R->>R: call Cart(), then children, skip memo children with equal props
    R->>R: diff new elements against previous, by type and key
    R->>D: apply only the changed nodes
    D-->>E: effects run after commit
```

## Re-renders, counted

These programs run React 19.3 against jsdom on Node, bundled with esbuild.

```jsx title="rendering.jsx"
import './setup.js';
import { useState, memo, act, useCallback } from 'react';
import { createRoot } from 'react-dom/client';

const renders = {};
const count = name => { renders[name] = (renders[name] ?? 0) + 1; };

function Price({ cents }) { count('Price'); return <span>{(cents / 100).toFixed(2)}</span>; }
const MemoPrice = memo(function MemoPrice({ cents }) { count('MemoPrice'); return <span>{(cents / 100).toFixed(2)}</span>; });
const MemoButton = memo(function MemoButton({ onClick }) { count('MemoButton'); return <button onClick={onClick}>add</button>; });

let setQty, setNote;
function Cart() {
  count('Cart');
  const [qty, sq] = useState(1); const [note, sn] = useState(''); setQty = sq; setNote = sn;
  const addInline = () => sq(q => q + 1);                    // new function every render
  const addStable = useCallback(() => sq(q => q + 1), []);    // same function across renders
  return (<div>
    <p>{note}</p><Price cents={1999 * qty} /><MemoPrice cents={1999} />
    <MemoButton onClick={addInline} /><MemoButton onClick={addStable} />
  </div>);
}

const root = createRoot(document.body.appendChild(document.createElement('div')));
await act(() => root.render(<Cart />));
console.log('after mount       ', JSON.stringify(renders));
await act(() => setNote('gift wrap'));
console.log('after note change ', JSON.stringify(renders));
await act(() => { setQty(2); setQty(q => q + 1); setNote('gift wrap please'); });
console.log('3 updates, 1 batch', JSON.stringify(renders));
await act(() => setNote('gift wrap please'));
console.log('same value again  ', JSON.stringify(renders), '<- Cart ran once more, children skipped (bail-out)');
console.log('DOM:', document.body.innerHTML);
```

```text title="Observed: React 19.3.1, jsdom, Node 20.20"
after mount        {"Cart":1,"Price":1,"MemoPrice":1,"MemoButton":2}
after note change  {"Cart":2,"Price":2,"MemoPrice":1,"MemoButton":3}
3 updates, 1 batch {"Cart":3,"Price":3,"MemoPrice":1,"MemoButton":4}
same value again   {"Cart":4,"Price":3,"MemoPrice":1,"MemoButton":4} <- Cart ran once more, children skipped (bail-out)
DOM: <div><div><p>gift wrap please</p><span>59.97</span><span>19.99</span><button>add</button><button>add</button></div></div>
```

- **A state change re-renders the component and all its children** by default (`Price` re-rendered for a note change it does not use). That is usually fine: rendering is cheap; only DOM changes are expensive.
- `memo` skips a child when its props are equal by reference. `MemoPrice` rendered once. But the `MemoButton` given an **inline function** re-rendered every time, because a new function is a new prop; the one given a `useCallback` function did not.
- **Batching**: three updates in one event produced one render.
- **Bail-out**: setting the same value re-ran `Cart` once but skipped its children; React compares with `Object.is`, which is why state must be **replaced, not mutated**.
- Measure with the React DevTools profiler before adding `memo` everywhere. The React Compiler can memoise automatically in builds that enable it.

## Keys decide identity

```jsx title="keys.jsx"
import './setup.js';
import { useState, act } from 'react';
import { createRoot } from 'react-dom/client';

// Each row has React state (ticked) and DOM state (the text typed into its input)
function Row({ label }) {
  const [ticked, setTicked] = useState(false);
  return <li data-label={label}><button onClick={() => setTicked(true)}>tick</button><input />{label}{ticked ? ' [ticked]' : ''}</li>;
}
let setItems;
function List({ keyBy }) {
  const [items, si] = useState(['milk', 'eggs']); setItems = si;
  return <ul>{items.map((it, i) => <Row key={keyBy === 'index' ? i : it} label={it} />)}</ul>;
}
for (const keyBy of ['index', 'id']) {
  const host = document.body.appendChild(document.createElement('div'));
  const root = createRoot(host);
  await act(() => root.render(<List keyBy={keyBy} />));
  const milk = host.querySelector('li[data-label="milk"]');
  await act(() => milk.querySelector('button').click());                 // tick milk
  milk.querySelector('input').value = 'semi-skimmed';                     // type into milk's input
  await act(() => setItems(xs => ['bread', ...xs]));                      // insert a new item at the top
  const rows = [...host.querySelectorAll('li')].map(li => `${li.textContent.replace(/^tick/, "")} input="${li.querySelector('input').value}"`);
  console.log(`key=${keyBy}:`.padEnd(11) + rows.join(' | '));
}
```

```text title="Observed: React 19.3.1, jsdom, Node 20.20"
key=index: bread [ticked] input="semi-skimmed" | milk input="" | eggs input=""
key=id:    bread input="" | milk [ticked] input="semi-skimmed" | eggs input=""
```

With **index keys**, inserting "bread" at the top gave it key 0, so React kept the first row's state and DOM input, and bread now shows milk's tick and milk's typed text. With **stable ids** as keys, state stayed with milk. Use ids from the data, never array indexes for lists that can be reordered, filtered or inserted into. Changing a key on purpose is also the way to **reset** a component's state (`<Form key={userId} />`).

## Where state lives

- Keep state as **local** as possible and lift it to the closest common parent only when siblings need it.
- **Derive** what you can during render (`total` from `lines`) instead of storing and syncing it.
- **Server state** (data from APIs, with caching, refetching and staleness) belongs in a library such as TanStack Query, not in hand-written effects.
- Global client state (theme, session, a shopping cart) in context or a small store (Zustand, Redux Toolkit), split so that a change does not re-render the whole app.

## Interview angle

??? question "When does a React component re-render?"
    When its state changes, when its parent re-renders (unless it is memoised and its props are equal by reference), or when a context it reads changes. Updates in the same event are batched into one render, and setting state to an identical value bails out of rendering children.

??? question "Why shouldn't you use the array index as a key?"
    Keys tell React which element is which between renders. With index keys, inserting or reordering items shifts keys, so component state and DOM state such as input values stay at a position and attach to the wrong item. Use stable ids from the data.

??? question "When should you use memo and useCallback?"
    When profiling shows a child re-rendering expensively with unchanged props. memo compares props by reference, so it only helps if objects and functions passed in are stable, which is what useMemo and useCallback provide. Elsewhere they add complexity for no gain.
