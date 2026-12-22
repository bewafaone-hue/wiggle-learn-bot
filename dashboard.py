"""
Wiggle & Learn TV - control dashboard
=====================================
A small website that edits config.json (formats per time slot, theme, art style, voice ...)
and can make a TEST video on this computer (not uploaded).

Run on your PC:  double-click 2_start_dashboard.bat   (or: python dashboard.py)
Then open:       http://127.0.0.1:5050

Optional settings in your .env file:
  GITHUB_TOKEN=...       lets the dashboard save config.json straight to GitHub
  GITHUB_REPO=you/repo   e.g. bewafaone-hue/wiggle-learn-bot
  DASHBOARD_PASSWORD=... asks for a password (use this if you host it online)
"""
import base64
import json
import os
import subprocess
import sys
import threading
from functools import wraps
from pathlib import Path

import requests
from flask import Flask, Response, jsonify, render_template, request, send_file

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

import cartoon_bot as bot
import songwriter
from audio import VOICES, VOICE_STYLES
from visuals import ART_STYLES

app = Flask(__name__)
BASE = Path(__file__).resolve().parent
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
PASSWORD = os.getenv("DASHBOARD_PASSWORD", "").strip()
test_job = {"running": False, "log": "", "video": None}

STYLE_NAMES = {"bright_3d": "Bright 3D cartoon", "storybook_2d": "Cute 2D storybook",
               "claymation": "Claymation", "flat_vector": "Simple flat cartoon"}


def protected(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if PASSWORD:
            auth = request.authorization
            if not auth or auth.password != PASSWORD:
                return Response("Password required", 401, {"WWW-Authenticate": 'Basic realm="Wiggle Dashboard"'})
        return f(*a, **kw)
    return wrapper


def gh_headers():
    return {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}


def github_get_file(path):
    r = requests.get(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), params={"ref": GITHUB_BRANCH}, timeout=20)
    if r.status_code == 200:
        j = r.json()
        return base64.b64decode(j["content"]).decode("utf-8"), j["sha"]
    return None, None


def github_put_file(path, text, message):
    _, sha = github_get_file(path)
    body = {"message": message, "branch": GITHUB_BRANCH, "content": base64.b64encode(text.encode()).decode()}
    if sha:
        body["sha"] = sha
    r = requests.put(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), json=body, timeout=20)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"GitHub said {r.status_code}: {r.text[:200]}")


@app.route("/")
@protected
def index():
    return render_template("index.html", github=bool(GITHUB_TOKEN and GITHUB_REPO), repo=GITHUB_REPO)


@app.route("/api/options")
@protected
def options():
    return jsonify(
        themes=[{"key": "random", "name": "Random (mix of the ticked themes)"}] +
               [{"key": k, "name": v} for k, v in songwriter.THEMES.items()],
        styles=[{"key": k, "name": STYLE_NAMES.get(k, k)} for k in ART_STYLES],
        voices=[{"key": "random", "name": "Random voice each video"}] + [{"key": k, "name": v} for k, v in VOICES.items()],
        voice_styles=list(VOICE_STYLES),
    )


@app.route("/api/config", methods=["GET"])
@protected
def get_config():
    cfg = bot.load_config()
    source = "this computer"
    if GITHUB_TOKEN and GITHUB_REPO:
        try:
            text, _ = github_get_file("config.json")
            if text:
                user = json.loads(text)
                slots = {**bot.DEFAULT_CONFIG["slots"], **user.get("slots", {})}
                cfg = {**bot.DEFAULT_CONFIG, **user, "slots": slots}
                source = "GitHub"
        except Exception as e:
            source = f"this computer (GitHub error: {e})"
    plog = bot.load_log()
    return jsonify(config=cfg, source=source, posted_count=len(plog["posted"]), recent=plog["posted"][-12:][::-1])


@app.route("/api/config", methods=["POST"])
@protected
def save_config():
    new = request.get_json(force=True)
    cfg = bot.load_config()
    allowed = ["theme", "random_themes", "slots", "art_style", "image_provider", "consistent_characters", "voice",
               "voice_style", "lyrics_source", "music_volume", "show_captions", "watermark_text", "short_title",
               "full_title", "add_song_name_to_title", "description", "hashtags", "privacy",
               "contains_synthetic_media"]
    for k in allowed:
        if k in new:
            cfg[k] = new[k]
    for name, s in cfg["slots"].items():
        if s.get("format") not in ("short", "full", "mix"):
            return jsonify(ok=False, message=f"Slot {name}: format must be short, full or mix"), 400
    if cfg["privacy"] not in ("public", "unlisted", "private"):
        return jsonify(ok=False, message="Privacy must be public, unlisted or private"), 400
    cfg["made_for_kids"] = True
    text = json.dumps(cfg, indent=2, ensure_ascii=False)
    bot.CONFIG.write_text(text, encoding="utf-8")
    msg = "Saved to config.json on this computer."
    if GITHUB_TOKEN and GITHUB_REPO:
        try:
            github_put_file("config.json", text, "Dashboard: update config.json")
            msg += " Also saved to GitHub - the next scheduled video will use it."
        except Exception as e:
            msg += f" GitHub save FAILED: {e}"
    else:
        msg += " To use it for the scheduled videos, upload config.json to GitHub (see README)."
    return jsonify(ok=True, message=msg)


def run_test(args):
    test_job.update(running=True, log="", video=None)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen([sys.executable, str(BASE / "cartoon_bot.py"), "--no-upload", *args], cwd=BASE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", env=env)
    for line in proc.stdout:
        test_job["log"] += line
    proc.wait()
    latest = BASE / "output" / "latest.txt"
    if proc.returncode == 0 and latest.exists():
        test_job["video"] = latest.read_text(encoding="utf-8").strip()
    test_job["log"] += f"\nFinished (exit code {proc.returncode})."
    test_job["running"] = False


@app.route("/api/test", methods=["POST"])
@protected
def start_test():
    if test_job["running"]:
        return jsonify(ok=False, message="A test is already running.")
    d = request.get_json(force=True) or {}
    args = ["--format", "full" if d.get("format") == "full" else "short"]
    if d.get("theme") and d["theme"] != "random":
        args += ["--theme", d["theme"]]
    threading.Thread(target=run_test, args=(args,), daemon=True).start()
    return jsonify(ok=True, message="Test video started - this takes 2-10 minutes...")


@app.route("/api/test/status")
@protected
def test_status():
    return jsonify(running=test_job["running"], log=test_job["log"][-6000:], video=bool(test_job["video"]))


@app.route("/api/test/video")
@protected
def test_video():
    if not test_job["video"] or not Path(test_job["video"]).exists():
        return "No test video yet", 404
    return send_file(test_job["video"], mimetype="video/mp4")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5050"))
    print(f"\n  Dashboard running: open http://127.0.0.1:{port} in your browser\n")
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=port, debug=False)
