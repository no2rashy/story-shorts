# story-shorts

A team of AI agents that makes, posts and learns from animated short-story videos for YouTube Shorts and Instagram Reels. It runs on GitHub for free, uses your Claude Pro plan as the brain (with Gemini as backup), and you approve every video.

```
6am  Analytics ─► Lesson ─► Reply drafts
     Research ─► Hook bank ─► Strategy
     Script ─► Video (frames) ─► Frame check ─► Video (voice, captions, music) ─► Cover + caption
     You (/post) ─► Wait for 7pm ─► Post ─► 3 days later: Analytics ↺
```

The dashboard (`dashboard/index.html`) shows each agent working live.

## Setup checklist

Use the new Gmail for every account below.

| # | What | Where | Becomes secret |
|---|---|---|---|
| 1 | Private GitHub repo `story-shorts` with this code in it | github.com/new | – |
| 2 | Claude token: run `claude setup-token` on your Mac and copy the token. **Paste it only into GitHub, never into chat.** | Terminal | `CLAUDE_CODE_OAUTH_TOKEN` |
| 3 | Gemini key (free backup brain) | aistudio.google.com → Get API key | `GEMINI_API_KEY` |
| 4 | YouTube Data API key: create a project, enable "YouTube Data API v3", Credentials → API key | console.cloud.google.com | `YOUTUBE_API_KEY` |
| 5 | YouTube channel on the new Gmail | youtube.com → Create channel | – |
| 6 | Instagram account switched to **Professional → Creator** | Instagram app → Settings → Account type | – |
| 7 | Upload-Post: sign up, create a profile, connect YouTube and Instagram, copy the API key | upload-post.com | `UPLOAD_POST_API_KEY` + `UPLOAD_POST_USER` (the profile name) |
| 8 | Optional, ChatGPT as a third brain: on your Mac run `npm i -g @openai/codex`, then `codex login` (sign in with ChatGPT), then copy the contents of `~/.codex/auth.json`. To let the workflow save refreshed logins, also add a fine-grained PAT with **Secrets: read/write** on this repo. | Terminal | `CODEX_AUTH_JSON` (+ optional `SECRETS_PAT`) |
| 9 | Optional: Pollinations token for higher image limits | enter.pollinations.ai | `POLLINATIONS_TOKEN` |

Add secrets in the repo under **Settings → Secrets and variables → Actions → New repository secret**.

**Then:**

1. Go to Actions → **Daily agents** → **Run workflow** (mode: `full`). It takes about 10–15 minutes.
2. A **Review:** issue appears, and the GitHub app notifies you. Watch the video, then comment `/post`, `/skip` or `/redo`.
3. `/post` schedules it for the next 19:00 London time.
4. Three days later the analytics and lesson agents measure it and update `data/lessons.md`.
5. When comments come in, a **Replies:** issue shows drafts. Comment `/reply all` or `/reply 1,3`.

For your first posts, set `youtube_privacy: "private"` in `config.yaml`.

## Dashboard

- **Easiest:** Settings → Pages → deploy from `main`, folder `/ (root)`. Then open `https://<you>.github.io/story-shorts/dashboard/`.
- **Private repos:** Pages on a private repo needs GitHub Pro, which is free for students through the GitHub Student Developer Pack. Without it, either make the repo public (your keys stay secret either way) or open the dashboard locally.
- **Private-repo data:** open the dashboard's Settings and paste a fine-grained token with read-only **Contents** access to this repo. It's saved only in your browser.
- **Preview:** add `?demo=1` to the URL to see it with demo data.

## Files the agents share (`data/`)

| File | Written by | Read by |
|---|---|---|
| `status.json` | every agent (live, also pushed to the `status` branch) | dashboard |
| `outliers.json` | research | hook |
| `hooks.json` / `hooks.md` | hook, lesson (wins), post (uses) | strategy, script |
| `strategy.json` | strategy | script, dashboard |
| `content_map.json` | post, analytics | strategy, lesson, reply |
| `lessons.md` | lesson | strategy |
| `voice_guide.md` | **you** | reply |
| `replied.json` / `history.json` | reply / script | stops repeats |

## Customise (`config.yaml`)

- `channel.themes` and `recurring_character`
- `research.channels`: add 5–10 story-Shorts channels you like (`"@handle"`). This makes the research far sharper.
- `llm.claude_model`: `sonnet` (default, light on usage) or `opus`
- `posting.post_time` and `timezone`
- `styles/`: add a YAML file for a new look

## Test locally with no keys

```bash
pip install -r requirements.txt && sudo apt install ffmpeg espeak-ng
python run.py daily --offline      # canned AI answers, placeholder art, robot voice
open dashboard/index.html          # reads ../data/
```

## Limits worth knowing

- **ChatGPT:** handles the hook, lesson and reply jobs when `CODEX_AUTH_JSON` is set. Without it those jobs fall back to Claude. Keep the repo **private** if you use it, because `auth.json` is a login.
- **Claude:** about 7 calls a day on Sonnet. If the plan's limit is hit, Gemini takes over automatically, and the dashboard shows which brain did what.
- **Upload-Post free:** 10 uploads a month, 10 comment replies a day, and no TikTok.
- **GitHub Actions:** 2,000 free minutes a month on private repos. Each daily run takes about 15.
- **Replies:** YouTube replies need extra sign-in, so they're drafted for you to paste. Instagram replies post automatically after `/reply`.
- **Research:** uses YouTube's official API. Instagram doesn't allow reading other accounts' stats, and scraping gets accounts flagged.
