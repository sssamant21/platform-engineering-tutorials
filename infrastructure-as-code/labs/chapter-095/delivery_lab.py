"""Disposable loopback Alertmanager test. No external receiver or credentials."""

import json, queue, shutil, socket, subprocess, tempfile, threading, time, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import URLError


def drill():
    binary = shutil.which("alertmanager") or shutil.which("prometheus-alertmanager")
    if not binary:
        raise RuntimeError("Alertmanager binary required")
    receipts = queue.Queue()
    marker = uuid.uuid4().hex

    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            receipts.put((self.path, data))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    with tempfile.TemporaryDirectory() as d, HTTPServer(
        ("127.0.0.1", 0), Receiver
    ) as server:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            address = "127.0.0.1:" + str(sock.getsockname()[1])
        port = server.server_port
        config = Path(d) / "local.yml"
        base = Path(__file__).with_name("alertmanager.yml").read_text()
        routes = base.split("receivers:")[0].replace(
            "  receiver: triage",
            "  receiver: triage\n  group_wait: 0s\n  group_interval: 1s",
        )
        config.write_text(
            routes
            + "receivers:\n"
            + "".join(
                f"  - name: {name}\n    webhook_configs:\n      - url: http://127.0.0.1:{port}/{name}\n"
                for name in ["triage", "dbre", "oncall", "monitoring", "workqueue"]
            )
        )
        client = build_opener(ProxyHandler({}))
        url = "http://" + address
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        with subprocess.Popen(
            [
                binary,
                "--config.file=" + str(config),
                "--web.listen-address=" + address,
                "--cluster.listen-address=",
                "--storage.path=" + d + "/data",
            ],
            cwd=d,
        ) as proc:
            try:
                for i in range(80):
                    if proc.poll() is not None:
                        raise RuntimeError("Alertmanager stopped")
                    try:
                        with client.open(url + "/-/ready", timeout=1):
                            break
                    except URLError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("readiness timeout")
                labels = dict(
                    alertname="PaymentsBurn",
                    service="payments",
                    environment="staging",
                    severity="page",
                    run=marker,
                )
                req = Request(
                    url + "/api/v2/alerts",
                    json.dumps([dict(labels=labels)]).encode(),
                    {"Content-Type": "application/json"},
                )
                with client.open(req, timeout=3):
                    pass
                path, msg = receipts.get(timeout=10)
                if (
                    path != "/oncall"
                    or msg["receiver"] != "oncall"
                    or msg["status"] != "firing"
                    or msg["alerts"][0]["labels"] != labels
                ):
                    raise RuntimeError("incorrect delivery")
                print("PASS local PaymentsBurn webhook received by oncall")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    drill()
