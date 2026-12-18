---
level: Intermediate
summary: How browsers turn HTML, CSS and JavaScript into pixels, the critical rendering path and render-blocking resources, layout, paint and compositing, layout thrashing and how to avoid it, and the Core Web Vitals LCP, INP and CLS with their thresholds and how to measure them in the field.
objectives:
  - Explain the steps from bytes to pixels and what blocks them
  - Avoid layout thrashing and long tasks
  - Measure and improve LCP, INP and CLS
related: [frontend/02-the-event-loop-and-async-javascript.md, frontend/08-rendering-strategies-ssr-and-hydration.md, hld/00-foundations/17-networking-for-designers/03-http-versions.md]
refs: [web-crp, web-vitals, web-inp]
---
# How browsers render, and Web Vitals

## From bytes to pixels

```mermaid
sequenceDiagram
    %% narration: The browser requests the HTML and parses it into the DOM. CSS is fetched and parsed into the CSSOM, and rendering waits
    %% narration: for it. Classic scripts block parsing unless deferred. DOM and CSSOM combine into a render tree, then layout computes
    %% narration: geometry, paint fills pixels, and the compositor assembles layers on the GPU. The first paint and the largest
    %% narration: contentful paint follow.
    participant N as network
    participant P as HTML parser
    participant C as CSS engine
    participant J as JavaScript engine
    participant R as layout, paint, composite
    N->>P: HTML bytes, streamed
    P->>N: request CSS, render-blocking
    P->>N: request script with defer, does not block parsing
    N->>C: CSS arrives, build CSSOM
    P->>P: DOM built
    C->>R: DOM plus CSSOM to render tree
    R->>R: layout computes boxes, paint fills pixels, compositor draws layers
    J->>J: deferred scripts run after parsing
    Note over R: first contentful paint, then largest contentful paint
```

- **CSS blocks rendering** (the browser will not paint unstyled content), and **classic `<script>` blocks parsing**. Use `defer` or `type="module"` for scripts, inline only the critical CSS, and load the rest without blocking.
- **Layout** (geometry) is expensive and can cascade to the whole page; **paint** fills pixels; **compositing** moves layers on the GPU. Animating `transform` and `opacity` needs only compositing; animating `width`, `top` or `margin` re-runs layout every frame.
- Help the preload scanner: `<link rel="preload">` for the hero image and key fonts, `fetchpriority="high"` on the LCP image, `loading="lazy"` for images below the fold, and HTTP/2 or HTTP/3 ([HTTP versions](../hld/00-foundations/17-networking-for-designers/03-http-versions.md)).

## Layout thrashing

Reading layout (`offsetHeight`, `getBoundingClientRect`) after writing styles forces the browser to compute layout synchronously. In a loop, that is one layout per iteration:

```javascript
// Thrashing: read, write, read, write... forces a layout on every read
for (const card of cards) {
  const h = header.offsetHeight;          // read: forces layout if styles changed
  card.style.marginTop = h + 'px';        // write: invalidates layout again
}

// Batched: all reads, then all writes. One layout.
const h = header.offsetHeight;
for (const card of cards) card.style.marginTop = h + 'px';

// Or let the framework batch DOM writes, and schedule visual work per frame
requestAnimationFrame(() => progress.style.transform = `scaleX(${ratio})`);
```

React and Angular batch DOM writes for you; the problem returns in custom DOM code, charts and drag-and-drop.

## Core Web Vitals

Google's user-experience metrics, measured from real users at the **75th percentile**:

| Metric | Measures | Good | Common fixes |
|---|---|---|---|
| **LCP**, Largest Contentful Paint | Loading: when the main content appears | ≤ 2.5 s | Server render or cache HTML, preload and prioritise the hero image, cut render-blocking CSS and JS, CDN |
| **INP**, Interaction to Next Paint | Responsiveness: delay from input to the next frame, worst interactions | ≤ 200 ms | Break up long tasks, less JavaScript, cheaper re-renders, yield to the event loop |
| **CLS**, Cumulative Layout Shift | Visual stability: content jumping | ≤ 0.1 | Width and height on images and embeds, reserved space for ads and late content, `font-display` with matched fallback fonts |

Measure in the field, not only in a lab run on a fast laptop:

```javascript
// Real-user monitoring with the web-vitals library, sent to your own endpoint
import { onLCP, onINP, onCLS } from 'web-vitals';

function send(metric) {
  navigator.sendBeacon('/rum', JSON.stringify({
    name: metric.name, value: metric.value, rating: metric.rating, page: location.pathname,
  }));
}
onLCP(send); onINP(send); onCLS(send);

// Long tasks (over 50 ms) that hurt INP, from the browser's own API
new PerformanceObserver(list => {
  for (const e of list.getEntries()) console.warn('long task', Math.round(e.duration), 'ms');
}).observe({ type: 'longtask', buffered: true });
```

A Java back end can receive the beacons at a small endpoint and publish them as metrics (Micrometer histograms per page), so front-end performance sits on the same dashboards and SLOs as the API ([SLOs](../devops/07-slos-alerting-and-incidents.md)).

## Interview angle

??? question "What is the critical rendering path?"
    The steps from HTML to pixels: parse HTML into the DOM, CSS into the CSSOM, combine them into a render tree, compute layout, paint and composite. CSS blocks rendering and classic scripts block parsing, so optimising it means less and deferred JavaScript, critical CSS first, and prioritising the resources the first view needs.

??? question "What are the Core Web Vitals?"
    LCP for loading (good at or under 2.5 s), INP for responsiveness (at or under 200 ms) and CLS for visual stability (at or under 0.1), each measured at the 75th percentile of real users.

??? question "What is layout thrashing?"
    Interleaving DOM writes with reads of layout properties, which forces the browser to recompute layout synchronously on every read. Batch reads before writes, use transforms for animation, and let frameworks or requestAnimationFrame batch DOM updates.
