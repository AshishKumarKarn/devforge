---
level: Intermediate
priority: critical
summary: JavaScript, TypeScript, React and Angular for Java engineers, language semantics and the event loop observed on Node, TypeScript 7, how browsers render and Core Web Vitals, React 19 rendering, keys and effects, Angular 22 signals, components and RxJS compiled ahead of time, SSR and hydration, and front-end security with Spring back ends.
objectives:
  - Read, write and review modern front-end code as a full-stack Java engineer
  - Predict rendering behaviour in React and Angular
  - Integrate a SPA securely and efficiently with Java APIs
related: [spring-security/04-sessions-csrf-headers-and-cors.md, hld/00-foundations/17-networking-for-designers/index.md, devops/index.md]
refs: [mdn-execution-model, react-render-commit, angular-signals, web-vitals]
---
# JavaScript, React and Angular

A front-end course for Java engineers: the language and runtime differences that cause real bugs, how browsers turn code into pixels, how React and Angular decide what to re-render, and how a single-page app should talk to a Spring back end.

How the examples were checked:

- **Every JavaScript, TypeScript, React and Angular example was run**, and its output is shown as an *Observed* block: JavaScript on Node 20.20, TypeScript with the TypeScript 7.1.2 compiler, React 19.3.1 against jsdom, Angular 22.3.4 components compiled ahead of time with `ngc` and rendered by Angular's server renderer, RxJS in virtual time.
- **Java programs** (long ids in JSON, a CORS preflight against a JDK HTTP server) are compiled and run on every build like the rest of DevForge.
- Compiler errors shown (TypeScript strict mode, Angular strict templates) are the real compiler output.

```mermaid
flowchart TD
    J["01 JavaScript for Java developers"] --> E["02 event loop and async"]
    E --> T["03 TypeScript"]
    T --> B["04 browser rendering and Web Vitals"]
    B --> R1["05 React rendering and state"]
    R1 --> R2["06 React hooks and effects"]
    B --> A["07 Angular signals, components and DI"]
    R2 --> S["08 SSR and hydration"]
    A --> S
    S --> X["09 security and Java back ends"]
    X --> Q["10 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Full-stack interview, React** | [JavaScript](01-javascript-for-java-developers.md) → [Event loop](02-the-event-loop-and-async-javascript.md) → [React rendering](05-react-rendering-and-state.md) → [Hooks](06-react-hooks-and-effects.md) → [Interview questions](10-frontend-interview-questions.md) |
| **Full-stack interview, Angular** | [TypeScript](03-typescript-essentials.md) → [Angular](07-angular-signals-components-and-di.md) → [Security](09-frontend-security-and-java-backends.md) → [Interview questions](10-frontend-interview-questions.md) |
| **Integrating a SPA with Spring** | [Long ids and JSON](01-javascript-for-java-developers.md) → [Security, CORS and BFF](09-frontend-security-and-java-backends.md) → [SSR and caching](08-rendering-strategies-ssr-and-hydration.md) |
| **Slow pages** | [Browser rendering and Web Vitals](04-how-browsers-render-and-web-vitals.md) → [SSR and hydration](08-rendering-strategies-ssr-and-hydration.md) |
| **Day before** | [Frontend revision sheet](../quick-revision/frontend/frontend.md) |

## Topic map

<!-- topic-map -->
