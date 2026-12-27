"""One-click labelling page for the human check (T11). Runs only on this computer.

    python3 data/validation/label_page.py --name lead

Saves every click to human_check_<name>.csv, so you can stop and go on later. It never reads the
key or the Claude labels, so the page can't give the answers away.
"""
import argparse
import csv
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

D = Path(__file__).resolve().parent
LABEL, NOTE, EXCERPT = "your_label (YES/NO)", "note", "excerpt (judge the <<< >>> span)"
LOCK = Lock()

HELP = json.loads((D / "reading_help.json").read_text(encoding="utf-8"))


def load(path):
    src = path if path.exists() else D / "human_check.csv"
    with open(src, newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def view(row):
    before, rest = row[EXCERPT].split("<<<", 1)
    span, after = rest.split(">>>", 1)
    i = row["check_id"]
    return {"id": i, "asks": HELP["asks"][i], "figure": HELP["figure"].get(i), "english": HELP["english"].get(i), "problem": row["problem"], "answer": row["reference_answer"],
            "before": before, "span": span, "after": after, "label": row[LABEL], "note": row[NOTE]}


def handler(path, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class H(BaseHTTPRequestHandler):
        def send(self, code, body=b"", kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self.send(403)
            if self.path == "/":
                return self.send(200, (D / "label_page.html").read_bytes(), "text/html")
            if self.path == "/rows":
                with LOCK:
                    return self.send(200, json.dumps([view(r) for r in load(path)]).encode())
            self.send(404)

        def do_POST(self):
            if (self.path != "/save" or self.headers.get("Host") not in hosts
                    or self.headers.get("Content-Type") != "application/json"):
                return self.send(403)
            x = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with LOCK:
                rows = load(path)
                hit = [r for r in rows if r["check_id"] == str(x["id"])]
                if len(hit) != 1 or x["label"] not in ("YES", "NO"):
                    return self.send(400)
                hit[0][LABEL], hit[0][NOTE] = x["label"], str(x.get("note", ""))
                write(path, rows)
            self.send(200, b"{}")

        def log_message(self, *a):
            pass

    return H


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="who labels, e.g. lead")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--dir", type=Path, default=D, help="where the labels are saved")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+", a.name) or a.name == "key":
        ap.error("--name: letters, digits and - only")
    out = a.dir / f"human_check_{a.name}.csv"
    print(f"Open http://127.0.0.1:{a.port}  (labels go to {out})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), handler(out, a.port)).serve_forever()
