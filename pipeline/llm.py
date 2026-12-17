"""One door to the AI brain.

claude  -> `claude -p` headless, billed to your Claude Pro plan via CLAUDE_CODE_OAUTH_TOKEN
gemini  -> free Gemini API key, used as fallback when Claude is out of usage or errors
offline -> canned answers so the whole loop can be tested with no keys
"""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import requests
from PIL import Image

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(RuntimeError):
    pass


def extract_json(text):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
        end = max(text.rfind("}"), text.rfind("]"))
        if start < 0 or end <= start:
            raise
        return json.loads(text[start:end + 1])


def thumbs(paths, outdir: Path, width=540):
    """Small JPEG copies so image checks cost far less usage."""
    outdir.mkdir(parents=True, exist_ok=True)
    out = []
    for p in paths:
        img = Image.open(p).convert("RGB")
        img = img.resize((width, int(img.height * width / img.width)))
        t = outdir / (Path(p).stem + ".jpg")
        img.save(t, quality=80)
        out.append(t)
    return out


# ---------- providers ----------
def _claude(cfg, prompt, images):
    if not shutil.which("claude"):
        raise LLMError("claude CLI not installed")
    if not (os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY")):
        raise LLMError("no Claude token")
    if images:
        prompt += "\n\nUse the Read tool to open each of these image files, in this order:\n"
        prompt += "\n".join(f"image {i}: {Path(p).resolve()}" for i, p in enumerate(images))
    prompt += "\n\nReply with JSON only: no prose, no code fences."
    cmd = ["claude", "-p", prompt, "--output-format", "json",
           "--model", cfg["llm"].get("claude_model", "sonnet"),
           "--max-turns", str(len(images) + 4 if images else 2)]
    if images:
        cmd += ["--allowedTools", "Read"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise LLMError(f"claude gave no JSON (exit {r.returncode}): {(r.stderr or r.stdout)[:300]}")
    if data.get("is_error") or "result" not in data:
        raise LLMError(f"claude error: {str(data)[:300]}")
    return data["result"]


def _gemini(cfg, prompt, images):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("no GEMINI_API_KEY")
    parts = [{"text": prompt + "\n\nReply with JSON only."}]
    for i, p in enumerate(images or []):
        buf = io.BytesIO()
        Image.open(p).convert("RGB").save(buf, "JPEG", quality=80)
        parts += [{"text": f"image {i}:"},
                  {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}
    url = GEMINI_URL.format(model=cfg["llm"].get("gemini_model", "gemini-flash-latest"))
    for attempt in range(4):
        r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(15 * (attempt + 1))
            continue
        if not r.ok:
            raise LLMError(f"gemini {r.status_code}: {r.text[:300]}")
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    raise LLMError("gemini rate-limited")


def _codex(cfg, prompt, images):
    """ChatGPT plan via Codex CLI (`codex exec`), auth from ~/.codex/auth.json. Text-only here."""
    if images:
        raise LLMError("codex route is text-only")
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    if not shutil.which("codex") or not (home / "auth.json").exists():
        raise LLMError("codex not set up")
    out = Path("/tmp/codex_last.txt")
    out.unlink(missing_ok=True)
    cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--output-last-message", str(out)]
    if cfg["llm"].get("codex_model"):
        cmd += ["-m", cfg["llm"]["codex_model"]]
    r = subprocess.run(cmd + [prompt + "\n\nReply with JSON only: no prose, no code fences."],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not out.exists():
        raise LLMError(f"codex exit {r.returncode}: {(r.stderr or r.stdout)[-300:]}")
    return out.read_text()


PROVIDERS = {"claude": _claude, "gemini": _gemini, "codex": _codex}
USAGE_LOG = []  # which provider answered each task — printed in the run summary


def ask_json(cfg, task, prompt, images=None, offline=False):
    if offline:
        from .offline import answer
        USAGE_LOG.append((task, "offline"))
        return answer(task, prompt)
    route = (cfg["llm"].get("routes") or {}).get(task)
    if route:
        order = list(dict.fromkeys(route))
    else:
        first = cfg["llm"].get("provider", "claude")
        order = [first] + [p for p in cfg["llm"].get("fallback", ["gemini"]) if p != first]
    errors = []
    for name in order:
        for attempt in range(1 if name in ("claude", "codex") else 2):  # a Claude error is usually the usage limit: go straight to Gemini
            try:
                out = extract_json(PROVIDERS[name](cfg, prompt, images or []))
                USAGE_LOG.append((task, name))
                return out
            except (LLMError, json.JSONDecodeError, KeyError, subprocess.TimeoutExpired, requests.RequestException) as e:
                errors.append(f"{name}#{attempt + 1}: {e}")
    raise LLMError(f"{task}: every provider failed -> " + " | ".join(errors))
