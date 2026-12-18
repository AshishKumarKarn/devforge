---
level: Senior
summary: Kubernetes networking for service engineers, the flat pod network, Services and kube-proxy with a runnable model of iptables probabilities and why long-lived HTTP/2 and gRPC connections do not rebalance, cluster DNS, Ingress and the Gateway API, and NetworkPolicy as a firewall.
objectives:
  - Explain how a Service routes to pods
  - Fix load imbalance with long-lived connections
  - Expose services with Ingress or Gateway API and restrict them with NetworkPolicy
related: [hld/00-foundations/04-building-blocks/index.md, microservices/08-security-between-services.md, kubernetes/06-probes-and-graceful-shutdown.md]
refs: [k8s-svc, k8s-dns, k8s-ingress, k8s-gateway, k8s-netpol]
---
# Services, Ingress and networking

## The model

- **Every pod gets its own IP**, and any pod can reach any other pod's IP without NAT. A CNI plugin (Calico, Cilium, the cloud's own) builds this network.
- Pod IPs change on every restart, so clients use a **Service**: a stable virtual IP and DNS name in front of the pods matching a label selector.
- The endpoints controller keeps an **EndpointSlice** of the ready pods' IPs. **kube-proxy** on each node (or Cilium's eBPF) turns the Service IP into rules that pick one of those IPs per connection.

| Service type | Reachable from | Use |
|---|---|---|
| `ClusterIP` (default) | Inside the cluster | Service to service |
| Headless (`clusterIP: None`) | Inside, DNS returns pod IPs | StatefulSets, client-side load balancing |
| `NodePort` | Every node's IP on a high port | Building block, rarely used directly |
| `LoadBalancer` | Cloud load balancer | One service exposed externally, often TCP |
| `ExternalName` | DNS CNAME | Alias for an outside host |

DNS: `orders` resolves inside the same namespace, `orders.shop.svc.cluster.local` from anywhere. Pods' `/etc/resolv.conf` has `ndots:5`, so an external name like `api.stripe.com` is first tried with each search suffix. Use a trailing dot or a lower `ndots` for chatty external callers.

## Connections are balanced, not requests

In iptables mode, the rules for a Service with N endpoints match the first with probability 1/N, the next with 1/(N-1) of what is left, and so on, giving each pod an equal share of **new connections**:

```java title="ServiceBalancing.java"
import java.util.*;

/** kube-proxy balances connections, not requests. Long-lived HTTP/2 or gRPC connections stay on the pods they opened to. */
public class ServiceBalancing {
    public static void main(String[] args) {
        Random r = new Random(11);
        // iptables mode: rule i matches with probability 1/(n-i), which makes the overall choice uniform.
        int n = 3; int[] hits = new int[n];
        for (int c = 0; c < 300_000; c++) {
            for (int i = 0; i < n; i++) if (i == n - 1 || r.nextDouble() < 1.0 / (n - i)) { hits[i]++; break; }
        }
        System.out.println("new connections over 3 endpoints with probabilities 1/3, 1/2, 1: " + Arrays.toString(hits));

        // 20 client pods each keep one HTTP/2 connection. Then the service scales from 3 to 6 pods.
        int[] before = new int[3]; List<Integer> conns = new ArrayList<>();
        for (int c = 0; c < 20; c++) { int p = r.nextInt(3); before[p]++; conns.add(p); }
        int[] after = new int[6]; for (int p : conns) after[p]++;                  // existing connections do not move
        System.out.println("requests per pod after scaling 3 -> 6, connections reused:  " + Arrays.toString(after));
        int[] rebalanced = new int[6]; for (int c = 0; c < 20; c++) rebalanced[r.nextInt(6)]++;
        System.out.println("after clients reconnect (max connection age) or use L7 balancing: " + Arrays.toString(rebalanced));
    }
}
```

```text title="Output"
new connections over 3 endpoints with probabilities 1/3, 1/2, 1: [99870, 100186, 99944]
requests per pod after scaling 3 -> 6, connections reused:  [9, 6, 5, 0, 0, 0]
after clients reconnect (max connection age) or use L7 balancing: [3, 3, 2, 5, 4, 3]
```

HTTP/1.1 clients with keep-alive pools and especially **HTTP/2 and gRPC**, which multiplex everything over one long-lived connection, stay on the pods they first connected to. After a scale-out, the new pods get nothing until clients reconnect.

Fixes, from simplest:

- Limit connection age on the server (gRPC `MAX_CONNECTION_AGE`, or `server.netty.max-keep-alive-requests` / a keep-alive timeout on HTTP servers) so clients reconnect and spread out.
- **Client-side load balancing** over a headless Service (gRPC's `round_robin` with `dns:///`, Spring Cloud LoadBalancer).
- **L7 load balancing** in a service mesh or gateway, which balances requests, not connections.

```mermaid
sequenceDiagram
    %% narration: A client opens one HTTP 2 connection through the Service virtual IP. kube-proxy picks pod 1 once,
    %% narration: at connection time. Every later request reuses that connection, so pods added by a scale-out get no traffic
    %% narration: until the connection is closed and reopened.
    participant C as client pod
    participant V as Service IP, kube-proxy rules
    participant P1 as orders pod 1
    participant P4 as orders pod 4, new
    C->>V: open TCP connection
    V->>P1: DNAT to pod 1, chosen once
    C->>P1: request 1 over the HTTP 2 connection
    C->>P1: request 2
    Note over P4: scaled out, ready, but receives nothing
    C->>P1: request 1000, same connection
    P1-->>C: GOAWAY after max connection age
    C->>V: reconnect
    V->>P4: this time pod 4
```

## Getting traffic in: Ingress and Gateway API

An **Ingress** maps hosts and paths to Services, implemented by an ingress controller (NGINX, Traefik, a cloud load balancer). It is simple and everywhere:

```yaml title="ingress.yaml"
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: shop
spec:
  ingressClassName: nginx
  tls: [{hosts: [shop.example.com], secretName: shop-tls}]
  rules:
    - host: shop.example.com
      http:
        paths:
          - {path: /api/orders, pathType: Prefix, backend: {service: {name: orders, port: {name: http}}}}
```

The **Gateway API** is its successor: `GatewayClass` and `Gateway` (owned by the platform team) are separate from `HTTPRoute` (owned by app teams), and routing features that Ingress pushes into vendor annotations (header matching, traffic weights for canaries, timeouts) are part of the standard. Prefer it for new platforms. Ingress remains supported but frozen.

## NetworkPolicy: the cluster firewall

By default every pod can reach every pod. A NetworkPolicy selects pods and lists who may connect to them; once any policy selects a pod for ingress, everything not listed is denied. The `orders` policy in the [Deployment manifest](05-pods-deployments-and-rollouts.md) admits only pods labelled `app: gateway` on port 8080.

- Start with a **default deny** per namespace, then allow what each service needs.
- Remember egress to DNS (UDP and TCP 53 to kube-dns) if you also restrict egress.
- Policies need a CNI that enforces them (Calico, Cilium, most managed offerings). On a CNI that does not, they are silently ignored.
- They work at L3/L4 (IPs and ports). Identity-based, L7 rules (mTLS, "service A may call GET /orders") need a mesh ([security between services](../microservices/08-security-between-services.md)).

## Common pitfalls

- **Service selector does not match the pod labels.** The Service has no endpoints and connections are refused. Check `kubectl get endpointslices -l kubernetes.io/service-name=orders`.
- **`targetPort` wrong.** The Service port and the container port differ; named ports (`targetPort: http`) avoid mismatches.
- **Expecting session affinity to be free.** `sessionAffinity: ClientIP` pins by source IP, which behind a NAT or gateway is one IP for everyone.

## Interview angle

??? question "How does a request to a Kubernetes Service reach a pod?"
    The client resolves the Service name through cluster DNS to a virtual IP. kube-proxy (or eBPF) rules on the client's node pick one ready endpoint from the EndpointSlice and rewrite the destination to that pod IP. The flat pod network carries the packet to the pod. The choice is made per connection.

??? question "Why does one pod get most of the gRPC traffic after a scale-out?"
    gRPC multiplexes all calls over a long-lived HTTP/2 connection, and kube-proxy balances only when a connection opens. Existing connections stay on the old pods. Fix with a server-side max connection age, client-side load balancing over a headless Service, or L7 balancing in a mesh or gateway.
