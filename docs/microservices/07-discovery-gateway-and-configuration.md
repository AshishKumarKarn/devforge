---
level: Senior
priority: critical
summary: How services find and reach each other, Kubernetes service DNS versus client-side discovery, a runnable simulation comparing round robin, random, power of two choices and least outstanding requests with one slow instance, Spring Cloud LoadBalancer's default, API gateways and backends for frontends with Spring Cloud Gateway, and configuration and feature flags.
objectives:
  - Choose between platform and client-side service discovery
  - Pick a load-balancing algorithm that copes with a slow instance
  - Decide what belongs in a gateway and what belongs in services
related: [hld/10-microservices/communication-deployment.md, hld/00-foundations/18-microservice-data-patterns/04-sidecar-and-service-mesh.md, hld/04-load-balancing/index.md]
refs: [k8s-svc, ms-csd, ms-ssd, p2c, envoy-lb, spring-cloud-gateway, ms-apigw, boot-external-config, feature-toggles]
---
# Discovery, gateways and configuration

## Finding a service

Instances come and go with every deploy and autoscaling step, so callers cannot hold IP addresses.

| | Platform (server-side) discovery | Client-side discovery |
|---|---|---|
| how | call a stable name (`http://inventory`); Kubernetes DNS and kube-proxy, or a mesh sidecar, pick an instance | the client asks a registry (Eureka, Consul) for instances and picks one itself |
| in Spring | nothing to add | Spring Cloud LoadBalancer with a discovery client |
| language-neutral | yes | needs a library per language |
| balancing smarts | kube-proxy: per connection, no load awareness; a mesh: per request, load-aware | per request, in your process |

On Kubernetes the usual answer is **platform discovery**: call the Service name and let the platform (or a mesh, for per-request balancing) do the rest. Client-side discovery remains common outside Kubernetes and in older Spring Cloud estates.

A Kubernetes subtlety: kube-proxy balances **connections**, not requests. With HTTP/2 or gRPC, one long-lived connection sends all requests to one pod. Use a mesh, a headless Service with client-side balancing, or periodic connection recycling.

## Which instance: the algorithm matters

Four instances, one degraded (three times slower, for example after a noisy neighbour or a long GC), requests arriving at random:

```java title="LoadBalancing.java"
import java.util.*;
import java.util.function.*;

public class LoadBalancing {
    static final double[] MEAN_MS = {10, 10, 10, 30};      // instance 3 is degraded (noisy neighbour, GC)

    public static void main(String[] args) {
        Map<String, BiFunction<List<ArrayDeque<Double>>, Random, Integer>> pickers = new LinkedHashMap<>();
        int[] rr = {0};
        pickers.put("round robin", (q, r) -> rr[0]++ % q.size());
        pickers.put("random", (q, r) -> r.nextInt(q.size()));
        pickers.put("power of two choices", (q, r) -> {
            int a = r.nextInt(q.size()), b = r.nextInt(q.size());
            return q.get(a).size() <= q.get(b).size() ? a : b;
        });
        pickers.put("least outstanding", (q, r) -> {
            int best = 0;
            for (int i = 1; i < q.size(); i++) if (q.get(i).size() < q.get(best).size()) best = i;
            return best;
        });
        System.out.printf("%-22s %8s %8s %10s%n", "strategy", "p50 ms", "p99 ms", "to slow");
        for (var e : pickers.entrySet()) simulate(e.getKey(), e.getValue());
    }

    static void simulate(String name, BiFunction<List<ArrayDeque<Double>>, Random, Integer> pick) {
        Random arrivals = new Random(7), service = new Random(11), choice = new Random(13);
        List<ArrayDeque<Double>> inFlight = new ArrayList<>();       // finish times of requests per instance
        double[] freeAt = new double[MEAN_MS.length];
        for (int i = 0; i < MEAN_MS.length; i++) inFlight.add(new ArrayDeque<>());
        double t = 0; int n = 20_000, toSlow = 0;
        double[] latency = new double[n];
        for (int k = 0; k < n; k++) {
            t += -Math.log(1 - arrivals.nextDouble()) / 0.12;           // 0.12 requests per ms
            for (ArrayDeque<Double> q : inFlight) while (!q.isEmpty() && q.peekFirst() <= t) q.pollFirst();
            int i = pick.apply(inFlight, choice);
            if (i == 3) toSlow++;
            double start = Math.max(t, freeAt[i]);
            double finish = start - Math.log(1 - service.nextDouble()) * MEAN_MS[i];
            freeAt[i] = finish;
            inFlight.get(i).addLast(finish);
            latency[k] = finish - t;
        }
        Arrays.sort(latency);
        System.out.printf("%-22s %8.0f %8.0f %9.1f%%%n", name, latency[n / 2], latency[(int) (n * 0.99)], 100.0 * toSlow / n);
    }
}
```

```text title="Output"
strategy                 p50 ms   p99 ms    to slow
round robin                  12      617      25.0%
random                       15      770      25.2%
power of two choices         10      129      18.2%
least outstanding             8       61       5.4%
```

Round robin and random keep sending a quarter of the traffic to the slow instance, which runs at 90 percent utilisation and builds a queue: the p99 is ten times worse. **Least outstanding requests** sees the queue and sends that instance only about 5 percent. **Power of two choices** (pick two at random, use the less busy) gets most of the benefit with information about only two instances, which is why it scales to large fleets ([Mitzenmacher](https://www.eecs.harvard.edu/~michaelm/postscripts/tpds2001.pdf)) and is how Envoy's least-request balancer works.

Spring Cloud LoadBalancer (in the 2026.0 release train) uses **round robin by default**, with random as the built-in alternative. If you balance on the client, add health-based instance removal and consider a custom least-loaded choice; otherwise let a mesh do load-aware balancing.

## The API gateway

A gateway is the single entry for outside clients. Keep it to **cross-cutting edge concerns**:

| Belongs in the gateway | Does not |
|---|---|
| TLS termination, routing by path or host | business rules |
| authentication (validate the token), coarse authorisation | joining data from several services for one screen (use a BFF) |
| rate limits and quotas per client | per-entity permission checks |
| request ids, trace start, access logs | anything that needs a database transaction |
| CORS, request size limits | |

**Spring Cloud Gateway** has two server flavours: WebFlux (reactive) and Server WebMVC (servlet, works well with virtual threads). A route with the WebMVC flavour:

```yaml
spring:
  cloud:
    gateway:
      server:
        webmvc:
          routes:
            - id: orders
              uri: http://orders
              predicates:
                - Path=/api/orders/**
              filters:
                - StripPrefix=1
```

### Backends for frontends

When web and mobile need differently shaped data, give each its own thin **BFF** owned by that client's team: it aggregates calls (in parallel, with timeouts and fallbacks) and shapes responses. One shared gateway that grows screen-specific logic becomes a bottleneck every team has to change.

```mermaid
flowchart LR
    W["web app"] --> BW["web BFF"]
    M["mobile app"] --> BM["mobile BFF"]
    BW --> O["orders"]
    BW --> C["catalog"]
    BM --> O
    BM --> C
```

## Configuration

Spring Boot reads configuration from many sources with a fixed precedence (command line, environment variables, mounted files, `application.yml`) ([externalized configuration](../spring-boot/04-configuration-and-profiles.md)). On Kubernetes:

- **ConfigMaps and Secrets**, mounted as files and imported with `spring.config.import=optional:configtree:/etc/config/`, or passed as environment variables.
- **A config server** (Spring Cloud Config) when many services share configuration kept in Git, with audit and encryption.
- **Changing configuration is a deploy.** Roll it out like code: review, gradual rollout, rollback. Hot reloading every bean is rarely worth the surprises; restart instances in a rolling fashion instead.

### Feature flags

Flags separate **deploying** code from **releasing** behaviour: ship dark, enable for internal users, then for 5 percent, then for everyone, and switch off in seconds if metrics degrade. Keep them few and short-lived; every flag doubles the states to test. Remove a release flag within weeks of full rollout.

## Engineering scenario

After a node upgrade, one of eight inventory pods runs on an overloaded node. Checkout p99 triples although seven pods are healthy. Callers used Spring Cloud LoadBalancer's round robin, so one request in eight queued behind the slow pod. Short term, the pod was drained; long term, the team moved balancing to the mesh with least-request balancing and outlier detection, which ejects an instance whose error rate or latency stands out.

## Common mistakes

- Hard-coded hosts, or a registry and Kubernetes DNS both in use with different views.
- Assuming kube-proxy balances gRPC requests.
- Round robin over instances with uneven performance.
- Business logic and screen-specific aggregation piling up in the shared gateway.
- Configuration changed by hand in production, outside review and rollback.

## Interview questions

??? question "Client-side or server-side service discovery?"
    Server-side (Kubernetes Services, load balancers, a mesh) keeps clients simple and works for any language; client-side (a registry plus a library) lets the client balance per request with its own logic but needs that library everywhere. On Kubernetes, platform discovery plus a mesh for request-level balancing is the usual choice.

??? question "Why is power of two choices so effective?"
    Choosing the less loaded of two random instances avoids the worst choices that random or round robin make, so queues stay short, while needing load information for only two instances per request, which keeps it cheap and robust with stale data.

??? question "What should and should not go into an API gateway?"
    Edge concerns: TLS, routing, authentication, rate limiting, request ids, CORS. Not business logic or per-screen aggregation; those belong in services or in backends for frontends owned by the client teams.

## Exercises

1. Add a "weighted round robin" strategy to `LoadBalancing` that gives the slow instance a third of the weight. How close does it get to least outstanding, and what happens when the slow instance recovers?
2. List the routes, filters and rate limits for the shop's gateway.

## Summary

On Kubernetes, call Service names and let the platform or a mesh pick instances; remember kube-proxy balances connections. Load-aware algorithms (least outstanding, power of two choices) protect you from a slow instance; round robin, Spring Cloud LoadBalancer's default, does not. Keep gateways to edge concerns, use BFFs for client-specific aggregation, and deploy configuration and flags with the same care as code.
