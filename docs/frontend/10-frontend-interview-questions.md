---
level: Senior
priority: critical
summary: Frontend interview questions for full-stack Java engineers, JavaScript semantics and the event loop, TypeScript, browser rendering and Web Vitals, React rendering, keys and effects, Angular signals, RxJS and DI, SSR and hydration, and front-end security with Java back ends, with model answers and a design exercise.
objectives:
  - Answer front-end questions with precise mechanisms
  - Design a front end and its integration with a Java back end
related: [frontend/index.md, quick-revision/frontend/frontend.md, spring-security/11-spring-security-interview-questions.md]
refs: [mdn-execution-model, react-render-commit, angular-signals]
---
# Frontend interview questions

??? question "What surprises Java developers in JavaScript?"
    Coercing == (use ===), all numbers being doubles (long ids above 2^53 change), closures capturing variables, this bound at call time, and shallow copies. [Lesson 1](01-javascript-for-java-developers.md)

??? question "Explain the event loop."
    One task runs to completion, then all microtasks drain, then the browser may render, then the next task. Long tasks block input and paint. [Lesson 2](02-the-event-loop-and-async-javascript.md)

??? question "Sequential await or Promise.all?"
    Independent calls should run in parallel with Promise.all (or allSettled for partial failure). Add timeouts with AbortSignal and drop stale responses. [Lesson 2](02-the-event-loop-and-async-javascript.md)

??? question "Structural typing and type erasure in TypeScript?"
    Compatibility by shape, not name; types vanish at run time, so validate API data. Discriminated unions with never give exhaustive checks. [Lesson 3](03-typescript-essentials.md)

??? question "What are the Core Web Vitals and how do you improve them?"
    LCP ≤ 2.5 s (server render, prioritise the hero), INP ≤ 200 ms (less JS, break long tasks), CLS ≤ 0.1 (reserve space). Measure real users at p75. [Lesson 4](04-how-browsers-render-and-web-vitals.md)

??? question "When does React re-render, and what do memo and keys do?"
    On state, parent or context change; memo skips children with referentially equal props; keys give list items identity so state stays with the right item. [Lesson 5](05-react-rendering-and-state.md)

??? question "Common useEffect bugs?"
    Stale closures, missing cleanup (exposed by StrictMode), fetch races, and effects that should be derived values or event handlers. [Lesson 6](06-react-hooks-and-effects.md)

??? question "Signals versus RxJS in Angular?"
    Signals for synchronous state with lazy computed values and fine-grained, zoneless change detection; RxJS for event streams with cancellation (switchMap) and time operators. [Lesson 7](07-angular-signals-components-and-di.md)

??? question "SSR, hydration and mismatches?"
    Server HTML gives early content; hydration makes it interactive; different client output causes a mismatch and a client re-render. [Lesson 8](08-rendering-strategies-ssr-and-hydration.md)

??? question "XSS, CORS and CSRF in a SPA with a Spring API?"
    Framework escaping plus CSP; explicit CORS origins with credentials (or same origin); HttpOnly SameSite cookies through a BFF with CSRF tokens. [Lesson 9](09-frontend-security-and-java-backends.md)

## Design exercise

??? question "Design the front end of an e-commerce site backed by Spring microservices."
    Server-render or statically generate public catalogue pages for LCP and SEO, with route-level code splitting and immutable hashed assets on a CDN; client-render the logged-in account area. A backend-for-frontend handles OAuth login and keeps tokens server-side, giving the browser an HttpOnly session cookie with CSRF protection; the BFF aggregates calls to the product, cart and order services. Server state through a query cache with cancellation; cart state in a small store. Types generated from OpenAPI, ids as strings. Strict CSP, real-user Web Vitals sent to the same observability stack as the APIs, with SLOs on LCP and INP, and feature flags for gradual releases.
