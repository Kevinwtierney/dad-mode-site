#!/usr/bin/env python3
"""Post the next due item from social/queue/ to Instagram, then move it to social/posted/.

Runs in GitHub Actions on a schedule (.github/workflows/instagram-post.yml). Each queue item is a
folder with post.json and its media:

  {"type": "carousel" | "image" | "reel",
   "media": ["1.jpg", "2.jpg"],        # JPEG images, or one .mp4 for a reel
   "caption": "...",
   "publish_at": "2026-12-21T17:00:00Z",
   "trial": false}                     # reels only: show to non-followers first

Instagram fetches the media itself, so it must be public: the folder is served by GitHub Pages
at SITE_URL/social/queue/<folder>/. Only merged (main branch) items are live there.

Safety: posts at most one item per run, never within MIN_GAP_HOURS of the last post, skips
items marked "mock", and does nothing unless the repository variable INSTAGRAM_AUTOPOST is "on".

Environment: IG_TOKEN (Instagram user access token with instagram_business_content_publish),
SITE_URL, optional DRY_RUN=1, MIN_GAP_HOURS (default 20).
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUEUE = ROOT / "social" / "queue"
POSTED = ROOT / "social" / "posted"
GRAPH = "https://graph.instagram.com/v25.0"
DRY = os.environ.get("DRY_RUN") == "1"


def die(message):
    sys.exit(message)


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse_time(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def graph(method, path, **params):
    token = os.environ.get("IG_TOKEN", "").strip()
    if not token:
        die("IG_TOKEN is not set.")
    params["access_token"] = token
    data = urllib.parse.urlencode(params).encode()
    url = GRAPH + path
    if method == "GET":
        url, data = url + "?" + data.decode(), None
    request = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:800].replace(token, "***")
        die(f"Instagram said {error.code} on {path}: {detail}")


def public_url(folder, name):
    base = os.environ.get("SITE_URL", "").rstrip("/")
    if not base:
        die("SITE_URL is not set.")
    return f"{base}/social/queue/{urllib.parse.quote(folder.name)}/{urllib.parse.quote(name)}"


def check_live(url):
    """GitHub Pages can lag a minute or two behind a merge."""
    for _ in range(10):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
                if r.status == 200:
                    return
        except urllib.error.URLError:
            pass
        time.sleep(30)
    die(f"{url} isn't live on GitHub Pages yet. It will be tried again on the next run.")


def wait_ready(container_id):
    for _ in range(30):  # up to 10 minutes for video processing
        status = graph("GET", f"/{container_id}", fields="status_code,status").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            die(f"Instagram couldn't process the media ({status}).")
        time.sleep(20)
    die("Instagram is still processing the video after 10 minutes.")


def last_post_time():
    times = []
    for f in POSTED.glob("*/posted.json"):
        try:
            times.append(parse_time(json.loads(f.read_text())["posted_at"]))
        except (KeyError, ValueError):
            pass
    return max(times) if times else None


def due_items():
    items = []
    for f in sorted(QUEUE.glob("*/post.json")):
        post = json.loads(f.read_text())
        if post.get("mock"):
            print(f"skip {f.parent.name}: made with mock clips")
            continue
        if not post.get("publish_at"):
            print(f"skip {f.parent.name}: no publish_at")
            continue
        when = parse_time(post["publish_at"])
        if when <= now():
            items.append((when, f.parent, post))
    return sorted(items, key=lambda x: x[0])


def publish(folder, post):
    me = graph("GET", "/me", fields="user_id,username")
    ig = me["user_id"]
    kind, media, caption = post["type"], post["media"], post.get("caption", "")
    urls = [public_url(folder, m) for m in media]
    for url in urls:
        check_live(url)
    print(f"posting {folder.name} ({kind}) as @{me.get('username')}")
    if DRY:
        print("DRY_RUN: stopping before Instagram is changed.")
        return None
    if kind == "image":
        container = graph("POST", f"/{ig}/media", image_url=urls[0], caption=caption,
                          **({"alt_text": post["alt_text"]} if post.get("alt_text") else {}))["id"]
    elif kind == "carousel":
        if not 2 <= len(urls) <= 10:
            die("A carousel needs 2 to 10 items.")
        children = []
        for url in urls:
            field = {"video_url": url, "media_type": "VIDEO"} if url.endswith(".mp4") else {"image_url": url}
            children.append(graph("POST", f"/{ig}/media", is_carousel_item="true", **field)["id"])
        for child in children:
            wait_ready(child)
        container = graph("POST", f"/{ig}/media", media_type="CAROUSEL",
                          children=",".join(children), caption=caption)["id"]
    elif kind == "reel":
        extra = {}
        if post.get("cover"):
            extra["cover_url"] = public_url(folder, post["cover"])
        if post.get("trial"):
            extra["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE"})
        container = graph("POST", f"/{ig}/media", media_type="REELS", video_url=urls[0],
                          caption=caption, **extra)["id"]
    else:
        die(f"Unknown post type {kind}.")
    wait_ready(container)
    media_id = graph("POST", f"/{ig}/media_publish", creation_id=container)["id"]
    link = graph("GET", f"/{media_id}", fields="permalink").get("permalink")
    print(f"posted: {link}")
    return {"media_id": media_id, "permalink": link}


def main():
    if os.environ.get("INSTAGRAM_AUTOPOST", "").lower() != "on" and not DRY:
        print("Auto-posting is off (set the repository variable INSTAGRAM_AUTOPOST to on).")
        return
    items = due_items()
    if not items:
        print("Nothing due.")
        return
    gap = float(os.environ.get("MIN_GAP_HOURS", "20"))
    last = last_post_time()
    if last and now() - last < dt.timedelta(hours=gap):
        print(f"Last post was at {last:%Y-%m-%d %H:%M} UTC; waiting {gap:g} hours between posts.")
        return
    _, folder, post = items[0]
    result = publish(folder, post)
    if result is None:
        return
    POSTED.mkdir(parents=True, exist_ok=True)
    target = POSTED / folder.name
    shutil.move(str(folder), str(target))
    (target / "posted.json").write_text(json.dumps(
        dict(result, posted_at=now().isoformat(timespec="seconds")), indent=2) + "\n")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"posted={folder.name}\n")


if __name__ == "__main__":
    main()
