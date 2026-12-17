---
level: Intermediate
priority: critical
summary: Vending machine with the state pattern (idle, has money, sold out), inventory, refunds and change-making with a limited coin stock, as a runnable program.
objectives:
  - Implement the state pattern so each state handles only the operations valid in it
  - Make change from a limited coin inventory and refuse sales that cannot be paid out
  - Keep money and inventory consistent on every path
related: [lld/01-foundations/03-design-patterns-essentials.md, lld/01-foundations/02-object-modelling.md]
---
# Vending machine

## Requirements

- Products in slots with prices and quantities.
- The user inserts coins, selects a product, receives the product and change, or cancels and gets a refund.
- If the machine cannot return exact change, it refuses the sale and keeps the user's money refundable.
- Invalid operations (select with no money) produce clear messages instead of corrupting state.

## Design: the state pattern

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> HasMoney: insert coin
    HasMoney --> HasMoney: insert coin
    HasMoney --> Idle: select product, dispense and give change
    HasMoney --> Idle: cancel, refund
    HasMoney --> HasMoney: select fails (price, stock, change)
```

Each state is an object implementing the same interface. The machine delegates to its current state; states decide what is allowed and which state comes next. Adding a `Maintenance` state means one new class, not new `if` branches in every method.

## Code

```java title="VendingMachine.java"
import java.util.*;

public class VendingMachine {
    record Product(String name, int priceCents) {}

    interface State {
        default String insert(VendingMachine m, int coin) { return "cannot insert now"; }
        default String select(VendingMachine m, String slot) { return "insert money first"; }
        default String cancel(VendingMachine m) { return "nothing to refund"; }
    }

    static final State IDLE = new State() {
        public String insert(VendingMachine m, int coin) { m.state = HAS_MONEY; return HAS_MONEY.insert(m, coin); }
    };

    static final State HAS_MONEY = new State() {
        public String insert(VendingMachine m, int coin) {
            if (!m.coins.containsKey(coin)) return "rejected coin " + coin;
            m.inserted.add(coin);
            return "balance " + m.balance();
        }
        public String select(VendingMachine m, String slot) {
            Product p = m.products.get(slot);
            if (p == null) return "no such slot " + slot;
            if (m.stock.getOrDefault(slot, 0) == 0) return p.name() + " sold out";
            if (m.balance() < p.priceCents()) return p.name() + " costs " + p.priceCents() + ", balance " + m.balance();

            Map<Integer, Integer> till = new TreeMap<>(m.coins);
            m.inserted.forEach(c -> till.merge(c, 1, Integer::sum));       // inserted coins can be used for change
            Optional<List<Integer>> change = makeChange(m.balance() - p.priceCents(), till);
            if (change.isEmpty()) return "cannot make change for " + p.name() + ", choose another or cancel";

            m.coins.clear(); m.coins.putAll(till);
            change.get().forEach(c -> m.coins.merge(c, -1, Integer::sum));
            m.stock.merge(slot, -1, Integer::sum);
            m.inserted.clear();
            m.state = IDLE;
            return "dispensed " + p.name() + ", change " + change.get();
        }
        public String cancel(VendingMachine m) {
            List<Integer> refund = List.copyOf(m.inserted);
            m.inserted.clear();
            m.state = IDLE;
            return "refunded " + refund;
        }
    };

    /** Greedy largest-first is optimal for canonical coin systems but can fail with limited stock: try with backtracking. */
    static Optional<List<Integer>> makeChange(int amount, Map<Integer, Integer> till) {
        List<Integer> denoms = new ArrayList<>(till.keySet());
        denoms.sort(Comparator.reverseOrder());
        List<Integer> out = new ArrayList<>();
        return solve(amount, denoms, 0, new TreeMap<>(till), out) ? Optional.of(out) : Optional.empty();
    }

    private static boolean solve(int amount, List<Integer> denoms, int i, Map<Integer, Integer> till, List<Integer> out) {
        if (amount == 0) return true;
        if (i == denoms.size()) return false;
        int d = denoms.get(i);
        for (int k = Math.min(amount / d, till.get(d)); k >= 0; k--) {
            for (int j = 0; j < k; j++) out.add(d);
            if (solve(amount - k * d, denoms, i + 1, till, out)) return true;
            for (int j = 0; j < k; j++) out.remove(out.size() - 1);
        }
        return false;
    }

    final Map<String, Product> products = new LinkedHashMap<>();
    final Map<String, Integer> stock = new HashMap<>();
    final Map<Integer, Integer> coins = new TreeMap<>();     // denomination -> count held
    final List<Integer> inserted = new ArrayList<>();
    State state = IDLE;

    int balance() { return inserted.stream().mapToInt(Integer::intValue).sum(); }
    String insert(int coin) { return state.insert(this, coin); }
    String select(String slot) { return state.select(this, slot); }
    String cancel() { return state.cancel(this); }

    public static void main(String[] args) {
        VendingMachine m = new VendingMachine();
        m.products.put("A1", new Product("Water", 65)); m.stock.put("A1", 2);
        m.products.put("B1", new Product("Chips", 120)); m.stock.put("B1", 0);
        m.coins.putAll(Map.of(5, 0, 10, 2, 25, 1, 50, 1, 100, 0));

        System.out.println("select A1        -> " + m.select("A1"));
        System.out.println("insert 50        -> " + m.insert(50));
        System.out.println("insert 7         -> " + m.insert(7));
        System.out.println("insert 50        -> " + m.insert(50));
        System.out.println("select B1        -> " + m.select("B1"));
        System.out.println("select A1        -> " + m.select("A1"));
        System.out.println("coins now        :  " + m.coins);
        System.out.println("insert 100       -> " + m.insert(100));
        System.out.println("select A1        -> " + m.select("A1"));
        System.out.println("cancel           -> " + m.cancel());
        System.out.println("cancel again     -> " + m.cancel());
    }
}
```

```text title="Output"
select A1        -> insert money first
insert 50        -> balance 50
insert 7         -> rejected coin 7
insert 50        -> balance 100
select B1        -> Chips sold out
select A1        -> dispensed Water, change [25, 10]
coins now        :  {5=0, 10=1, 25=0, 50=3, 100=0}
insert 100       -> balance 100
select A1        -> cannot make change for Water, choose another or cancel
cancel           -> refunded [100]
cancel again     -> nothing to refund
```

The second purchase needs 35 cents of change; the machine holds one 10-cent coin, three 50s and the inserted 100, none of which make 35, so the sale is refused and the money stays refundable.

## Extensions

- **Card payments**: a `PaymentMethod` strategy; card payments skip change-making.
- **Maintenance state**: restocking and collecting cash, with all customer operations refused.
- **Timeout**: if a user inserts money and walks away, refund or keep the balance after a timeout (a product decision).
- **Persistence and audit**: every coin movement logged, so the till can be reconciled.

## Interview questions

??? question "Why use the state pattern here?"
    The meaning of each operation depends on the state: selecting without money, inserting while dispensing, cancelling when idle. With state objects, each state implements only what it allows, transitions are explicit, and new states do not touch existing ones. **Follow-up:** "When is an enum with a switch enough?" When there are few states and operations and they rarely change.

??? question "Why is greedy change-making not enough?"
    With unlimited coins in a canonical system greedy is optimal, but a machine has limited stock: to return 30 with one 25 and three 10s, greedy takes the 25 and then fails, while 10+10+10 works. Search with backtracking (or dynamic programming) over the available coins.

## Summary

The state pattern keeps each state's rules in one place and makes transitions explicit; change-making must respect the coins actually held, and a sale that cannot be paid out is refused while the user's money stays refundable.
