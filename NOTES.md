# NOTES — shared memory for every AI working on this repo

Read this first. Claude (chat or Claude Code), Gemini or ChatGPT: update "Status" and "Log" when you change something. Keep it short.

## What this is
A replica of the "Instagram content agent" workflow: research → hook bank → strategy → script → video → frame check → cover → human approval → 7pm post → 3-day analytics → lesson → back into strategy. Plus reply drafts. Built to learn how it works and to use Yassin's Claude Pro plan, not to make money.

## Architecture
- `run.py`: the orchestrator (`daily`, `generate`, `post`, `reply-send`, `skip`)
- `pipeline/llm.py`: the brain. Per-agent `llm.routes` in config: ChatGPT (Codex CLI on the ChatGPT plan) does hooks, lessons and replies; Claude does strategy, script, frame check and cover; Gemini is the backup. `claude -p` on the Pro plan (CLAUDE_CODE_OAUTH_TOKEN), falling back to the Gemini free key, or `--offline` canned answers
- `pipeline/agents.py`: research, hooks, strategy, frame_check, cover, analytics, lesson, draft_replies, send_replies
- `pipeline/story.py`: script agent · `images.py`: Pollinations · `voice.py`: Kokoro · `render.py`: OpenCV + ffmpeg
- `pipeline/uploadpost.py`: posting, scheduling, status, stats, Instagram comments · `youtube.py`: Data API (read-only)
- `pipeline/status.py`: agent states for the dashboard, pushed live to the `status` branch
- `data/`: shared memory between agents (see README table)
- `dashboard/index.html`: static page reading `data/` through the GitHub API
- `.github/workflows/daily.yml` runs at 6am; `review.yml` handles `/post`, `/skip`, `/redo`, `/reply`

## Rules
- Settings live in `config.yaml` and `styles/`. Don't hardcode.
- Keep the human approval step (protects YouTube monetisation under the "inauthentic content" rules).
- No real brands, games, characters or people in prompts.
- Agents talk through `data/` files, never live chat. That keeps usage low.
- Test before pushing: `python run.py daily --offline`

## Status
- v2 built Dec 2026: full agent loop + dashboard, tested offline with mocked APIs. Not yet run with real keys.
- Not yet verified with real keys: Kokoro on CI, Pollinations output, the exact shapes of Upload-Post status and analytics responses (the parsing is defensive).

## Ideas / next
- Direct YouTube Data API OAuth so YouTube replies and uploads skip Upload-Post limits.
- Weekly "channel report" issue written by the lesson agent.
- Recurring mascot for series identity.

## Log
- 2026-12-17: added ChatGPT (Codex CLI) as a third brain with per-agent routing.
- 2026-12-17: v1 (pipeline) and v2 (agents, scheduling, analytics, lessons, replies, dashboard) built in Claude chat.
