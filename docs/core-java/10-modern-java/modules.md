---
level: Intermediate
objectives:
  - Explain reliable configuration and strong encapsulation
  - Read and write a module descriptor with services
  - Decide whether an application needs modules at all
prereqs: [core-java/09-java-evolution/java-9-to-17.md]
related: [core-java/11-jvm/class-loading.md]
refs: [jep261, jep403, jls8, migrate]
---
# The module system

## Why modules

The class path is a flat list of jars, and this causes three problems:

1. **Missing jars are found late**, as `NoClassDefFoundError` in production.
2. **`public` means public to everyone**, so internal packages such as `sun.misc` became de facto API.
3. **The JDK was monolithic.** A small service carried CORBA and Swing.

Modules answer with *reliable configuration* (dependencies are declared and checked at start-up), *strong encapsulation* (only exported packages are accessible) and a JDK that can be trimmed.

## A descriptor

```java
module com.shop.payment {
    requires java.sql;
    requires transitive com.shop.money;      // consumers of payment also read money
    exports com.shop.payment.api;            // compile-time and run-time access
    opens com.shop.payment.entity to org.hibernate.orm.core;   // reflection only
    uses com.shop.payment.spi.Gateway;       // ServiceLoader consumer
    provides com.shop.payment.spi.Gateway with com.shop.payment.internal.StripeGateway;
}
```

| Directive | Compile against it | Deep reflection |
|---|---|---|
| nothing | no | no |
| `exports p` | public types | public members only |
| `opens p` | no | yes, including private |

## Kinds of module

```mermaid
flowchart LR
    N["Named: has module-info"] -->|"cannot read"| U["Unnamed: everything on the class path"]
    A["Automatic: plain jar on the module path"] -->|reads| U
    N -->|requires| A
    U -->|"reads all exported packages"| N
```

Automatic modules are the bridge for migration. Their names come from `Automatic-Module-Name` in the manifest, or else from the file name, which is fragile. Libraries should set the manifest entry even when they do not modularize.

Other rules: no cycles between modules at compile time, and no **split packages**, meaning that one package must not occur in two modules.

## Do you need them?

- **Libraries**: worth it. At least set the automatic module name and respect JDK encapsulation.
- **JDK consumers**: everyone benefits from `jlink`, even without modularizing the application.
- **Typical Spring applications**: usually stay on the class path. The gain is small against reflection-heavy frameworks and split packages. Use ArchUnit, Spring Modulith or build modules for internal boundaries.

This is an honest senior answer: understand the mechanism, and do not adopt it for its own sake.

## Interview questions

??? question "A public class in a non-exported package: who can use it?"
    Only code in the same module. Accessibility now means: public **and** exported **and** the consumer reads the module.

??? question "Why do I get InaccessibleObjectException although I use the class path?"
    Your code is in the unnamed module, but the JDK is made of named modules, which are strongly encapsulated since 17. Reflection into a non-open package fails. Upgrade the library or use `--add-opens`.

??? question "How do modules relate to class loaders?"
    They are orthogonal. Modules define readability and access; loaders define where classes come from. The application loader loads all modules on the module path. Two *versions* of one module still need separate loaders or `ModuleLayer`s. JPMS does not solve version conflicts.

## Exercises

1. Split a small application into `api`, `impl` and `app` modules with `ServiceLoader` between them.
2. Use `jdeps --print-module-deps` and `jlink --strip-debug --no-header-files` to build an image, and compare sizes.

## Summary

Modules declare dependencies and hide internals, and they made the JDK divisible. Libraries gain most; applications can take the `jlink` benefit without modularizing.
