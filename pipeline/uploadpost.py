"""Upload-Post API: scheduled posting, post status, per-post stats, Instagram comments + replies."""
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

BASE = "https://api.upload-post.com/api"


def _auth():
    key, user = os.environ.get("UPLOAD_POST_API_KEY"), os.environ.get("UPLOAD_POST_USER")
    if not key or not user:
        raise RuntimeError("Set UPLOAD_POST_API_KEY and UPLOAD_POST_USER")
    return {"Authorization": f"Apikey {key}"}, user


def _json(r):
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if not r.ok:
        raise RuntimeError(f"Upload-Post {r.status_code}: {str(body)[:500]}")
    return body


def next_slot(post_time="19:00", tz="Europe/London", min_lead_minutes=20, now=None):
    """Next HH:MM in the audience's timezone that's at least a few minutes away."""
    zone = ZoneInfo(tz)
    now = now or datetime.now(zone)
    hh, mm = (int(x) for x in post_time.split(":"))
    slot = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if slot < now + timedelta(minutes=min_lead_minutes):
        slot += timedelta(days=1)
    return slot


def post(cfg, story, video: Path, cover: Path | None, run_id: str):
    headers, user = _auth()
    pc = cfg["posting"]
    title = story["title"][:90]
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"
    caption = f"{story.get('description', '')}\n\n{' '.join(story.get('hashtags', [])[:8])}".strip()
    slot = next_slot(pc.get("post_time", "19:00"), pc.get("timezone", "Europe/London"))
    data = [("user", user), ("title", title), ("youtube_title", title), ("description", caption),
            ("instagram_title", caption), ("media_type", "REELS"),
            ("privacyStatus", pc.get("youtube_privacy", "public")), ("external_id", run_id)]
    if pc.get("schedule", True):
        data += [("scheduled_date", slot.strftime("%Y-%m-%dT%H:%M:%S")), ("timezone", pc.get("timezone", "Europe/London"))]
    data += [("platform[]", p) for p in pc["platforms"]]
    data += [("tags[]", t.lstrip("#")) for t in story.get("hashtags", [])[:10]]
    files = {"video": (video.name, open(video, "rb"), "video/mp4")}
    if cover and cover.exists() and "youtube" in pc["platforms"]:
        files["thumbnail"] = (cover.name, open(cover, "rb"), "image/jpeg")
    try:
        r = requests.post(f"{BASE}/upload", headers=headers, data=data, files=files, timeout=900)
    finally:
        for f in files.values():
            f[1].close()
    body = _json(r)
    return {"response": body, "job_id": body.get("job_id"), "request_id": body.get("request_id"),
            "scheduled_for": slot.isoformat() if pc.get("schedule", True) else None}


def status(job_id=None, request_id=None):
    headers, _ = _auth()
    params = {"job_id": job_id} if job_id else {"request_id": request_id}
    return _json(requests.get(f"{BASE}/uploadposts/status", headers=headers, params=params, timeout=60))


def platform_ids(status_body):
    """{platform: {"id": ..., "url": ...}} from a status response (handles retries too)."""
    out = {}
    results = list(status_body.get("results") or [])
    for retry in status_body.get("retries") or []:
        results += retry.get("results") or []
    for res in results:
        if res.get("success") and (res.get("platform_post_id") or res.get("post_url")):
            out[res["platform"]] = {"id": res.get("platform_post_id"), "url": res.get("post_url")}
    return out


def post_metrics(platform, platform_post_id):
    headers, user = _auth()
    body = _json(requests.get(f"{BASE}/uploadposts/post-analytics", headers=headers, timeout=60,
                              params={"platform": platform, "platform_post_id": platform_post_id, "user": user}))
    plat = (body.get("platforms") or {}).get(platform) or body
    return plat.get("post_metrics") or {}


def ig_comments(post_id=None, post_url=None, limit=50):
    headers, user = _auth()
    params = {"platform": "instagram", "user": user, "limit": limit}
    params.update({"post_id": post_id} if post_id else {"post_url": post_url})
    body = _json(requests.get(f"{BASE}/uploadposts/comments", headers=headers, params=params, timeout=60))
    return [{"id": c["id"], "text": c.get("text", ""), "user": (c.get("user") or {}).get("username", "")}
            for c in body.get("comments", [])]


def ig_public_reply(comment_id, message):
    headers, user = _auth()
    return _json(requests.post(f"{BASE}/uploadposts/comments/public-reply", headers=headers, timeout=60,
                               json={"platform": "instagram", "user": user, "comment_id": comment_id, "message": message}))
