#!/usr/bin/env python3
"""Make a vertical Dad Mode Reel from a script file, with Runway clips of the app's cartoon art.

  python3 tools/social/make_reel.py social/reels/dad-mode-activated.json --mock
  python3 tools/social/make_reel.py social/reels/dad-mode-activated.json --yes

--mock makes free stand-in clips (a slow zoom on each start frame) so you can check the
text and timing before paying. Without it, each shot is one Runway image-to-video task.

What it does:
  1. Draws a 1080x1920 start frame per shot: dark background, lime glow, the art (a rank dad,
     a badge or the app icon). No text goes into the start frame, because video models smear it.
  2. Sends each start frame to Runway with the shot's prompt and waits for the clip.
  3. Puts the shot's headline over each clip, adds the end card, and joins everything with ffmpeg.
  4. Writes social/queue/<date>-<id>/ with reel.mp4, cover.jpg and post.json for the auto-poster.

Needs Python 3.9+, Pillow (pip install pillow) and ffmpeg. The Runway key comes from the
RUNWAYML_API_SECRET environment variable (a repository secret in GitHub Actions).

Script file format (JSON):
  {
    "id": "dad-mode-activated",
    "caption": "The only quiet hour in the house. ...",
    "shots": [
      {"art": "dad-1", "prompt": "the cartoon dad yawns ...", "seconds": 5,
       "text": "5:45 AM. *Kids asleep.*", "sub": "optional smaller line"},
      {"art": "dad-1", "says": "Kids are asleep. Dad Mode: on.", "prompt": "...", "seconds": 6, "text": "..."},
      {"art": "dad-1", "last_art": "dad-5", "prompt": "...", "seconds": 8, "text": "..."}
    ],
    "end": {"title": "Dad *Mode*", "line": "Free beta on TestFlight. Link in bio."}
  }
  art: dad-1 to dad-5, badge:<badge id>, or icon. Words between *stars* are drawn in lime.
  last_art: makes a morph from art to last_art (uses a first-and-last-frame model).
  says: a line the dad speaks on camera, lip-synced, with sound (uses veo3.1_fast; 4, 6 or 8 s).
  model: optional, gen4_turbo by default (cheapest); gen4.5 for higher quality.
"""
import argparse
import base64
import datetime as dt
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:
    sys.exit("Pillow is missing. Install it with: pip3 install pillow")

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ART = HERE / "art"
FONTS = HERE / "fonts"
CACHE = ROOT / ".reel-cache"
API = "https://api.dev.runwayml.com/v1"

W, H, FPS = 1080, 1920, 30
BG = (10, 11, 8)
LIME = (184, 242, 58)
TEXT = (242, 243, 236)
MUTED = (211, 214, 200)

# Credits per second (1 credit = 1 cent), from Runway's pricing page, Dec 2026.
MODELS = {
    "gen4_turbo": {"per_second": 5, "ratio": "720:1280", "keyframes": False},
    "gen4.5": {"per_second": 12, "ratio": "720:1280", "keyframes": False},
    "gemini_omni_flash_1.2": {"per_second": 10, "ratio": "1080:1920", "keyframes": True, "per_frame": 1},
    # Makes sound with the picture, including lip-synced speech. Durations 4, 6 or 8 only.
    "veo3.1_fast": {"per_second": 15, "ratio": "720:1280", "keyframes": False, "audio": True, "durations": (4, 6, 8)},
    "veo3.1": {"per_second": 40, "ratio": "720:1280", "keyframes": False, "audio": True, "durations": (4, 6, 8)},
}
DEFAULT_MODEL = "gen4_turbo"
MORPH_MODEL = "gemini_omni_flash_1.2"
TALK_MODEL = "veo3.1_fast"
# One fixed voice description, so the dad sounds as alike as possible from Reel to Reel.
VOICE = ("a warm, friendly, slightly tired but upbeat American dad in his late thirties, medium-low voice, "
         "dry humor, clear and unhurried")
STYLE = (" Keep the exact cartoon art style, face, colors and dark background of the start image."
         " Smooth, simple motion. No text, no words, no logos appear.")


def die(message):
    sys.exit("\n" + message)


# ---------- drawing ----------

def font(kind, size):
    name = {"head": "BarlowCondensed-BlackItalic.ttf", "bold": "BarlowCondensed-Bold.ttf",
            "semi": "BarlowCondensed-ExtraBoldItalic.ttf"}[kind]
    return ImageFont.truetype(str(FONTS / name), size)


def glow_background(cx=W // 2, cy=int(H * 0.66), radius=760, strength=0.20):
    small = Image.new("RGB", (W // 4, H // 4), BG)
    layer = Image.new("L", small.size, 0)
    d = ImageDraw.Draw(layer)
    r = radius // 4
    d.ellipse((cx // 4 - r, cy // 4 - r, cx // 4 + r, cy // 4 + r), fill=int(255 * strength))
    layer = layer.filter(ImageFilter.GaussianBlur(r // 2))
    small.paste(Image.new("RGB", small.size, LIME), mask=layer)
    return small.resize((W, H), Image.BILINEAR)


def art_image(name):
    if name == "icon":
        path = ART / "icon-power.png"
    elif name.startswith("badge:"):
        path = ART / "badges" / f"{name.split(':', 1)[1]}.png"
    elif re.fullmatch(r"dad-[a-z0-9-]+", name):
        path = ART / f"{name}.png"
    else:
        die(f"Unknown art '{name}'. Use dad-1 to dad-5, dad-sweater, badge:<id> or icon.")
    if not path.exists():
        die(f"Missing art file {path}.")
    return Image.open(path).convert("RGBA")


def start_frame(name):
    """The first frame Runway animates. Art sits in the lower two thirds; the top stays clear for text."""
    frame = glow_background().convert("RGBA")
    art = art_image(name)
    if name.startswith("dad-"):
        size = 1080
        art = art.resize((size, size), Image.LANCZOS)
        # Avatar-style art (dad-sweater) is cropped at the bottom and sides, so it sits on the frame's edge.
        bottom = 0 if art.getchannel("A").getbbox()[3] >= size - 2 else 120
        frame.alpha_composite(art, ((W - size) // 2, H - size - bottom))
    elif name == "icon":
        size = 620
        art = art.resize((size, size), Image.LANCZOS)
        frame.alpha_composite(art, ((W - size) // 2, 860))
    else:
        size = 760
        art = art.resize((size, size), Image.LANCZOS)
        shadow = Image.new("RGBA", art.size, (0, 0, 0, 0))
        shadow.putalpha(art.getchannel("A").point(lambda a: a * 0.6))
        shadow = shadow.filter(ImageFilter.GaussianBlur(24))
        frame.alpha_composite(shadow, ((W - size) // 2, 800 + 30))
        frame.alpha_composite(art, ((W - size) // 2, 800))
    return frame.convert("RGB")


def spans(text):
    """'Dad *Mode*' -> [('Dad ', False), ('Mode', True)]"""
    parts, lime = [], False
    for piece in re.split(r"(\*)", text):
        if piece == "*":
            lime = not lime
        elif piece:
            parts.append((piece, lime))
    return parts


def wrap_words(text, f, max_width):
    """Wrap keeping lime spans; returns lines of [(word, lime)]."""
    words = []
    for piece, lime in spans(text):
        for w in piece.split():
            words.append((w, lime))
    lines, line = [], []
    for word in words:
        trial = " ".join(w for w, _ in line + [word])
        if line and f.getlength(trial) > max_width:
            lines.append(line)
            line = [word]
        else:
            line.append(word)
    if line:
        lines.append(line)
    return lines


def draw_lines(draw, lines, f, y, line_height, align="center", color=TEXT, shadow=True):
    for line in lines:
        widths = [f.getlength(w) for w, _ in line]
        space = f.getlength(" ")
        total = sum(widths) + space * (len(line) - 1)
        x = (W - total) / 2 if align == "center" else 90
        for (word, lime), width in zip(line, widths):
            if shadow:
                draw.text((x + 4, y + 6), word, font=f, fill=(0, 0, 0, 170))
            draw.text((x, y), word, font=f, fill=(*(LIME if lime else color), 255))
            x += width + space
        y += line_height
    return y


def text_overlay(text, sub=None):
    """Full-frame transparent PNG: dark fade at the top, then the headline and an optional sub line.
    Text stays between y=250 and y=900, clear of Instagram's top bar and caption area."""
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fade = Image.new("L", (1, H), 0)
    for y in range(H):
        fade.putpixel((0, y), int(200 * max(0.0, 1 - y / 1050)))
    over.paste(Image.new("RGBA", (W, H), (*BG, 255)), mask=fade.resize((W, H)))
    draw = ImageDraw.Draw(over)
    size = 150
    while size > 80:
        f = font("head", size)
        lines = wrap_words(text.upper(), f, 930)
        if len(lines) <= 3:
            break
        size -= 8
    y = draw_lines(draw, lines, f, 260, int(size * 0.92))
    if sub:
        sf = font("bold", 62)
        draw_lines(draw, wrap_words(sub, sf, 900), sf, y + 30, 70, color=MUTED, shadow=True)
    return over


def end_card(title, line):
    frame = glow_background(cy=int(H * 0.40), radius=820, strength=0.22).convert("RGBA")
    icon = art_image("icon").resize((380, 380), Image.LANCZOS)
    mask = Image.new("L", icon.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 379, 379), radius=86, fill=255)
    icon.putalpha(mask)
    frame.alpha_composite(icon, ((W - 380) // 2, 520))
    draw = ImageDraw.Draw(frame)
    f = font("head", 190)
    y = draw_lines(draw, wrap_words(title.upper(), f, 960), f, 960, 175)
    lf = font("semi", 72)
    y += 40
    for sentence in re.split(r"(?<=\.)\s+", line.upper()):
        y = draw_lines(draw, wrap_words(sentence, lf, 960), lf, y, 82, color=TEXT)
    return frame.convert("RGB")


# ---------- Runway ----------

def api(method, path, body=None):
    key = os.environ.get("RUNWAYML_API_SECRET", "").strip()
    if not key:
        die("Set RUNWAYML_API_SECRET (in GitHub: Settings > Secrets and variables > Actions).")
    request = urllib.request.Request(
        API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + key, "X-Runway-Version": "2024-11-06",
                 "Content-Type": "application/json", "User-Agent": "dadmode-reels/1.0"})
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


def jpeg_uri(image):
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def shot_model(shot):
    model = shot.get("model") or (MORPH_MODEL if shot.get("last_art") else
                                  TALK_MODEL if shot.get("says") else DEFAULT_MODEL)
    if model not in MODELS:
        die(f"Unknown model {model}. Use one of: {', '.join(MODELS)}")
    if shot.get("says") and not MODELS[model].get("audio"):
        die(f"{model} can't make speech. Leave model out to use {TALK_MODEL}.")
    durations = MODELS[model].get("durations")
    if durations and int(shot["seconds"]) not in durations:
        die(f"{model} shots must be {', '.join(map(str, durations))} seconds long.")
    if shot.get("last_art") and not MODELS[model]["keyframes"]:
        die(f"{model} can't do a morph (last_art). Leave model out to use {MORPH_MODEL}.")
    return model


def shot_cents(shot):
    m = MODELS[shot_model(shot)]
    return m["per_second"] * int(shot["seconds"]) + m.get("per_frame", 0) * (2 if shot.get("last_art") else 0)


def shot_key(shot):
    raw = json.dumps({k: shot.get(k) for k in ("art", "last_art", "prompt", "seconds", "model", "says")}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def request_body(shot, first, last):
    model = shot_model(shot)
    spec = MODELS[model]
    prompt = shot["prompt"]
    if shot.get("says"):
        prompt += (f' He looks into the camera and says, with natural lip sync, in the voice of {VOICE}: '
                   f'"{shot["says"]}" Light matching sound effects, no music.')
    style = STYLE.replace("No text, no words", "No text on screen, no written words")
    body = {"model": model, "promptText": (prompt + style)[:1000],
            "ratio": spec["ratio"], "duration": int(shot["seconds"])}
    if spec.get("audio"):
        body["audio"] = True
    if last is not None:
        body["promptImage"] = [{"uri": jpeg_uri(first), "position": "first"},
                               {"uri": jpeg_uri(last), "position": "last"}]
    else:
        body["promptImage"] = [{"uri": jpeg_uri(first), "position": "first"}]
    return body


def runway_clips(shots, frames, lasts, work):
    """Start every task, then collect them. Clips are cached by shot content, and started task
    ids are saved, so a rerun never pays for the same shot twice."""
    CACHE.mkdir(exist_ok=True)
    pending_path = CACHE / "pending.json"
    pending = json.loads(pending_path.read_text()) if pending_path.exists() else {}
    paths = []
    for shot, first, last in zip(shots, frames, lasts):
        key = shot_key(shot)
        clip = CACHE / f"{key}.mp4"
        paths.append(clip)
        if clip.exists() or key in pending:
            continue
        task = api("POST", "/image_to_video", request_body(shot, first, last))
        pending[key] = task["id"]
        pending_path.write_text(json.dumps(pending, indent=2))
        print(f"  started shot {len(paths)} ({shot_model(shot)}, {shot['seconds']} s)")
    deadline = time.time() + 20 * 60
    while pending:
        for key, task_id in list(pending.items()):
            task = api("GET", "/tasks/" + task_id)
            status = task.get("status")
            if status == "SUCCEEDED":
                req = urllib.request.Request(task["output"][0], headers={"User-Agent": "dadmode-reels/1.0"})
                with urllib.request.urlopen(req, timeout=180) as response:
                    (CACHE / f"{key}.mp4").write_bytes(response.read())
                print(f"  done    {key}")
            elif status in ("FAILED", "CANCELLED"):
                print(f"  failed  {key}: {task.get('failure') or status} [{task.get('failureCode') or 'no code'}]")
                del pending[key]
                pending_path.write_text(json.dumps(pending, indent=2))
                die("A shot failed. Change its prompt (often a content filter) and run again; finished shots are kept.")
            else:
                continue
            del pending[key]
            pending_path.write_text(json.dumps(pending, indent=2))
        if pending:
            if time.time() > deadline:
                die("Runway is taking over 20 minutes. Run the same command again later to collect the clips.")
            time.sleep(8)
    return paths


def mock_clips(shots, frames, work):
    """Free stand-ins: a slow zoom on each start frame, with a tone where the dad would talk."""
    paths = []
    for i, (shot, frame) in enumerate(zip(shots, frames)):
        src = work / f"mock-{i}.png"
        frame.save(src)
        out = work / f"mock-{i}.mp4"
        n = int(shot["seconds"]) * FPS
        run(["ffmpeg", "-y", "-loop", "1", "-i", src, "-vf",
             f"scale=2160:3840,zoompan=z='1+0.0015*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS}",
             "-frames:v", n, "-pix_fmt", "yuv420p", out])
        if shot.get("says"):
            voiced = work / f"mock-{i}-a.mp4"
            run(["ffmpeg", "-y", "-i", out, "-f", "lavfi", "-i", f"sine=frequency=220:duration={shot['seconds']}",
                 "-map", "0:v", "-map", "1:a", "-af", "volume=0.15", "-c:v", "copy", *AUDIO_OUT, voiced])
            out = voiced
        paths.append(out)
    return paths


# ---------- ffmpeg ----------

def run(cmd):
    cmd = [str(c) for c in cmd]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        die("ffmpeg failed:\n" + result.stderr[-1500:])


AUDIO_OUT = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
SILENCE = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]


def has_audio(path):
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return bool(probe.stdout.strip())


def segment(clip, overlay_png, seconds, out):
    """One shot: the clip scaled to 1080x1920 (cropped, not stretched), the headline fading in.
    Keeps the clip's own sound (speech, effects) when it has any; otherwise adds silence."""
    vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,"
          f"tpad=stop_mode=clone:stop_duration=5[v];"
          f"[1:v]format=rgba,fade=t=in:st=0.15:d=0.35:alpha=1[t];"
          f"[v][t]overlay=0:0:shortest=0[o]")
    if has_audio(clip):
        audio_in, audio_map = [], ["-map", "0:a", "-af", "apad"]
    else:
        audio_in, audio_map = SILENCE, ["-map", "2:a"]
    run(["ffmpeg", "-y", "-i", clip, "-loop", "1", "-i", overlay_png, *audio_in, "-filter_complex", vf,
         "-map", "[o]", *audio_map, "-t", seconds, "-r", FPS, "-c:v", "libx264", "-preset", "medium",
         "-crf", "19", "-pix_fmt", "yuv420p", *AUDIO_OUT, out])


def still_segment(png, seconds, out):
    run(["ffmpeg", "-y", "-loop", "1", "-i", png, *SILENCE, "-vf", f"fps={FPS},fade=t=in:st=0:d=0.3,format=yuv420p",
         "-map", "0:v", "-map", "1:a", "-t", seconds, "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         *AUDIO_OUT, out])


def join(parts, music, out):
    listing = out.parent / "parts.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    joined = out.parent / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined])
    if music:
        # Music sits under the dad's voice at a quarter volume.
        run(["ffmpeg", "-y", "-i", joined, "-stream_loop", "-1", "-i", music, "-filter_complex",
             "[1:a]volume=0.25[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AUDIO_OUT, "-movflags", "+faststart", out])
    else:
        run(["ffmpeg", "-y", "-i", joined, "-c", "copy", "-movflags", "+faststart", out])
    joined.unlink()
    listing.unlink()


# ---------- main ----------

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("script", help="a reel script file, e.g. social/reels/dad-mode-activated.json")
    p.add_argument("--mock", action="store_true", help="free stand-in clips, to check text and timing")
    p.add_argument("--yes", action="store_true", help="don't ask before spending credits")
    p.add_argument("--max-dollars", type=float, default=3.0, help="refuse scripts that cost more (default 3)")
    p.add_argument("--publish-at", help="ISO time for the auto-poster, e.g. 2026-12-22T17:00:00Z")
    p.add_argument("--music", help="optional audio file to lay under the reel")
    p.add_argument("--out", help="output folder (default social/queue/<date>-<id>)")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        die("ffmpeg is missing. On a Mac: brew install ffmpeg")
    spec = json.loads(Path(args.script).read_text())
    shots = spec["shots"]
    for shot in shots:
        if not 2 <= int(shot["seconds"]) <= 10:
            die("Each shot must be 2 to 10 seconds.")
    cents = sum(shot_cents(s) for s in shots)
    seconds = sum(int(s["seconds"]) for s in shots) + 2.5
    print(f"{spec['id']}: {len(shots)} shots, {seconds:.1f} s, about ${cents / 100:.2f} in Runway credits"
          + (" (mock: free)" if args.mock else ""))
    if not args.mock:
        cached = all((CACHE / f"{shot_key(s)}.mp4").exists() for s in shots)
        if cents / 100 > args.max_dollars and not cached:
            die(f"That's over the ${args.max_dollars:.2f} limit. Raise --max-dollars to go ahead.")
        if not args.yes and not cached and input("Spend it? [y/N] ").strip().lower() != "y":
            die("Nothing spent.")

    publish_at = args.publish_at or spec.get("publish_at")
    out = Path(args.out) if args.out else ROOT / "social" / "queue" / f"{dt.date.today().isoformat()}-{spec['id']}"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        frames = [start_frame(s["art"]) for s in shots]
        lasts = [start_frame(s["last_art"]) if s.get("last_art") else None for s in shots]
        clips = mock_clips(shots, frames, work) if args.mock else runway_clips(shots, frames, lasts, work)
        parts = []
        for i, (shot, clip) in enumerate(zip(shots, clips)):
            png = work / f"text-{i}.png"
            overlay = text_overlay(shot.get("text", ""), shot.get("sub"))
            overlay.save(png)
            if i == 0:
                cover = frames[0].convert("RGBA")
                cover.alpha_composite(overlay)
                cover.convert("RGB").save(out / "cover.jpg", quality=92)
            seg = work / f"seg-{i}.mp4"
            segment(clip, png, int(shot["seconds"]), seg)
            parts.append(seg)
        end = spec.get("end", {})
        card = work / "end.png"
        end_card(end.get("title", "Dad *Mode*"), end.get("line", "Free beta on TestFlight. Link in bio.")).save(card)
        seg = work / "seg-end.mp4"
        still_segment(card, 2.5, seg)
        parts.append(seg)
        join(parts, args.music, out / "reel.mp4")

    post = {"type": "reel", "media": ["reel.mp4"], "cover": "cover.jpg", "caption": spec["caption"],
            "publish_at": publish_at, "trial": bool(spec.get("trial", False)), "source": args.script,
            "mock": args.mock}
    (out / "post.json").write_text(json.dumps(post, indent=2) + "\n")
    print(f"Saved {out / 'reel.mp4'}" + ("  (MOCK clips: don't post this one)" if args.mock else ""))


if __name__ == "__main__":
    main()
