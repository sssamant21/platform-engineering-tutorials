"""Combine local stock snapshots without assuming that missing means zero."""


def report(suppliers):
    stock = {}
    missing = []
    if not suppliers:
        raise ValueError("Choose at least one supplier")
    for name, read in suppliers.items():
        try:
            rows = read()
        except TimeoutError:
            missing.append(name)
            continue
        for item, quantity in rows:
            if type(item) is not int or item < 1:
                raise ValueError("Expected a positive integer ID")
            if type(quantity) is not int or quantity < 0:
                raise ValueError("Expected a nonnegative quantity")
            key = (name, item)
            if key in stock:
                raise ValueError("Repeated item at one supplier")
            stock[key] = quantity
    return {"complete": not missing, "missing": missing, "stock": stock}


def unavailable():
    raise TimeoutError("No response")


if __name__ == "__main__":
    suppliers = {"East": lambda: [(42, 3)], "West": lambda: [(42, 0)]}
    print(report(suppliers))
    suppliers["West"] = unavailable
    print(report(suppliers))
