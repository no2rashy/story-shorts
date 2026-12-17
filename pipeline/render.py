"""Turns images + narration into a vertical video: slow camera moves, word-by-word captions, quiet music."""
import random
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf

from .config import ROOT
from .voice import SR

W, H = 1080, 1920
GAP = 0.25          # pause between scenes
TAIL = 0.9          # hold after the last line
OVERSCAN = 1.18     # extra image size so the camera has room to move
FONT = "DejaVu Sans"


# ---------- audio ----------
def _decode(path, sr=SR):
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32)


def build_audio(cfg, voices, out: Path):
    segs, timings, t = [], [], 0.0
    for i, v in enumerate(voices):
        a, _ = sf.read(v["path"], dtype="float32")
        pad = TAIL if i == len(voices) - 1 else GAP
        segs += [a, np.zeros(int(pad * SR), dtype=np.float32)]
        timings.append({"start": t, "speech": v["seconds"], "end": t + v["seconds"] + pad, "text": v["text"]})
        t += v["seconds"] + pad
    voice = np.concatenate(segs)
    mix = voice.copy()
    tracks = [p for p in (ROOT / "music").glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}]
    vol = cfg["video"].get("music_volume", 0)
    if tracks and vol > 0:
        m = _decode(random.choice(tracks))
        m = np.tile(m, int(np.ceil(len(voice) / max(len(m), 1))))[: len(voice)]
        fade = np.ones_like(m)
        n_in, n_out = int(0.5 * SR), int(1.5 * SR)
        fade[:n_in] = np.linspace(0, 1, n_in)
        fade[-n_out:] = np.linspace(1, 0, n_out)
        mix = mix + m * fade * vol
    mix /= max(1.0, float(np.abs(mix).max()) / 0.95)
    sf.write(out, mix, SR)
    return timings, len(mix) / SR


# ---------- captions ----------
def _ass_time(s):
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _clean(w):
    return re.sub(r"[{}\\]", "", w)


def build_captions(cfg, story, timings, out: Path):
    vc = cfg["video"]
    hl = vc.get("caption_highlight", "&H0000E1FF&")
    n = max(1, int(vc.get("caption_words", 3)))
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{FONT},90,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1",
        f"Style: Title,{FONT},62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,8,80,80,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # title card for the first seconds (hook)
    lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(2.8)},Title,,0,0,0,,{{\\pos({W // 2},250)\\fad(150,300)}}{_clean(story['title'])}")
    for seg in timings:
        words = seg["text"].split()
        if not words:
            continue
        # spread the scene's speech time over its words, weighted by length + punctuation pauses
        weights = [len(w) + 2 + (4 if re.search(r"[.!?]$", w) else 2 if re.search(r"[,;:]$", w) else 0) for w in words]
        total = sum(weights)
        t, starts = seg["start"], []
        for wgt in weights:
            starts.append(t)
            t += seg["speech"] * wgt / total
        starts.append(seg["start"] + seg["speech"])
        # group words: max n words / ~16 chars, never across a sentence or comma break
        groups, cur = [], []
        for idx, w in enumerate(words):
            if cur and (len(cur) >= n or sum(len(words[j]) + 1 for j in cur) + len(w) > 16):
                groups.append(cur); cur = []
            cur.append(idx)
            if re.search(r"[.!?,;:]$", w):
                groups.append(cur); cur = []
        if cur:
            groups.append(cur)
        for gi in groups:
            group = [words[j] for j in gi]
            for k, w in enumerate(group):
                i = gi[k]
                end = starts[i + 1]
                parts = []
                for j, gw in enumerate(group):
                    txt = _clean(gw.upper())
                    parts.append(f"{{\\c{hl}\\fscx112\\fscy112}}{txt}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}" if j == k else txt)
                pop = "{\\pos(%d,%d)}" % (W // 2, int(H * 0.62))
                lines.append(f"Dialogue: 0,{_ass_time(starts[i])},{_ass_time(end)},Cap,,0,0,0,,{pop}{' '.join(parts)}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------- video ----------
def _cover(img):
    h, w = img.shape[:2]
    s = max(W * OVERSCAN / w, H * OVERSCAN / h)
    return cv2.resize(img, (int(w * s + 0.5), int(h * s + 0.5)), interpolation=cv2.INTER_LANCZOS4)


def _ease(t):
    return t * t * (3 - 2 * t)


MOVES = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "zoom_in"]


def _frames(img, n, move):
    """Smooth sub-pixel Ken Burns with warpAffine (no zoompan jitter)."""
    sh, sw = img.shape[:2]
    fill = max(W / sw, H / sh)  # scale at which the image exactly covers the frame
    for f in range(n):
        t = _ease(f / max(n - 1, 1))
        z, dx, dy = 1.0, 0.0, 0.0
        if move == "zoom_in":
            z = 1.0 + 0.12 * t
        elif move == "zoom_out":
            z = 1.12 - 0.12 * t
        elif move == "pan_left":
            z, dx = 1.10, 0.5 - t
        elif move == "pan_right":
            z, dx = 1.10, t - 0.5
        elif move == "pan_up":
            z, dy = 1.10, 0.5 - t
        s = fill * z
        room_x = (sw * s - W) / 2   # how far the camera can slide before showing an edge
        room_y = (sh * s - H) / 2
        cx = sw * s / 2 + dx * 2 * room_x * 0.95
        cy = sh * s / 2 + dy * 2 * room_y * 0.95
        M = np.float32([[s, 0, W / 2 - cx], [0, s, H / 2 - cy]])
        yield cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def render(cfg, story, image_paths, voices, outdir: Path):
    fps = cfg["video"]["fps"]
    audio = outdir / "mix.wav"
    timings, total = build_audio(cfg, voices, audio)
    ass = outdir / "captions.ass"
    vf = []
    if cfg["video"].get("captions", True):
        build_captions(cfg, story, timings, ass)
        vf = ["-vf", f"ass={ass}"]
    out = outdir / "video.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
           "-i", str(audio), *vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    moves = MOVES[:]
    random.shuffle(moves)
    done = 0
    for i, (p, seg) in enumerate(zip(image_paths, timings)):
        img = _cover(cv2.imread(str(p)))
        n = round(seg["end"] * fps) - done
        for frame in _frames(img, n, moves[i % len(moves)]):
            proc.stdin.write(frame.tobytes())
        done += n
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return out, total
