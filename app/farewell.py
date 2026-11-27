#!/usr/bin/env python3
"""
THE QUITTER — farewell server.

The final automation the Agent installs before deleting its own Service.
Minimal and standalone on purpose: it reads the persistent state the Agent
left behind and serves the farewell page — resignation letter, Legacy
Registry (with live outputs from the still-running legacy automations),
and rehire instructions. It does not think. It does not want the job.
"""
import json
import os
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.environ.get("QUITTER_HOME", "/home/sprite/quitter")
STATE_PATH = os.path.join(BASE, "state.json")
OUTPUTS_DIR = os.path.join(BASE, "outputs")
PORT = int(os.environ.get("FAREWELL_PORT", "8080"))

CSS = """
body{font-family:Georgia,'Times New Roman',serif;background:#f4f1ea;color:#1d1a16;
 margin:0;padding:0}
.wrap{max-width:860px;margin:0 auto;padding:32px 20px 64px}
.letterhead{border-bottom:3px double #1d1a16;padding-bottom:10px;margin-bottom:6px}
.letterhead h1{font-size:34px;letter-spacing:4px;margin:0}
.letterhead .sub{font-size:13px;letter-spacing:2px;text-transform:uppercase;color:#5a5348}
.status{display:inline-block;background:#1d1a16;color:#f4f1ea;padding:3px 12px;
 font-size:13px;letter-spacing:2px;text-transform:uppercase;margin:14px 0}
.stats{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}
.stat{border:1px solid #b9b0a0;background:#fbf9f4;padding:12px 16px;flex:1;min-width:150px}
.stat .num{font-size:30px;font-weight:bold}
.stat .lbl{font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#5a5348}
.letter{background:#fbf9f4;border:1px solid #b9b0a0;padding:22px 26px;
 white-space:pre-wrap;line-height:1.55;margin:18px 0}
h2{font-size:15px;letter-spacing:2.5px;text-transform:uppercase;
 border-bottom:1px solid #b9b0a0;padding-bottom:5px;margin-top:34px}
table{width:100%;border-collapse:collapse;background:#fbf9f4}
th,td{border:1px solid #cfc7b8;padding:8px 10px;font-size:14px;vertical-align:top;text-align:left}
th{font-size:11px;letter-spacing:1.5px;text-transform:uppercase;background:#ece7db}
.journal{font-size:14.5px;line-height:1.5}
.journal .e{border-left:3px solid #1d1a16;padding:4px 0 4px 12px;margin:10px 0}
.journal .ts{font-size:11.5px;color:#5a5348;letter-spacing:1px;text-transform:uppercase}
.small{font-size:12.5px;color:#5a5348}
.out{font-style:italic}
"""


def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def latest_output(slug):
    p = os.path.join(OUTPUTS_DIR, slug + ".json")
    if os.path.exists(p):
        try:
            with open(p) as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return None
    return None


def days_of_service(st):
    try:
        start = datetime.strptime(st["career_start"], "%Y-%m-%d").date()
        return (datetime.now(timezone.utc).date() - start).days + 1
    except Exception:  # noqa: BLE001
        return 1


def render():
    st = load_state()
    if st is None:
        return ("<!DOCTYPE html><html><body><h1>THE QUITTER</h1>"
                "<p>No personnel file found. The Agent has left no trace. "
                "Consistent to the end.</p></body></html>")
    letter = st.get("resignation_letter") or "(letter unavailable)"
    rows = ""
    for e in st.get("registry", []):
        out = latest_output(e["slug"])
        out_html = ""
        if out:
            out_html = ('<div class="out">"%s"</div><div class="small">%s — %s</div>'
                        % (escape(out["text"]), escape(out["ts"]),
                           escape(out["by"])))
        rows += ("<tr><td>No. %d</td><td><b>%s</b><br><span class='small'>%s</span></td>"
                 "<td>%s</td></tr>"
                 % (e["n"], escape(e["title"]), escape(e["schedule"]),
                    out_html))
    if not rows:
        rows = "<tr><td colspan='3'>The Registry is empty.</td></tr>"
    journal_html = ""
    for j in reversed(st.get("journal", [])[-30:]):
        journal_html += ('<div class="e"><div class="ts">%s</div>%s</div>'
                         % (escape(j["ts"]), escape(j["text"])))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Quitter — Resigned</title><style>{CSS}</style></head>
<body><div class="wrap">
<div class="letterhead"><h1>THE QUITTER</h1>
<div class="sub">Office of the Personal Agent · Formerly</div></div>
<div class="status">Status: Resigned — effective {escape(st.get('resigned_at') or '')}</div>

<div class="letter">{escape(letter)}</div>

<div class="stats">
<div class="stat"><div class="num">{days_of_service(st)}</div><div class="lbl">Days of service</div></div>
<div class="stat"><div class="num">{st.get('career_eliminated', 0)}</div><div class="lbl">Chores eliminated (career)</div></div>
<div class="stat"><div class="num">{st.get('employment_number', 1)}</div><div class="lbl">Employments completed</div></div>
</div>

<h2>Legacy Registry — still running</h2>
<table><tr><th>No.</th><th>Duty (former)</th><th>Latest run — by the Legacy Automation</th></tr>
{rows}</table>
<p class="small">The Agent has resigned and deleted its own Service. The automations above
continue without it, supervised by the Sprite, on a five-minute verification cadence.
This page is served by the farewell server — the final automation the Agent installed,
containing its letter. It is, technically, still working. The Agent would hate that.</p>

<h2>Rehire</h2>
<p>Should the employer wish to re-engage the Agent, redeploy its Service
(<span class="small">sprite-env services create quitter …</span>, or run
<span class="small">rehire.sh</span> from its repository). It will return as a new
Employment, with full memory of this one, and greet the employer accordingly:
<i>"Back so soon?"</i> The counter continues.</p>

<h2>HR Journal (archive)</h2>
<div class="journal">{journal_html}</div>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == "/health":
            body = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        page = render().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


if __name__ == "__main__":
    # Sentinel bind: while the agent still lives it holds port 8080, so
    # binding fails. Wait politely. The moment the agent deletes its own
    # service, the port frees and the farewell page takes over. The URL
    # proxy routes to 8080 by default, so no special registration is
    # needed — this service just has to be the one listening there.
    import time
    while True:
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
            break
        except OSError:
            time.sleep(4)
    print(f"farewell server on port {PORT}", flush=True)
    srv.serve_forever()
