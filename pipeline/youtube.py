"""YouTube Data API v3 with a free API key (10,000 units/day). Read-only: research, stats, comments."""
import os
import re
from datetime import datetime, timedelta, timezone

import requests

API = "https://www.googleapis.com/youtube/v3/"


def _get(endpoint, **params):
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY is not set")
    r = requests.get(API + endpoint, params={**params, "key": key}, timeout=60)
    r.raise_for_status()
    return r.json()


def seconds(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def videos(ids):
    out = []
    for i in range(0, len(ids), 50):
        data = _get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        for v in data.get("items", []):
            st = v.get("statistics", {})
            out.append({
                "id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                "description": v["snippet"].get("description", "")[:300],
                "published": v["snippet"]["publishedAt"], "seconds": seconds(v["contentDetails"].get("duration")),
                "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                "comments": int(st.get("commentCount", 0)),
            })
    return out


def channel_recent(handle, n=30):
    handle = handle if handle.startswith("@") else "@" + handle
    ch = _get("channels", part="contentDetails", forHandle=handle).get("items", [])
    if not ch:
        return []
    uploads = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = _get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=min(n, 50)).get("items", [])
    return videos([i["contentDetails"]["videoId"] for i in items])


def search_shorts(query, days=7, n=25):
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = _get("search", part="id", q=query, type="video", videoDuration="short",
                 order="viewCount", publishedAfter=after, maxResults=n).get("items", [])
    return videos([i["id"]["videoId"] for i in items])


def comments(video_id, n=40):
    data = _get("commentThreads", part="snippet", videoId=video_id, order="time", maxResults=n, textFormat="plainText")
    out = []
    for t in data.get("items", []):
        top = t["snippet"]["topLevelComment"]
        s = top["snippet"]
        out.append({"id": top["id"], "text": s.get("textDisplay", ""), "user": s.get("authorDisplayName", ""),
                    "replies": t["snippet"].get("totalReplyCount", 0)})
    return out
