# Is the book sold out?

Run `python3 stock.py` in this folder. Use `py -3` on Windows. Only Python 3.11 or later is needed. Both stores are simulated in memory.

Look at the two reports in [stock.py](stock.py).

| Run | East, item 42 | West, item 42 | Complete |
|---|---:|---|---|
| Both respond | 3 | 0 | True |
| West times out | 3 | Unknown | False |

1. Each dictionary value in `suppliers` is a function. The first call to `report` reads both stores. The key `("East", 42)` distinguishes the first store’s book from the second store’s item with the same number.
2. Replace West’s reader with `unavailable`. The second report records the timeout in `missing` and omits West’s entry. A customer should see “stock unknown” for that store.
3. Run `python3 -m unittest -v` and inspect the [eight tests](test_stock.py). Try returning an empty list from West. It responded successfully, but we have no quantity for item 42.

In this model each function returns a complete snapshot or raises a timeout. Real clients must follow every page and establish completeness before inferring removals. Duplicate records and malformed quantities stop this report for correction.

[Chapter 100](../100-python-cloud-native-platform-engineering-production-capstone.md)
