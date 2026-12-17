"""story-shorts: python run.py generate [--offline]   |   python run.py post --dir out/<id>"""
import argparse
import json
import time
from pathlib import Path

from pipeline.config import load_config
from pipeline import story as story_mod
from pipeline.images import make_images
from pipeline.voice import make_voice
from pipeline.render import render
from pipeline.post import post_video


def generate(cfg, out_root: Path, offline: bool):
    run_id = time.strftime("%Y%m%d-%H%M%S")
    out = out_root / run_id
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    st = story_mod.write_story(cfg, offline=offline)
    (out / "story.json").write_text(json.dumps(st, indent=2))
    print(f"[story]  {st['title']}  ({len(st['scenes'])} scenes)")
    imgs = make_images(cfg, st, out / "images", offline=offline)
    print(f"[images] {len(imgs)} done")
    voices = make_voice(cfg, st, out / "voice", offline=offline)
    print(f"[voice]  {sum(v['seconds'] for v in voices):.1f}s of narration")
    video, secs = render(cfg, st, imgs, voices, out)
    print(f"[video]  {video}  {secs:.1f}s  (took {time.time() - t0:.0f}s)")
    if not offline:
        story_mod.remember(st)
    (out_root / "latest.txt").write_text(run_id)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["generate", "post"])
    ap.add_argument("--offline", action="store_true", help="no network: sample story, placeholder art, espeak voice")
    ap.add_argument("--out", default="out")
    ap.add_argument("--dir", help="run folder to post (default: latest)")
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = load_config(a.config)
    out_root = Path(a.out)
    if a.cmd == "generate":
        generate(cfg, out_root, a.offline)
    else:
        d = Path(a.dir) if a.dir else out_root / (out_root / "latest.txt").read_text().strip()
        st = json.loads((d / "story.json").read_text())
        print(json.dumps(post_video(cfg, st, d / "video.mp4"), indent=2))


if __name__ == "__main__":
    main()
