"""
Wiggle & Learn TV - flat cartoon art (no AI pictures)
=====================================================
Every scene is put together from:
  * a clean, flat background drawn in code (meadow, farm, pond, night sky, bathroom...)
  * crisp vector cartoon objects (Twemoji artwork, CC-BY 4.0, saved as PNGs in assets/art)
The renderer then animates the objects: they pop in, hop on the beat, float, swim
or sway, so the video looks like a real hand-made cartoon instead of AI pictures.

Credit for the object artwork goes in every video description (see ART_CREDIT).
"""
import math
import random
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
ART_DIR = ROOT / "assets" / "art"
ART_CREDIT = "Cartoon objects: Twemoji by Twitter, Inc. and contributors (CC-BY 4.0)."

# ---------------------------------------------------------------- object name -> emoji
EMOJI = {
    # ABC
    "apple": "🍎", "alligator": "🐊", "airplane": "✈️", "ant": "🐜", "ball": "⚽", "bear": "🐻", "butterfly": "🦋",
    "banana": "🍌", "boat": "⛵", "cat": "🐈", "cupcake": "🧁", "car": "🚗", "cow": "🐄", "dog": "🐕", "duck": "🦆",
    "drum": "🥁", "dinosaur": "🦕", "elephant": "🐘", "egg": "🥚", "engine": "🚂", "fish": "🐟", "frog": "🐸",
    "flower": "🌻", "fire truck": "🚒", "goat": "🐐", "grapes": "🍇", "giraffe": "🦒", "guitar": "🎸", "hat": "👒",
    "horse": "🐎", "house": "🏠", "hippo": "🦛", "ice cream": "🍦", "insect": "🐛", "jellyfish": "🪼", "juice": "🧃",
    "jet": "🛩️", "kite": "🪁", "kangaroo": "🦘", "koala": "🐨", "key": "🔑", "lion": "🦁", "lemon": "🍋",
    "ladybug": "🐞", "lamb": "🐑", "monkey": "🐒", "moon": "🌙", "muffin": "🧁", "mouse": "🐁", "nest": "🪺",
    "nose": "👃", "noodles": "🍜", "octopus": "🐙", "orange": "🍊", "owl": "🦉", "panda": "🐼", "pizza": "🍕",
    "penguin": "🐧", "pig": "🐖", "queen": "👑", "rabbit": "🐇", "rainbow": "🌈", "robot": "🤖", "rocket": "🚀",
    "sun": "☀️", "star": "⭐", "snail": "🐌", "sock": "🧦", "turtle": "🐢", "train": "🚂", "tiger": "🐅", "tree": "🌳",
    "umbrella": "☂️", "unicorn": "🦄", "van": "🚐", "violin": "🎻", "vegetables": "🥦", "whale": "🐳",
    "watermelon": "🍉", "yo-yo": "🪀", "yacht": "⛵", "zebra": "🦓", "xylophone": "@xylophone",
    # counting / colors / shapes / animals
    "little duck": "🦆", "happy frog": "🐸", "shiny star": "⭐", "yellow chick": "🐤", "red balloon": "🎈",
    "busy bee": "🐝", "cheeky monkey": "🐒", "bouncy bunny": "🐇", "tiny fish": "🐟", "puffy cloud": "☁️",
    "big red apple": "🍎", "toy car": "🚗", "strawberry": "🍓", "carrot": "🥕", "pumpkin": "🎃", "fox": "🦊",
    "goldfish": "🐠", "sunflower": "🌻", "chick": "🐤", "rubber duck": "🐤", "leaf": "🌿", "pea pod": "🫛",
    "blueberry": "🫐", "blue car": "🚙", "bird": "🐦", "sky": "🚙", "eggplant": "🍆", "plum": "☂️",
    "purple umbrella": "☂️", "flamingo": "🦩", "piglet": "🐷", "teddy bear": "🧸", "puppy": "🐶", "acorn": "🌰",
    "tree trunk": "🪵", "a ball": "🔵", "a present": "🎁", "a slice of pizza": "🍕", "a twinkly star": "⭐",
    "a heart-shaped balloon": "❤️", "a door": "🚪", "an egg": "🥚", "a kite": "🪁", "sheep": "🐑",
    "chicken": "🐔", "parrot": "🦜", "bee": "🐝", "snake": "🐍",
    # habits / lullabies / extras
    "toothbrush": "🪥", "tooth": "🦷", "smile": "😁", "soap": "🧼", "bubbles": "🫧", "peas": "🫛", "broccoli": "🥦",
    "tomato": "🍅", "blocks": "🧱", "books": "📚", "teddy": "🧸", "truck": "🚚", "toy": "🪀", "cookie": "🍪",
    "heart": "❤️", "shirt": "👕", "pants": "👖", "shoes": "👟", "present": "🎁", "sparkles": "✨", "party": "🎉",
    "music": "🎶", "palette": "🎨", "seashell": "🐚", "cloud": "☁️", "tulip": "🌷", "zzz": "💤", "lamp": "🪔",
    "basket": "🧺", "drop": "💧", "sandwich": "🥪", "bed": "🛏️", "towel": "🧻",
}
# picked so the right word is shown when words appear in a line of the song
KEYWORDS = [
    (r"\bteeth|brush", ["toothbrush", "tooth"]), (r"\bsmile", ["smile"]), (r"\bspit|rinse", ["drop", "toothbrush"]),
    (r"\bhands?\b|palms|fingers|thumbs", ["soap", "bubbles"]), (r"bubbles|drain", ["bubbles", "drop"]),
    (r"towel|dry them", ["towel"]), (r"carrot", ["carrot"]), (r"\bpeas?\b", ["peas"]), (r"broccoli", ["broccoli"]),
    (r"tomato", ["tomato"]), (r"veggies|plate", ["carrot", "broccoli", "tomato"]), (r"\bblocks?", ["blocks", "basket"]),
    (r"\bbooks?", ["books"]), (r"teddy", ["teddy"]), (r"truck", ["truck"]), (r"cookie", ["cookie"]),
    (r"shirt", ["shirt"]), (r"pants", ["pants"]), (r"socks?", ["sock"]), (r"shoes", ["shoes"]),
    (r"sharing|share|turns", ["teddy", "truck"]), (r"friend|kind|sorry|thank", ["heart"]), (r"toys", ["teddy", "blocks"]),
    (r"\bmoon", ["moon"]), (r"\bstars?\b|twinkle", ["star"]), (r"\btrees?\b", ["tree"]), (r"\bfish", ["fish"]),
    (r"\bboats?", ["boat"]), (r"seashell", ["seashell"]), (r"\bwaves?|ocean", ["drop"]), (r"\bcows?", ["cow"]),
    (r"lambs?", ["lamb"]), (r"chickens?", ["chicken"]), (r"firefl", ["sparkles"]), (r"flowers?|petals", ["tulip"]),
    (r"bunn", ["rabbit"]), (r"snail", ["snail"]), (r"\bclouds?|pillow", ["cloud"]), (r"rainbow", ["rainbow"]),
    (r"sunbeam|\bsun\b", ["sun"]), (r"\bowl\b", ["owl"]), (r"\brain\b|drops", ["drop", "cloud"]),
    (r"lamp|night light", ["lamp"]), (r"blanket", ["teddy"]), (r"\bwish", ["star"]), (r"sleep|dream|close your eyes|good night|hush", ["zzz"]),
]

NIGHTS = ("night", "nightfarm", "nightocean", "nightgarden", "nightforest", "nightbedroom", "twilight")
NIGHT_PLACE = {"forest": "nightforest", "bedroom": "nightbedroom", "meadow": "night", "farm": "nightfarm", "ocean": "nightocean", "garden": "nightgarden",
               "sky": "twilight", "pond": "night"}
PLACE_WORDS = [  # words in an old-style scene description -> background
    ("bathroom", "bathroom"), ("sink", "bathroom"), ("kitchen", "kitchen"), ("playroom", "playroom"),
    ("bedroom", "bedroom"), ("sandbox", "park"), ("picnic", "park"), ("party", "park"), ("farm", "farm"), ("barn", "farm"),
    ("jungle", "jungle"), ("reef", "reef"), ("ocean", "ocean"), ("pond", "pond"), ("garden", "garden"),
    ("forest", "forest"), ("orchard", "orchard"), ("night", "night"), ("cloud", "sky"), ("sky", "sky"),
    ("meadow", "meadow"), ("track", "playroom"), ("park", "park"),
]
FLOATERS = {"star", "shiny star", "cloud", "puffy cloud", "red balloon", "kite", "a kite", "airplane", "jet", "rocket",
            "moon", "rainbow", "sun", "butterfly", "busy bee", "bee", "bird", "sparkles", "zzz", "music",
            "a heart-shaped balloon", "heart", "bubbles", "a twinkly star", "jellyfish", "drop"}
SWIMMERS = {"fish", "tiny fish", "goldfish", "whale", "octopus", "jellyfish"}


def _codepoints(ch):
    return "-".join(f"{ord(c):x}" for c in ch if ord(c) != 0xFE0F)


def art_file(name):
    e = EMOJI.get(name)
    if not e:
        return None
    if e.startswith("@"):
        p = ART_DIR / f"{e[1:]}.png"
    else:
        p = ART_DIR / f"{_codepoints(e)}.png"
    return p if p.exists() else None


# ---------------------------------------------------------------- what goes in a scene
def scene_spec(line, theme, night=False):
    """Returns {"place": str, "items": [names], "layout": one|pair|count|row|sky}.
    Uses line["art"] (written by songwriter.py) or works it out from the words."""
    a = dict(line.get("art") or {})
    scene = (line.get("scene") or "").lower()
    text = (line.get("text") or "").lower()
    if not a.get("place"):
        a["place"] = next((p for w, p in PLACE_WORDS if w in scene), "meadow")
    if not a.get("items"):
        found = []
        for name in sorted(EMOJI, key=len, reverse=True):  # longest names first ("fire truck" before "truck")
            if re.search(r"\b" + re.escape(name) + r"s?\b", scene) and art_file(name) and \
                    not any(name in f for f in found):
                found.append(name)
        if not found:
            for pat, names in KEYWORDS:
                if re.search(pat, text):
                    found += [n for n in names if n not in found]
        a["items"] = found[:3] or (["star", "moon"] if night else ["sparkles"])
    if night and a["place"] in NIGHT_PLACE:
        a["place"] = NIGHT_PLACE[a["place"]]
    if night:
        a["items"] = [n for n in a["items"] if n != "sun"] or ["moon"]
    a.setdefault("layout", "pair" if len(a["items"]) >= 2 else "one")
    a["night"] = night or a["place"] in NIGHTS
    return a


# ---------------------------------------------------------------- backgrounds (flat, clean)
SS = 2  # draw at 2x and shrink = smooth edges


def _grad(w, h, top, bottom):
    img = Image.new("RGB", (1, 256))
    for y in range(256):
        k = y / 255
        img.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))
    return img.resize((w, h), Image.BILINEAR)


def _hill(d, w, h, base, amp, freq, phase, color):
    pts = [(0, h)]
    for x in range(0, w + 8, 8):
        pts.append((x, base + math.sin(x / w * freq * math.pi + phase) * amp))
    pts.append((w, h))
    d.polygon(pts, fill=color)


def _tree(d, x, y, s, trunk=(150, 95, 55), leaf=(70, 170, 80), fruit=None, rng=None):
    d.rounded_rectangle([x - s * 0.12, y - s * 0.9, x + s * 0.12, y], radius=int(s * 0.05), fill=trunk)
    for dx, dy, r in ((0, -1.25, 0.62), (-0.45, -0.95, 0.45), (0.45, -0.95, 0.45)):
        d.ellipse([x + dx * s - r * s, y + dy * s - r * s, x + dx * s + r * s, y + dy * s + r * s], fill=leaf)
    if fruit and rng:
        for _ in range(6):
            fx, fy = x + rng.uniform(-0.7, 0.7) * s, y + rng.uniform(-1.6, -0.75) * s
            d.ellipse([fx - s * 0.08, fy - s * 0.08, fx + s * 0.08, fy + s * 0.08], fill=fruit)


def _flower(d, x, y, s, color):
    d.line([x, y, x, y + s * 2.2], fill=(70, 150, 70), width=max(2, int(s * 0.35)))
    for k in range(5):
        a = k * 2 * math.pi / 5
        d.ellipse([x + math.cos(a) * s - s * 0.7, y + math.sin(a) * s - s * 0.7,
                   x + math.cos(a) * s + s * 0.7, y + math.sin(a) * s + s * 0.7], fill=color)
    d.ellipse([x - s * 0.55, y - s * 0.55, x + s * 0.55, y + s * 0.55], fill=(255, 215, 70))


def _stars(d, w, h, rng, n, top=0.6):
    for _ in range(n):
        x, y = rng.uniform(0, w), rng.uniform(0, h * top)
        s = rng.uniform(1.5, 4.5) * SS
        d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 250, 215))


def _moon(img, d, x, y, r, sky):
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2], fill=(255, 245, 200, 50))
    img.paste(glow.filter(ImageFilter.GaussianBlur(r * 0.6)), (0, 0), glow.filter(ImageFilter.GaussianBlur(r * 0.6)))
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 244, 196))
    d.ellipse([x - r * 0.45, y - r * 1.1, x + r * 1.45, y + r * 0.75], fill=sky)


def _sun(img, d, x, y, r):
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([x - r * 2, y - r * 2, x + r * 2, y + r * 2], fill=(255, 240, 160, 110))
    g = glow.filter(ImageFilter.GaussianBlur(r * 0.5))
    img.paste(g, (0, 0), g)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 214, 70))


def _room(d, w, h, wall, floor, ground, rng, kind):
    d.rectangle([0, 0, w, ground], fill=wall)
    d.rectangle([0, ground, w, h], fill=floor)
    d.rectangle([0, ground - SS * 6, w, ground + SS * 4], fill=tuple(max(0, c - 35) for c in wall))
    if kind == "bathroom":  # tiles
        step = int(w / 9)
        tile = tuple(min(255, c + 12) for c in wall)
        for y in range(0, int(ground), step):
            for x in range((y // step % 2) * step // 2 - step, w, step):
                d.rounded_rectangle([x + SS * 3, y + SS * 3, x + step - SS * 3, y + step - SS * 3], radius=SS * 8, fill=tile)
    else:  # window with sky
        wx0, wy0, ww, wh = w * 0.62, ground * 0.18, w * 0.28, ground * 0.32
        if w > h:
            wx0, ww = w * 0.08, w * 0.18
        d.rounded_rectangle([wx0 - SS * 10, wy0 - SS * 10, wx0 + ww + SS * 10, wy0 + wh + SS * 10], radius=SS * 18, fill=(255, 255, 255))
        d.rounded_rectangle([wx0, wy0, wx0 + ww, wy0 + wh], radius=SS * 10, fill=(150, 210, 255))
        d.ellipse([wx0 + ww * 0.15, wy0 + wh * 0.5, wx0 + ww * 0.6, wy0 + wh * 0.8], fill=(255, 255, 255))
        d.line([wx0 + ww / 2, wy0, wx0 + ww / 2, wy0 + wh], fill=(255, 255, 255), width=SS * 8)
    if kind in ("playroom", "bedroom"):  # rug
        cx = w * 0.5
        d.ellipse([cx - w * 0.38, ground + (h - ground) * 0.2, cx + w * 0.38, ground + (h - ground) * 0.75],
                  fill=(255, 170, 190) if kind == "playroom" else (190, 170, 240))
    if kind == "kitchen":  # checkered floor
        step = int(w / 10)
        for y in range(int(ground), h, step):
            for x in range(0, w, step):
                if (x // step + y // step) % 2 == 0:
                    d.rectangle([x, y, x + step, y + step], fill=tuple(max(0, c - 22) for c in floor))


def paint_background(place, w, h, seed, ground_frac):
    """Flat cartoon backdrop, w x h. ground_frac = where things stand (0..1 of height)."""
    rng = random.Random(seed)
    W, H = w * SS, h * SS
    g = H * ground_frac
    night = place in NIGHTS
    if place == "nightbedroom":  # the bedroom with the lights down low
        img = paint_background("bedroom", w, h, seed, ground_frac)
        dark = Image.new("RGB", img.size, (40, 40, 110))
        img = Image.blend(img, dark, 0.55)
        return img
    if place == "reef":
        img = _grad(W, H, (90, 200, 245), (20, 90, 180)).convert("RGB")
        d = ImageDraw.Draw(img)
        for _ in range(5):  # light rays
            x = rng.uniform(0, W)
            d.polygon([(x, 0), (x + W * 0.08, 0), (x + W * 0.25, H), (x + W * 0.12, H)], fill=(120, 215, 250))
        _hill(d, W, H, g + H * 0.04, H * 0.02, 3, rng.uniform(0, 6), (245, 215, 150))
        for k in range(7):
            x = W * (k + rng.uniform(0.1, 0.9)) / 7
            col = rng.choice([(60, 190, 120), (40, 160, 110), (255, 120, 150)])
            for j in range(5):
                y = g + H * 0.04 - j * H * 0.035
                d.ellipse([x - W * 0.018, y - H * 0.03, x + W * 0.018, y + H * 0.005], fill=col)
        return img.resize((w, h), Image.LANCZOS)
    if place in ("bathroom", "kitchen", "playroom", "bedroom"):
        img = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(img)
        wall, floor = {"bathroom": ((185, 228, 240), (235, 240, 245)), "kitchen": ((255, 232, 170), (250, 245, 235)),
                       "playroom": ((200, 235, 210), (240, 210, 160)), "bedroom": ((215, 205, 245), (225, 190, 150))}[place]
        _room(d, W, H, wall, floor, g + H * 0.02, rng, place)
        return img.resize((w, h), Image.LANCZOS)

    sky = {"night": ((25, 30, 85), (90, 70, 150)), "nightforest": ((20, 30, 75), (70, 70, 140)), "nightfarm": ((25, 30, 85), (90, 70, 150)),
           "nightocean": ((20, 30, 80), (60, 70, 150)), "nightgarden": ((30, 30, 90), (100, 75, 150)),
           "twilight": ((120, 100, 200), (255, 180, 200)), "jungle": ((140, 220, 200), (230, 250, 220)),
           "ocean": ((110, 195, 250), (210, 240, 255))}.get(place, ((105, 190, 250), (215, 240, 255)))
    img = _grad(W, H, *sky).convert("RGB")
    d = ImageDraw.Draw(img)
    sx = W * (0.82 if w < h else 0.86)
    if night:
        _stars(d, W, H, rng, 90)
        _moon(img, d, sx, H * 0.1, min(W, H) * 0.07, sky[0])
    else:
        _sun(img, d, sx, H * 0.1, min(W, H) * 0.075)
    if place == "sky" or place == "twilight":
        _hill(d, W, H, H * 0.93, H * 0.015, 2, rng.uniform(0, 6), (150, 210, 140) if place == "sky" else (140, 110, 170))
        return img.resize((w, h), Image.LANCZOS)
    if place in ("ocean", "nightocean"):
        sea = (40, 140, 220) if place == "ocean" else (30, 50, 120)
        d.rectangle([0, g - H * 0.06, W, H], fill=sea)
        for row in range(6):
            y = g - H * 0.04 + row * H * 0.07
            for x in range(-40, W + 80, int(W / 7)):
                d.arc([x, y, x + W / 7, y + H * 0.03], 200, 340,
                      fill=tuple(min(255, c + 45) for c in sea), width=SS * 4)
        return img.resize((w, h), Image.LANCZOS)

    dark = 0.45 if night else 1.0
    def c(col):
        return tuple(int(v * dark + (30 if night else 0) * (i == 2)) for i, v in enumerate(col))
    jungle = place == "jungle"
    far = (110, 190, 120) if jungle else (150, 215, 130)
    near = (60, 160, 80) if jungle else (105, 200, 90)
    _hill(d, W, H, g - H * 0.07, H * 0.03, 2.2, rng.uniform(0, 6), c(far))
    if place in ("forest", "nightforest", "orchard", "park", "jungle"):
        n = 4 if w < h else 6
        for k in range(n):
            x = W * (k + 0.5) / n + rng.uniform(-W * 0.04, W * 0.04)
            _tree(d, x, g - H * 0.03, min(W, H) * rng.uniform(0.09, 0.12), leaf=c((50, 150, 70) if jungle else (80, 175, 85)),
                  trunk=c((150, 95, 55)), fruit=c((230, 50, 50)) if place == "orchard" else None, rng=rng)
    if place in ("farm", "nightfarm"):
        bx, bw = (W * 0.05, W * 0.3) if w < h else (W * 0.04, W * 0.16)
        by, bh = g - H * 0.02, bw * 0.75
        d.rectangle([bx, by - bh, bx + bw, by], fill=c((200, 50, 50)))
        d.polygon([(bx - bw * 0.08, by - bh), (bx + bw / 2, by - bh * 1.55), (bx + bw * 1.08, by - bh)], fill=c((150, 35, 40)))
        d.rectangle([bx + bw * 0.32, by - bh * 0.62, bx + bw * 0.68, by], fill=c((255, 255, 255)))
        d.rectangle([bx + bw * 0.36, by - bh * 0.58, bx + bw * 0.64, by], fill=c((170, 40, 45)))
    _hill(d, W, H, g, H * 0.015, 1.5, rng.uniform(0, 6), c(near))
    if place in ("farm", "nightfarm", "garden", "nightgarden"):  # fence
        fy = g + H * 0.03
        col = c((255, 245, 225))
        d.rectangle([0, fy - H * 0.035, W, fy - H * 0.028], fill=col)
        d.rectangle([0, fy - H * 0.018, W, fy - H * 0.011], fill=col)
        for x in range(0, W + 1, int(W / 12)):
            d.rounded_rectangle([x - SS * 7, fy - H * 0.05, x + SS * 7, fy], radius=SS * 5, fill=col)
    if place == "pond":
        top, bot = g - H * 0.03, max(g + H * 0.05, H * (0.66 if h > w else 0.8))
        py = (top + bot) / 2
        d.ellipse([W * 0.3, top, W * 0.98, bot], fill=(70, 170, 235))
        d.ellipse([W * 0.34, top + H * 0.01, W * 0.94, bot - H * 0.01], fill=(100, 195, 245))
        for k in range(4):
            lx, ly = W * (0.4 + k * 0.15), py + rng.uniform(-H * 0.01, H * 0.02)
            d.pieslice([lx - W * 0.05, ly - H * 0.015, lx + W * 0.05, ly + H * 0.015], 30, 330, fill=(70, 170, 80))
    if place in ("meadow", "garden", "park", "farm", "orchard", "pond") or place.startswith("night"):
        cols = [(255, 110, 140), (255, 255, 255), (180, 120, 255), (255, 170, 60)]
        for _ in range(14 if place != "garden" else 30):
            x, y = rng.uniform(0, W), rng.uniform(g + H * 0.08, H * 0.97)
            if place == "pond" and top - H * 0.02 < y < bot + H * 0.02:
                continue
            _flower(d, x, y, min(W, H) * 0.008, c(rng.choice(cols)))
    return img.resize((w, h), Image.LANCZOS)


def cloud_sprite(width, night=False):
    W, H = int(width) * SS, int(width * 0.5) * SS
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = (225, 220, 250, 235) if night else (255, 255, 255, 240)
    for cx, cy, r in ((0.3, 0.62, 0.22), (0.5, 0.45, 0.3), (0.72, 0.6, 0.22), (0.5, 0.7, 0.22)):
        d.ellipse([W * (cx - r), H * (cy - r * 1.6), W * (cx + r), H * (cy + r * 1.6)], fill=col)
    d.rectangle([W * 0.3, H * 0.62, W * 0.72, H * 0.9], fill=col)
    return img.resize((W // SS, H // SS), Image.LANCZOS)


# ---------------------------------------------------------------- a drawn xylophone (no emoji for it)
def draw_xylophone(size=384):
    s = size * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cols = [(235, 64, 52), (255, 149, 28), (255, 214, 10), (60, 190, 90), (40, 120, 235), (150, 80, 210)]
    d.polygon([(s * 0.08, s * 0.38), (s * 0.92, s * 0.48), (s * 0.92, s * 0.52), (s * 0.08, s * 0.44)], fill=(140, 90, 50))
    d.polygon([(s * 0.08, s * 0.7), (s * 0.92, s * 0.62), (s * 0.92, s * 0.66), (s * 0.08, s * 0.76)], fill=(140, 90, 50))
    for i, col in enumerate(cols):
        x = s * (0.13 + i * 0.13)
        top, bot = s * (0.3 + i * 0.025), s * (0.82 - i * 0.025)
        d.rounded_rectangle([x, top, x + s * 0.1, bot], radius=int(s * 0.03), fill=col)
        d.ellipse([x + s * 0.04, top + s * 0.04, x + s * 0.06, top + s * 0.06], fill=(255, 255, 255))
        d.ellipse([x + s * 0.04, bot - s * 0.06, x + s * 0.06, bot - s * 0.04], fill=(255, 255, 255))
    for (x0, y0, x1, y1) in ((s * 0.62, s * 0.08, s * 0.4, s * 0.36), (s * 0.82, s * 0.12, s * 0.72, s * 0.42)):
        d.line([x0, y0, x1, y1], fill=(150, 100, 60), width=int(s * 0.025))
        d.ellipse([x1 - s * 0.045, y1 - s * 0.045, x1 + s * 0.045, y1 + s * 0.045], fill=(235, 64, 52))
    return img.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- lay out one scene
def layout_scene(spec, W, H, short):
    """Where each object sits: list of {"name","file","x","y","size","kind","delay"}."""
    names = [n for n in spec["items"] if art_file(n)] or ["sparkles"]
    count = int(spec.get("count") or 0)
    cx = W * (0.67 if short else 0.63)        # Wiggle stands on the left (short) / top-right (full)
    ground = H * (0.62 if short else 0.74)
    region = W * (0.62 if short else 0.54)
    out = []
    if count:
        per_row = (3 if count <= 9 else 4) if short else 5
        if count <= 3:
            per_row = count
        rows = math.ceil(count / per_row)
        top = H * (0.28 if short else 0.16)          # keep clear of the big number at the top
        size = min(region / min(per_row, count) * 0.86, (ground - top) / max(1, rows * 0.95 + 0.1))
        size = min(size, W * 0.3 if short else H * 0.34)
        i = 0
        for r in range(rows):
            n_row = min(per_row, count - i)
            y = ground - size * 0.5 - (rows - 1 - r) * size * 0.95
            for k in range(n_row):
                x = cx + (k - (n_row - 1) / 2) * size * 1.08 + (size * 0.25 if r % 2 else 0) * (n_row < per_row)
                # the newest one pops in; the others were already on screen in the last picture
                out.append({"name": names[0], "x": x, "y": y, "size": size, "delay": 0.15 if i == count - 1 else -1})
                i += 1
    else:
        names = names[:3]
        n = len(names)
        size = (W * 0.46 if short else H * 0.46) if n == 1 else (W * 0.33 if short else H * 0.36) if n == 2 else (W * 0.25 if short else H * 0.29)
        for k, nm in enumerate(names):
            x = cx + (k - (n - 1) / 2) * size * 1.15
            y = ground - size * 0.5
            out.append({"name": nm, "x": x, "y": y, "size": size, "delay": k * 0.15})
    if out:  # keep everything on screen
        lo = min(o["x"] - o["size"] / 2 for o in out)
        hi = max(o["x"] + o["size"] / 2 for o in out)
        margin = W * 0.02
        shift = min(0, W - margin - hi) + max(0, margin - lo)
        for o in out:
            o["x"] += shift
    for o in out:
        o["file"] = str(art_file(o["name"]) or art_file("sparkles"))
        nm = o["name"]
        if nm in SWIMMERS and spec["place"] in ("reef", "ocean", "nightocean"):
            o["kind"] = "swim"
        elif nm in FLOATERS:
            o["kind"] = "float"
            o["y"] -= H * 0.12 if count else o["size"] * 0.4
        elif spec.get("night"):
            o["kind"] = "sway"
        else:
            o["kind"] = "hop"
    return out


def flat_still(spec, layers, W, H, bg_path, out_path):
    """A still picture of the scene (used for thumbnails)."""
    img = Image.open(bg_path).convert("RGBA")
    for o in layers:
        sp = Image.open(o["file"]).convert("RGBA")
        s = int(o["size"])
        sp = sp.resize((s, s), Image.LANCZOS)
        img.alpha_composite(sp, (int(o["x"] - s / 2), int(o["y"] - s / 2)))
    img.convert("RGB").save(out_path, quality=92)
    return out_path


def build_scene(line, theme, W, H, short, seed, cache_dir, night=False):
    """Makes the background picture + object layout for one scene. Returns a dict for the renderer."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    spec = scene_spec(line, theme, night)
    ground = 0.62 if short else 0.74
    layers = layout_scene(spec, W, H, short)
    standing = [o["y"] + o["size"] / 2 for o in layers if o["kind"] in ("hop", "sway")]
    if standing and spec["place"] not in ("reef", "ocean", "nightocean", "sky", "twilight"):
        # rows of animals stand on the grass: raise the grass line up to the back row
        ground = round(min(ground, min(standing) / H + 0.012), 3)
    bg_path = cache_dir / f"bg-{spec['place']}-{W}x{H}-{seed % 7}-{ground}.png"
    if not bg_path.exists():
        paint_background(spec["place"], W, H, seed % 7, ground).save(bg_path)
    still = cache_dir / f"still-{abs(hash((line.get('scene_id'), W, seed))) % 10**10}.jpg"
    flat_still(spec, layers, W, H, bg_path, still)
    clouds = spec["place"] not in ("reef", "bathroom", "kitchen", "playroom", "bedroom", "nightbedroom", "nightocean",
                                   "night", "nightfarm", "nightgarden", "nightforest")
    return {"bg": str(bg_path), "items": layers, "clouds": clouds, "night": spec["night"], "img": str(still)}


if __name__ == "__main__":  # quick look: python art.py
    import sys
    out = Path("output/art_test")
    out.mkdir(parents=True, exist_ok=True)
    for place in ["meadow", "farm", "pond", "jungle", "garden", "forest", "orchard", "park", "sky", "ocean", "reef",
                  "bathroom", "kitchen", "playroom", "bedroom", "night", "nightfarm", "nightocean", "twilight"]:
        paint_background(place, 720, 1280, 1, 0.6).save(out / f"{place}.png")
    print("saved to", out, file=sys.stderr)
