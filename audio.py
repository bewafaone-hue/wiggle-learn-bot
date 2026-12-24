"""
Wiggle & Learn TV - voice and music
====================================
* Voice: Microsoft Edge neural voices through the free `edge-tts` package
  (no API key). It also tells us when each word starts, so captions can
  highlight the exact word being sung.
* Music: made right here with math (numpy), so it is 100% original and
  royalty-free. Happy songs get a bouncy ukulele/glockenspiel style beat,
  lullabies get a slow music-box.
"""
import asyncio
import inspect
import math
import random
import re
import subprocess
from pathlib import Path

import numpy as np

import sing as singer

SR = 44100

VOICES = {
    "en-US-AnaNeural": "Ana - little girl (US)",
    "en-GB-MaisieNeural": "Maisie - little girl (UK)",
    "en-US-JennyNeural": "Jenny - friendly woman (US)",
    "en-US-AriaNeural": "Aria - bright woman (US)",
    "en-US-AvaNeural": "Ava - warm woman (US)",
    "en-AU-NatashaNeural": "Natasha - cheerful woman (Australia)",
    "en-US-AndrewNeural": "Andrew - gentle man (US)",
    "en-US-GuyNeural": "Guy - happy man (US)",
}

# voice style -> (rate, pitch)
VOICE_STYLES = {
    "cheerful": ("+0%", "+10Hz"),
    "playful": ("+6%", "+22Hz"),
    "sing-song": ("-6%", "+16Hz"),
    "singing": ("-8%", "+0Hz"),
    "gentle": ("-14%", "-2Hz"),
}


# ======================================================================= voice
def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def wav_duration(path):
    import wave
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def estimate_words(text, dur):
    """Guess word timings from word length (used when the voice engine gives none)."""
    words = text.split()
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", w))) + 1.5 for w in words]
    total = sum(weights)
    t, out = 0.05, []
    usable = max(0.3, dur - 0.1)
    for w, wt in zip(words, weights):
        d = usable * wt / total
        out.append((t, t + d * 0.92, w))
        t += d
    return out


async def _edge_tts(text, voice, rate, pitch, mp3_path):
    import edge_tts
    kw = dict(voice=voice, rate=rate, pitch=pitch)
    if "boundary" in inspect.signature(edge_tts.Communicate.__init__).parameters:
        kw["boundary"] = "WordBoundary"
    comm = edge_tts.Communicate(text, **kw)
    marks = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                s = chunk["offset"] / 1e7
                marks.append((s, s + chunk["duration"] / 1e7, chunk["text"]))
    return marks


def _match_marks(text, marks, dur):
    """Map edge-tts word marks onto the words of our caption text."""
    words = text.split()
    clean = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
    out, mi = [], 0
    for w in words:
        cw = clean(w)
        hit = None
        for j in range(mi, min(len(marks), mi + 4)):
            if clean(marks[j][2]) and (clean(marks[j][2]) == cw or cw.startswith(clean(marks[j][2]))):
                hit = j
                break
        if hit is None:
            return estimate_words(text, dur)
        out.append((marks[hit][0], marks[hit][1], w))
        mi = hit + 1
    return out


def speak(text, voice, style, out_wav, allow_silent=False):
    """Make a voice clip. Returns (duration_seconds, [(start, end, word), ...])."""
    out_wav = Path(out_wav)
    rate, pitch = VOICE_STYLES.get(style, VOICE_STYLES["cheerful"])
    mp3 = out_wav.with_suffix(".mp3")
    # spoken text: drop symbols that sound odd, keep words identical for captions
    spoken = text.replace("-", " ")
    err = None
    for attempt in range(3):
        try:
            marks = asyncio.run(_edge_tts(spoken, voice, rate, pitch, mp3))
            if mp3.exists() and mp3.stat().st_size > 1000:
                _ffmpeg("-i", str(mp3), "-ar", str(SR), "-ac", "1", str(out_wav))
                dur = wav_duration(out_wav)
                return dur, _match_marks(text, marks, dur) if marks else estimate_words(text, dur)
        except Exception as e:  # network hiccup -> retry
            err = e
    # --- fallback 1: the computer's own voice (Windows SAPI / espeak) ---
    try:
        import pyttsx3
        eng = pyttsx3.init()
        eng.setProperty("rate", 150 if style != "gentle" else 125)
        eng.save_to_file(spoken, str(out_wav.with_suffix(".tmp.wav")))
        eng.runAndWait()
        _ffmpeg("-i", str(out_wav.with_suffix(".tmp.wav")), "-ar", str(SR), "-ac", "1", str(out_wav))
        dur = wav_duration(out_wav)
        return dur, estimate_words(text, dur)
    except Exception:
        pass
    if not allow_silent:
        raise RuntimeError(f"Voice could not be made (edge-tts error: {err}). "
                           "Check the internet connection and run again.")
    # --- fallback 2 (tests only): silent clip of the right length ---
    dur = 0.38 * len(text.split()) + 0.4
    write_wav(out_wav, np.zeros(int(dur * SR), dtype=np.float32))
    return dur, estimate_words(text, dur)


# ======================================================================= music
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _env(n, attack, decay):
    t = np.arange(n) / SR
    e = np.exp(-t * decay)
    a = int(attack * SR)
    if a > 0:
        e[:a] *= np.linspace(0, 1, a)
    return e


def _tone(freq, dur, kind):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "pluck":      # ukulele-ish
        w = np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(4 * np.pi * freq * t) + 0.25 * np.sin(6 * np.pi * freq * t)
        return w * _env(n, 0.004, 7.0) * 0.32
    if kind == "glock":      # glockenspiel / bell
        w = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.76 * t) * np.exp(-t * 9)
        return w * _env(n, 0.002, 4.0) * 0.30
    if kind == "musicbox":
        w = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * freq * 3.01 * t) * np.exp(-t * 6)
        return w * _env(n, 0.003, 2.2) * 0.28
    if kind == "bass":
        w = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)
        return w * _env(n, 0.01, 3.0) * 0.55
    if kind == "pad":
        w = sum(np.sin(2 * np.pi * freq * k * t) / k for k in (1, 2, 3))
        e = np.minimum(1, t / 0.25) * np.minimum(1, (dur - t) / 0.3).clip(0, 1)
        return w * e * 0.06
    raise ValueError(kind)


def _kick(dur=0.22):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 110 * np.exp(-t * 18) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 16) * 0.55


def _noise_hit(dur, decay, gain, rng, hp=True):
    n = int(dur * SR)
    x = rng.standard_normal(n)
    if hp:
        x = np.diff(x, prepend=0)  # crude high-pass = brighter
    return x * np.exp(-np.arange(n) / SR * decay) * gain


def _add(buf, start_s, clip):
    i = int(start_s * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(clip))
    buf[i:j] += clip[: j - i]


def pick_key(mood, seed=0):
    """Musical key for the song (the singing melody uses the same key)."""
    r = random.Random(seed * 7 + 1)
    key = r.choice(["C", "D", "F", "G"]) if mood == "happy" else r.choice(["C", "F", "G"])
    return 60 + NOTE[key] - (12 if NOTE[key] > 5 else 0)


def make_music(duration, bpm, mood, seed=0, root=None):
    """mood: 'happy' or 'lullaby'. root = MIDI note of the key. Returns mono float32 array."""
    rng = np.random.default_rng(seed)
    r = random.Random(seed)
    beat = 60.0 / bpm
    n = int((duration + 2) * SR)
    buf = np.zeros(n, dtype=np.float64)

    if root is None:
        root = pick_key(mood, seed)
    # chord progressions (scale degrees as semitone offsets from the key root)
    chords_happy = [[0, 4, 7], [7, 11, 14], [9, 12, 16], [5, 9, 12]]        # I V vi IV
    chords_alt = [[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]]           # I IV V I
    chords_lull = [[0, 4, 7], [9, 12, 16], [5, 9, 12], [7, 11, 14]]        # I vi IV V
    prog = chords_lull if mood == "lullaby" else r.choice([chords_happy, chords_alt])
    pent = [0, 2, 4, 7, 9, 12, 14, 16]

    bars = int(duration / (beat * 4)) + 2
    mel_idx = 2
    for b in range(bars):
        chord = prog[b % 4]
        t0 = b * 4 * beat
        # bass on beats 1 and 3
        for k, beat_no in enumerate((0, 2)):
            bn = root - 24 + chord[0] + (7 if k == 1 and mood == "happy" else 0)
            _add(buf, t0 + beat_no * beat, _tone(midi_hz(bn), beat * 2, "bass") * (0.8 if mood == "lullaby" else 1))
        # soft pad holding the chord
        for c in chord:
            _add(buf, t0, _tone(midi_hz(root - 12 + c), beat * 4, "pad"))
        if mood == "happy":
            # ukulele strum pattern on eighth notes
            for e in range(8):
                notes = chord if e % 2 == 0 else chord[1:]
                for c in notes:
                    _add(buf, t0 + e * beat / 2 + 0.008 * notes.index(c), _tone(midi_hz(root + c), beat, "pluck") * (0.9 if e % 2 == 0 else 0.55))
            # glockenspiel melody: small steps on the pentatonic scale
            for q in range(4):
                if r.random() < 0.72:
                    mel_idx = max(0, min(len(pent) - 1, mel_idx + r.choice([-2, -1, -1, 0, 1, 1, 2])))
                    if q == 0:
                        mel_idx = min(pent.index(min(pent, key=lambda p: abs((p % 12) - (chord[0] % 12)))), len(pent) - 1)
                    _add(buf, t0 + q * beat, _tone(midi_hz(root + 12 + pent[mel_idx]), beat * 1.6, "glock"))
            # drums: kick 1 & 3, clap 2 & 4, shaker on eighths
            for q in range(4):
                if q in (0, 2):
                    _add(buf, t0 + q * beat, _kick())
                else:
                    _add(buf, t0 + q * beat, _noise_hit(0.15, 30, 0.10, rng))
            for e in range(8):
                _add(buf, t0 + e * beat / 2, _noise_hit(0.05, 90, 0.035 if e % 2 else 0.05, rng))
        else:
            # music box: slow broken chord + a gentle melody note
            arp = [chord[0], chord[1], chord[2], chord[1] + 12]
            for q in range(4):
                _add(buf, t0 + q * beat, _tone(midi_hz(root + 12 + arp[q]), beat * 3, "musicbox") * 0.8)
            if r.random() < 0.8:
                p = r.choice(pent[2:])
                _add(buf, t0 + r.choice([0, 2]) * beat + beat / 2, _tone(midi_hz(root + 24 + p), beat * 3, "musicbox") * 0.55)

    buf = buf[: int(duration * SR)]
    # fade in/out
    f = int(1.0 * SR)
    buf[:f] *= np.linspace(0, 1, f)
    buf[-f * 2:] *= np.linspace(1, 0, f * 2)
    peak = np.max(np.abs(buf)) or 1
    return (buf / peak * 0.8).astype(np.float32)


def write_wav(path, data):
    import wave
    data = np.clip(data, -1, 1)
    pcm = (data * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def read_wav(path):
    import wave
    with wave.open(str(path)) as w:
        raw = w.readframes(w.getnframes())
        ch = w.getnchannels()
    a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a


def sing_line(text, voice, style, out_wav, bpm, key_root, gentle=False, allow_silent=False):
    """Make the voice SING one lyric line on the beat. Returns (duration, word_times, sung?)."""
    out_wav = Path(out_wav)
    spoken_wav = out_wav.with_name(out_wav.stem + "_spoken.wav")
    dur, words = speak(text, voice, style, spoken_wav, allow_silent=allow_silent)
    eighth = 60.0 / bpm / 2
    x = read_wav(spoken_wav)
    try:
        y, new_words, total = singer.sing(x, SR, words, eighth, key_root, hold_beats=1.0, text=text, gentle=gentle)
    except Exception as e:
        print(f"   ! singing failed for '{text[:30]}...' ({e}) - using the talking voice", flush=True)
        y = None
    if y is None:
        write_wav(out_wav, x)
        return dur, words, False
    write_wav(out_wav, y)
    return total, new_words, True


def build_soundtrack(placements, duration, bpm, mood, music_volume, workdir, seed=0, root=None):
    """placements: [(start_seconds, wav_path), ...]. Writes final AAC-ready wav and returns its path."""
    workdir = Path(workdir)
    voice = np.zeros(int(duration * SR) + SR, dtype=np.float32)
    for start, wav in placements:
        clip = read_wav(wav)
        i = int(start * SR)
        voice[i:i + len(clip)] += clip[: len(voice) - i]
    voice = voice[: int(duration * SR)]
    vpath, mpath, out = workdir / "voice.wav", workdir / "music.wav", workdir / "soundtrack.wav"
    write_wav(vpath, voice * 0.95)
    write_wav(mpath, make_music(duration, bpm, mood, seed, root))
    mv = max(0.02, min(1.0, float(music_volume)))
    # music gets a little echo, and ducks (gets quieter) while the voice is singing
    filt = (f"[1:a]aecho=0.8:0.6:60:0.18,volume={mv}[m];"
            f"[0:a]chorus=0.6:0.9:40|55:0.3|0.25:0.25|0.3:1.8|2.2,aecho=0.8:0.5:40:0.12,asplit=2[v1][v2];"
            f"[m][v2]sidechaincompress=threshold=0.04:ratio=4:attack=20:release=300[md];"
            f"[v1][md]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[out]")
    _ffmpeg("-i", str(vpath), "-i", str(mpath), "-filter_complex", filt, "-map", "[out]",
            "-ar", str(SR), "-ac", "2", str(out))
    return out
