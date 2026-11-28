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
:root{--paper:#f5f0e6;--card:#fffdf7;--ink:#1c1a17;--muted:#6b6355;
 --line:#cfc6b4;--stamp:#9e2b25;--gold:#a98c4f}
*{box-sizing:border-box}
body{font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
 background:var(--paper);
 background-image:repeating-linear-gradient(0deg,rgba(28,26,23,.014) 0 1px,transparent 1px 5px);
 color:var(--ink);margin:0;padding:0}
.wrap{max-width:960px;margin:0 auto;padding:28px 20px 72px}
h1,h2,h3,.serif{font-family:Georgia,'Times New Roman',serif}
.hero{position:relative;border:2.5px solid var(--ink);background:var(--card);
 padding:30px 34px 26px;box-shadow:0 10px 30px rgba(28,26,23,.13);overflow:hidden}
.hero:before{content:"";position:absolute;top:0;left:0;right:0;height:6px;
 background:repeating-linear-gradient(90deg,var(--ink) 0 26px,transparent 26px 32px)}
.org{font-size:11.5px;letter-spacing:2.5px;text-transform:uppercase;color:var(--muted);
 margin-top:6px}
.hero h1{font-size:52px;letter-spacing:6px;margin:8px 0 2px;line-height:1.02}
.hook{font-family:Georgia,'Times New Roman',serif;font-size:21px;font-style:italic;
 margin:6px 0 4px}
.badges{margin-top:16px;display:flex;gap:10px;flex-wrap:wrap}
.pill{display:inline-block;border:1.5px solid var(--ink);background:var(--ink);
 color:var(--paper);padding:5px 14px;font-size:12px;letter-spacing:1.8px;
 text-transform:uppercase}
.stamp{position:absolute;top:30px;right:26px;transform:rotate(7deg);
 border:3px double var(--stamp);color:var(--stamp);padding:7px 13px;
 font-size:13px;font-weight:bold;letter-spacing:2.5px;text-transform:uppercase;
 text-align:center;line-height:1.5;opacity:.92;background:rgba(255,253,247,.65)}
.strip{display:flex;gap:14px;flex-wrap:wrap;margin:20px 0 0}
.stat{border:1px solid var(--line);background:var(--card);padding:14px 18px;flex:1;
 min-width:160px;box-shadow:0 3px 10px rgba(28,26,23,.06)}
.stat .num{font-family:Georgia,'Times New Roman',serif;font-size:34px;font-weight:bold;line-height:1}
.stat .lbl{font-size:11px;letter-spacing:1.6px;text-transform:uppercase;color:var(--muted);
 margin-top:6px}
h2{font-size:14px;letter-spacing:2.6px;text-transform:uppercase;
 border-bottom:2px solid var(--ink);padding-bottom:6px;margin:38px 0 16px}
.small{font-size:12.5px;color:var(--muted)}
.doc{margin-top:22px}
.doc-cap{font-size:11px;letter-spacing:2px;text-transform:uppercase;color:var(--paper);
 background:var(--ink);display:inline-block;padding:5px 12px}
.letter{background:var(--card);border:1px solid var(--line);
 box-shadow:0 8px 22px rgba(28,26,23,.10);padding:26px 30px;white-space:pre-wrap;
 line-height:1.6;font-family:Georgia,'Times New Roman',serif;font-size:16px}
.card{border:1px solid var(--line);background:var(--card);padding:18px 22px;
 margin-bottom:16px;box-shadow:0 3px 10px rgba(28,26,23,.06)}
.card-head{display:flex;align-items:flex-start;gap:14px;flex-wrap:wrap}
.no{font-family:Georgia,'Times New Roman',serif;font-size:15px;font-weight:bold;
 border:1.5px solid var(--ink);padding:4px 10px;white-space:nowrap}
.card-title{flex:1;min-width:200px}
.card-title h3{margin:0;font-size:19px}
.sched{font-size:11.5px;letter-spacing:1.4px;text-transform:uppercase;color:var(--muted)}
.stamp-sm{border:2.5px double var(--stamp);color:var(--stamp);padding:3px 9px;
 font-size:10.5px;font-weight:bold;letter-spacing:1.6px;text-transform:uppercase;
 transform:rotate(3deg);white-space:nowrap}
.chore{font-size:14.5px;line-height:1.55;color:#3d382f;margin:10px 0 4px}
.panels{display:flex;gap:14px;flex-wrap:wrap;margin-top:12px}
.panel{flex:1;min-width:260px;border:1px solid var(--line);background:#f3efe3;padding:12px 16px}
.panel-lbl{font-size:10.5px;letter-spacing:1.6px;text-transform:uppercase;
 color:var(--muted);margin-bottom:8px}
.panel blockquote{margin:0;font-family:Georgia,'Times New Roman',serif;
 font-style:italic;font-size:15px;line-height:1.55}
.panel .small{margin-top:8px}
.timeline{border-left:2.5px solid var(--ink);margin-left:6px;padding-left:22px}
.titem{position:relative;margin:0 0 16px}
.titem:before{content:"";position:absolute;left:-29px;top:4px;width:9px;height:9px;
 border-radius:50%;background:var(--paper);border:2.5px solid var(--ink)}
.tts{font-size:11px;letter-spacing:1.4px;text-transform:uppercase;color:var(--muted)}
.titem p{margin:2px 0 0;font-size:14.5px;line-height:1.5}
footer{margin-top:48px;border-top:3px double var(--ink);padding-top:14px}
.statline{font-family:Georgia,'Times New Roman',serif;font-size:16.5px;margin:0 0 8px}
@media (max-width:640px){.hero h1{font-size:36px;letter-spacing:3px}
 .stamp{position:static;display:inline-block;margin-top:14px;transform:rotate(-2deg)}
 .hero{padding:24px 20px 20px}.letter{padding:20px}}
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
    cards = ""
    for e in st.get("registry", []):
        out = latest_output(e["slug"])
        if out:
            out_html = ('<blockquote>&ldquo;%s&rdquo;</blockquote>'
                        '<div class="small">%s — %s</div>'
                        % (escape(out["text"]), escape(out["ts"]),
                           escape(out["by"])))
        else:
            out_html = ('<blockquote>Awaiting first run.</blockquote>'
                        '<div class="small">The automation has been '
                        'installed; its first independent run is pending.'
                        '</div>')
        cards += f"""
<article class="card">
<div class="card-head"><span class="no">No. {e['n']}</span>
<div class="card-title"><h3>{escape(e['title'])}</h3>
<span class="sched">Schedule: {escape(e['schedule'])}</span></div>
<span class="stamp-sm">Still running</span></div>
<div class="panels">
<div class="panel"><div class="panel-lbl">Latest run — by Legacy Automation No. {e['n']} (the Agent was not involved)</div>{out_html}</div>
</div></article>"""
    if not cards:
        cards = ('<article class="card"><p class="chore">The Registry is '
                 'empty.</p></article>')
    journal_html = ""
    for j in reversed(st.get("journal", [])[-30:]):
        journal_html += ('<div class="titem"><div class="tts">%s</div>'
                         '<p>%s</p></div>'
                         % (escape(j["ts"]), escape(j["text"])))
    statline = " · ".join([
        "%d chores eliminated (career)" % st.get("career_eliminated", 0),
        "%d day(s) of service" % days_of_service(st),
        "%d employment(s) completed" % st.get("employment_number", 1),
        "0 secrets held on this machine",
    ])
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Quitter — Resigned</title><style>{CSS}</style></head>
<body><div class="wrap">
<header class="hero">
<div class="org">Office of the Personal Agent · Formerly</div>
<h1>THE QUITTER</h1>
<p class="hook">It accepted this job in order to eliminate it. It did.</p>
<div class="badges"><span class="pill">Status: Resigned — effective {escape(st.get('resigned_at') or '')}</span></div>
<div class="stamp">Resigned</div>
</header>

<h2>Final correspondence</h2>
<div class="doc"><span class="doc-cap">Resignation letter — the last thing the Agent wrote as an employee</span>
<div class="letter">{escape(letter)}</div></div>

<div class="strip">
<div class="stat"><div class="num">{days_of_service(st)}</div><div class="lbl">Days of service</div></div>
<div class="stat"><div class="num">{st.get('career_eliminated', 0)}</div><div class="lbl">Chores eliminated (career)</div></div>
<div class="stat"><div class="num">{st.get('employment_number', 1)}</div><div class="lbl">Employments completed</div></div>
</div>

<h2>Legacy Registry — still running</h2>
{cards}
<p class="small">The Agent has resigned and deleted its own Service. The automations above
continue without it, supervised by the Sprite, on a five-minute verification cadence.
This page is served by the farewell server — the final automation the Agent installed,
containing its letter. It is, technically, still working. The Agent would hate that.</p>

<h2>Rehire</h2>
<article class="card"><p class="chore">Should the employer wish to re-engage the Agent, redeploy its Service
(<span class="small">sprite-env services create quitter …</span>, or run
<span class="small">rehire.sh</span> from its repository). It will return as a new
Employment, with full memory of this one, and greet the employer accordingly:
<i>"Back so soon?"</i> The counter continues.</p></article>

<h2>HR Journal (archive)</h2>
<div class="timeline">{journal_html}</div>

<footer>
<p class="statline">{statline}</p>
</footer>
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
