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

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Human check: 40 examples</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{color-scheme:light dark}
body{font:17px/1.55 system-ui,sans-serif;max-width:760px;margin:0 auto;padding:20px 20px 120px}
h2{font-size:14px;margin:22px 0 4px;opacity:.7;font-weight:600}
.box{white-space:pre-wrap;overflow-wrap:anywhere}
mark{background:#ffd54a;color:#000;padding:2px 5px;border-radius:4px;font-weight:700}
details{margin:12px 0;padding:10px 14px;border:1px solid #8886;border-radius:8px}
progress{width:100%;height:8px}
footer{position:fixed;left:0;right:0;bottom:0;background:Canvas;border-top:1px solid #8886;padding:12px 20px}
footer div{max-width:760px;margin:auto;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button{font:inherit;padding:10px 20px;border-radius:8px;border:1px solid #888;background:transparent;color:inherit;cursor:pointer}
button.on{background:#2563eb;color:#fff;border-color:#2563eb}
button:focus-visible{outline:3px solid #2563eb;outline-offset:2px}
input{font:inherit;width:100%;box-sizing:border-box;padding:8px;border-radius:8px;border:1px solid #888;background:transparent;color:inherit}
#err{color:#c62828;font-weight:600}
</style>
<main id="main"></main><footer id="foot"></footer>
<script>
let rows=[],i=0,busy=false;const $=(t,c,s)=>{const e=document.createElement(t);if(c)e.className=c;if(s!=null)e.textContent=s;return e};
const M=document.getElementById('main'),F=document.getElementById('foot');
const left=()=>rows.filter(r=>!r.label).length;
function nextOpen(from){for(let k=1;k<=rows.length;k++){const j=(from+k)%rows.length;if(!rows[j].label)return j}return -1}
async function save(label){if(busy)return;busy=true;const r=rows[i],note=document.getElementById('note').value;
 try{const a=await fetch('/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:r.id,label,note})});
  if(!a.ok)throw 0;r.label=label;r.note=note;const j=nextOpen(i);i=j<0?rows.length:j;draw()}
 catch(e){document.getElementById('err').textContent='Not saved. Is the labelling program still running?'}finally{busy=false}}
function draw(){M.replaceChildren();F.replaceChildren();const n=rows.length,done=n-left();
 const p=$('progress');p.max=n;p.value=done;p.setAttribute('aria-label','Examples done');
 if(i>=n){M.append($('h1','','All done, thank you'),$('p','',done+' of '+n+' examples are labelled and saved. You can close this page.'));
  const d=$('div'),b=$('button','','Look back');b.onclick=()=>{i=n-1;draw()};d.append(b);F.append(d);return}
 const r=rows[i];M.append(p,$('p','','Example '+(i+1)+' of '+n+' ('+done+' done)'));
 const h=$('details');h.open=done===0;h.append($('summary','','How to decide'));
 h.append($('p','','Look only at the yellow value. At that point, is the model giving it as its answer to the whole problem?'),
  $('p','','YES: it gives this as the answer, even if it is unsure or changes its mind later.'),
  $('p','','NO: it is only a step on the way, a number copied from the problem, or something it is just mentioning.'),
  $('p','','Maths is shown as typed: \\\\frac{35}{64} means 35/64. You do not need to solve the problem.'));
 M.append(h,$('h2','','Problem'),$('div','box',r.problem),$('h2','','Correct answer'),$('div','box',r.answer),$('h2','','What the model wrote'));
 const x=$('div','box');x.append(r.before,$('mark','',r.span),r.after);M.append(x);
 M.append($('h2','','Note, only if you are unsure'));const t=$('input');t.id='note';t.value=r.note;t.setAttribute('aria-label','Note');M.append(t);
 const d=$('div');for(const v of ['YES','NO']){const b=$('button',r.label===v?'on':'',v+' ('+v[0]+')');b.onclick=()=>save(v);d.append(b)}
 const b=$('button','','Back');b.disabled=i===0;b.onclick=()=>{i--;draw()};const s=$('button','','Skip');s.onclick=()=>{const j=nextOpen(i);i=j<0?n:j;draw()};
 const e=$('span');e.id='err';e.setAttribute('role','alert');d.append(b,s,e);F.append(d);scrollTo(0,0)}
addEventListener('keydown',e=>{if(e.target.tagName==='INPUT'||e.metaKey||e.ctrlKey||e.altKey||e.repeat||i>=rows.length)return;
 const k=e.key.toLowerCase();if(k==='y')save('YES');if(k==='n')save('NO')});
fetch('/rows').then(a=>a.json()).then(d=>{rows=d;i=nextOpen(rows.length-1);if(i<0)i=rows.length;draw()});
</script></html>"""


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
    return {"id": row["check_id"], "problem": row["problem"], "answer": row["reference_answer"],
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
                return self.send(200, PAGE.encode(), "text/html")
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
