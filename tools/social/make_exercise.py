#!/usr/bin/env python3
"""Make a free exercise Reel: the full-body dad does reps with form cues, then his muscle map
lights up the muscles the move works, then the Dad Mode end card. Drawn in code, no credits.

    python3 tools/social/make_exercise.py social/exercises/goblet-squat.json

Art comes from social/art/workout/ (made by make_art.py). Writes social/queue/<date>-<id>/
with reel.mp4, cover.jpg and post.json, like make_reel.py.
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
from make_reel import (BG, FPS, H, LIME, MUTED, ROOT, TEXT, W, draw_lines, end_card, font,  # noqa: E402
                       glow_background, wrap_words)

WORKOUT = ROOT / "social" / "art" / "workout"
HOOK_END, CUES_END, MAP_END, DOSE_END = 2.6, 8.2, 13.0, 15.4   # seconds
REP = 2.2            # seconds per rep
END_CARD = 2.5
DAD_H = 860          # height of the standing dad in the frame
FEET_Y = 1660


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def pop(x):
    x = min(max(x, 0.0), 1.0)
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2 if x < 1 else 1.0


def load(name):
    img = Image.open(WORKOUT / f"{name}.png").convert("RGBA")
    return img.crop(img.getchannel("A").getbbox())


class Scene:
    def __init__(self, ex):
        self.ex = ex
        self.bg = glow_background(cy=int(H * 0.62), radius=820, strength=0.20).convert("RGBA")
        top = load(ex["top"])
        scale = min(DAD_H / top.height, 960 / top.width)
        self.top = top.resize((round(top.width * scale), round(top.height * scale)), Image.LANCZOS)
        bottom = load(ex["bottom"])
        s2 = scale * ex.get("bottom_scale", 1.0) * 1024 / max(1, 1024)
        self.bottom = bottom.resize((round(bottom.width * s2), round(bottom.height * s2)), Image.LANCZOS)
        maps = []
        for key in ("front", "back"):
            m = load(ex["muscles"][key])
            ms = 900 / m.height
            maps.append(m.resize((round(m.width * ms), 900), Image.LANCZOS))
        self.maps = maps
        self.shadow = self._shadow()
        self.clip = self._clip(WORKOUT / f"{ex['id']}-rep.mp4")

    def _clip(self, path, samples=28):
        """Frames of the Runway rep clip as one smooth move from standing to the bottom.

        Video models sometimes dip, come back up a little, then go all the way down. So each
        frame gets a depth (how far the top of the dad has dropped), and for evenly spaced depths
        the frame closest to it is used, so the rep only ever moves one way."""
        if not path.exists():
            return None
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={W}:{H}", "-f", "rawvideo",
                              "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        size = W * H * 3
        n = len(raw) // size

        def top_edge(i):
            im = Image.frombytes("RGB", (W, H), raw[i * size:(i + 1) * size]).resize((270, 480))
            px = im.load()
            for y in range(200, 480):
                if sum(1 for x in range(20, 250, 2) if sum(px[x, y]) > 330 or px[x, y][0] > 150) > 3:
                    return y
            return 480

        depth = [top_edge(i) for i in range(n)]
        lo, hi = depth[0], max(depth)
        picks = []
        for k in range(samples):
            target = lo + (hi - lo) * k / (samples - 1)
            best = min(range(n), key=lambda i: (abs(depth[i] - target), -i))
            picks.append(best)
        frames = [Image.frombytes("RGB", (W, H), raw[i * size:(i + 1) * size]) for i in picks]
        return [self._steady(f, frames[0]).convert("RGBA") for f in frames]

    @staticmethod
    def _steady(frame, ref):
        """Undo camera drift: line the hands and feet on the floor up with the first frame."""
        import numpy as np
        band = (0, FEET_Y - 60, W, FEET_Y + 20)
        a = np.asarray(ref.crop(band).convert("L").resize((W // 2, 40)), np.float32)
        b = np.asarray(frame.crop(band).convert("L").resize((W // 2, 40)), np.float32)
        best = (np.abs(a - b)[:, 40:-40].mean(), 0)
        for dx in range(-40, 41):
            d = np.abs(a - np.roll(b, dx, 1))[:, 40:-40].mean()
            if d < best[0]:
                best = (d, dx)
        dx = best[1] * 2
        if not dx:
            return frame
        out = ref.copy()
        out.paste(frame, (dx, 0))
        return out

    def _shadow(self):
        sh = Image.new("RGBA", (520, 70), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse((0, 0, 519, 69), fill=(0, 0, 0, 150))
        return sh.filter(ImageFilter.GaussianBlur(14))

    def headline(self, frame, text, y, size=132, alpha=1.0, sub=None):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        while size > 70:
            f = font("head", size)
            lines = wrap_words(text.upper(), f, 940)
            if len(lines) <= 2:
                break
            size -= 8
        y2 = draw_lines(d, lines, f, y, int(size * 0.95))
        if sub:
            sf = font("bold", 58)
            draw_lines(d, wrap_words(sub, sf, 920), sf, y2 + 24, 66, color=MUTED)
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * alpha)))
        frame.alpha_composite(layer)

    def dad(self, frame, t, alpha=1.0):
        # Down for 40% of a rep, hold 10%, up 40%, hold 10%. Swap poses at the bottom half.
        phase = (t % REP) / REP
        if self.clip:
            # The clip has its own easing: play it down, hold, play it back up, hold.
            pos = ease(phase / 0.4) if phase < 0.5 else 1 - ease((phase - 0.5) / 0.4)
            img = self.clip[round(pos * (len(self.clip) - 1))]
            if alpha < 1:
                frame.alpha_composite(Image.blend(frame, img, alpha))
            else:
                frame.alpha_composite(img)
            return int(t // REP) + 1, pos
        depth = ease(phase / 0.4) if phase < 0.4 else 1.0 if phase < 0.5 else 1 - ease((phase - 0.5) / 0.4) if phase < 0.9 else 0.0
        img = self.bottom if depth > 0.5 else self.top
        # A little squash so the swap reads as motion.
        k = 1 - 0.06 * math.sin(math.pi * depth)
        img = img.resize((img.width, max(1, round(img.height * k))), Image.BILINEAR)
        if alpha < 1:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda a: int(a * alpha)))
        frame.alpha_composite(self.shadow, ((W - 520) // 2, FEET_Y - 38))
        frame.alpha_composite(img, ((W - img.width) // 2, FEET_Y - img.height))
        return int(t // REP) + 1, depth

    def chip(self, frame, text, x, y, alpha=1.0, scale=1.0):
        scale = max(scale, 0.05)
        f = font("semi", max(1, round(52 * scale)))
        w = int(f.getlength(text.upper())) + round(56 * scale)
        h = round(84 * scale)
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=(*LIME, 255))
        d.text((w // 2, h // 2), text.upper(), font=f, fill=(*BG, 255), anchor="mm")
        if alpha < 1:
            layer.putalpha(layer.getchannel("A").point(lambda a: int(a * alpha)))
        frame.alpha_composite(layer, (int(x - w / 2), int(y - h / 2)))

    def frame(self, t):
        ex = self.ex
        frame = self.bg.copy()
        if t < CUES_END:
            fade_out = 1 - ease((t - (CUES_END - 0.3)) / 0.3)
            rep, _ = self.dad(frame, t, alpha=fade_out)
            if t < HOOK_END:
                self.headline(frame, ex["hook"], 300, size=150, alpha=ease(t / 0.25))
            else:
                n = len(ex["cues"])
                span = (CUES_END - HOOK_END) / n
                i = min(int((t - HOOK_END) / span), n - 1)
                local = t - HOOK_END - i * span
                self.headline(frame, ex["name"], 250, size=96, alpha=fade_out)
                a = ease(local / 0.25) * (1 - ease((local - span + 0.2) / 0.2)) * fade_out
                ImageDraw.Draw(frame).text((W // 2, 430), f"{i + 1}/{n}", font=font("bold", 56),
                                           fill=(*LIME, int(255 * a)), anchor="mm")
                self.headline(frame, ex["cues"][i], 480, size=104, alpha=a)
            self.chip(frame, f"Rep {rep}", W - 200, 980, alpha=fade_out, scale=0.9)
        elif t < MAP_END:
            local = t - CUES_END
            self.headline(frame, "What it *works*", 250, size=130, alpha=ease(local / 0.3))
            for k, img in enumerate(self.maps):
                p = pop((local - 0.15 - 0.25 * k) / 0.5)
                if p <= 0:
                    continue
                s = 0.9 * p
                im = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BILINEAR)
                cx = W // 2 + (-250 if k == 0 else 250)
                frame.alpha_composite(im, (cx - im.width // 2, 1170 - im.height // 2))
            labels = ex["muscles"]["labels"]
            f = font("semi", 52)
            widths = [f.getlength(l.upper()) + 56 for l in labels]
            x = (W - sum(widths) - 24 * (len(labels) - 1)) / 2
            for k, label in enumerate(labels):
                p = pop((local - 1.4 - 0.45 * k) / 0.45)
                if p > 0:
                    self.chip(frame, label, x + widths[k] / 2, 450, scale=p)
                x += widths[k] + 24
        else:
            local = t - MAP_END
            rep, _ = self.dad(frame, t, alpha=ease(local / 0.3))
            self.headline(frame, ex["dose"], 300, size=170, alpha=ease(local / 0.3), sub=ex.get("dose_sub"))
        return frame.convert("RGB")


def ticks(ex):
    """A soft click at the bottom of every rep while the dad is squatting, and a ding per muscle chip."""
    parts = []
    t = REP * 0.45
    while t < CUES_END:
        parts.append(f"0.25*sin(2*PI*1800*t)*exp(-60*(t-{t:.3f}))*gte(t,{t:.3f})")
        t += REP
    for k in range(len(ex["muscles"]["labels"])):
        s = CUES_END + 1.4 + 0.45 * k
        parts.append(f"0.18*sin(2*PI*{880 + 220 * k}*t)*exp(-9*(t-{s:.3f}))*gte(t,{s:.3f})")
    return "+".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exercise")
    parser.add_argument("--out")
    parser.add_argument("--publish-at")
    parser.add_argument("--keyframes", action="store_true",
                        help="write the first/last frames for a Runway rep clip to social/art/workout/")
    parser.add_argument("--preview", action="store_true", help="only write a few still frames")
    args = parser.parse_args()
    ex = json.loads(Path(args.exercise).read_text())
    out = Path(args.out or ROOT / "social" / "queue" / f"{dt.date.today()}-{ex['id']}")
    out.mkdir(parents=True, exist_ok=True)
    scene = Scene(ex)
    if args.keyframes:
        import numpy as np

        def floor_row(img, x):
            """Where the figure touches the floor (bottom 40 px), as a 0/1 row across the frame."""
            row = np.zeros(W + 400)
            a = np.asarray(img.getchannel("A").crop((0, img.height - 40, img.width, img.height))).max(0) > 128
            row[200 + x:200 + x + img.width] = a
            return row
        x_top = (W - scene.top.width) // 2
        ref_row = floor_row(scene.top, x_top)
        x0 = (W - scene.bottom.width) // 2
        bottom_x = max(range(x0 - 150, x0 + 151), key=lambda x: (ref_row * floor_row(scene.bottom, x)).sum())
        for name, img in (("first", scene.top), ("last", scene.bottom)):
            f = scene.bg.copy()
            f.alpha_composite(scene.shadow, ((W - 520) // 2, FEET_Y - 38))
            x = x_top if img is scene.top else bottom_x
            f.alpha_composite(img, (x, FEET_Y - img.height))
            f.convert("RGB").save(WORKOUT / f"{ex['id']}-{name}.jpg", quality=92)
        print("Wrote keyframes")
        return
    if args.preview:
        for t in (1.0, 3.2, 5.0, 7.0, 9.5, 11.8, 14.0):
            scene.frame(t).save(out / f"still-{t:04.1f}.jpg", quality=88)
        end_card(ex["end"]["title"], ex["end"]["line"]).save(out / "still-end.jpg", quality=88)
        return
    silent = out / "silent.mp4"
    n = int(DOSE_END * FPS)
    end = end_card(ex["end"]["title"], ex["end"]["line"]).tobytes()
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                             "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    for i in range(n):
        f = scene.frame(i / FPS)
        if i == int(1.0 * FPS):
            f.save(out / "cover.jpg", quality=92)
        proc.stdin.write(f.tobytes())
    for _ in range(int(END_CARD * FPS)):
        proc.stdin.write(end)
    proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    total = DOSE_END + END_CARD
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-f", "lavfi", "-i",
                    f"aevalsrc='{ticks(ex)}':s=44100:d={total}", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", str(out / "reel.mp4")], check=True)
    silent.unlink()
    post = {"type": "reel", "caption": ex["caption"], "media": ["reel.mp4"], "cover": "cover.jpg"}
    if args.publish_at:
        post["publish_at"] = args.publish_at
    (out / "post.json").write_text(json.dumps(post, indent=2) + "\n")
    print(f"Wrote {out}/reel.mp4")


if __name__ == "__main__":
    main()
