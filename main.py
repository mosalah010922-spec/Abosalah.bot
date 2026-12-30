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
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = get_font(40)

    lines, current = [], ""
    for word in text.split():
        test = (current + " " + word).strip()
        if len(test) > 24 and current:
            lines.append(current)
            current = word
        else:
            current = test
    if current:
        lines.append(current)
    lines = lines[:4]

    lh = 58
    box_h = len(lines) * lh + 40
    top = HEIGHT - box_h - 90
    draw.rounded_rectangle((25, top, WIDTH - 25, HEIGHT - 70), radius=25, fill=(0, 0, 0, 180))
    y = top + 20
    for line in lines:
        shaped = get_display(reshape(line))
        draw.text((WIDTH // 2, y), shaped, font=font, fill=(255, 255, 255, 255),
                  anchor="mt", stroke_width=2, stroke_fill=(0, 0, 0, 255))
        y += lh

    Image.alpha_composite(image, overlay).convert("RGB").save(output_path, quality=95)
    return output_path


# ========== VOICE + CLIP ==========
def make_voice(text, output_path):
    gTTS(text=text, lang="ar", slow=False).save(output_path)
    return MP3(output_path).info.length


def make_clip(image_path, voice_path, duration, output_path, zoom_in=True):
    frames = max(1, int(duration * FPS))
    z = "min(zoom+0.0012,1.15)" if zoom_in else "if(eq(on,1),1.15,max(zoom-0.0012,1.0))"
    vf = (
        f"scale={WIDTH}:{HEIGHT},"
        f"zoompan=z='{z}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        "format=yuv420p"
    )
    cmd = [
        FFMPEG, "-y",
        "-i", image_path,
        "-i", voice_path,
        "-vf", vf,
        "-af", "apad",
        "-t", f"{duration:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_path


# ========== CREATE MOVIE ==========
STYLE = (
    "Highly realistic cinematic movie frame, vertical 9:16, natural lighting, "
    "detailed faces, professional film photography, no text, no letters, no watermark. "
)


def create_movie(story, progress=None):
    workdir = tempfile.mkdtemp(prefix="studio_")
    try:
        plan = analyze_story(story)
        looks = {c.get("name", ""): c.get("look", "") for c in plan.get("characters", [])}
        scenes = plan["scenes"]
        total_scenes = len(scenes)

        items = []
        for i, sc in enumerate(scenes):
            if progress:
                progress(f"المشهد {i + 1} من {total_scenes}")

            names = sc.get("characters") or []
            who = " ".join(f"Character {n}: {looks[n]}." for n in names if n in looks)
            visual = sc.get("visual") or sc.get("narration") or ""
            prompt = STYLE + who + " Scene: " + visual

            img = os.path.join(workdir, f"img_{i}.png")
            cap = os.path.join(workdir, f"cap_{i}.jpg")
            voice = os.path.join(workdir, f"voice_{i}.mp3")

            generate_image(prompt, img)
            add_caption(img, sc.get("caption") or sc.get("narration") or "", cap)
            narration = sc.get("narration") or sc.get("caption") or ""
            vlen = make_voice(narration, voice)
            items.append({"cap": cap, "voice": voice, "dur": max(3.0, vlen + 0.6)})

        total = sum(x["dur"] for x in items)
        if total < MIN_SECONDS:
            factor = MIN_SECONDS / total
            for x in items:
                x["dur"] *= factor

        clips = []
        for i, x in enumerate(items):
            if progress:
                progress(f"تجميع المشهد {i + 1} من {total_scenes}")
            clip = os.path.join(workdir, f"clip_{i}.mp4")
            make_clip(x["cap"], x["voice"], x["dur"], clip, zoom_in=(i % 2 == 0))
            clips.append(clip)

        listfile = os.path.join(workdir, "clips.txt")
        with open(listfile, "w", encoding="utf-8") as f:
            for c in clips:
                f.write("file '" + c.replace("'", "'\\''") + "'\n")

        final = os.path.join(workdir, "Reel.mp4")
        subprocess.run(
            [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", listfile,
             "-c", "copy", "-movflags", "+faststart", final],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        return final, workdir
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise


# ========== TELEGRAM ==========
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🎬 أهلاً بك في Abosalah Studio!\n\n"
        "ابعت قصتك وأنا أحوّلها لفيديو ريلز."
    )


@dp.message()
async def receive_story(message: Message):
    if not message.text:
        return
    story = message.text.strip()
    if story.startswith("/"):
        return
    if len(story) > MAX_STORY:
        await message.answer(f"القصة طويلة جدًا. الحد الأقصى {MAX_STORY} حرف.")
        return
    if len(story) < 100:
        await message.answer("ابعت قصة أطول شوية عشان نقدر نعمل منها فيلم.")
        return

    status = await message.answer("🎬 بدأت تجهيز الفيلم، ده ممكن ياخد وقت...")
    loop = asyncio.get_running_loop()

        async def edit(text):
        await status.edit_text("🎬 " + text)

    def progress(text):
        asyncio.run_coroutine_threadsafe(edit(text), loop)

    workdir = None
    try:
        video_path, workdir = await asyncio.to_thread(create_movie, story, progress)
        await status.edit_text("✅ الفيديو جاهز! جاري الإرسال...")
        await message.answer_video(
            video=FSInputFile(video_path),
            caption="🎬 Abosalah Studio",
            supports_streaming=True,
        )
        await status.delete()
    except Exception as error:
        print("VIDEO ERROR:", repr(error))
        await status.edit_text(
            "⚠️ حصل خطأ أثناء إنتاج الفيلم.\n\n"
            f"التفاصيل: {str(error)[:2000]}"
        )
    finally:
        if workdir:
            shutil.rmtree(workdir, ignore_errors=True)


async def main():
    print("Abosalah Studio Started!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
