#!/usr/bin/env python3
"""Make still art (full-body dad, workout poses, muscle maps) with Runway text_to_image.

  python3 tools/social/make_art.py social/art-jobs/full-body-test.json

Job file (JSON): {"out": "social/art/workout", "max_cents": 100, "images": [
    {"name": "full-body", "engine": "seedream", "refs": ["tools/social/art/dad-2.png"], "prompt": "..."},
    {"name": "squat", "refs": ["@full-body"], "prompt": "..."}]}

Images run in order, so a later image can use an earlier one as a reference ("@name").
Images that already exist in the out folder are skipped, so a rerun only pays for new ones.
The Runway key comes from RUNWAYML_API_SECRET (a repository secret in GitHub Actions).
"""
import base64, io, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path
from PIL import Image

API = "https://api.dev.runwayml.com/v1"
# Same models and settings as the app repo's scripts/runway_art.py.
ENGINES = {
    "seedream": {"cents": 3, "clear": True, "ratio": "1024:1024",
                 "body": {"model": "seedream5.5", "outputFormat": "png"}},
    "flare": {"cents": 14, "clear": True, "ratio": "1920:1920",
              "body": {"model": "gpt_image_2_6_flare", "outputFormat": "png", "quality": "medium"}},
    "gpt2": {"cents": 5, "clear": False, "ratio": "1536:1920",
             "body": {"model": "gpt_image_2", "quality": "medium"}},
}


def die(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def api(method, path, body=None):
    key = os.environ.get("RUNWAYML_API_SECRET", "").strip() or die("Set RUNWAYML_API_SECRET.")
    request = urllib.request.Request(
        API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + key, "X-Runway-Version": "2024-11-06",
                 "Content-Type": "application/json", "User-Agent": "dadmode-art/1.0"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:600]
            # Only lookups are retried; retrying a create could pay twice.
            if method == "GET" and error.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(5 * (attempt + 1))
                continue
            die(f"Runway said {error.code}: {detail}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if method == "GET" and attempt < 4:
                time.sleep(5 * (attempt + 1))
                continue
            die(f"Could not reach Runway: {error}")


def data_uri(path):
    image = Image.open(path).convert("RGBA")
    image.thumbnail((1024, 1024))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def generate(spec, prompt, refs):
    if not spec["clear"]:
        prompt = prompt.replace("Fully transparent background", "Plain solid white background")
    body = dict(spec["body"], promptText=prompt, ratio=spec["ratio"], outputCount=1,
                background="transparent" if spec["clear"] else "opaque")
    if refs:
        body["referenceImages"] = [{"uri": data_uri(ref)} for ref in refs]
    task_id = api("POST", "/text_to_image", body)["id"]
    while True:
        time.sleep(4)
        task = api("GET", "/tasks/" + task_id)
        if task.get("status") == "SUCCEEDED":
            request = urllib.request.Request(task["output"][0], headers={"User-Agent": "dadmode-art/1.0"})
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        if task.get("status") in ("FAILED", "CANCELLED"):
            return task.get("failure") or task.get("status")


VIDEO_MODELS = {"gemini_omni_flash_1.2": {"per_second": 10, "per_frame": 1, "ratio": "1080:1920"},
                "gen4_turbo": {"per_second": 5, "per_frame": 0, "ratio": "720:1280"}}


def image_uri(path):
    image = Image.open(path).convert("RGB")
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def video_cents(img):
    m = VIDEO_MODELS[img.get("model", "gemini_omni_flash_1.2")]
    return m["per_second"] * img["seconds"] + m["per_frame"] * (2 if img.get("last") else 1)


def make_video(img):
    """Image-to-video. With "last", the model animates from the first frame to the last one."""
    model = img.get("model", "gemini_omni_flash_1.2")
    frames = [{"uri": image_uri(img["first"]), "position": "first"}]
    if img.get("last"):
        frames.append({"uri": image_uri(img["last"]), "position": "last"})
    body = {"model": model, "promptText": img["prompt"][:1000], "ratio": VIDEO_MODELS[model]["ratio"],
            "duration": img["seconds"], "promptImage": frames}
    task_id = api("POST", "/image_to_video", body)["id"]
    while True:
        time.sleep(6)
        task = api("GET", "/tasks/" + task_id)
        if task.get("status") == "SUCCEEDED":
            request = urllib.request.Request(task["output"][0], headers={"User-Agent": "dadmode-art/1.0"})
            with urllib.request.urlopen(request, timeout=180) as response:
                return response.read()
        if task.get("status") in ("FAILED", "CANCELLED"):
            return f"{task.get('failure') or task.get('status')} [{task.get('failureCode') or 'no code'}]"


def main():
    if len(sys.argv) != 2:
        die(__doc__)
    job = json.loads(Path(sys.argv[1]).read_text())
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    ext = lambda img: "mp4" if img.get("kind") == "video" else "png"
    todo = [img for img in job["images"] if not (out / f"{img['name']}.{ext(img)}").exists()]
    cents = sum(video_cents(img) if img.get("kind") == "video" else ENGINES[img.get("engine", "seedream")]["cents"]
                for img in todo)
    print(f"{len(todo)} new image(s), about ${cents / 100:.2f}.")
    if cents > job.get("max_cents", 100):
        die(f"That's over the job's max_cents ({job.get('max_cents', 100)}). Nothing was made.")
    failed = []
    for img in todo:
        if img.get("kind") == "video":
            result = make_video(img)
            if isinstance(result, bytes):
                (out / f"{img['name']}.mp4").write_bytes(result)
                print(f"  done    {img['name']}")
            else:
                print(f"  failed  {img['name']}: {result}")
                failed.append(img["name"])
            continue
        spec = ENGINES[img.get("engine", "seedream")]
        refs = [out / f"{r[1:]}.png" if r.startswith("@") else Path(r) for r in img.get("refs", [])]
        missing = [str(r) for r in refs if not r.exists()]
        if missing:
            print(f"  skipped {img['name']}: missing reference {', '.join(missing)}")
            failed.append(img["name"])
            continue
        result = generate(spec, img["prompt"], refs)
        if isinstance(result, bytes):
            (out / f"{img['name']}.png").write_bytes(result)
            print(f"  done    {img['name']}")
        else:
            print(f"  failed  {img['name']}: {result}")
            failed.append(img["name"])
    if failed:
        die(f"Failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
