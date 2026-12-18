---
level: Senior
summary: Enterprise application patterns, repository, specification and unit of work in a runnable program, data transfer objects and mapping, service layer and domain model versus transaction script and anemic models, and how Spring Data and JPA implement these patterns.
objectives:
  - Separate domain logic from persistence with repositories
  - Compose query rules with specifications
  - Choose between transaction script and a rich domain model
related: [hibernate-jpa/index.md, microservices/index.md, lld/01-foundations/02-object-modelling.md]
refs: [fowler-eaa, fowler-repository, fowler-uow, fowler-spec, fowler-anemic]
---
# Enterprise patterns

Martin Fowler's *Patterns of Enterprise Application Architecture* named the patterns that every database-backed application reinvents. JPA and Spring Data implement many of them for you, so knowing them explains what those frameworks are doing.

## Repository, specification and unit of work

```java title="Enterprise.java"
import java.util.*;
import java.util.function.Predicate;

/** Repository hides storage behind a collection-like interface; Specification makes query rules composable; Unit of Work commits all changes together. */
public class Enterprise {
    record Order(String id, String customer, long cents, String status) {}

    interface Spec extends Predicate<Order> {
        static Spec status(String s) { return o -> o.status().equals(s); }
        static Spec over(long cents) { return o -> o.cents() > cents; }
        static Spec customer(String c) { return o -> o.customer().equals(c); }
        default Spec and(Spec other) { return o -> test(o) && other.test(o); }
        default Spec or(Spec other) { return o -> test(o) || other.test(o); }
    }

    interface OrderRepository { Optional<Order> byId(String id); List<Order> find(Spec spec); void save(Order o); }

    static final class InMemoryOrders implements OrderRepository {        // a JPA or JDBC version would translate Spec to SQL
        final Map<String, Order> rows = new TreeMap<>();
        public Optional<Order> byId(String id) { return Optional.ofNullable(rows.get(id)); }
        public List<Order> find(Spec s) { return rows.values().stream().filter(s).toList(); }
        public void save(Order o) { rows.put(o.id(), o); }
    }

    static final class UnitOfWork {
        private final OrderRepository repo; private final Map<String, Order> dirty = new LinkedHashMap<>();
        UnitOfWork(OrderRepository repo) { this.repo = repo; }
        void register(Order o) { dirty.put(o.id(), o); }
        void commit(boolean failBeforeEnd) {
            List<Order> pending = List.copyOf(dirty.values());
            if (failBeforeEnd) { dirty.clear(); throw new IllegalStateException("validation failed, nothing written"); }
            pending.forEach(repo::save); dirty.clear();                    // a database UoW wraps this in one transaction
        }
    }

    public static void main(String[] args) {
        InMemoryOrders repo = new InMemoryOrders();
        List.of(new Order("o1", "ana", 12_000, "PAID"), new Order("o2", "ben", 3_000, "PAID"), new Order("o3", "ana", 900, "PENDING"), new Order("o4", "cy", 50_000, "PENDING"))
            .forEach(repo::save);
        System.out.println("paid and over 50.00: " + repo.find(Spec.status("PAID").and(Spec.over(5_000))).stream().map(Order::id).toList());
        System.out.println("ana's or over 400.00: " + repo.find(Spec.customer("ana").or(Spec.over(40_000))).stream().map(Order::id).toList());

        UnitOfWork uow = new UnitOfWork(repo);
        uow.register(new Order("o3", "ana", 900, "PAID")); uow.register(new Order("o5", "dee", 700, "PENDING"));
        try { uow.commit(true); } catch (IllegalStateException e) { System.out.println("commit 1: " + e.getMessage() + ", o5 present: " + repo.byId("o5").isPresent()); }
        uow.register(new Order("o3", "ana", 900, "PAID")); uow.register(new Order("o5", "dee", 700, "PENDING"));
        uow.commit(false);
        System.out.println("commit 2: o3 " + repo.byId("o3").get().status() + ", o5 present: " + repo.byId("o5").isPresent());
    }
}
```

```text title="Output"
paid and over 50.00: [o1]
ana's or over 400.00: [o1, o3, o4]
commit 1: validation failed, nothing written, o5 present: false
commit 2: o3 PAID, o5 present: true
```

| Pattern | What it does | In Spring and JPA |
|---|---|---|
| **Repository** | A collection-like interface for aggregates; hides queries and storage | Spring Data `JpaRepository`, `CrudRepository`; one per aggregate root, not per table |
| **Specification** | Business rules as composable predicates | Spring Data JPA `Specification` with `and`/`or`, translated to SQL `WHERE` |
| **Unit of work** | Tracks changes and writes them together in one transaction | The JPA persistence context: dirty checking and flush at commit ([Hibernate course](../hibernate-jpa/index.md)) |
| **Identity map** | One object per database row in a session | The persistence context's first-level cache |
| **Data mapper** | Moves data between objects and tables, keeping them independent | Hibernate itself |

```mermaid
sequenceDiagram
    %% narration: The service loads an order through the repository, changes it, and registers a new one. At commit the unit of work,
    %% narration: which is the JPA persistence context, flushes both changes in one transaction. If validation fails first, nothing is written.
    participant S as OrderService
    participant R as OrderRepository
    participant U as unit of work, persistence context
    participant DB as database
    S->>R: findById o3
    R->>U: load into the context
    U->>DB: SELECT
    S->>S: o3.pay(), change tracked
    S->>R: save new order o5
    R->>U: register o5
    S->>U: commit
    U->>DB: UPDATE o3 and INSERT o5 in one transaction
    Note over U,DB: on exception before commit, both changes are discarded
```

## Service layer, domain model, DTOs

- **Transaction script**: one service method per use case with the logic inline. Simple and fine for CRUD-heavy apps.
- **Domain model**: logic lives in the entities and value objects (`order.pay(payment)` enforces its own rules, like the [state machine](05-state-strategy-and-template-method.md)). Pays off when rules are rich.
- **Anemic domain model**: entities that are only getters and setters, with all rules in services. Not wrong in itself, but if rules are complex they end up duplicated across services.
- **DTOs** decouple the API from entities: never serialise JPA entities directly (lazy loading surprises, leaking internal fields, mass assignment). Records make DTOs cheap; map explicitly or with MapStruct.

## Interview angle

??? question "What is the repository pattern and how does Spring Data implement it?"
    A collection-like abstraction over storage for aggregate roots, so domain code does not deal with queries or persistence technology. Spring Data generates implementations of repository interfaces at runtime (as proxies), deriving queries from method names, @Query annotations or Specifications.

??? question "How does JPA implement unit of work?"
    The persistence context tracks every loaded and persisted entity, detects changes by dirty checking, and flushes all inserts, updates and deletes in one transaction at commit (or before queries that need them). It also acts as an identity map: one instance per row per context.
