"""
Wiggle & Learn TV - turns the spoken voice into SINGING
=======================================================
Free text-to-speech voices can only talk. This file makes them sing:

 1. every syllable is stretched to land exactly on the music's beat (one eighth note each,
    the last syllable of a line is held a bit longer, like real songs);
 2. the pitch of the voice is moved onto a melody that is in the same key as the music
    (major pentatonic scale = always sounds happy and in tune), with a little vibrato
    and smooth slides between notes.

It uses the WORLD vocoder (`pyworld`), which can change pitch and timing while keeping the
voice's own sound. The same lyric line always gets the same tune, so choruses repeat.
"""
import hashlib
import math
import random
import re

import numpy as np

try:
    import pyworld
    HAVE_WORLD = True
except Exception:  # pragma: no cover - fallback to talking voice
    HAVE_WORLD = False

FRAME = 5.0  # ms per WORLD frame

PENTA = [0, 2, 4, 7, 9]  # major pentatonic scale steps


def syllables(word):
    """Rough English syllable count (good enough for sing-along timing)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 1
    if len(w) == 1:  # a single letter: "A", "B" ... (W is longer)
        return 3 if w == "w" else 1
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and not w.endswith(("le", "ee", "ye")) and n > 1:
        n -= 1
    if w.endswith(("ed",)) and not w.endswith(("ted", "ded")) and n > 1:
        n -= 1
    return max(1, min(n, 5))


def scale_notes(key_root_midi, low=62, high=76):
    """All pentatonic notes of the key between low and high (MIDI numbers)."""
    notes = []
    for octave in range(-2, 4):
        for s in PENTA:
            m = key_root_midi + 12 * octave + s
            if low <= m <= high:
                notes.append(m)
    return sorted(notes)


def make_melody(text, n_syll, key_root_midi, ending="home", seed_extra="", low=62, high=76):
    """One note (MIDI number) per syllable. Same text -> same tune."""
    notes = scale_notes(key_root_midi, low, high)
    seed = int(hashlib.md5((text + seed_extra).encode()).hexdigest()[:8], 16)
    r = random.Random(seed)
    tonic_choices = [i for i, m in enumerate(notes) if (m - key_root_midi) % 12 == 0]
    idx = r.choice([i for i in range(len(notes)) if 2 <= i <= len(notes) - 3] or [len(notes) // 2])
    shape = r.choice(["arch", "rise", "fall", "wave"])
    mel = []
    for i in range(n_syll):
        pos = i / max(1, n_syll - 1)
        if shape == "arch":
            step = 1 if pos < 0.5 else -1
        elif shape == "rise":
            step = 1 if pos < 0.7 else -1
        elif shape == "fall":
            step = -1 if pos > 0.3 else 1
        else:
            step = 1 if (i // 2) % 2 == 0 else -1
        if r.random() < 0.35:
            step = 0  # repeated notes are very nursery-rhyme
        elif r.random() < 0.15:
            step *= 2
        idx = max(0, min(len(notes) - 1, idx + step))
        mel.append(notes[idx])
    # land the last note on a "home" note (the key note) or the 5th for a question
    if mel:
        if ending == "home" and tonic_choices:
            best = min(tonic_choices, key=lambda t: abs(notes[t] - mel[-1]))
            mel[-1] = notes[best]
        elif ending == "up":
            fifths = [m for m in notes if (m - key_root_midi) % 12 == 7]
            if fifths:
                mel[-1] = min(fifths, key=lambda m: abs(m - mel[-1]))
    return mel


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def sing(x, fs, words, eighth, key_root_midi, hold_beats=1.0, text="", gentle=False):
    """
    x: mono float voice (spoken), fs: sample rate,
    words: [(start_s, end_s, word), ...] from the voice engine,
    eighth: seconds per syllable. Returns (sung_audio, new_word_times, total_seconds).
    """
    n_syl = [syllables(w) for _, _, w in words]
    total_syl = sum(n_syl)
    ending = "up" if text.strip().endswith("?") else "home"
    # sing around the voice's own natural pitch (a child voice sings higher than a man's)
    center = 64
    if HAVE_WORLD and len(x) > fs * 0.2:
        f0_probe, _ = pyworld.dio(x.astype(np.float64), fs, f0_floor=70.0, f0_ceil=700.0, frame_period=10.0)
        v = f0_probe[f0_probe > 0]
        if len(v):
            center = int(round(69 + 12 * math.log2(float(np.median(v)) / 440.0)))
    melody = make_melody(text, total_syl, key_root_midi, ending, low=center - 3, high=center + 9)

    # --- target timing: one eighth per syllable, last syllable held longer
    slots = []
    t = 0.0
    k = 0
    for wi, n in enumerate(n_syl):
        dur = n * eighth
        if wi == len(n_syl) - 1:
            dur += hold_beats * eighth * 2
        slots.append((t, t + dur, melody[k:k + n]))
        k += n
        t += dur
    total = t + 0.05
    new_times = [(s, e - 0.02, w) for (s, e, _), (_, _, w) in zip(slots, words)]

    if not HAVE_WORLD or len(x) < fs * 0.2:
        return None, new_times, total

    x64 = x.astype(np.float64)
    f0, tpos = pyworld.dio(x64, fs, f0_floor=70.0, f0_ceil=700.0, frame_period=FRAME)
    f0 = pyworld.stonemask(x64, f0, tpos, fs)
    sp = pyworld.cheaptrick(x64, f0, tpos, fs)
    ap = pyworld.d4c(x64, f0, tpos, fs)
    nfr = len(f0)
    fpms = 1000.0 / FRAME  # frames per second

    out_f0, out_sp, out_ap = [], [], []
    silent_sp = np.full(sp.shape[1], 1e-12)
    silent_ap = np.ones(ap.shape[1])

    def put_silence(n):
        for _ in range(n):
            out_f0.append(0.0)
            out_sp.append(silent_sp)
            out_ap.append(silent_ap)

    cursor = 0.0
    for wi, ((ws, we, _), (ts, te, notes)) in enumerate(zip(words, slots)):
        # source frames of this word (include the tail up to the next word)
        nxt = words[wi + 1][0] if wi + 1 < len(words) else min(len(x) / fs, we + 0.15)
        s0 = max(0, int(ws * fpms))
        s1 = min(nfr, max(s0 + 2, int(min(nxt, we + 0.08) * fpms)))
        src = np.arange(s0, s1)
        # silence before the slot (keeps everything on the grid)
        gap = int(round((ts - cursor) * fpms))
        if gap > 0:
            put_silence(gap)
        n_out = max(2, int(round((te - ts) * fpms)) - int(0.03 * fpms))  # tiny breath between words
        # keep the start of the word (consonant) at natural speed, stretch the rest
        onset = min(len(src) // 3, int(0.05 * fpms))
        rest_out = max(1, n_out - onset)
        mapping = list(src[:onset]) + list(np.interp(np.linspace(0, 1, rest_out), np.linspace(0, 1, max(2, len(src) - onset)),
                                                     src[onset:] if len(src) - onset >= 2 else np.repeat(src[-1], 2)))
        mapping = np.clip(np.round(mapping).astype(int), 0, nfr - 1)
        # notes across the word's syllables
        per = len(mapping) / max(1, len(notes))
        for j, fi in enumerate(mapping):
            note = notes[min(len(notes) - 1, int(j / per))] if notes else 67
            target = midi_hz(note)
            into_note = (j % per) / fpms if per > 0 else 0
            vib = 0.0
            if into_note > 0.18:  # vibrato on long notes
                vib = (0.012 if gentle else 0.018) * math.sin(2 * math.pi * 5.5 * into_note)
            out_f0.append(target * (1 + vib) if f0[fi] > 0 else 0.0)
            out_sp.append(sp[fi])
            out_ap.append(ap[fi])
        put_silence(int(0.03 * fpms))
        cursor = te
    put_silence(int(0.05 * fpms))

    f0n = np.array(out_f0)
    # smooth slides between notes (only across voiced frames)
    voiced = f0n > 0
    if voiced.any():
        logf = np.where(voiced, np.log(np.maximum(f0n, 1)), 0)
        kernel = np.ones(7) / 7
        sm = np.convolve(logf, kernel, mode="same") / np.maximum(np.convolve(voiced.astype(float), kernel, mode="same"), 1e-6)
        f0n = np.where(voiced, np.exp(sm), 0.0)
    y = pyworld.synthesize(np.ascontiguousarray(f0n), np.ascontiguousarray(np.array(out_sp)),
                           np.ascontiguousarray(np.array(out_ap)), fs, FRAME)
    peak = np.max(np.abs(y)) or 1
    y = (y / peak * 0.9).astype(np.float32)
    return y, new_times, len(y) / fs
