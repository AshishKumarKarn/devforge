---
level: Senior
priority: critical
summary: Dimensions of time, TAI, UT1 and UTC, leap seconds and smearing, GPS and atomic clocks, clock skew and drift.
objectives:
  - Distinguish time-of-day from monotonic clocks, and instants from durations
  - Explain TAI, UT1, UTC, leap seconds and GPS time
  - Explain clock skew and drift and why timestamps from different machines cannot be compared blindly
related: [hld/00-foundations/09-time-and-ordering/02-ntp-and-ptp.md, hld/07-distributed-systems/clocks.md, core-java/08-functional-programming/optional-datetime.md]
refs: [bipm-time, iers-c, nist-utc, google-smear, cf-leap, spanner]
---
# Physical clocks and time standards

## Two dimensions of time

A computer clock answers two different questions, and mixing them up causes bugs:

| Question | Clock | Java | Linux | Can jump? |
|---|---|---|---|---|
| **What time is it?** (an instant in the world's time) | **time-of-day / wall clock** | `System.currentTimeMillis()`, `Instant.now()` | `CLOCK_REALTIME` | **yes**: NTP steps, manual changes, leap seconds |
| **How much time has passed?** (a duration) | **monotonic clock** | `System.nanoTime()` | `CLOCK_MONOTONIC` | no: only moves forward |

- Use the **monotonic** clock to measure durations: timeouts, latencies, rate limits, lease remaining. Its absolute value is meaningless and differs per machine.
- Use the **time-of-day** clock for timestamps shown to people or stored as dates, and never assume that two machines' wall clocks agree.

## Time scales: TAI, UT1 and UTC

Time has two physical definitions that do not agree:

| Scale | Based on | Properties |
|---|---|---|
| **UT1** | the **Earth's rotation** (mean solar day), measured astronomically | irregular: the rotation varies and slows slightly over the long term; modern successor of astronomical GMT |
| **TAI** (International Atomic Time) | a weighted average of **atomic clocks** in laboratories worldwide, computed by the BIPM | uniform: the SI second (caesium-133 transition); never jumps |
| **UTC** | TAI **minus a whole number of seconds**, chosen to keep UTC within 0.9 s of UT1 | the civil time standard; the basis of time zones |

The adjustment is done with **leap seconds**, inserted (in principle also removed) at the end of June or December when the IERS announces it in its Bulletin C. Since 1 January 2017, **UTC − TAI = −37 s**, and the IERS has announced that no leap second will be added at the end of December 2026. In 2022 the General Conference on Weights and Measures decided to stop inserting leap seconds by 2035, by allowing UT1 − UTC to grow larger.

**GPS time** is an atomic time scale aligned with UTC on 6 January 1980 and **not** adjusted for leap seconds since. It is therefore ahead of UTC by the number of leap seconds since then (18 s today) and differs from TAI by a constant 19 s. GPS broadcasts the UTC offset, and receivers apply it automatically.

```mermaid
flowchart LR
    AT["atomic clocks worldwide"] --> TAI["TAI: uniform"]
    TAI -->|"minus leap seconds (37 s)"| UTC["UTC: civil time"]
    EARTH["Earth's rotation"] --> UT1["UT1: solar time"]
    UT1 -.->|"IERS decides leap seconds to keep |UTC - UT1| < 0.9 s"| UTC
    TAI -->|"minus 19 s"| GPS["GPS time"]
```

### Why leap seconds hurt software

A positive leap second produces the timestamp `23:59:60`, which most software cannot represent. Unix time simply repeats a second, so time appears to go backwards, and code that assumes time always increases can fail. In 2017, a negative duration computed during the leap second crashed part of Cloudflare's DNS service.

**Leap smearing** avoids the jump: instead of inserting a whole second, time servers slow their clocks slightly over a long window. Google recommends (and its public NTP service uses) a **24-hour linear smear from noon to noon UTC**; AWS uses the same approach. During the smear, smeared clocks differ from UTC by up to half a second, so smeared and non-smeared time sources must never be mixed.

## Clock skew and drift

Every computer has a quartz oscillator that runs slightly fast or slow, and its rate changes with temperature.

| Term | Meaning |
|---|---|
| **Drift** | the rate at which a clock gains or loses time relative to a reference, in parts per million (ppm). 10 ppm ≈ 0.86 s per day |
| **Skew (offset)** | the difference between two clocks at one moment |
| **Synchronisation** | periodically measuring the offset against a better clock and correcting it (NTP, PTP) |

Corrections are applied by **slewing** (running the clock slightly faster or slower until it catches up, preserving monotonic behaviour) or, for large errors, **stepping** (jumping). A step can make the wall clock go backwards.

Real-world sources of large skew: a VM paused and resumed, a misconfigured NTP server, a firewall blocking NTP, a host clock that is not synchronised at all. Google's Spanner paper assumes a conservative drift bound of 200 µs per second between synchronisations, which is part of how TrueTime computes its uncertainty interval.

## Consequences for system design

| Do not | Instead |
|---|---|
| order events from different machines by wall-clock timestamps | logical clocks or a single sequencer ([logical clocks](03-logical-clocks.md)) |
| resolve conflicts with last-write-wins on wall clocks where loss matters | version vectors or application merges |
| compute timeouts or leases from wall-clock differences | the monotonic clock |
| trust a timestamp without its uncertainty | bounded-uncertainty clocks (TrueTime, AWS ClockBound) and waiting out the uncertainty |
| assume a minute always has 60 seconds or a day 86,400 | use UTC instants and a time library |

## Engineering scenario

A rate limiter computed the time since a user's last request as `now() − lastRequestTime` with wall-clock times. After an NTP step moved one server's clock back by 4 s, differences became negative, the code treated them as huge unsigned values, and every user on that server was allowed unlimited requests for a few seconds. Switching to a monotonic clock for durations removed the bug class entirely.

## Common mistakes

- Measuring durations with `System.currentTimeMillis()`.
- Assuming clocks on different machines agree to the millisecond.
- Mixing smeared and non-smeared NTP sources.
- Storing local time without a zone or offset.

## Interview questions

??? question "What is the difference between TAI, UT1 and UTC?"
    TAI is uniform atomic time. UT1 follows the Earth's rotation, which is irregular. UTC is TAI shifted by whole leap seconds to stay within 0.9 s of UT1; currently UTC = TAI − 37 s. **Follow-up:** "How do large systems handle leap seconds?" Many smear them over 24 hours so clocks never jump.

??? question "Why should you not use the wall clock to measure a timeout?"
    It can jump forwards or backwards (NTP steps, manual changes, leap seconds). The monotonic clock only moves forward and is designed for durations.

??? question "What is clock drift, and what is skew?"
    Drift is the rate at which one clock diverges from true time (ppm); skew is the offset between two clocks at a moment. Synchronisation reduces skew; drift causes it to grow again between synchronisations.

## Exercises

1. A server's clock drifts at 20 ppm and synchronises every 15 minutes. What is the maximum skew it accumulates between synchronisations?
2. Find every use of the wall clock for durations in a service you own.

??? success "Solution to exercise 1"
    20 × 10⁻⁶ × 900 s = 18 ms.

## Summary

Separate instants (wall clock, can jump) from durations (monotonic). TAI is atomic, UT1 is solar, UTC is TAI adjusted by leap seconds; GPS time skips leap seconds. Clocks drift and are corrected by slewing or stepping, so cross-machine timestamps carry uncertainty.
