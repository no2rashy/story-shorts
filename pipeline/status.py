"""Every agent reports here; the dashboard reads data/status.json.

In GitHub Actions each change is also pushed (via the API, no git noise on main) to a
`status` branch, so the dashboard shows agents lighting up live during a run.
"""
import base64
import json
import os
import threading
import time
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone

from . import llm, store

AGENTS = ["analytics", "lesson", "reply", "research", "hook", "strategy", "script",
          "video", "frame_check", "cover", "review", "post"]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_lock = threading.Lock()


def _publish(s):
    """Best effort: PUT data/status.json on the `status` branch. Never breaks a run."""
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    branch = os.environ.get("STATUS_BRANCH")
    if not (token and repo and branch):
        return
    import requests
    api = f"https://api.github.com/repos/{repo}"
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        with _lock:
            if requests.get(f"{api}/branches/{branch}", headers=h, timeout=20).status_code == 404:
                base = requests.get(f"{api}/git/ref/heads/{os.environ.get('GITHUB_REF_NAME', 'main')}", headers=h, timeout=20).json()
                requests.post(f"{api}/git/refs", headers=h, timeout=20,
                              json={"ref": f"refs/heads/{branch}", "sha": base["object"]["sha"]})
            cur = requests.get(f"{api}/contents/data/status.json", headers=h, params={"ref": branch}, timeout=20)
            body = {"message": "status", "branch": branch,
                    "content": base64.b64encode(json.dumps(s, indent=1).encode()).decode()}
            if cur.ok:
                body["sha"] = cur.json()["sha"]
            requests.put(f"{api}/contents/data/status.json", headers=h, json=body, timeout=20)
    except Exception as e:  # dashboard lag is fine; a dead run is not
        print(f"(status publish skipped: {e})")


def _save(s):
    store.save("status.json", s)
    _publish(s)


def _load():
    s = store.load("status.json", {})
    s.setdefault("agents", {a: {"state": "idle"} for a in AGENTS})
    s.setdefault("runs", [])
    for a in AGENTS:
        s["agents"].setdefault(a, {"state": "idle"})
    return s


def start_run(run_id, kind="daily"):
    s = _load()
    s["run"] = {"id": run_id, "kind": kind, "started": _now(), "state": "running"}
    _save(s)


def finish_run(state="done", extra=None):
    s = _load()
    run = s.get("run", {})
    run.update(state=state, ended=_now(), **(extra or {}))
    run["brains"] = [{"task": t, "provider": p} for t, p in llm.USAGE_LOG]
    s["runs"] = ([run] + s["runs"])[:30]
    _save(s)


def set_agent(name, **fields):
    s = _load()
    s["agents"][name].update(fields)
    _save(s)


@contextmanager
def agent(name, note=""):
    """with agent("research"): ...  -> running / done / failed, with timing and which brain answered."""
    before = len(llm.USAGE_LOG)
    t0 = time.time()
    set_agent(name, state="running", started=_now(), note=note, error=None)
    try:
        yield
    except Exception as e:
        set_agent(name, state="failed", ended=_now(), secs=round(time.time() - t0, 1),
                  error=f"{type(e).__name__}: {e}"[:300])
        traceback.print_exc()
        raise
    used = [p for _, p in llm.USAGE_LOG[before:]]
    set_agent(name, state="done", ended=_now(), secs=round(time.time() - t0, 1),
              provider=used[-1] if used else None)
