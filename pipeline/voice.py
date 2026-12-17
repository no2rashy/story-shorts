"""Narration with Kokoro (open-source TTS, Apache-2.0, commercial use OK). espeak-ng fallback for offline tests."""
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24000
_pipe = None


def _kokoro(text, voice, speed):
    global _pipe
    from kokoro import KPipeline  # imported lazily: heavy (torch)
    if _pipe is None:
        _pipe = KPipeline(lang_code=voice[0])  # 'a' = US English, 'b' = UK English
    chunks = []
    for res in _pipe(text, voice=voice, speed=speed):
        audio = getattr(res, "audio", None)
        if audio is None:
            audio = res[2]  # older kokoro versions yield (graphemes, phonemes, audio)
        if audio is not None:
            chunks.append(np.asarray(audio.cpu() if hasattr(audio, "cpu") else audio, dtype=np.float32).reshape(-1))
    if not chunks:
        raise RuntimeError("Kokoro returned no audio")
    return np.concatenate(chunks)


def _espeak(text, path: Path):
    tmp = path.with_suffix(".raw.wav")
    subprocess.run(["espeak-ng", "-s", "165", "-w", str(tmp), text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-ar", str(SR), "-ac", "1", str(path)], check=True)
    tmp.unlink()
    audio, _ = sf.read(path, dtype="float32")
    return audio


def _trim(audio, thresh=0.01):
    idx = np.where(np.abs(audio) > thresh)[0]
    if len(idx) == 0:
        return audio
    return audio[max(idx[0] - 1200, 0): idx[-1] + 2400]


def make_voice(cfg, story, outdir: Path, offline=False):
    """One wav per scene, so each scene's length (and caption timing) is exact."""
    outdir.mkdir(parents=True, exist_ok=True)
    vc = cfg["voice"]
    results = []
    for i, scene in enumerate(story["scenes"]):
        p = outdir / f"voice_{i:02d}.wav"
        text = scene["narration"].strip()
        if offline or vc["provider"] == "espeak":
            audio = _espeak(text, p)
        else:
            audio = _kokoro(text, vc["voice"], vc.get("speed", 1.0))
        audio = _trim(audio)
        sf.write(p, audio, SR)
        results.append({"path": p, "seconds": len(audio) / SR, "text": text})
    return results
