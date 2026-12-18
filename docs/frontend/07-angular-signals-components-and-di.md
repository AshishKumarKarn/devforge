---
level: Senior
summary: Modern Angular for Java developers, signals and computed values with laziness and caching observed on Angular 22.3, standalone components with signal inputs, control flow and dependency injection compiled ahead of time with ngc and server-rendered, strict template type checking, zoneless change detection, and RxJS switchMap versus mergeMap shown in virtual time.
objectives:
  - Build components with signals, signal inputs and dependency injection
  - Explain zoneless change detection driven by signals
  - Use RxJS operators that cancel stale requests
related: [frontend/06-react-hooks-and-effects.md, spring-boot/01-ioc-container-and-beans.md, java-concurrency/06-reactive-streams-and-backpressure.md]
refs: [angular-signals, angular-inputs, angular-control-flow, angular-di, angular-zoneless, rxjs-switchmap]
---
# Angular: signals, components and DI

Angular feels familiar to Spring developers: classes, decorators, **dependency injection**, TypeScript everywhere and an opinionated structure. Modern Angular (v17 onwards, here 22.3) adds **signals** for reactive state, standalone components and built-in control flow.

## Signals

```typescript title="signals.ts"
import { signal, computed } from '@angular/core';

const price = signal(1200);
const qty = signal(1);
const coupon = signal<string | null>(null);
let runs = 0;
const subtotal = computed(() => { runs++; return price() * qty(); });
const total = computed(() => coupon() === 'TENOFF' ? Math.round(subtotal() * 0.9) : subtotal());

console.log('lazy: computed has run', runs, 'times before anyone reads it');
console.log('total', total(), '| runs', runs);
console.log('read again, cached:', total(), '| runs', runs);
qty.set(3); price.set(1000);
console.log('two writes, one recompute on read:', total(), '| runs', runs);
coupon.set('TENOFF');
console.log('coupon only, subtotal not recomputed:', total(), '| runs', runs);
```

```text title="Observed: @angular/core 22.3.4, Node 20.20"
lazy: computed has run 0 times before anyone reads it
total 1200 | runs 1
read again, cached: 1200 | runs 1
two writes, one recompute on read: 3000 | runs 2
coupon only, subtotal not recomputed: 2700 | runs 2
```

A **signal** holds a value and knows who reads it. A **computed** is lazy (nothing ran until it was read), cached (a second read did not recompute), and recomputes once however many inputs changed. Changing only the coupon recomputed `total` but not `subtotal`. Angular uses this dependency graph to know exactly which components need re-rendering.

## A component, compiled ahead of time

```typescript title="cart.ts"
import '@angular/compiler';   // components below are compiled ahead of time by ngc; this links Angular's own partially compiled libraries at run time (the CLI does that at build time)
import { Component, Injectable, inject, signal, computed, effect, input, provideZonelessChangeDetection, ApplicationRef } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { renderApplication } from '@angular/platform-server';

@Injectable({ providedIn: 'root' })
export class PriceService {
  private prices: Record<string, number> = { book: 1200, pen: 150 };
  price(sku: string) { return this.prices[sku] ?? 0; }
}

@Component({
  selector: 'app-line',
  template: `<li>{{ sku() }} x {{ qty() }} = {{ qty() * prices.price(sku()) }}</li>`,
})
export class LineComponent {
  sku = input.required<string>();                 // signal inputs
  qty = input(1);
  prices = inject(PriceService);                  // dependency injection
}

@Component({
  selector: 'app-cart',
  imports: [LineComponent],
  template: `
    <h1>Cart ({{ count() }} items)</h1>
    <ul>
      @for (line of lines(); track line.sku) {
        <app-line [sku]="line.sku" [qty]="line.qty" />
      } @empty { <li>empty</li> }
    </ul>
    @if (total() >= 2000) { <p>Free shipping</p> } @else { <p>Shipping 499</p> }
    <p>Total {{ total() }}</p>`,
})
export class CartComponent {
  private prices = inject(PriceService);
  lines = signal([{ sku: 'book', qty: 1 }, { sku: 'pen', qty: 2 }]);
  count = computed(() => this.lines().reduce((n, l) => n + l.qty, 0));
  total = computed(() => this.lines().reduce((t, l) => t + l.qty * this.prices.price(l.sku), 0));
  constructor() {
    effect(() => console.log(`  effect: total is ${this.total()}`));
    this.add('book');                             // state change before first render
  }
  add(sku: string) { this.lines.update(ls => ls.map(l => l.sku === sku ? { ...l, qty: l.qty + 1 } : l)); }
}

const html = await renderApplication(
  (context) => bootstrapApplication(CartComponent, { providers: [provideZonelessChangeDetection()] }, context),
  { document: '<html><body><app-cart></app-cart></body></html>', url: '/' });
const body = html.slice(html.indexOf('<app-cart'), html.indexOf('</app-cart>') + 11)
  .replace(/<!--[^>]*-->/g, '').replace(/ (ng-version|ng-server-context|_nghost|_ngcontent)[^ >]*/g, '');
console.log('server-rendered HTML:\n  ' + body);
```

```text title="Observed: compiled with ngc 22.3.4 (strictTemplates), server-rendered on Node 20.20"
  effect: total is 2700
server-rendered HTML:
  <app-cart><h1>Cart (4 items)</h1><ul><app-line><li>book x 2 = 2400</li></app-line><app-line><li>pen x 2 = 300</li></app-line></ul><p>Free shipping</p><p>Total 2700</p></app-cart>
```

- **Standalone components** declare what their template uses in `imports`; no NgModules needed.
- `input()` and `input.required()` are **signal inputs**: the template reads them as functions, and the compiler knows their types.
- `@for` requires `track` (the equivalent of React keys), and `@empty` handles the empty list. `@if`/`@else` replace `*ngIf`.
- `inject(PriceService)` resolves a dependency, like constructor injection in Spring. `providedIn: 'root'` makes it an application-wide singleton; providers on a component give each component subtree its own instance, a hierarchy Spring does not have.
- `effect` runs side effects when signals it reads change (logging, syncing to `localStorage`). Do not use it to set other signals; use `computed` (or `linkedSignal`) for derived state.

## Strict templates

Angular's compiler type-checks templates too. Binding a string to the numeric `qty` input and misspelling `total` fail the build:

```text title="Observed: ngc 22.3.4 with strictTemplates"
src/bad.ts:29:37 - error TS2322: Type 'string' is not assignable to type 'number'.
src/bad.ts:33:17 - error TS2551: Property 'totl' does not exist on type 'CartComponent'. Did you mean 'total'?
```

## Change detection without zone.js

Older Angular used zone.js to patch every browser API and re-check the whole component tree after any event. **Zoneless** change detection (the default since Angular 21, so `provideZonelessChangeDetection()` in `cart.ts` is optional) relies on signals instead: a component is refreshed when a signal it read changes, or an event in its template fires. Use signals (or the `async` pipe) for state; mutating a plain field from a `setTimeout` no longer updates the screen.

```mermaid
sequenceDiagram
    %% narration: A click handler updates the lines signal. The signal marks the computed values and the components that read them as
    %% narration: dirty and schedules change detection. Angular refreshes only those views, recomputing count and total lazily, and
    %% narration: updates the DOM. Components that read nothing that changed are skipped.
    participant U as click handler
    participant S as lines signal
    participant G as computed count and total
    participant CD as change detection scheduler
    participant V as CartComponent view
    U->>S: lines.update(add book)
    S->>G: mark dependents dirty
    S->>CD: schedule a refresh for views that read it
    CD->>V: refresh CartComponent
    V->>G: read count() and total(), recompute once
    V->>V: patch the changed text nodes
```

## RxJS for streams

Angular's `HttpClient`, router and forms expose **RxJS Observables**. Signals are for state; Observables are for events over time. The typeahead below runs in virtual time with RxJS's `TestScheduler`, so it is deterministic:

```typescript title="typeahead.ts"
import { TestScheduler } from 'rxjs/testing';
import { debounceTime, distinctUntilChanged, switchMap, mergeMap, map, filter } from 'rxjs';

// Virtual time: each character is 1 ms. Server latency depends on the query.
const latency: Record<string, string> = { ja: '50ms (r|)', jav: '5ms (r|)', java: '5ms (r|)' };   // 'ja' is a slow query
for (const [name, flatten] of [['mergeMap', mergeMap], ['switchMap', switchMap]] as const) {
  const scheduler = new TestScheduler(() => {});
  scheduler.run(({ hot, cold, expectObservable, flush }) => {
    //            typing: j a     (pause)  v       a
    const input = hot('a 1ms b 30ms c 2ms d 40ms |', { a: 'j', b: 'ja', c: 'jav', d: 'java' });
    const results: string[] = [];
    input.pipe(
      filter(q => q.length >= 2),
      debounceTime(20),                 // wait for a 20 ms pause in typing
      distinctUntilChanged(),
      flatten((q: string) => cold(latency[q], { r: `results(${q})` })),
    ).subscribe(r => results.push(r));
    flush();
    console.log(`${name.padEnd(9)} screen shows, in order: ${results.join(', ')}  -> final: ${results.at(-1)}`);
  });
}
```

```text title="Observed: RxJS 7, virtual time"
mergeMap  screen shows, in order: results(java), results(ja)  -> final: results(ja)
switchMap screen shows, in order: results(java)  -> final: results(java)
```

With `mergeMap`, the slow "ja" response arrived after "java" and the screen ended on the wrong results. `switchMap` unsubscribes from the previous inner request (and `HttpClient` cancels the HTTP call) when a new query arrives. The choice of flattening operator is a correctness decision: `switchMap` for search, `concatMap` for ordered writes, `exhaustMap` to ignore double-submits, `mergeMap` for independent parallel work. Convert between the two worlds with `toSignal` and `toObservable`.

## Interview angle

??? question "What are Angular signals and why were they introduced?"
    Reactive values that track who reads them. computed values are lazy and cached, effects run when dependencies change. They let Angular know precisely which views depend on which state, enabling zoneless, fine-grained change detection instead of checking the whole tree after every event patched by zone.js.

??? question "switchMap, mergeMap, concatMap or exhaustMap?"
    switchMap cancels the previous inner observable (typeahead, latest wins), mergeMap runs all concurrently (independent work, results may be out of order), concatMap queues in order (sequential writes), exhaustMap ignores new values while one is running (prevent double submit).

??? question "How does Angular dependency injection compare with Spring's?"
    Both inject by type with singletons by default. Angular's injectors are hierarchical: providers can be scoped to the root, a route or a component subtree, each getting its own instance. inject() works in constructors and field initialisers, and tests override providers much like Spring test configuration.
