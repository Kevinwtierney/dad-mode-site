#!/usr/bin/env python3
"""Smooth, full-screen versions of The Couch and One More Game, keeping the original voice and music.

  python3 tools/social/smooth_remake.py <couch|game> <original.mp4> <out.mp4>

Clips come from social/art-jobs/couch-game-clips.json. The app recording in The Couch is taken
from the original video.
"""
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

from make_reel import FPS, H, LIME, W
from make_scenes import load_clip, small_line, text_alpha, title, top_shade

APP_BOX = (52, 570, 988, 1506)       # where the app recording sits in the original frame
# (from, to, clip or "app")
SHOTS = {
    "couch": [(0, 3.6, "couch-1-clip"), (3.6, 7.6, "app"), (7.6, 12.0, "couch-2-clip")],
    "game": [(0, 3.2, "game-1-clip"), (3.2, 6.8, "game-2-clip"), (6.8, 10.0, "game-3-clip")],
}
TEXT = {
    "couch": [(0, 2.67, "If I sit down,|*it's over.*"), (2.67, 3.6, "*Yep.*"), (3.6, 7.6, "Only got|*15 minutes?*"),
              (7.6, 12.0, "Okay.|*Fifteen.*")],
    "game": [(0, 3.2, "One more|*game, Dad?*"), (3.2, 6.8, "*Rematch*"), (6.8, 10.0, "That's what I'm|*training for.*")],
}
LOW_TITLE = {"couch": 7.6}           # from here the dad stands up into the usual title spot, so the title moves down
# Parts of a clip to play in order: (from, to, zoom). The phone turns into a dumbbell and a second one pops up
# in couch-2-clip, so the shot starts after the first
# and cuts closer over the second. The whole rise stays wide. The curl plays forward, then backward: two reps.
PARTS = {"couch-2-clip": [(0.8, 1.95, 1), (2.25, 3.88, 1.25), (3.88, 2.25, 1.25)]}
LINES = {"couch": (9.9, 'DM "BETA" to try it'), "game": None}


def original_frames(path, a, b):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(b - a), "-i", path, "-vf", f"fps={FPS}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    size = W * H * 3
    return len(raw) // size, lambda i: Image.frombuffer("RGB", (W, H), raw[i * size:(i + 1) * size])


def play(clip):
    """Frame getter for a clip, following PARTS if it has any."""
    n, raw = load_clip(clip)
    order = [(i, z) for a, b, z in PARTS.get(clip, [(0, n / FPS, 1)]) for i in range(round(a * FPS), min(n, round(b * FPS)), 1 if b > a else -1)]

    def frame(k):
        k = min(k, len(order) - 1)
        i, z = order[k]
        img = raw(i)
        if z != 1:
            w, h = W / z, H / z
            img = img.resize((W, H), Image.LANCZOS, box=((W - w) / 2, (H - h) * 0.25, (W + w) / 2, (H - h) * 0.25 + h))
        return img
    return frame


def app_shot(path, a, b, behind):
    """The app recording as a rounded card over a dim, blurred room."""
    n, get = original_frames(path, a, b)
    room = behind.resize((W // 8, H // 8)).filter(ImageFilter.GaussianBlur(5)).resize((W, H), Image.BICUBIC)
    room = Image.blend(room, Image.new("RGB", (W, H), (6, 8, 5)), 0.45)
    side, x, y = 980, 50, 580
    mask = Image.new("L", (side, side), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side - 1, side - 1), radius=54, fill=255)
    ImageDraw.Draw(room).rounded_rectangle((x - 5, y - 5, x + side + 4, y + side + 4), radius=59, fill=LIME)

    def frame(i):
        out = room.copy()
        out.paste(get(min(i, n - 1)).crop(APP_BOX).resize((side, side), Image.LANCZOS), (x, y), mask)
        return out
    return frame


def main():
    which, original, out = sys.argv[1:4]
    length = SHOTS[which][-1][1]
    shots, last = [], None
    for a, b, clip in SHOTS[which]:
        if clip == "app":
            get = app_shot(original, a, b, last)
        else:
            get = play(clip)
            last = get(int((b - a) * FPS) - 1)
        shots.append((a, b, get))
    shade = top_shade(110)
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                             "-i", "-", "-i", original, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium",
                             "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for k in range(round(length * FPS)):
        t = k / FPS
        a, _, get = next(s for s in shots if t < s[1] - 1e-6)
        frame = get(round((t - a) * FPS)).convert("RGBA")
        frame.alpha_composite(shade)
        for s, e, words in TEXT[which]:
            if s <= t < e:
                title(frame, words, 1220 if s >= LOW_TITLE.get(which, length) else 270, alpha=text_alpha(t, s, e, length))
        if LINES[which]:
            at, line = LINES[which]
            small_line(frame, line, 1470, min(1.0, max(0.0, (t - at) / 0.3)))
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")


if __name__ == "__main__":
    main()
