# NOTES — shared memory for every AI working on this repo

Read this first. Claude (chat or Claude Code), Gemini or ChatGPT: update the "Status" and "Log" sections when you change something. Keep it short.

## What this is
Free replica of Toon Pilot. Every day GitHub Actions writes an original short story, draws it, narrates it, renders a vertical video, and opens a GitHub issue for review. Owner comments `/post`, `/skip` or `/redo`.

## Who does what
| Job | Tool | Cost |
|---|---|---|
| Change the code | Claude (chat or Claude Code), only when asked | Claude plan |
| Write the daily story | Gemini API, free key (`pipeline/story.py`) | $0 |
| Images | Pollinations, free (`pipeline/images.py`) | $0 |
| Voice | Kokoro, open-source, commercial OK (`pipeline/voice.py`) | $0 |
| Edit and captions | OpenCV + ffmpeg (`pipeline/render.py`) | $0 |
| Scheduling | GitHub Actions cron (`.github/workflows/generate.yml`) | $0 |
| Posting | Upload-Post API (`pipeline/post.py`) | $0 for 10 uploads/mo |

No AI talks to another AI at runtime. This file is the hand-off.

## Rules
- Settings live in `config.yaml` and `styles/`. Don't hardcode.
- Keep the human review step: it protects YouTube monetisation (the "inauthentic content" rules).
- No real brands, games, characters or people in prompts.
- Test offline before pushing: `python run.py generate --offline`

## Status
- v1 built and tested offline (Dec 2026). Not yet run with real keys.

## Ideas / next
- Direct YouTube Data API upload (skips the Upload-Post quota).
- Recurring mascot character to build a series identity.
- Weekly stats pull to see which themes perform.

## Log
- 2026-12-17: v1 created in Claude chat.
