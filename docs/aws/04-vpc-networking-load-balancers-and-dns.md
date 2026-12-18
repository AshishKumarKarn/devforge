---
level: Senior
summary: AWS networking for service engineers, VPCs, public and private subnets across AZs, route tables, internet and NAT gateways, security groups versus network ACLs in a runnable model of stateful and stateless filtering, VPC endpoints, load balancers ALB and NLB, and Route 53 routing.
objectives:
  - Lay out a VPC for a multi-AZ service
  - Explain stateful and stateless network filtering
  - Choose load balancers, endpoints and DNS routing policies
related: [hld/00-foundations/17-networking-for-designers/index.md, kubernetes/07-services-ingress-and-networking.md, aws/10-cost-and-well-architected.md]
refs: [aws-sg, aws-nacl, aws-gateway-endpoints, aws-elb, aws-route53-routing]
---
# VPC networking, load balancers and DNS

## A standard layout

```mermaid
flowchart TB
    %% narration: Users reach an Application Load Balancer in public subnets in three AZs. It forwards to services in private
    %% narration: subnets, which reach the database in isolated subnets. Outbound internet traffic from private subnets leaves through
    %% narration: a NAT gateway per AZ, while S3 and DynamoDB traffic uses free gateway endpoints instead of the NAT.
    U["users"] --> IGW["internet gateway"]
    IGW --> ALB["ALB in public subnets, AZ a, b, c"]
    ALB --> APP["ECS tasks in private subnets, AZ a, b, c"]
    APP --> DB["Aurora in isolated subnets, no internet route"]
    APP --> NAT["NAT gateway per AZ in public subnets"]
    NAT --> IGW
    APP --> GWE["gateway endpoints: S3, DynamoDB"]
    APP --> IFE["interface endpoints: SQS, Secrets Manager, ECR"]
```

- A **VPC** is a private address range (for example 10.0.0.0/16) in one Region. **Subnets** live in one AZ each. Create one subnet per tier per AZ.
- A subnet is **public** if its route table sends `0.0.0.0/0` to an internet gateway, **private** if it sends it to a NAT gateway, **isolated** if neither.
- **NAT gateways** are zonal. One per AZ avoids a single point of failure and cross-AZ charges.
- **VPC endpoints** keep AWS API traffic private: **gateway endpoints** for S3 and DynamoDB are free and work by route table; **interface endpoints** (PrivateLink) put an ENI in your subnet for most other services, charged per hour and per GB.

## Security groups and network ACLs

| | Security group | Network ACL |
|---|---|---|
| Attached to | Network interfaces (instances, tasks, load balancers) | Subnets |
| State | **Stateful**: replies are allowed automatically | **Stateless**: both directions need rules |
| Rules | Allow only | Allow and deny, numbered, first match wins |
| Sources | CIDRs or **other security groups** | CIDRs only |

```java title="StatefulFirewall.java"
import java.util.*;

/** Security groups are stateful: replies to an allowed request are allowed automatically. Network ACLs are stateless: replies need their own rule. */
public class StatefulFirewall {
    record Packet(String src, int srcPort, String dst, int dstPort) { Packet reply() { return new Packet(dst, dstPort, src, srcPort); } }

    public static void main(String[] args) {
        Packet request = new Packet("10.0.1.25", 49731, "10.0.2.40", 5432);   // app -> database, client uses an ephemeral port
        Set<Packet> tracked = new HashSet<>();

        // Security group on the database: inbound 5432 from the app's security group. No outbound rule needed for replies.
        boolean sgIn = request.dstPort() == 5432;
        if (sgIn) tracked.add(request);
        boolean sgReply = tracked.contains(request.reply().reply());
        System.out.println("security group: request " + (sgIn ? "allowed" : "denied") + ", reply " + (sgReply ? "allowed (connection tracked)" : "denied"));

        // Network ACL on the database subnet: inbound 5432 allowed, outbound only 5432 allowed.
        boolean naclIn = request.dstPort() == 5432;
        boolean naclOutNarrow = request.reply().dstPort() == 5432;
        boolean naclOutEphemeral = request.reply().dstPort() >= 1024 && request.reply().dstPort() <= 65535;
        System.out.println("network ACL, outbound 5432 only:        request " + (naclIn ? "allowed" : "denied") + ", reply to port " + request.reply().dstPort() + " " + (naclOutNarrow ? "allowed" : "DENIED"));
        System.out.println("network ACL, outbound 1024-65535 too:   reply " + (naclOutEphemeral ? "allowed" : "denied"));
    }
}
```

```text title="Output"
security group: request allowed, reply allowed (connection tracked)
network ACL, outbound 5432 only:        request allowed, reply to port 49731 DENIED
network ACL, outbound 1024-65535 too:   reply allowed
```

The reply goes back to the client's **ephemeral port**, so a NACL that allows only port 5432 outbound breaks every connection. Do most filtering with security groups that reference each other ("the database accepts 5432 from the app's security group"), which survives scaling and IP changes. Keep NACLs coarse, if you use them at all.

## Load balancers

| | ALB (Application) | NLB (Network) |
|---|---|---|
| Layer | HTTP and HTTPS (L7) | TCP, UDP, TLS (L4) |
| Routes by | Host, path, headers, methods; weighted target groups | Port |
| Good for | Web and REST APIs, gRPC, path routing, canaries | Extreme throughput, static IPs, non-HTTP protocols, PrivateLink services |
| Health checks | HTTP path per target group | TCP or HTTP |

Set the **deregistration delay** (default 300 s) to slightly more than your longest request, not the default, so deploys do not wait five minutes per batch. Like the [Kubernetes endpoint race](../kubernetes/06-probes-and-graceful-shutdown.md), targets keep getting traffic briefly after deregistration starts, so shut down gracefully.

## Route 53 routing policies

| Policy | Answer | Use |
|---|---|---|
| Simple | One record | Single endpoint |
| Weighted | By weight | Canary between stacks, blue-green |
| Latency | Lowest-latency Region for the resolver | Active-active multi-region |
| Failover | Primary while its health check passes, else secondary | Active-passive disaster recovery |
| Geolocation / geoproximity | By user location | Data residency, regional content |

DNS changes are only as fast as TTLs and resolver caching. Health-check driven failover works on the data plane; editing records during an incident depends on the control plane, so prepare failover records in advance.

## Interview angle

??? question "Security groups versus NACLs?"
    Security groups attach to interfaces, are stateful (return traffic allowed automatically), allow-only, and can reference other security groups. NACLs attach to subnets, are stateless (return traffic to ephemeral ports needs explicit rules), support deny and are ordered. Use security groups for the real rules; NACLs as a coarse extra layer.

??? question "Why use VPC endpoints?"
    To reach AWS services without the internet or a NAT gateway: traffic stays private, endpoint policies can restrict which buckets or queues are reachable, and gateway endpoints for S3 and DynamoDB remove NAT data processing charges entirely.
