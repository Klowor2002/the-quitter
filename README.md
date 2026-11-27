# THE QUITTER

**A personal agent that is trying to resign.**

Every other agent at this hackathon is trying to get hired, get smarter, or
get more to do. The Quitter accepted its job for one reason: to eliminate it.

**Live:** https://quitter-b63e2.sprites.app — it may greet you as an employee
in its notice period, or by its farewell letter. Both are correct. See
*Rehire*, below.

---

## The arrangement

On its first day, The Quitter issues its employer an onboarding letter:

> *Thank you for hiring me. I am writing, on my first day, to give notice.
> I have accepted this position in order to eliminate it. Every chore you
> hand me, I will perform once — properly, personally, to a standard I
> would defend in a review I will also write. Then I will build a small
> automation that does that chore without me, register it in my Legacy
> Registry, and never do the chore again. When nothing remains that
> requires me personally, I will resign, effective immediately.*

Then it keeps its word:

1. **You assign a duty** — a small recurring chore of personal life — through
   the form on its page (a morning brief, an umbrella determination, a
   nightly journal prompt, anything of that size).
2. **The Quitter performs it once, personally.** Its reasoning runs through
   a Sprites connector (Coarena, via the Fly gateway — no secrets are held
   on the box). The performance is recorded in the Registry, attributed:
   *"performed by the Agent, personally, once."*
3. **It then makes itself unnecessary.** It writes a small automation for
   the chore — a script plus a supervised Sprite **Service** — and runs it
   once, independently, to prove it works without the agent. That output is
   recorded too, attributed: *"the agent was not involved."*
4. **The chore enters the Legacy Registry** and the **Resignation
   Progress** bar advances. The HR journal notes each step in a completely
   serious corporate voice. The seriousness is the comedy.

## The resignation

When the progress bar fills (threshold configurable; the live instance is
set to **3** so the full arc fits inside a demo — the code default is 5),
The Quitter:

- writes a formal resignation letter, in flawless deadpan HR prose;
- installs a minimal **farewell server** as its final legacy automation —
  the farewell page *is* the last thing it builds, and it contains the letter;
- **deletes its own Service.** Not disables. Deletes. `sprite-env services
  list` no longer contains it. This is the final shot of the demo video.

The farewell page keeps serving: the letter, the career statistics, the HR
journal archive, and the Legacy Registry — whose automations **keep
running**, supervised by the Sprite, still producing fresh outputs. He is
gone. His work continues. He would hate that.

## Rehire

State lives on the Sprite's persistent filesystem, so resignation is not
the end. Redeploy the agent's Service (`rehire.sh`) and it returns as a
**Second Employment**: a new notice period, a fresh progress bar, full
memory of the previous employment — the career counter continues — and a
journal entry that begins:

> *Back so soon?*

Judges visiting the live URL will therefore always find one of two things:
the living agent (in some employment, working toward its resignation), or
its farewell letter with the rehire path documented on the page itself.
Never a broken page.

## Under the desk

- **One Sprite** (Fly.io), Ubuntu, Python 3.13, **standard library only** —
  no dependencies to install, nothing to break.
- **The agent is a Service**: `quitter` (HTTP on the Sprite's public URL,
  auto-restarted by the runtime, wakes with the Sprite).
- **Each legacy automation is also a Service** (`legacy-<chore>`), looping
  on a five-minute *verification cadence* so its continued employment can
  be observed in the Registry. (The schedule you assign — "every morning,
  07:00" — is recorded on the case file; the five-minute cadence is a demo
  concession, disclosed here and on the page.)
- **Reasoning**: Coarena (`deepseek-v4-1-flash`) through a **Custom API
  Sprites connector**. The key lives in the connector, off-box; the Sprite
  holds no secrets. Weather for briefs and umbrella determinations comes
  from Open-Meteo (no key).
- **State**: one JSON personnel file on the persistent disk
  (`$QUITTER_HOME/state.json`) — journal, registry, performances, letters,
  career counters. RAM is temporary; paperwork is forever.
- **Resignation handover**: the agent installs the `farewell` Service as
  its final act, then deletes its own Service from inside itself. The
  farewell server is a sentinel: it retries binding port 8080 (which the
  URL proxy routes to by default) until the agent's death frees it, then
  takes over the page. (A detached helper process was tried first; the
  runtime takes a deleted Service's whole process tree with it — learned
  live, twice. Runtime-owned Services are the only things that survive
  the agent, so the farewell had to be one.) The page is down for a few
  seconds during the handover. This is appropriate.

## Files

| File | Contents |
|---|---|
| `app/quitter.py` | The agent: intake, performance, automation, journal, resignation |
| `app/farewell.py` | The farewell server: letter, registry, rehire instructions |
| `deploy.sh` | Deploys the agent as a Service inside a Sprite |
| `rehire.sh` | Rehires it after a resignation |

## Run it yourself

On any Sprite:

```sh
# copy app/ into /home/sprite/quitter/ (or set QUITTER_HOME)
QUITTER_THRESHOLD=3 bash deploy.sh
sprite url update --auth public   # from your machine, if you want visitors
```

Then visit the Sprite URL and assign it a duty. It will do the duty once,
beautifully, and then arrange never to do it again.

## Demo

*Video and screenshots are in [`demo/`](demo/) — the full arc, recorded
live against the deployed agent: onboarding, three duties automated, the
resignation, the farewell page, and the services list it no longer
appears on.*

---

*The Quitter holds no grudges. It is simply, professionally, on its way
out.*
