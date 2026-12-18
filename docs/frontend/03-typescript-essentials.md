---
level: Intermediate
summary: TypeScript for Java developers, structural rather than nominal typing, discriminated unions with narrowing and exhaustive never checks, generics and utility types, strict null checks, and why types are erased so server data still needs runtime validation, compiled and run with TypeScript 7.
objectives:
  - Model domain data with unions and narrowing
  - Use strict mode to catch null and shape errors at compile time
  - Validate untrusted data at run time
related: [frontend/01-javascript-for-java-developers.md, design-patterns/05-state-strategy-and-template-method.md, frontend/07-angular-signals-components-and-di.md]
refs: [ts-narrowing, ts-compat]
---
# TypeScript essentials

TypeScript adds static types to JavaScript and compiles them away. It is the default for Angular and for most React projects. Two differences from Java matter most: **typing is structural**, and **types do not exist at run time**.

## A typed model, compiled and run

```typescript title="payments.ts"
// Discriminated unions, narrowing, structural typing and exhaustiveness
type Payment =
  | { kind: 'card'; last4: string; amountCents: number }
  | { kind: 'upi'; vpa: string; amountCents: number }
  | { kind: 'wallet'; walletId: string; amountCents: number; cashbackCents: number };

function describe(p: Payment): string {
  switch (p.kind) {
    case 'card': return `card ending ${p.last4}`;           // p is narrowed to the card shape here
    case 'upi': return `UPI ${p.vpa}`;
    case 'wallet': return `wallet ${p.walletId} (+${p.cashbackCents} cashback)`;
    default: { const unreachable: never = p; return unreachable; }   // compile error if a kind is not handled
  }
}

interface HasAmount { amountCents: number }
const total = (items: readonly HasAmount[]) => items.reduce((t, i) => t + i.amountCents, 0);

// Structural typing: no 'implements' needed, the shape is enough
const payments: Payment[] = [
  { kind: 'card', last4: '4242', amountCents: 1999 },
  { kind: 'upi', vpa: 'ana@okbank', amountCents: 500 },
  { kind: 'wallet', walletId: 'w-9', amountCents: 1200, cashbackCents: 60 },
];
for (const p of payments) console.log(describe(p));
console.log('total', total(payments));

// Generics with constraints and utility types
function byId<T extends { id: string }>(items: T[]): Record<string, T> {
  return Object.fromEntries(items.map(i => [i.id, i]));
}
type User = { id: string; name: string; email?: string };
const users = byId<User>([{ id: 'u1', name: 'Ana' }, { id: 'u2', name: 'Bo', email: 'bo@example.com' }]);
const patch: Partial<Pick<User, 'name' | 'email'>> = { email: 'ana@example.com' };
console.log({ ...users.u1, ...patch });

// Types are erased: runtime data must still be validated
const fromServer: unknown = JSON.parse('{"kind":"card","last4":42}');
const isCard = (x: unknown): x is Extract<Payment, { kind: 'card' }> =>
  typeof x === 'object' && x !== null && (x as any).kind === 'card' && typeof (x as any).last4 === 'string';
console.log('server payload is a valid card:', isCard(fromServer));
```

```text title="Observed: tsc 7.1.2 --strict, then Node 20.20"
card ending 4242
UPI ana@okbank
wallet w-9 (+60 cashback)
total 3699
{ id: 'u1', name: 'Ana', email: 'ana@example.com' }
server payload is a valid card: false
```

- **Discriminated unions** (`kind` field) are TypeScript's sealed interfaces: `switch (p.kind)` narrows `p` to one shape per case, like a Java pattern-matching switch over a sealed hierarchy ([state machines](../design-patterns/05-state-strategy-and-template-method.md)).
- The `never` default makes the switch **exhaustive**: adding a new kind breaks compilation until it is handled.
- **Structural typing**: `total` accepts anything with `amountCents`; no `implements` needed. Convenient, but two types with the same shape are interchangeable even when they mean different things.
- `Partial`, `Pick`, `Record`, `Extract` derive types from types instead of duplicating them.
- **Types are erased**: `JSON.parse` returns `unknown` in spirit. The payload claimed to be a card but its `last4` was a number; only a runtime check caught it. Validate data at the boundary with a type guard or a schema library (Zod, Valibot), or generate clients from the server's OpenAPI document.

## What strict mode catches

```typescript title="mistakes.ts"
type Payment =
  | { kind: 'card'; last4: string; amountCents: number }
  | { kind: 'upi'; vpa: string; amountCents: number }
  | { kind: 'paylater'; provider: string; amountCents: number };   // new kind added

function describe(p: Payment): string {
  switch (p.kind) {
    case 'card': return `card ending ${p.last4}`;
    case 'upi': return `UPI ${p.vpa}`;
    default: { const unreachable: never = p; return unreachable; }
  }
}
function fee(p: Payment) { return p.last4.length; }
const user: { name: string; email?: string } = { name: 'Ana' };
const domain = user.email.split('@')[1];
const amount: number = '1999';
```

```text title="Observed: tsc 7.1.2 --strict --noEmit"
mistakes.ts(10,22): error TS2322: Type '{ kind: "paylater"; provider: string; amountCents: number; }' is not assignable to type 'never'.
mistakes.ts(13,37): error TS2339: Property 'last4' does not exist on type 'Payment'.
  Property 'last4' does not exist on type '{ kind: "upi"; vpa: string; amountCents: number; }'.
mistakes.ts(15,16): error TS18048: 'user.email' is possibly 'undefined'.
mistakes.ts(16,7): error TS2322: Type 'string' is not assignable to type 'number'.
```

Four bugs, zero run time: the unhandled new payment kind, a property that exists on only one variant, a possibly undefined optional field, and a string where a number belongs. Turn on `strict` from day one; adding it later means fixing thousands of errors.

```mermaid
flowchart LR
    %% narration: TypeScript source is type-checked and compiled to plain JavaScript with the types removed. At run time, data from the
    %% narration: network has no types, so it passes through a runtime validator before the typed code uses it.
    TS["TypeScript source"] --> C{"tsc type check"}
    C -->|errors| E["build fails"]
    C -->|ok| JS["plain JavaScript, types erased"]
    N["JSON from the API, unknown"] --> V["runtime validation: type guard or schema"]
    V -->|valid| JS
    V -->|invalid| X["reject or show an error"]
```

TypeScript 7 is a native port of the compiler, which Microsoft reports as about ten times faster on large projects; the language is the same.

## Interview angle

??? question "How is TypeScript's type system different from Java's?"
    It is structural: compatibility depends on shape, not on declared names or implements clauses. It has union and literal types, narrowing by control flow, and mapped and conditional types. And types are erased at compile time, so there are no runtime type checks or reflection on types.

??? question "How do you model a value that can be one of several shapes?"
    A discriminated union with a literal kind field, handled by switch with narrowing and a never-typed default so the compiler reports any unhandled variant. It is the equivalent of a sealed interface with records and a pattern-matching switch in Java.

??? question "Is data from the API type-safe because it has a TypeScript type?"
    No. The type is only a compile-time claim. Validate untrusted data at run time with type guards or schema validation, or generate types and clients from the API's OpenAPI contract so they stay in sync.
