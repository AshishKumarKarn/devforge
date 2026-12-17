---
level: Senior
summary: The NTP hierarchy and strata, how offset and delay are computed, PTP with hardware timestamping, and a comparison.
objectives:
  - Explain NTP's strata and how it estimates offset and round-trip delay
  - Explain how PTP reaches sub-microsecond accuracy
  - Compare NTP and PTP and choose between them
prereqs: [hld/00-foundations/09-time-and-ordering/01-physical-clocks.md]
related: [hld/07-distributed-systems/clocks.md, hld/00-foundations/09-time-and-ordering/03-logical-clocks.md]
refs: [rfc5905, rfc8915, meta-ptp, aws-ptp, google-smear]
---
# Clock synchronisation: NTP and PTP

## NTP: the Network Time Protocol

NTP (version 4 is specified in RFC 5905) synchronises clocks over ordinary packet networks, from data centres to the public internet. It is organised as a hierarchy of **strata**:

```mermaid
flowchart TB
    S0["Stratum 0: reference clocks (GPS/GNSS receivers, atomic clocks, radio clocks), not on the network"]
    S0 --> S1a["Stratum 1: primary servers, attached to a reference clock"]
    S0 --> S1b["Stratum 1"]
    S1a --> S2a["Stratum 2: synchronised over NTP"] & S2b["Stratum 2"]
    S1b --> S2b
    S2a --> S3["Stratum 3 ... up to 15"]
    S2b --> CL["clients"]
```

| Stratum (RFC 5905 packet field) | Meaning |
|---|---|
| 0 | unspecified or invalid (reference clocks themselves are conventionally described as stratum 0) |
| 1 | primary server, for example with a GPS receiver |
| 2 to 15 | secondary servers, each one hop further from a primary |
| 16 | unsynchronised |

Stratum indicates distance from the reference, not quality: a stratum-2 server on the same LAN can be better than a distant stratum-1 server.

### How NTP measures offset and delay

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    Note over C: t1 = client send time
    C->>S: request
    Note over S: t2 = server receive time
    Note over S: t3 = server send time
    S-->>C: response (t1, t2, t3)
    Note over C: t4 = client receive time
```

```text
round-trip delay  δ = (t4 − t1) − (t3 − t2)
clock offset      θ = ((t2 − t1) + (t3 − t4)) / 2
```

The offset formula assumes the network path is **symmetric** (same delay each way). Any asymmetry becomes error, up to half the round-trip time. NTP therefore queries several servers, filters samples with the smallest delay, discards outliers ("falsetickers") and combines the rest.

**Corrections**: small offsets are **slewed** gradually. RFC 5905's reference algorithm **steps** the clock if the offset exceeds 125 ms (and has persisted), and gives up with an error above 1000 s (the panic threshold), because such an offset usually means something is badly wrong.

**Accuracy**: RFC 5905 states that primary servers on modern machines are typically precise within a few tens of microseconds, and clients on fast LANs within a few hundred microseconds. Over the internet, expect milliseconds to tens of milliseconds.

**Security**: classic NTP packets are unauthenticated and can be spoofed. **Network Time Security** (NTS, RFC 8915) adds TLS-based key exchange and authenticated NTP packets. An NTPv5 specification is being developed in the IETF.

## PTP: the Precision Time Protocol

PTP (IEEE 1588) targets **sub-microsecond** accuracy on a local network, which is why finance, telecoms, industrial control and now large data centres use it.

| Technique | Why it helps |
|---|---|
| **Hardware timestamping** | the network card stamps packets as they leave and arrive, removing operating-system and software delays from the measurement |
| **Grandmaster clock** | a GNSS-disciplined time appliance is the source; the best master clock algorithm elects it |
| **Boundary clocks** | switches that act as a PTP client upstream and a server downstream |
| **Transparent clocks** | switches that add the time a packet spent inside them to a correction field, so queueing delay does not become error |
| **Frequent exchanges** | many sync messages per second, rather than every few minutes |

The exchange is similar to NTP's four timestamps (Sync, Follow_Up, Delay_Req, Delay_Resp), but the timestamps are taken in hardware and the network itself compensates for its delays.

**Who uses it, documented:**

- **Meta** reported moving its data centres from NTP to PTP to synchronise systems to nanosecond-level precision, and measured roughly a **100× difference** between its state-of-the-art NTP implementation and an early PTP version for commit-wait reads.
- **AWS** announced in November 2023 that the Amazon Time Sync Service provides clock accuracy in the **low double-digit microsecond** range within the guest OS on supported EC2 instances, using a local reference clock, together with **ClockBound**, an open-source daemon that reports a timestamp with its error bound.

## NTP versus PTP

| | NTP | PTP (IEEE 1588) |
|---|---|---|
| Typical accuracy | ms on the internet; tens to hundreds of µs on a good LAN | sub-µs, down to tens of ns with full hardware support |
| Timestamping | software | hardware (NIC, switches) |
| Network requirements | any IP network, including the internet | LAN with PTP-aware switches for best results |
| Topology | hierarchy of strata, many servers | grandmaster, boundary and transparent clocks |
| Message rate | every 64 s to hours, adaptive | many per second |
| Cost and complexity | low; built into every OS | NICs, switches, GNSS appliances, expertise |
| Security | NTS (RFC 8915) | annex-based security options; usually isolated networks |
| Typical users | everything | trading, telecoms, power grids, large data centres |

**Why better clocks matter to system design**: systems like Spanner wait out the clock uncertainty before acknowledging commits; smaller uncertainty means shorter waits and higher throughput. Tighter clocks also make lease-based leadership safer and distributed traces easier to read. They never make clocks **perfect**, so ordering guarantees still need logical clocks or consensus.

## Common mistakes

- Using a single NTP server (one bad source is enough to move your clock).
- Running VMs without synchronisation after pause, migration or restore.
- Assuming PTP accuracy without hardware timestamping.
- Trusting timestamps for ordering without knowing the uncertainty bound.

## Interview questions

??? question "What is an NTP stratum?"
    The number of hops from a reference clock. Stratum 1 servers are attached to a reference (GPS, atomic); each further level synchronises from the one above, up to 15; 16 means unsynchronised. **Follow-up:** "Is a lower stratum always better?" No: network path quality matters more.

??? question "How does NTP compute offset, and what limits its accuracy?"
    From four timestamps: offset = ((t2 − t1) + (t3 − t4)) / 2, assuming symmetric delays. Path asymmetry, queueing, and software timestamping delays limit accuracy.

??? question "Why is PTP more accurate than NTP?"
    Hardware timestamping removes software delays; transparent and boundary clocks compensate for switch queueing; messages are frequent; and the grandmaster is local, on a controlled network.

## Exercises

1. Compute offset and delay for t1 = 100.000, t2 = 100.020, t3 = 100.021, t4 = 100.009 (seconds).
2. Design time synchronisation for a multi-region database that needs bounded clock uncertainty.

??? success "Solution to exercise 1"
    Delay = (100.009 − 100.000) − (100.021 − 100.020) = 0.008 s. Offset = ((0.020) + (0.012)) / 2 = 0.016 s: the server is 16 ms ahead of the client.

## Summary

NTP synchronises over any network through a hierarchy of strata, estimating offset from four timestamps and assuming symmetric paths: milliseconds on the internet, sub-millisecond on LANs. PTP uses hardware timestamping and PTP-aware switches for sub-microsecond accuracy. Neither removes uncertainty; design with explicit bounds.
