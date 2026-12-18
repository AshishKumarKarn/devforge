---
level: Intermediate
summary: How authentication works in Spring Security 7, AuthenticationManager, ProviderManager and AuthenticationProvider, UserDetailsService, the SecurityContextHolder and its thread-local, form login observed in-process including session fixation protection and identical errors for unknown users, and propagating the context to other threads.
objectives:
  - Explain how a credential becomes an Authentication in the security context
  - Plug in a custom user store or authentication provider
  - Keep the security context correct across threads and requests
related: [spring-security/01-the-filter-chain.md, spring-security/03-password-storage.md, hld/00-foundations/19-security-building-blocks/01-sessions-and-tokens.md]
refs: [ss-architecture, ss-passwords, ss-sessions]
---
# Authentication and the security context

## The moving parts

| Type | Role |
|---|---|
| `Authentication` | a credential before login, the principal and authorities after |
| `AuthenticationManager` | `authenticate(Authentication)`: returns an authenticated token or throws |
| `ProviderManager` | the usual manager: asks each `AuthenticationProvider` that supports the token type |
| `DaoAuthenticationProvider` | loads a `UserDetails` from a `UserDetailsService` and checks the password with a `PasswordEncoder` |
| `SecurityContextHolder` | where the current `Authentication` lives, a thread-local by default |
| `SecurityContextRepository` | saves the context between requests: the HTTP session for logins, nothing for stateless APIs |

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant F as UsernamePasswordAuthenticationFilter
    participant M as ProviderManager
    participant P as DaoAuthenticationProvider
    participant U as UserDetailsService
    participant R as SecurityContextRepository
    B->>F: POST /login username, password, CSRF token
    F->>M: authenticate unauthenticated token
    M->>P: supports this token type, authenticate
    P->>U: loadUserByUsername
    U-->>P: user with encoded password and authorities
    P->>P: PasswordEncoder.matches, account checks
    P-->>M: authenticated token with authorities
    M-->>F: success
    F->>F: change the session id, new CSRF token
    F->>R: save the security context in the session
    F-->>B: 302 to the saved request or /
    Note over B,R: on the next request SecurityContextHolderFilter loads the context from the session
```

## Form login, observed

```text title="Observed: form login with the default chain, Spring Security 7.2.1"
GET /login                     generated page contains a _csrf hidden field
POST /login (asha, pw, CSRF)   302 -> /
session id before login 1, after login 2       (session fixation protection: changeSessionId)
POST /login wrong password     302 -> /login?error
POST /login unknown user       302 -> /login?error
GET /logout                    200 (a confirmation page; logging out needs POST with CSRF)
POST /logout (no Accept header) 204
```

- **Session fixation protection**: the configured strategy is `ChangeSessionIdAuthenticationStrategy`, so an attacker who planted a session id before login cannot use it after. (In MockMvc the change only happens if the request carries a valid requested session id, as a browser's `JSESSIONID` cookie would.)
- Unknown user and wrong password give the **same response**, so the login form does not reveal which usernames exist. `DaoAuthenticationProvider` also runs a password check against a dummy hash when the user is not found, so the response takes the same time.

## Your own user store

```java
@Bean
UserDetailsService users(UserRepository repo) {
    return username -> repo.findByEmail(username)
        .map(u -> User.withUsername(u.email()).password(u.passwordHash()).authorities(u.roles().toArray(String[]::new))
                     .accountLocked(u.locked()).build())
        .orElseThrow(() -> new UsernameNotFoundException("not found"));   // same response as a bad password
}
```

A `UserDetailsService` bean plus a `PasswordEncoder` bean is enough: Spring wires a `DaoAuthenticationProvider` around them. Write a custom `AuthenticationProvider` only for genuinely different credentials (an API key, a signed request, a one-time code).

## The security context and threads

`SecurityContextHolder` uses a `ThreadLocal`. Code on another thread sees no user:

- `@Async` methods, `CompletableFuture.supplyAsync` and executor tasks: wrap the executor with `DelegatingSecurityContextExecutorService` (or `DelegatingSecurityContextAsyncTaskExecutor`), which copies the context to the task.
- Virtual threads behave the same way: one context per thread.
- Never set the context in a static or shared field. In tests, clear it after each test (the Spring test support does).

## Engineering scenario

An audit log recorded "anonymous" for every action performed by a background report job. The job ran on a plain `ThreadPoolTaskExecutor`, so the user's security context never reached it. Wrapping the executor with `DelegatingSecurityContextAsyncTaskExecutor` fixed the log, and the team added a test that runs an `@Async` method under `@WithMockUser` and checks the recorded user.

## Common mistakes

- Different messages or timings for "no such user" and "wrong password".
- Reading `SecurityContextHolder` on another thread without propagation.
- Custom login endpoints that skip session id rotation.
- Logging out with GET.

## Interview questions

??? question "What happens when a user submits the login form?"
    UsernamePasswordAuthenticationFilter builds an unauthenticated token and calls the AuthenticationManager. ProviderManager delegates to DaoAuthenticationProvider, which loads the user, checks the password with the PasswordEncoder and returns an authenticated token. The filter rotates the session id, stores the security context in the session and redirects.

??? question "How do you access the current user in a background thread?"
    The SecurityContextHolder is thread-local, so the context must be propagated: run tasks through a DelegatingSecurityContextExecutor, or pass the needed identity explicitly as a parameter, which is clearer for jobs that outlive the request.

## Exercises

1. Write an `AuthenticationProvider` for an `X-Api-Key` header that maps keys to a service principal with fixed authorities.
2. Why must the session id change on login but the CSRF token also be regenerated?

## Summary

Credentials become an `Authentication` through `ProviderManager` and its providers, typically `DaoAuthenticationProvider` over your `UserDetailsService`. The result is stored in a thread-local `SecurityContextHolder` and, for logins, in the session. Login rotates the session id, failures look identical, and background threads need explicit propagation.
