#!/usr/bin/env python3
"""Make the two hook Reels from the content strategy doc, drawn in code from existing art.

  fined   "My fitness app fined me 25 XP for skipping leg day" (Hardcore Mode, about 25 s)
  toddler "Your 3-year-old squats better than you" (goblet squat fix, about 22 s)

    python3 tools/social/make_hooks.py fined [--preview] [--publish-at 2026-12-29T17:00:00Z]
    python3 tools/social/make_hooks.py toddler --keyframes   # first/last frames for a Runway toddler rep clip

Writes social/queue/<date>-<id>/ with reel.mp4, cover.jpg and post.json, like make_exercise.py.
Uses art in social/art/workout/ (made by make_art.py from social/art-jobs/reels-hooks.json) and the
goblet squat rep clip. Sound effects and the beat are synthesized with ffmpeg: no music licences.
"""
import argparse
import datetime as dt
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_reel import (BG, FPS, H, LIME, MUTED, ROOT, TEXT, W, art_image, draw_lines, end_card,  # noqa: E402
                       font, glow_background, wrap_words)
from make_exercise import Scene, WORKOUT  # noqa: E402

RED = (255, 77, 77)
GOLD = (255, 200, 61)
CARD = (24, 26, 20)
FEET = 1640


# ---------- small helpers ----------

def clamp(x):
    return min(max(x, 0.0), 1.0)


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def pop(x):
    x = clamp(x)
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x < 1 else 1.0


def load(name):
    img = Image.open(WORKOUT / f"{name}.png").convert("RGBA")
    return img.crop(img.getchannel("A").getbbox())


def fit(img, h=None, w=None):
    s = min((h or 10 ** 6) / img.height, (w or 10 ** 6) / img.width)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


def faded(img, alpha):
    if alpha >= 1:
        return img
    img = img.copy()
    img.putalpha(img.getchannel("A").point(lambda a: int(a * alpha)))
    return img


def place(frame, img, cx, bottom, alpha=1.0, sx=1.0, sy=1.0, dx=0):
    if sx != 1 or sy != 1:
        img = img.resize((max(1, round(img.width * sx)), max(1, round(img.height * sy))), Image.BILINEAR)
    frame.alpha_composite(faded(img, alpha), (int(cx - img.width / 2 + dx), int(bottom - img.height)))


def shadow(frame, cx, y, w=520, alpha=1.0):
    sh = Image.new("RGBA", (w, 70), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((0, 0, w - 1, 69), fill=(0, 0, 0, int(150 * alpha)))
    frame.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)), (int(cx - w / 2), int(y - 38)))


def headline(frame, text, y=270, size=140, alpha=1.0, sub=None, max_lines=3, color=TEXT):
    if alpha <= 0:
        return y
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    while True:
        f = font("head", size)
        lines = wrap_words(text.upper(), f, 950)
        if len(lines) <= max_lines or size <= 50:
            break
        size -= 8
    y2 = draw_lines(d, lines, f, y, int(size * 0.95), color=color)
    if sub:
        sf = font("bold", 60)
        y2 = draw_lines(d, wrap_words(sub, sf, 920), sf, y2 + 24, 68, color=MUTED)
    frame.alpha_composite(faded(layer, alpha))
    return y2


def pill(frame, text, cx, cy, fill=LIME, ink=BG, scale=1.0, alpha=1.0, size=56):
    scale = max(scale, 0.05)
    f = font("semi", max(1, round(size * scale)))
    w = int(f.getlength(text.upper())) + round(60 * scale)
    h = round(size * 1.6 * scale)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=(*fill, 255))
    d.text((w // 2, h // 2), text.upper(), font=f, fill=(*ink, 255), anchor="mm")
    frame.alpha_composite(faded(layer, alpha), (int(cx - w / 2), int(cy - h / 2)))


def stamp(frame, text, cx, cy, t, color=RED, size=170, angle=-9):
    """A rubber stamp that slams down from big to normal size over 0.18 s."""
    if t < 0:
        return
    s = 2.4 - 1.4 * ease(t / 0.18)
    f = font("head", size)
    w = int(f.getlength(text)) + 80
    h = int(size * 1.25)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((6, 6, w - 7, h - 7), radius=26, outline=(*color, 255), width=12)
    d.text((w // 2, h // 2 + 4), text, font=f, fill=(*color, 255), anchor="mm")
    layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
    layer = layer.resize((max(1, int(layer.width * s)), max(1, int(layer.height * s))), Image.BILINEAR)
    frame.alpha_composite(faded(layer, clamp(t / 0.08)), (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def big_x(frame, cx, cy, t, r=230):
    if t < 0:
        return
    s = 1.8 - 0.8 * ease(t / 0.15)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rr = r * s
    for a, b in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
        d.line((cx + a[0] * rr, cy + a[1] * rr, cx + b[0] * rr, cy + b[1] * rr), fill=(*RED, 235), width=int(46 * s))
    frame.alpha_composite(faded(layer, clamp(t / 0.06)))


def burst(frame, cx, cy, t, color=GOLD, r=620):
    """Rotating light rays behind a reward."""
    if t < 0:
        return
    small = Image.new("L", (W // 4, H // 4), 0)
    d = ImageDraw.Draw(small)
    c = (cx // 4, cy // 4)
    for i in range(16):
        a0 = math.radians(t * 40 + i * 22.5)
        a1 = a0 + math.radians(10)
        rr = r // 4
        d.polygon([c, (c[0] + rr * math.cos(a0), c[1] + rr * math.sin(a0)),
                   (c[0] + rr * math.cos(a1), c[1] + rr * math.sin(a1))], fill=int(90 * clamp(t / 0.3)))
    mask = small.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    frame.paste(Image.new("RGBA", (W, H), (*color, 255)), mask=mask)


def shake(t, start, length=0.3, amp=22):
    if not start <= t < start + length:
        return 0
    k = 1 - (t - start) / length
    return int(amp * k * math.sin((t - start) * 90))


# ---------- phone mock-up (drawn, so it always matches the app's dark + lime look) ----------

PHONE = (250, 720, 830, 1800)          # x0, y0, x1, y1 of the phone body


class Phone:
    def __init__(self):
        avatar = art_image("dad-2")
        self.avatar = fit(avatar.crop(avatar.getchannel("A").getbbox()), h=470)
        self.lock = self._lock()

    @staticmethod
    def _lock():
        im = Image.new("RGBA", (170, 200), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc((35, 0, 135, 110), 180, 360, fill=(*LIME, 255), width=18)
        d.line((44, 55, 44, 95), fill=(*LIME, 255), width=18)
        d.line((126, 55, 126, 95), fill=(*LIME, 255), width=18)
        d.rounded_rectangle((10, 88, 160, 198), radius=22, fill=(*LIME, 255))
        d.ellipse((72, 120, 98, 146), fill=(*BG, 255))
        d.rectangle((80, 140, 90, 170), fill=(*BG, 255))
        return im

    def body(self, frame, dx=0, light=1.0):
        x0, y0, x1, y1 = PHONE
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle((x0 + dx - 14, y0 - 14, x1 + dx + 14, y1 + 14), radius=92, fill=(48, 50, 44, 255))
        screen = tuple(int(c * light) for c in (16, 17, 13))
        d.rounded_rectangle((x0 + dx, y0, x1 + dx, y1), radius=80, fill=(*screen, 255))
        d.rounded_rectangle((x0 + dx + 210, y0 + 22, x1 + dx - 210, y0 + 58), radius=18, fill=(0, 0, 0, 255))

    def home(self, frame, dx=0, light=1.0, squash=0.0, xp=0.62, level=7):
        """Avatar, level and XP bar. squash 0..1 deflates the avatar."""
        self.body(frame, dx, light)
        if light <= 0.05:
            return
        x0, y0, x1, _ = PHONE
        cx = (x0 + x1) // 2 + dx
        d = ImageDraw.Draw(frame)
        d.text((cx, y0 + 120), f"LEVEL {level}", font=font("head", 70), fill=(*LIME, int(255 * light)), anchor="mm")
        sx, sy = 1 - 0.22 * squash, 1 - 0.38 * squash
        place(frame, self.avatar, cx, y0 + 660, alpha=light, sx=sx, sy=sy)
        bx0, bx1, by = x0 + 60 + dx, x1 - 60 + dx, y0 + 720
        d.rounded_rectangle((bx0, by, bx1, by + 34), radius=17, fill=(40, 42, 36, int(255 * light)))
        d.rounded_rectangle((bx0, by, bx0 + max(34, int((bx1 - bx0) * xp)), by + 34), radius=17,
                            fill=(*LIME, int(255 * light)))
        d.text((cx, by + 80), f"{int(xp * 1000)} / 1,000 XP", font=font("bold", 46),
               fill=(*MUTED, int(255 * light)), anchor="mm")

    def notice(self, frame, t, dx=0):
        """Monday recap card sliding down over the screen."""
        x0, y0, x1, _ = PHONE
        y = y0 + 90 - int(420 * (1 - ease(t / 0.3)))
        card = Image.new("RGBA", (x1 - x0 - 50, 360), (0, 0, 0, 0))
        d = ImageDraw.Draw(card)
        d.rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=36, fill=(34, 36, 30, 250),
                            outline=(*RED, 255), width=5)
        d.text((36, 30), "MONDAY RECAP · HARDCORE MODE", font=font("bold", 36), fill=(*MUTED, 255))
        d.text((36, 92), "1 planned session missed", font=font("bold", 50), fill=(*TEXT, 255))
        d.text((36, 156), "Leg day (Tue)", font=font("bold", 50), fill=(*TEXT, 255))
        d.text((36, 236), "-25 XP", font=font("head", 96), fill=(*RED, 255))
        frame.alpha_composite(card, (x0 + 25 + dx, y))

    def hardcore(self, frame, t):
        """Settings row with the toggle flipping on, then the week locking."""
        self.body(frame)
        x0, y0, x1, _ = PHONE
        cx = (x0 + x1) // 2
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle((x0 + 30, y0 + 110, x1 - 30, y0 + 250), radius=30, fill=(*CARD, 255))
        d.text((x0 + 64, y0 + 180), "Hardcore Mode", font=font("bold", 58), fill=(*TEXT, 255), anchor="lm")
        on = ease((t - 0.4) / 0.25)
        tx = x1 - 200
        d.rounded_rectangle((tx, y0 + 145, tx + 130, y0 + 215), radius=35,
                            fill=tuple(int(a + (b - a) * on) for a, b in zip((70, 72, 66), LIME)) + (255,))
        kx = tx + 35 + int(60 * on)
        d.ellipse((kx - 28, y0 + 152, kx + 28, y0 + 208), fill=(250, 250, 245, 255))
        self.week(frame, y0 + 330, done=0)
        lt = t - 1.0
        if lt > 0:
            drop = int(260 * (1 - ease(lt / 0.25)))
            frame.alpha_composite(faded(self.lock, clamp(lt / 0.1)), (cx - 85, y0 + 520 - drop))
            d.text((cx, y0 + 790), "LOCKED TILL MONDAY", font=font("head", 64),
                   fill=(*LIME, int(255 * clamp((lt - 0.3) / 0.2))), anchor="mm")

    def week(self, frame, y, done=0, t=0.0):
        x0, _, x1, _ = PHONE
        d = ImageDraw.Draw(frame)
        step = (x1 - x0 - 60) / 7
        for i, day in enumerate("MTWTFSS"):
            cx = x0 + 30 + step * (i + 0.5)
            ok = i < done
            d.rounded_rectangle((cx - 34, y, cx + 34, y + 130), radius=18,
                                fill=(*(LIME if ok else (40, 42, 36)), 255))
            d.text((cx, y + 36), day, font=font("bold", 52), fill=(*(BG if ok else MUTED), 255), anchor="mm")
            if ok:
                d.line((cx - 16, y + 76, cx - 4, y + 90, cx + 18, y + 62), fill=(*BG, 255), width=8)


# ---------- Reel 1: fined 25 XP ----------

def fined_frame(scene, phone, art, t):
    frame = scene.bg.copy()
    if t < 4.0:
        light = clamp((t - 0.05) / 0.15)
        dx = shake(t, 0.35)
        squash = ease((t - 0.45) / 0.6)
        phone.home(frame, dx=dx, light=light, squash=squash, xp=0.62 - 0.025 * clamp((t - 0.35) / 0.2))
        if t < 1.5:
            stamp(frame, "-25 XP", W // 2 + dx, 1150, t - 0.35)
        else:
            phone.notice(frame, t - 1.5, dx=0)
        headline(frame, "My fitness app *fined me.*", y=250, size=150, alpha=clamp(t / 0.1),
                 sub="for skipping leg day" if t >= 1.5 else None)
    elif t < 8.0:
        lt = t - 4.0
        shadow(frame, W // 2, FEET, 700)
        place(frame, art["couch"], W // 2, FEET, alpha=ease(lt / 0.2), sx=1 + 0.03 * ease(lt / 4), sy=1 + 0.03 * ease(lt / 4))
        headline(frame, "Harsh?", y=250, size=170, alpha=ease(lt / 0.2))
        headline(frame, "I turned it on *myself.*", y=430, size=110, alpha=ease((lt - 1.0) / 0.25))
    elif t < 13.0:
        lt = t - 8.0
        phone.hardcore(frame, lt)
        y = headline(frame, "Miss a session: *-25*", y=250, size=110, alpha=ease(lt / 0.2), max_lines=1)
        headline(frame, "Finish the week: *300 XP*", y=y + 10, size=110, alpha=ease((lt - 2.4) / 0.25), max_lines=1)
        if lt > 3.4:
            pill(frame, "Double the 150 XP bonus", W // 2, 610, fill=CARD, ink=MUTED, scale=pop((lt - 3.4) / 0.3), size=46)
    elif t < 19.0:
        lt = t - 13.0
        if lt < 2.0:                       # squats
            scene.dad(frame, 0.6 + lt * 1.0)
            pill(frame, "+2 XP per set", W - 230, 1000, scale=pop((lt - 0.4) / 0.3))
        elif lt < 3.5:                     # the week fills up
            phone.body(frame)
            phone.week(frame, PHONE[1] + 330, done=min(7, int((lt - 2.0) / 0.18) + 1))
            ImageDraw.Draw(frame).text((W // 2, PHONE[1] + 620), "EVERY SESSION DONE", font=font("head", 62),
                                       fill=(*LIME, int(255 * clamp((lt - 3.2) / 0.2))), anchor="mm")
        elif lt < 4.5:                     # avatar pumps back up
            phone.home(frame, squash=1 - ease((lt - 3.5) / 0.5), xp=0.6)
        else:                              # +300 XP
            burst(frame, W // 2, 1180, lt - 4.5)
            phone.home(frame, xp=0.6 + 0.3 * ease((lt - 4.7) / 0.6))
            stamp(frame, "+300 XP", W // 2, 1150, lt - 4.6, color=GOLD, angle=6)
        headline(frame, "This week: *every session.*", y=250, size=130, alpha=1.0 if lt > 0.1 else ease(lt / 0.1))
    elif t < 22.0:
        lt = t - 19.0
        shadow(frame, W // 2, FEET)
        place(frame, art["smug"], W // 2, FEET, alpha=ease(lt / 0.2))
        headline(frame, "I'll work harder to not *lose* points than to win them.", y=240, size=118, alpha=ease(lt / 0.25))
    else:
        lt = t - 22.0
        shadow(frame, W // 2, FEET)
        place(frame, art["point"], W // 2, FEET, alpha=ease(lt / 0.2))
        y = headline(frame, "Would you turn it on?", y=240, size=140, alpha=ease(lt / 0.2), max_lines=2)
        pill(frame, "Yes", W // 2 - 150, y + 70, scale=pop((lt - 0.4) / 0.3), size=64)
        pill(frame, "No", W // 2 + 150, y + 70, fill=RED, ink=BG, scale=pop((lt - 0.6) / 0.3), size=64)
        headline(frame, "Dad Mode · free beta · link in bio", y=y + 170, size=58, alpha=ease((lt - 0.9) / 0.3),
                 color=MUTED, max_lines=1)
        if lt > 2.7:                       # fade to the black screen the Reel opens on, so it loops
            frame = Image.blend(frame, scene.bg.copy(), clamp((lt - 2.7) / 0.3))
            phone.body(frame, light=0.0)
    return frame.convert("RGB")


def fined_sound():
    hits = []
    hits.append(sweep(0.35, 1400, 500, 0.25, 0.22))                  # reversed cha-ching (falling)
    hits.append(thud(0.35))
    hits.append(sweep(0.5, 900, 200, 0.7, 0.18))                     # deflate squeak
    hits.append(ding(1.5, 520, 0.15))
    hits.append(ding(8.4, 1300, 0.18))                               # toggle
    hits.append(thud(9.0, 0.5))                                      # lock
    hits.append(ding(10.4, 1100, 0.15))
    for k in range(7):
        hits.append(ding(15.0 + 0.18 * k, 900 + 90 * k, 0.12))
    hits.append(sweep(16.5, 300, 1100, 0.5, 0.16))                   # pump up
    hits.append(ding(17.6, 1568, 0.2) + "+" + ding(17.7, 2093, 0.2))  # +300
    hits.append(ding(22.4, 1200, 0.15))
    hits.append(ding(22.6, 900, 0.15))
    return "+".join(hits) + "+" + beat(start=1.5, end=24.5)


# ---------- Reel 2: toddler squat ----------

def toddler_frame(scene, art, t, clips):
    frame = scene.bg.copy()
    kid_h, dad_h = 680, 900
    if t < 1.5:
        shadow(frame, W // 2, FEET)
        place(frame, art["bad"], W // 2, FEET, sx=1.0, sy=1.0, dx=shake(t, 0.3, amp=14))
        big_x(frame, W // 2, 1250, t - 0.3)
        headline(frame, "Your 3-year-old squats *better than you.*", y=250, size=140, alpha=clamp(t / 0.1))
    elif t < 4.0:
        lt = t - 1.5
        split(frame)
        pos = ease(lt / 1.0) if lt < 1.5 else 1 - ease((lt - 1.5) / 0.8)
        kid(frame, clips, 290, pos if clips[0] else 1.0, 0.85)
        shadow(frame, 790, FEET, 380)
        place(frame, fit(art["bad"], h=dad_h * 0.8, w=500), 790, FEET)
        headline(frame, "No coach. *No YouTube.*", y=250, size=130, alpha=ease(lt / 0.2))
        tag(frame, "KID", 290, 1760, LIME)
        tag(frame, "DAD", 790, 1760, RED)
    elif t < 8.0:
        lt = t - 4.0
        split(frame)
        kid(frame, clips, 290, 1.0, 0.85)
        shadow(frame, 790, FEET, 380)
        place(frame, fit(art["bad"], h=dad_h * 0.8, w=500), 790, FEET)
        for k, cue in enumerate(["Heels down", "Hips back", "Chest up"]):
            a = ease((lt - 0.3 - 0.8 * k) / 0.2)
            y = 520 + 120 * k
            headline_row(frame, cue, y, a)
        tag(frame, "3/3", 290, 1760, LIME, scale=pop((lt - 2.8) / 0.3))
        tag(frame, "0/3", 790, 1760, RED, scale=pop((lt - 3.0) / 0.3))
        headline(frame, "His form is *perfect.*", y=250, size=130, alpha=ease(lt / 0.2), max_lines=1)
    elif t < 15.0:
        lt = t - 8.0
        scene.dad(frame, lt)
        cues = ["Hold a weight *at your chest*", "Sit down *between your heels*", "Pause *2 sec* at the bottom"]
        i = min(int(lt / 2.2), 2)
        local = lt - 2.2 * i
        headline(frame, "The fix", y=230, size=90, alpha=ease(lt / 0.2), max_lines=1)
        ImageDraw.Draw(frame).text((W // 2, 360), f"{i + 1}/3", font=font("bold", 56),
                                   fill=(*LIME, int(255 * ease(local / 0.25))), anchor="mm")
        headline(frame, cues[i], y=410, size=104, alpha=ease(local / 0.25), max_lines=2)
        if lt > 3.0:
            m = fit(art["map"], h=640)
            p = pop((lt - 3.0) / 0.4)
            place(frame, m, W - 190, 1560, sx=p, sy=p)
            pill(frame, "Quads + core", W - 190, 1610, scale=p, size=44)
    elif t < 19.0:
        lt = t - 15.0
        rep_t = lt
        pos = rep_pos(rep_t)
        dad_rep(frame, clips, 320, pos, 0.82)
        kid(frame, clips, 820, pos if clips[0] else 1.0, 0.95)
        headline(frame, "Basically… *copy the kid.*", y=250, size=140, alpha=ease(lt / 0.2), max_lines=2)
        n = int(rep_t / 2.0)
        local = rep_t - 2.0 * n - 0.85
        if local > 0:
            pill(frame, "+10 XP", W // 2 + 20, 1000 - int(80 * ease(local / 0.8)), scale=pop(local / 0.25),
                 alpha=1 - clamp((local - 0.6) / 0.3))
    else:
        lt = t - 19.0
        pos = ease((lt - 2.1) / 0.8)          # squats at the end, which loops into the opening
        kid(frame, clips, W // 2, pos if clips[0] else 0.0, 1.2)
        y = headline(frame, "Send this to a dad whose kid *out-squats him*", y=240, size=120, alpha=ease(lt / 0.25))
        headline(frame, "Dad Mode · free beta · link in bio", y=y + 30, size=58, alpha=ease((lt - 0.8) / 0.3),
                 color=MUTED, max_lines=1)
    return frame.convert("RGB")


def kid(frame, clips, cx, pos, scale, art=None):
    """The toddler at depth pos (0 standing, 1 bottom). Runway's moderation refuses to animate the
    toddler, so without a clip he holds one still pose (never a 2-pose swap): bottom if pos > 0."""
    if clips[0]:
        place(frame, clip_at(clips[0], pos), cx, FEET + 50 * scale, sx=scale, sy=scale)
        return
    img = fit(KID_ART["bottom"], h=KID_H * 0.78 * scale) if pos > 0 else fit(KID_ART["top"], h=KID_H * scale)
    shadow(frame, cx, FEET, int(360 * scale))
    place(frame, img, cx, FEET)


KID_ART = {}


def dad_rep(frame, clips, cx, pos, scale):
    img = clip_at(clips[1], pos)
    place(frame, img, cx, FEET + 50 * scale, sx=scale, sy=scale)


def split(frame):
    ImageDraw.Draw(frame).line((W // 2 + 20, 860, W // 2 + 20, 1800), fill=(*MUTED, 90), width=4)


def tag(frame, text, cx, cy, color, scale=1.0):
    pill(frame, text, cx, cy, fill=color, ink=BG, scale=scale, size=52)


def headline_row(frame, cue, y, a):
    """One cue across the middle: ✓ under the kid, ✗ under the dad."""
    if a <= 0:
        return
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font("head", 84)
    d.text((W // 2 + 20, y), cue.upper(), font=f, fill=(*TEXT, 255), anchor="mm")
    d.line((90, y + 4, 112, y + 26, 150, y - 22), fill=(*LIME, 255), width=14)
    d.line((960, y - 20, 1004, y + 24), fill=(*RED, 255), width=14)
    d.line((960, y + 24, 1004, y - 20), fill=(*RED, 255), width=14)
    frame.alpha_composite(faded(layer, a))


def toddler_sound():
    hits = [whistle(0.0), buzzer(0.3), ding(1.5, 700, 0.12)]
    hits += [ding(4.3 + 0.8 * k, 1000 + 200 * k, 0.15) for k in range(3)]
    hits += [buzzer(7.0, 0.25, 0.12)]
    hits += [ding(8.0 + 2.2 * k, 880, 0.12) for k in range(3)]
    hits += [ding(15.85 + 2.0 * k, 1568, 0.16) for k in range(2)]
    hits += [ding(19.3, 1200, 0.12)]
    return "+".join(hits) + "+" + beat(start=1.5, end=21.5)


# ---------- synthesized sound ----------

def ding(at, hz, vol=0.15):
    return f"{vol}*sin(2*PI*{hz}*t)*exp(-9*(t-{at:.3f}))*gte(t,{at:.3f})"


def thud(at, vol=0.6):
    return f"{vol}*sin(2*PI*70*t)*exp(-14*(t-{at:.3f}))*gte(t,{at:.3f})"


def sweep(at, f0, f1, length, vol):
    k = (f1 - f0) / length
    return (f"{vol}*sin(2*PI*({f0}*(t-{at:.3f})+{k / 2:.1f}*(t-{at:.3f})*(t-{at:.3f})))"
            f"*between(t,{at:.3f},{at + length:.3f})")


def whistle(at, length=0.45, vol=0.22):
    return f"{vol}*sin(2*PI*2900*t+3*sin(2*PI*32*t))*between(t,{at:.3f},{at + length:.3f})"


def buzzer(at, length=0.5, vol=0.16):
    return f"{vol}*sgn(sin(2*PI*130*t))*between(t,{at:.3f},{at + length:.3f})"


def beat(start, end, bpm=120):
    p = 60 / bpm
    gate = f"between(t,{start},{end})"
    kick = f"0.45*sin(2*PI*(50+90*exp(-30*mod(t-{start},{p})))*mod(t-{start},{p}))*exp(-9*mod(t-{start},{p}))"
    hat = f"0.05*(random(0)*2-1)*exp(-70*mod(t-{start}+{p / 2},{p}))"
    return f"({kick}+{hat})*{gate}"


# ---------- build ----------

REELS = {
    "fined": {
        "length": 25.0,
        "caption": ("My fitness app fined me 25 XP for skipping leg day. And I'm the one who turned it on.\n\n"
                    "Hardcore Mode in Dad Mode: miss a planned session, lose 25 XP. Finish the whole week and the "
                    "150 XP bonus doubles to 300. It's optional, and it locks till Monday so you can't bail mid-week.\n\n"
                    "Would you turn it on? Yes or no 👇 Send this to the dad who \"forgets\" leg day.\n\n"
                    "Free iPhone beta on TestFlight. Link in bio.\n\n"
                    "#dadfitness #legday #fitdad #gamifiedfitness #dadlife"),
    },
    "toddler": {
        "length": 22.0,
        "caption": ("Toddlers: perfect squat. Dads: …working on it.\n\n"
                    "Heels down, hips back, chest up. You had it too, before 20 years of office chairs. The fix: hold "
                    "a weight at your chest, sit down between your heels, pause 2 seconds at the bottom. 3 sets of 10.\n\n"
                    "What's your kid better at than you? 👇\n\n"
                    "Free iPhone beta on TestFlight. Link in bio.\n\n"
                    "#dadfitness #squatform #gobletsquat #dadlife #fitdad"),
    },
}


def load_art(which):
    if which == "fined":
        return {"couch": fit(load("dad-couch-glare"), h=1000, w=1000), "smug": fit(load("dad-smug"), h=980),
                "point": fit(load("dad-point"), h=820)}
    return {"bad": fit(load("dad-bad-squat"), h=800, w=900), "kid_top": load("toddler-stand"),
            "kid_bottom": load("toddler-squat"), "dad_top": load("pose-goblet-squat-top"),
            "dad_bottom": load("pose-goblet-squat"), "map": load("muscle-front-squat-v4")}


def feathered(frame, box, edge=70):
    """Crop a region of a full clip frame with soft edges, so it sits on the Reel background."""
    img = frame.crop(box).convert("RGBA")
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rectangle((edge, edge, img.width - edge, img.height - 10), fill=255)
    img.putalpha(mask.filter(ImageFilter.GaussianBlur(edge // 2)))
    return img


KID_BOX = (W // 2 - 300, FEET - 780, W // 2 + 300, FEET + 50)
DAD_BOX = (W // 2 - 430, 1660 - 940, W // 2 + 430, 1660 + 50)


def rep_clips(scene):
    """Smooth Runway rep clips (standing -> bottom), cut out: (kid frames, dad frames)."""
    path = WORKOUT / "toddler-squat-rep.mp4"
    kid = [feathered(f, KID_BOX) for f in scene._clip(path)] if path.exists() else None
    dad = [feathered(f, DAD_BOX) for f in scene.clip]
    return kid, dad


def clip_at(frames, pos):
    return frames[round(clamp(pos) * (len(frames) - 1))]


def rep_pos(t, period=2.0):
    """Down 40%, hold 10%, up 40%, hold 10%."""
    phase = (t % period) / period
    return ease(phase / 0.4) if phase < 0.5 else 1 - ease((phase - 0.5) / 0.4)


KID_H = 700          # standing toddler height inside the rep clip


def write_kid_keyframes(scene, art):
    """First/last frames for the toddler rep clip: same background as the Reel, feet lined up."""
    import numpy as np
    top = fit(art["kid_top"], h=KID_H)
    bottom = fit(art["kid_bottom"], h=KID_H * 0.78)

    def floor_row(img, x):
        row = np.zeros(W + 400)
        a = np.asarray(img.getchannel("A").crop((0, img.height - 40, img.width, img.height))).max(0) > 128
        row[200 + x:200 + x + img.width] = a
        return row
    x_top = (W - top.width) // 2
    ref = floor_row(top, x_top)
    x0 = (W - bottom.width) // 2
    x_bottom = max(range(x0 - 150, x0 + 151), key=lambda x: (ref * floor_row(bottom, x)).sum())
    for name, img, x in (("first", top, x_top), ("last", bottom, x_bottom)):
        f = scene.bg.copy()
        shadow(f, W // 2, FEET, 360)
        f.alpha_composite(img, (x, FEET - img.height))
        f.convert("RGB").save(WORKOUT / f"toddler-squat-{name}.jpg", quality=92)
    print("Wrote toddler keyframes")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("reel", choices=sorted(REELS))
    parser.add_argument("--out")
    parser.add_argument("--publish-at")
    parser.add_argument("--preview", action="store_true", help="only write still frames")
    parser.add_argument("--keyframes", action="store_true",
                        help="toddler only: write toddler-squat-first/last.jpg for a Runway rep clip")
    args = parser.parse_args()
    spec = REELS[args.reel]
    out = Path(args.out or ROOT / "social" / "queue" / f"{dt.date.today()}-{args.reel}-hook")
    out.mkdir(parents=True, exist_ok=True)
    scene = Scene(json.loads((ROOT / "social" / "exercises" / "goblet-squat.json").read_text()))
    art = load_art(args.reel)
    if args.keyframes:
        write_kid_keyframes(scene, art)
        return
    if args.reel == "fined":
        phone = Phone()
        draw = lambda t: fined_frame(scene, phone, art, t)  # noqa: E731
        sound = fined_sound()
    else:
        clips = rep_clips(scene)
        KID_ART.update(top=art["kid_top"], bottom=art["kid_bottom"])
        draw = lambda t: toddler_frame(scene, art, t, clips)  # noqa: E731
        sound = toddler_sound()
    if args.preview:
        stops = {"fined": (0.2, 0.6, 1.2, 2.5, 5.5, 8.9, 11.5, 14.0, 15.6, 16.8, 18.0, 20.5, 23.5, 24.9),
                 "toddler": (0.2, 0.6, 2.0, 2.8, 6.5, 9.0, 13.0, 15.5, 16.0, 20.0, 21.8)}[args.reel]
        for t in stops:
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
    if args.publish_at:
        post["publish_at"] = args.publish_at
    (out / "post.json").write_text(json.dumps(post, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {out}/reel.mp4")


if __name__ == "__main__":
    main()
