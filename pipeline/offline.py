"""Canned answers for `--offline` test runs. Shapes match what the real agents return."""
import json

from .config import ROOT


def answer(task, prompt):
    if task == "script":
        return json.loads((ROOT / "samples" / "story.json").read_text())
    if task == "hooks":
        return {"hooks": [
            {"pattern": "Broken routine", "example": "Every night for 40 years it switched off. Then one night it didn't.",
             "why": "sets a rule then breaks it in the first line", "source": "offline sample"},
            {"pattern": "Direct challenge", "example": "You won't guess why this dog waits at the station.",
             "why": "dares the viewer to keep watching", "source": "offline sample"}]}
    if task == "strategy":
        return {"theme": "a mystery in an ordinary place with a clever twist", "angle": "a lighthouse that refuses to turn off",
                "hook_pattern": "Broken routine", "style": "2d_cartoon", "why": "offline test pick"}
    if task == "frame_check":
        return {"bad": []}
    if task == "cover":
        return {"best_index": 0, "description": "Some lights stay on for a reason. Did you guess the twist?",
                "hashtags": ["#shorts", "#story", "#animation", "#mystery"]}
    if task == "lesson":
        return {"verdict": "normal", "lesson": "Offline test: mystery + broken-routine hook held attention."}
    if task == "replies":
        return {"replies": []}
    raise KeyError(task)
