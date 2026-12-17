"""The agents from the workflow: research, hook, strategy, frame check, cover, analytics, lesson, reply."""
import json
import random
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import store, youtube, uploadpost
from .images import draw
from .llm import ask_json, thumbs


def _now():
    return datetime.now(timezone.utc)


# ---------------- research ----------------
def research(cfg, offline=False):
    """Find this week's outliers: Shorts doing far better than their channel's normal."""
    rc = cfg["research"]
    if offline:
        out = [{"id": "demo1", "title": "Every night it turned off. Then it didn't.", "channel": "demo", "views": 412000,
                "multiple": 34.0, "description": ""},
               {"id": "demo2", "title": "You won't guess why this dog waits here", "channel": "demo", "views": 96000,
                "multiple": 12.0, "description": ""}]
        store.save("outliers.json", {"updated": _now().isoformat(), "outliers": out, "scanned": 0})
        return out
    found, scanned = [], 0
    for handle in rc.get("channels", []):
        vids = [v for v in youtube.channel_recent(handle, 30) if 0 < v["seconds"] <= 180]
        scanned += len(vids)
        if len(vids) < 5:
            continue
        normal = statistics.median(v["views"] for v in vids) or 1
        for v in vids:
            v["multiple"] = round(v["views"] / normal, 1)
            if v["multiple"] >= rc.get("outlier_multiple", 5):
                found.append(v)
    for q in rc.get("search_queries", []):
        vids = youtube.search_shorts(q, days=rc.get("days", 7))
        scanned += len(vids)
        if vids:
            normal = statistics.median(v["views"] for v in vids) or 1
            for v in vids:
                v["multiple"] = round(v["views"] / normal, 1)
                if v["multiple"] >= 2:  # search results: compare to the pack
                    found.append(v)
    seen, uniq = set(), []
    for v in sorted(found, key=lambda v: v["multiple"], reverse=True):
        if v["id"] not in seen:
            seen.add(v["id"]); uniq.append(v)
    uniq = uniq[: rc.get("max_outliers", 15)]
    store.save("outliers.json", {"updated": _now().isoformat(), "outliers": uniq, "scanned": scanned})
    return uniq


# ---------------- hook bank ----------------
def hooks(cfg, outliers, offline=False):
    if not outliers:
        return store.load("hooks.json", [])
    bank = store.load("hooks.json", [])
    sample = [{"title": o["title"], "views": o["views"], "x_normal": o["multiple"], "desc": o.get("description", "")[:150]}
              for o in outliers]
    prompt = f"""You study why short-form videos win. These Shorts got far more views than their channel's normal:
{json.dumps(sample, indent=1)}

Pull out the HOOK patterns: how each one opens and makes people stay. Merge similar ones.
Existing hook bank (don't duplicate these, but you may sharpen them): {json.dumps([h['pattern'] for h in bank])}

Return {{"hooks": [{{"pattern": "2-4 word name", "example": "an example first line for an animated story", "why": "one short reason", "source": "which video title"}}]}}
Max 6 hooks."""
    new = ask_json(cfg, "hooks", prompt, offline=offline).get("hooks", [])
    known = {h["pattern"].lower(): h for h in bank}
    for h in new:
        if not h.get("pattern"):
            continue
        h["added"] = _now().date().isoformat()
        h.setdefault("wins", 0); h.setdefault("uses", 0)
        if h["pattern"].lower() in known:
            known[h["pattern"].lower()].update({k: v for k, v in h.items() if k in ("example", "why")})
        else:
            bank.append(h)
    bank = bank[-80:]
    store.save("hooks.json", bank)
    md = ["# Hook bank", "", "Auto-written by the hook agent. Wins = posts that beat your normal.", ""]
    md += [f"- **{h['pattern']}** (used {h.get('uses', 0)}, wins {h.get('wins', 0)}): \"{h['example']}\" ({h['why']})" for h in bank]
    store.path("hooks.md").write_text("\n".join(md) + "\n")
    return bank


# ---------------- strategy ----------------
def strategy(cfg, offline=False):
    posts = store.load("content_map.json", [])[-20:]
    summary = [{"title": p["title"], "theme": p.get("theme"), "style": p.get("style"), "hook": p.get("hook_pattern"),
                "result": p.get("verdict", "pending"), "x_normal": p.get("multiple")} for p in posts]
    bank = store.load("hooks.json", [])
    lessons = store.read_text("lessons.md", "(none yet)")[-3000:]
    prompt = f"""You are the strategy agent for an animated short-story channel ("{cfg['channel']['name']}").
Pick TODAY's video.

Allowed themes: {json.dumps(cfg['channel']['themes'])}
Allowed styles: {json.dumps(list(cfg['styles']))}
Hook bank (pattern: uses/wins): {json.dumps([{"pattern": h['pattern'], "uses": h.get('uses', 0), "wins": h.get('wins', 0)} for h in bank])}
Recent posts and how they did: {json.dumps(summary)}
Lessons learned so far:
{lessons}

Rules: lean into what won, avoid what flopped, but don't post the same theme+style twice in a row.
Try an unused hook about 1 in 4 times so the bank keeps learning.

Return {{"theme": "one of the allowed themes", "angle": "a specific fresh premise in one line", "hook_pattern": "a pattern name from the bank or empty", "style": "one of the allowed styles", "why": "one line"}}"""
    s = ask_json(cfg, "strategy", prompt, offline=offline)
    if s.get("theme") not in cfg["channel"]["themes"]:
        s["theme"] = random.choice(cfg["channel"]["themes"])
    if s.get("style") not in cfg["styles"]:
        s["style"] = cfg["style"]
    store.save("strategy.json", {**s, "date": _now().date().isoformat()})
    return s


# ---------------- frame check ----------------
def frame_check(cfg, story, paths, outdir: Path, offline=False, rounds=2):
    """Looks at every frame; redraws broken ones (bad hands, stray text, off-model characters)."""
    looks = "; ".join(f"{c['name']}: {c['look']}" for c in story.get("characters", []))
    redrawn = []
    for rnd in range(rounds):
        small = thumbs(paths, outdir / "thumbs")
        prompt = f"""You are the frame-check agent. Check each image for: deformed hands or faces, extra limbs,
visible text/letters/watermarks, characters not matching their description, or not matching the scene.
Characters: {looks or "n/a"}
Scenes: {json.dumps([s['image_prompt'] for s in story['scenes']])}
Be strict but only flag images a viewer would notice.
Return {{"bad": [{{"index": 0, "reason": "short fix instruction, e.g. 'girl has five fingers, no text on sign'"}}]}}"""
        bad = ask_json(cfg, "frame_check", prompt, images=small, offline=offline).get("bad", [])
        bad = [b for b in bad if isinstance(b.get("index"), int) and 0 <= b["index"] < len(paths)]
        if not bad:
            break
        for b in bad:
            paths[b["index"]] = draw(cfg, story, b["index"], outdir, offline=offline, fix=b.get("reason"), attempt=rnd + 1)
            redrawn.append({"index": b["index"], "reason": b.get("reason"), "round": rnd + 1})
    story["frame_check"] = redrawn
    return paths


# ---------------- cover + caption ----------------
def cover(cfg, story, paths, outdir: Path, offline=False):
    small = thumbs(paths, outdir / "thumbs")
    prompt = f"""You are the cover agent for a Short titled "{story['title']}".
Story: {' '.join(s['narration'] for s in story['scenes'])}
Pick the single most eye-catching frame for the cover (clear subject, emotion, no spoilers of the twist).
Write the post caption: 1-2 punchy sentences ending with a question that gets comments. Pick 5-8 hashtags incl. #shorts.
Return {{"best_index": 0, "description": "...", "hashtags": ["#shorts", "..."]}}"""
    c = ask_json(cfg, "cover", prompt, images=small, offline=offline)
    idx = c.get("best_index", 0)
    idx = idx if isinstance(idx, int) and 0 <= idx < len(paths) else 0
    story["description"] = c.get("description") or story.get("description", "")
    story["hashtags"] = c.get("hashtags") or story.get("hashtags", [])
    story["cover_index"] = idx
    img = Image.open(paths[idx]).convert("RGB").resize((1080, 1920))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 84)
    words, lines, line = story["title"].upper().split(), [], ""
    for w in words:
        if len(line + " " + w) > 16 and line:
            lines.append(line); line = w
        else:
            line = (line + " " + w).strip()
    lines.append(line)
    y = 300
    for ln in lines:
        d.text((540, y), ln, font=font, fill="white", anchor="mm", stroke_width=8, stroke_fill="black")
        y += 104
    p = outdir / "cover.jpg"
    img.save(p, quality=90)
    return p


# ---------------- analytics + lesson ----------------
def _views(stats):
    return sum(int(m.get("views") or 0) for m in stats.values())


def analytics(cfg, offline=False):
    """3 days after a post: pull stats, compare to your normal, write one lesson."""
    posts = store.load("content_map.json", [])
    wait = timedelta(days=cfg["analytics"].get("wait_days", 3))
    done = []
    measured = [_views(p["stats"]) for p in posts if p.get("stats")]
    for p in posts:
        if p.get("stats") or p.get("status") != "scheduled" or not p.get("scheduled_for"):
            continue
        if datetime.fromisoformat(p["scheduled_for"]) + wait > _now():
            continue
        if offline:
            p["platforms"] = {"youtube": {"id": "demo", "url": "https://youtube.com/shorts/demo"}}
            p["stats"] = {"youtube": {"views": 1200, "likes": 80, "comments": 6}}
        else:
            try:
                p["platforms"] = uploadpost.platform_ids(uploadpost.status(job_id=p.get("job_id"), request_id=p.get("request_id")))
            except Exception as e:
                p["analytics_error"] = str(e)[:200]
                continue
            p["stats"] = {}
            for plat, ids in p["platforms"].items():
                if ids.get("id"):
                    try:
                        p["stats"][plat] = uploadpost.post_metrics(plat, ids["id"])
                    except Exception as e:
                        p["stats"][plat] = {"error": str(e)[:200]}
        views = _views(p["stats"])
        normal = statistics.median(measured) if measured else views or 1
        p["multiple"] = round(views / max(normal, 1), 2)
        p["measured_at"] = _now().isoformat(timespec="seconds")
        lesson(cfg, p, offline)
        measured.append(views)
        done.append(p)
    store.save("content_map.json", posts)
    return done


def lesson(cfg, post, offline=False):
    prompt = f"""You are the lesson agent. A Short just got its 3-day results.
Title: {post['title']}
Theme: {post.get('theme')} | Style: {post.get('style')} | Hook: {post.get('hook_pattern')}
First line: {post.get('first_line', '')}
Stats: {json.dumps(post['stats'])}
Versus normal: {post['multiple']}x (1.0 = typical for this channel)
Past lessons: {store.read_text('lessons.md')[-1500:]}

Write ONE specific, reusable lesson (max 25 words) the strategy agent can act on. Don't repeat a past lesson.
Return {{"verdict": "win|normal|flop", "lesson": "..."}}"""
    out = ask_json(cfg, "lesson", prompt, offline=offline)
    post["verdict"], post["lesson"] = out.get("verdict", "normal"), (out.get("lesson") or "").strip()
    if post["verdict"] not in ("win", "normal", "flop"):
        post["verdict"] = "win" if post["multiple"] >= 1.5 else "flop" if post["multiple"] <= 0.6 else "normal"
    if not post["lesson"]:
        return
    label = {"win": "Win", "flop": "Flop"}.get(post["verdict"], "Normal")
    store.append_text("lessons.md", f"- {_now().date()} · {label} {post['multiple']}x · {post['title']}: {post['lesson']}")
    bank = store.load("hooks.json", [])
    for h in bank:
        if h["pattern"] == post.get("hook_pattern") and post["verdict"] == "win":
            h["wins"] = h.get("wins", 0) + 1
    store.save("hooks.json", bank)


# ---------------- replies ----------------
def draft_replies(cfg, offline=False):
    """Collect new comments from the last week and draft replies in your voice. Nothing is posted until /reply."""
    posts = [p for p in store.load("content_map.json", []) if p.get("platforms")]
    replied = set(store.load("replied.json", []))
    cutoff = _now() - timedelta(days=7)
    fresh = []
    for p in posts:
        if not p.get("scheduled_for") or datetime.fromisoformat(p["scheduled_for"]) < cutoff:
            continue
        for plat, ids in p["platforms"].items():
            try:
                if plat == "instagram" and ids.get("id"):
                    cs = [] if offline else uploadpost.ig_comments(post_id=ids["id"])
                elif plat == "youtube" and ids.get("id"):
                    cs = [] if offline else youtube.comments(ids["id"])
                else:
                    continue
            except Exception as e:
                print(f"comments {plat}: {e}")
                continue
            for c in cs:
                if c["id"] not in replied and c["text"].strip():
                    fresh.append({**c, "platform": plat, "post": p["title"], "url": ids.get("url")})
    fresh = fresh[: cfg["replies"].get("max_per_day", 10)]
    if not fresh:
        return []
    guide = store.read_text("voice_guide.md")
    prompt = f"""You are the reply agent. Reply to these comments as the channel owner, in this voice:
{guide}

Comments: {json.dumps([{"i": i, "post": c["post"], "user": c["user"], "text": c["text"]} for i, c in enumerate(fresh)])}

Rules: short (max 20 words), warm, specific to what they said, no hashtags, no links, never argue.
Skip spam or hateful comments (leave them out).
Return {{"replies": [{{"i": 0, "reply": "..."}}]}}"""
    drafts = ask_json(cfg, "replies", prompt, offline=offline).get("replies", [])
    out = []
    for d in drafts:
        if isinstance(d.get("i"), int) and 0 <= d["i"] < len(fresh) and d.get("reply"):
            out.append({**fresh[d["i"]], "reply": d["reply"]})
    store.save("replied.json", sorted(replied | {c["id"] for c in fresh}))  # don't re-draft the same comments
    return out


def send_replies(drafts, which):
    """which: 'all' or a set of 1-based numbers. Instagram posts automatically; YouTube needs a manual paste."""
    sent, manual = [], []
    for n, d in enumerate(drafts, 1):
        if which != "all" and n not in which:
            continue
        if d["platform"] == "instagram":
            try:
                uploadpost.ig_public_reply(d["id"], d["reply"])
                sent.append(n)
            except Exception as e:
                manual.append((n, f"failed: {e}"[:150]))
        else:
            manual.append((n, d.get("url") or ""))
    return sent, manual
