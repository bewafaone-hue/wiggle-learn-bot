"""
Wiggle & Learn TV - cartoon maker + YouTube uploader
====================================================
Every run makes ONE kids' video and (unless --no-upload) posts it to YouTube.

  python cartoon_bot.py --format short            # 1080x1920 Short, under 60 s
  python cartoon_bot.py --format full             # 1920x1080, 2-5 minutes
  python cartoon_bot.py --slot 2015 --format short   # what GitHub Actions runs
  python cartoon_bot.py --format short --theme abc --no-upload   # test on your PC

Steps:
 1. read config.json (your choices from the dashboard)
 2. write an original song + storyboard (songwriter.py, or an AI if you turn that on)
 3. make a picture for every scene (visuals.py)
 4. make the singing voice + original music (audio.py)
 5. build the video with moving pictures and bouncy sing-along captions (render.py)
 6. upload to YouTube as "Made for Kids", log the episode in posted_log.json
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import sys
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

import songwriter
from audio import VOICES, build_soundtrack, pick_key, sing_line, speak
from render import Renderer
from art import ART_CREDIT, build_scene
from visuals import ART_STYLES, SAFE_TAIL, generate_image, make_thumbnail

BASE = Path(__file__).resolve().parent
CONFIG = BASE / "config.json"
LOG = BASE / "posted_log.json"
OUT = BASE / "output"

DEFAULT_CONFIG = {
    "channel_name": "Wiggle & Learn TV",
    "theme": "random",
    "random_themes": ["abc", "counting", "colors", "animals", "habits"],
    "slots": {
        "0730": {"label": "7:30 AM", "format": "short", "theme": "settings"},
        "1115": {"label": "11:15 AM", "format": "full", "theme": "settings"},
        "1515": {"label": "3:15 PM", "format": "full", "theme": "settings"},
        "1800": {"label": "6:00 PM", "format": "short", "theme": "settings"},
        "2015": {"label": "8:15 PM", "format": "short", "theme": "bedtime"},
    },
    "art_style": "picture_book",
    "image_provider": "cartoon",   # cartoon = flat hand-made style drawn in code (no AI); pollinations / openai = AI pictures
    "consistent_characters": True,   # show Wiggle the caterpillar (drawn by code, always identical)
    "singing": True,                 # turn the voice into real singing on the beat
    "voice": "en-US-AnaNeural",
    "voice_style": "cheerful",
    "lyrics_source": "builtin",
    "music_volume": 0.35,
    "show_captions": True,
    "watermark_text": "Wiggle & Learn TV",
    "short_title": "Sing Along & Learn! | Wiggle & Learn TV #shorts #kids",
    "full_title": "Fun Nursery Rhymes & Learning Songs for Toddlers | Wiggle & Learn TV",
    "add_song_name_to_title": True,
    "description": ("Sing, dance, and learn with Wiggle & Learn TV! Made for toddlers and preschoolers to enjoy ABCs, "
                    "numbers, colors, and gentle bedtime songs. Subscribe for new kids cartoons every day!"),
    "hashtags": ["#kids", "#kidssongs", "#nurseryrhymes", "#cartoons", "#learning", "#toddlers", "#preschool",
                 "#singalong", "#abcs", "#babysongs", "#kidsvideos", "#bedtimesongs"],
    "privacy": "public",
    "made_for_kids": True,
    "contains_synthetic_media": False,
    "category_id": "27",
}

INTROS = {
    "abc": "Let's sing the {t}!", "counting": "Let's count together! {t}!", "colors": "Let's learn! {t}!",
    "animals": "Let's sing the {t}!", "habits": "Let's sing the {t}!", "bedtime": "Time for a cozy bedtime song.",
}
OUTRO = {"default": "Yay! Great singing, friends! Tap like and subscribe for more fun songs! Bye bye!",
         "bedtime": "Good night, little friends. Subscribe for more sweet lullabies. Sweet dreams."}


def log(msg):
    print(msg, flush=True)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG.exists():
        user = json.loads(CONFIG.read_text(encoding="utf-8"))
        cfg.update(user)
        slots = dict(DEFAULT_CONFIG["slots"])
        slots.update(user.get("slots", {}))
        cfg["slots"] = slots
    cfg["made_for_kids"] = True  # always - this is a children's channel (COPPA)
    return cfg


def load_log():
    if LOG.exists():
        try:
            return json.loads(LOG.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"posted": []}


# ---------------------------------------------------------------- optional AI songwriter
BAD = re.compile(r"\b(kill|die|dead|blood|gun|knife|hate|stupid|scary|monster|fight|sexy|beer|wine)\b", re.I)


def ai_episode(theme, fmt, used):
    """Ask an OpenAI-compatible chat API for an original song. Returns None on any problem."""
    import requests
    key = (os.getenv("LYRICS_API_KEY") or os.getenv("POLLINATIONS_API_KEY") or "").strip()
    url = os.getenv("LYRICS_API_URL", "https://gen.pollinations.ai/v1/chat/completions")
    model = os.getenv("LYRICS_MODEL", "openai")
    n_songs = 1 if fmt == "short" else 3
    n_lines = "8 to 10" if fmt == "short" else "14 to 18"
    prompt = (f"Write {n_songs} ORIGINAL simple sing-along song(s) for toddlers about: {songwriter.THEMES[theme]}. "
              f"Each song has {n_lines} short lines (max 9 words each), lots of repetition, a happy repeating chorus, "
              "gentle and kind. Characters you may mention: Wiggle the caterpillar, Bo the elephant, Lulu the owl. "
              "Do not copy any existing song. Reply ONLY with JSON: "
              '{"topic":"short name","songs":[{"title":"...","lines":[{"text":"...","scene":"what the picture shows",'
              '"big":"optional 1-6 character letter/number/word to show big, or empty"}]}]}')
    try:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        r = requests.post(url, headers=headers, timeout=90, json={
            "model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.9})
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"]
        data = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
        songs = []
        for s in data["songs"][:n_songs]:
            lines = []
            for i, ln in enumerate(s["lines"][:20]):
                text = str(ln["text"]).strip()
                if not text or len(text) > 80 or BAD.search(text) or BAD.search(str(ln.get("scene", ""))):
                    return None
                d = {"text": text, "scene": str(ln.get("scene", ""))[:200] or songwriter.THEMES[theme],
                     "cast": songwriter.CAST_FOR[theme], "scene_id": f"ai-{len(songs)}-{i // 2}", "kind": "verse"}
                big = str(ln.get("big") or "").strip()
                if 0 < len(big) <= 6:
                    d["big"] = big.upper()
                lines.append(d)
            if len(lines) < 6:
                return None
            songs.append({"title": str(s.get("title", songwriter.THEMES[theme]))[:50], "lines": lines})
        k = "ai:" + theme + ":" + hashlib.sha1(json.dumps(songs).encode()).hexdigest()[:12]
        if k in used:
            return None
        return {"key": k, "theme": theme, "topic": str(data.get("topic", songs[0]["title"]))[:40], "songs": songs}
    except Exception as e:
        log(f"   ! AI songwriter failed ({e}) - using the built-in songwriter")
        return None


# ---------------------------------------------------------------- timeline
def intro_text(theme, song):
    return INTROS[theme].format(t=song["title"].replace(":", ","))


def build_timeline(ep, fmt, clips, bar):
    """Place every voice line on the musical beat. clips: text -> (dur, words, wav)."""
    t, items = 0.0, []
    short = fmt == "short"
    for si, song in enumerate(ep["songs"]):
        intro = clips[intro_text(ep["theme"], song)]
        card_len = max(bar if short else 2 * bar, math.ceil((intro[0] + 0.5) / bar) * bar)
        items.append({"type": "title", "song": si, "start": t, "end": t + card_len, "voice_at": t + 0.25})
        t += card_len
        for li, line in enumerate(song["lines"]):
            dur = clips[line["text"]][0]
            nb = max(1, math.ceil((dur + 0.15) / bar))
            items.append({"type": "line", "song": si, "line": li, "start": t, "end": t + nb * bar, "voice_at": t + 0.02})
            t += nb * bar
    outro = clips[OUTRO["bedtime" if ep["theme"] == "bedtime" else "default"]]
    end_len = max(2 * bar, outro[0] + 1.6, 4.5)
    items.append({"type": "end", "start": t, "end": t + end_len, "voice_at": t + 0.3})
    return {"items": items, "duration": t + end_len}


def honest_topic(ep):
    """Title topic that matches the songs really in the video (e.g. 'ABC Song A to M')."""
    songs = ep["songs"]
    if ep["theme"] == "abc":
        first = songs[0]["title"].split("to")[0].split(":")[-1].strip()
        last = songs[-1]["title"].split("to")[-1].strip()
        return f"ABC Song {first} to {last}"
    if len(songs) == 1:
        return songs[0]["title"]
    return ep["topic"]


def fit_length(ep, fmt, clips, bar):
    """Shorts: under 59 s. Full videos: at most 5 minutes."""
    tl = build_timeline(ep, fmt, clips, bar)
    if fmt == "short":
        song = ep["songs"][0]
        while tl["duration"] > 58.5:
            verses = [i for i, l in enumerate(song["lines"]) if l["kind"] == "verse"]
            mid_chorus = [i for i, l in enumerate(song["lines"][:-2]) if l["kind"] == "chorus"]
            if len(verses) > 4:
                cut = set(verses[-2:])  # drop the last verse pair (the closing chorus stays)
            elif mid_chorus:
                cut = set(mid_chorus[:2])  # drop a chorus from the middle
            else:
                break
            song["lines"] = [l for i, l in enumerate(song["lines"]) if i not in cut]
            tl = build_timeline(ep, fmt, clips, bar)
    else:
        while tl["duration"] > 300:
            cut_done = False
            for song in ep["songs"]:
                mid = [i for i, l in enumerate(song["lines"][:-2]) if l["kind"] == "chorus"]
                if mid:
                    song["lines"] = [l for i, l in enumerate(song["lines"]) if i not in set(mid[:2])]
                    cut_done = True
                    break
            if not cut_done:
                if len(ep["songs"]) <= 1:
                    break
                ep["songs"].pop()
                ep["topic"] = honest_topic(ep)
            tl = build_timeline(ep, fmt, clips, bar)
        n = 0
        while tl["duration"] < 120 and n < 3:  # too short? sing a song again
            again = dict(ep["songs"][n % len(ep["songs"])])
            again["title"] = again["title"].split(" (")[0] + " (Sing It Again!)"
            ep["songs"].append(again)
            n += 1
            tl = build_timeline(ep, fmt, clips, bar)
    return tl


# ---------------------------------------------------------------- YouTube
def make_title(cfg, fmt, ep):
    base = cfg["short_title"] if fmt == "short" else cfg["full_title"]
    if not cfg.get("add_song_name_to_title", True):
        return base[:100]
    topic = ep["topic"].replace(":", " -")
    title = f"{topic} | {base}"
    if len(title) > 100:
        title = f"{topic[: max(10, 100 - len(base) - 4)].rstrip()} | {base}"
    return title[:100]


def make_description(cfg, ep):
    songs = "\n".join(f"🎵 {s['title']}" for s in ep["songs"])
    tags = " ".join(cfg["hashtags"])
    return f"{cfg['description']}\n\nIn this video:\n{songs}\n\n{tags}"[:4900]


def upload_to_youtube(video, title, description, tags, cfg, thumbnail=None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
    missing = [k for k in need if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing YouTube secrets: " + ", ".join(missing))
    creds = Credentials(None, refresh_token=os.getenv("YT_REFRESH_TOKEN"),
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.getenv("YT_CLIENT_ID"), client_secret=os.getenv("YT_CLIENT_SECRET"),
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {"title": title, "description": description, "tags": tags,
                    "categoryId": str(cfg.get("category_id", "27")), "defaultLanguage": "en",
                    "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": cfg.get("privacy", "public"),
                   "selfDeclaredMadeForKids": True,  # REQUIRED for children's content (COPPA)
                   "containsSyntheticMedia": bool(cfg.get("contains_synthetic_media", False)),
                   "embeddable": True},
    }
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"   uploading... {int(status.progress() * 100)}%")
    vid = resp["id"]
    if thumbnail:
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg")).execute()
            log("   thumbnail set")
        except Exception as e:
            log(f"   (thumbnail skipped - YouTube needs a phone-verified channel for custom thumbnails: {str(e)[:120]})")
    return vid


# ---------------------------------------------------------------- main
def make_one(ep, fmt, theme, cfg, args, rng, history, slot_name=None, remake_of=None):
    """Make one video for an episode, upload it (unless --no-upload) and log it."""
    log(f"Episode: {ep['topic']}  ({sum(len(s['lines']) for s in ep['songs'])} lines, {len(ep['songs'])} song(s))")
    run = OUT / dt.datetime.now().strftime("run_%Y%m%d_%H%M%S_%f")
    (run / "voice").mkdir(parents=True, exist_ok=True)
    short = fmt == "short"
    W, H = (1080, 1920) if short else (1920, 1080)

    # ---- voice + music settings
    lullaby = theme == "bedtime"
    voice = cfg.get("voice", "en-US-AnaNeural")
    if voice == "random":
        voice = rng.choice(list(VOICES))
    style = "gentle" if lullaby else cfg.get("voice_style", "cheerful")
    bpm = 76 if lullaby else rng.choice([96, 100, 104])
    bar = 4 * 60 / bpm
    base_seed = rng.randint(1, 10 ** 6)
    mood = "lullaby" if lullaby else "happy"
    key_root = pick_key(mood, base_seed)
    singing = bool(cfg.get("singing", True))
    log(f"Voice: {voice} ({'singing' if singing else style}), music {bpm} BPM")
    clips = {}  # text -> (duration, word timings, wav path). Repeated lines (chorus) are made once.
    sung_count = [0]

    def say(text, sung):
        if text in clips:
            return
        wav = run / "voice" / f"line{len(clips):03d}.wav"
        if sung and singing:
            dur, words, ok = sing_line(text, voice, "singing", wav, bpm, key_root, gentle=lullaby,
                                       allow_silent=args.allow_silent_voice)
            sung_count[0] += int(ok)
        else:
            dur, words = speak(text, voice, style, wav, allow_silent=args.allow_silent_voice)
        clips[text] = (dur, words, str(wav))

    for song in ep["songs"]:
        say(intro_text(theme, song), False)
        for line in song["lines"]:
            say(line["text"], True)
    say(OUTRO["bedtime" if lullaby else "default"], False)
    log(f"Voice clips made: {len(clips)} ({sung_count[0]} sung)")

    tl = fit_length(ep, fmt, clips, bar)
    log(f"Video length: {tl['duration']:.1f} s")

    # ---- pictures
    style_key = args.style or cfg.get("art_style", "picture_book")
    style_txt = ART_STYLES.get(style_key, ART_STYLES["picture_book"])
    provider = args.images or cfg.get("image_provider", "cartoon")
    gw, gh = (720, 1280) if short else (1280, 720)
    scene_imgs, scene_layers, scenes = {}, {}, []
    for song in ep["songs"]:
        for line in song["lines"]:
            if line["scene_id"] not in [x[0] for x in scenes]:
                scenes.append((line["scene_id"], line))
    log(f"Pictures to make: {len(scenes)} ({provider}, {style_key})")
    for n, (sid, line) in enumerate(scenes, 1):
        if provider == "cartoon":
            L = build_scene(line, theme, W, H, short, base_seed + n, OUT / "cache", night=lullaby)
            scene_layers[sid], scene_imgs[sid] = L, L["img"]
            continue
        night = " Soft night-time colors, calm and sleepy." if lullaby else ""
        # One clear subject, no AI-drawn characters (those come out strange). Wiggle is added by code.
        prompt = f"{style_txt}. {line['scene']}.{night} {SAFE_TAIL}"
        scene_imgs[sid] = str(generate_image(prompt, gw, gh, base_seed + n, provider, OUT / "cache", theme=theme,
                                             scene_hint=line["scene"], log=log))
        log(f"   picture {n}/{len(scenes)} ok")

    # ---- timeline -> visual segments, captions, glyphs, cards
    visuals, captions, glyphs, cards, placements = [], [], [], [], []
    for it in tl["items"]:
        if it["type"] == "title":
            song = ep["songs"][it["song"]]
            img = scene_imgs[song["lines"][0]["scene_id"]]
            visuals.append({"start": it["start"], "end": it["end"], "img": img, "sid": f"title{it['song']}"})
            cards.append({"start": it["start"], "end": it["end"], "text": song["title"].split(":")[0],
                          "sub": song["title"].split(":")[1].strip() if ":" in song["title"] else cfg["channel_name"]})
            placements.append((it["voice_at"], clips[intro_text(theme, song)][2]))
        elif it["type"] == "line":
            line = ep["songs"][it["song"]]["lines"][it["line"]]
            sid = line["scene_id"]
            if visuals and visuals[-1]["sid"] == sid:
                visuals[-1]["end"] = it["end"]
            else:
                visuals.append({"start": it["start"], "end": it["end"], "img": scene_imgs[sid], "sid": sid})
            dur, words, wav = clips[line["text"]]
            placements.append((it["voice_at"], wav))
            if cfg.get("show_captions", True):
                captions.append({"start": it["start"], "end": it["end"] - 0.05,
                                 "words": [(it["voice_at"] + a, it["voice_at"] + b, w) for a, b, w in words]})
            if line.get("big"):
                if glyphs and glyphs[-1]["text"] == line["big"] and abs(glyphs[-1]["end"] - it["start"]) < 0.01:
                    glyphs[-1]["end"] = it["end"]
                else:
                    glyphs.append({"start": it["start"], "end": it["end"], "text": line["big"],
                                   "color": line.get("big_color")})
        else:  # end card
            last = ep["songs"][-1]["lines"][-1]["scene_id"]
            visuals.append({"start": it["start"], "end": it["end"], "img": scene_imgs[last], "sid": "end"})
            cards.append({"start": it["start"], "end": it["end"], "kind": "subscribe",
                          "text": "Sweet dreams!" if lullaby else "Like & Subscribe!", "sub": cfg["channel_name"]})
            placements.append((it["voice_at"], clips[OUTRO["bedtime" if lullaby else "default"]][2]))
    for v in visuals:  # stable motion per segment
        sid = v["sid"]
        if sid.startswith("title"):
            sid = ep["songs"][int(sid[5:])]["lines"][0]["scene_id"]
        elif sid == "end":
            sid = ep["songs"][-1]["lines"][-1]["scene_id"]
        if sid in scene_layers:
            v["layers"] = scene_layers[sid]
        v["motion_seed"] = int(hashlib.md5(f"{v['sid']}{v['start']}".encode()).hexdigest()[:6], 16)

    # ---- sound
    log("Making music and mixing the soundtrack...")
    audio = build_soundtrack(placements, tl["duration"], bpm, mood, cfg.get("music_volume", 0.35), run,
                             seed=base_seed, root=key_root)

    # ---- video
    safe = re.sub(r"[^A-Za-z0-9]+", "_", ep["topic"]).strip("_")[:40]
    out = run / f"{fmt}_{safe}.mp4"
    log(f"Rendering {W}x{H} video...")
    rd = Renderer(W, H, 30, cfg.get("watermark_text", ""), short=short,
                  mascot=cfg.get("consistent_characters", True), bpm=bpm, sleepy=lullaby)
    rd.flat = bool(scene_layers)
    rd.render(visuals, captions, glyphs, cards, tl["duration"], audio, out, log=log)
    log(f"Video ready: {out}")
    (OUT / "latest.txt").write_text(str(out), encoding="utf-8")
    thumb = None
    if not short:
        thumb = make_thumbnail(scene_imgs[ep["songs"][0]["lines"][0]["scene_id"]], ep["topic"],
                               cfg["channel_name"], run / "thumbnail.jpg")

    title = make_title(cfg, fmt, ep)
    description = make_description(cfg, ep)
    if scene_layers:
        description = (description + "\n\n" + ART_CREDIT)[:4990]
    tags = [h.lstrip("#") for h in cfg["hashtags"]] + [ep["topic"], "Wiggle and Learn TV"]
    (run / "youtube_info.txt").write_text(f"{title}\n\n{description}\n\nTags: {', '.join(tags)}", encoding="utf-8")
    log(f"Title: {title}")

    entry = {"key": ep["key"], "theme": theme, "format": fmt, "topic": ep["topic"], "slot": slot_name,
             "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "video_id": None}
    if remake_of:
        entry["remake_of"] = remake_of
    if args.no_upload:
        log("--no-upload: video NOT posted. Open the file above to watch it.")
        return out, None
    vid = upload_to_youtube(out, title, description, tags, cfg, thumb)
    entry["video_id"] = vid
    history["posted"].append(entry)
    if remake_of:
        for p in history["posted"]:
            if p.get("video_id") == remake_of:
                p["replaced_by"] = vid
    LOG.write_text(json.dumps(history, indent=2), encoding="utf-8")
    link = f"https://youtube.com/shorts/{vid}" if short else f"https://youtu.be/{vid}"
    log(f"Uploaded! {link}")
    return out, vid


def main():
    ap = argparse.ArgumentParser(description="Wiggle & Learn TV cartoon maker")
    ap.add_argument("--format", choices=["short", "full", "mix"], help="short / full / mix (random)")
    ap.add_argument("--slot", help="schedule slot name, e.g. 0730 (settings for that slot come from config.json)")
    ap.add_argument("--theme", help="abc, counting, colors, animals, bedtime, habits or random")
    ap.add_argument("--style", help="art style: " + ", ".join(ART_STYLES))
    ap.add_argument("--images", help="cartoon (default, no AI) / pollinations / openai / builtin")
    ap.add_argument("--no-upload", action="store_true", help="make the video only (for testing)")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--remake-all", action="store_true",
                    help="make NEW fixed versions of every posted video that hasn't been remade yet")
    ap.add_argument("--remake-limit", type=int, default=0, help="with --remake-all: only this many (0 = all)")
    ap.add_argument("--allow-silent-voice", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    cfg = load_config()
    history = load_log()
    seed = args.seed if args.seed is not None else int(time.time())
    rng = random.Random(seed)

    if args.remake_all:
        todo = [p for p in history["posted"]
                if p.get("video_id") and not p.get("replaced_by") and not p.get("remake_of")]
        if args.remake_limit:
            todo = todo[: args.remake_limit]
        log(f"=== Remaking {len(todo)} posted video(s) with the new singing + look ===")
        made = 0
        for p in todo:
            ep = songwriter.episode_from_key(p["key"])
            if ep is None:
                log(f"Skipping {p['topic']} ({p['video_id']}) - this song is no longer used.")
                continue
            log(f"--- Remake of {p['topic']} (old video {p['video_id']}) ---")
            make_one(ep, p["format"], ep["theme"], cfg, args, random.Random(p["key"]), history,
                     slot_name=p.get("slot"), remake_of=p["video_id"])
            made += 1
        log(f"Done: {made} video(s) remade.")
        return

    slot = cfg["slots"].get(args.slot or "", {})
    fmt = args.format or slot.get("format") or "short"
    if slot.get("format") in ("short", "full", "mix") and args.slot:
        fmt = slot["format"]  # what you chose in the dashboard wins over the workflow default
    if fmt == "mix":
        fmt = random.choice(["short", "full"])
    theme = args.theme or (slot.get("theme") if slot.get("theme") not in (None, "", "settings") else cfg["theme"])

    used = [p["key"] for p in history["posted"]]  # in posting order (oldest first)
    recent = [p["theme"] for p in history["posted"][-3:]]
    if theme in (None, "", "random"):
        pool = [t for t in cfg.get("random_themes", []) if t in songwriter.THEMES] or list(songwriter.THEMES)
        theme = rng.choice([t for t in pool if t not in recent[-1:]] or pool)

    log(f"=== Wiggle & Learn TV | format={fmt} | theme={theme} | slot={args.slot or '-'} ===")
    ep = None
    if cfg.get("lyrics_source") == "ai":
        ep = ai_episode(theme, fmt, used)
    if ep is None:
        ep = songwriter.pick_episode(theme, fmt, used, seed=seed)
    make_one(ep, fmt, theme, cfg, args, rng, history, slot_name=args.slot)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
