"""Writes the story with Gemini (free API key). No Claude usage at runtime."""
import json
import os
import random
import re
import time
from pathlib import Path

import requests

from .config import ROOT

HISTORY = ROOT / "history.json"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def remember(story):
    hist = _history()
    hist.append({"title": story["title"], "theme": story.get("theme", "")})
    HISTORY.write_text(json.dumps(hist[-200:], indent=2))


def build_prompt(cfg):
    ch, st = cfg["channel"], cfg["story"]
    words = int(st["target_seconds"] * st["words_per_minute"] / 60)
    theme = random.choice(ch["themes"])
    recent = [h["title"] for h in _history()[-40:]]
    recurring = ch.get("recurring_character") or ""
    prompt = f"""You write original short stories for a vertical video series called "{ch['name']}".
Language: {ch['language']}. Audience: general, family-friendly.

Write ONE new story on this theme: {theme}.
{"The main character is always: " + recurring + "." if recurring else ""}

Rules:
- About {words} words of narration in total, split across exactly {st['scenes']} scenes.
- Scene 1 opens with a hook that makes people stay in the first 2 seconds (a question, a strange fact, or stakes). No "Once upon a time".
- Clear arc: setup, problem, escalation, twist, payoff. The last line should land hard or loop back to the first line.
- Short spoken sentences. Written to be read aloud. No emojis, no stage directions.
- Original: don't reuse well-known plots, characters, brands or real people.
- Do NOT repeat any of these past titles or their plots: {json.dumps(recent)}

For each scene also write an image prompt describing ONE clear moment: who, action, setting, mood, camera angle.
Describe every character's look in full in every image prompt (same clothes and colours each time) so the images stay consistent.
Never put text or signs in images.

Return JSON only, matching:
{{
  "title": "catchy title under 60 chars",
  "characters": [{{"name": "...", "look": "fixed visual description"}}],
  "scenes": [{{"narration": "...", "image_prompt": "..."}}],
  "description": "1-2 sentence caption for the post, ends with a question to drive comments",
  "hashtags": ["#shorts", "..."]
}}"""
    return prompt, theme


def _call_gemini(cfg, prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 1.0, "responseMimeType": "application/json"},
    }
    url = GEMINI_URL.format(model=cfg["llm"]["model"])
    for attempt in range(4):
        r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=120)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(15 * (attempt + 1))
            continue
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(re.sub(r"^```(json)?|```$", "", text.strip()))
    raise RuntimeError(f"Gemini kept failing: {r.status_code} {r.text[:300]}")


def validate(story, n_scenes):
    assert story.get("title"), "missing title"
    scenes = story.get("scenes") or []
    assert len(scenes) >= 3, "too few scenes"
    for s in scenes:
        assert s.get("narration") and s.get("image_prompt"), "scene missing fields"
    story["scenes"] = scenes[: max(n_scenes, 3) + 2]
    story.setdefault("characters", [])
    story.setdefault("description", story["title"])
    story.setdefault("hashtags", ["#shorts", "#story"])
    return story


def write_story(cfg, offline=False):
    if offline:
        return json.loads((ROOT / "samples" / "story.json").read_text())
    prompt, theme = build_prompt(cfg)
    last_err = None
    for _ in range(3):
        try:
            story = validate(_call_gemini(cfg, prompt), cfg["story"]["scenes"])
            story["theme"] = theme
            return story
        except (AssertionError, json.JSONDecodeError, KeyError) as e:
            last_err = e
    raise RuntimeError(f"Story generation failed: {last_err}")
