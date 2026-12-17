"""story-shorts — the agent loop.

python run.py daily [--offline]        6am job: analytics -> lesson -> reply drafts -> research -> hooks -> strategy
                                        -> script -> video -> frame check -> cover -> review issue
python run.py post --dir out/<id>       after /post: schedule for 7pm, add to content map
python run.py reply-send --file F --which all|1,3
"""
import argparse
import base64
import json
import random
import time
from pathlib import Path

from pipeline import agents, status, store
from pipeline import story as story_mod
from pipeline.config import load_config
from pipeline.images import make_images
from pipeline.render import render
from pipeline.voice import make_voice
from pipeline import uploadpost


def soft(name, fn, *a, **kw):
    """Run an agent that's allowed to fail without killing the day (shows red on the dashboard)."""
    try:
        with status.agent(name):
            return fn(*a, **kw)
    except Exception as e:
        print(f"[{name}] failed, carrying on: {e}")
        return None


def review_body(st, run_id, out: Path):
    redraws = st.get("frame_check") or []
    lines = [f"## {st['title']}", "", "▶️ **[Watch the video](VIDEO_URL)** · 🖼 [Cover](COVER_URL)", "",
             f"**Caption:** {st.get('description', '')}", f"**Tags:** {' '.join(st.get('hashtags', []))}", "",
             f"**Strategy:** {st.get('theme')} · style `{st.get('style')}` · hook *{st.get('hook_pattern') or 'free'}*",
             f"**Frame check:** {'all frames passed' if not redraws else f'redrew {len(redraws)}: ' + '; '.join(r['reason'] or '' for r in redraws)}",
             "", "<details><summary>Script</summary>", ""] + [s["narration"] for s in st["scenes"]] + [
             "", "</details>", "", "---",
             "Comment **/post** to schedule it for the next 7pm, **/skip** to bin it, or **/redo** for a new one.",
             "", f"<!-- run:{run_id} -->"]
    (out / "review.md").write_text("\n".join(lines) + "\n")


def replies_body(drafts, out: Path):
    lines = [f"## {len(drafts)} new comments — drafted replies", ""]
    for n, d in enumerate(drafts, 1):
        where = "IG (auto)" if d["platform"] == "instagram" else f"YouTube ([paste manually]({d.get('url') or ''}))"
        lines += [f"**{n}.** {where} · on *{d['post']}* · @{d['user']}", f"> {d['text'][:300]}", f"↪ {d['reply']}", ""]
    payload = base64.b64encode(json.dumps(drafts).encode()).decode()
    lines += ["---", "Comment **/reply all**, **/reply 1,3** to send some, or **/skip** to ignore.",
              "", f"<!-- replies:{payload} -->"]
    (out / "replies.md").write_text("\n".join(lines) + "\n")


def daily(cfg, out_root: Path, offline: bool, skip_learning=False):
    run_id = time.strftime("%Y%m%d-%H%M%S")
    out = out_root / run_id
    out.mkdir(parents=True, exist_ok=True)
    status.start_run(run_id)
    t0 = time.time()
    try:
        if not skip_learning:
            # 1. learn from posts that are 3 days old
            with_stats = soft("analytics", agents.analytics, cfg, offline=offline) or []
            status.set_agent("lesson", state="done" if with_stats else "idle",
                             note=f"{len(with_stats)} new lesson(s)" if with_stats else "nothing to measure yet")
            # 2. reply drafts
            drafts = soft("reply", agents.draft_replies, cfg, offline=offline) or []
            if drafts:
                replies_body(drafts, out)
            # 3. research + hook bank
            outliers = soft("research", agents.research, cfg, offline=offline) or []
            soft("hook", agents.hooks, cfg, outliers, offline=offline)
        # 4. strategy picks today's video
        strat = soft("strategy", agents.strategy, cfg, offline=offline) or {
            "theme": random.choice(cfg["channel"]["themes"]), "angle": "", "hook_pattern": "", "style": cfg["style"]}
        # 5. script
        with status.agent("script"):
            st = story_mod.write_story(cfg, strat, offline=offline)
        print(f"[script] {st['title']}  ({len(st['scenes'])} scenes, {st['style']})")
        # 6. video agent: frames first so the frame check can fix them before rendering
        with status.agent("video", note="drawing frames"):
            imgs = make_images(cfg, st, out / "images", offline=offline)
        with status.agent("frame_check"):
            imgs = agents.frame_check(cfg, st, imgs, out / "images", offline=offline)
        with status.agent("video", note="voice, captions, music"):
            voices = make_voice(cfg, st, out / "voice", offline=offline)
            video, secs = render(cfg, st, imgs, voices, out)
        # 7. cover + caption
        with status.agent("cover"):
            agents.cover(cfg, st, imgs, out, offline=offline)
        st["first_line"] = st["scenes"][0]["narration"]
        (out / "story.json").write_text(json.dumps(st, indent=2))
        review_body(st, run_id, out)
        story_mod.remember(st)
        status.set_agent("review", state="waiting", note=st["title"], started=status._now())
        status.finish_run("done", {"title": st["title"], "seconds": round(secs, 1), "took": round(time.time() - t0)})
        (out_root / "latest.txt").write_text(run_id)
        print(f"[done]  {video}  {secs:.1f}s in {time.time() - t0:.0f}s")
    except Exception:
        status.finish_run("failed")
        raise
    return out


def post(cfg, d: Path):
    st = json.loads((d / "story.json").read_text())
    run_id = d.name
    with status.agent("post"):
        res = uploadpost.post(cfg, st, d / "video.mp4", d / "cover.jpg", run_id)
    posts = store.load("content_map.json", [])
    posts.append({"run_id": run_id, "title": st["title"], "theme": st.get("theme"), "style": st.get("style"),
                  "hook_pattern": st.get("hook_pattern"), "first_line": st.get("first_line", ""),
                  "job_id": res["job_id"], "request_id": res["request_id"],
                  "scheduled_for": res["scheduled_for"] or status._now(), "status": "scheduled"})
    store.save("content_map.json", posts)
    bank = store.load("hooks.json", [])
    for h in bank:
        if h["pattern"] == st.get("hook_pattern"):
            h["uses"] = h.get("uses", 0) + 1
    store.save("hooks.json", bank)
    status.set_agent("review", state="done", note="approved")
    status.set_agent("post", note=f"scheduled {res['scheduled_for'] or 'now'}")
    print(json.dumps(res, indent=2, default=str))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["daily", "generate", "post", "reply-send", "skip"])
    ap.add_argument("--offline", action="store_true", help="no network or keys: canned AI answers, placeholder art, robot voice")
    ap.add_argument("--out", default="out")
    ap.add_argument("--dir")
    ap.add_argument("--file")
    ap.add_argument("--which", default="all")
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = load_config(a.config)
    out_root = Path(a.out)
    if a.cmd in ("daily", "generate"):
        daily(cfg, out_root, a.offline, skip_learning=a.cmd == "generate")
    elif a.cmd == "post":
        post(cfg, Path(a.dir) if a.dir else out_root / (out_root / "latest.txt").read_text().strip())
    elif a.cmd == "skip":
        status.set_agent("review", state="done", note="skipped")
    elif a.cmd == "reply-send":
        body = Path(a.file).read_text()
        payload = body.split("<!-- replies:")[1].split(" -->")[0]
        drafts = json.loads(base64.b64decode(payload))
        which = "all" if a.which.strip() in ("", "all") else {int(x) for x in a.which.replace(" ", "").split(",") if x.isdigit()}
        with status.agent("reply", note="sending approved replies"):
            sent, manual = agents.send_replies(drafts, which)
        print(json.dumps({"sent": sent, "manual": manual}))


if __name__ == "__main__":
    main()
