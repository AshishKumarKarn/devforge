---
level: Senior
summary: SLOs, alerting and incidents for teams that run what they build, choosing SLIs and SLOs, error budgets and multi-window burn-rate alerts computed in a runnable program, on-call that is sustainable, incident response roles, and blameless postmortems that produce fixes.
objectives:
  - Define SLIs and SLOs that reflect user experience
  - Alert on error budget burn instead of raw thresholds
  - Run incidents and postmortems that reduce repeat failures
related: [microservices/09-observability-and-tracing.md, hld/00-foundations/20-operating-at-scale/06-chaos-engineering-and-game-days.md, leadership/08-engineering-excellence-and-operations.md]
refs: [sre-slo, sre-alerting, sre-incident, sre-postmortem]
---
# SLOs, alerting and incidents

"You build it, you run it" only works if running it is measured and sustainable.

## SLIs and SLOs

- **SLI** (indicator): a measurement of user experience, usually a ratio of good events to all events. Availability: successful requests over all requests. Latency: requests faster than 300 ms over all requests. Measure at the load balancer or client, not inside one pod.
- **SLO** (objective): the target for an SLI over a window, such as 99.9% over 30 days. Pick it from what users need and what the dependencies allow, not 100%: no system and no user needs perfection, and every nine costs far more than the last.
- **SLA**: a contract with penalties, set looser than the SLO so you are warned before you pay.

## Error budgets and burn-rate alerts

The budget is what the SLO allows to fail. Spending it is fine: it pays for releases and experiments. When it runs out, reliability work comes first.

```java title="ErrorBudget.java"
/** SLOs and error budgets: how much failure a 99.9% target allows, and burn-rate alerts that page fast for big incidents but not for blips. */
public class ErrorBudget {
    public static void main(String[] args) {
        double slo = 0.999, days = 30;
        double budgetMinutes = (1 - slo) * days * 24 * 60;
        System.out.printf("SLO %.1f%% over %.0f days: error budget %.1f minutes of full outage, or %.1f%% of requests%n", slo * 100, days, budgetMinutes, (1 - slo) * 100);
        double[][] incidents = {{100, 5}, {14.4, 60}, {6, 360}, {2, 1440}};   // error rate as a multiple of the allowed rate, duration in minutes
        for (double[] inc : incidents) {
            double burn = inc[0], minutes = inc[1];
            double spent = burn * minutes / (days * 24 * 60) * 100;
            String alert = burn >= 14.4 ? "page (fast burn: 2% of budget per hour)" : burn >= 6 ? "page (slow burn: 5% of budget in 6 h)" : "ticket";
            System.out.printf("burn rate %5.1fx for %4.0f min: %5.1f%% of the month's budget, budget gone in %5.1f h -> %s%n", burn, minutes, spent, days * 24 / burn, alert);
        }
    }
}
```

```text title="Output"
SLO 99.9% over 30 days: error budget 43.2 minutes of full outage, or 0.1% of requests
burn rate 100.0x for    5 min:   1.2% of the month's budget, budget gone in   7.2 h -> page (fast burn: 2% of budget per hour)
burn rate  14.4x for   60 min:   2.0% of the month's budget, budget gone in  50.0 h -> page (fast burn: 2% of budget per hour)
burn rate   6.0x for  360 min:   5.0% of the month's budget, budget gone in 120.0 h -> page (slow burn: 5% of budget in 6 h)
burn rate   2.0x for 1440 min:   6.7% of the month's budget, budget gone in 360.0 h -> ticket
```

A 99.9% SLO allows 43 minutes of full outage a month. Alerting on "error rate above 1%" pages for harmless blips and misses slow leaks. Alerting on **burn rate**, how fast the budget is being spent, pages for what threatens the SLO:

- **Fast burn** (14.4x for 1 hour, about 2% of the monthly budget): page now.
- **Slow burn** (6x over 6 hours, about 5%): page.
- Low, steady burn (2x): a ticket for working hours.
- Pair each long window with a short one (5 minutes for the 1-hour rule) so the alert also **resets quickly** after recovery.

## Incident response

```mermaid
sequenceDiagram
    %% narration: A burn-rate alert pages the on-call engineer, who acknowledges, declares an incident and takes the incident commander
    %% narration: role. They mitigate first, for example by rolling back, while a communications lead updates stakeholders. Once users
    %% narration: are no longer affected the incident is resolved, and a blameless postmortem follows with tracked action items.
    participant A as burn-rate alert
    participant O as on-call engineer
    participant IC as incident commander
    participant S as status page and stakeholders
    participant P as production
    A->>O: page: checkout 14.4x burn for 1 h
    O->>IC: acknowledge, declare SEV-2, take IC role
    IC->>S: investigating, next update in 30 min
    IC->>P: mitigate first: roll back the last deploy, flag off
    P-->>IC: error rate back to baseline
    IC->>S: resolved, postmortem to follow
    IC->>IC: blameless postmortem, action items with owners and dates
```

- **Mitigate before you diagnose**: roll back, turn a flag off, shift traffic, shed load. Root cause can wait until users are fine.
- **Clear roles**: incident commander (coordinates, decides), operations (hands on keyboard), communications (stakeholders, status page). The person debugging should not also be writing updates.
- **Severity levels** decide who is woken and how often you communicate.
- **Runbooks** linked from every alert: what it means, how to check, how to mitigate.

## Sustainable on-call and postmortems

- Every page must be **actionable and urgent**; delete or downgrade the rest. Track pages per shift; more than about two incidents per shift means the system or the alerts need work.
- Hand over at shift change, compensate on-call, and give the on-call engineer time to fix what paged them.
- **Blameless postmortems** ask what in the system allowed the failure, not who made a mistake: timeline, impact, contributing factors, what went well, and action items with owners and dates. Track action items to completion; a postmortem without fixes is a story.
- Practise with **game days** and chaos experiments ([chaos engineering](../hld/00-foundations/20-operating-at-scale/06-chaos-engineering-and-game-days.md)).

## Interview angle

??? question "How do you choose what to alert on?"
    Symptoms that users feel, expressed as SLO burn rate: page when the error budget is being consumed fast enough to threaten the SLO (for example 14.4x over an hour with a short confirming window), ticket for slow burns. Avoid paging on causes such as CPU or a single pod's errors, and make every page actionable with a runbook.

??? question "What makes a good postmortem?"
    Blameless focus on systemic causes, an accurate timeline, quantified user impact, contributing factors including detection and response gaps, and concrete action items with owners and deadlines that are tracked to completion and shared so other teams learn.
