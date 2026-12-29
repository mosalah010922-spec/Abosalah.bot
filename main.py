
import os
import re
import io
import gc
import json
import base64
import shutil
import asyncio
import tempfile
import subprocess
import requests

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS
from mutagen.mp3 import MP3
from arabic_reshaper import reshape
from bidi.algorithm import get_display
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
import imageio_ffmpeg


# =========================
# SETTINGS
# =========================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CF_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CF_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

IMAGE_MODEL = os.getenv(
    "CLOUDFLARE_MODEL_ID",
    "@cf/black-forest-labs/flux-2-klein-9b"
)

IMAGE_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{CF_ACCOUNT}/ai/run/{IMAGE_MODEL}"
)

WIDTH = 720
HEIGHT = 1280
FPS = 24
MAX_SCENES = 5
MAX_STORY = 2500

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

if not BOT_TOKEN or not CF_ACCOUNT or not CF_TOKEN:
    raise RuntimeError("Missing Telegram or Cloudflare environment variables")


# =========================
# STORY SCENES
# =========================

def split_story(story):
    sentences = re.split(r'(?<=[.!؟?])\s+', story.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        raise ValueError("القصة فارغة")

    count = min(MAX_SCENES, len(sentences))
    scenes = [[] for _ in range(count)]

    for i, sentence in enumerate(sentences):
        scenes[i % count].append(sentence)

    result = [" ".join(scene) for scene in scenes]
    return [x for x in result if x]


# =========================
# CLOUDFLARE IMAGE
# =========================

def generate_image(prompt, output_path):
    files = {
        "prompt": (None, prompt),
        "width": (None, str(WIDTH)),
        "height": (None, str(HEIGHT)),
    }

    headers = {
        "Authorization": f"Bearer {CF_TOKEN}"
    }

    response = requests.post(
        IMAGE_URL,
        headers=headers,
        files=files,
        timeout=180
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Cloudflare Image API error "
            f"{response.status_code}: {response.text[:1000]}"
        )

    data = response.json()

    if not data.get("success"):
        raise RuntimeError(
            "Cloudflare error: " +
            json.dumps(data.get("errors", []), ensure_ascii=False)
        )

    image_data = data.get("result", {}).get("image")

    if not image_data:
        raise RuntimeError("Cloudflare did not return an image")

    if image_data.startswith("data:"):
        image_data = image_data.split(",", 1)[1]

    raw = base64.b64decode(image_data)

    with open(output_path, "wb") as f:
        f.write(raw)

    return output_path


# =========================
# ARABIC TEXT ON IMAGE
# =========================

def get_font(size):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]

    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


def prepare_arabic(text):
    return get_display(reshape(text))


def add_arabic_caption(image_path, text, output_path):
    image = Image.open(image_path).convert("RGBA")
    image = image.resize((WIDTH, HEIGHT))

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font = get_font(38)

    # Split Arabic text into readable lines
    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()

        if len(test) > 30:
            lines.append(current)
            current = word
        else:
            current = test

    if current:
        lines.append(current)

    lines = lines[:5]

    line_height = 55
    box_height = len(lines) * line_height + 55
    top = HEIGHT - box_height - 75

    draw.rounded_rectangle(
        (25, top, WIDTH - 25, HEIGHT - 45),
        radius=25,
        fill=(0, 0, 0, 175)
    )

    y = top + 25

    for line in lines:
        shaped = prepare_arabic(line)

        draw.text(
            (WIDTH // 2, y),
            shaped,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mt",
            stroke_width=1,
            stroke_fill=(0, 0, 0, 255)
        )

        y += line_height

    final = Image.alpha_composite(image, overlay)
    final.convert("RGB").save(output_path, quality=95)

    return output_path


# =========================
# VIDEO CLIP
# =========================

def make_clip(image_path, duration, output_path):
    frames = max(1, int(duration * FPS))

    zoom_filter = (
        "scale=720:1280:force_original_aspect_ratio=increase,"
        "crop=720:1280,"
        f"zoompan=z='min(zoom+0.0015,1.12)':"
        f"d={frames}:s=720x1280:fps={FPS},"
        "format=yuv420p"
    )

    command = [
        FFMPEG,
        "-y",
        "-loop", "1",
        "-i", image_path,
        "-vf", zoom_filter,
        "-t", str(duration),
        "-an",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "25",
        "-pix_fmt", "yuv420p",
        output_path
    ]

    subprocess.run(
        command,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )

    return output_path


# =========================
# AUDIO
# =========================

def make_voice(text, output_path):
    tts = gTTS(text=text, lang="ar", slow=False)
    tts.save(output_path)

    duration = MP3(output_path).info.length

    return max(3.0, duration + 0.5)


# =========================
# CREATE COMPLETE REEL
# =========================

def create_movie(story):
    workdir = tempfile.mkdtemp(prefix="abosalah_")

    try:
        scenes = split_story(story)

        video_files = []
        audio_files = []

        character_description = (
            "A consistent 10-year-old Egyptian boy named Adam, "
            "short dark hair, warm brown eyes, wearing the same "
            "simple blue jacket, realistic cinematic appearance. "
        )

        for index, scene in enumerate(scenes):
            image_path = os.path.join(
                workdir, f"image_{index}.png"
            )

            caption_path = os.path.join(
                workdir, f"caption_{index}.jpg"
            )

            voice_path = os.path.join(
                workdir, f"voice_{index}.mp3"
            )

            clip_path = os.path.join(
                workdir, f"clip_{index}.mp4"
            )

            prompt = (
                "Create a highly realistic cinematic movie frame, "
                "vertical 9:16 composition, no text, no letters, "
                "no watermark. "
                + character_description
                + "Scene description: "
                + scene
                + ". Beautiful cinematic lighting, realistic village "
                "environment, detailed faces, professional film "
                "photography, natural colors."
            )

            generate_image(prompt, image_path)

            add_arabic_caption(
                image_path,
                scene,
                caption_path
            )

            duration = make_voice(scene, voice_path)

            make_clip(
                caption_path,
                duration,
                clip_path
            )

            video_files.append(clip_path)
            audio_files.append(voice_path)

        # Join video clips
        video_list = os.path.join(workdir, "videos.txt")

        with open(video_list, "w", encoding="utf-8") as f:
            for path in video_files:
                safe = path.replace("'", "'\\''")
                f.write(f"file '{safe}'\n")

        silent_video = os.path.join(workdir, "silent.mp4")

        subprocess.run(
            [
                FFMPEG, "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", video_list,
                "-c", "copy",
                silent_video
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        # Join narration audio
        audio_list = os.path.join(workdir, "audio.txt")

        with open(audio_list, "w", encoding="utf-8") as f:
            for path in audio_files:
                safe = path.replace("'", "'\\''")
                f.write(f"file '{safe}'\n")

        narration = os.path.join(workdir, "narration.mp3")

        subprocess.run(
            [
                FFMPEG, "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", audio_list,
                "-c:a", "libmp3lame",
                "-q:a", "4",
                narration
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        final_video = os.path.join(workdir, "Abosalah_Reel.mp4")

        subprocess.run(
            [
                FFMPEG, "-y",
                "-i", silent_video,
                "-i", narration,
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "128k",
                "-shortest",
                "-movflags", "+faststart",
                final_video
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        return final_video, workdir

    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise


# =========================
# TELEGRAM BOT
# =========================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🎬 أهلاً بك في Abosalah Studio!\n\n"
        "أرسل قصتك وسأحوّلها إلى فيديو Reels "
        "عمودي مع مشاهد متحركة وكتابة عربية وراوي."
    )


@dp.message()
async def receive_story(message: Message):
    if not message.text:
        return

    story = message.text.strip()

    if story.startswith("/"):
        return

    if len(story) > MAX_STORY:
        await message.answer(
            f"القصة طويلة جدًا. الحد الأقصى {MAX_STORY} حرف."
        )
        return

    if len(story) < 30:
        await message.answer(
            "ابعت قصة أطول شوية عشان نقدر نعمل منها مشاهد."
        )
        return

    status = await message.answer(
        "🎬 بدأت تجهيز الفيلم...\n"
        "⏳ جاري توليد المشاهد والصوت، انتظر قليلًا."
    )

    workdir = None

    try:
        video_path, workdir = await asyncio.to_thread(
            create_movie,
            story
        )

        await status.edit_text(
            "✅ تم إنتاج الفيديو! جاري إرساله..."
        )

        await message.answer_video(
            video=FSInputFile(video_path),
            caption="🎬 Abosalah Studio\nفيلمك أصبح جاهزًا ❤️",
            supports_streaming=True
        )

        await status.delete()

    except Exception as error:
        print("VIDEO ERROR:", repr(error))

        await status.edit_text(
            "⚠️ حصل خطأ أثناء إنتاج الفيلم.\n\n"
            f"التفاصيل: {str(error)[:2500]}\n\n"
            "راجع Railway Logs."
        )

    finally:
        if workdir:
            shutil.rmtree(workdir, ignore_errors=True)


async def main():
    print("Abosalah Studio Started!")
    print("Image model:", IMAGE_MODEL)
    print("Video mode: Free image animation with FFmpeg")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
