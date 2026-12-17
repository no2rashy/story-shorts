"""Script agent: writes the story using today's strategy and a hook pattern that already won."""
import json

from . import store
from .llm import ask_json


def remember(story):
    hist = store.load("history.json", [])
    hist.append({"title": story["title"], "theme": story.get("theme", "")})
    store.save("history.json", hist[-200:])


def build_prompt(cfg, strategy):
    ch, st = cfg["channel"], cfg["story"]
    words = int(st["target_seconds"] * st["words_per_minute"] / 60)
    recent = [h["title"] for h in store.load("history.json", [])[-40:]]
    recurring = ch.get("recurring_character") or ""
    hook_bank = store.load("hooks.json", [])
    hook = next((h for h in hook_bank if h["pattern"] == strategy.get("hook_pattern")), None)
    hook_txt = f'Open with the "{hook["pattern"]}" hook. Example of it working: "{hook["example"]}" ({hook["why"]}).' if hook else \
        "Open with a hook that makes people stay in the first 2 seconds (a question, a strange fact, or stakes)."
    return f"""You write original short stories for a vertical video series called "{ch['name']}".
Language: {ch['language']}. Audience: general, family-friendly.

Today's brief (from the strategy agent):
- Theme: {strategy['theme']}
- Angle: {strategy.get('angle', '')}
{"- The main character is always: " + recurring if recurring else ""}

Hook: {hook_txt} Never "Once upon a time".

Rules:
- About {words} words of narration in total, split across exactly {st['scenes']} scenes.
- Clear arc: setup, problem, escalation, twist, payoff. The last line lands hard or loops back to the first line.
- Short spoken sentences, written to be read aloud. No emojis, no stage directions.
- Original: no well-known plots, characters, brands or real people.
- Don't repeat these past titles or their plots: {json.dumps(recent)}

For each scene write an image prompt for ONE clear moment: who, action, setting, mood, camera angle.
Describe every character's look in full in every image prompt (same clothes and colours each time).
No text or signs in images.

Return JSON:
{{"title": "catchy, under 60 chars",
  "characters": [{{"name": "...", "look": "fixed visual description"}}],
  "scenes": [{{"narration": "...", "image_prompt": "..."}}],
  "description": "1-2 sentence post caption ending with a question",
  "hashtags": ["#shorts", "..."]}}"""


def validate(story, n_scenes):
    assert story.get("title"), "missing title"
    scenes = story.get("scenes") or []
    assert len(scenes) >= 3, "too few scenes"
    for s in scenes:
        assert s.get("narration") and s.get("image_prompt"), "scene missing fields"
    story["scenes"] = scenes[: n_scenes + 2]
    story.setdefault("characters", [])
    story.setdefault("description", story["title"])
    story.setdefault("hashtags", ["#shorts", "#story"])
    return story


def write_story(cfg, strategy, offline=False):
    last = None
    for _ in range(3):
        try:
            story = validate(ask_json(cfg, "script", build_prompt(cfg, strategy), offline=offline), cfg["story"]["scenes"])
            story.update(theme=strategy["theme"], hook_pattern=strategy.get("hook_pattern", ""),
                         style=strategy.get("style", cfg["style"]))
            return story
        except AssertionError as e:
            last = e
    raise RuntimeError(f"Story failed validation: {last}")
