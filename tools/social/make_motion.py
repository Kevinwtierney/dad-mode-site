#!/usr/bin/env python3
"""Make the free "Level up" Reel: motion graphics drawn in code, no Runway credits.

An XP bar fills as workout, step and protein XP pops in, the dad levels up to a new rank with a
sunburst, a badge unlocks, then the Dad Mode end card. Chimes are synthesized with ffmpeg.

    python3 tools/social/make_motion.py --publish-at 2026-12-30T17:00:00Z

Writes social/queue/<date>-level-up/ with reel.mp4, cover.jpg and post.json, like make_reel.py.
"""
import argparse
import datetime as dt
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_reel import (BG, FPS, H, LIME, MUTED, ROOT, TEXT, W, AUDIO_OUT, art_image, end_card, font,  # noqa: E402
                       glow_background, text_overlay)

ID = "level-up"
CAPTION = ("260 XP to go. A morning lift, 8,000 steps and a protein goal later: Level 10, Weekend Warrior. "
           "Every 10 levels your dad gets a little less dad bod.\n\n"
           "Free iPhone beta on TestFlight. Link in bio.\n\n"
           "#levelup #fitdad #dadfitness #gamifiedfitness #dadlife")

LENGTH = 13.0          # seconds of animation before the end card
LEVEL_UP = 6.4         # when the bar tops out
EVENTS = [(2.0, "+120 XP", "Morning lift"), (3.3, "+80 XP", "8,000 steps"), (4.6, "+60 XP", "Protein goal hit")]
BADGE_AT = 9.8
CARD = (90, 610, 990, 780)
DAD_SIZE = 820


def ease_out(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def pop(x):
    """0 -> 1 with a little overshoot, for things that spring in."""
    x = min(max(x, 0.0), 1.0)
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x < 1 else 1.0


def rounded(size, radius, fill):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=fill)
    return im


def chip(amount, label):
    """'+120 XP  Morning lift' pill."""
    f_amt, f_lab = font("head", 54), font("semi", 48)
    aw = int(f_amt.getlength(amount)) + 56
    lw = int(f_lab.getlength(label.upper()))
    im = rounded((aw + lw + 56, 86), 43, (24, 26, 20, 245))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, aw, 78), radius=35, fill=(*LIME, 255))
    d.text((26, 13), amount, font=f_amt, fill=(*BG, 255))
    d.text((aw + 28, 18), label.upper(), font=f_lab, fill=(*TEXT, 255))
    return im


def sunburst(angle):
    small = Image.new("L", (W // 4, W // 4), 0)
    d = ImageDraw.Draw(small)
    c, r = W // 8, W // 4
    for i in range(16):
        a0 = math.radians(angle + i * 22.5)
        a1 = a0 + math.radians(10)
        d.polygon([(c, c), (c + r * math.cos(a0), c + r * math.sin(a0)), (c + r * math.cos(a1), c + r * math.sin(a1))],
                  fill=60)
    small = small.filter(ImageFilter.GaussianBlur(3))
    fade = Image.radial_gradient("L").resize(small.size).point(lambda v: 255 - v)
    small = Image.composite(small, Image.new("L", small.size, 0), fade)
    layer = Image.new("RGBA", (W, W), (*LIME, 0))
    layer.putalpha(small.resize((W, W), Image.BILINEAR))
    return layer


class Scene:
    def __init__(self):
        self.bg = glow_background(cy=int(H * 0.70)).convert("RGBA")
        self.dads = {n: art_image(n).resize((DAD_SIZE, DAD_SIZE), Image.LANCZOS) for n in ("dad-1", "dad-2")}
        self.badge = art_image("badge:dawn-patrol").resize((300, 300), Image.LANCZOS)
        self.chips = [chip(a, l) for _, a, l in EVENTS]
        self.badge_chip = chip("NEW", "Badge: Dawn Patrol")
        self.heads = [
            (0.0, text_overlay("*260 XP* to go", "Level 9. Tuesday, 6:04 AM.")),
            (LEVEL_UP, text_overlay("Level *10!*")),
            (8.4, text_overlay("Rank *up!*", "Weekend Warrior. Every 10 levels, a little less dad bod.")),
        ]
        self.card = rounded((CARD[2] - CARD[0], CARD[3] - CARD[1]), 40, (24, 26, 20, 235))

    def xp(self, t):
        """Bar fill 0..1 and the level shown."""
        if t >= LEVEL_UP + 0.25:
            return 0.04 * ease_out((t - LEVEL_UP - 0.25) / 0.6) + 0.0, 10
        fill = 0.50 + 0.18 * ease_out(t / 0.8)
        for when, _, _ in EVENTS:
            fill += 0.107 * ease_out((t - when - 0.2) / 0.5)
        return min(fill, 1.0), 9

    def frame(self, t):
        im = self.bg.copy()
        up = t - LEVEL_UP
        # Sunburst behind the dad after the level-up.
        if up > 0:
            burst = sunburst(t * 18)
            burst.putalpha(burst.getchannel("A").point(lambda a: int(a * min(1.0, up / 0.5))))
            im.alpha_composite(burst, (0, H - W + 20))
        # The dad: dad-1, then dad-2 popping in at the level-up.
        base_y = H - DAD_SIZE - 50
        bob = int(6 * math.sin(t * 2.4))
        if up < 0.15:
            im.alpha_composite(self.dads["dad-1"], ((W - DAD_SIZE) // 2, base_y + bob))
        else:
            s = pop((up - 0.15) / 0.5)
            size = max(2, int(DAD_SIZE * (0.85 + 0.15 * s)))
            dad = self.dads["dad-2"].resize((size, size), Image.BILINEAR)
            im.alpha_composite(dad, ((W - size) // 2, base_y + DAD_SIZE - size + bob))
        # Headline, cross-faded between beats.
        for i, (start, over) in enumerate(self.heads):
            end = self.heads[i + 1][0] if i + 1 < len(self.heads) else 99
            if start <= t < end:
                a = min(1.0, (t - start) / 0.3)
                if a < 1:
                    over = over.copy()
                    over.putalpha(over.getchannel("A").point(lambda v: int(v * a)))
                im.alpha_composite(over)
        self.draw_card(im, t)
        # XP chips slide in, then clear at the level-up.
        for i, ((when, _, _), c) in enumerate(zip(EVENTS, self.chips)):
            k = ease_out((t - when) / 0.35)
            if k <= 0 or up > 0.4:
                continue
            x = int(90 + (1 - k) * 900)
            im.alpha_composite(c, (x, 810 + i * 100))
        # Badge unlock.
        b = t - BADGE_AT
        if b > 0:
            s = pop(b / 0.45)
            size = max(2, int(300 * s))
            badge = self.badge.resize((size, size), Image.BILINEAR)
            im.alpha_composite(badge, (W - 90 - 300 + (300 - size) // 2, 800 + (300 - size) // 2))
            k = ease_out((b - 0.25) / 0.35)
            if k > 0:
                im.alpha_composite(self.badge_chip, (int(90 - (1 - k) * 700), 900))
        # White flash at the level-up.
        if 0 <= up < 0.45:
            flash = Image.new("RGBA", (W, H), (255, 255, 255, int(130 * (1 - up / 0.45))))
            im.alpha_composite(flash)
        return im.convert("RGB")

    def draw_card(self, im, t):
        fill, level = self.xp(t)
        im.alpha_composite(self.card, CARD[:2])
        d = ImageDraw.Draw(im)
        x0, y0, x1, _ = CARD
        d.text((x0 + 40, y0 + 26), f"LEVEL {level}", font=font("head", 66), fill=(*TEXT, 255))
        right = "WEEKEND WARRIOR" if level == 10 else f"{int(1740 + 260 * max(0, (fill - 0.68) / 0.32)):,} / 2,000 XP"
        rf = font("semi", 46)
        d.text((x1 - 40 - rf.getlength(right), y0 + 40), right, font=rf, fill=(*(LIME if level == 10 else MUTED), 255))
        bx0, by0, bx1, by1 = x0 + 40, y0 + 112, x1 - 40, y0 + 140
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=14, fill=(40, 44, 34, 255))
        fx = bx0 + int((bx1 - bx0) * fill)
        if fx > bx0 + 28:
            glow = Image.new("RGBA", (W // 4, 60), (0, 0, 0, 0))
            ImageDraw.Draw(glow).rounded_rectangle(((bx0 - 10) // 4, 6, (fx + 10) // 4, 22), radius=6, fill=(*LIME, 110))
            glow = glow.filter(ImageFilter.GaussianBlur(4)).resize((W, 240), Image.BILINEAR)
            im.alpha_composite(glow, (0, by0 - 46))
            d.rounded_rectangle((bx0, by0, fx, by1), radius=14, fill=(*LIME, 255))


def chimes():
    """ffmpeg aevalsrc expression: a soft ding for each XP pop, a rising arpeggio at the level-up."""
    notes = [(w + 0.05, 880) for w, _, _ in EVENTS]
    notes += [(LEVEL_UP + i * 0.09, f) for i, f in enumerate((523, 659, 784, 1047))]
    notes += [(BADGE_AT + 0.05, 1175), (BADGE_AT + 0.15, 1568)]
    terms = [f"0.22*sin(2*PI*{f}*t)*exp(-7*abs(t-{s:.2f}))*gte(t,{s:.2f})" for s, f in notes]
    return "+".join(terms)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--publish-at", help="ISO time for the poster, e.g. 2026-12-30T17:00:00Z")
    p.add_argument("--out", help="output folder (default social/queue/<date>-level-up)")
    p.add_argument("--stills", help="only save a few frames to this folder, to check the look")
    args = p.parse_args()

    scene = Scene()
    if args.stills:
        Path(args.stills).mkdir(parents=True, exist_ok=True)
        for t in (0.5, 3.6, 5.2, 6.5, 7.4, 9.0, 10.6, 12.5):
            scene.frame(t).save(Path(args.stills) / f"t{t:04.1f}.jpg", quality=85)
        return

    out = Path(args.out) if args.out else ROOT / "social" / "queue" / f"{dt.date.today().isoformat()}-{ID}"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        card = end_card("Dad *Mode*", "Free beta on TestFlight. Link in bio.")
        n = int(LENGTH * FPS)
        end_n = int(2.5 * FPS)
        enc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
             "-i", "-", "-f", "lavfi", "-t", f"{LENGTH + 2.5}", "-i", f"aevalsrc='{chimes()}':s=48000:c=stereo",
             "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
             "-pix_fmt", "yuv420p", *AUDIO_OUT, "-shortest", "-movflags", "+faststart", str(out / "reel.mp4")],
            stdin=subprocess.PIPE)
        for i in range(n):
            frame = scene.frame(i / FPS)
            if i == int(LEVEL_UP * FPS) + 20:
                frame.save(out / "cover.jpg", quality=92)
            enc.stdin.write(frame.tobytes())
        last = scene.frame(LENGTH)
        for i in range(end_n):
            enc.stdin.write(Image.blend(last, card, min(1.0, i / 8)).tobytes())
        enc.stdin.close()
        if enc.wait():
            sys.exit("ffmpeg failed")
    post = {"type": "reel", "media": ["reel.mp4"], "cover": "cover.jpg", "caption": CAPTION,
            "publish_at": args.publish_at, "trial": False, "source": "tools/social/make_motion.py", "mock": False}
    (out / "post.json").write_text(json.dumps(post, indent=2) + "\n")
    print(f"Saved {out / 'reel.mp4'}")


if __name__ == "__main__":
    main()
