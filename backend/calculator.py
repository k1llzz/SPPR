from itertools import combinations


def calculate(lots, budget, goals):
    lots = [lot for lot in lots if lot.price <= budget]
    priorities = sorted({goal["priority"] for goal in goals.values()})
    steps = []
    optimum = []
    selected = ()
    cost = 0

    for level in priorities:
        best = None
        count = 0
        for size in range(len(lots) + 1):
            for plan in combinations(lots, size):
                price = sum(lot.price for lot in plan)
                if price > budget:
                    continue
                deficits = dict.fromkeys(priorities, 0)
                for key, goal in goals.items():
                    supplied = sum(lot.items.get(key, 0) for lot in plan)
                    deficits[goal["priority"]] += max(goal["target"] - supplied, 0)

                if any(deficits[p] != value for p, value in zip(priorities, optimum)):
                    continue
                value = deficits[level]
                if best is None or value < best:
                    best, count = value, 0
                if value == best:
                    if count == 0 or price < cost:
                        selected, cost = plan, price
                    count += 1
        optimum.append(best)
        steps.append({"priority": level, "deficit": best, "plans": count})

    return {
        "lots": [lot.id for lot in selected],
        "cost": cost,
        "steps": steps,
        "supplied": {key: sum(lot.items.get(key, 0) for lot in selected) for key in goals},
    }
