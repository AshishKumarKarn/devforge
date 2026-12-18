---
level: Intermediate
priority: critical
summary: One-page revision of JavaScript, TypeScript, React and Angular for Java engineers, language traps, event loop, async patterns, TypeScript unions and erasure, rendering and Web Vitals, React re-renders, keys and effects, Angular signals, DI and RxJS, SSR and hydration, and front-end security.
related: [frontend/index.md, frontend/10-frontend-interview-questions.md, quick-revision/spring-security/spring-security.md]
refs: [mdn-execution-model, web-vitals]
---
# Frontend revision sheet

## JavaScript

- `===` always; `NaN !== NaN`; `typeof null === "object"`.
- Numbers are doubles: integers exact to 2^53 - 1. **Send Java long ids as strings.** Money in cents.
- `let`/`const`, closures capture variables; `this` set by the call site, arrows inherit it; spread is shallow, `structuredClone` deep.

## Event loop and async

- Task → all microtasks (promises, await) → render → next task. Long tasks freeze input and paint (INP).
- Independent calls: `Promise.all` (fail fast), `allSettled` (partial), `any` (first success). `fetch` has no timeout: `AbortSignal.timeout`. Drop stale responses.

## TypeScript

- Structural typing; discriminated unions + `never` default = exhaustive; `strict` on; types erased → validate API data (guards, Zod) or generate from OpenAPI.

## Browser

- HTML → DOM, CSS → CSSOM (render-blocking), render tree → layout → paint → composite. `defer` scripts; animate `transform`/`opacity`; batch reads before writes.
- Web Vitals at p75: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1. Measure real users.

## React

- State change re-renders component and children; updates batched; same value bails out. `memo` needs stable props (`useCallback`/`useMemo`).
- Keys = identity: stable ids, never indexes for changing lists. Key change resets state.
- Effects: correct deps, cleanup (StrictMode runs setup twice in dev), abort fetches. Derive instead of syncing; server state in a query library.

## Angular

- Signals: `computed` lazy, cached, glitch-free; `effect` for side effects only. Signal `input()`, `@for` with `track`, `@if`, standalone `imports`, `inject()` with hierarchical injectors.
- Zoneless by default (v21+): signals drive change detection. Strict templates type-check bindings.
- RxJS: `switchMap` latest wins (search), `concatMap` ordered, `exhaustMap` ignore while busy, `mergeMap` parallel.

## Rendering and security

- CSR, SSR, SSG, streaming, islands. Hydration reuses DOM; mismatch → client re-render. Code-split; hashed assets immutable, `index.html` no-cache.
- XSS: frameworks escape; beware `dangerouslySetInnerHTML`, `bypassSecurityTrust*`; CSP with nonces.
- CORS: browser-enforced, explicit origins, no `*` with credentials, `Vary: Origin`; same origin avoids it.
- BFF with `HttpOnly; Secure; SameSite` cookie + CSRF token (`XSRF-TOKEN` → `X-XSRF-TOKEN`); no tokens in `localStorage`.
