"""
Wiggle & Learn TV - pictures
============================
Makes one picture per scene with an AI image service:

  pollinations  free. Works with no key (slow: ~1 picture / 15 s, may add a small logo);
                add a free POLLINATIONS_API_KEY from https://enter.pollinations.ai for
                faster pictures with no logo.
  openai        paid (OPENAI_API_KEY). Best quality.
  builtin       no internet needed: draws a simple bright cartoon scene itself.
                Also used automatically if the AI service fails, so a video is always made.
"""
import base64
import hashlib
import io
import math
import os
import random
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE = Path(__file__).resolve().parent
FONT = BASE / "fonts" / "Fredoka.ttf"

ART_STYLES = {
    "picture_book": "simple 2D flat cartoon illustration for a toddler picture book, clean soft outlines, bright cheerful colors, plain light background, the subject is easy to recognize and centered",
    "bright_3d": "bright colorful 3D animated children's cartoon, glossy soft rounded shapes, big expressive eyes, warm soft lighting, vibrant saturated colors, high quality 3D render",
    "storybook_2d": "cute 2D children's storybook illustration, soft watercolor and crayon textures, gentle rounded outlines, warm pastel colors",
    "claymation": "cute claymation stop-motion style, handmade plasticine characters with fingerprint texture, miniature set, soft studio lighting",
    "flat_vector": "cute flat vector cartoon for toddlers, simple bold shapes, thick clean outlines, bright primary colors",
}
SAFE_TAIL = ("cute and friendly for toddlers, simple shapes, "
             "no text, no letters, no writing, no numbers, no symbols, no signs, no watermark, no logo, no people")


def font(size, weight="Bold"):
    f = ImageFont.truetype(str(FONT), size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


# ======================================================================= AI providers
_last_anon_call = [0.0]


def _pollinations(prompt, w, h, seed):
    key = os.getenv("POLLINATIONS_API_KEY", "").strip()
    q = {"width": w, "height": h, "seed": seed, "nologo": "true", "model": os.getenv("POLLINATIONS_MODEL", "flux"),
         "enhance": "false", "safe": "true"}
    enc = urllib.parse.quote(prompt[:1500], safe="")
    if key:
        urls = [(f"https://gen.pollinations.ai/image/{enc}", {"Authorization": f"Bearer {key}"}),
                (f"https://image.pollinations.ai/prompt/{enc}", {"Authorization": f"Bearer {key}"})]
        gap = 3
    else:
        urls = [(f"https://image.pollinations.ai/prompt/{enc}", {})]
        gap = 16  # anonymous users: about one picture every 15 seconds
    last = None
    for attempt in range(4):
        for url, headers in urls:
            wait = _last_anon_call[0] + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            _last_anon_call[0] = time.time()
            try:
                r = requests.get(url, params=q, headers=headers, timeout=150)
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("image") and len(r.content) > 8000:
                    img = Image.open(io.BytesIO(r.content)).convert("RGB")
                    if not key:  # free tier: cut off the small "pollinations.ai" mark at the bottom
                        img = img.crop((int(img.width * 0.03), 0, int(img.width * 0.97), int(img.height * 0.91)))
                    return img
                last = f"HTTP {r.status_code}: {r.text[:120]}"
            except Exception as e:
                last = str(e)
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Pollinations failed: {last}")


def _openai(prompt, w, h, seed):
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    size = "1024x1536" if h > w else ("1536x1024" if w > h else "1024x1024")
    r = requests.post("https://api.openai.com/v1/images/generations",
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-1"), "prompt": prompt,
                            "size": size, "quality": os.getenv("OPENAI_IMAGE_QUALITY", "medium"), "n": 1},
                      timeout=240)
    r.raise_for_status()
    b64 = r.json()["data"][0]["b64_json"]
    return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")


def generate_image(prompt, w, h, seed, provider, cache_dir, theme="", scene_hint="", log=print):
    """Returns a path to a JPEG. Pictures are cached, so a repeated scene costs nothing."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    hid = hashlib.sha1(f"{provider}|{prompt}|{w}x{h}|{seed}".encode()).hexdigest()[:16]
    out = cache_dir / f"{hid}.jpg"
    if out.exists():
        return out
    img = None
    if provider in ("pollinations", "openai"):
        try:
            img = (_pollinations if provider == "pollinations" else _openai)(prompt, w, h, seed)
        except Exception as e:
            log(f"   ! {provider} picture failed ({e}) - drawing a built-in cartoon instead")
    if img is None:
        img = draw_builtin_scene(w, h, theme, seed, scene_hint)
    img.save(out, quality=93)
    return out


# ======================================================================= built-in cartoon scenes
def _grad(w, h, top, bottom):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    return img


def draw_caterpillar(d, cx, cy, s, sleepy=False):
    """Wiggle the caterpillar, drawn from circles."""
    body = (150, 220, 60)
    for i in range(4, 0, -1):
        x, y = cx - i * s * 0.78, cy + (math.sin(i * 1.3) * s * 0.18)
        d.ellipse([x - s * 0.5, y - s * 0.5, x + s * 0.5, y + s * 0.5], fill=body, outline=(70, 140, 30), width=max(2, int(s * 0.05)))
        d.ellipse([x - s * 0.15, y - s * 0.32, x + s * 0.05, y - s * 0.12], fill=(255, 225, 60))
        d.ellipse([x - s * 0.2, y + s * 0.42, x - s * 0.05, y + s * 0.6], fill=(70, 140, 30))
    # head
    d.ellipse([cx - s * 0.65, cy - s * 0.7, cx + s * 0.65, cy + s * 0.6], fill=body, outline=(70, 140, 30), width=max(2, int(s * 0.05)))
    for ex in (-0.25, 0.25):
        if sleepy:
            d.arc([cx + ex * s - s * 0.14, cy - s * 0.25, cx + ex * s + s * 0.14, cy - s * 0.05], 0, 180, fill=(60, 40, 30), width=max(3, int(s * 0.06)))
        else:
            d.ellipse([cx + ex * s - s * 0.15, cy - s * 0.35, cx + ex * s + s * 0.15, cy - s * 0.02], fill="white")
            d.ellipse([cx + ex * s - s * 0.08, cy - s * 0.27, cx + ex * s + s * 0.1, cy - s * 0.07], fill=(70, 40, 20))
            d.ellipse([cx + ex * s - s * 0.02, cy - s * 0.24, cx + ex * s + s * 0.05, cy - s * 0.17], fill="white")
    d.ellipse([cx - s * 0.5, cy + s * 0.0, cx - s * 0.3, cy + s * 0.15], fill=(255, 150, 150))
    d.ellipse([cx + s * 0.3, cy + s * 0.0, cx + s * 0.5, cy + s * 0.15], fill=(255, 150, 150))
    d.arc([cx - s * 0.22, cy - s * 0.05, cx + s * 0.22, cy + s * 0.3], 20, 160, fill=(90, 40, 30), width=max(3, int(s * 0.06)))
    # antennae + bow tie
    for ax in (-0.3, 0.3):
        d.line([cx + ax * s, cy - s * 0.62, cx + ax * s * 1.5, cy - s * 1.05], fill=(70, 140, 30), width=max(3, int(s * 0.06)))
        d.ellipse([cx + ax * s * 1.5 - s * 0.1, cy - s * 1.15, cx + ax * s * 1.5 + s * 0.1, cy - s * 0.95], fill=(255, 225, 60))
    by = cy + s * 0.62
    d.polygon([(cx, by), (cx - s * 0.3, by - s * 0.15), (cx - s * 0.3, by + s * 0.15)], fill=(230, 40, 50))
    d.polygon([(cx, by), (cx + s * 0.3, by - s * 0.15), (cx + s * 0.3, by + s * 0.15)], fill=(230, 40, 50))
    d.ellipse([cx - s * 0.07, by - s * 0.07, cx + s * 0.07, by + s * 0.07], fill=(180, 20, 30))


def mascot_sprite(size=64, sleepy=False):
    """Wiggle the caterpillar on a transparent background (always drawn exactly the same)."""
    s = size
    W, H = int(s * 4.6), int(s * 2.7)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_caterpillar(d, W - s * 0.85, H - s * 1.05, s, sleepy=sleepy)
    # soft white outline so Wiggle stands out on any picture
    a = img.split()[3].filter(ImageFilter.MaxFilter(9))
    halo = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    halo.putalpha(a.point(lambda p: 230 if p > 0 else 0))
    return Image.alpha_composite(halo, img)


def draw_builtin_scene(w, h, theme, seed, hint=""):
    r = random.Random(seed)
    night = theme == "bedtime"
    sky = ((40, 40, 110), (120, 90, 170)) if night else r.choice([((120, 200, 255), (210, 240, 255)),
                                                                   ((140, 210, 255), (255, 230, 240)),
                                                                   ((110, 190, 250), (220, 250, 220))])
    img = _grad(w, h, *sky)
    d = ImageDraw.Draw(img)
    m = min(w, h)
    # sun or moon
    sx, sy, sr = w * r.uniform(0.7, 0.85), h * 0.16, m * 0.11
    if night:
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 245, 200))
        d.ellipse([sx - sr * 0.6, sy - sr * 1.05, sx + sr * 1.3, sy + sr * 0.7], fill=sky[0])
        for _ in range(60):
            x, y = r.uniform(0, w), r.uniform(0, h * 0.55)
            s = r.uniform(2, 6) * m / 1000
            d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 255, 220))
    else:
        for k in range(12):
            a = k * math.pi / 6
            d.line([sx + math.cos(a) * sr * 1.2, sy + math.sin(a) * sr * 1.2, sx + math.cos(a) * sr * 1.6, sy + math.sin(a) * sr * 1.6],
                   fill=(255, 200, 40), width=int(m * 0.012))
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 220, 60))
        for ex in (-0.35, 0.35):
            d.ellipse([sx + ex * sr - sr * 0.1, sy - sr * 0.25, sx + ex * sr + sr * 0.1, sy - sr * 0.02], fill=(120, 70, 20))
        d.arc([sx - sr * 0.45, sy - sr * 0.1, sx + sr * 0.45, sy + sr * 0.5], 20, 160, fill=(120, 70, 20), width=int(m * 0.008))
    # clouds
    for _ in range(3):
        cx, cy, cs = r.uniform(0, w * 0.6), r.uniform(h * 0.08, h * 0.35), m * r.uniform(0.06, 0.1)
        col = (200, 200, 240) if night else (255, 255, 255)
        for dx, dy, k in ((0, 0, 1), (cs, -cs * 0.4, 1.2), (cs * 2, 0, 1)):
            d.ellipse([cx + dx - cs * k, cy + dy - cs * k * 0.8, cx + dx + cs * k, cy + dy + cs * k * 0.8], fill=col)
    # hills
    greens = [(70, 120, 90), (50, 100, 80)] if night else [(120, 210, 90), (80, 190, 80)]
    for i, g in enumerate(greens):
        base = h * (0.68 + i * 0.1)
        pts = [(0, h)]
        ph = r.uniform(0, 6)
        for x in range(0, w + 20, 20):
            pts.append((x, base + math.sin(x / w * 4 + ph) * h * 0.04))
        pts.append((w, h))
        d.polygon(pts, fill=g)
    # flowers
    if not night:
        for _ in range(18):
            x, y = r.uniform(0, w), r.uniform(h * 0.8, h * 0.98)
            s = m * 0.012
            c = r.choice([(255, 90, 120), (255, 200, 40), (180, 110, 255), (255, 255, 255)])
            for k in range(5):
                a = k * 2 * math.pi / 5
                d.ellipse([x + math.cos(a) * s - s, y + math.sin(a) * s - s, x + math.cos(a) * s + s, y + math.sin(a) * s + s], fill=c)
            d.ellipse([x - s * 0.7, y - s * 0.7, x + s * 0.7, y + s * 0.7], fill=(255, 230, 80))
    draw_caterpillar(d, w * 0.6, h * 0.66, m * 0.13, sleepy=night)
    return img.filter(ImageFilter.SMOOTH)


# ======================================================================= text sprites (RGBA)
def text_sprite(text, size, fill=(255, 255, 255), stroke=(80, 30, 120), stroke_w=None, shadow=True):
    """Big bubbly text with a thick outline. Returns a PIL RGBA image."""
    f = font(size)
    sw = stroke_w if stroke_w is not None else max(4, size // 9)
    bbox = f.getbbox(text, stroke_width=sw)
    pad = sw + 10
    W, H = bbox[2] - bbox[0] + pad * 2, bbox[3] - bbox[1] + pad * 2 + (size // 12 if shadow else 0)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x, y = pad - bbox[0], pad - bbox[1]
    if shadow:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x, y + size // 12), text, font=f, fill=(0, 0, 0, 110), stroke_width=sw, stroke_fill=(0, 0, 0, 110))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(size // 25 + 1)))
        d = ImageDraw.Draw(img)
    d.text((x, y), text, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
    return img


def pill_sprite(text, size, bg=(255, 255, 255, 170), fg=(90, 40, 140)):
    f = font(size, "SemiBold")
    b = f.getbbox(text)
    pw, ph = b[2] - b[0] + size, b[3] - b[1] + size * 0.7
    img = Image.new("RGBA", (int(pw), int(ph)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=int(ph / 2), fill=bg)
    d.text((size / 2 - b[0], size * 0.35 - b[1]), text, font=f, fill=fg)
    return img


def make_thumbnail(scene_path, topic, channel, out_path):
    """1280x720 thumbnail for full-length videos."""
    bg = Image.open(scene_path).convert("RGB")
    W, H = 1280, 720
    s = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * s) + 1, int(bg.height * s) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H)).convert("RGBA")
    words = topic.split()
    lines, cur = [], ""
    for w_ in words:
        test = (cur + " " + w_).strip()
        if len(test) > 16 and cur:
            lines.append(cur); cur = w_
        else:
            cur = test
    lines.append(cur)
    colors = [(255, 214, 10), (255, 255, 255), (120, 230, 255)]
    y = 40
    for i, ln in enumerate(lines[:3]):
        sp = text_sprite(ln, 110, fill=colors[i % 3], stroke=(110, 30, 150), stroke_w=14)
        bg.alpha_composite(sp, (40, y))
        y += sp.height - 25
    tag = pill_sprite(channel, 38, bg=(255, 80, 140, 235), fg=(255, 255, 255))
    bg.alpha_composite(tag, (W - tag.width - 30, H - tag.height - 30))
    bg.convert("RGB").save(out_path, quality=92)
    return out_path
