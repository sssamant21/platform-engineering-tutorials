# Import a book catalog

The server sends two pages. The client saves the same download twice. How many rows should you see?

Use Python 3.11 or later in this folder. On Windows replace `python3` with `py -3`. No packages, accounts or external services are needed. Allow local loopback connections.

```sh
python3 catalog.py
python3 -m unittest -v
```

```text
1 Ada's Atlas
2 Birds
3 Poems
```

## Trace [catalog.py](catalog.py) from main

1. Read `PAGES` first. The server listens on this computer only, using a port chosen by the operating system. `fetch` requests one page and checks the status before reading up to 4,097 bytes. The extra byte detects a page larger than 4 KiB.
2. `download` follows page numbers until it sees `None`. It validates every row before opening a database transaction. It keeps up to ten small pages in memory. The HTTP timeout applies to socket operations, so it cannot guarantee a total runtime.
3. `save` inserts a new ID, accepts an exact repeat and rejects a changed title for the same ID. The placeholders handle the apostrophe. The transaction rolls back if any row conflicts. This example assumes one writer.
4. `with db` handles the transaction. `closing` closes the connection. The in-memory database disappears when the program finishes.

## Experiment

In a copy, change the last page’s `None` to `1`. Predict the error and check that no rows print. Restore `None` and run the [eight tests](test_catalog.py). In `test_rollback`, explain why the earlier Atlas survives while Poems disappears.

The server uses plain HTTP on loopback and sends no credentials. Use HTTPS and a suitable authentication mechanism for a real service.

[Back to Chapter 080](../080-python-apis-networking-databases-production-integration-capstone.md)
