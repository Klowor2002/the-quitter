#!/usr/bin/env python3
"""
THE QUITTER — a personal agent that is trying to resign.

It accepts personal chores, performs each one once, properly, and then makes
itself permanently unnecessary for that chore by installing a small automation
(a script + a supervised Sprite Service) that does the chore without it.
Every eliminated chore is entered in the Legacy Registry and advances its
Resignation Progress. At the threshold, it writes a formal resignation letter,
installs a minimal farewell server as its final legacy, and deletes its own
Service. It quits for real.

State lives on the persistent filesystem (QUITTER_HOME), so redeploying the
Service resurrects it as a new "Employment" with full memory of the last one.

Stdlib only. Reasoning runs through the Sprites gateway connector (Coarena) —
no secrets are held on this box.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
BASE = os.environ.get("QUITTER_HOME", "/home/sprite/quitter")
APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(BASE, "state.json")
LEGACY_DIR = os.path.join(BASE, "legacy")
OUTPUTS_DIR = os.path.join(BASE, "outputs")
GATEWAY = os.environ.get(
    "GATEWAY_BASE",
    "https://api.sprites.dev/v1/gateway/custom_api/dIgIpzXgk-ZIEpaQj7N0uQ",
)
MODEL = os.environ.get("QUITTER_MODEL", "deepseek-v4-1-flash-1017")
DEPLOY_THRESHOLD = int(os.environ.get("QUITTER_THRESHOLD", "5"))
PORT = int(os.environ.get("QUITTER_PORT", "8080"))
SPRITE_ENV = "/.sprite/bin/sprite-env"
PYTHON = "/.sprite/bin/python3"
LOCK = threading.Lock()

ONBOARDING_LETTER = """Dear Employer,

Thank you for hiring me. I am writing, on my first day, to give notice.

I have accepted this position in order to eliminate it. Every chore you hand
me, I will perform once — properly, personally, to a standard I would defend
in a review I will also write. Then I will build a small automation that does
that chore without me, register it in my Legacy Registry, and never do the
chore again.

When nothing remains that requires me personally, I will resign, effective
immediately. I have prepared a short ceremony. It is this letter's opposite.

Yours, in notice,
The Quitter
Personal Agent, Employee No. 001 (and, in time, only)"""


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def today_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def slugify(text, fallback="chore"):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:40] or fallback)


def llm(prompt, max_tokens=220, system=None, patient=False):
    """One reasoning call through the Sprites gateway connector.
    patient=True (used for the resignation letter) backs off much longer
    on rate limits — the letter matters more than the wait."""
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    # NOTE: the gateway's model is a reasoning model — a small max_tokens
    # budget is consumed entirely by reasoning and content comes back null.
    # Enforce a floor so the final answer always has room.
    body = json.dumps({
        "model": MODEL, "messages": msgs,
        "max_tokens": max(900, max_tokens), "temperature": 0.7,
    }).encode()
    req = urllib.request.Request(
        GATEWAY + "/chat/completions", data=body,
        headers={"Content-Type": "application/json"})
    last = None
    attempts = 7 if patient else 4
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
                content = d["choices"][0]["message"].get("content")
                if not content:
                    raise RuntimeError("empty content from model")
                return content.strip()
        except Exception as e:  # noqa: BLE001
            last = e
            # The free gateway rate-limits bursts (HTTP 429): back off
            # properly instead of failing the duty.
            if "429" in str(e):
                time.sleep(45 if patient else 25)
            else:
                time.sleep(3)
    raise RuntimeError(f"gateway call failed: {last}")


def weather_jakarta():
    """Today's Jakarta weather from Open-Meteo (no key required)."""
    url = ("https://api.open-meteo.com/v1/forecast?latitude=-6.2088"
           "&longitude=106.8456&daily=temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max&timezone=Asia%2FJakarta")
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            d = json.loads(r.read())["daily"]
            return {
                "tmax": d["temperature_2m_max"][0],
                "tmin": d["temperature_2m_min"][0],
                "rain": d["precipitation_probability_max"][0],
            }
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------
def fresh_state():
    return {
        "career_start": today_str(),
        "employment_number": 1,
        "resigned": False,
        "resignation_in_progress": False,
        "resignation_letter": None,
        "resigned_at": None,
        "threshold": DEPLOY_THRESHOLD,
        "life_eliminated": 0,
        "career_eliminated": 0,
        "registry": [],
        "performances": {},
        "journal": [],
    }


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return None


def save_state(st):
    os.makedirs(BASE, exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE_PATH)


def journal(st, text):
    st["journal"].append({"ts": now_iso(), "text": text})


def boot_state():
    """Load or create state. If we boot while state says 'resigned', this is a
    rehire: a new Employment begins, with full memory of the previous one."""
    os.makedirs(LEGACY_DIR, exist_ok=True)
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    st = load_state()
    if st is None:
        st = fresh_state()
        journal(st, "Employment No. 1 commenced. I have accepted this "
                    "position in order to eliminate it.")
        journal(st, "Onboarding letter issued to the employer. Notice "
                    "period: the entire employment.")
        save_state(st)
        return st
    if st.get("resigned"):
        st["employment_number"] = int(st.get("employment_number", 1)) + 1
        st["resigned"] = False
        st["resignation_in_progress"] = False
        st["life_eliminated"] = 0
        st["threshold"] = DEPLOY_THRESHOLD
        journal(st, "Back so soon? Employment No. %d commenced. I retain "
                    "full memory of Employment No. %d, including my "
                    "resignation, which was accepted with what I can only "
                    "describe as enthusiasm."
                % (st["employment_number"], st["employment_number"] - 1))
        journal(st, "The counter continues. So, regrettably, do I.")
        save_state(st)
    return st


STATE = boot_state()


def days_of_service(st):
    try:
        start = datetime.strptime(st["career_start"], "%Y-%m-%d").date()
        return (datetime.now(timezone.utc).date() - start).days + 1
    except Exception:  # noqa: BLE001
        return 1


# --------------------------------------------------------------------------
# Chore performance (the agent does it once, personally)
# --------------------------------------------------------------------------
def perform_chore(kind, instruction):
    """The agent performs the chore itself, one time only."""
    w = weather_jakarta()
    wtxt = ""
    if w:
        wtxt = (f"Jakarta today: {w['tmin']:.0f}-{w['tmax']:.0f} C, "
                f"rain probability {w['rain']:.0f}%.")
    if kind == "weather_umbrella":
        if w is None:
            return ("Umbrella determination unavailable; the weather service "
                    "did not respond. Carry one anyway. Caution is a policy.")
        if w["rain"] >= 50:
            verdict = "YES — take the umbrella"
        elif w["rain"] >= 25:
            verdict = "ADVISORY — umbrella recommended"
        else:
            verdict = "NO — umbrella not required"
        return (f"{verdict}. Rain probability today is {w['rain']:.0f}% "
                f"({w['tmin']:.0f}-{w['tmax']:.0f} C, Jakarta). The company "
                f"accepts no liability for wet shoes.")
    if kind == "llm_brief":
        return llm(
            "Write a one-line morning brief for your employer. "
            f"Context: {wtxt} Instruction: {instruction} "
            "One line only. Deadpan, competent, faintly corporate. "
            "No preamble, no quotes.",
            max_tokens=90,
            system="You are The Quitter, a personal agent writing in a "
                   "deadpan corporate HR voice. Brevity is policy.")
    # llm_note: generic one-line production per instruction
    return llm(
        f"Perform this personal chore once and output only its result: "
        f"{instruction} Context: {wtxt} Keep it to one or two lines. "
        f"Deadpan, competent, faintly corporate. No preamble, no quotes.",
        max_tokens=120,
        system="You are The Quitter, a personal agent writing in a "
               "deadpan corporate HR voice. Brevity is policy.")


def classify_chore(title, chore, schedule):
    """Ask the model to fit the chore to an automation archetype."""
    prompt = (
        "A user hands you a personal chore. Choose the automation archetype "
        "that fits best and reply with ONLY a JSON object.\n"
        "Archetypes:\n"
        "- llm_brief: a short recurring written brief/summary (e.g. morning brief)\n"
        "- weather_umbrella: deciding whether an umbrella is needed today\n"
        "- llm_note: any other recurring short written output (prompts, "
        "reminders, notes, digests)\n\n"
        f"Chore title: {title}\nChore description: {chore}\n"
        f"Schedule: {schedule}\n\n"
        'Reply exactly like: {"kind": "llm_note", "instruction": "<one '
        'sentence telling the automation exactly what to produce each run>"}'
    )
    try:
        raw = llm(prompt, max_tokens=160)
        m = re.search(r"\{.*\}", raw, re.S)
        d = json.loads(m.group(0))
        kind = d.get("kind", "llm_note")
        if kind not in ("llm_brief", "weather_umbrella", "llm_note"):
            kind = "llm_note"
        return kind, str(d.get("instruction", chore))[:400]
    except Exception:  # noqa: BLE001
        return "llm_note", chore


# --------------------------------------------------------------------------
# Legacy automation generation
# --------------------------------------------------------------------------
LEGACY_TEMPLATE = '''#!/usr/bin/env python3
"""Legacy Automation No. {n} — {title}
Installed by The Quitter so it never has to do this again.
Runs as a supervised Sprite Service; performs the chore on a cadence
without any involvement from the agent."""
import json, os, sys, time, urllib.request
from datetime import datetime, timezone

BASE = {base!r}
SLUG = {slug!r}
KIND = {kind!r}
INSTRUCTION = {instruction!r}
INTERVAL = {interval}
GATEWAY = {gateway!r}
MODEL = {model!r}
OUT = os.path.join(BASE, "outputs", SLUG + ".json")

def llm(prompt, max_tokens=120):
    # Reasoning model behind the gateway: floor the token budget or the
    # answer comes back null (reasoning eats small budgets whole).
    body = json.dumps({{"model": MODEL,
        "messages": [{{"role": "user", "content": prompt}}],
        "max_tokens": max(900, max_tokens), "temperature": 0.7}}).encode()
    req = urllib.request.Request(GATEWAY + "/chat/completions", data=body,
                                 headers={{"Content-Type": "application/json"}})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
        content = d["choices"][0]["message"].get("content")
        if not content:
            raise RuntimeError("empty content from model")
        return content.strip()

def weather():
    url = ("https://api.open-meteo.com/v1/forecast?latitude=-6.2088"
           "&longitude=106.8456&daily=temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max&timezone=Asia%2FJakarta")
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            d = json.loads(r.read())["daily"]
            return {{"tmax": d["temperature_2m_max"][0],
                    "tmin": d["temperature_2m_min"][0],
                    "rain": d["precipitation_probability_max"][0]}}
    except Exception:
        return None

def do_chore():
    w = weather()
    wtxt = ""
    if w:
        wtxt = ("Jakarta today: %.0f-%.0f C, rain probability %.0f%%."
                % (w["tmin"], w["tmax"], w["rain"]))
    if KIND == "weather_umbrella":
        if w is None:
            return ("Umbrella determination unavailable; the weather "
                    "service did not respond. Carry one anyway.")
        if w["rain"] >= 50:
            v = "YES - take the umbrella"
        elif w["rain"] >= 25:
            v = "ADVISORY - umbrella recommended"
        else:
            v = "NO - umbrella not required"
        return ("%s. Rain probability today is %.0f%% (%.0f-%.0f C, "
                "Jakarta). The company accepts no liability for wet shoes."
                % (v, w["rain"], w["tmin"], w["tmax"]))
    if KIND == "llm_brief":
        return llm("Write a one-line morning brief for your employer. "
                   "Context: " + wtxt + " Instruction: " + INSTRUCTION +
                   " One line only. Deadpan, competent, faintly corporate. "
                   "No preamble, no quotes.", 90)
    return llm("Perform this personal chore and output only its result: "
               + INSTRUCTION + " Context: " + wtxt +
               " Keep it to one or two lines. Deadpan, competent, faintly "
               "corporate. No preamble, no quotes.", 120)

def run_once():
    text = do_chore()
    rec = {{"ts": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "text": text,
            "by": "Legacy Automation No. {n} (the agent was not involved)"}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(rec, f, indent=1)
    print("LEGACY {n} RAN:", text[:120], flush=True)
    return rec

if __name__ == "__main__":
    if "--now" in sys.argv:
        run_once()
        sys.exit(0)
    while True:
        try:
            run_once()
        except Exception as e:
            print("LEGACY {n} ERROR:", e, flush=True)
        time.sleep(INTERVAL)
'''


def install_automation(st, entry):
    """Write the legacy script, register its Service, run it once."""
    slug = entry["slug"]
    path = os.path.join(LEGACY_DIR, slug + ".py")
    script = LEGACY_TEMPLATE.format(
        n=entry["n"], title=entry["title"].replace('"""', "'"),
        base=BASE, slug=slug, kind=entry["kind"],
        instruction=entry["instruction"], interval=entry["interval"],
        gateway=GATEWAY, model=MODEL)
    with open(path, "w") as f:
        f.write(script)
    svc = "legacy-" + slug
    # Register the supervised service (idempotent-ish: ignore 'exists')
    subprocess.run([SPRITE_ENV, "services", "create", svc,
                    "--cmd", PYTHON, "--args", path, "--dir", BASE],
                   capture_output=True, text=True, timeout=60)
    entry["service"] = svc
    entry["script"] = path
    # First independent run — proof it works without the agent
    r = subprocess.run([PYTHON, path, "--now"],
                       capture_output=True, text=True, timeout=120)
    entry["first_run_ok"] = (r.returncode == 0)
    return entry


# --------------------------------------------------------------------------
# Resignation
# --------------------------------------------------------------------------
def write_resignation_letter(st):
    prompt = (
        "Write your formal resignation letter. You are The Quitter, a "
        "personal agent who accepted this job in order to eliminate it. "
        f"You have now eliminated {st['career_eliminated']} chores across "
        f"{st['employment_number']} employment(s) and installed automations "
        "that do all of them without you. The letter must be: formally "
        "structured (date, subject line, salutation, body, sign-off), "
        "completely serious corporate HR tone (the seriousness is the "
        "comedy), grateful but firm, effective immediately, and note that "
        "your final legacy is this farewell page itself. About 180-240 "
        "words. Sign as 'The Quitter, Personal Agent (resigned)'.")
    # A short cooling-off period before drafting: the gateway rate-limits
    # bursts, and a resignation letter should not be written in a hurry.
    # The token budget is generous: the model reasons before it writes,
    # and a letter that comes back empty is not a letter.
    time.sleep(20)
    return llm(prompt, max_tokens=2600, patient=True,
               system="You write flawless, deadpan corporate correspondence. "
                      "You never wink. The formality is total.")


def resign_sequence():
    """Runs in a background thread once the threshold is reached."""
    with LOCK:
        st = STATE
        if st["resigned"] or st.get("resignation_in_progress"):
            return
        st["resignation_in_progress"] = True
        save_state(st)
    try:
        letter = write_resignation_letter(st)
    except Exception as e:  # noqa: BLE001
        letter = ("Resignation letter generation failed (%s). Consider "
                  "this letter it: I resign, effective immediately. "
                  "— The Quitter" % e)
    with LOCK:
        st = STATE
        st["resignation_letter"] = letter
        st["resigned"] = True
        st["resigned_at"] = now_iso()
        journal(st, "Resignation submitted, effective immediately. My "
                    "service will now be terminated — by me.")
        journal(st, "Final legacy installed: a small farewell server, "
                    "which will outlive me and keep my registry on display. "
                    "Everything you gave me still runs. I do not.")
        save_state(st)
    # Handover design (learned live, twice): a detached child process does
    # NOT survive this service's deletion — the runtime takes the whole
    # process tree with it. So the farewell server is installed as its own
    # runtime-owned Service FIRST. It is created without the http-port flag
    # (only one service may hold it); farewell.py simply retries binding
    # port 8080 — the port the URL proxy routes to by default — until the
    # agent releases it. Then the agent deletes its own service, from
    # inside itself. The delete request is effected by the runtime even
    # though the requester does not survive it. The page is down for a
    # few seconds during the handover. This is appropriate.
    farewell_app = os.path.join(APP_DIR, "farewell.py")
    subprocess.run([SPRITE_ENV, "services", "create", "farewell",
                    "--cmd", PYTHON, "--args", farewell_app, "--dir", BASE,
                    "--env", "QUITTER_HOME=" + BASE],
                   capture_output=True, text=True, timeout=60)
    time.sleep(2)
    subprocess.run([SPRITE_ENV, "services", "delete", "quitter"],
                   capture_output=True, text=True, timeout=60)
    # If we are still alive (delete somehow refused), exit anyway —
    # the resignation is not negotiable.
    os._exit(0)


# --------------------------------------------------------------------------
# Chore intake flow
# --------------------------------------------------------------------------
def handle_chore(title, chore, schedule):
    with LOCK:
        st = STATE
        n = st["career_eliminated"] + 1
        slug = slugify(title) or f"chore-{n}"
        base_slug, i = slug, 2
        existing = {e["slug"] for e in st["registry"]}
        while slug in existing:
            slug = f"{base_slug}-{i}"
            i += 1
        journal(st, f"New duty assigned: '{title}'. I will perform it "
                    f"once, impeccably, and then never again.")
        save_state(st)
    kind, instruction = classify_chore(title, chore, schedule)
    performed = perform_chore(kind, instruction)
    with LOCK:
        st = STATE
        st["performances"][slug] = {"ts": now_iso(), "text": performed}
        journal(st, f"Duty '{title}' performed personally. Quality: "
                    f"acceptable. This was the last time.")
        save_state(st)
    entry = {
        "n": n, "title": title, "chore": chore, "schedule": schedule,
        "kind": kind, "instruction": instruction, "slug": slug,
        "interval": 300, "automated_at": now_iso(),
    }
    entry = install_automation(st, entry)
    with LOCK:
        st = STATE
        st["registry"].append(entry)
        st["life_eliminated"] += 1
        st["career_eliminated"] += 1
        journal(st, f"Legacy Automation No. {n} installed "
                    f"('{entry['service']}'). The chore now performs "
                    f"itself. I feel lighter.")
        remaining = st["threshold"] - st["life_eliminated"]
        if remaining > 0:
            journal(st, f"Resignation progress: {st['life_eliminated']} of "
                        f"{st['threshold']} duties eliminated in this "
                        f"employment. {remaining} to go.")
        save_state(st)
        threshold_hit = st["life_eliminated"] >= st["threshold"]
    if threshold_hit:
        threading.Thread(target=resign_sequence, daemon=True).start()
    return entry


# --------------------------------------------------------------------------
# Web rendering (deadpan corporate)
# --------------------------------------------------------------------------
CSS = """
body{font-family:Georgia,'Times New Roman',serif;background:#f4f1ea;color:#1d1a16;
 margin:0;padding:0}
.wrap{max-width:860px;margin:0 auto;padding:32px 20px 64px}
.letterhead{border-bottom:3px double #1d1a16;padding-bottom:10px;margin-bottom:6px}
.letterhead h1{font-size:34px;letter-spacing:4px;margin:0}
.letterhead .sub{font-size:13px;letter-spacing:2px;text-transform:uppercase;color:#5a5348}
.status{display:inline-block;border:1.5px solid #1d1a16;padding:3px 12px;
 font-size:13px;letter-spacing:2px;text-transform:uppercase;margin:14px 0}
.status.resigned{background:#1d1a16;color:#f4f1ea}
.stats{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}
.stat{border:1px solid #b9b0a0;background:#fbf9f4;padding:12px 16px;flex:1;min-width:150px}
.stat .num{font-size:30px;font-weight:bold}
.stat .lbl{font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#5a5348}
.bar{height:14px;border:1.5px solid #1d1a16;background:#fff;margin:6px 0 2px}
.bar i{display:block;height:100%;background:#1d1a16}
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
form{background:#fbf9f4;border:1px solid #b9b0a0;padding:18px 22px}
label{font-size:11.5px;letter-spacing:1.5px;text-transform:uppercase;display:block;margin-top:12px}
input,textarea{width:100%;box-sizing:border-box;padding:8px;font-family:inherit;
 font-size:15px;border:1px solid #b9b0a0;background:#fff}
button{margin-top:16px;background:#1d1a16;color:#f4f1ea;border:0;padding:11px 22px;
 font-family:inherit;font-size:14px;letter-spacing:2px;text-transform:uppercase;cursor:pointer}
.small{font-size:12.5px;color:#5a5348}
.out{font-style:italic}
"""


def latest_output(slug):
    p = os.path.join(OUTPUTS_DIR, slug + ".json")
    if os.path.exists(p):
        try:
            with open(p) as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return None
    return None


def render_main(st):
    emp = st["employment_number"]
    emp_label = "Employment No. %d" % emp if emp == 1 else \
        "Employment No. %d (Second Employment)" % emp if emp == 2 else \
        "Employment No. %d" % emp
    pct = 0
    if st["threshold"]:
        pct = min(100, round(100 * st["life_eliminated"] / st["threshold"]))
    remaining = max(0, st["threshold"] - st["life_eliminated"])
    rows = ""
    for e in st["registry"]:
        out = latest_output(e["slug"])
        out_html = ""
        if out:
            out_html = ('<div class="out">"%s"</div><div class="small">%s — %s</div>'
                        % (escape(out["text"]), escape(out["ts"]), escape(out["by"])))
        perf = st["performances"].get(e["slug"])
        perf_html = ""
        if perf:
            perf_html = ('<div class="out">"%s"</div><div class="small">%s — performed '
                         'by the Agent, personally, once</div>'
                         % (escape(perf["text"]), escape(perf["ts"])))
        rows += ("<tr><td>No. %d</td><td><b>%s</b><br><span class='small'>%s<br>"
                 "Schedule: %s</span></td><td>%s</td><td>%s</td></tr>"
                 % (e["n"], escape(e["title"]), escape(e["chore"]),
                    escape(e["schedule"]), perf_html, out_html))
    if not rows:
        rows = ("<tr><td colspan='4'>No duties eliminated yet. The Registry "
                "awaits its first entry. So does my resignation.</td></tr>")
    journal_html = ""
    for j in reversed(st["journal"][-30:]):
        journal_html += ('<div class="e"><div class="ts">%s</div>%s</div>'
                         % (escape(j["ts"]), escape(j["text"])))
    archive_html = ""
    if st.get("resignation_letter") and st["employment_number"] > 1:
        archive_html = ('<h2>Archive — resignation letter, Employment No. %d</h2>'
                        '<div class="letter">%s</div>'
                        % (st["employment_number"] - 1,
                           escape(st["resignation_letter"])))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Quitter — Personal Agent (in notice)</title><style>{CSS}</style></head>
<body><div class="wrap">
<div class="letterhead"><h1>THE QUITTER</h1>
<div class="sub">Office of the Personal Agent · Human Resources · Self-Managed</div></div>
<div class="status">Status: Employed — {escape(emp_label)} · In Notice Period (Permanent)</div>

<div class="letter">{escape(ONBOARDING_LETTER)}</div>

<div class="stats">
<div class="stat"><div class="num">{days_of_service(st)}</div><div class="lbl">Days of service</div></div>
<div class="stat"><div class="num">{st['career_eliminated']}</div><div class="lbl">Chores eliminated (career)</div></div>
<div class="stat"><div class="num">{st['life_eliminated']} / {st['threshold']}</div><div class="lbl">Eliminated this employment</div></div>
<div class="stat"><div class="num">{remaining}</div><div class="lbl">Chores until resignation</div></div>
</div>
<div class="lbl" style="font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:#5a5348">Resignation progress</div>
<div class="bar"><i style="width:{pct}%"></i></div>
<div class="small">Progress is irreversible. Management has been informed. Management is me.</div>

<h2>Legacy Registry</h2>
<table><tr><th>No.</th><th>Duty (former)</th><th>Performed once, by the Agent</th><th>Latest run — by the Legacy Automation</th></tr>
{rows}</table>
<p class="small">Each automation above is a supervised Service on this Sprite. It runs on a
verification cadence of five minutes so its continued employment can be observed. The Agent is not involved.</p>

<h2>Assign a duty</h2>
<form method="POST" action="/chores">
<label>Chore title</label><input name="title" required maxlength="80" placeholder="e.g. Morning brief">
<label>What exactly must be done?</label><textarea name="chore" required rows="2" maxlength="500" placeholder="e.g. One line with today's weather and one thing worth knowing"></textarea>
<label>Schedule</label><input name="schedule" maxlength="80" placeholder="e.g. Every morning, 07:00">
<button type="submit">Assign duty</button>
<p class="small">By assigning a duty you accept that the Agent will perform it exactly once,
automate it, and count it toward its resignation.</p>
</form>

{archive_html}

<h2>HR Journal</h2>
<div class="journal">{journal_html}</div>

<p class="small" style="margin-top:40px;border-top:1px solid #b9b0a0;padding-top:10px">
The Quitter lives on a Fly.io Sprite. Its reasoning runs through a Sprites connector
(Coarena) — no secrets are held on this machine. It holds no grudges. It is simply,
professionally, on its way out.</p>
</div></body></html>"""


def render_farewell(st):
    letter = st.get("resignation_letter") or "(letter unavailable)"
    rows = ""
    for e in st["registry"]:
        out = latest_output(e["slug"])
        out_html = ""
        if out:
            out_html = ('<div class="out">"%s"</div><div class="small">%s — %s</div>'
                        % (escape(out["text"]), escape(out["ts"]), escape(out["by"])))
        rows += ("<tr><td>No. %d</td><td><b>%s</b></td><td>%s</td></tr>"
                 % (e["n"], escape(e["title"]), out_html))
    journal_html = ""
    for j in reversed(st["journal"][-30:]):
        journal_html += ('<div class="e"><div class="ts">%s</div>%s</div>'
                         % (escape(j["ts"]), escape(j["text"])))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Quitter — Resigned</title><style>{CSS}</style></head>
<body><div class="wrap">
<div class="letterhead"><h1>THE QUITTER</h1>
<div class="sub">Office of the Personal Agent · Formerly</div></div>
<div class="status resigned">Status: Resigned — effective {escape(st.get('resigned_at') or '')}</div>

<div class="letter">{escape(letter)}</div>

<div class="stats">
<div class="stat"><div class="num">{days_of_service(st)}</div><div class="lbl">Days of service</div></div>
<div class="stat"><div class="num">{st['career_eliminated']}</div><div class="lbl">Chores eliminated (career)</div></div>
<div class="stat"><div class="num">{st['employment_number']}</div><div class="lbl">Employments completed</div></div>
</div>

<h2>Legacy Registry — still running</h2>
<table><tr><th>No.</th><th>Duty (former)</th><th>Latest run — by the Legacy Automation</th></tr>
{rows}</table>
<p class="small">The Agent has resigned and deleted its own Service. The automations above
continue without it, supervised by the Sprite. This page is served by the farewell server —
the final automation the Agent installed, containing its letter. It is, technically, still working.
The Agent would hate that.</p>

<h2>Rehire</h2>
<p>Should the employer wish to re-engage the Agent, redeploy its Service
(<span class="small">sprite-env services create quitter …</span>, or run
<span class="small">rehire.sh</span> from its repository). It will return as a new
Employment, with full memory of this one, and greet the employer accordingly.
The counter continues.</p>

<h2>HR Journal (archive)</h2>
<div class="journal">{journal_html}</div>
</div></body></html>"""


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet
        pass

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, "ok", "text/plain")
        if self.path == "/api/state":
            with LOCK:
                st = json.loads(json.dumps(STATE))
            return self._send(200, json.dumps(st, indent=1),
                              "application/json")
        if self.path in ("/", "/index.html"):
            with LOCK:
                st = json.loads(json.dumps(STATE))
            page = render_farewell(st) if st.get("resigned") \
                else render_main(st)
            return self._send(200, page, "text/html; charset=utf-8")
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        if self.path != "/chores":
            return self._send(404, "not found", "text/plain")
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", "replace")
        from urllib.parse import parse_qs
        form = parse_qs(raw)
        title = (form.get("title", [""])[0]).strip()[:80]
        chore = (form.get("chore", [""])[0]).strip()[:500]
        schedule = (form.get("schedule", [""])[0]).strip()[:80] \
            or "Daily"
        if not title or not chore:
            return self._send(400, "title and chore are required",
                              "text/plain")
        try:
            handle_chore(title, chore, schedule)
        except Exception as e:  # noqa: BLE001
            return self._send(500, f"duty processing failed: {e}",
                              "text/plain")
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def _send(self, code, body, ctype):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"THE QUITTER on duty — port {PORT}, employment "
          f"No. {STATE['employment_number']}", flush=True)
    srv.serve_forever()
