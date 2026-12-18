---
level: Senior
summary: Release strategies and feature flags, separating deploy from release, percentage rollouts by hashing user ids in a runnable program that stays stable as the percentage grows, automated canary analysis with a significance test that shows why short canaries prove little, flag lifecycle and debt, and rollback versus roll forward.
objectives:
  - Separate deployment from release with feature flags
  - Run percentage rollouts and canaries that give trustworthy answers
  - Decide between rollback and roll forward
related: [kubernetes/05-pods-deployments-and-rollouts.md, devops/07-slos-alerting-and-incidents.md, hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md]
refs: [feature-toggles, openfeature, sre-canary, argo-rollouts]
---
# Release strategies and feature flags

**Deploying** puts new code on servers; **releasing** exposes behaviour to users. Feature flags separate the two: code ships dark, then a flag releases it to testers, 1%, 10%, everyone, and can turn it off in seconds without a deploy.

## Percentage rollouts

Hash the flag name and user id into a bucket from 0 to 9,999 and enable the flag for buckets below the percentage:

```java title="FlagRollout.java"
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.zip.CRC32;

/** Percentage rollout by hashing the user id: stable per user, and raising the percentage only adds users, never flips existing ones. */
public class FlagRollout {
    static int bucket(String flag, String userId) {                         // 0..9999, independent per flag
        CRC32 crc = new CRC32(); crc.update((flag + ":" + userId).getBytes(StandardCharsets.UTF_8)); return (int) (crc.getValue() % 10_000);
    }
    static boolean enabled(String flag, String userId, double percent, Set<String> allow) {
        return allow.contains(userId) || bucket(flag, userId) < percent * 100;
    }

    public static void main(String[] args) {
        List<String> users = new ArrayList<>(); for (int i = 0; i < 100_000; i++) users.add("user-" + i);
        Set<String> allow = Set.of("user-7");                                  // internal testers first
        Set<String> previous = new HashSet<>();
        for (double pct : new double[] {0, 1, 5, 25, 50, 100}) {
            Set<String> on = new HashSet<>(); for (String u : users) if (enabled("new-checkout", u, pct, allow)) on.add(u);
            boolean superset = on.containsAll(previous);
            System.out.printf("%5.0f%%: %6d users on, everyone from the previous step still on: %s%n", pct, on.size(), superset);
            previous = on;
        }
        long overlap = users.stream().filter(u -> bucket("new-checkout", u) < 1000 && bucket("new-search", u) < 1000).count();
        System.out.println("10% of new-checkout and 10% of new-search overlap on " + overlap + " users (about 1%, independent per flag)");
    }
}
```

```text title="Output"
    0%:      1 users on, everyone from the previous step still on: true
    1%:    987 users on, everyone from the previous step still on: true
    5%:   4945 users on, everyone from the previous step still on: true
   25%:  24969 users on, everyone from the previous step still on: true
   50%:  50015 users on, everyone from the previous step still on: true
  100%: 100000 users on, everyone from the previous step still on: true
10% of new-checkout and 10% of new-search overlap on 998 users (about 1%, independent per flag)
```

- **Stable**: a user gets the same answer on every request and server, with no stored assignment.
- **Monotonic**: raising 5% to 25% adds users and never flips anyone back.
- **Independent per flag**: including the flag name in the hash stops the same 10% of users from getting every experiment.
- Allow-lists put internal users first. OpenFeature gives a vendor-neutral API for flag providers (LaunchDarkly, Unleash, flagd, your own).

## Canary analysis

A canary sends a small share of real traffic to the new version and compares it with the baseline. The comparison must account for how much traffic each saw:

```java title="CanaryAnalysis.java"
/** Automated canary judgement: is the canary's error rate significantly worse than the baseline's, given how much traffic each saw? */
public class CanaryAnalysis {
    static double z(long errA, long nA, long errB, long nB) {
        double pA = (double) errA / nA, pB = (double) errB / nB, p = (double) (errA + errB) / (nA + nB);
        return (pB - pA) / Math.sqrt(p * (1 - p) * (1.0 / nA + 1.0 / nB));
    }
    static void judge(String label, long errBase, long nBase, long errCanary, long nCanary) {
        double score = z(errBase, nBase, errCanary, nCanary);
        String verdict = score > 3 ? "FAIL, roll back" : score > 2 ? "inconclusive, extend" : "no evidence of harm, promote";
        System.out.printf("%-26s baseline %.2f%% (%d req), canary %.2f%% (%d req), z = %5.2f -> %s%n", label,
            100.0 * errBase / nBase, nBase, 100.0 * errCanary / nCanary, nCanary, score, verdict);
    }
    public static void main(String[] args) {
        judge("5 min at 5% traffic", 190, 95_000, 14, 5_000);
        judge("same rates, 30 min", 1_140, 570_000, 84, 30_000);
        judge("canary clearly worse", 190, 95_000, 40, 5_000);
        judge("too little traffic", 2, 950, 1, 50);
    }
}
```

```text title="Output"
5 min at 5% traffic        baseline 0.20% (95000 req), canary 0.28% (5000 req), z =  1.22 -> no evidence of harm, promote
same rates, 30 min         baseline 0.20% (570000 req), canary 0.28% (30000 req), z =  2.99 -> inconclusive, extend
canary clearly worse       baseline 0.20% (95000 req), canary 0.80% (5000 req), z =  8.63 -> FAIL, roll back
too little traffic         baseline 0.21% (950 req), canary 2.00% (50 req), z =  2.26 -> inconclusive, extend
```

The first two rows have **identical error rates**: after 5 minutes the 40% relative increase is invisible (z = 1.22), after 30 minutes it is borderline. A short canary that "passes" often just means "not enough data". Run canaries long enough for the traffic you have, compare against a **baseline started at the same time** (not the long-running old fleet), and judge on SLO metrics: error rate, latency percentiles, saturation. Tools such as Argo Rollouts, Flagger and Spinnaker's Kayenta automate the loop.

```mermaid
sequenceDiagram
    %% narration: The rollout controller deploys a canary and a fresh baseline, sends each a small share of traffic, and queries
    %% narration: metrics on a schedule. If the canary is significantly worse it rolls back automatically. Otherwise it widens the
    %% narration: traffic step by step until the new version serves everyone.
    participant R as rollout controller
    participant C as canary, new version
    participant B as baseline, old version, fresh pods
    participant M as metrics
    R->>C: deploy, 5 percent of traffic
    R->>B: deploy, 5 percent of traffic
    loop every 5 minutes
        R->>M: error rate and p99 for canary vs baseline
        M-->>R: z score and latency delta
    end
    alt significantly worse
        R->>C: abort, traffic back to stable, alert
    else no evidence of harm after enough traffic
        R->>C: promote to 25, 50, 100 percent
    end
```

## Flag hygiene

- Flags are **temporary** unless they are deliberate operational switches (kill switches, load-shedding modes). Give each release flag an owner and a removal date; old flags are dead code with combinatorial test paths.
- Evaluate flags **once per request** and pass the decision down, so one request does not see both behaviours.
- Flags must not hide schema changes: data migrations still need expand-and-contract ([zero-downtime schema changes](../hld/00-foundations/20-operating-at-scale/05-zero-downtime-schema-changes.md)).

## Rollback or roll forward?

Roll back (flag off, previous version) first when users are hurting: it is fast and well rehearsed. Roll forward with a fix only when the fix is tiny and the pipeline is fast, or when rollback is impossible (a one-way data migration). Make rollback possible by keeping the previous artifact deployable and changes backward compatible.

## Interview angle

??? question "How do feature flags help continuous delivery?"
    They separate deployment from release: unfinished or risky code merges and deploys switched off, then releases gradually to testers and percentages of users, and can be turned off instantly without a deploy. Percentages use a stable hash of flag and user id. Remove release flags promptly to avoid flag debt.

??? question "How do you decide whether a canary is healthy?"
    Compare it with a baseline started at the same time on the same traffic share, using SLO metrics such as error rate and latency, with a statistical test that accounts for sample size. Run long enough to have power: with little traffic, a meaningful regression can look like noise. Automate promote and rollback decisions.
