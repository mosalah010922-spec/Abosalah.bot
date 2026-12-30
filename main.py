import os
import re
import json
import base64
import shutil
import asyncio
import tempfile
import subprocess
import time
import requests

from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS
from mutagen.mp3 import MP3
from arabic_reshaper import reshape
from bidi.algorithm import get_display
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
import imageio_ffmpeg

# ========== SETTINGS ==========
BOT_TOKEN = os.getenv("BOT_TOKEN")
CF_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CF_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

IMAGE_MODEL = os.getenv("CLOUDFLARE_MODEL_ID", "@cf/black-forest-labs/flux-2-klein-9b")
TEXT_MODEL = os.getenv("CLOUDFLARE_TEXT_MODEL", "@cf/meta/llama-3.1-8b-instruct")

BASE = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/ai/run/"
IMAGE_URL = BASE + IMAGE_MODEL
TEXT_URL = BASE + TEXT_MODEL

WIDTH, HEIGHT, FPS = 720, 1280, 24
MIN_SECONDS = 180
MAX_SCENES = 18
MAX_STORY = 6000

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

if not BOT_TOKEN or not CF_ACCOUNT or not CF_TOKEN:
    raise RuntimeError("Missing environment variables")

HEADERS = {"Authorization": f"Bearer {CF_TOKEN}"}


# ========== STORY ANALYSIS ==========
def ask_llm(story):
    system = (
        "You are a film director. Read the Arabic story and return ONLY valid JSON, no extra text. "
        "Format: {\"characters\":[{\"name\":\"Arabic name\",\"look\":\"English visual description: age, gender, face, hair, clothes\"}],"
        "\"scenes\":[{\"caption\":\"short Arabic on-screen text of the event, max 12 words\","
        "\"narration\":\"Arabic narration for the voice, 1-2 sentences\","
        "\"visual\":\"English description of what we see\","
        "\"characters\":[\"names of characters in this scene\"]}]}. "
        "Keep the story order. Use 12 to 18 scenes. Use only characters from the story."
    )
    body = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": story},
        ],
        "max_tokens": 4000,
    }
    r = requests.post(TEXT_URL, headers=HEADERS, json=body, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"LLM error {r.status_code}: {r.text[:500]}")
    text = r.json().get("result", {}).get("response", "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no json")
    return json.loads(text[start:end + 1])


def fallback_plan(story):
    sentences = [s.strip() for s in re.split(r'(?<=[.!؟?])\s+', story.strip()) if s.strip()]
    if not sentences:
        raise ValueError("القصة فارغة")
    count = min(MAX_SCENES, len(sentences))
    size = -(-len(sentences) // count)
    scenes = []
    for i in range(0, len(sentences), size):
        part = " ".join(sentences[i:i + size])
        scenes.append({"caption": part[:80], "narration": part, "visual": part, "characters": []})
    return {"characters": [], "scenes": scenes}


def analyze_story(story):
    for _ in range(2):
        try:
            plan = ask_llm(story)
            if plan.get("scenes"):
                plan["scenes"] = plan["scenes"][:MAX_SCENES]
                return plan
        except Exception as e:
            print("LLM retry:", repr(e))
    return fallback_plan(story)


# ========== IMAGE ==========
def generate_image(prompt, output_path):
    r = None
    for attempt in range(3):
        files = {
            "prompt": (None, prompt),
            "width": (None, str(WIDTH)),
            "height": (None, str(HEIGHT)),
        }
        r = requests.post(IMAGE_URL, headers=HEADERS, files=files, timeout=180)
        if r.status_code == 200:
            data = r.json()
            img = data.get("result", {}).get("image")
            if data.get("success") and img:
                if img.startswith("data:"):
                    img = img.split(",", 1)[1]
                with open(output_path, "wb") as f:
                    f.write(base64.b64decode(img))
                return output_path
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Image API failed: {r.status_code} {r.text[:500]}")


# ========== ARABIC CAPTION ==========
def get_font(size):
    for p in [
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def add_caption(image_path, text, output_path):
    image = Image.open(image_path).convert("RGBA").resize((WIDTH, HEIGHT))
