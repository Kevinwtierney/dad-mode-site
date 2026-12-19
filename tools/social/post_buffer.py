#!/usr/bin/env python3
"""Schedule queued posts on Instagram through Buffer (no Facebook account needed).

Runs in GitHub Actions (.github/workflows/schedule-posts.yml) after each merge to main and every
few hours. For every folder in social/queue/ that has a publish_at and isn't scheduled yet:

  1. Buffer fetches each image or video from the website (GitHub Pages serves social/queue/).
  2. A post is created on the connected Instagram channel, due at publish_at (UTC).
  3. buffer.json is written into the folder with Buffer's post id, so it's never scheduled twice.

Buffer then publishes it at that time. Items marked "mock" are skipped. Nothing happens unless the
repository variable INSTAGRAM_AUTOPOST is "on".

  python3 tools/social/post_buffer.py --check     # sign in, list channels and Instagram post types

Environment: BUFFER_API_KEY (publish.buffer.com/settings/api), SITE_URL, optional BUFFER_CHANNEL_ID
(when more than one Instagram channel is connected), DRY_RUN=1.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUEUE = ROOT / "social" / "queue"
GRAPHQL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads/url"
DRY = os.environ.get("DRY_RUN") == "1"
# Buffer's free plan holds 10 scheduled posts per channel, so only hand over the next two weeks.
AHEAD_DAYS = 14


def die(message):
    sys.exit(message)


def key():
    k = os.environ.get("BUFFER_API_KEY", "").strip()
    if not k:
        die("BUFFER_API_KEY is not set.")
    return k


def http_json(url, payload, extra_headers=None, timeout=150):
    headers = {"Authorization": "Bearer " + key(), "Content-Type": "application/json",
               "User-Agent": "dadmode-social/1.0", **(extra_headers or {})}
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        die(f"Buffer said {error.code} at {url}: {error.read().decode(errors='replace')[:800]}")


def gql(query, variables=None):
    _, body = http_json(GRAPHQL, {"query": query, "variables": variables or {}})
    if body.get("errors"):
        die("Buffer GraphQL error: " + json.dumps(body["errors"])[:1200])
    return body["data"]


# ---------- schema lookups, so field spellings come from Buffer itself ----------

TYPE_QUERY = """query($n: String!) { __type(name: $n) { name kind
  inputFields { name type { name kind ofType { name kind ofType { name kind } } } }
  enumValues { name } } }"""


def named(t):
    while t and not t.get("name"):
        t = t.get("ofType")
    return t["name"] if t else None


def describe(name):
    return gql(TYPE_QUERY, {"n": name})["__type"]


def instagram_types():
    """Finds CreatePostInput.metadata.instagram.<type field> and its enum values."""
    post_input = describe("CreatePostInput")
    meta = next((f for f in post_input["inputFields"] if f["name"] == "metadata"), None)
    if not meta:
        die("Buffer's CreatePostInput has no metadata field; check the API changelog.")
    meta_t = describe(named(meta["type"]))
    insta = next((f for f in meta_t["inputFields"] if f["name"] == "instagram"), None)
    if not insta:
        die("Buffer's post metadata has no instagram field.")
    insta_t = describe(named(insta["type"]))
    fields = {f["name"]: named(f["type"]) for f in insta_t["inputFields"]}
    type_field = "type" if "type" in fields else None
    values = [v["name"] for v in describe(fields[type_field])["enumValues"]] if type_field else []
    return fields, values


def organization_id():
    try:
        data = gql("query { account { organizations { id name } } }")
        orgs = data["account"]["organizations"]
    except SystemExit:
        die("Couldn't read the Buffer organization. Set BUFFER_ORG_ID to the id in your Buffer URL.")
    if not orgs:
        die("This Buffer account has no organization.")
    return orgs[0]["id"]


def instagram_channel(org):
    if os.environ.get("BUFFER_CHANNEL_ID"):
        return os.environ["BUFFER_CHANNEL_ID"]
    channels = gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service isQueuePaused } }",
                   {"o": org})["channels"]
    insta = [c for c in channels if str(c["service"]).lower() == "instagram"]
    if not insta:
        die("No Instagram channel in Buffer. Connect @dadmode.app under Channels first.")
    if len(insta) > 1:
        die("More than one Instagram channel; set BUFFER_CHANNEL_ID to one of: "
            + ", ".join(f"{c['name']}={c['id']}" for c in insta))
    return insta[0]["id"]


# ---------- posting ----------

def public_url(folder, name):
    base = os.environ.get("SITE_URL", "").rstrip("/")
    if not base:
        die("SITE_URL is not set.")
    return f"{base}/social/queue/{urllib.parse.quote(folder.name)}/{urllib.parse.quote(name)}"


def live(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            return r.status == 200
    except urllib.error.URLError:
        return False


def upload(url, org, name):
    status, body = http_json(UPLOAD_URL, {"url": url, "metadata": {"name": name, "organizationId": org}},
                             {"Prefer": "wait=120"}, timeout=180)
    asset = body.get("asset", body)
    if asset.get("status") == "processing" or status == 202:
        die(f"Buffer is still processing {name}. The next run will try again.")
    if not asset.get("id"):
        die(f"Unexpected upload answer for {name}: {json.dumps(body)[:400]}")
    return asset["id"]


INSTAGRAM_FIELDS = {}


def instagram_metadata(kind, post):
    meta = {"type": kind, "shouldShareToFeed": True}
    # Reels are made with Runway, so they carry Instagram's AI label.
    if kind == "reel" and "isAiGenerated" in INSTAGRAM_FIELDS:
        meta["isAiGenerated"] = True
    # "trial_strategy" in post.json: a value of Buffer's InstagramTrialReelGraduationStrategy enum.
    if kind == "reel" and post.get("trial_strategy") and "trialReelGraduationStrategy" in INSTAGRAM_FIELDS:
        meta["trialReelGraduationStrategy"] = post["trial_strategy"]
    return meta


CREATE = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  ... on PostActionSuccess { post { id dueAt } }
  ... on MutationError { message } } }"""


def schedule(folder, post, org, channel, kinds):
    names = post["media"]
    urls = [public_url(folder, n) for n in names]
    deadline = time.time() + 6 * 60  # GitHub Pages can lag a few minutes behind a merge
    while not all(live(u) for u in urls):
        if time.time() > deadline:
            print(f"wait {folder.name}: not live on the website yet; the next run will try again")
            return None
        time.sleep(30)
    due = max(parse(post["publish_at"]), now() + dt.timedelta(minutes=20))
    # Buffer takes several images as an Instagram "post" (it refuses the "carousel" type).
    kind = "reel" if post["type"] == "reel" else "post"
    if kind not in kinds:
        die(f"Buffer's Instagram post types are {kinds}; expected '{kind}'.")
    print(f"schedule {folder.name}: {post['type']} with {len(urls)} file(s), due {due:%Y-%m-%d %H:%M} UTC")
    if DRY:
        return None
    assets = []
    for name, url in zip(names, urls):
        asset_id = upload(url, org, f"{folder.name}-{name}")
        assets.append({"video": {"id": asset_id}} if name.endswith(".mp4") else {"image": {"id": asset_id}})
    result = gql(CREATE, {"input": {
        "text": post.get("caption", ""), "channelId": channel, "schedulingType": "automatic",
        "mode": "customScheduled", "dueAt": due.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "assets": assets,
        "metadata": {"instagram": instagram_metadata(kind, post)}}})["createPost"]
    if result.get("message"):
        die(f"Buffer refused {folder.name}: {result['message']}")
    return result["post"]


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true", help="show the account, channel and post types, change nothing")
    args = p.parse_args()

    org = os.environ.get("BUFFER_ORG_ID") or organization_id()
    channel = instagram_channel(org)
    fields, kinds = instagram_types()
    global INSTAGRAM_FIELDS
    INSTAGRAM_FIELDS = fields
    if args.check:
        print(f"organization {org}\ninstagram channel {channel}\ninstagram fields {fields}\npost types {kinds}")
        return
    if os.environ.get("INSTAGRAM_AUTOPOST", "").lower() != "on" and not DRY:
        print("Auto-posting is off (set the repository variable INSTAGRAM_AUTOPOST to on).")
        return
    changed = []
    for f in sorted(QUEUE.glob("*/post.json")):
        folder, post = f.parent, json.loads(f.read_text())
        if (folder / "buffer.json").exists():
            continue
        if post.get("mock") or not post.get("publish_at"):
            print(f"skip {folder.name}: " + ("mock clips" if post.get("mock") else "no publish_at"))
            continue
        if parse(post["publish_at"]) > now() + dt.timedelta(days=AHEAD_DAYS):
            print(f"later {folder.name}: due more than {AHEAD_DAYS} days out")
            continue
        result = schedule(folder, post, org, channel, kinds)
        if result:
            (folder / "buffer.json").write_text(json.dumps(
                {"buffer_post_id": result["id"], "due_at": result.get("dueAt"),
                 "scheduled_at": now().isoformat(timespec="seconds")}, indent=2) + "\n")
            changed.append(folder.name)
            time.sleep(2)
    out = os.environ.get("GITHUB_OUTPUT")
    if out and changed:
        with open(out, "a") as fh:
            fh.write("scheduled=" + " ".join(changed) + "\n")
    print(f"scheduled {len(changed)} post(s)")


if __name__ == "__main__":
    main()
