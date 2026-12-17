---
level: Intermediate
priority: critical
summary: Expense sharing with equal, exact and percentage split strategies, exact integer money with remainder handling, per-person balances, and debt simplification into a minimal list of payments.
objectives:
  - Model expenses and splits with a strategy per split type
  - Handle money in integer cents without losing remainders
  - Simplify debts so a group settles with few transfers
related: [lld/01-foundations/01-solid-principles.md, lld/01-foundations/02-object-modelling.md]
---
# Splitwise

## Requirements

- Users in a group add expenses: who paid, how much, and how it is split.
- Split types: **equal**, **exact amounts**, **percentages**; more may be added.
- Show each person's net balance and a list of payments that settles the group.
- Money must be exact: no lost or invented cents.

## Design

```mermaid
classDiagram
    class Expense {
        +String paidBy
        +long amountCents
        +Split split
    }
    class Split {
        <<interface>>
        +shares(long amount, List participants) Map
    }
    class EqualSplit
    class ExactSplit
    class PercentSplit
    class Ledger {
        +add(Expense)
        +balances() Map
        +settlements() List
    }
    Split <|.. EqualSplit
    Split <|.. ExactSplit
    Split <|.. PercentSplit
    Ledger --> Expense
    Expense --> Split
```

- `Split` is a **strategy** that turns an amount into shares that sum to exactly the amount.
- The ledger keeps one **net balance** per person: positive means others owe them.
- **Simplification**: repeatedly match the largest creditor with the largest debtor; with n people this needs at most n - 1 payments.

## Code

```java title="Splitwise.java"
import java.util.*;

public class Splitwise {
    interface Split { Map<String, Long> shares(long amountCents); }

    /** Equal shares; the remainder cents go to the first participants so the total is exact. */
    record EqualSplit(List<String> people) implements Split {
        public Map<String, Long> shares(long amount) {
            Map<String, Long> m = new LinkedHashMap<>();
            long base = amount / people.size(), rem = amount % people.size();
            for (int i = 0; i < people.size(); i++) m.put(people.get(i), base + (i < rem ? 1 : 0));
            return m;
        }
    }
    record ExactSplit(Map<String, Long> amounts) implements Split {
        public Map<String, Long> shares(long amount) {
            long sum = amounts.values().stream().mapToLong(Long::longValue).sum();
            if (sum != amount) throw new IllegalArgumentException("exact shares sum to " + sum + ", expense is " + amount);
            return amounts;
        }
    }
    record PercentSplit(Map<String, Integer> percents) implements Split {
        public Map<String, Long> shares(long amount) {
            if (percents.values().stream().mapToInt(Integer::intValue).sum() != 100) throw new IllegalArgumentException("percentages must sum to 100");
            Map<String, Long> m = new LinkedHashMap<>();
            long assigned = 0; String last = null;
            for (var e : percents.entrySet()) { long s = amount * e.getValue() / 100; m.put(e.getKey(), s); assigned += s; last = e.getKey(); }
            m.merge(last, amount - assigned, Long::sum);        // rounding remainder to the last person
            return m;
        }
    }

    record Expense(String description, String paidBy, long amountCents, Split split) {}
    record Payment(String from, String to, long cents) {
        public String toString() { return String.format("%s pays %s %.2f", from, to, cents / 100.0); }
    }

    static final class Ledger {
        private final Map<String, Long> net = new TreeMap<>();
        void add(Expense e) {
            net.merge(e.paidBy(), e.amountCents(), Long::sum);
            e.split().shares(e.amountCents()).forEach((person, share) -> net.merge(person, -share, Long::sum));
        }
        Map<String, Long> balances() { return net; }

        List<Payment> settlements() {
            Comparator<Map.Entry<String, Long>> byAmount = Map.Entry.<String, Long>comparingByValue().reversed().thenComparing(Map.Entry.comparingByKey());
            PriorityQueue<Map.Entry<String, Long>> creditors = new PriorityQueue<>(byAmount), debtors = new PriorityQueue<>(byAmount);
            net.forEach((p, v) -> { if (v > 0) creditors.add(Map.entry(p, v)); else if (v < 0) debtors.add(Map.entry(p, -v)); });
            List<Payment> out = new ArrayList<>();
            while (!creditors.isEmpty()) {
                var c = creditors.poll(); var d = debtors.poll();
                long x = Math.min(c.getValue(), d.getValue());
                out.add(new Payment(d.getKey(), c.getKey(), x));
                if (c.getValue() > x) creditors.add(Map.entry(c.getKey(), c.getValue() - x));
                if (d.getValue() > x) debtors.add(Map.entry(d.getKey(), d.getValue() - x));
            }
            return out;
        }
    }

    public static void main(String[] args) {
        List<String> all = List.of("Asha", "Ben", "Chen", "Dev");
        Ledger ledger = new Ledger();
        ledger.add(new Expense("dinner", "Asha", 10_000, new EqualSplit(all)));
        ledger.add(new Expense("taxi", "Ben", 2_000, new EqualSplit(List.of("Ben", "Chen", "Dev"))));
        ledger.add(new Expense("tickets", "Chen", 9_000, new ExactSplit(Map.of("Asha", 3_000L, "Ben", 3_000L, "Dev", 3_000L))));
        ledger.add(new Expense("hotel", "Dev", 30_001, new PercentSplit(new LinkedHashMap<>(Map.of("Asha", 40, "Ben", 30)) {{ put("Chen", 20); put("Dev", 10); }})));

        ledger.balances().forEach((p, v) -> System.out.printf("%-5s %+9.2f%n", p, v / 100.0));
        System.out.println("sum of balances: " + ledger.balances().values().stream().mapToLong(Long::longValue).sum() + " cents");
        List<Payment> plan = ledger.settlements();
        System.out.println("settle in " + plan.size() + " payments:");
        plan.forEach(p -> System.out.println("  " + p));
    }
}
```

```text title="Output"
Asha     -75.00
Ben     -131.67
Chen      -1.67
Dev     +208.34
sum of balances: 0 cents
settle in 3 payments:
  Ben pays Dev 131.67
  Asha pays Dev 75.00
  Chen pays Dev 1.67
```

The balances always sum to zero, which is the invariant to test: every cent paid is owed by someone.

## Notes

- **Money in integer cents** (or `BigDecimal` with a fixed scale), never `double`.
- The greedy settlement is at most n - 1 payments. Finding the true **minimum** number of payments is NP-hard (it relates to partitioning people into zero-sum groups); greedy is the standard practical answer.
- Real products keep balances **per pair** and per group as well, because users want to see "I owe Ben" without global simplification.

## Extensions

- Multiple currencies: keep balances per currency; convert only when settling, at a recorded rate.
- Edit and delete expenses: store expenses as the source of truth and recompute balances (or apply a reversing entry).
- Shares by weights ("2 adults, 1 child"): another `Split` implementation.

## Interview questions

??? question "How do you split 100.00 three ways?"
    In cents: 10,000 / 3 = 3,333 remainder 1; one person pays 3,334. The shares must sum exactly to the expense; choose a deterministic rule for the extra cent. **Follow-up:** "Why not double?" Binary floating point cannot represent most decimal amounts exactly, so totals drift.

??? question "How does debt simplification work?"
    Compute each person's net balance, then repeatedly let the largest debtor pay the largest creditor the smaller of the two amounts. Each step settles at least one person, so at most n - 1 payments are needed.

## Summary

Model splits as strategies producing exact integer shares, keep net balances whose sum is always zero, and settle with a greedy largest-creditor, largest-debtor matching that needs at most n - 1 payments.
