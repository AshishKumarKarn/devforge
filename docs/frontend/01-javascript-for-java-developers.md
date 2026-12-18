---
level: Intermediate
summary: JavaScript for Java developers, loose and strict equality, numbers as doubles and what happens to Java long ids in JSON, closures and let versus var, this binding and arrow functions, classes over prototypes, and shallow versus deep copies, all observed on Node and with a CI-checked Java program.
objectives:
  - Avoid the JavaScript behaviours that surprise Java developers
  - Send numeric ids between Java and JavaScript safely
  - Explain closures, this binding and prototypes
related: [frontend/02-the-event-loop-and-async-javascript.md, frontend/03-typescript-essentials.md, core-java/index.md]
refs: [mdn-safe-integer, mdn-this, mdn-execution-model]
---
# JavaScript for Java developers

The syntax looks familiar; the semantics are different in a handful of places that cause most bugs. This program runs each one:

```javascript title="language.mjs"
// JavaScript traps for Java developers, run on Node
console.log('1. equality');
console.log('   0 == ""        ', 0 == '');
console.log('   "0" == ""      ', '0' == '');
console.log('   null == undefined', null == undefined, '  null === undefined', null === undefined);
console.log('   NaN === NaN    ', NaN === NaN, '  Number.isNaN(NaN)', Number.isNaN(NaN));
console.log('   typeof null    ', typeof null, '  Array.isArray([])', Array.isArray([]));

console.log('2. numbers are 64-bit doubles');
console.log('   0.1 + 0.2       ', 0.1 + 0.2);
console.log('   2**53 + 1       ', 2 ** 53 + 1, '  safe?', Number.isSafeInteger(2 ** 53 + 1));
const json = '{"orderId": 9007199254740993}';
console.log('   JSON.parse id   ', JSON.parse(json).orderId, '  <- a Java long id, silently changed');
console.log('   BigInt          ', 9007199254740993n + 1n);

console.log('3. closures capture variables, not values');
const withVar = [], withLet = [];
for (var i = 0; i < 3; i++) withVar.push(() => i);
for (let j = 0; j < 3; j++) withLet.push(() => j);
console.log('   var:', withVar.map(f => f()).join(','), '  let:', withLet.map(f => f()).join(','));

console.log('4. this depends on how a function is called');
class Counter {
  count = 0;
  inc() { this.count++; return this.count; }
  incArrow = () => { this.count++; return this.count; };
}
const c = new Counter();
const detached = c.inc;
try { detached(); } catch (e) { console.log('   detached method:', e.constructor.name, '-', e.message); }
const arrow = c.incArrow;
console.log('   detached arrow field works:', arrow());
console.log('   bound method works:', c.inc.bind(c)());

console.log('5. classes are sugar over prototypes');
console.log('   Object.getPrototypeOf(c) === Counter.prototype', Object.getPrototypeOf(c) === Counter.prototype);
console.log('   own property? inc:', Object.hasOwn(c, 'inc'), '(shared on the prototype)  incArrow:', Object.hasOwn(c, 'incArrow'), '(one per instance)');

console.log('6. objects are references, spread is shallow');
const a = { user: { name: 'ana' }, tags: ['x'] };
const shallow = { ...a }, deep = structuredClone(a);
shallow.user.name = 'bob';
console.log('   original after shallow edit:', a.user.name, '  deep copy:', deep.user.name);
```

```text title="Observed: Node 20.20"
1. equality
   0 == ""         true
   "0" == ""       false
   null == undefined true   null === undefined false
   NaN === NaN     false   Number.isNaN(NaN) true
   typeof null     object   Array.isArray([]) true
2. numbers are 64-bit doubles
   0.1 + 0.2        0.30000000000000004
   2**53 + 1        9007199254740992   safe? false
   JSON.parse id    9007199254740992   <- a Java long id, silently changed
   BigInt           9007199254740994n
3. closures capture variables, not values
   var: 3,3,3   let: 0,1,2
4. this depends on how a function is called
   detached method: TypeError - Cannot read properties of undefined (reading 'count')
   detached arrow field works: 1
   bound method works: 2
5. classes are sugar over prototypes
   Object.getPrototypeOf(c) === Counter.prototype true
   own property? inc: false (shared on the prototype)  incArrow: true (one per instance)
6. objects are references, spread is shallow
   original after shallow edit: bob   deep copy: ana
```

## What each part means

1. **Use `===`** always. `==` converts types with rules nobody remembers (`0 == ""` but not `"0" == ""`). `NaN` is not equal to itself; use `Number.isNaN`. `typeof null` is `"object"`, a historical bug kept for compatibility.
2. **Every number is a 64-bit double**, like Java's `double`. Integers are exact only up to 2^53 - 1 (`Number.MAX_SAFE_INTEGER`). That matters for Java back ends, below.
3. **Closures capture variables**, not values. `var` is function-scoped, so all three callbacks share one `i`; `let` creates a new binding per iteration. Use `const` and `let` only.
4. **`this` is decided by the call site**, not where the method was defined. A method passed as a callback (`onClick={this.save}`, `setTimeout(obj.run)`) loses its object. Arrow functions take `this` from where they are written; `bind` fixes it explicitly.
5. **Classes are syntax over prototypes**: methods live once on the prototype; arrow-function fields are created per instance.
6. **Spread copies one level**. Nested objects are shared. `structuredClone` deep-copies. Frameworks that compare references (React state, Angular signals) need **new objects** for changes, not mutation.

## Java long ids in JSON

A Java `long` id above 2^53 silently changes when the browser parses it:

```java title="JsonLongIds.java"
/** JavaScript numbers are doubles: a Java long above 2^53 sent as a JSON number changes when a browser parses it. */
public class JsonLongIds {
    public static void main(String[] args) {
        long[] ids = {9_007_199_254_740_991L, 9_007_199_254_740_993L, 1_234_567_890_123_456_789L};
        for (long id : ids) {
            double asJs = (double) id;                                  // what JSON.parse produces
            boolean same = (long) asJs == id;
            System.out.printf("Java %-20d  JavaScript sees %-20.0f  %s%n", id, asJs, same ? "same" : "CHANGED");
        }
        System.out.println("fix: send ids as strings, e.g. Jackson @JsonFormat(shape = STRING) or ToStringSerializer");
    }
}
```

```text title="Output"
Java 9007199254740991      JavaScript sees 9007199254740991      same
Java 9007199254740993      JavaScript sees 9007199254740992      CHANGED
Java 1234567890123456789   JavaScript sees 1234567890123456800   CHANGED
fix: send ids as strings, e.g. Jackson @JsonFormat(shape = STRING) or ToStringSerializer
```

Snowflake-style ids and database sequences pass 2^53 sooner than people expect. Serialise ids as **strings** in APIs (in Jackson, `@JsonFormat(shape = JsonFormat.Shape.STRING)` or a `ToStringSerializer` for `Long`), and treat them as opaque strings in the front end. Money belongs in integer minor units (cents) or decimal strings, never in floating-point arithmetic.

```mermaid
sequenceDiagram
    %% narration: A Spring service returns an order with a long id. If the id is a JSON number, the browser parses it into a double and
    %% narration: rounds it, so the next request asks for a different order. If the id is a JSON string, it survives unchanged.
    participant S as Spring API, Java long id
    participant B as browser, JSON.parse
    S->>B: {"orderId": 9007199254740993}
    B->>B: parsed as a double: 9007199254740992
    B->>S: GET /orders/9007199254740992, wrong order or 404
    Note over S,B: send ids as strings
    S->>B: {"orderId": "9007199254740993"}
    B->>S: GET /orders/9007199254740993, correct
```

## Interview angle

??? question "Why should you use === in JavaScript?"
    `==` applies type coercion with surprising rules (`0 == ""` is true, `"0" == ""` is false). `===` compares without conversion. The exception some teams allow is `x == null`, which checks for both null and undefined.

??? question "What goes wrong when a Java back end sends long ids to a browser?"
    JavaScript numbers are doubles, exact only up to 2^53 - 1. Larger longs are rounded by JSON.parse, so the client uses a different id. Send ids as strings, and use integer cents or decimal strings for money.

??? question "Explain 'this' in JavaScript."
    It is bound at call time: a method call `obj.m()` sets it to obj, a plain call leaves it undefined in strict mode, `new` sets it to the new object, and `bind`, `call` and `apply` set it explicitly. Arrow functions have no own `this` and use the enclosing one, which is why they are used for callbacks.
