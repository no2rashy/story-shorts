# story-shorts

Daily AI short-story videos for YouTube Shorts and Instagram Reels. Runs on GitHub, costs $0, and you approve every video before it goes out.

**Flow:** Gemini writes the story → Pollinations draws 7 scenes → Kokoro narrates → OpenCV + ffmpeg add camera moves, captions and music → a GitHub issue asks you to review it → you comment `/post` → Upload-Post publishes it.

## Setup (~15 min)

1. **Push this folder to a private GitHub repo.**
2. **Gemini key:** go to aistudio.google.com → Get API key.
3. **Upload-Post:** sign up at upload-post.com, create a profile, connect YouTube and Instagram (it must be an Instagram professional account), then copy your API key.
4. **Repo secrets:** Settings → Secrets and variables → Actions → New secret:
   - `GEMINI_API_KEY`
   - `UPLOAD_POST_API_KEY`
   - `UPLOAD_POST_USER` (your Upload-Post profile name)
   - `POLLINATIONS_TOKEN` (optional, for higher image limits)
5. **Test:** Actions → Generate video → Run workflow. About 8–12 minutes later a "Review:" issue shows up. The GitHub mobile app notifies you.
6. **Review:** open the link to watch, then comment `/post`, `/skip` or `/redo`.

Set `youtube_privacy: "private"` in `config.yaml` for your first few posts.

## Customise

All settings are in `config.yaml`:

- **Themes:** what the stories are about.
- **`recurring_character`:** keep one mascot across every video.
- **`style`:** `2d_cartoon`, `animated_film` or `blocky_toy`. Add your own in `styles/`.
- **Voice:** `af_heart`, `am_michael`, `bf_emma`, `bm_george`, and others.
- **Schedule:** the cron line in `.github/workflows/generate.yml`.
- **Music:** drop royalty-free tracks (for example from the YouTube Audio Library) into `music/`.

## Run locally

```bash
pip install -r requirements.txt
pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install kokoro   # real voice
sudo apt install ffmpeg espeak-ng   # or: brew install ffmpeg espeak-ng
python run.py generate --offline    # no keys needed: sample story, placeholder art, robot voice
GEMINI_API_KEY=... python run.py generate
```

## Limits

- **Upload-Post free:** 10 uploads a month and no TikTok. That covers posting every 3–6 days. Daily posting needs a paid plan, or swap in the direct YouTube API (see NOTES.md).
- **GitHub Actions:** private repos get 2,000 free minutes a month. One video takes about 10, so daily posting fits.
- **Pollinations** is a free community service, so it can be slow or briefly down. The job retries, and you can just run it again.
- **Disclosure:** YouTube asks you to label realistic AI content. Cartoons usually don't need it, but check when you upload.
