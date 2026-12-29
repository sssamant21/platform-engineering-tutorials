"""Import a tiny local book catalog using only the standard library."""

import json
import sqlite3
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

PAGES = {
    "/books?page=1": {"books": [[1, "Ada's Atlas"], [2, "Birds"]], "next": 2},
    "/books?page=2": {"books": [[3, "Poems"]], "next": None},
}


class Books(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in PAGES:
            self.send_error(404)
            return
        body = json.dumps(PAGES[self.path]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # Keep the demonstration output short.


@contextmanager
def local_catalog():
    with HTTPServer(("127.0.0.1", 0), Books) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def fetch(port, page):
    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as client:
        client.request("GET", f"/books?page={page}")
        with client.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            data = response.read(4097)
            if len(data) > 4096:
                raise ValueError("page too large")
            return json.loads(data)


def download(read_page):
    rows = []
    page = 1
    seen = set()
    while page is not None:
        if type(page) is not int or page < 1 or page in seen or len(seen) >= 10:
            raise ValueError("invalid or repeated page, or page limit reached")
        seen.add(page)
        data = read_page(page)
        if not isinstance(data, dict) or set(data) != {"books", "next"}:
            raise ValueError("invalid page")
        if not isinstance(data["books"], list):
            raise ValueError("expected a list")
        for book in data["books"]:
            if not isinstance(book, list) or len(book) != 2:
                raise ValueError("expected an ID and title")
            number, title = book
            if type(number) is not int or not 1 <= number <= 2**63 - 1:
                raise ValueError("invalid ID")
            if not isinstance(title, str) or not title.strip():
                raise ValueError("invalid title")
            rows.append((number, title.strip()))
        page = data["next"]
    return rows


def save(db, rows):
    with db:
        for number, title in rows:
            current = db.execute(
                "SELECT title FROM books WHERE id = ?", (number,)
            ).fetchone()
            if current is None:
                db.execute("INSERT INTO books VALUES (?, ?)", (number, title))
            elif current[0] != title:
                raise ValueError("same ID with different titles")


def main():
    with local_catalog() as port:
        rows = download(lambda page: fetch(port, page))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE books(id INTEGER PRIMARY KEY, title TEXT NOT NULL)")
        save(db, rows)
        save(db, rows)
        for number, title in db.execute("SELECT id, title FROM books ORDER BY id"):
            print(number, title)


if __name__ == "__main__":
    main()
