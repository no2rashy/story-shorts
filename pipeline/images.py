"""Scene images from Pollinations (free). Same seed + full character looks in every prompt keeps them consistent."""
import io
import os
import random
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

POLLINATIONS = os.environ.get("POLLINATIONS_BASE", "https://image.pollinations.ai/prompt/")


def scene_prompt(cfg, story, scene):
    looks = "; ".join(f"{c['name']}: {c['look']}" for c in story.get("characters", []))
    style = cfg["styles"].get(story.get("style"), cfg["style_def"])
    parts = [style["prompt_prefix"], scene["image_prompt"]]
    if looks:
        parts.append(f"Characters: {looks}")
    return ". ".join(parts)


def _fetch(cfg, prompt, seed):
    ic = cfg["images"]
    q = {
        "width": ic["width"], "height": ic["height"], "seed": seed,
        "model": ic.get("model", "flux"), "nologo": "true", "enhance": "false",
        "negative": cfg["style_def"].get("negative", "text, watermark, logo, blurry"),
    }
    url = POLLINATIONS + urllib.parse.quote(prompt[:1800]) + "?" + urllib.parse.urlencode(q)
    headers = {}
    if os.environ.get("POLLINATIONS_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['POLLINATIONS_TOKEN']}"
    for attempt in range(5):
        try:
            r = requests.get(url, headers=headers, timeout=180)
            if r.ok and r.headers.get("content-type", "").startswith("image") and len(r.content) > 20_000:
                return Image.open(io.BytesIO(r.content)).convert("RGB")
        except requests.RequestException:
            pass
        time.sleep(10 * (attempt + 1))   # free tier: one request at a time, back off on errors
    raise RuntimeError("Pollinations didn't return an image")


def _placeholder(cfg, idx, text):
    """Offline stand-in so the pipeline can be tested without network."""
    w, h = cfg["images"]["width"], cfg["images"]["height"]
    rnd = random.Random(idx)
    top = tuple(rnd.randint(40, 200) for _ in range(3))
    bot = tuple(rnd.randint(20, 120) for _ in range(3))
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bot)))
    for _ in range(6):
        r = rnd.randint(80, 260)
        x, y = rnd.randint(0, w), rnd.randint(300, h - 300)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rnd.randint(90, 255) for _ in range(3)))
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
    d.text((w // 2, 260), f"SCENE {idx + 1}", fill="white", font=font, anchor="mm")
    small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    words, line, y = text.split(), "", 360
    for wd in words[:40]:
        if len(line) + len(wd) > 38:
            d.text((w // 2, y), line, fill="white", font=small, anchor="mm"); y += 46; line = ""
        line += wd + " "
    d.text((w // 2, y), line, fill="white", font=small, anchor="mm")
    return img


def make_images(cfg, story, outdir: Path, offline=False):
    outdir.mkdir(parents=True, exist_ok=True)
    story["seed"] = story.get("seed") or random.randint(1, 10_000_000)
    return [draw(cfg, story, i, outdir, offline) for i in range(len(story["scenes"]))]


def draw(cfg, story, i, outdir: Path, offline=False, fix=None, attempt=0):
    """Draw scene i. `fix` is the frame-check agent's note; a new seed is used on redraws."""
    scene = story["scenes"][i]
    prompt = scene_prompt(cfg, story, scene)
    if fix:
        prompt += f". Make sure: {fix}"
    seed = story["seed"] + attempt * 7919
    img = _placeholder(cfg, i, scene["image_prompt"]) if offline else _fetch(cfg, prompt, seed)
    p = outdir / f"scene_{i:02d}.png"
    img.save(p)
    if not offline:
        time.sleep(3)
    return p
