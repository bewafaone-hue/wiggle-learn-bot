# Wiggle & Learn TV - automatic kids' cartoon maker

Makes bright, original sing-along cartoons (ABCs, counting, colors & shapes, animal sounds,
good habits, bedtime lullabies) and posts them to **@WiggleAndLearnTV** 5 times a day:
3 Shorts + 2 Full-Length videos. Every video is uploaded as **Made for Kids**.

## What's in the folder

| File | What it does |
|---|---|
| `cartoon_bot.py` | The robot: writes the song, makes pictures, voice and music, builds the video, uploads it |
| `songwriter.py` | Original lyrics + storyboard for every theme (edit the word lists to add more) |
| `visuals.py` | AI pictures (Pollinations / OpenAI) + built-in drawings if the AI is down |
| `audio.py` | Kid-friendly voice (free Microsoft voices) + original music made by code |
| `render.py` | Moving pictures, bouncy sing-along captions, big letters/numbers, title + end cards |
| `dashboard.py` + `templates/index.html` | The control webpage |
| `config.json` | Your settings (the dashboard writes this; the robot reads it before every video) |
| `posted_log.json` | Every episode posted - the robot never repeats one |
| `.github/workflows/schedule.yml` | The 5-a-day schedule on GitHub |
| `.github/workflows/post_now.yml` | "Post a video now" button on GitHub (with a test-only option) |
| `1_setup.bat` ... `5_post_now_from_this_pc.bat` | Double-click helpers for Windows |

## Daily schedule (Houston time, winter/CST)

| Time | UTC | Video |
|---|---|---|
| 7:30 AM | 13:30 | Short |
| 11:15 AM | 17:15 | Full-Length |
| 3:15 PM | 21:15 | Full-Length |
| 6:00 PM | 00:00 | Short |
| 8:15 PM | 02:15 | Short - bedtime lullaby |

In summer (CDT) they all come one hour later on the clock. GitHub sometimes starts scheduled
runs late - that's normal. Change the format (Short / Full / Mix) or theme of any slot in the dashboard.

---

## Part A - On your PC (dashboard + test videos)

1. Install **Python** from python.org (tick **"Add python.exe to PATH"**).
2. Double-click **`1_setup.bat`** (installs everything, including FFmpeg; 2-5 minutes).
3. Double-click **`2_start_dashboard.bat`**. Your browser opens **http://127.0.0.1:5050**.
4. Choose your settings and press **Save settings**.
5. Test: in section 5 of the dashboard press **Test a Short**, then **Test a Full-Length video**.
   (Or double-click `3_test_short.bat` / `3b_test_full_length.bat`.) Nothing is uploaded.
   The video plays in the page and is saved in the `output` folder.

## Part B - Connect the YouTube channel (one time)

You can reuse the Google Cloud project you made for the Quran bot (uploads now have their own
limit of 100 a day per project, so both bots fit).

1. Copy `client_secret.json` from the quran-shorts-bot folder into this folder.
2. Double-click **`4_get_youtube_token.bat`**.
3. In the browser: choose the Google account, then pick the **Wiggle & Learn TV** channel → **Continue / Allow**.
4. The window prints `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` and also saves them in `.env`.

## Part C - GitHub secrets (Settings → Secrets and variables → Actions → New repository secret)

| Secret name | Needed? | Where it comes from |
|---|---|---|
| `YT_CLIENT_ID` | yes | step B4 |
| `YT_CLIENT_SECRET` | yes | step B4 |
| `YT_REFRESH_TOKEN` | yes | step B4 |
| `POLLINATIONS_API_KEY` | recommended (free) | https://enter.pollinations.ai - faster pictures, no small logo |
| `OPENAI_API_KEY` | optional (paid) | only if you choose "OpenAI images" |

## Part D - Test on GitHub before the schedule runs

1. GitHub → **Actions** tab → **Post a video now** → **Run workflow**.
2. Format **short**, Upload **test only (no upload)** → green **Run workflow**.
3. When the run shows a green ✓, open it → **Artifacts** → download and watch the video.
4. Do the same with format **full**.
5. Happy? Run it once more with **upload to YouTube** and check the channel.

From then on the schedule posts by itself. You can close everything on your PC.

## Where to change things

* **Watermark text** (top-left label in every video): dashboard → "Watermark text", or
  `watermark_text` in `config.json`. Its size/position is in `render.py` → search `self.wm`.
* **Characters** (Wiggle, Bo, Lulu): `CAST` at the top of `songwriter.py`.
* **More songs / words**: the lists in `songwriter.py` (ABC, COUNT_THINGS, COLORS, ANIMALS, HABITS ...).
* **Caption colors / size**: `render.py` → `caption_layout`.
* **Music speed**: `cartoon_bot.py` → `bpm = ...`.

## Selling this to clients later

* **Windows .exe**: package with PyInstaller (`pip install pyinstaller`, then
  `pyinstaller --onefile dashboard.py --add-data "templates;templates" --add-data "fonts;fonts"`).
* **Web app on a website**: run `dashboard.py` on a server (with `DASHBOARD_PASSWORD` set) - each
  client gets their own GitHub repo/secrets, or a server-side job queue with login + subscription check.

## Good to know

* The voice reads the lyrics in a sing-song rhythm on the beat of the music - free text-to-speech
  voices can't truly sing.
* YouTube's monetization rules don't favour large amounts of mass-produced, repetitive videos. Five
  a day is a lot. Watch the first week's videos and lower the number if the quality isn't there.
