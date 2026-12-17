"""Posts an approved video. Upload-Post: one API call reaches YouTube Shorts + Instagram Reels."""
import json
import os
from pathlib import Path

import requests

UPLOAD_POST = "https://api.upload-post.com/api/upload"


def caption(story):
    tags = " ".join(story.get("hashtags", [])[:8])
    return f"{story.get('description', '')}\n\n{tags}".strip()


def post_video(cfg, story, video: Path):
    pc = cfg["posting"]
    if pc["provider"] == "none":
        print("Posting disabled — download the video from the GitHub release and post it yourself.")
        return {"skipped": True}
    key, user = os.environ.get("UPLOAD_POST_API_KEY"), os.environ.get("UPLOAD_POST_USER")
    if not key or not user:
        raise RuntimeError("Set UPLOAD_POST_API_KEY and UPLOAD_POST_USER secrets")
    title = story["title"][:95]
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"[:100]
    data = [("user", user), ("title", title), ("description", caption(story)),
            ("youtube_title", title), ("privacyStatus", pc.get("youtube_privacy", "public")),
            ("media_type", "REELS"), ("instagram_title", caption(story))]
    data += [("platform[]", p) for p in pc["platforms"]]
    data += [("tags[]", t.lstrip("#")) for t in story.get("hashtags", [])[:10]]
    with open(video, "rb") as f:
        r = requests.post(UPLOAD_POST, headers={"Authorization": f"Apikey {key}"},
                          data=data, files={"video": (video.name, f, "video/mp4")}, timeout=600)
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if not r.ok:
        raise RuntimeError(f"Upload-Post error {r.status_code}: {json.dumps(body)[:500]}")
    return body
