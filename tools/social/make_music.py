#!/usr/bin/env python3
"""Original background tracks for the Reels, written as notes and synthesized here (no licences).

  python3 tools/social/make_music.py <track> [--seconds 13] [--out track.wav]

Each track has its own tempo, key, instruments and tune. track(name, length) returns a mono array.
"""
import argparse
import wave

import numpy as np

RATE = 44100
KEYS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}


def hz(note):
    """'c4', 'f#3', 'bb5' -> frequency."""
    n = KEYS[note[0]] + note.count("#") - note[1:].count("b") + 12 * (int(note[-1]) + 1)
    return 440 * 2 ** ((n - 69) / 12)


# ---------- instruments: (frequency, seconds held) -> samples ----------

def env(n, attack, decay):
    t = np.arange(n) / RATE
    return np.minimum(1, t / attack) * np.exp(-decay * t)


def held(n, attack=0.02, release=0.08):
    e = np.ones(n)
    a, r = min(n // 2, int(attack * RATE)), min(n // 2, int(release * RATE))
    e[:a] = np.linspace(0, 1, a)
    e[n - r:] = np.linspace(1, 0, r)
    return e


def partials(f, n, amps, detune=0.0):
    t = np.arange(n) / RATE
    return sum(a * np.sin(2 * np.pi * f * (1 + detune) * (k + 1) * t)
               for k, a in enumerate(amps) if f * (k + 1) < 9000)


def pluck(f, d):                                           # short string, like pizzicato
    n = int(RATE * 0.35)
    return partials(f, n, (1, .5, .25, .12, .06)) * env(n, .003, 13)


def uke(f, d):                                             # Karplus-Strong string
    n, p = int(RATE * 0.9), int(RATE / f)
    out = np.zeros(n)
    ring = np.random.default_rng(p).uniform(-1, 1, p)
    ring = (ring + np.roll(ring, 1) + np.roll(ring, 2)) / 3
    for i in range(0, n, p):
        m = min(p, n - i)
        out[i:i + m] = ring[:m]
        ring = 0.994 * (ring + np.roll(ring, -1)) / 2
    return 1.6 * out * env(n, .002, 2.5)


def square(f, d):                                          # 8-bit lead
    n = int(RATE * d)
    return 0.5 * partials(f, n, (1, 0, .33, 0, .2, 0, .14, 0, .11)) * held(n, .003, .02)


def marimba(f, d):
    n = int(RATE * 0.5)
    t = np.arange(n) / RATE
    return np.sin(2 * np.pi * f * t) * env(n, .002, 9) + .3 * np.sin(2 * np.pi * 4 * f * t) * env(n, .001, 30)


def brass(f, d):
    n = int(RATE * d)
    bright = partials(f, n, [1 / (k + 1) for k in range(8)]) + partials(f, n, [1 / (k + 1) for k in range(6)], .004)
    return 0.45 * bright * held(n, .03, .06)


def strings(f, d):
    n = int(RATE * d)
    amps = [1 / (k + 1) ** 1.3 for k in range(7)]
    return 0.4 * sum(partials(f, n, amps, x) for x in (-.004, 0, .005)) * held(n, .12, .15)


def piano(f, d):
    n = int(RATE * 1.1)
    return partials(f, n, (1, .45, .2, .1, .06)) * env(n, .004, 4)


def box(f, d):                                             # music box
    n = int(RATE * 1.8)
    t = np.arange(n) / RATE
    return np.sin(2 * np.pi * f * t) * env(n, .002, 2.6) + .25 * np.sin(2 * np.pi * 3.01 * f * t) * env(n, .002, 7)


def pad(f, d):
    n = int(RATE * d)
    return (partials(f, n, (1, .2)) + partials(f, n, (.6, .1), .003)) * held(n, min(.5, d / 3), min(.6, d / 3))


def bass(f, d):
    n = int(RATE * max(d, .1))
    return partials(f, n, (1, .6, .35, .2, .1)) * env(n, .004, 4) * held(n, .004, .03)


# ---------- drums ----------

NOISE = np.random.default_rng(7).standard_normal(RATE)


def hiss(seconds, decay):
    n = int(RATE * seconds)
    return np.diff(NOISE[:n + 1]) * .6 * env(n, .001, decay)


def kick():
    t = np.arange(int(RATE * .3)) / RATE
    return np.sin(2 * np.pi * (48 * t + 5 * (1 - np.exp(-28 * t)))) * np.exp(-11 * t)


def tom():
    t = np.arange(int(RATE * .6)) / RATE
    return np.sin(2 * np.pi * (62 * t + 3 * (1 - np.exp(-18 * t)))) * np.exp(-6 * t) + .15 * NOISE[:len(t)] * np.exp(-60 * t)


def snare():
    n = int(RATE * .2)
    return .5 * hiss(.2, 20) + .4 * partials(185, n, (1, .4)) * env(n, .001, 25)


def clap():
    out = np.zeros(int(RATE * .22))
    for at in (0, .011, .023):
        h = hiss(.18, 26)
        i = int(at * RATE)
        out[i:i + len(h)] += .4 * h
    return out


DRUMS = {"k": (kick(), .38), "t": (tom(), .38), "s": (snare(), .4), "c": (clap(), .5),
         "h": (hiss(.05, 90), .16), "o": (hiss(.16, 22), .14), "w": (partials(900, 2600, (1, .5)) * env(2600, .001, 60), .2),
         "j": (hiss(.12, 30) + .15 * partials(3100, int(RATE * .12), (1, .7)) * env(int(RATE * .12), .001, 25), .22)}   # j: sleigh bells

# ---------- tracks ----------
# bpm, steps per beat, swing, then parts: (instrument, volume, "one token per step"). "." rests, "-" holds the note,
# "+" joins the notes of a chord. A drum part is a string of letters from DRUMS.

TRACKS = {
    # tiptoeing, D minor
    "sneak": dict(bpm=112, sub=2, swing=.16, room=.15, parts=[
        (pluck, .30, "d5 . f5 . e5 . . . d5 . f5 e5 g#5 . . . a5 . g#5 . g5 . f5 . e5 f5 e5 c#5 d5 . . ."),
        (pluck, .34, "d3 . a2 . d3 . a2 . d3 . a2 . d3 . a2 . g2 . d3 . g2 . d3 . a2 . e3 . d3 . a2 ."),
        (marimba, .10, ". . a4+f4 . . . a4+f4 . . . a4+f4 . . . g#4+f4 . . . bb4+g4 . . . bb4+g4 . . . a4+g4 . a4+f4 . . .")],
        drums="w...w...w...w.w."),
    # 8-bit boss battle, A minor
    "arcade": dict(bpm=148, sub=4, swing=0, room=.05, parts=[
        (square, .24, "a5 - e5 - a5 b5 c6 - b5 - g5 - e5 - - . f5 - c5 - f5 g5 a5 - g5 - e5 - g#5 - b5 ."),
        (square, .10, "a4 c5 e5 a5 a4 c5 e5 a5 g4 b4 d5 g5 g4 b4 d5 g5 f4 a4 c5 f5 f4 a4 c5 f5 e4 g#4 b4 e5 e4 g#4 b4 e5"),
        (bass, .26, "a2 . a2 a2 a3 . a2 . g2 . g2 g2 g3 . g2 . f2 . f2 f2 f3 . f2 . e2 . e2 e2 e3 . e2 .")],
        drums="k.h.s.h.k.k.s.hh"),
    # sunny ukulele, C major
    "sunny": dict(bpm=104, sub=2, swing=.12, room=.1, parts=[
        (uke, .20, "c4+e4+g4+c5 . c4+e4+g4+c5 e4+g4+c5 . e4+g4+c5 c4+e4+g4 . a3+e4+a4+c5 . a3+e4+a4+c5 e4+a4+c5 . e4+a4+c5 a3+e4+a4 . "
                   "f4+a4+c5 . f4+a4+c5 a4+c5 . a4+c5 f4+a4+c5 . g4+b4+d5 . g4+b4+d5 b4+d5 . b4+d5 g4+b4+d5 ."),
        (marimba, .22, "g5 . e5 g5 . c6 . . a5 . e5 a5 . c6 . . a5 g5 f5 a5 . c6 . . b5 . g5 b5 . d6 . ."),
        (bass, .24, "c3 . . g2 c3 . . . a2 . . e2 a2 . . . f2 . . c3 f2 . . . g2 . . d3 g2 . b2 .")],
        drums="k.c.k.c."),
    # sprint funk, E minor
    "sprint": dict(bpm=164, sub=2, swing=0, room=.06, parts=[
        (bass, .30, "e2 . e3 e2 . e2 g2 a2 e2 . e3 e2 . d3 b2 d3 a2 . a3 a2 . a2 c3 d3 b2 . b3 b2 . a2 f#2 d3"),
        (marimba, .30, "b5 . b5 . g5 a5 b5 . e5 . . . g5 . a5 . c6 . c6 . a5 b5 c6 . b5 . a5 . f#5 . d#5 ."),
        (brass, .09, "e4+g4+b4 . . . . . e4+g4+b4 . . . . . . . . . a4+c5+e5 . . . . . a4+c5+e5 . b4+d#5+f#5 - . . . . . .")],
        drums="khshkksh"),
    # award show swagger, Bb major
    "awards": dict(bpm=92, sub=4, swing=.08, room=.12, parts=[
        (brass, .17, "bb4+d5+f5 - - . bb4+d5+f5 . bb4+d5+f5 - . . . . f5 . g5 . eb4+g4+bb4 - - . eb4+g4+bb4 . f4+a4+c5 - - - - . . . . . "
                     "g4+bb4+d5 - - . g4+bb4+d5 . g4+bb4+d5 - . . . . d5 . f5 . eb4+g4+bb4 - - - f4+a4+c5 - - - bb4+d5+f5 - - - - - . ."),
        (bass, .34, "bb1 - - . . . bb1 . d2 - . . f2 . . . eb2 - - . . . eb2 . f2 - . . a1 . . . g2 - - . . . g2 . d2 - . . bb1 . . . eb2 - . . f2 - . . bb1 - - . . . . ."),
        (box, .09, ". . . . . . . . f6 . d6 . bb5 . . . . . . . . . . . a5 . c6 . f6 . . . . . . . . . . . d6 . bb5 . g5 . . . . . . . . . . . f6 . bb6 . . . . .")],
        drums="k..h.hs.h.k.h.sh"),
    # New Year's disco, F major
    "party": dict(bpm=120, sub=4, swing=0, room=.1, parts=[
        (piano, .17, "f4+a4+c5 . . f4+a4+c5 . . f4+a4+c5 . . . f4+a4+c5 . . . . . d4+f4+a4 . . d4+f4+a4 . . d4+f4+a4 . . . d4+f4+a4 . . . . . "
                     "bb3+d4+f4 . . bb3+d4+f4 . . bb3+d4+f4 . . . bb3+d4+f4 . . . . . c4+e4+g4 . . c4+e4+g4 . . c4+e4+g4 . . . c4+e4+bb4 . . . . ."),
        (bass, .28, "f2 . f3 . f2 . f3 . f2 . f3 . f2 . f3 . d2 . d3 . d2 . d3 . d2 . d3 . d2 . d3 . bb1 . bb2 . bb1 . bb2 . bb1 . bb2 . bb1 . bb2 . c2 . c3 . c2 . c3 . c2 . c3 . c2 . e2 ."),
        (strings, .10, "c6 - - - - - - - a5 - - - c6 - - - d6 - - - - - - - a5 - - - - - - - d6 - - - - - - - f6 - - - d6 - - - e6 - - - - - - - c6 - - - - - - -")],
        drums="k.o.c.o.k.o.c.oh"),
    # epic battle, C minor
    "epic": dict(bpm=126, sub=2, swing=0, room=.25, parts=[
        (strings, .20, "c3 c3 eb3 c3 g3 c3 eb3 c3 ab2 ab2 c3 ab2 eb3 ab2 c3 ab2 f3 f3 ab3 f3 c4 f3 ab3 f3 g3 g3 b3 g3 d4 g3 b3 g3"),
        (brass, .26, "c4+g4 - - - - - eb5 - ab4+c5 - - - - - . . f4+c5 - - - - - ab5 - g4+b4+d5 - - - - - . ."),
        (strings, .14, "c2 - - - - - - - ab1 - - - - - - - f2 - - - - - - - g2 - - - - - - -")],
        drums="t..t.tt."),
    # surf-rock showdown, E minor
    "surf": dict(bpm=152, sub=2, swing=0, room=.22, parts=[
        (uke, .34, "e4 e4 g4 e4 b4 e4 a4 g4 e4 e4 g4 e4 d5 b4 a4 g4 a4 a4 c5 a4 e5 a4 d5 c5 b4 b4 d#5 b4 f#5 d#5 b4 a4"),
        (bass, .28, "e2 . e2 b2 e2 . g2 b2 e2 . e2 b2 e2 . d3 b2 a2 . a2 e3 a2 . c3 e3 b2 . b2 f#3 b2 . a2 f#2"),
        (brass, .10, ". . . . . . . . . . . . . . e4+g4+b4 - . . . . . . a4+c5+e5 - . . . . b4+d#5+f#5 - . .")],
        drums="khsskhsh"),
    # sunrise piano, D major
    "sunrise": dict(bpm=76, sub=2, swing=0, room=.3, parts=[
        (piano, .22, "d4 a4 d5 f#5 e5 d5 a4 f#4 b3 f#4 b4 d5 c#5 b4 f#4 d4 g3 d4 g4 b4 a4 g4 d4 b3 a3 e4 a4 c#5 e5 c#5 a4 e4"),
        (strings, .08, "f#4+a4 - - - - - - - d4+f#4 - - - - - - - g4+b4 - - - - - - - e4+a4 - - - - - - -"),
        (bass, .20, "d2 - - - - - - - b1 - - - - - - - g2 - - - - - - - a2 - - - - - - -")],
        drums=""),
    # sleigh ride of its own, G major
    "sleigh": dict(bpm=138, sub=2, swing=.1, room=.18, parts=[
        (box, .24, "d5 . g5 . b5 a5 g5 . e5 . a5 . c6 . b5 . a5 . f#5 . d5 e5 f#5 . g5 . b5 . g5 . . ."),
        (pluck, .24, "g2 . d3+g3+b3 . g2 . d3+g3+b3 . c3 . e3+g3+c4 . c3 . e3+g3+c4 . d3 . f#3+a3+c4 . d3 . f#3+a3+c4 . g2 . d3+g3+b3 . d3 . d3+g3+b3 ."),
        (strings, .06, "b4 - - - - - - - c5 - - - - - - - a4 - - - - - - - b4 - - - - - - -")],
        drums="j.jjj.jj"),
    # sneaky kitchen swing, C minor
    "kitchen": dict(bpm=132, sub=2, swing=.3, room=.12, parts=[
        (brass, .15, "g4 . . eb5 . d5 c5 . . . g4 . bb4 - . . ab4 . . c5 . bb4 ab4 . . . f4 . g4 - . ."),
        (bass, .32, "c2 . eb2 . g2 . a2 . bb2 . a2 . g2 . eb2 . f2 . ab2 . c3 . d3 . g2 . b2 . d3 . b2 ."),
        (piano, .10, ". . . eb4+g4+bb4 . . . . . . . eb4+g4+bb4 . . . . . . . ab4+c5+eb5 . . . . . . . f4+b4+d5 . . . .")],
        drums="h.shh.sh"),
    # neon training montage, A major
    "montage": dict(bpm=116, sub=4, swing=0, room=.18, parts=[
        (bass, .24, "a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 a2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 f#2 "
                    "d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 d2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2 e2"),
        (brass, .13, "e5 - - - - - c#5 - e5 - f#5 - - - - - a5 - - - - - f#5 - e5 - c#5 - - - - - "
                     "d5 - - - - - f#5 - a5 - b5 - - - - - g#5 - - - - - e5 - b4 - e5 - - - - -"),
        (pad, .06, "a3+c#4+e4 - - - - - - - - - - - - - - - f#3+a3+c#4 - - - - - - - - - - - - - - - "
                   "d4+f#4+a4 - - - - - - - - - - - - - - - e4+g#4+b4 - - - - - - - - - - - - - - -")],
        drums="k...s...k.k.s..."),
    # superhero march, Eb major
    "cape": dict(bpm=108, sub=2, swing=0, room=.25, parts=[
        (brass, .20, "eb4 . bb4 - - - g4 bb4 eb5 - - - d5 c5 bb4 - ab4 . c5 - - - bb4 ab4 bb4 - - - - - . ."),
        (strings, .10, "g3+bb3 - - - - - - - g3+c4 - - - - - - - ab3+c4 - - - - - - - f3+bb3 - - - - - - -"),
        (bass, .28, "eb2 . . eb2 bb1 . eb2 . c2 . . c2 g2 . c2 . ab1 . . ab1 eb2 . ab1 . bb1 . . bb1 f2 . bb1 .")],
        drums="k.ssk.s."),
    # bedtime waltz, G major
    "lullaby": dict(bpm=84, sub=2, swing=0, room=.3, parts=[
        (box, .24, "d5 - b5 - a5 - g5 - - - d5 - e5 - g5 - c6 - b5 - - - . . d5 - b5 - a5 - g5 - - - e5 - d5 - f#5 - a5 - g5 - - - . ."),
        (piano, .09, "g3 . b3+d4 . b3+d4 . g3 . b3+d4 . b3+d4 . c3 . g3+e4 . g3+e4 . g3 . b3+d4 . b3+d4 . "
                     "g3 . b3+d4 . b3+d4 . e3 . b3+g4 . b3+g4 . d3 . a3+f#4 . a3+f#4 . g3 . b3+d4 . b3+d4 ."),
        (pad, .06, "g3+d4 - - - - - - - - - - - c4+g4 - - - - - g3+d4 - - - - - g3+d4 - - - - - e4+b4 - - - - - d4+a4 - - - - - g3+d4 - - - - -")],
        drums=""),
}


def track(name, length, quiet=()):
    """The tune looped to `length` seconds. "quiet" lists (start, end) gaps where the music drops out for a joke."""
    spec = TRACKS[name]
    step = 60 / spec["bpm"] / spec["sub"]
    n = int(length * RATE)
    buf = np.zeros(n + 3 * RATE)

    def at(i):
        return (i + (spec["swing"] if i % 2 else 0)) * step

    def silent(t):
        return t >= length - 0.05 or any(a <= t < b for a, b in quiet)

    def add(sound, t, vol):
        k = int(t * RATE)
        m = min(len(sound), len(buf) - k)
        buf[k:k + m] += vol * sound[:m]

    for play, vol, notes in spec["parts"]:
        notes = notes.split()
        for i in range(int(length / step) + 1):
            token = notes[i % len(notes)]
            if token in ".-" or silent(at(i)):
                continue
            j = i % len(notes) + 1
            while j < len(notes) and notes[j] == "-":
                j += 1
            for k, note in enumerate(token.split("+")):    # chords are strummed very slightly
                add(play(hz(note), (j - i % len(notes)) * step * .95), at(i) + .008 * k, vol)
    beats = spec["drums"]
    for i in range(int(length / step) + 1 if beats else 0):
        hit = beats[i % len(beats)]
        if hit != "." and not silent(at(i)):
            sound, vol = DRUMS[hit]
            add(sound, at(i), vol)
    if spec["room"]:                                       # a small room
        m = int(RATE * 1.2)
        tail = NOISE[:m // 2].repeat(2) if m <= 2 * len(NOISE) else NOISE
        tail = tail * np.exp(-5 * np.arange(len(tail)) / RATE)
        size = len(buf) + len(tail)
        wet = np.fft.irfft(np.fft.rfft(buf, size) * np.fft.rfft(tail / np.sqrt((tail ** 2).sum()), size), size)
        buf = buf + spec["room"] * wet[:len(buf)]
    buf = buf[:n]
    fade = int(RATE * 1.0)
    buf[-fade:] *= np.linspace(1, 0, fade)
    return buf / max(.01, np.abs(buf).max())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("track", choices=sorted(TRACKS))
    parser.add_argument("--seconds", type=float, default=13)
    parser.add_argument("--out", default="track.wav")
    args = parser.parse_args()
    with wave.open(args.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((track(args.track, args.seconds) * .85 * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    main()
