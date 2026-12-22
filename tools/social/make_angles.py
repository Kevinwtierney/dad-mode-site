#!/usr/bin/env python3
"""Reels for the posting calendar in the content strategy doc, drawn in code from existing art.

  pickup   "Every dad at pickup thinks he's Level 10. Most are Level 2." (angle 1, rank dads, 21 s)
  lunches  "Squats like I don't have 4 lunches to pack" (angle 5, text joke, 13 s)

    python3 tools/social/make_angles.py pickup [--preview] [--out DIR]

Any dad movement uses the smooth goblet squat rep clip, never a 2-pose swap. Writes
social/queue/<date>-<id>/ with reel.mp4, cover.jpg and post.json, like make_hooks.py.
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_hooks import (CARD, FEET, GOLD, RED, beat, burst, clamp, ding, ease, fit, headline, pill,  # noqa: E402
                        place, pop, shadow, shake, stamp, sweep, thud)
from make_reel import BG, FPS, H, LIME, MUTED, ROOT, TEXT, W, font  # noqa: E402
from make_exercise import Scene  # noqa: E402

ART = Path(__file__).resolve().parent / "art"
# Rank dads from the app: a new dad every 10 levels (Leveling.swift).
RANKS = [(1, "Rookie Dad"), (10, "Weekend Warrior"), (20, "Grill Master"), (30, "Iron Dad"), (40, "Dad Mode Legend")]


def rank_dad(i, h):
    img = Image.open(ART / f"dad-{i + 1}.png").convert("RGBA")
    return fit(img.crop(img.getchannel("A").getbbox()), h=h)


def xp_bar(frame, cx, cy, frac, w=640, label=None, alpha=1.0):
    layer = Image.new("RGBA", (w + 4, 140), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((2, 70, w + 1, 112), radius=21, fill=(*CARD, 255), outline=(*MUTED, 120), width=3)
    if frac > 0:
        d.rounded_rectangle((8, 76, 8 + max(30, (w - 14) * clamp(frac)), 106), radius=15, fill=(*LIME, 255))
    if label:
        d.text((w // 2, 30), label.upper(), font=font("semi", 50), fill=(*TEXT, 255), anchor="mm")
    if alpha < 1:
        layer.putalpha(layer.getchannel("A").point(lambda a: int(a * alpha)))
    frame.alpha_composite(layer, (int(cx - w / 2), int(cy - 70)))


# ---------- Reel: pickup dads ----------

def pickup_frame(scene, art, t):
    frame = scene.bg.copy()
    if t < 2.6:                                         # the claim
        s = 1 + 0.04 * ease(t / 2.6)
        shadow(frame, W // 2, FEET, 620)
        place(frame, art["big"][1], W // 2, FEET, alpha=ease(t / 0.15), sx=s, sy=s)
        headline(frame, "Every dad at pickup thinks he's *Level 10.*", y=240, size=140, alpha=clamp(t / 0.1))
        pill(frame, "LVL 10 · Weekend Warrior", W // 2, 1730, scale=pop((t - 0.5) / 0.3))
    elif t < 5.6:                                       # the flip
        lt = t - 2.6
        dx = shake(lt, 0.0, 0.35, 30)
        shadow(frame, W // 2, FEET, 560)
        place(frame, art["big"][0], W // 2, FEET, dx=dx)
        headline(frame, "Most are *Level 2.*", y=240, size=160, alpha=1.0, max_lines=1)
        stamp(frame, "LEVEL 2", W // 2 + dx, 1380, lt - 0.05)
        pill(frame, "LVL 2 · Rookie Dad", W // 2, 1730, fill=RED, scale=pop((lt - 0.4) / 0.3))
        headline(frame, "(no shame. that's where everyone starts)", y=420, size=64, color=MUTED,
                 alpha=ease((lt - 1.4) / 0.3), max_lines=1)
    elif t < 12.0:                                      # the ladder
        lt = t - 5.6
        headline(frame, "Every 10 levels, *a new dad.*", y=240, size=130, alpha=ease(lt / 0.2), max_lines=2)
        xs = [150, 330, 515, 705, 880]
        for i, (level, name) in enumerate(RANKS):     # a staircase: each rank a step higher
            at = 0.5 + 1.0 * i
            if lt < at:
                continue
            img = art["row"][i]
            k = pop((lt - at) / 0.3)
            foot = 1640 - 110 * i
            shadow(frame, xs[i], foot, int(img.width * 0.9))
            place(frame, img, xs[i], foot, sx=k, sy=k)
            pill(frame, f"LVL {level}", xs[i], foot + 60, fill=LIME if i else RED, scale=pop((lt - at - 0.1) / 0.3),
                 size=42)
        if lt > 0.5:
            i = min(4, int((lt - 0.5) / 1.0))
            pill(frame, RANKS[i][1], W // 2, 640, fill=CARD, ink=TEXT, scale=pop((lt - 0.5 - i) / 0.25), size=56)
    elif t < 17.4:                                      # how you climb: real reps
        lt = t - 12.0
        _, pos = scene.dad(frame, 0.6 + lt)
        headline(frame, "Levels come from *real reps.*", y=240, size=130, alpha=ease(lt / 0.2), max_lines=2)
        sets = min(4, int(lt / 1.2))
        if lt > 0.9:
            pill(frame, "+2 XP per set", W - 230, 1000, scale=pop((lt - 0.9) / 0.3))
        if lt > 2.6:
            pill(frame, "Watch workouts count too", 300, 1180, fill=CARD, ink=TEXT, scale=pop((lt - 2.6) / 0.3), size=44)
        xp_bar(frame, W // 2, 1760, 0.18 + 0.12 * sets + 0.04 * ease((lt % 1.2) / 0.3), label="Next level")
    else:                                               # the question
        lt = t - 17.4
        headline(frame, "Be honest. *What level are you?*", y=240, size=130, alpha=ease(lt / 0.2), max_lines=2)
        for i, x in enumerate((240, 540, 840)):
            img = art["row"][(0, 2, 4)[i]]
            k = pop((lt - 0.2 - 0.15 * i) / 0.3)
            shadow(frame, x, 1380, int(img.width * 1.1))
            place(frame, img, x, 1380, sx=k * 1.25, sy=k * 1.25)
            pill(frame, ("2", "20", "40")[i], x, 1470, fill=(RED, LIME, GOLD)[i], scale=pop((lt - 0.5 - 0.15 * i) / 0.3),
                 size=64)
        headline(frame, "Comment your number · Dad Mode free beta, link in bio", y=1620, size=56, color=MUTED,
                 alpha=ease((lt - 1.0) / 0.3), max_lines=2)
        if lt > 3.3:                                   # fade back to the opening dad so it loops
            loop = scene.bg.copy()
            shadow(loop, W // 2, FEET, 620)
            place(loop, art["big"][1], W // 2, FEET)
            frame = Image.blend(frame, loop, clamp((lt - 3.3) / 0.3))
    return frame.convert("RGB")


def pickup_sound():
    hits = [ding(0.5, 1320, 0.15), ding(0.62, 1760, 0.15)]           # level-up chime
    hits += [sweep(2.55, 1200, 300, 0.3, 0.2), thud(2.65), ding(3.0, 330, 0.14)]   # record scratch + stamp
    hits += [ding(6.1 + k, 660 + 110 * k, 0.15) for k in range(5)]     # ladder rungs
    hits += [ding(12.9 + 1.2 * k, 1200, 0.12) for k in range(4)]      # +2 XP
    hits += [ding(17.6, 900, 0.13), ding(17.75, 1100, 0.13), ding(17.9, 1400, 0.13)]
    return "+".join(hits) + "+" + beat(start=2.6, end=20.5)


# ---------- Reel: 4 lunches (text joke) ----------

LUNCH_COLORS = [(255, 122, 89), (90, 170, 255), (255, 200, 61), (190, 120, 255)]


def lunchbox(frame, cx, cy, color, k=1.0, label=None):
    w, h = int(190 * k), int(140 * k)
    if w < 4:
        return
    layer = Image.new("RGBA", (w + 20, h + 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((w // 2 - 45, 6, w // 2 + 45, 70), radius=22, outline=(*TEXT, 255), width=max(2, int(12 * k)))
    d.rounded_rectangle((10, 50, w + 9, h + 60), radius=int(26 * k), fill=(*color, 255))
    d.rectangle((10, int(50 + h * 0.45), w + 9, int(50 + h * 0.52)), fill=(0, 0, 0, 60))
    if label:
        d.text((w // 2 + 10, int(50 + h * 0.75)), label, font=font("head", max(8, int(46 * k))), fill=(*BG, 255),
               anchor="mm")
    frame.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def lunches_frame(scene, t):
    frame = scene.bg.copy()
    if t < 6.5:                                         # the joke over smooth squats
        scene.dad(frame, 0.6 + t)
        headline(frame, "Me at 5:30 AM:", y=230, size=90, color=MUTED, alpha=clamp(t / 0.1), max_lines=1)
        headline(frame, "Squats like I don't have *4 lunches to pack*", y=340, size=135, alpha=clamp(t / 0.1))
        clock = "5:30" if t < 3.2 else "5:44"
        pill(frame, clock + " AM", 190, 1000, fill=CARD, ink=TEXT, size=50)
        if t > 3.2:
            pill(frame, "+2 XP", W - 190, 1000, scale=pop((t - 3.2) / 0.3))
    elif t < 10.0:                                      # reality: 4 lunchboxes slam in
        lt = t - 6.5
        headline(frame, "Also me at *6:15:*", y=240, size=150, alpha=ease(lt / 0.15), max_lines=1)
        for i in range(4):
            at = 0.35 + 0.45 * i
            if lt >= at:
                k = pop((lt - at) / 0.25)
                lunchbox(frame, (270, 810, 270, 810)[i], (880, 880, 1290, 1290)[i], LUNCH_COLORS[i], k * 2.1,
                         label=("PB&J", "NO CRUST", "NO PB&J", "??")[i])
        if lt > 2.3:
            stamp(frame, "WORTH IT", W // 2, 1620, lt - 2.3, color=LIME, size=140, angle=-6)
    else:                                               # CTA
        lt = t - 10.0
        scene.dad(frame, 0.6 + t)
        headline(frame, "Tag the dad who does *both.*", y=240, size=140, alpha=ease(lt / 0.2), max_lines=2)
        pill(frame, "12 minutes · before the lunches", W // 2, 610, fill=CARD, ink=TEXT, scale=pop((lt - 0.3) / 0.3),
             size=54)
        headline(frame, "Dad Mode · free beta · link in bio", y=700, size=60, color=MUTED, alpha=ease((lt - 0.8) / 0.3),
                 max_lines=1)
    return frame.convert("RGB")


def lunches_sound():
    hits = [ding(0.15, 1500, 0.12), ding(0.3, 1500, 0.12)]          # alarm beeps
    hits += [ding(3.2, 1200, 0.13)]
    hits += [sweep(6.45, 1100, 250, 0.3, 0.2)]
    hits += [thud(6.85 + 0.45 * k, 0.55) for k in range(4)]
    hits += [ding(8.8, 1568, 0.18), ding(8.9, 2093, 0.18)]
    return "+".join(hits) + "+" + beat(start=0.0, end=12.5, bpm=124)


# ---------- build ----------

TESTFLIGHT = "Free iPhone beta on TestFlight. Link in bio."
REELS = {
    "pickup": {
        "length": 21.0,
        "caption": ("Every dad at school pickup thinks he's Level 10. Most of us are Level 2.\n\n"
                    "In Dad Mode you get a new dad every 10 levels: Rookie Dad, Weekend Warrior, Grill Master, "
                    "Iron Dad, Dad Mode Legend. Levels come from real workouts, 2 XP per logged set, and Apple Watch "
                    "workouts count too.\n\n"
                    "Be honest: what level are you right now? Drop the number 👇\n\n"
                    f"{TESTFLIGHT}\n\n#dadfitness #dadlife #fitdad #gamifiedfitness #schoolpickup"),
        "stills": (0.2, 1.0, 2.8, 4.5, 7.0, 10.5, 12.5, 15.5, 18.5, 20.8),
    },
    "lunches": {
        "length": 13.0,
        "caption": ("Squats like I don't have 4 lunches to pack. 🥪\n\n"
                    "12 minutes at 5:30, then PB&J duty. Both count.\n\n"
                    "Tag the dad who does both 👇\n\n"
                    f"{TESTFLIGHT}\n\n#dadlife #dadfitness #fitdad #dadhumor #morningworkout"),
        "stills": (0.2, 2.0, 4.0, 7.2, 8.4, 9.5, 10.8, 12.9),
    },
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reel", choices=sorted(REELS))
    parser.add_argument("--out")
    parser.add_argument("--preview", action="store_true", help="only write still frames")
    args = parser.parse_args()
    spec = REELS[args.reel]
    out = Path(args.out or ROOT / "social" / "queue" / f"{dt.date.today()}-{args.reel}")
    out.mkdir(parents=True, exist_ok=True)
    scene = Scene(json.loads((ROOT / "social" / "exercises" / "goblet-squat.json").read_text()))
    if args.reel == "pickup":
        art = {"big": [rank_dad(0, 1000), rank_dad(1, 1000)], "row": [rank_dad(i, 300 + 28 * i) for i in range(5)]}
        draw = lambda t: pickup_frame(scene, art, t)  # noqa: E731
        sound = pickup_sound()
    else:
        draw = lambda t: lunches_frame(scene, t)  # noqa: E731
        sound = lunches_sound()
    if args.preview:
        for t in spec["stills"]:
            draw(t).save(out / f"still-{t:04.1f}.jpg", quality=85)
        print(f"Wrote stills to {out}")
        return
    silent = out / "silent.mp4"
    n = int(spec["length"] * FPS)
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                             "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    for i in range(n):
        f = draw(i / FPS)
        if i == int(1.0 * FPS):
            f.save(out / "cover.jpg", quality=92)
        proc.stdin.write(f.tobytes())
    proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-f", "lavfi", "-i",
                    f"aevalsrc='{sound}':s=44100:d={spec['length']}", "-af", "alimiter=limit=0.9",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out / "reel.mp4")], check=True)
    silent.unlink()
    post = {"type": "reel", "caption": spec["caption"], "media": ["reel.mp4"], "cover": "cover.jpg"}
    (out / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {out}/reel.mp4")


if __name__ == "__main__":
    main()
