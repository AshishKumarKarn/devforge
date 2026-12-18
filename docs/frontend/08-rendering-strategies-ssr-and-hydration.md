---
level: Senior
summary: Rendering strategies for web applications, client-side rendering, server-side rendering, static generation and streaming, React 19 server rendering and hydration observed including a hydration mismatch, Angular SSR, islands and server components, and bundle and caching strategies for Java teams.
objectives:
  - Choose between CSR, SSR, SSG and hybrids per page
  - Explain hydration and avoid hydration mismatches
  - Reduce JavaScript shipped to the browser
related: [frontend/04-how-browsers-render-and-web-vitals.md, frontend/07-angular-signals-components-and-di.md, hld/05-caching/index.md]
refs: [web-rendering, react-hydrate, angular-ssr]
---
# Rendering strategies: SSR and hydration

| Strategy | HTML built | Good for | Costs |
|---|---|---|---|
| **CSR**, client-side rendering | In the browser from an empty shell | Logged-in apps, dashboards behind auth | Blank page until JS loads; weaker LCP and SEO |
| **SSR**, server-side rendering | Per request on a server | Personalised or fast-changing pages that need fast first paint and SEO | A Node server to run, hydration cost |
| **SSG**, static generation | At build time | Docs, marketing, blogs (this site is SSG) | Rebuild or revalidate to change content |
| **Streaming SSR** | Server sends HTML in chunks as data resolves | Pages with slow parts | More moving parts |
| **Islands / server components** | Mostly server HTML, JS only for interactive parts | Content-heavy sites with some interactivity | Framework-specific |

## Server render and hydrate, observed

```jsx title="ssr.jsx"
import './setup.js';
import { useState, act } from 'react';
import { renderToString } from 'react-dom/server';
import { hydrateRoot } from 'react-dom/client';

function Product({ name, cents, renderedAt }) {
  const [qty, setQty] = useState(1);
  return <div><h1>{name}</h1><p>{(cents * qty / 100).toFixed(2)}</p>
    <button onClick={() => setQty(q => q + 1)}>add one</button><small>{renderedAt}</small></div>;
}

// 1. Server: HTML with content, no JavaScript needed to see it
const props = { name: 'Effective Java', cents: 4500, renderedAt: 'server' };
const html = renderToString(<Product {...props} />);
console.log('server HTML:', html);

// 2. Browser: same HTML arrives, then hydrateRoot attaches handlers without re-creating the DOM
const host = document.body.appendChild(document.createElement('div'));
host.innerHTML = html;
const h1Before = host.querySelector('h1');
await act(() => hydrateRoot(host, <Product {...props} />));
console.log('hydrated, same <h1> node reused:', host.querySelector('h1') === h1Before);
await act(() => host.querySelector('button').click());
console.log('after click:', host.querySelector('p').textContent);

// 3. Mismatch: the client renders something different from the server
const host2 = document.body.appendChild(document.createElement('div'));
host2.innerHTML = html;
const errors = [];
await act(() => hydrateRoot(host2, <Product {...props} renderedAt="client" />, { onRecoverableError: e => errors.push(e.message.split('\n')[0]) }));
const origError = console.error;
console.log('mismatch errors reported:', errors.length, '->', errors[0] ?? '(none: text differences are reported via console.error in dev)');
console.log('text after hydration:', host2.querySelector('small').textContent);
```

```text title="Observed: React 19.3.1, jsdom, Node 20.20"
server HTML: <div><h1>Effective Java</h1><p>45.00</p><button>add one</button><small>server</small></div>
hydrated, same <h1> node reused: true
after click: 90.00
mismatch errors reported: 1 -> Hydration failed because the server rendered text didn't match the client. As a result this tree will be regenerated on the client. This can happen if a SSR-ed Client Co
text after hydration: client
```

- The server HTML is visible content before any JavaScript runs, which is what improves LCP.
- **Hydration** attaches event handlers and state to the existing DOM (the `<h1>` node was reused), after which the button works.
- Until hydration finishes the page looks ready but does not respond: a large bundle turns good LCP into bad INP. Ship less JavaScript.
- **Hydration mismatch**: the client rendered different text, React reported an error and regenerated the tree on the client, throwing away the server work. Typical causes: `Date.now()` or random values in render, `window` checks during render, locale-dependent formatting, invalid HTML nesting. Render the same output on both sides and move client-only values into effects.

```mermaid
sequenceDiagram
    %% narration: The browser requests a page. The SSR server calls the Java API for data, renders HTML and streams it. The browser paints
    %% narration: it immediately, then downloads the JavaScript bundle and hydrates, attaching handlers to the existing DOM. Only after
    %% narration: hydration do clicks work.
    participant B as browser
    participant S as SSR server, Node
    participant J as Java API
    B->>S: GET /products/42
    S->>J: GET /api/products/42
    J-->>S: JSON
    S-->>B: HTML with content and serialised data
    B->>B: paint, LCP happens here
    B->>S: fetch JS bundle
    B->>B: hydrate: reuse DOM, attach handlers
    Note over B: interactive only after hydration
```

Angular SSR works the same way (`@angular/ssr`, `ng add @angular/ssr`), with **incremental hydration** to defer hydrating parts of the page until they are visible or used, and **event replay** so clicks before hydration are not lost. The Angular cart in [lesson 7](07-angular-signals-components-and-di.md) was produced by Angular's server renderer.

## Shipping less JavaScript

- **Code-split by route** (`React.lazy`, Angular's `loadComponent` and `@defer` blocks) so each page loads only its code.
- Check bundle composition (source-map-explorer, the bundler's analyse report); one charting or date library can outweigh your whole app.
- **Cache forever, bust by name**: hashed file names (`main.3f9a1c.js`) with `Cache-Control: public, max-age=31536000, immutable`, and `index.html` with `no-cache`, so deploys are picked up immediately ([HTTP caching](../hld/05-caching/index.md)).
- Serve static assets from a CDN; let the Java API serve only APIs. For a single deployable, Spring Boot can serve the built SPA from `static/` with a fallback to `index.html` for client routes.

## Interview angle

??? question "When would you choose SSR over CSR?"
    When first-load performance and SEO matter for public, frequently changing or personalised pages: SSR shows content before JavaScript runs. For logged-in dashboards, CSR is simpler. Static generation beats both for content that changes rarely.

??? question "What is hydration and what can go wrong?"
    Attaching the client framework to server-rendered HTML: reusing the DOM, wiring event handlers and state. Until it completes, the page is not interactive. If the client renders different output from the server (dates, randomness, browser-only APIs during render), a hydration mismatch forces a client re-render and loses the benefit.

??? question "How do you make a single-page app's deploys cache-safe?"
    Content-hashed asset names cached immutably for a year, index.html served with no-cache so it always points to the latest hashes, and old assets kept available for a while so open tabs can still load lazy chunks.
