"""
Wiggle & Learn TV - video renderer
==================================
Draws every frame with OpenCV and pipes it into FFmpeg:
  * slow zoom / pan on each picture ("Ken Burns" motion) with soft cross-fades
  * big bouncy letters / numbers / colour words that pop in
  * sing-along captions: the word being sung turns yellow and hops up
  * title cards, an end card and a small channel label (watermark)
"""
import math
import random
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw

from visuals import font, mascot_sprite, pill_sprite, text_sprite

RAINBOW = [(255, 80, 80), (255, 160, 40), (255, 214, 10), (90, 200, 90), (60, 160, 255), (170, 100, 240), (255, 110, 190)]


# ---------------------------------------------------------------- helpers
def to_bgra(pil_img):
    a = np.asarray(pil_img.convert("RGBA")).astype(np.float32)
    rgb = a[:, :, [2, 1, 0]]
    alpha = a[:, :, 3:4] / 255.0
    return rgb, alpha


def blit(frame, sprite, cx, cy, opacity=1.0):
    """Paste an RGBA sprite (rgb, alpha) centred at (cx, cy)."""
    rgb, alpha = sprite
    h, w = alpha.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    fx0, fy0 = max(0, x0), max(0, y0)
    fx1, fy1 = min(frame.shape[1], x0 + w), min(frame.shape[0], y0 + h)
    if fx1 <= fx0 or fy1 <= fy0:
        return
    sx0, sy0 = fx0 - x0, fy0 - y0
    a = alpha[sy0:sy0 + fy1 - fy0, sx0:sx0 + fx1 - fx0] * opacity
    roi = frame[fy0:fy1, fx0:fx1].astype(np.float32)
    roi = roi * (1 - a) + rgb[sy0:sy0 + fy1 - fy0, sx0:sx0 + fx1 - fx0] * a
    frame[fy0:fy1, fx0:fx1] = roi.astype(np.uint8)


def scale_sprite(sprite, k):
    rgb, alpha = sprite
    if abs(k - 1) < 0.01:
        return sprite
    h, w = alpha.shape[:2]
    nw, nh = max(1, int(w * k)), max(1, int(h * k))
    return (cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR),
            cv2.resize(alpha, (nw, nh), interpolation=cv2.INTER_LINEAR)[:, :, None])


def xform(sprite, sx, sy, angle=0.0):
    """Stretch (sx, sy) and turn (degrees) a sprite around its centre."""
    rgb, alpha = sprite
    if abs(sx - 1) < 0.005 and abs(sy - 1) < 0.005 and abs(angle) < 0.2:
        return sprite
    h, w = alpha.shape[:2]
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    nw = int(abs(w * sx * ca) + abs(h * sy * sa)) + 2
    nh = int(abs(w * sx * sa) + abs(h * sy * ca)) + 2
    M = np.float32([[sx * ca, -sy * sa, 0], [sx * sa, sy * ca, 0]])
    M[0, 2] = nw / 2 - (M[0, 0] * w / 2 + M[0, 1] * h / 2)
    M[1, 2] = nh / 2 - (M[1, 0] * w / 2 + M[1, 1] * h / 2)
    r = cv2.warpAffine(rgb, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    al = cv2.warpAffine(alpha, M, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return r, al.reshape(nh, nw, 1)


def load_sprite(path, size):
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    img = cv2.resize(img, (int(size), int(size)), interpolation=cv2.INTER_AREA)
    if img.shape[2] == 3:
        img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
    return img[:, :, :3].astype(np.float32), img[:, :, 3:4].astype(np.float32) / 255.0


def ease_out_back(x):
    c1, c3 = 1.70158, 2.70158
    x = min(1.0, max(0.0, x))
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def word_sprite(word, size, fill, stroke):
    """Word image with a fixed line height, so all words sit on the same baseline."""
    f = font(size)
    sw = max(4, size // 8)
    asc, desc = f.getmetrics()
    w = int(f.getlength(word)) + sw * 2 + 8
    h = asc + desc + sw * 2 + 8
    img = Image.new("RGBA", (w, h + size // 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((sw + 4, sw + 4 + size // 12), word, font=f, fill=(0, 0, 0, 90), stroke_width=sw, stroke_fill=(0, 0, 0, 90))
    d.text((sw + 4, sw + 4), word, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
    return to_bgra(img)


def _thumb_icon(d, x, y, s, color):
    """Simple thumbs-up drawn from shapes (s = icon height)."""
    d.rounded_rectangle([x, y + s * 0.42, x + s * 0.22, y + s], radius=int(s * 0.05), fill=color)           # cuff
    d.rounded_rectangle([x + s * 0.28, y + s * 0.38, x + s * 0.9, y + s], radius=int(s * 0.12), fill=color)  # fist
    d.rounded_rectangle([x + s * 0.34, y, x + s * 0.56, y + s * 0.55], radius=int(s * 0.11), fill=color)     # thumb


def _bell_icon(d, x, y, s, color):
    d.pieslice([x, y, x + s, y + s * 1.4], 180, 360, fill=color)
    d.rectangle([x, y + s * 0.68, x + s, y + s * 0.85], fill=color)
    d.polygon([(x - s * 0.12, y + s * 0.85), (x + s * 1.12, y + s * 0.85), (x + s, y + s * 0.72), (x, y + s * 0.72)], fill=color)
    d.ellipse([x + s * 0.38, y + s * 0.82, x + s * 0.62, y + s * 1.05], fill=color)


def button_sprite(kind, size, pressed=False):
    """'like' or 'subscribe' button. pressed=True shows the tapped state."""
    f = font(size)
    if kind == "like":
        label, bg, fg = ("LIKED!" if pressed else "LIKE"), ((40, 120, 235) if pressed else (255, 255, 255)), \
            ((255, 255, 255) if pressed else (40, 120, 235))
    else:
        label, bg, fg = ("SUBSCRIBED" if pressed else "SUBSCRIBE"), ((150, 150, 160) if pressed else (230, 30, 40)), (255, 255, 255)
    tw = int(f.getlength(label))
    icon = int(size * 1.05)
    pad = int(size * 0.55)
    W, H = pad + icon + int(size * 0.35) + tw + pad, int(size * 1.9)
    img = Image.new("RGBA", (W + 12, H + 14), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 12, W + 6, H + 12], radius=H // 2, fill=(0, 0, 0, 70))      # shadow
    d.rounded_rectangle([6, 4, W + 6, H + 4], radius=H // 2, fill=bg, outline=(255, 255, 255), width=max(3, size // 12))
    iy = 4 + (H - icon) // 2
    if kind == "like":
        _thumb_icon(d, 6 + pad, iy, icon, fg)
    else:
        _bell_icon(d, 6 + pad + icon * 0.1, iy + icon * 0.05, icon * 0.8, fg)
    asc, desc = f.getmetrics()
    d.text((6 + pad + icon + int(size * 0.35), 4 + (H - asc - desc * 0.4) // 2), label, font=f, fill=fg)
    return to_bgra(img)


# ---------------------------------------------------------------- the renderer
class Renderer:
    def __init__(self, W, H, fps, watermark="", short=True, mascot=True, bpm=100, sleepy=False):
        self.W, self.H, self.fps, self.short = W, H, fps, short
        self.beat = 60.0 / bpm
        self.sleepy = sleepy
        self.mascot = to_bgra(mascot_sprite(80 if short else 60, sleepy=sleepy)) if mascot else None
        self.cover_cache = {}
        self.flat = False   # True = flat cartoon scenes (Wiggle stands on the grass)
        self.wm = to_bgra(pill_sprite(watermark, 34 if short else 30)) if watermark else None
        self.cap_size = 74 if short else 60
        self.cap_cache = {}
        self.glyph_cache = {}

    # --- pictures with motion
    def cover(self, path):
        if path not in self.cover_cache:
            img = cv2.imread(str(path))
            s = max(self.W / img.shape[1], self.H / img.shape[0])
            img = cv2.resize(img, (int(img.shape[1] * s) + 2, int(img.shape[0] * s) + 2), interpolation=cv2.INTER_CUBIC)
            y0, x0 = (img.shape[0] - self.H) // 2, (img.shape[1] - self.W) // 2
            self.cover_cache[path] = img[y0:y0 + self.H, x0:x0 + self.W].copy()
        return self.cover_cache[path]

    def moving_picture(self, seg, t):
        if seg.get("layers"):
            return self.cartoon_picture(seg, t)
        src = self.cover(seg["img"])
        r = random.Random(seg.get("motion_seed", 0))
        mode = seg.setdefault("mode", r.choice(["in", "out", "left", "right", "in", "up"]))
        u = smooth((t - seg["start"]) / max(0.1, seg["end"] - seg["start"]))
        W, H, zoom = self.W, self.H, 0.12
        if mode == "in":
            s, px, py = 1 + zoom * u, W / 2 + W * 0.03 * u, H / 2 - H * 0.02 * u
        elif mode == "out":
            s, px, py = 1 + zoom * (1 - u), W / 2, H / 2
        elif mode in ("left", "right"):
            s = 1 + zoom
            span = W / 2 - W / (2 * s)
            px = W / 2 + (span * (2 * u - 1) * (1 if mode == "right" else -1)) * 0.9
            py = H / 2
        else:  # up
            s = 1 + zoom
            span = H / 2 - H / (2 * s)
            px, py = W / 2, H / 2 + span * (1 - 2 * u) * 0.9
        px = min(max(px, W / (2 * s)), W - W / (2 * s))
        py = min(max(py, H / (2 * s)), H - H / (2 * s))
        M = np.float32([[s, 0, W / 2 - s * px], [0, s, H / 2 - s * py]])
        return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    # --- flat cartoon scene: background + animated objects (see art.py)
    def scene_parts(self, seg):
        if "_parts" not in seg:
            L = seg["layers"]
            bg = cv2.imread(L["bg"])
            r = random.Random(seg.get("motion_seed", 0))
            items = []
            for o in L["items"]:
                sp = load_sprite(o["file"], o["size"])
                items.append(dict(o, sprite=sp, phase=r.uniform(0, 6.28)))
            clouds = []
            if L.get("clouds"):
                from art import cloud_sprite
                for k in range(3 if self.short else 4):
                    wdt = self.W * r.uniform(0.22, 0.32) * (1 if self.short else 0.6)
                    clouds.append({"sprite": to_bgra(cloud_sprite(wdt, L.get("night"))),
                                   "x": r.uniform(0, self.W), "y": self.H * r.uniform(0.06, 0.3),
                                   "v": self.W * r.uniform(0.012, 0.03) * (0.5 if L.get("night") else 1)})
            shadow = Image.new("RGBA", (200, 60), (0, 0, 0, 0))
            ImageDraw.Draw(shadow).ellipse([4, 4, 196, 56], fill=(0, 0, 0, 70))
            seg["_parts"] = {"bg": bg, "items": items, "clouds": clouds, "shadow": to_bgra(shadow)}
        return seg["_parts"]

    def cartoon_picture(self, seg, t):
        P = self.scene_parts(seg)
        W, H = self.W, self.H
        u = smooth((t - seg["start"]) / max(0.1, seg["end"] - seg["start"]))
        s = 1 + 0.035 * u                                   # very gentle push-in
        M = np.float32([[s, 0, W / 2 * (1 - s)], [0, s, H * 0.6 * (1 - s)]])
        frame = cv2.warpAffine(P["bg"], M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        for c in P["clouds"]:
            cw = c["sprite"][1].shape[1]
            x = (c["x"] + c["v"] * t) % (W + cw) - cw / 2
            blit(frame, c["sprite"], x, c["y"], 0.95)
        beat = self.beat
        for i, o in enumerate(P["items"]):
            age = t - seg["start"] - max(0.0, o["delay"])
            if o["delay"] >= 0 and age < 0:
                continue
            pop = 1.0 if o["delay"] < 0 else ease_out_back(age / 0.45)
            if pop <= 0.02:
                continue
            size, x, y = o["size"], o["x"], o["y"]
            kind = o["kind"]
            sx = sy = pop
            ang, dy, dx, lift = 0.0, 0.0, 0.0, 0.0
            if kind == "hop":
                ph = ((t + (i % 2) * beat) % (2 * beat)) / (2 * beat)   # neighbours take turns
                lift = abs(math.sin(math.pi * ph))
                dy = -lift * size * 0.13
                squash = (1 - lift) ** 8
                sx *= 1 + 0.10 * squash
                sy *= 1 - 0.10 * squash
                ang = math.sin(2 * math.pi * ph) * 4
            elif kind == "float":
                dy = math.sin(2 * math.pi * t / (beat * 4) + o["phase"]) * size * 0.07
                ang = math.sin(2 * math.pi * t / (beat * 6) + o["phase"]) * 6
            elif kind == "swim":
                dx = math.sin(2 * math.pi * t / (beat * 8) + o["phase"]) * size * 0.35
                dy = math.sin(2 * math.pi * t / (beat * 3) + o["phase"]) * size * 0.06
                ang = math.cos(2 * math.pi * t / (beat * 3) + o["phase"]) * 5
            else:  # sway (sleepy)
                ang = math.sin(2 * math.pi * t / (beat * 8) + o["phase"]) * 4
                br = 1 + 0.025 * math.sin(2 * math.pi * t / (beat * 4) + o["phase"])
                sx *= br
                sy *= br
            if kind in ("hop", "sway"):
                sh = scale_sprite(P["shadow"], size * 0.75 * (1 - 0.35 * lift) * pop / 200)
                blit(frame, sh, x + dx, y + size * 0.47, 1.0)
            sp = xform(o["sprite"], sx, sy, ang)
            bottom = y + size / 2
            cy = bottom - size * sy / 2 + dy if kind == "hop" else y + dy
            blit(frame, sp, x + dx, cy)
        return frame

    # --- captions
    def caption_layout(self, idx, cap):
        if idx in self.cap_cache:
            return self.cap_cache[idx]
        size = self.cap_size
        words = [w for _, _, w in cap["words"]]
        normal = [word_sprite(w, size, (255, 255, 255), (90, 30, 140)) for w in words]
        active = [word_sprite(w, int(size * 1.10), (255, 214, 10), (205, 40, 110)) for w in words]
        maxw = self.W * (0.80 if self.short else 0.86)
        space = size * 0.30
        rows, cur, curw = [], [], 0
        for i, sp in enumerate(normal):
            ww = sp[1].shape[1]
            if cur and curw + space + ww > maxw:
                rows.append((cur, curw)); cur, curw = [], 0
            curw = curw + (space if cur else 0) + ww
            cur.append(i)
        if cur:
            rows.append((cur, curw))
        line_h = normal[0][1].shape[0] * 0.9
        cy0 = self.H * (0.70 if self.short else 0.82) - (len(rows) - 1) * line_h / 2
        cx_mid = self.W / 2 - (30 if self.short else 0)
        pos = {}
        for r_i, (idxs, rw) in enumerate(rows):
            x = cx_mid - rw / 2
            for i in idxs:
                ww = normal[i][1].shape[1]
                pos[i] = (x + ww / 2, cy0 + r_i * line_h)
                x += ww + space
        self.cap_cache[idx] = (normal, active, pos)
        return self.cap_cache[idx]

    def draw_caption(self, frame, idx, cap, t):
        normal, active, pos = self.caption_layout(idx, cap)
        fade = min(1.0, (t - cap["start"] + 0.15) / 0.15, (cap["end"] - t) / 0.15)
        if fade <= 0:
            return
        words = cap["words"]
        cur = -1
        for i, (ws, we, _) in enumerate(words):
            if t >= ws - 0.03:
                cur = i
        for i in range(len(words)):
            cx, cy = pos[i]
            if i == cur and t <= words[-1][1] + 0.35:
                hop = math.sin(math.pi * min(1.0, max(0.0, (t - words[i][0]) / 0.24)))
                blit(frame, active[i], cx, cy - hop * self.cap_size * 0.28, fade)
            else:
                blit(frame, normal[i], cx, cy, fade)

    # --- big letters / numbers / words
    def glyph(self, g):
        key = (g["text"], g.get("color"))
        if key not in self.glyph_cache:
            n = len(g["text"])
            size = int((420 if self.short else 300) * (1 if n <= 2 else min(1, 3.2 / n + 0.25)))
            col = tuple(g["color"]) if g.get("color") else RAINBOW[sum(map(ord, g["text"])) % len(RAINBOW)]
            self.glyph_cache[key] = to_bgra(text_sprite(g["text"], size, fill=col, stroke=(255, 255, 255), stroke_w=max(8, size // 14)))
        return self.glyph_cache[key]

    def draw_glyph(self, frame, g, t):
        sp = self.glyph(g)
        maxw = self.W * (0.86 if self.short else 0.42)
        if sp[1].shape[1] > maxw:  # long words (PURPLE, CIRCLE...) are shrunk to fit
            sp = scale_sprite(sp, maxw / sp[1].shape[1])
            self.glyph_cache[(g["text"], g.get("color"))] = sp
        k = ease_out_back((t - g["start"]) / 0.45)
        out = min(1.0, (g["end"] - t) / 0.2)
        if k <= 0.02 or out <= 0:
            return
        bob = math.sin((t - g["start"]) * 2 * math.pi / 1.3) * 10
        if self.short:
            cx, cy = self.W / 2, self.H * 0.2
        else:
            cx, cy = max(self.W * 0.17, sp[1].shape[1] / 2 + 50), self.H * 0.25
        blit(frame, scale_sprite(sp, max(0.05, k)), cx, cy + bob, out)

    # --- title / end cards
    def card_sprites(self, card):
        if "_sprites" not in card:
            words, rows, cur = card["text"].split(), [], ""
            limit = 13 if self.short else 22
            for w in words:
                test = (cur + " " + w).strip()
                if len(test) > limit and cur:
                    rows.append(cur); cur = w
                else:
                    cur = test
            rows.append(cur)
            size = 136 if self.short else 116
            card["_sprites"] = [to_bgra(text_sprite(r, size, fill=RAINBOW[(i * 2 + 2) % len(RAINBOW)], stroke=(255, 255, 255),
                                                    stroke_w=14)) for i, r in enumerate(rows)]
            card["_sub"] = to_bgra(pill_sprite(card.get("sub", ""), 46 if self.short else 40,
                                               bg=(255, 80, 140, 235), fg=(255, 255, 255))) if card.get("sub") else None
        return card["_sprites"], card["_sub"]

    def draw_card(self, frame, card, t):
        rows, sub = self.card_sprites(card)
        out = min(1.0, (card["end"] - t) / 0.3)
        total_h = sum(r[1].shape[0] * 0.85 for r in rows)
        y = self.H * (0.42 if self.short else 0.42) - total_h / 2
        for i, sp in enumerate(rows):
            k = ease_out_back((t - card["start"] - 0.12 * i) / 0.5)
            h = sp[1].shape[0]
            if k > 0.02:
                blit(frame, scale_sprite(sp, k), self.W / 2, y + h / 2 + math.sin((t + i) * 3) * 6, out)
            y += h * 0.85
        if card.get("kind") == "subscribe":
            self.draw_like_subscribe(frame, card, t, y + (70 if self.short else 40), out)
            y += 420 if self.short else 175
        if sub is not None:
            k = ease_out_back((t - card["start"] - 0.4) / 0.5)
            if k > 0.02:
                blit(frame, scale_sprite(sub, k), self.W / 2, y + 60, out)

    def draw_like_subscribe(self, frame, card, t, y0, out):
        """Like + Subscribe buttons pop in, a finger-tap ripple 'presses' each one."""
        if "_btn" not in card:
            size = 64 if self.short else 50
            card["_btn"] = {k: (button_sprite(k, size), button_sprite(k, size, True)) for k in ("like", "subscribe")}
        dt = t - card["start"]
        tap = {"like": 1.3, "subscribe": 2.2}
        if self.short:
            spots = {"like": (self.W / 2, y0 + 60), "subscribe": (self.W / 2, y0 + 230)}
        else:
            spots = {"like": (self.W * 0.36, y0 + 50), "subscribe": (self.W * 0.62, y0 + 50)}
        for i, k in enumerate(("like", "subscribe")):
            pop = ease_out_back((dt - 0.35 - 0.2 * i) / 0.5)
            if pop <= 0.02:
                continue
            normal, pressed = card["_btn"][k]
            since = dt - tap[k]
            sp = pressed if since >= 0 else normal
            squish = 1 - 0.12 * math.sin(math.pi * min(1, max(0, since) / 0.25)) if 0 <= since < 0.25 else 1
            cx, cy = spots[k]
            blit(frame, scale_sprite(sp, pop * squish), cx, cy, out)
            if 0 <= since < 0.6:  # tap ripple
                rr = int(30 + 140 * since)
                ov = frame.copy()
                cv2.circle(ov, (int(cx + 90), int(cy + 10)), rr, (255, 255, 255), max(3, int(14 * (1 - since / 0.6))), cv2.LINE_AA)
                cv2.addWeighted(ov, 0.7, frame, 0.3, 0, dst=frame)

    # --- Wiggle the caterpillar dances on the beat
    def draw_mascot(self, frame, t):
        rgb, alpha = self.mascot
        h, w = alpha.shape[:2]
        if self.sleepy:
            dy = math.sin(t * 2 * math.pi / (self.beat * 4)) * 6      # slow, sleepy sway
            k = 1.0
        else:
            ph = (t % self.beat) / self.beat
            dy = -abs(math.sin(math.pi * ph)) * h * 0.16                 # hop on every beat
            k = 1 + 0.04 * math.cos(2 * math.pi * ph)                    # little squash
        if self.short:
            cx, cy = 30 + w / 2, self.H * (0.62 if self.flat else 0.56) - (h * 0.3 if self.flat else 0)
        else:
            cx, cy = self.W - 40 - w / 2, self.H * 0.2
        blit(frame, scale_sprite(self.mascot, k), cx, cy + dy, 1.0)

    # --- main loop
    def render(self, visuals, captions, glyphs, cards, duration, audio_path, out_path, log=print):
        W, H, fps = self.W, self.H, self.fps
        n = int(duration * fps)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
               "-r", str(fps), "-i", "-", "-i", str(audio_path), "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
               "-movflags", "+faststart", str(out_path)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        vi = ci = 0
        fade = 0.35
        for i in range(n):
            t = i / fps
            while vi + 1 < len(visuals) and t >= visuals[vi + 1]["start"]:
                vi += 1
            seg = visuals[vi]
            frame = self.moving_picture(seg, t)
            if vi > 0 and t - seg["start"] < fade:
                prev = self.moving_picture(visuals[vi - 1], t)
                a = smooth((t - seg["start"]) / fade)
                frame = cv2.addWeighted(prev, 1 - a, frame, a, 0)
            for card in cards:
                if card["start"] <= t < card["end"]:
                    k = min(1.0, (t - card["start"]) / 0.3, (card["end"] - t) / 0.3)
                    frame = cv2.convertScaleAbs(frame, alpha=1 - 0.22 * k, beta=0)
                    self.draw_card(frame, card, t)
            for g in glyphs:
                if g["start"] <= t < g["end"]:
                    self.draw_glyph(frame, g, t)
            for j, cap in enumerate(captions):
                if cap["start"] - 0.15 <= t < cap["end"]:
                    self.draw_caption(frame, j, cap, t)
            if self.mascot is not None and not any(c["start"] <= t < c["end"] for c in cards):
                self.draw_mascot(frame, t)
            if self.wm is not None:
                h, w = self.wm[1].shape[:2]
                blit(frame, self.wm, 36 + w / 2, (70 if self.short else 34) + h / 2, 0.9)
            proc.stdin.write(frame.tobytes())
            if i % (fps * 20) == 0:
                log(f"   rendering... {int(100 * i / n)}%")
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg failed while encoding the video")
        return out_path
