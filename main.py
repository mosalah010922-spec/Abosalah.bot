
import os
import re
import asyncio
import tempfile
import subprocess
import requests
import textwrap

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg


# =====================================
# ABOSALAH STUDIO - CINEMATIC REELS
# =====================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CF_ACCOUNT = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CF_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")

VIDEO_MODEL = os.getenv(
    "VIDEO_MODEL_ID",
    "xai/grok-imagine-video"
)

IMAGE_MODEL = os.getenv(
    "CLOUDFLARE_MODEL_ID",
    "@cf/black-forest-labs/flux-2-klein-9b"
)

if not all([BOT_TOKEN, CF_ACCOUNT, CF_TOKEN]):
    raise RuntimeError("Missing environment variables")

VIDEO_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{CF_ACCOUNT}/ai/run"
)

IMAGE_URL = (
    f"https://api.cloudflare.com/client/v4/accounts/"
    f"{CF_ACCOUNT}/ai/run/{IMAGE_MODEL}"
)

WIDTH = 720
HEIGHT = 1280
MAX_SCENES = 8
MAX_STORY = 2500
MAX_VIDEO_SIZE = 45 * 1024 * 1024

bot = Bot(
    BOT_TOKEN,
    default=DefaultBotProperties(
        parse_mode=ParseMode.HTML
    )
)

dp = Dispatcher()
generation_lock = asyncio.Lock()


# =====================================
# STORY SCENES
# =====================================

def split_story(story):

    parts = re.split(
        r"(?<=[.!؟?])\s+|\n+",
        story.strip()
    )

    parts = [x.strip() for x in parts if x.strip()]

    if not parts:
        return []

    if len(parts) == 1 and len(parts[0]) > 300:
        parts = textwrap.wrap(parts[0], 250)

    count = min(MAX_SCENES, len(parts))
    size = max(1, (len(parts) + count - 1) // count)

    return [
        " ".join(parts[i:i + size])
        for i in range(0, len(parts), size)
    ][:MAX_SCENES]


# =====================================
# CINEMATIC PROMPTS
# =====================================

def build_video_prompt(scene, index, total):

    return f"""
Create a photorealistic live action movie scene.

STORY EVENT:
{scene}

SHOT {index} OF {total}.

VISUAL STYLE:
Ultra realistic cinematic movie.
Real human actors.
Natural skin and facial expressions.
Professional Hollywood cinematography.
Detailed realistic environments.
Dramatic lighting.
Natural body movements.
Realistic physics.

CHARACTERS:
Show multiple people when appropriate.
Give every character a distinct face,
age, hairstyle and clothing.
Keep character appearances consistent.
Show natural interactions between actors.
Characters should look at each other
when they speak.
Show expressive faces and gestures.

ACTION:
The characters must physically move.
Walking, turning, speaking, reacting,
moving hands and interacting naturally.
Use dynamic camera movements.
No slideshow.
No still-image animation.
No frozen characters.

DIALOGUE:
When the story includes dialogue,
show the appropriate character speaking.
Use natural conversational expressions.
Generate synchronized environmental audio
and dialogue where supported.

CAMERA:
Professional cinematic tracking shots.
Natural camera motion.
Medium shots and close ups.
Smooth transitions.

FORMAT:
Vertical 9:16.
Social media Reel.
720p.
Five seconds.
No text.
No subtitles.
No watermark.
"""


# =====================================
# CLOUDFLARE VIDEO GENERATION
# =====================================

def generate_video(prompt, output):

    response = requests.post(
        VIDEO_URL,
        headers={
            "Authorization": f"Bearer {CF_TOKEN}",
            "Content-Type": "application/json"
        },
        json={
            "model": VIDEO_MODEL,
            "input": {
                "prompt": prompt,
                "aspect_ratio": "9:16",
                "duration": 5,
                "resolution": "720p"
            }
        },
        timeout=(60, 600)
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Video API error {response.status_code}: "
            f"{response.text[:1500]}"
        )

    data = response.json()

    if data.get("success") is False:
        raise RuntimeError(str(data.get("errors")))

    result = data.get("result", data)

    video_url = result.get("video")

    if not video_url:
        raise RuntimeError(
            "Video model returned no video URL: "
            + str(data)[:1000]
        )

    video_response = requests.get(
        video_url,
        timeout=300
    )

    video_response.raise_for_status()

    with open(output, "wb") as f:
        f.write(video_response.content)

    if not Path(output).exists() or Path(output).stat().st_size < 1000:
        raise RuntimeError("Invalid generated video")

    return output


# =====================================
# ARABIC SUBTITLES
# =====================================

def make_subtitle(text, output):

    image = Image.new(
        "RGBA",
        (WIDTH, 230),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(image)

    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
    ]

    font = None

    for path in font_paths:
        if os.path.exists(path):
            font = ImageFont.truetype(path, 35)
            break

    if font is None:
        font = ImageFont.load_default()

    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = (current + " " + word).strip()

        if draw.textbbox((0, 0), test, font=font)[2] > 640:
            if current:
                lines.append(current)
            current = word
        else:
            current = test

    if current:
        lines.append(current)

    lines = lines[-3:]

    y = 35

    for line in lines:
        try:
            draw.text(
                (WIDTH // 2, y),
                line,
                font=font,
                fill="white",
                stroke_width=3,
                stroke_fill="black",
                anchor="mt",
                direction="rtl"
            )
        except (TypeError, ValueError):
            draw.text(
                (20, y),
                line,
                font=font,
                fill="white",
                stroke_width=3,
                stroke_fill="black"
            )

        y += 52

    image.save(output)


# =====================================
# FFMPEG
# =====================================

def run_ffmpeg(command):

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode:
        raise RuntimeError(result.stderr[-2500:])


def prepare_clip(ffmpeg, source, subtitle, output):

    command = [
        ffmpeg,
        "-y",
        "-i", str(source),
        "-loop", "1",
        "-i", str(subtitle),
        "-filter_complex",
        (
            "[0:v]scale=720:1280:"
            "force_original_aspect_ratio=increase,"
            "crop=720:1280[v];"
            "[v][1:v]overlay=0:1020:shortest=1,"
            "format=yuv420p[out]"
        ),
        "-map", "[out]",
        "-map", "0:a?",
        "-t", "5",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "24",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        str(output)
    ]

    run_ffmpeg(command)


# =====================================
# CREATE COMPLETE REEL
# =====================================

def create_movie(story, output):

    scenes = split_story(story)

    if not scenes:
        raise ValueError("Empty story")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as folder:

        temp = Path(folder)

        clips = []

        # Generate Arabic narration

        narration = temp / "narration.mp3"

        gTTS(
            text=story,
            lang="ar",
            slow=False
        ).save(str(narration))

        # Generate every moving scene

        for i, scene in enumerate(scenes, 1):

            print(f"Generating video scene {i}/{len(scenes)}")

            prompt = build_video_prompt(
                scene,
                i,
                len(scenes)
            )

            raw_video = temp / f"raw_{i}.mp4"
            subtitle = temp / f"subtitle_{i}.png"
            clip = temp / f"clip_{i}.mp4"

            generate_video(prompt, raw_video)

            make_subtitle(scene, subtitle)

            prepare_clip(
                ffmpeg,
                raw_video,
                subtitle,
                clip
            )

            clips.append(clip)

        # Join scenes

        concat = temp / "clips.txt"

        with open(concat, "w", encoding="utf-8") as f:
            for clip in clips:
                f.write(f"file '{clip}'\n")

        joined = temp / "joined.mp4"

        run_ffmpeg([
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat),
            "-c", "copy",
            str(joined)
        ])

        # Mix original generated audio with narrator

        run_ffmpeg([
            ffmpeg,
            "-y",
            "-i", str(joined),
            "-i", str(narration),
            "-filter_complex",
            (
                "[0:a]volume=0.35[a0];"
                "[1:a]volume=1.0[a1];"
                "[a0][a1]amix=inputs=2:"
                "duration=longest:dropout_transition=2[a]"
            ),
            "-map", "0:v",
            "-map", "[a]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "160k",
            "-shortest",
            "-movflags", "+faststart",
            str(output)
        ])

    return len(scenes)


# =====================================
# TELEGRAM
# =====================================

@dp.message(CommandStart())
async def start(message: Message):

    await message.answer(
        "🎬 <b>ABOSALAH STUDIO</b>\n\n"
        "❤️ أهلاً بيك في استوديو الأفلام السينمائية.\n\n"
        "📖 ابعت قصتك.\n"
        "🎥 هنحوّلها لمشاهد فيديو متحركة.\n"
        "👥 شخصيات متعددة.\n"
        "💬 كتابة عربية على المشاهد.\n"
        "🎙️ راوي عربي.\n"
        "🔊 صوت ومؤثرات من محرك الفيديو.\n"
        "📱 Reel عمودي 9:16.\n\n"
        "✨ ابعت القصة للبدء."
    )


@dp.message(F.text)
async def receive_story(message: Message):

    story = message.text.strip()

    if story.startswith("/"):
        return

    if len(story) < 50:
        await message.answer("اكتب قصة أطول شوية ❤️")
        return

    if len(story) > MAX_STORY:
        await message.answer("القصة طويلة جداً. الحد 2500 حرف.")
        return

    if generation_lock.locked():
        await message.answer("⏳ فيه فيلم بيتجهز حالياً.")
        return

    async with generation_lock:

        status = await message.answer(
            "🎬 استلمت قصتك!\n\n"
            "📖 جاري تقسيم المشاهد...\n"
            "🎥 جاري توليد فيديوهات متحركة...\n"
            "📝 جاري تجهيز الكتابة العربية...\n"
            "🎙️ جاري تجهيز الراوي...\n\n"
            "قد تستغرق العملية عدة دقائق."
        )

        try:

            with tempfile.TemporaryDirectory() as folder:

                output = Path(folder) / "reel.mp4"

                scene_count = await asyncio.to_thread(
                    create_movie,
                    story,
                    output
                )

                if output.stat().st_size > MAX_VIDEO_SIZE:
                    raise RuntimeError("Video exceeds Telegram size limit")

                await bot.send_video(
                    chat_id=message.chat.id,
                    video=FSInputFile(output),
                    caption=(
                        "🎬 <b>ABOSALAH STUDIO</b>\n\n"
                        "تم إنتاج Reel الخاص بك!\n\n"
                        f"🎥 المشاهد: {scene_count}\n"
                        "📱 المقاس: 9:16\n"
                        "📝 كتابة عربية\n"
                        "🎙️ راوي عربي\n"
                        "❤️ استمتع بفيلمك!"
                    ),
                    supports_streaming=True
                )

            await status.delete()

        except Exception as error:

            print("MOVIE ERROR:", repr(error))

            await status.edit_text(
                "⚠️ حصل خطأ أثناء إنتاج الفيلم.\n\n"
                f"<code>{str(error)[:1200]}</code>\n\n"
                "راجع Railway Logs."
            )


# =====================================
# START BOT
# =====================================

async def main():

    print("Abosalah Studio Started!")
    print("Video model:", VIDEO_MODEL)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
