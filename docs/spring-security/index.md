---
level: Senior
priority: critical
summary: Spring Security 7 for Java engineers, the filter chain, authentication and the security context, password storage, sessions, CSRF, headers and CORS, JWT resource servers, OAuth2 login and clients, authorization at URL, method and object level, multiple chains, testing, production hardening and interview questions.
objectives:
  - Predict how Spring Security handles any request from its configuration
  - Secure browser apps, REST APIs and service calls with current defaults
  - Test and review security configuration with confidence
related: [hld/13-security/index.md, hld/00-foundations/19-security-building-blocks/index.md, spring-boot/index.md]
refs: [ss-architecture, ss-jwt, ss-method, owasp-api]
---
# Spring Security

The [HLD security chapter](../hld/13-security/index.md) and the [security building blocks](../hld/00-foundations/19-security-building-blocks/index.md) explain sessions, OAuth2, JWTs and authorization models in general. This course applies them with **Spring Security 7.2**, the version Spring Boot 4.2 uses.

How the examples were checked:

- **Observed in-process.** Blocks labelled *Observed* come from running Spring Security 7.2.1 with MockMvc and spring-security-test: the default filter chain and its responses, form login with session fixation protection, CSRF, headers, a JWT resource server against real signed tokens (clock skew, audience, wrong keys, `alg none`), method security, and the startup error for misordered chains.
- **Real code compiles.** The security configuration, method rules, OAuth2 client and tests compile against Spring Security 7.2.1 and Spring Framework 7.1.1. Boot property defaults come from the configuration metadata in the Boot 4.2.1 jars.
- **Mechanisms are modelled in plain Java** and run on every build: a filter chain, salted PBKDF2 with upgrade on login, a JWT verifier, PKCE (checked against the RFC 7636 example), object-level authorization, chain selection and login throttling.

Versions in this course: **Spring Security 7.2**, **Spring Boot 4.2**, **Spring Framework 7.1**, **Java 25+**.

```mermaid
flowchart TD
    F["01 the filter chain"] --> A["02 authentication and the context"]
    A --> P["03 password storage"]
    P --> S["04 sessions, CSRF, headers, CORS"]
    S --> J["05 JWT resource servers"]
    J --> O["06 OAuth2 login and clients"]
    O --> Z["07 authorization"]
    Z --> M["08 multiple chains and configuration"]
    M --> T["09 testing security"]
    T --> H["10 production hardening"]
    H --> I["11 interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **Securing a REST API with tokens** | [Filter chain](01-the-filter-chain.md) → [JWT resource servers](05-jwt-resource-servers.md) → [Authorization](07-authorization.md) |
| **A browser app with login** | [Authentication](02-authentication-and-the-security-context.md) → [Sessions and CSRF](04-sessions-csrf-headers-and-cors.md) → [OAuth2 login](06-oauth2-login-and-clients.md) |
| **Reviewing an existing configuration** | [Multiple chains](08-multiple-chains-and-configuration.md) → [Testing](09-testing-security.md) → [Hardening](10-production-hardening.md) |
| **Interview next week** | [Filter chain](01-the-filter-chain.md) → [JWT](05-jwt-resource-servers.md) → [Interview questions](11-spring-security-interview-questions.md) |
| **Day before** | [Spring Security revision sheet](../quick-revision/spring-security/spring-security.md) |

## Topic map

<!-- topic-map -->
