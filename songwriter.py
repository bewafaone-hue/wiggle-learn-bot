"""
Wiggle & Learn TV - the songwriter
==================================
Writes ORIGINAL, simple, repeating kids' songs plus a scene-by-scene storyboard.
No AI needed: everything here is built from word lists, so it is always
kid-safe and always works. (cartoon_bot.py can optionally ask an AI instead.)

An "episode" looks like this:
{
  "key":   "abc:A-D:apple,ball,cat,dog",     # unique id -> used so we never repeat
  "theme": "abc",
  "topic": "ABC Song A to D",                # goes in front of the YouTube title
  "songs": [
     {"title": "ABC Song: A to D",
      "lines": [ {"text": "A is for apple, crunchy and red!",
                  "scene": "a shiny red apple on a picnic blanket",
                  "cast": ["wiggle"],          # recurring characters in this scene
                  "big": "A",                  # big letter/number drawn on screen (optional)
                  "scene_id": "abc-A"},        # same scene_id = same picture is reused
                 ...]}
  ]
}
"""
import random

# ---------------------------------------------------------------- recurring cast
# These descriptions are pasted into EVERY picture prompt (when "keep characters
# consistent" is on) so the characters look the same from scene to scene.
CAST = {
    "wiggle": "Wiggle, a small round lime-green caterpillar with yellow polka dots, big sparkly brown eyes, rosy cheeks and a tiny red bow tie",
    "bo": "Bo, a chubby baby-blue elephant with big floppy ears and a small orange backpack with a white star on it",
    "lulu": "Lulu, a fluffy pink owl with big round purple glasses and a tiny yellow beak",
}

THEMES = {
    "abc": "ABCs & Phonics",
    "counting": "Counting 1-10",
    "colors": "Colors & Shapes",
    "animals": "Animals",
    "bedtime": "Bedtime Lullabies",
    "habits": "Good Habits",
}

# ---------------------------------------------------------------- word lists
ABC = {
    "A": [("apple", "crunchy and red"), ("alligator", "with a big green grin"), ("airplane", "flying up so high"), ("ant", "marching in a line")],
    "B": [("ball", "bouncing up and down"), ("bear", "big and fluffy brown"), ("butterfly", "fluttering by"), ("banana", "yellow and yummy"), ("boat", "floating on the sea")],
    "C": [("cat", "soft and purring"), ("cupcake", "with sprinkles on top"), ("car", "zooming down the road"), ("cow", "munching on the grass")],
    "D": [("dog", "wagging its tail"), ("duck", "splashing in the pond"), ("drum", "going boom boom boom"), ("dinosaur", "stomping all around")],
    "E": [("elephant", "with a long, long trunk"), ("egg", "round and white"), ("engine", "chugging down the track")],
    "F": [("fish", "swimming in the sea"), ("frog", "hopping on a log"), ("flower", "growing in the sun"), ("fire truck", "shiny and red")],
    "G": [("goat", "climbing on the hill"), ("grapes", "purple and sweet"), ("giraffe", "with a long, long neck"), ("guitar", "strumming a happy tune")],
    "H": [("hat", "sitting on my head"), ("horse", "galloping so fast"), ("house", "cozy and warm"), ("hippo", "splashing in the mud")],
    "I": [("ice cream", "cold and sweet"), ("igloo", "made of snow"), ("insect", "crawling on a leaf")],
    "J": [("jellyfish", "wiggly and pink"), ("juice", "in a little cup"), ("jet", "zooming through the sky")],
    "K": [("kite", "dancing in the wind"), ("kangaroo", "jumping so high"), ("koala", "hugging a tree"), ("key", "shiny and gold")],
    "L": [("lion", "with a fluffy mane"), ("lemon", "sour and yellow"), ("ladybug", "red with black dots"), ("lamb", "soft and white")],
    "M": [("monkey", "swinging in the trees"), ("moon", "glowing in the night"), ("muffin", "warm and yummy"), ("mouse", "tiny and gray")],
    "N": [("nest", "with baby birds inside"), ("nose", "right on my face"), ("noodles", "long and wiggly")],
    "O": [("octopus", "with eight long arms"), ("orange", "round and juicy"), ("owl", "awake at night")],
    "P": [("panda", "black and white"), ("pizza", "cheesy and warm"), ("penguin", "waddling on the ice"), ("pig", "pink and happy")],
    "Q": [("queen", "with a sparkly crown"), ("quilt", "soft and cozy"), ("quail", "a little brown bird")],
    "R": [("rabbit", "hopping in the grass"), ("rainbow", "bright up in the sky"), ("robot", "beeping all around"), ("rocket", "blasting to the stars")],
    "S": [("sun", "shining big and bright"), ("star", "twinkling in the sky"), ("snail", "slow and steady"), ("sock", "warm on my feet")],
    "T": [("turtle", "with a strong green shell"), ("train", "choo-choo down the track"), ("tiger", "with orange stripes"), ("tree", "tall and green")],
    "U": [("umbrella", "keeping me dry"), ("unicorn", "with a rainbow mane")],
    "V": [("van", "driving down the street"), ("violin", "playing a sweet song"), ("vegetables", "healthy and green")],
    "W": [("whale", "big and blue"), ("watermelon", "juicy and sweet"), ("wagon", "rolling down the hill")],
    "X": [("xylophone", "ding ding ding"), ("x-ray", "showing all my bones")],
    "Y": [("yo-yo", "going up and down"), ("yak", "furry and brown"), ("yacht", "sailing on the sea")],
    "Z": [("zebra", "with black and white stripes"), ("zipper", "zip zip zip"), ("zoo", "full of animals")],
}

COUNT_THINGS = [  # (singular, plural, action, setting)
    ("little duck", "little ducks", "splash, splash, splash", "a sunny pond"),
    ("happy frog", "happy frogs", "hop, hop, hop", "a lily pond"),
    ("shiny star", "shiny stars", "twinkle, twinkle bright", "a purple night sky"),
    ("yellow chick", "yellow chicks", "peep, peep, peep", "a farm yard"),
    ("red balloon", "red balloons", "float up, up, up", "a party in the park"),
    ("busy bee", "busy bees", "buzz, buzz, buzz", "a flower garden"),
    ("cheeky monkey", "cheeky monkeys", "swing, swing, swing", "a jungle"),
    ("bouncy bunny", "bouncy bunnies", "jump, jump, jump", "a green meadow"),
    ("tiny fish", "tiny fish", "swim, swim, swim", "a blue ocean reef"),
    ("puffy cloud", "puffy clouds", "drift across the sky", "a bright blue sky"),
    ("big red apple", "big red apples", "fall down from the tree", "an apple orchard"),
    ("toy car", "toy cars", "zoom, zoom, zoom", "a playroom race track"),
]
# words with no cartoon picture yet: kept so old episodes can be rebuilt, never picked for new songs
NO_PICK = {"igloo", "quilt", "quail", "wagon", "yak", "zipper", "zoo", "x-ray"}
NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]

COLORS = [  # (color, [things], rgb for the big on-screen swatch)
    ("red", ["strawberry", "fire truck", "ladybug", "apple"], (235, 64, 52)),
    ("orange", ["carrot", "pumpkin", "orange", "fox"], (255, 149, 28)),
    ("yellow", ["banana", "sunflower", "chick", "sun"], (255, 214, 10)),
    ("green", ["frog", "leaf", "turtle", "pea pod"], (60, 190, 90)),
    ("blue", ["whale", "blueberry", "blue car", "bird"], (40, 120, 235)),
    ("purple", ["grapes", "purple umbrella", "eggplant"], (150, 80, 210)),
    ("pink", ["flamingo", "piglet", "cupcake", "flower"], (255, 110, 180)),
    ("brown", ["teddy bear", "puppy", "acorn", "tree trunk"], (140, 90, 50)),
]
SHAPES = [  # (shape, thing, how it looks)
    ("circle", "a ball", "round and round"), ("square", "a present", "four sides the same"),
    ("triangle", "a slice of pizza", "three pointy corners"), ("star", "a twinkly star", "five pointy tips"),
    ("heart", "a heart-shaped balloon", "full of love"), ("rectangle", "a door", "long and tall"),
    ("oval", "an egg", "smooth and round"), ("diamond", "a kite", "pointy on top"),
]

ANIMALS = [  # (animal, sound said 3x, place)
    ("cow", "moo", "farm"), ("duck", "quack", "farm"), ("pig", "oink", "farm"), ("sheep", "baa", "farm"),
    ("horse", "neigh", "farm"), ("chicken", "cluck", "farm"), ("dog", "woof", "farm"), ("cat", "meow", "farm"),
    ("lion", "roar", "jungle"), ("monkey", "ooh-ooh", "jungle"), ("elephant", "toot", "jungle"), ("parrot", "squawk", "jungle"),
    ("frog", "ribbit", "pond"), ("owl", "hoo", "forest"), ("bee", "buzz", "garden"), ("snake", "hiss", "jungle"),
]
PLACES = {"farm": "a sunny red-barn farm", "jungle": "a bright green jungle", "pond": "a sparkly pond",
          "forest": "a friendly forest", "garden": "a flower garden"}

HABITS = {
    "brush-teeth": ("Brush Your Teeth Song", "a bright bathroom with a little sink", [
        "Brush, brush, brush your teeth, every day!",
        "Up and down and round we go, scrub the yuck away!",
        "Brush the top and brush the bottom, nice and clean!",
        "Now our teeth are shiny, the sparkliest you've seen!",
        "Spit it out and rinse it out, splish, splash, splash!",
        "Big bright smile for everyone, flash, flash, flash!"]),
    "wash-hands": ("Wash Your Hands Song", "a bathroom sink with colorful soap bubbles", [
        "Wash, wash, wash your hands, bubbles all around!",
        "Rub your palms and rub your thumbs, make a squishy sound!",
        "Scrub between your fingers, scrub the back side too!",
        "Rinse the bubbles down the drain, now your hands are new!",
        "Dry them with a towel, pat, pat, pat!",
        "Clean hands, happy hands, how about that!"]),
    "veggies": ("Eat Your Veggies Song", "a cheerful kitchen table with colorful vegetables", [
        "Crunchy carrots, orange and long, eat them up, grow big and strong!",
        "Little peas so round and green, the yummiest you've ever seen!",
        "Broccoli trees, one, two, three, munch and crunch them up with me!",
        "Red tomatoes, sweet and bright, take a happy little bite!",
        "Veggies, veggies, every day, help us run and jump and play!",
        "Clean plate, clean plate, hip hooray!"]),
    "tidy-up": ("Tidy Up Song", "a colorful playroom with toys and a big toy box", [
        "Tidy up, tidy up, put the toys away!",
        "Blocks go in the basket, we can build another day!",
        "Books go on the bookshelf, standing in a row!",
        "Teddy goes to bed now, nice and soft and slow!",
        "Everybody helps out, one, two, three!",
        "Our room is nice and tidy, happy as can be!"]),
    "sharing": ("Sharing Is Caring Song", "a sunny park sandbox with toys", [
        "Sharing is caring, I'll share with you!",
        "You can play with my red truck, I can play with your blue!",
        "Taking turns is lots of fun, your turn, then mine!",
        "When we play together, everything is fine!",
        "Sharing makes my friends smile, sharing makes me glad!",
        "Sharing is the nicest game that we have ever had!"]),
    "manners": ("Please and Thank You Song", "a picnic with friends on a sunny hill", [
        "Please and thank you, magic words to say!",
        "May I have a cookie, please? Thank you, hip hooray!",
        "When a friend is helping you, thank you, thank you, friend!",
        "Kind words make a happy day from beginning to the end!",
        "Say excuse me, say I'm sorry, that's the friendly way!",
        "Please and thank you, magic words to say!"]),
    "get-dressed": ("Getting Dressed Song", "a cozy bedroom with clothes on the bed", [
        "Getting dressed, getting dressed, one thing at a time!",
        "Put on my shirt, pull it down, that's the way, so fine!",
        "One leg, two legs, in my pants I go!",
        "Socks on my feet, one, two, wiggle every toe!",
        "Shoes on, tie them up, now I'm ready, yay!",
        "Getting dressed all by myself, let's go out and play!"]),
}

LULLABY_COUPLETS = {
    "stars": ("a deep blue night sky full of twinkling stars", [
        "Little stars are shining bright,", "Saying hello to the quiet night.",
        "One by one they softly glow,", "Twinkle high and twinkle low.",
        "Make a wish and hold it tight,", "Stars will keep you safe tonight.",
        "Close your eyes and count them slow,", "Into dreamland off you go."]),
    "teddy": ("a cozy bedroom with a teddy bear on the bed and a soft night light", [
        "Teddy bear is fast asleep,", "Snuggled up without a peep.",
        "Books are resting on the shelf,", "Teddy's sleeping by himself.",
        "Blanket soft and pillow white,", "Hug your teddy, hold him tight.",
        "Little lamp is glowing low,", "Time to sleep, now off we go."]),
    "rain": ("soft rain falling from gentle clouds in a twilight sky", [
        "Pitter, patter, gentle rain,", "Tapping on the window pane.",
        "Little drops are falling slow,", "Helping all the flowers grow.",
        "Clouds are humming soft and low,", "Rocking you to sleep just so.",
        "When the morning sun comes through,", "A rainbow will be there for you."]),
    "forest": ("a quiet forest at night with a big round moon", [
        "The forest whispers, hush, hush, hush,", "No more hurry, no more rush.",
        "The owl says hoo from up so high,", "Singing you a lullaby.",
        "The bunnies cuddle in their den,", "Until the sun comes up again.",
        "The tall trees sway and say good night,", "Sleep now, little one, sleep tight."]),
    "moon": ("a calm moonlit night sky over sleepy hills", [
        "The moon is up, the stars are bright,", "Little friends, it's time to say good night.",
        "The sky is soft, the breeze is slow,", "Close your eyes, and off we go.",
        "Twinkle lights above the trees,", "Hush now, hear the gentle breeze.",
        "Moon so round and silver-white,", "Watch over us all through the night."]),
    "ocean": ("a peaceful ocean at night with gentle waves and the moon", [
        "The waves go swish, the waves go hush,", "Sleepy fish, there is no rush.",
        "The boats are resting by the shore,", "Close your eyes, we'll play some more.",
        "The seashells sleep beneath the sand,", "Dream away to wonderland.",
        "The ocean hums a quiet tune,", "Under a sleepy silver moon."]),
    "farm": ("a sleepy farm at night with a red barn and fireflies", [
        "The cows are sleeping in the barn,", "Warm and cozy on the farm.",
        "The little lambs are curled up tight,", "The chickens whisper, good night, good night.",
        "Fireflies glow like tiny stars,", "Peeking in through window bars.",
        "The farm is quiet, dark and deep,", "Now it's time for you to sleep."]),
    "garden": ("a moonlit garden with closed flowers and glowing fireflies", [
        "The flowers close their petals tight,", "And whisper softly, sleep tight.",
        "The bunnies snuggle in the ground,", "Without a peep, without a sound.",
        "The sleepy snail is going slow,", "Off to dreamland, here we go.",
        "The garden glows with firefly light,", "Sweet dreams, little one, good night."]),
    "clouds": ("fluffy pastel clouds in a twilight sky with a crescent moon", [
        "Float away on a cloud so white,", "Soft as a pillow, light as light.",
        "Count the stars, one, two, three,", "Drifting sleepy, you and me.",
        "Rainbows rest and sunbeams too,", "The night is cozy, just for you.",
        "Close your eyes and float away,", "We'll wake up to a brand new day."]),
}

CHORUS = {
    "abc": ["Wiggle, wiggle, sing with me,", "Learning letters, A, B, C!"],
    "counting": ["Count with Wiggle, count with me,", "Counting is as fun as fun can be!"],
    "colors": ["Colors, colors, all around,", "Look up high and look down low!"],
    "animals": ["Animals, animals, what do you say?", "Let's all sing with them today!"],
    "habits": ["Wiggle, wiggle, that's the way,", "Healthy habits every day!"],
    "bedtime": ["Hush, hush, close your eyes,", "Sleep until the sun will rise."],
}
CAST_FOR = {"abc": ["wiggle"], "counting": ["wiggle", "bo"], "colors": ["wiggle", "lulu"],
            "animals": ["wiggle", "bo"], "habits": ["wiggle", "bo"], "bedtime": ["lulu", "wiggle"]}


def a_an(word):
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def _line(text, scene, cast, scene_id, big=None, big_color=None, kind="verse", art=None):
    d = {"text": text, "scene": scene, "cast": cast, "scene_id": scene_id, "kind": kind}
    if art:
        d["art"] = art  # what the flat cartoon picture shows (see art.py)
    if big:
        d["big"] = big
    if big_color:
        d["big_color"] = big_color
    return d


def _chorus(theme, scene, art=None):
    a, b = CHORUS[theme]
    cast = CAST_FOR[theme]
    return [_line(a, scene, cast, f"chorus-{theme}", kind="chorus", art=art),
            _line(b, scene, cast, f"chorus-{theme}", kind="chorus", art=art)]


# where each thing lives in the flat cartoon pictures
SEA = {"fish", "whale", "octopus", "jellyfish", "tiny fish", "goldfish"}
SKY = {"airplane", "jet", "rocket", "kite", "rainbow", "sun", "star", "butterfly", "bird"}
FARM = {"cow", "pig", "goat", "horse", "lamb", "duck", "dog", "cat", "sheep", "chicken", "engine", "train", "egg"}
WILD = {"alligator", "elephant", "giraffe", "hippo", "kangaroo", "koala", "lion", "monkey", "panda", "tiger", "zebra",
        "parrot", "snake", "dinosaur", "unicorn"}
FOOD = {"apple", "banana", "cupcake", "grapes", "ice cream", "juice", "lemon", "muffin", "noodles", "orange", "pizza",
        "vegetables", "watermelon"}
TOYS = {"ball", "drum", "guitar", "hat", "key", "robot", "sock", "violin", "xylophone", "yo-yo", "car", "queen"}
COUNT_PLACE = {"a sunny pond": "pond", "a lily pond": "pond", "a purple night sky": "night", "a farm yard": "farm",
               "a party in the park": "park", "a flower garden": "garden", "a jungle": "jungle",
               "a green meadow": "meadow", "a blue ocean reef": "reef", "a bright blue sky": "sky",
               "an apple orchard": "orchard", "a playroom race track": "playroom"}
ANIMAL_PLACE = {"farm": "farm", "jungle": "jungle", "pond": "pond", "forest": "forest", "garden": "garden"}
HABIT_PLACE = {"brush-teeth": "bathroom", "wash-hands": "bathroom", "veggies": "kitchen", "tidy-up": "playroom",
               "sharing": "park", "manners": "park", "get-dressed": "bedroom"}
LULL_PLACE = {"stars": "night", "teddy": "nightbedroom", "rain": "twilight", "forest": "nightforest", "moon": "night", "ocean": "nightocean", "farm": "nightfarm", "garden": "nightgarden", "clouds": "twilight"}


def place_for(name):
    if name in SEA:
        return "reef"
    if name in ("boat", "yacht"):
        return "ocean"
    if name in ("moon", "owl"):
        return "night"
    if name in SKY:
        return "sky"
    if name in FARM:
        return "farm"
    if name in WILD:
        return "jungle"
    if name in FOOD:
        return "kitchen"
    if name in TOYS:
        return "playroom"
    if name in ("frog", "duck"):
        return "pond"
    if name in ("tree", "bear", "snail", "nest", "insect", "ant", "ladybug", "mouse", "rabbit"):
        return "forest"
    return "meadow"


def words_art(text):
    """Objects named in a line of the song (used for habits and lullabies)."""
    import re as _re
    from art import KEYWORDS
    found = []
    for pat, names in KEYWORDS:
        if _re.search(pat, text.lower()):
            found += [n for n in names if n not in found]
    return found[:3]


# ---------------------------------------------------------------- song builders
def song_abc(rng, letters, objs=None):
    picks = {}
    for i, L in enumerate(letters):
        fixed = [o for o in ABC[L] if objs and i < len(objs) and o[0] == objs[i]]
        picks[L] = fixed[0] if fixed else rng.choice([o for o in ABC[L] if o[0] not in NO_PICK] or ABC[L])
    cast = CAST_FOR["abc"]
    lines, title = [], f"ABC Song: {letters[0]} to {letters[-1]}"
    chorus_scene = "colorful kites flying over a sunny green meadow"
    for i, L in enumerate(letters):
        obj, desc = picks[L]
        scene = f"a {obj}, {desc}"
        art = {"place": place_for(obj), "items": [obj]}
        lines.append(_line(f"{L} is for {obj}, {desc}!", scene, cast, f"abc-{L}", big=L, art=art))
        lines.append(_line(f"{L}, {L}, {obj}!", scene, cast, f"abc-{L}", big=L, art=art))
        if (i + 1) % 4 == 0 and i != len(letters) - 1:
            lines += _chorus("abc", chorus_scene, {"place": "meadow", "items": ["kite"], "count": 3})
    lines += _chorus("abc", chorus_scene, {"place": "meadow", "items": ["kite"], "count": 3})
    key = ",".join(picks[L][0] for L in letters)
    return {"title": title, "lines": lines}, key


def song_count(rng, start, end, thing):
    sing, plur, action, setting = thing
    cast = CAST_FOR["counting"]
    lines = []
    step = 1 if end >= start else -1
    for n in range(start, end + step, step):
        word = NUMBER_WORDS[n].capitalize()
        noun = sing if n == 1 else plur
        verb = action if n != 1 else action  # same action keeps it simple and repeating
        scene = f"exactly {n} cute cartoon {noun} in {setting}"
        place = COUNT_PLACE.get(setting, "meadow")
        lines.append(_line(f"{word} {noun}, {verb}!", scene, cast, f"count-{n}", big=str(n),
                           art={"place": place, "items": [sing], "count": n}))
        if n % 5 == 0 and n != end:
            lines += _chorus("counting", f"{setting} on a bright sunny day", {"place": place, "items": [sing, "sparkles"]})
    lines += _chorus("counting", f"{setting} on a bright sunny day",
                     {"place": COUNT_PLACE.get(setting, "meadow"), "items": [sing, "sparkles"]})
    title = f"Counting {plur.title()} {start} to {end}"
    return {"title": title, "lines": lines}


def song_colors(rng, colors):
    cast = CAST_FOR["colors"]
    lines = []
    for name, things, rgb in colors:
        t1, t2 = rng.sample(things, 2)
        scene = f"a cute cartoon {t1} and {a_an(t2)}, both {name}, in a bright playful scene"
        art = {"place": "playroom" if len(lines) % 4 else "meadow", "items": [t1, t2]}
        lines.append(_line(f"{name.capitalize()}, {name}, what is {name}?", scene, cast, f"color-{name}",
                           big=name.upper(), big_color=rgb, art=art))
        lines.append(_line(f"{a_an(t1).capitalize()} is {name}, and {a_an(t2)} too!", scene, cast, f"color-{name}",
                           big=name.upper(), big_color=rgb, art=art))
    lines += _chorus("colors", "a rainbow over a meadow full of colorful flowers", {"place": "meadow", "items": ["rainbow", "palette"]})
    return {"title": "Colors Song: " + ", ".join(c[0].capitalize() for c in colors), "lines": lines}


def song_shapes(rng, shapes):
    cast = CAST_FOR["colors"]
    lines = []
    for shape, thing, how in shapes:
        scene = f"{thing} shaped like a big {shape}, cartoon style, bright colors"
        art = {"place": "playroom", "items": [thing]}
        lines.append(_line(f"This is {a_an(shape)}, {how}!", scene, cast, f"shape-{shape}", big=shape.upper(), art=art))
        lines.append(_line(f"{thing.capitalize()} is {a_an(shape)}, can you find one too?", scene, cast, f"shape-{shape}",
                           big=shape.upper(), art=art))
    sart = {"place": "park", "items": [s[1] for s in shapes[:3]]}
    lines += [_line("Shapes, shapes, all around,", "a playground made of big colorful shapes", cast, "chorus-shapes", kind="chorus", art=sart),
              _line("Look at all the shapes we found!", "a playground made of big colorful shapes", cast, "chorus-shapes", kind="chorus", art=sart)]
    return {"title": "Shapes Song: " + ", ".join(s[0].capitalize() for s in shapes), "lines": lines}


def song_animals(rng, animals):
    cast = CAST_FOR["animals"]
    lines = []
    for animal, sound, place in animals:
        scene = f"a cute friendly cartoon {animal} in {PLACES[place]}"
        art = {"place": ANIMAL_PLACE.get(place, "meadow"), "items": [animal]}
        lines.append(_line(f"Here's a little {animal}, what does the {animal} say?", scene, cast, f"animal-{animal}", art=art))
        lines.append(_line(f"{sound.capitalize()}, {sound}, {sound}! The {animal} says {sound} today!", scene, cast,
                           f"animal-{animal}", big=sound.upper() + "!", art=art))
    lines += _chorus("animals", "lots of happy cartoon animals dancing together in a meadow",
                     {"place": "meadow", "items": [a[0] for a in animals[:3]]})
    return {"title": "Animal Sounds Song: " + ", ".join(a[0].capitalize() for a in animals), "lines": lines}


def song_habit(rng, habit_key):
    title, setting, verses = HABITS[habit_key]
    cast = CAST_FOR["habits"]
    lines = []
    place = HABIT_PLACE.get(habit_key, "meadow")
    for i, v in enumerate(verses):
        scene = f"{setting}, the characters happily doing this: {v.rstrip('!')}"
        pair = verses[i - i % 2: i - i % 2 + 2]
        art = {"place": place, "items": words_art(" ".join(pair)) or ["star"]}
        lines.append(_line(v, scene, cast, f"habit-{habit_key}-{i // 2}", art=art))
        if i == 3:
            lines += _chorus("habits", f"{setting}, everyone cheering", {"place": place, "items": ["star", "heart"]})
    lines += _chorus("habits", f"{setting}, everyone cheering", {"place": place, "items": ["star", "heart"]})
    return {"title": title, "lines": lines}


def song_lullaby(rng, key, couplets=4):
    setting, pool = LULLABY_COUPLETS[key]
    cast = CAST_FOR["bedtime"]
    pairs = [pool[i:i + 2] for i in range(0, len(pool), 2)][:couplets]
    lines = []
    for i, (a, b) in enumerate(pairs):
        scene = f"{setting}, soft dreamy pastel colors, very calm and cozy"
        art = {"place": LULL_PLACE.get(key, "night"), "items": words_art(a + " " + b) or ["moon", "star"]}
        lines.append(_line(a, scene, cast, f"lull-{key}-{i}", art=art))
        lines.append(_line(b, scene, cast, f"lull-{key}-{i}", art=art))
        cart = {"place": LULL_PLACE.get(key, "night"), "items": ["moon", "zzz"]}
        if i == 1:
            lines += _chorus("bedtime", f"{setting}, the characters asleep under a cozy blanket", cart)
    lines += _chorus("bedtime", f"{setting}, the characters asleep under a cozy blanket", cart)
    return {"title": f"Bedtime Lullaby: {key.capitalize()} Dreams", "lines": lines}


# ---------------------------------------------------------------- episodes
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]


def make_episode(theme, fmt, rng):
    """fmt = 'short' (one short song) or 'full' (2-3 songs, 2-5 minutes)."""
    full = fmt == "full"
    if theme == "abc":
        if full:
            half = rng.choice([0, 1])  # A-M or N-Z or the whole alphabet
            groups = [LETTERS[:13], LETTERS[13:]] if half == 0 else [LETTERS[:9], LETTERS[9:18], LETTERS[18:]]
            songs, keys = [], []
            for g in groups:
                s, k = song_abc(rng, g)
                songs.append(s); keys.append(k)
            return {"key": "abc-full:" + "|".join(keys), "theme": theme, "topic": "ABC Song A to Z", "songs": songs}
        start = rng.choice(range(0, 24, 4))  # A-D, E-H, ... U-X, plus Y-Z handled below
        letters = LETTERS[start:start + 4] if start < 24 else LETTERS[22:]
        if rng.random() < 0.15:
            letters = LETTERS[22:]  # W X Y Z
        s, k = song_abc(rng, letters)
        return {"key": f"abc:{letters[0]}-{letters[-1]}:{k}", "theme": theme, "topic": s["title"], "songs": [s]}

    if theme == "counting":
        things = rng.sample(COUNT_THINGS, 3)
        if full:
            songs = [song_count(rng, 1, 10, things[0]), song_count(rng, 10, 1, things[1]), song_count(rng, 1, 5, things[2])]
            return {"key": "count-full:" + "|".join(t[0] for t in things), "theme": theme,
                    "topic": "Counting Songs 1 to 10", "songs": songs}
        rng_start = rng.choice([(1, 5), (1, 5), (5, 1), (6, 10)])
        s = song_count(rng, rng_start[0], rng_start[1], things[0])
        return {"key": f"count:{rng_start[0]}-{rng_start[1]}:{things[0][0]}", "theme": theme,
                "topic": s["title"], "songs": [s]}

    if theme == "colors":
        if full:
            cols = rng.sample(COLORS, 8)
            shp = rng.sample(SHAPES, 6)
            songs = [song_colors(rng, cols[:4]), song_shapes(rng, shp), song_colors(rng, cols[4:])]
            return {"key": "colors-full:" + ",".join(c[0] for c in cols) + "|" + ",".join(s[0] for s in shp),
                    "theme": theme, "topic": "Colors & Shapes Songs", "songs": songs}
        if rng.random() < 0.6:
            cols = rng.sample(COLORS, 3)
            s = song_colors(rng, cols)
            return {"key": "colors:" + ",".join(c[0] for c in cols), "theme": theme, "topic": s["title"], "songs": [s]}
        shp = rng.sample(SHAPES, 3)
        s = song_shapes(rng, shp)
        return {"key": "shapes:" + ",".join(x[0] for x in shp), "theme": theme, "topic": s["title"], "songs": [s]}

    if theme == "animals":
        if full:
            farm = rng.sample([a for a in ANIMALS if a[2] == "farm"], 8)
            wild = rng.sample([a for a in ANIMALS if a[2] != "farm"], 8)
            songs = [song_animals(rng, farm[:4]), song_animals(rng, wild[:4]), song_animals(rng, farm[4:6] + wild[4:6])]
            songs[0]["title"] = "Farm Animal Sounds"; songs[1]["title"] = "Wild Animal Sounds"
            songs[2]["title"] = "More Animal Sounds"
            return {"key": "animals-full:" + ",".join(a[0] for a in farm[:6] + wild[:6]), "theme": theme,
                    "topic": "Animal Sounds Songs", "songs": songs}
        an = rng.sample(ANIMALS, 3)
        s = song_animals(rng, an)
        return {"key": "animals:" + ",".join(a[0] for a in an), "theme": theme, "topic": s["title"], "songs": [s]}

    if theme == "habits":
        if full:
            hk = rng.sample(list(HABITS), 3)
            return {"key": "habits-full:" + ",".join(hk), "theme": theme, "topic": "Good Habits Songs",
                    "songs": [song_habit(rng, h) for h in hk]}
        h = rng.choice(list(HABITS))
        s = song_habit(rng, h)
        return {"key": f"habits:{h}", "theme": theme, "topic": s["title"], "songs": [s]}

    if theme == "bedtime":
        if full:
            lk = rng.sample(list(LULLABY_COUPLETS), 3)
            return {"key": "bedtime-full:" + ",".join(lk), "theme": theme, "topic": "Bedtime Lullabies",
                    "songs": [song_lullaby(rng, k) for k in lk]}
        k = rng.choice(list(LULLABY_COUPLETS))
        s = song_lullaby(rng, k, couplets=3)
        return {"key": f"bedtime:{k}", "theme": theme, "topic": s["title"], "songs": [s]}

    raise ValueError(f"unknown theme {theme}")


def base_key(key):
    """'bedtime:clouds:3' and 'bedtime:clouds:1' are the same song -> 'bedtime:clouds'."""
    if key.split(":")[0] in ("bedtime", "habits") and key.count(":") == 2:
        return key.rsplit(":", 1)[0]
    return key


def pick_episode(theme, fmt, used_keys, seed=None, recent_themes=()):
    """Choose a theme (if 'random') and write an episode that was never posted.
    used_keys may be a list in posting order: if every song was used, the one posted longest ago is repeated."""
    rng = random.Random(seed)
    order = [base_key(k) for k in used_keys]
    used = set(order)
    last_used = {k: i for i, k in enumerate(order)}
    tried = []
    for attempt in range(120):
        th = theme
        if th in (None, "", "random"):
            choices = [t for t in THEMES if t != "bedtime" and t not in recent_themes[-1:]] or list(THEMES)
            th = rng.choice(choices)
        ep = make_episode(th, fmt, rng)
        if base_key(ep["key"]) not in used:
            return ep
        tried.append(ep)
    return min(tried, key=lambda e: last_used.get(base_key(e["key"]), -1))


# ---------------------------------------------------------------- rebuild a posted episode
def _thing(name):
    return next(t for t in COUNT_THINGS if t[0] == name)


def episode_from_key(key):
    """Recreate the same episode (same letters/animals/colors...) from a posted_log key.
    Returns None for keys that can't or shouldn't be rebuilt (e.g. removed songs)."""
    rng = random.Random(key)
    kind, _, rest = key.partition(":")
    try:
        if kind == "abc":
            span, objs = rest.split(":", 1)
            a, b = span.split("-")
            letters = LETTERS[LETTERS.index(a): LETTERS.index(b) + 1]
            s, _ = song_abc(rng, letters, objs.split(","))
            return {"key": key, "theme": "abc", "topic": s["title"], "songs": [s]}
        if kind == "abc-full":
            songs = []
            for part in rest.split("|"):
                objs = part.split(",")
                letters = []
                for o in objs:
                    L = next(L for L, opts in ABC.items() if any(x[0] == o for x in opts))
                    letters.append(L)
                s, _ = song_abc(rng, letters, objs)
                songs.append(s)
            return {"key": key, "theme": "abc", "topic": "ABC Song A to Z", "songs": songs}
        if kind == "count":
            span, name = rest.split(":", 1)
            a, b = map(int, span.split("-"))
            s = song_count(rng, a, b, _thing(name))
            return {"key": key, "theme": "counting", "topic": s["title"], "songs": [s]}
        if kind == "count-full":
            t = [_thing(n) for n in rest.split("|")]
            return {"key": key, "theme": "counting", "topic": "Counting Songs 1 to 10",
                    "songs": [song_count(rng, 1, 10, t[0]), song_count(rng, 10, 1, t[1]), song_count(rng, 1, 5, t[2])]}
        if kind == "colors":
            cols = [next(c for c in COLORS if c[0] == n) for n in rest.split(",")]
            s = song_colors(rng, cols)
            return {"key": key, "theme": "colors", "topic": s["title"], "songs": [s]}
        if kind == "shapes":
            shp = [next(x for x in SHAPES if x[0] == n) for n in rest.split(",")]
            s = song_shapes(rng, shp)
            return {"key": key, "theme": "colors", "topic": s["title"], "songs": [s]}
        if kind == "colors-full":
            cpart, spart = rest.split("|")
            cols = [next(c for c in COLORS if c[0] == n) for n in cpart.split(",")]
            shp = [next(x for x in SHAPES if x[0] == n) for n in spart.split(",")]
            return {"key": key, "theme": "colors", "topic": "Colors & Shapes Songs",
                    "songs": [song_colors(rng, cols[:4]), song_shapes(rng, shp), song_colors(rng, cols[4:])]}
        if kind == "animals":
            an = [next(a for a in ANIMALS if a[0] == n) for n in rest.split(",")]
            s = song_animals(rng, an)
            return {"key": key, "theme": "animals", "topic": s["title"], "songs": [s]}
        if kind == "animals-full":
            an = [next(a for a in ANIMALS if a[0] == n) for n in rest.split(",")]
            farm, wild = an[:6], an[6:]
            songs = [song_animals(rng, farm[:4]), song_animals(rng, wild[:4]), song_animals(rng, farm[4:6] + wild[4:6])]
            songs[0]["title"] = "Farm Animal Sounds"; songs[1]["title"] = "Wild Animal Sounds"
            songs[2]["title"] = "More Animal Sounds"
            return {"key": key, "theme": "animals", "topic": "Animal Sounds Songs", "songs": songs}
        if kind == "habits":
            h = rest.split(":")[0]
            if h not in HABITS:
                return None
            s = song_habit(rng, h)
            return {"key": key, "theme": "habits", "topic": s["title"], "songs": [s]}
        if kind == "habits-full":
            hk = [h for h in rest.split(",") if h in HABITS]
            return {"key": key, "theme": "habits", "topic": "Good Habits Songs", "songs": [song_habit(rng, h) for h in hk]}
        if kind == "bedtime":
            k = rest.split(":")[0]
            s = song_lullaby(rng, k, couplets=3)
            return {"key": key, "theme": "bedtime", "topic": s["title"], "songs": [s]}
        if kind == "bedtime-full":
            lk = rest.split(",")
            return {"key": key, "theme": "bedtime", "topic": "Bedtime Lullabies", "songs": [song_lullaby(rng, k) for k in lk]}
    except (StopIteration, ValueError, KeyError):
        return None
    return None
