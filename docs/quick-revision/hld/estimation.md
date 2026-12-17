---
level: Intermediate
objectives:
  - Recall the conversion numbers and latency table
  - Apply the five estimation formulas quickly
related: [hld/01-system-design-fundamentals/estimation.md]
refs: [sre-nalsd, tail]
---
# Estimation in eight minutes

## Conversions

| | |
|---|---|
| 1 day | 86,400 s ≈ 10^5 |
| 1 month | 2.6 × 10^6 s |
| 1M per day | ≈ 12/s |
| 100M per day | ≈ 1,160/s |
| 1B per day | ≈ 11,600/s |
| 1 Gbit/s | 125 MB/s |
| 1 KB × 1B | 1 TB |

## Latency ladder

| | |
|---|---|
| memory reference | 100 ns |
| SSD random read | ~0.1 ms |
| same-zone round trip | ~0.5 ms |
| HDD seek | ~10 ms |
| cross-continent round trip | 100–250 ms |

## Five formulas

```text
QPS          = daily actions / 86,400            peak = QPS × (2..10)
storage      = items/day × size × days × replicas × (1 + index/overhead)
bandwidth    = QPS × response size × 8           (bits!)
concurrency  = rate × latency                    (Little's law)
servers      = peak / (per-server capacity × 0.6) × zones/(zones-1)
```

## Worked in 60 seconds

Chat: 100M DAU × 50 messages = 5B/day → 58,000/s, peak 150,000/s. 200 B each → 1 TB/day → 365 TB/year → ~1.1 PB with 3 replicas. **So**: partitioned write-optimised storage, retention policy.

## Traps

- Bits vs bytes (× 8).
- Average instead of peak.
- Forgetting replicas, indexes and headroom.
- Precision theatre: give two significant figures.
- Not saying what the number *means* for the design.

## Rapid-fire questions

??? question "2,000 req/s at 150 ms each: how many concurrent requests?"
    300.

??? question "Monthly downtime allowed at 99.95%?"
    About 22 minutes.

??? question "How many base-62 characters for 100 billion IDs?"
    62^6 = 5.7 × 10^10 is too few; 62^7 = 3.5 × 10^12 suffices: 7.
