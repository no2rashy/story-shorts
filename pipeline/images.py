"""Scene images from Pollinations (free). Same seed + full character looks in every prompt keeps them consistent."""
import io
import os
import random
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

LEGACY = "https://image.pollinations.ai/prompt/"   # keyless, 1 image / 45s, often overloaded
GEN = "https://gen.pollinations.ai/image/"         # needs a free key from enter.pollinations.ai


def scene_prompt(cfg, story, scene):
    # only describe characters who are actually in this scene (otherwise they appear everywhere)
    text = scene["image_prompt"].lower()
    chars = [c for c in story.get("characters", []) if c.get("name", "").split()[-1].lower().strip(".") in text
             or c.get("name", "").lower() in text]
    looks = "; ".join(f"{c['name']}: {c['look']}" for c in chars)
    style = cfg["styles"].get(story.get("style"), cfg["style_def"])
    parts = [style["prompt_prefix"], scene["image_prompt"]]
    if looks:
        parts.append(f"Characters in this shot (no one else): {looks}")
    return ". ".join(parts)


def _fetch(cfg, prompt, seed):
    ic = cfg["images"]
    model = ic.get("model", "flux")
    neg = cfg["style_def"].get("negative", "")
    token = "".join((os.environ.get("POLLINATIONS_TOKEN") or "").split())
    path = urllib.parse.quote(prompt[:1500])
    routes = []
    if token:  # new API: key required; 9:16 at a size the free models handle well
        q = {"model": model, "width": 768, "height": 1344, "seed": seed}
        if neg and model in ("flux", "zimage"):
            q["negative_prompt"] = neg
        routes.append(("gen", GEN + path + "?" + urllib.parse.urlencode(q), {"Authorization": f"Bearer {token}"}, 2))
    # classic free API: max 768x768 area, 1 image / 45s
    q = {"width": 576, "height": 1024, "seed": seed}
    routes.append(("legacy", LEGACY + path + "?" + urllib.parse.urlencode(q), {}, 48))
    errors = []
    for name, url, headers, gap in routes:
        for attempt in range(4):
            try:
                r = requests.get(url, headers=headers, timeout=180)
                ct = r.headers.get("content-type", "")
                if r.ok and ct.startswith("image") and len(r.content) > 20_000:
                    time.sleep(gap)
                    img = Image.open(io.BytesIO(r.content)).convert("RGB")
                    return img.resize((ic["width"], ic["height"]), Image.LANCZOS)  # renderer expects full size
                err = f"{name} {r.status_code} {ct} {r.text[:200] if not ct.startswith('image') else len(r.content)}"
                errors.append(err)
                print("  [image] " + err)
                if r.status_code in (400, 401, 402, 403):
                    break  # needs a key / out of credit: try the next route
            except requests.RequestException as ex:
                errors.append(f"{name} {type(ex).__name__}")
                print(f"  [image] {name} {type(ex).__name__}: {str(ex)[:150]}")
            time.sleep(gap * (attempt + 1))
    raise RuntimeError("Pollinations didn't return an image: " + " | ".join(errors[:2] + errors[-2:]))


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
    return p
