---
level: Senior
priority: critical
summary: The Spring MVC request lifecycle from filter to message converter, writing REST controllers, validation, error responses with ProblemDetail, API versioning in Spring Framework 7, and calling other services with RestClient and HTTP service interfaces.
objectives:
  - Trace a request through filters, DispatcherServlet, handler mapping, argument resolution and message conversion
  - Build REST endpoints with validation and consistent RFC 9457 error responses
  - Call other services with RestClient or declarative HTTP service interfaces, with timeouts
related: [spring-boot/07-virtual-threads-and-webflux.md, hld/00-foundations/17-networking-for-designers/05-api-styles.md, spring-boot/08-testing.md]
refs: [framework-mvc, boot-servlet-web, framework-api-versioning, boot-rest-client, rfc9457]
---
# Spring MVC and REST

## The request lifecycle

```mermaid
flowchart TD
    R["HTTP request"] --> F["servlet filters (security, tracing, CORS)"]
    F --> DS["DispatcherServlet"]
    DS --> HM["HandlerMapping: find the controller method (path, method, headers, version)"]
    HM --> HI["HandlerInterceptor.preHandle"]
    HI --> HA["HandlerAdapter: resolve arguments (@PathVariable, @RequestBody via HttpMessageConverter, @Valid)"]
    HA --> C["controller method"]
    C --> RV["return value: object to JSON via HttpMessageConverter"]
    RV --> HI2["postHandle / afterCompletion"]
    C -->|"exception"| EX["HandlerExceptionResolver: @ExceptionHandler in @ControllerAdvice, ProblemDetail"]
```

| Component | Role | Where you customise |
|---|---|---|
| Filter | runs **before** Spring MVC, for every request | security, tracing, request logging |
| `HandlerMapping` | maps request to a method | `@RequestMapping` attributes |
| `HandlerInterceptor` | around the controller, knows the handler | per-endpoint checks, timing |
| Argument resolvers | build method parameters | custom `HandlerMethodArgumentResolver` (for example, current tenant) |
| `HttpMessageConverter` | body ↔ object (JSON with **Jackson 3**, the default in Boot 4) | `JsonMapperBuilderCustomizer` |
| Exception resolvers | turn exceptions into responses | `@RestControllerAdvice` |

With servlet-based MVC each request occupies a thread from start to end; see [virtual threads and WebFlux](07-virtual-threads-and-webflux.md) for what that implies.

## A REST controller

```java
@RestController
@RequestMapping("/api/orders")
class OrderController {
    private final OrderService orders;

    OrderController(OrderService orders) { this.orders = orders; }

    @GetMapping("/{id}")
    OrderView get(@PathVariable long id) {
        return orders.find(id);                                   // 404 handled by the advice below
    }

    @PostMapping
    ResponseEntity<OrderView> create(@Valid @RequestBody CreateOrder cmd,
                                     @RequestHeader("Idempotency-Key") String key,
                                     UriComponentsBuilder uri) {
        OrderView created = orders.create(cmd, key);
        return ResponseEntity.created(uri.path("/api/orders/{id}").build(created.id())).body(created);
    }
}

record CreateOrder(@NotBlank String customerId, @NotEmpty List<@Valid Line> lines) {}
record Line(@NotBlank String sku, @Positive int quantity) {}
```

Good practice: records for request and response types (never expose JPA entities directly), `@Valid` on bodies, `201 Created` with a `Location` header, an idempotency key for operations clients may retry, and thin controllers that delegate to services.

## Errors with ProblemDetail

**RFC 9457** defines a standard JSON error body (`type`, `title`, `status`, `detail`, `instance`, plus extensions). Spring supports it with `ProblemDetail` and `ErrorResponse`; set `spring.mvc.problemdetails.enabled=true` to use it for Spring's own exceptions, and map yours in one place:

```java
@RestControllerAdvice
class ApiErrors {
    @ExceptionHandler(OrderNotFoundException.class)
    ProblemDetail notFound(OrderNotFoundException e) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
        pd.setType(URI.create("https://errors.example.com/order-not-found"));
        pd.setProperty("orderId", e.orderId());
        return pd;
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    ProblemDetail invalid(MethodArgumentNotValidException e) {
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.BAD_REQUEST);
        pd.setTitle("Validation failed");
        pd.setProperty("errors", e.getBindingResult().getFieldErrors().stream()
                .map(f -> Map.of("field", f.getField(), "message", String.valueOf(f.getDefaultMessage()))).toList());
        return pd;
    }
}
```

Never leak stack traces or internal messages to clients; log them with the trace id and return a stable error type.

## API versioning (Spring Framework 7)

Framework 7 adds first-class **API versioning**: the same path can map to different methods by version, resolved from a header, query parameter, path segment or media type.

```java
@RestController
@RequestMapping("/api/accounts/{id}")
class AccountController {
    @GetMapping                      AccountV1 getAny() { /* ... */ return null; }
    @GetMapping(version = "1.1")     AccountV1 getV11() { /* ... */ return null; }
    @GetMapping(version = "1.2+")    AccountV2 getFrom12() { /* ... */ return null; }   // 1.2 and later supported versions
}
```

```properties
spring.mvc.apiversion.use.header=X-Version
spring.mvc.apiversion.default=1.0.0
```

The versioning strategy can also send **deprecation hints** in responses, and the same support exists in `RestClient`, `WebClient`, HTTP service clients, `MockMvc` and `WebTestClient`.

## Calling other services

| Client | Style | Use |
|---|---|---|
| **`RestClient`** | synchronous, fluent | the default for MVC applications, especially with virtual threads |
| **HTTP service interfaces** (`@HttpExchange`) | declarative Java interface, implemented by Spring | typed clients for internal APIs |
| `WebClient` | reactive, non-blocking | WebFlux applications, streaming |
| `RestTemplate` | older synchronous template | maintenance only; prefer `RestClient` in new code |

```java
@HttpExchange("/api/inventory")
interface InventoryClient {
    @GetExchange("/{sku}")
    Stock stock(@PathVariable String sku);

    @PostExchange("/reservations")
    Reservation reserve(@RequestBody ReserveRequest request);
}

@SpringBootApplication
@ImportHttpServices(group = "inventory", types = InventoryClient.class)
class ShopApplication { /* ... */ }
```

```properties
spring.http.serviceclient.inventory.base-url=https://inventory.internal
spring.http.serviceclient.inventory.read-timeout=2s
```

Whatever the client: set **connect and read timeouts** (the defaults can wait far too long), propagate trace headers (automatic with Boot's observability), retry only idempotent calls, and add a circuit breaker or concurrency limit for unreliable dependencies.

## Engineering scenario

A checkout endpoint called a fraud service with a `RestTemplate` built with `new RestTemplate()`, which has no read timeout. When the fraud service hung during a deployment, every Tomcat worker thread blocked on it within two minutes and the whole shop stopped responding, including pages that never call fraud. The fix: a `RestClient` from Boot's builder with a 300 ms connect and 1.5 s read timeout, a concurrency limit on fraud calls, and a fallback that sends orders to manual review when fraud checks are unavailable.

## Common mistakes

- Exposing JPA entities as JSON (lazy-loading exceptions, leaking fields, coupling API to schema).
- Error handling scattered in controllers instead of one `@RestControllerAdvice`.
- HTTP clients without timeouts.
- Business logic in controllers or filters.
- Changing response shapes without a versioning or compatibility plan.

## Interview questions

??? question "Walk through what happens when Spring MVC handles a request."
    Filters run first; `DispatcherServlet` asks handler mappings for the controller method; interceptors' `preHandle` run; the handler adapter resolves arguments (path variables, JSON body via message converters, validation); the method runs; the return value is converted to the response body; interceptors complete. Exceptions go to exception resolvers such as `@ExceptionHandler` methods.

??? question "What is the difference between a filter and an interceptor?"
    Filters are servlet-level, run for every request before Spring MVC and do not know the handler. Interceptors are Spring MVC components that run around a resolved handler method and can inspect it.

??? question "How do you return consistent errors?"
    One `@RestControllerAdvice` that maps exceptions to RFC 9457 `ProblemDetail` responses with stable error types, field errors for validation, no internal details, and the trace id in logs.

??? question "How do you version a REST API in Spring?"
    Framework 7 supports versioned mappings (`@GetMapping(version = "1.2+")`) resolved from a header, parameter, path or media type, with deprecation hints. Prefer additive, backward-compatible changes and use a new version only for breaking changes.

## Exercises

1. Add a `HandlerInterceptor` that rejects requests without an `X-Tenant` header for `/api/**`, returning a ProblemDetail.
2. Write an HTTP service interface for a payments API with three methods, and its timeout configuration.

## Summary

Requests pass through filters, `DispatcherServlet`, handler mapping, interceptors, argument resolution with message converters, the controller and return-value conversion; exceptions go to `@ControllerAdvice`. Use records and validation for request bodies, RFC 9457 `ProblemDetail` for errors, Framework 7 API versioning for breaking changes, and `RestClient` or HTTP service interfaces with timeouts for outgoing calls.
