---
level: Intermediate
summary: Branching strategies and continuous integration, trunk-based development versus long-lived branches with a runnable model of how conflicts grow with branch age, pull request size, the test pyramid in CI, and the cost of flaky tests modelled with and without retries.
objectives:
  - Choose a branching strategy that supports continuous integration
  - Keep the main branch always releasable
  - Manage test suites and flaky tests in CI
related: [devops/01-devops-and-delivery-metrics.md, devops/03-pipelines-in-practice.md, leadership/08-engineering-excellence-and-operations.md]
refs: [trunk-based, fowler-ci, feature-toggles]
---
# Branching and continuous integration

**Continuous integration** means everyone merges small changes into the main branch at least daily, and every merge is built and tested automatically. A feature branch that lives for three weeks is not continuous integration, however good the CI server is.

## Branch age is merge risk

```java title="BranchAge.java"
import java.util.*;

/** The longer a branch lives, the more of the code it touches has changed on main, and the more conflicts merging it costs. */
public class BranchAge {
    public static void main(String[] args) {
        int files = 2000, branchTouches = 25, mainChangesPerDay = 60;     // files the branch edits; files main edits per day
        Random r = new Random(11);
        System.out.println("branch age  overlapping files with main (avg of 2000 trials)");
        for (int days : new int[] {1, 3, 7, 14, 30}) {
            double total = 0;
            for (int trial = 0; trial < 2000; trial++) {
                Set<Integer> mine = new HashSet<>(); while (mine.size() < branchTouches) mine.add(r.nextInt(files));
                Set<Integer> theirs = new HashSet<>(); for (int i = 0; i < days * mainChangesPerDay; i++) theirs.add(r.nextInt(files));
                mine.retainAll(theirs); total += mine.size();
            }
            System.out.printf("%7d d   %5.1f of %d files%n", days, total / 2000, branchTouches);
        }
    }
}
```

```text title="Output"
branch age  overlapping files with main (avg of 2000 trials)
      1 d     0.8 of 25 files
      3 d     2.1 of 25 files
      7 d     4.7 of 25 files
     14 d     8.6 of 25 files
     30 d    14.9 of 25 files
```

A one-day branch overlaps with almost nothing on main; a month-long branch shares more than half its files with other people's changes, each a potential conflict or, worse, a semantic clash that merges cleanly and breaks at run time.

| Strategy | How | Fits |
|---|---|---|
| **Trunk-based** | Short-lived branches (hours to a day or two) merged to main behind review; unfinished work hidden by feature flags | Continuous delivery, web services. The DORA-recommended default |
| GitHub flow | Branch per change, pull request, merge, deploy from main | Same idea, slightly longer branches |
| Git flow | `develop`, `release/*`, `hotfix/*` branches | Versioned products with several supported releases; heavy for services |
| Release branches | Cut from main for a release, only fixes cherry-picked | Mobile apps, on-premises software |

```mermaid
flowchart LR
    %% narration: In trunk-based development, small branches merge into main within a day, each merge is built and tested, and main
    %% narration: deploys continuously. Unfinished features are merged but switched off with flags instead of waiting on a branch.
    B1["branch: 1 day"] --> M["main, always releasable"]
    B2["branch: 4 hours"] --> M
    B3["unfinished feature, behind a flag"] --> M
    M --> CI["build and test every merge"]
    CI --> D["deploy"]
```

Practices that make it work: small pull requests (under about 400 changed lines review far better), fast reviews, **feature flags** for incomplete work ([lesson 5](05-release-strategies-and-feature-flags.md)), branch by abstraction for large refactorings, and a rule that a red main is fixed or reverted first.

## Tests in CI

Run the fast, numerous tests on every change and the slow ones where they add value: many unit tests, fewer integration tests (Testcontainers for real databases and brokers), a few end-to-end tests, plus contract tests between services. Target a pipeline that gives feedback in **under about 10 minutes**; parallelise and cache before deleting tests.

## Flaky tests

A test that sometimes fails without a code change is not a small problem at scale:

```java title="FlakyTests.java"
/** A pipeline with many slightly flaky tests fails often for no reason. Retries hide the cost; fixing or quarantining removes it. */
public class FlakyTests {
    public static void main(String[] args) {
        double flake = 0.002;                                            // each flaky test fails 0.2% of runs
        System.out.println("flaky tests  P(pipeline red, no real bug)  with 1 automatic retry");
        for (int n : new int[] {5, 20, 50, 200}) {
            double red = 1 - Math.pow(1 - flake, n);
            System.out.printf("%11d  %28.1f%%  %21.2f%%%n", n, 100 * red, 100 * red * red);
        }
        double runsPerDay = 120, minutesPerRerun = 12;
        double red = 1 - Math.pow(1 - flake, 200);
        System.out.printf("200 flaky tests, %.0f runs a day: %.0f false reds, %.0f engineer-minutes of re-runs a day%n", runsPerDay, runsPerDay * red, runsPerDay * red * minutesPerRerun);
    }
}
```

```text title="Output"
flaky tests  P(pipeline red, no real bug)  with 1 automatic retry
          5                           1.0%                   0.01%
         20                           3.9%                   0.15%
         50                           9.5%                   0.91%
        200                          33.0%                  10.89%
200 flaky tests, 120 runs a day: 40 false reds, 475 engineer-minutes of re-runs a day
```

Automatic retries hide the problem but not its cost, and teach everyone to ignore red builds. Track flakiness per test, **quarantine** flaky tests out of the blocking suite with an owner and a deadline, and fix the usual causes: shared state between tests, time and ordering assumptions, sleeps instead of waiting for conditions (Awaitility), and real network calls.

## Interview angle

??? question "Trunk-based development or Git flow?"
    For services deployed continuously, trunk-based: short-lived branches merged at least daily, main always releasable, incomplete work behind feature flags. It minimises merge conflicts and integration risk. Git flow suits products that maintain several released versions at once, at the cost of long-lived branches.

??? question "How do you deal with flaky tests?"
    Measure flakiness per test, quarantine flaky ones from the blocking suite with an owner, and fix root causes: shared state, timing assumptions, sleeps, ordering, real external calls. Retries only hide the cost: with 200 tests flaking 0.2% of the time, a third of pipelines fail for no reason.
