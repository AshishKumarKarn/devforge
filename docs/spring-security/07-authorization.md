---
level: Senior
priority: critical
summary: Authorization in Spring Security 7 at three levels, URL rules with authorizeHttpRequests, method security with @PreAuthorize and @PostAuthorize compiled against the jars, and object-level checks that stop broken object level authorization (IDOR), shown by a runnable policy that denies what a role-only check allows, plus deny by default and factor authorities.
objectives:
  - Write URL and method rules that deny by default
  - Enforce ownership and tenant checks on individual objects
  - Choose between roles, scopes and policies
related: [hld/00-foundations/19-security-building-blocks/04-authorization-models.md, spring-security/05-jwt-resource-servers.md, spring-security/09-testing-security.md]
refs: [ss-authorize-requests, ss-method, owasp-bola, owasp-authz]
---
# Authorization: URLs, methods and objects

## Three levels

| Level | Question | Spring tool |
|---|---|---|
| URL | may this caller reach this endpoint at all? | `authorizeHttpRequests` |
| Method | may this caller invoke this operation? | `@PreAuthorize`, `@PostAuthorize`, `@PreFilter`, `@PostFilter` |
| Object | may this caller act on **this** record? | ownership and tenant checks in method rules or the service |

URL rules are evaluated in order and the first match wins, so put specific matchers first and finish with `anyRequest().authenticated()` (or `denyAll()`): **deny by default** means a new endpoint is protected before anyone writes a rule for it.

## Method security

Enable with `@EnableMethodSecurity`. This compiles against Spring Security 7.2.1:

```java
import org.springframework.security.access.prepost.PostAuthorize;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    public record Order(String id, String ownerId, String tenant, String status) {}
    public interface OrderRepository { Order findById(String id); void cancel(String id); }

    private final OrderRepository orders;
    public OrderService(OrderRepository orders) { this.orders = orders; }

    // Checked after loading: the caller must own the order, or be support staff.
    @PostAuthorize("returnObject.ownerId() == authentication.name or hasRole('SUPPORT')")
    public Order find(String id) { return orders.findById(id); }

    // Checked before running: a scope, plus a bean that knows the business rules.
    @PreAuthorize("hasAuthority('SCOPE_orders.cancel') and @orderPolicy.canCancel(authentication, #id)")
    public void cancel(String id) { orders.cancel(id); }
}
```

Observed earlier: a token with only `orders.read` calling a `@PreAuthorize("hasAuthority('SCOPE_orders.write')")` method got **403 insufficient_scope**. Method rules run in an AOP proxy, so calls from inside the same class (`this.cancel(...)`) skip them, as with `@Transactional`. Method parameter names in expressions (`#id`) need the `-parameters` compiler flag, which Spring Boot's build plugins set; plain `javac` does not.

## Objects: where most breaches happen

Broken object level authorization (OWASP API1) is checking that the caller may read orders, but not that they may read **this** order. Changing `/orders/o-1` to `/orders/o-2` should not show someone else's order.

```java title="OwnershipCheck.java"
import java.util.*;

/** Role checks answer "may this kind of user do this?"; object checks answer "may this user touch this record?". */
public class OwnershipCheck {
    record User(String id, Set<String> authorities, String tenant) {}
    record Order(String id, String ownerId, String tenant, String status) {}

    static final Map<String, Order> ORDERS = Map.of(
        "o-1", new Order("o-1", "asha", "acme", "PLACED"),
        "o-2", new Order("o-2", "ravi", "acme", "PLACED"),
        "o-3", new Order("o-3", "meera", "globex", "PLACED"));

    /** Like @PreAuthorize("hasAuthority('SCOPE_orders.read')") alone. */
    static boolean roleOnly(User u, Order o, String action) { return u.authorities().contains("SCOPE_orders." + action); }

    /** Role, then tenant, then ownership or a support role, then state. Deny unless every rule allows. */
    static String policy(User u, Order o, String action) {
        if (!u.authorities().contains("SCOPE_orders." + action)) return "deny: missing scope";
        if (!u.tenant().equals(o.tenant())) return "deny: other tenant";
        boolean support = u.authorities().contains("ROLE_SUPPORT");
        if (!o.ownerId().equals(u.id()) && !support) return "deny: not the owner";
        if (action.equals("cancel") && !o.status().equals("PLACED")) return "deny: state " + o.status();
        return "allow";
    }

    public static void main(String[] args) {
        User asha = new User("asha", Set.of("SCOPE_orders.read", "SCOPE_orders.cancel"), "acme");
        User agent = new User("sam", Set.of("SCOPE_orders.read", "ROLE_SUPPORT"), "acme");
        String[][] cases = {{"asha", "o-1", "read"}, {"asha", "o-2", "read"}, {"asha", "o-3", "read"}, {"asha", "o-2", "cancel"},
                            {"sam", "o-2", "read"}, {"sam", "o-3", "read"}, {"sam", "o-1", "cancel"}};
        System.out.printf("%-6s %-5s %-7s %-12s %s%n", "user", "order", "action", "role only", "full policy");
        for (String[] c : cases) {
            User u = c[0].equals("asha") ? asha : agent; Order o = ORDERS.get(c[1]);
            System.out.printf("%-6s %-5s %-7s %-12s %s%n", c[0], c[1], c[2], roleOnly(u, o, c[2]) ? "allow" : "deny", policy(u, o, c[2]));
        }
    }
}
```

```text title="Output"
user   order action  role only    full policy
asha   o-1   read    allow        allow
asha   o-2   read    allow        deny: not the owner
asha   o-3   read    allow        deny: other tenant
asha   o-2   cancel  allow        deny: not the owner
sam    o-2   read    allow        allow
sam    o-3   read    allow        deny: other tenant
sam    o-1   cancel  deny         deny: missing scope
```

The role-only check allowed asha to read another user's order and an order in another tenant. The policy checks scope, then tenant, then ownership (or a support role), then state, and denies unless every step allows. Practical rules:

- **Scope every query by the caller**: `findByIdAndOwnerId(id, userId)` or a tenant filter applied to every query, so a forgotten check returns "not found" instead of someone else's data.
- Return **404** rather than 403 for objects the caller may not see, so ids cannot be probed.
- Keep complex rules in a bean (`@orderPolicy.canCancel(...)`) that is unit-tested on its own.

## Roles, scopes and authorities

- **Authorities** are strings. **Roles** are authorities with a `ROLE_` prefix (`hasRole('ADMIN')` checks `ROLE_ADMIN`). **Scopes** from tokens become `SCOPE_x`.
- Scopes describe what a **client application** may do on the user's behalf; roles describe what the **user** may do. An API often needs both: the right scope and a user with the right role or ownership.
- Spring Security 7 adds **factor authorities** (`FACTOR_PASSWORD`, `FACTOR_BEARER`, `FACTOR_OTT` and others), so a rule can require that a user authenticated with a particular factor, for example a recent one-time code for a payout.

## Engineering scenario

A penetration test found that `GET /api/invoices/{id}` returned any customer's invoice to any logged-in customer: the endpoint required `SCOPE_invoices.read` and nothing else. The fix added `customerId` to the repository query from the authenticated principal, a 404 for misses, and a test per endpoint that a second user cannot read the first user's resource ([testing](09-testing-security.md)).

## Common mistakes

- Only URL rules, no object checks.
- `permitAll` by default with denials added later.
- Ownership checked after the data was loaded and returned to the client.
- Relying on hidden UI buttons instead of server checks.
- `hasRole('ROLE_ADMIN')` (double prefix) or mixing roles and scopes inconsistently.

## Interview questions

??? question "What is IDOR or broken object level authorization, and how do you prevent it?"
    An endpoint checks that the caller is allowed the operation in general but not that they own or may access the specific object, so changing an id exposes other users' data. Prevent it by scoping queries to the caller or tenant, checking ownership in method rules or services, returning 404, and testing with two users.

??? question "When would you use @PostAuthorize?"
    When the decision depends on the loaded object, such as its owner, and loading it has no side effects. For lists, prefer filtering in the query rather than @PostFilter, which loads everything first.

## Exercises

1. Add a "delegate" relationship to `OwnershipCheck`: asha may read ravi's orders while ravi has delegated to her.
2. Rewrite the `@PostAuthorize` rule as a repository query that cannot return other users' orders.

## Summary

Authorize at three levels: URL rules that deny by default, method rules for operations, and object checks for each record. Most real breaches are missing object checks, so scope queries by the caller, return 404, and test with two users. Scopes, roles and factor authorities answer different questions.
