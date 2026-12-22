#!/usr/bin/env python3
"""Reels and titled images from full painted scenes (the richer look, one new scene per post).

  python3 tools/social/make_scenes.py boss-laundry [--stills]   # Reel -> social/queue/<id>/
  python3 tools/social/make_scenes.py --image xmas-morning      # 1080x1350 titled image
  python3 tools/social/make_scenes.py --carousel nap-time       # numbered 1080x1350 slides

Boss-style scenes play a Runway clip with game overlays. Story scenes pan and zoom over the painting,
with drifting dust or snow, and can hand over to a clip. Music and effects are synthesized (no licences).
Scene art comes from make_art.py (engine "gpt2", 1536x1920).
"""
import argparse
import json
import random
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_hooks import clamp, ease, faded, pop, stamp  # noqa: E402
from make_music import track  # noqa: E402
from make_reel import FPS, H, LIME, ROOT, TEXT, W, font, wrap_words  # noqa: E402

ART = ROOT / "social" / "art" / "workout"
RED = (255, 77, 77)
BRAND = "Dad Mode · free beta · link in bio"
RATE = 44100

# clip Reels: hold the first frame, play the clip, hold the last frame.
# pan Reels: camera keys (time, centre x, centre y, zoom) over the 1536x1920 painting, and
# optionally a clip that takes over at "clip_at".
# "then" is a second clip that carries on from the first one's last frame. "music" names a track in make_music.py.
REELS = {
    "boss-laundry": {
        "music": "surf", "clip": "boss-laundry-clip", "start": 0.55, "hold": 2.0, "tail": 3.0, "impact": 1.6, "boss": "LAUNDRY · LVL 99",
        "text": [(0, 3.0, "Tonight's final boss: *the laundry*"), (5.5, 9, "Next boss: *folding it*")]},
    "boss-leftovers": {
        "music": "kitchen", "clip": "boss-leftovers-clip", "start": 0, "hold": 2.0, "tail": 3.0, "impact": 2.05, "boss": "LEFTOVERS · LVL 99",
        "text": [(0, 3.0, "Dec 27 boss fight: *the leftovers*"), (6.1, 9.9, "Which boss is *winning* at your house?")]},
    "level-up": {
        "music": "montage", "clip": "level-up-clip", "start": 0, "hold": 1.6, "tail": 3.4, "impact": 2.45, "stamp": "LEVEL 10",
        "text": [(0, 2.8, "One workout away from *Level 10*"), (6.1, 9.9, "What would *you* level up first?")]},
    "boss-snooze": {
        "clip": "boss-snooze-clip", "then": "boss-snooze-clip-2", "start": 0, "hold": 2.0, "tail": 3.0, "impact": 1.97, "crop": 1738,
        "boss": "SNOOZE · LVL 99", "music": "arcade",
        "text": [(0, 3.0, "5:30 AM boss fight:|*the snooze button*"), (6.5, 9.6, "Wait.|*Round two?*"),
                 (9.8, 13.1, "What time is|*your* alarm set for?")]},
    "boss-snow": {
        "clip": "boss-snow-clip", "then": "boss-snow-clip-2", "start": 0, "hold": 2.0, "tail": 3.0, "impact": 1.17, "crop": 1722, "sky": 650,
        "boss": "DRIVEWAY · LVL 50", "music": "epic",
        "text": [(0, 3.0, "January boss fight:|*the driveway*"), (6.6, 9.6, "The snow plow has|*entered the fight*"),
                 (9.8, 13.1, "Yes, shoveling|*counts as a workout*")]},
    "cookie-mission": {
        "scene": "cookie-mission", "clip": "cookie-mission-clip", "then": "cookie-mission-clip-2", "clip_at": 2.0, "title_y": 100, "brand_y": 1500,
        "length": 13.0, "dust": "gold", "music": "sneak", "quiet": [(3.6, 4.7)],
        "camera": [(0, 700, 960, 1.15), (2.0, 790, 960, 1.0), (13.0, 790, 960, 1.0)],
        "text": [(0, 2.2, "Dec 24, 11:58 PM.|*Operation Cookie.*"), (2.3, 5.6, "Stealth level:|*zero*"),
                 (5.9, 9.3, "The witness wants|*the whole plate*"), (9.5, 13.0, "How many did|*you* eat? Be honest.")]},
    "kid-press": {
        "scene": "kid-press", "clip": "kid-press-clip", "then": "kid-press-clip-2", "clip_at": 1.6, "title_y": 150,
        "length": 12.8, "dust": "gold", "music": "sunny",
        "camera": [(0, 790, 960, 1.1), (1.6, 790, 960, 1.0), (12.8, 790, 960, 1.0)],
        "text": [(0, 2.8, "My weights get|*heavier every year*"), (2.9, 5.7, "It's called|*progressive overload*"),
                 (5.9, 9.2, "New max:|*one very proud kid*"), (9.4, 12.8, "Tag a dad with|*growing weights*")]},
    "stroller-hill": {
        "scene": "stroller-hill", "clip": "stroller-hill-clip", "then": "stroller-hill-clip-2", "clip_at": 1.4, "title_y": 190,
        "length": 12.6, "dust": "gold", "music": "sprint",
        "camera": [(0, 690, 960, 1.1), (1.4, 690, 960, 1.0), (12.6, 690, 960, 1.0)],
        "text": [(0, 2.8, "He thinks it's a walk.|*It's sprints.*"), (2.9, 5.6, "My coach is 3|*and buckled in*"),
                 (5.8, 9.0, "Coach says|*one more lap*"), (9.2, 12.6, "Send this to|*a stroller athlete*")]},
    "dad-stats": {
        "scene": "dad-stats", "clip": "dad-stats-clip", "then": "dad-stats-clip-2", "clip_at": 1.8, "title_y": 190,
        "length": 13.4, "dust": "gold", "music": "awards",
        "camera": [(0, 768, 1000, 1.18), (1.8, 768, 960, 1.0), (13.4, 768, 960, 1.0)],
        "text": [(0, 1.9, "My 2026|*dad stats*"), (2.0, 3.9, "Coffees reheated:|*611*"), (4.0, 5.9, "Full nights of sleep:|*4*"),
                 (6.0, 8.2, "Laundry folded:|*loading...*"), (8.3, 10.3, "Showed up anyway:|*365*"), (10.4, 13.4, "What's *your*|top stat?")]},
    "nye-nine": {
        "scene": "nye-nine", "clip": "nye-nine-clip", "then": "nye-nine-clip-2", "clip_at": 1.8, "title_y": 190,
        "length": 13.0, "dust": "gold", "music": "party",
        "camera": [(0, 762, 960, 1.12), (1.8, 762, 960, 1.0), (13.0, 762, 960, 1.0)],
        "text": [(0, 2.4, "New Year's Eve,|*8:59 PM*"), (2.5, 5.7, "Only one of us|*will see midnight*"),
                 (5.9, 9.2, "Update:|*neither of us did*"), (9.4, 13.0, "Happy New Year from|*the 9 PM club*")]},
    "one-more-story": {
        "scene": "one-more-story", "clip": "one-more-story-clip", "then": "one-more-story-clip-2", "clip_at": 1.8, "title_y": 190,
        "length": 13.2, "dust": "gold", "music": "lullaby",
        "camera": [(0, 845, 960, 1.12), (1.8, 845, 960, 1.0), (13.2, 845, 960, 1.0)],
        "text": [(0, 2.6, "Bedtime.|*One more story.*"), (2.7, 5.6, "One more set,|*very quietly*"),
                 (5.9, 9.0, "Escape attempt:|*failed*"), (9.2, 13.2, "He'll be too big|for this *one day*")]},
    "garage-dawn": {
        "music": "sunrise", "scene": "garage-dawn", "clip": "garage-dawn-clip", "clip_at": 5.0, "title_y": 215, "length": 12.0, "dust": "gold", "notes": "warm",
        "camera": [(0, 900, 1060, 1.5), (2.8, 880, 1040, 1.42), (5.0, 540, 960, 1.0), (12, 540, 960, 1.0)],
        "text": [(0, 3.0, "5:42 AM. *Nobody's watching.*"), (3.2, 5.2, "Look again."),
                 (5.5, 8.4, "He won't remember your PR."), (8.5, 12, "He'll remember *you showed up.*")]},
    "crayon-hero": {
        "music": "cape", "scene": "crayon-hero", "length": 11.0, "dust": "gold", "notes": "warm",
        "camera": [(0, 1060, 1000, 1.25), (3.2, 1040, 1000, 1.3), (5.2, 440, 1000, 1.25), (7.6, 440, 1000, 1.3),
                   (9.2, 640, 960, 1.0), (11, 640, 960, 1.02)],
        "text": [(0, 3.2, "What you see: *4 lunches, 5 hours of sleep*"), (4.8, 7.6, "What *they* see."),
                 (8.2, 11, "Send this to a dad who *needs it*")]},
    "christmas-carry": {
        "music": "sleigh", "scene": "christmas-carry", "clip": "christmas-carry-clip", "clip_at": 2.0, "title_y": 190, "length": 9.5, "dust": "gold", "notes": "bells",
        "camera": [(0, 768, 960, 1.08), (2.0, 768, 960, 1.0), (9.5, 768, 960, 1.0)],
        "text": [(0, 2.0, "Christmas Eve workout:"), (2.0, 4.8, "Loaded carry. *3 kids, 1 staircase.*"),
                 (4.9, 7.2, "Rest 30 seconds. Then *build the bike.*"), (7.3, 9.5, "Tag a dad on *stair duty*")]},
}

IMAGES = {
    "nap-time-leg-day": ("legs-sheet", None), "backyard-boot-camp": ("bootcamp-sheet", None),
    "bootcamp-sergeant": ("bootcamp-sergeant", "My drill sergeant is *3 years old*"),
    "xmas-morning": ("xmas-morning", "Merry Christmas. *Some assembly required.*"),
    "quest-mountain": ("quest-mountain", "No resolutions. *Quests.*"),
    "mirror-legend": ("mirror-legend", "Level 1 dad. *Level 40 mindset.*"),
}

# story carousels: (scene, title or None for finished posters, line at the bottom or None)
CAROUSELS = {
    "nap-time": [
        ("nap-1-door", "Kid's asleep.|*You have 20 minutes.*", "Swipe quietly"),
        ("nap-2-squat", "Goblet squat *x 10.*|No grunting.", "Heels down · chest up"),
        ("nap-3-lunge", "Reverse lunge *x 8 each leg.*|Mind the duck.", "Step back · lower your knee softly"),
        ("nap-4-stepup", "Step-up *x 8 each leg.*|Don't wake the dog.", "Whole foot on the step"),
        ("nap-5-wallsit", "Wall sit, 30 seconds. *Was that a cry?*", "Back flat · knees at 90"),
        ("legs-sheet", None, "3 rounds · save it for the next nap")],
    "boot-camp": [
        ("bootcamp-sergeant", "My drill sergeant is *3 years old*", "Swipe for orders"),
        ("camp-2-wakeup", "He doesn't believe in *snooze buttons*", None),
        ("camp-3-crawl", "He builds the course. *I just survive it.*", None),
        ("camp-4-again", "I asked for a break. *He said \"again.\"*", None),
        ("camp-5-together", "Then he got down and *did it with me*", None),
        ("bootcamp-sheet", None, "4 rounds · save it for the weekend")],
    "quests": [
        ("quest-mountain", "No resolutions. *Quests.*", "Swipe to start"),
        ("quest-2-promise", "January:|*one giant promise*", None),
        ("quest-3-coatrack", "February:|*a very nice coat rack*", None),
        ("quest-4-smallwins", "So shrink it.|*3 small wins a week.*", None),
        ("quest-5-campfire", "Rough week?|*New quests on Monday.*", None),
        ("quest-6-ask", "What's your|*first quest* of 2027?", "Tell us in the comments")],
    "which-dad": [
        ("mirror-legend", "Level 1 dad. *Level 40 mindset.*", "Swipe to level up"),
        ("rank-2-rookie", "Level 1: *Rookie Dad.*|Stairs count as cardio.", None),
        ("rank-3-weekend", "Level 10: *Weekend Warrior.*|One trip. Always.", None),
        ("rank-4-grill", "Level 20: *Grill Master.*|Flips and presses.", None),
        ("rank-5-iron", "Level 30: *Iron Dad.*|Doubles as a playground.", None),
        ("rank-6-legend", "Level 40: *Dad Mode Legend.*|Which one are you?", "Comment your level")],
}


def title(frame, text, y, max_size=124, alpha=1.0, width=960):
    """Up to 2 balanced lines with a soft dark halo, readable over any painting."""
    if alpha <= 0:
        return
    size = max_size
    parts = text.upper().split("|")                       # "|" forces the line break
    while True:
        f = font("head", size)
        lines = [line for part in parts for line in wrap_words(part, f, width)]
        if len(lines) <= 2 or size <= 60:
            break
        size -= 4
    if len(lines) == 2 and len(parts) == 1:               # narrow the column so the lines balance
        w = width
        while len(wrap_words(text.upper(), f, w - 20)) == 2:
            w -= 20
        lines = wrap_words(text.upper(), f, w)
    box = Image.new("RGBA", (W, int(size * 1.0) * len(lines) + 120), (0, 0, 0, 0))
    halo = box.copy()
    d, e = ImageDraw.Draw(box), ImageDraw.Draw(halo)
    ty = 40
    for line in lines:
        space = f.getlength(" ")
        x = (W - sum(f.getlength(w) for w, _ in line) - space * (len(line) - 1)) / 2
        for word, lime in line:
            e.text((x, ty), word, font=f, fill=(0, 0, 0, 255), stroke_width=9, stroke_fill=(0, 0, 0, 255))
            d.text((x, ty), word, font=f, fill=(*(LIME if lime else TEXT), 255))
            x += f.getlength(word) + space
        ty += int(size * 0.96)
    halo = halo.filter(ImageFilter.GaussianBlur(11))
    halo.alpha_composite(box)
    frame.alpha_composite(faded(halo, alpha), (0, y - 40))


def slide(scene, words, line):
    frame = Image.open(ART / f"{scene}.png").convert("RGBA").resize((1080, 1350), Image.LANCZOS)
    if words:
        frame.alpha_composite(top_shade(150, 460).crop((0, 0, 1080, 1350)))
        title(frame, words, 62, max_size=112)
    if line:
        f = font("semi", 46)
        w = f.getlength(line.upper()) + 72
        pill = Image.new("RGBA", (1080, 1350), (0, 0, 0, 0))
        d = ImageDraw.Draw(pill)
        d.rounded_rectangle(((1080 - w) / 2, 1240, (1080 + w) / 2, 1312), radius=36, fill=(10, 14, 8, 225),
                            outline=(*LIME, 255), width=3)
        d.text((540, 1276), line.upper(), font=f, fill=(*TEXT, 255), anchor="mm")
        frame.alpha_composite(pill)
    return frame.convert("RGB")


def top_shade(strength=150, height=760):
    col = Image.new("L", (1, H), 0)
    for y in range(height):
        col.putpixel((0, y), int(strength * (1 - y / height) ** 1.3))
    shade = Image.new("RGBA", (W, H), (4, 6, 4, 255))
    shade.putalpha(col.resize((W, H)))
    return shade


def small_line(frame, text, y, alpha):
    if alpha > 0:
        layer = Image.new("RGBA", (W, 90), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((W // 2, 45), text.upper(), font=font("semi", 48), fill=(*TEXT, 255), anchor="mm",
                                   stroke_width=4, stroke_fill=(0, 0, 0, 200))
        frame.alpha_composite(faded(layer, alpha), (0, y))


class Dust:
    def __init__(self, kind):
        rnd = random.Random(7)
        self.kind = kind
        self.dots = [(rnd.random(), rnd.random(), rnd.uniform(0.3, 1), rnd.random()) for _ in range(60)]
        color = (255, 214, 140) if kind == "gold" else (235, 242, 255)
        self.sprites = []
        for r in (4, 7, 11):
            s = Image.new("RGBA", (r * 4, r * 4), (*color, 0))
            m = Image.new("L", s.size, 0)
            ImageDraw.Draw(m).ellipse((r, r, 3 * r, 3 * r), fill=170 if kind == "gold" else 210)
            s.putalpha(m.filter(ImageFilter.GaussianBlur(r * 0.5)))
            self.sprites.append(s)

    def draw(self, frame, t):
        for x, y, z, p in self.dots:
            speed = -0.02 if self.kind == "gold" else 0.09
            yy = ((y + speed * z * t) % 1) * H
            xx = ((x + 0.015 * np.sin(t * 0.8 + p * 6.3)) % 1) * W
            s = self.sprites[min(2, int(z * 3))]
            frame.alpha_composite(s, (int(min(xx, W - s.width)), int(min(yy, H - s.height))))


def camera(img, keys, t):
    for (t0, *a), (t1, *b) in zip(keys, keys[1:]):
        if t <= t1:
            k = clamp((t - t0) / (t1 - t0))
            k = k * k * (3 - 2 * k)
            break
    cx, cy, z = (p + (q - p) * k for p, q in zip(a, b))
    h = img.height / z
    w = h * W / H
    x = min(max(cx - w / 2, 0), img.width - w)
    y = min(max(cy - h / 2, 0), img.height - h)
    return img.resize((W, H), Image.BICUBIC, box=(x, y, x + w, y + h))


def text_alpha(t, a, b, length):
    return (1.0 if a == 0 else ease((t - a) / 0.25)) * (1.0 if b >= length else clamp((b - t) / 0.2))


def boss_bar(frame, name, frac, alpha):
    if alpha <= 0:
        return
    layer = Image.new("RGBA", (W, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((160, 28), name, font=font("semi", 46), fill=(*TEXT, 255), anchor="lm")
    d.rounded_rectangle((156, 58, W - 156, 98), radius=12, fill=(20, 14, 14, 230), outline=(*TEXT, 220), width=4)
    if frac > 0.02:
        d.rounded_rectangle((164, 66, 164 + (W - 328) * frac, 90), radius=8, fill=(*RED, 255))
    frame.alpha_composite(faded(layer, alpha), (0, 560))


def smooth_sky(img, rows):
    """Paint over a seam near the top with a soft stretch of the sky just below it."""
    strip = img.crop((0, rows, W, rows + 60)).resize((W // 8, 8), Image.BOX).resize((9, 1), Image.BOX)
    ramp = Image.new("L", (1, rows))
    ramp.putdata([min(255, (rows - y) * 255 // 180) for y in range(rows)])
    img = img.copy()
    img.paste(strip.resize((W, rows), Image.BICUBIC), (0, 0), ramp.resize((W, rows)))
    return img


def load_clip(name, start=0, crop=H, sky=0):
    """Frames of a clip. "crop" keeps only the top rows (and the matching middle columns), scaled back up.
    "sky" smooths that many rows at the top."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(ART / f"{name}.mp4"),
                          "-vf", f"fps={FPS},scale={W}:{H},crop={crop * W // H // 2 * 2}:{crop}:(iw-ow)/2:0,scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    size = W * H * 3
    def get(i):
        img = Image.frombuffer("RGB", (W, H), raw[i * size:(i + 1) * size])
        return smooth_sky(img, sky) if sky else img
    return len(raw) // size, get


def load_clips(spec):
    """The scene's clip, followed by its "then" clip, which starts on the first one's last frame."""
    n, get = load_clip(spec["clip"], spec.get("start", 0), spec.get("crop", H), spec.get("sky", 0))
    if not spec.get("then"):
        return n, get
    m, more = load_clip(spec["then"])

    def frame(i):
        if i < n:
            return get(i)
        k = i - n + 1
        return Image.blend(get(n - 1), more(k), k / 5) if k < 5 else more(k)
    return n + m - 1, frame


def clip_reel(spec):
    n, get = load_clips(spec)
    hold, play = spec["hold"], n / FPS
    length = hold + play + spec["tail"]
    hit = hold + spec["impact"] - spec["start"]
    shade = top_shade(110)
    stamp_end = min([hold + play + 0.05] + [a - 0.05 for a, _, _ in spec["text"] if a > hit])

    def draw(t):
        i = int(round((t - hold) * FPS))
        img = get(min(max(i, 0), n - 1))
        if t < hold or t > hold + play:                    # slow push while the picture holds
            k = 0.05 * (1 - t / hold) if t < hold else 0.05 * ease((t - hold - play) / spec["tail"])
            m = W * k / 2
            img = img.resize((W, H), Image.BICUBIC, box=(m, m * H / W, W - m, H - m * H / W))
        frame = img.convert("RGBA")
        frame.alpha_composite(shade)
        for a, b, words in spec["text"]:
            if a <= t < b or (b >= length and t >= a):
                title(frame, words, 270, alpha=text_alpha(t, a, b, length))
        if spec.get("boss"):
            boss_bar(frame, spec["boss"], 1 - ease((t - hit) / 0.5), min(1.0, clamp((hit + 1.3 - t) / 0.3)))
            if hit + 1.2 < t < stamp_end:
                stamp(frame, "BOSS DEFEATED", W // 2, 420, t - hit - 1.2, color=LIME, size=130, angle=-5)
        elif hit + 0.8 < t < hold + play + 0.45:
            stamp(frame, spec["stamp"], W // 2, 430, t - hit - 0.8, color=LIME, size=190, angle=-5)
        small_line(frame, BRAND, 540, ease((t - hold - play - 1.0) / 0.3))
        return frame.convert("RGB")
    return draw, length, hit


def pan_reel(spec):
    img = Image.open(ART / f"{spec['scene']}.png").convert("RGB")
    shade, dust, length = top_shade(), Dust(spec["dust"]), spec["length"]
    n, get = load_clips(spec) if spec.get("clip") else (0, None)

    def picture(t):
        """The camera move over the painting, then the clip that starts on the same framing, then its last frame."""
        at = spec.get("clip_at", length)
        if not n or t < at:
            return camera(img, spec["camera"], t)
        i = int((t - at) * FPS)
        frame = get(min(i, n - 1))
        if i >= n:
            m = W * 0.03 * ease((i - n) / FPS / (length - at - n / FPS)) / 2
            frame = frame.resize((W, H), Image.BICUBIC, box=(m, m * H / W, W - m, H - m * H / W))
        return Image.blend(camera(img, spec["camera"], t), frame, (i + 1) / 6) if i < 5 else frame

    def draw(t):
        frame = picture(t).convert("RGBA")
        dust.draw(frame, t)
        frame.alpha_composite(shade)
        for a, b, words in spec["text"]:
            if a <= t < b or (b >= length and t >= a):
                title(frame, words, spec.get("title_y", 270), alpha=text_alpha(t, a, b, length))
        small_line(frame, BRAND, spec.get("brand_y", spec.get("title_y", 270) + 255), ease((t - length + 1.9) / 0.3))
        return frame.convert("RGB")
    return draw, length


# ---------- sound ----------

def tone(buf, at, hz, vol, decay, harmonics=(1, .35, .12)):
    i = int(at * RATE)
    if i >= len(buf):
        return
    t = np.arange(min(len(buf) - i, int(RATE * 5 / decay))) / RATE
    wave_ = sum(h * np.sin(2 * np.pi * hz * (k + 1) * t) for k, h in enumerate(harmonics))
    buf[i:i + len(t)] += vol * wave_ * np.exp(-decay * t) * np.minimum(1, t / 0.006)


def soft_music(length, kind):
    """A slow arpeggio over a warm pad: piano-like for 'warm', high and glassy for 'bells'."""
    buf = np.zeros(int(length * RATE))
    chords = [(261.6, 329.6, 392.0, 493.9), (220.0, 261.6, 329.6, 392.0), (174.6, 220.0, 261.6, 329.6),
              (196.0, 246.9, 293.7, 392.0)]
    step, t, i = 0.36, 0.0, 0
    up = 2 if kind == "bells" else 1
    while t < length:
        c = chords[(i // 8) % 4]
        tone(buf, t, c[(0, 1, 2, 3, 2, 1, 3, 2)[i % 8]] * up, 0.10, 2.2)
        if i % 8 == 0:
            tone(buf, t, c[0] / 2, 0.16, 0.9)
            for hz in c[:3]:
                tone(buf, t, hz, 0.03, 0.7, (1, .1))
        t, i = t + step, i + 1
    fade = int(RATE * 0.8)
    buf[-fade:] *= np.linspace(1, 0, fade)
    return buf


def clip_sound(clip, start=0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(ART / f"{clip}.mp4"), "-ac", "1", "-ar", str(RATE),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16) / 32768


def boss_track(spec, length, hit):
    """The Reel's own track, dropping out for the big hit, under the clips' sound effects."""
    buf = 0.55 * track(spec["music"], length, [(hit - 0.3, hit + 1.0)])
    for k, hz in enumerate((523, 659, 784, 1047)):         # victory jingle
        tone(buf, hit + 1.2 + 0.11 * k, hz, 0.13, 5)
    first = clip_sound(spec["clip"], spec["start"])
    at = int(spec["hold"] * RATE)
    for fx in [first] + ([clip_sound(spec["then"])] if spec.get("then") else []):
        fx = fx[:len(buf) - at]
        buf[at:at + len(fx)] += 0.8 * fx
        at += len(first)
    return buf


def game_music(length, hit, clip, start, hold):
    buf = np.zeros(int(length * RATE))
    rnd = np.random.default_rng(3)
    beat, t, i = 0.25, 0.0, 0
    bass = (55, 55, 65.4, 49)
    while t < length - 0.3:
        if t < hit - 0.3 or t > hit + 1.0:                 # drop out around the big hit
            tone(buf, t, bass[(i // 8) % 4] * (2 if i % 4 == 2 else 1), 0.14, 7, (1, .6, .4, .3))
            if i % 4 == 0:
                tone(buf, t, 52, 0.4, 16, (1,))
            k = int(t * RATE)
            m = int(0.04 * RATE)
            buf[k:k + m] += 0.03 * rnd.standard_normal(m) * np.exp(-np.arange(m) / 400)
        t, i = t + beat, i + 1
    for k, hz in enumerate((523, 659, 784, 1047)):         # victory jingle
        tone(buf, hit + 1.2 + 0.11 * k, hz, 0.13, 5)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(clip), "-ac", "1", "-ar", str(RATE),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    fx = np.frombuffer(raw, np.int16) / 32768              # the clip's own whoosh and impact
    i = int(hold * RATE)
    fx = fx[:len(buf) - i]
    buf[i:i + len(fx)] += 0.8 * fx
    return buf


def write_wav(path, buf):
    peak = max(0.01, np.abs(buf).max())
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((buf / peak * 0.85 * 32767).astype(np.int16).tobytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("id", choices=sorted({*REELS, *IMAGES, *CAROUSELS}))
    parser.add_argument("--image", action="store_true")
    parser.add_argument("--carousel", action="store_true")
    parser.add_argument("--stills", action="store_true", help="only write a contact sheet")
    parser.add_argument("--out")
    args = parser.parse_args()
    out = Path(args.out or ROOT / "social" / "queue" / f"scene-{args.id}")
    out.mkdir(parents=True, exist_ok=True)
    if args.carousel:
        for i, parts in enumerate(CAROUSELS[args.id], 1):
            slide(*parts).save(out / f"slide-{i}.jpg", quality=93)
        return
    if args.image:
        name, words = IMAGES[args.id]
        frame = Image.open(ART / f"{name}.png").convert("RGBA").resize((1080, 1350), Image.LANCZOS)
        if words:
            frame.alpha_composite(top_shade(130, 420).crop((0, 0, 1080, 1350)))
            title(frame, words, 62)
        frame.convert("RGB").save(out / "image.jpg", quality=93)
        return
    spec = REELS[args.id]
    if "hold" in spec:
        draw, length, hit = clip_reel(spec)
    else:
        draw, length = pan_reel(spec)
    if args.stills:
        sheet = Image.new("RGB", (270 * 8, 480))
        for i in range(8):
            sheet.paste(draw(0.05 + i * (length - 0.2) / 7).resize((270, 480)), (270 * i, 0))
        sheet.save(out / "sheet.jpg", quality=88)
        return
    silent, wav = out / "silent.mp4", out / "sound.wav"
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                             "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    for i in range(int(length * FPS)):
        f = draw(i / FPS)
        if i == FPS:
            f.save(out / "cover.jpg", quality=92)
        proc.stdin.write(f.tobytes())
    proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    if "music" in spec:
        sound = boss_track(spec, length, hit) if "hold" in spec else track(spec["music"], length, spec.get("quiet", ()))
    elif "hold" in spec:
        sound = game_music(length, hit, ART / f"{spec['clip']}.mp4", spec["start"], spec["hold"])
    else:
        sound = soft_music(length, spec["notes"])
    write_wav(wav, sound)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "44100", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out / "reel.mp4")], check=True)
    silent.unlink()
    wav.unlink()
    print(json.dumps({"id": args.id, "seconds": round(length, 2)}))


if __name__ == "__main__":
    main()
