
import os
import re
import math
import base64
import asyncio
import tempfile
import subprocess
from pathlib import Path

import requests
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from PIL import Image
from gtts import gTTS
from mutagen.mp3 import MP3
import imageio_ffmpeg


# ==========================================
# ABOSALAH STUDIO - AI CINEMATIC REELS
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN")
CLOUDFLARE_MODEL_ID = os.getenv(
    "CLOUDFLARE_MODEL_ID",
    "@cf/black-forest-labs/flux-2-klein-9b"
)

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN غير موجود")

if not CLOUDFLARE_ACCOUNT_ID:
    raise RuntimeError("CLOUDFLARE_ACCOUNT_ID غير موجود")

if not CLOUDFLARE_API_TOKEN:
    raise RuntimeError("CLOUDFLARE_API_TOKEN غير موجود")

if not CLOUDFLARE_MODEL_ID.startswith("@cf/"):
    CLOUDFLARE_MODEL_ID = "@cf/" + CLOUDFLARE_MODEL_ID.lstrip("/")

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()

WIDTH = 720
HEIGHT = 1280
FPS = 24
MAX_SCENES = 8
MAX_STORY_LENGTH = 2500
MAX_VIDEO_SIZE = 45 * 1024 * 1024

CF_URL = (
    "https://api.cloudflare.com/client/v4/accounts/"
    f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_MODEL_ID}"
)

generation_lock = asyncio.Lock()


# ==========================================
# STORY SEGMENTATION
# ==========================================

def split_story(story):

    sentences = re.split(
        r"(?<=[.!؟?])\s+|\n+",
        story.strip()
    )

    sentences = [
        s.strip()
        for s in sentences
        if s.strip()
    ]

    if not sentences:
        return []

    if len(sentences) == 1 and len(sentences[0]) > 350:

        sentence = sentences[0]

        sentences = [
            sentence[i:i + 300]
            for i in range(0, len(sentence), 300)
        ]

    count = min(MAX_SCENES, len(sentences))

    group_size = math.ceil(len(sentences) / count)

    scenes = []

    for i in range(0, len(sentences), group_size):

        scenes.append(
            " ".join(sentences[i:i + group_size])
        )

    return scenes[:MAX_SCENES]


# ==========================================
# CINEMATIC PROMPT ENGINE
# ==========================================

def build_prompt(scene, number, total):

    return f"""
Create an exceptionally realistic cinematic movie frame.

STORY:
{scene}

SCENE:
{number} of {total}

STYLE:
Photorealistic live-action cinema.
Real human faces and natural anatomy.
Realistic skin and clothing.
Professional movie cinematography.
Dramatic natural lighting.
Detailed realistic environments.
Beautiful cinematic color grading.
35mm film camera appearance.
High quality movie production.

CHARACTER CONTINUITY:
If a reference image is supplied, preserve the
same recognizable character identity, facial
features, age and clothing style.

SCENE DIRECTION:
Show the exact action described in the story.
Use a suitable camera angle and emotional
expression.

FORMAT:
Vertical portrait 9:16 composition.
Designed for cinematic social media Reels.

STRICT RULES:
No text.
No subtitles.
No logos.
No watermark.
No borders.
No collage.
No cartoon.
No anime.
No illustration.
"""


# ==========================================
# FLUX.2 KLEIN 9B
# ==========================================

def generate_flux(prompt, output_path, reference=None):

    files = {
        "prompt": (None, prompt),
        "width": (None, str(WIDTH)),
        "height": (None, str(HEIGHT))
    }

    reference_file = None

    try:

        if reference and Path(reference).exists():

            reference_file = open(reference, "rb")

            files["input_image_0"] = (
                "reference.png",
                reference_file,
                "image/png"
            )

        response = requests.post(
            CF_URL,
            headers={
                "Authorization":
                f"Bearer {CLOUDFLARE_API_TOKEN}"
            },
            files=files,
            timeout=(30, 240)
        )

        if response.status_code >= 400:

            raise RuntimeError(
                f"Cloudflare HTTP {response.status_code}: "
                f"{response.text[:1500]}"
            )

        payload = response.json()

        if payload.get("success") is False:

            raise RuntimeError(
                f"Cloudflare error: {payload.get('errors')}"
            )

        result = payload.get("result", payload)

        image_data = result.get("image")

        if not image_data:

            raise RuntimeError(
                "Cloudflare did not return an image"
            )

        if image_data.startswith("data:"):

            image_data = image_data.split(",", 1)[1]

        image_bytes = base64.b64decode(image_data)

        with open(output_path, "wb") as f:

            f.write(image_bytes)

        with Image.open(output_path) as img:

            img.verify()

        return output_path

    finally:

        if reference_file:

            reference_file.close()


# ==========================================
# REFERENCE IMAGE
# ==========================================

def create_reference(source, destination):

    with Image.open(source) as image:

        image = image.convert("RGB")

        image.thumbnail(
            (480, 480),
            Image.Resampling.LANCZOS
        )

        image.save(destination, format="PNG")


# ==========================================
# FFMPEG
# ==========================================

def run_ffmpeg(command):

    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if result.returncode != 0:

        raise RuntimeError(
            "FFmpeg error: " +
            (result.stderr[-2000:] if result.stderr else "")
        )


def make_clip(ffmpeg, image, output, duration):

    frames = max(1, int(duration * FPS))

    zoom = (
        "zoompan="
        "z='min(zoom+0.00045,1.07)':"
        "x='iw/2-(iw/zoom/2)':"
        "y='ih/2-(ih/zoom/2)':"
        f"d={frames}:"
        f"s={WIDTH}x{HEIGHT}:"
        f"fps={FPS},"
        "format=yuv420p"
    )

    command = [
        ffmpeg,
        "-y",
        "-loop", "1",
        "-i", str(image),
        "-vf", zoom,
        "-t", str(duration),
        "-r", str(FPS),
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "27",
        "-pix_fmt", "yuv420p",
        str(output)
    ]

    run_ffmpeg(command)


# ==========================================
# MOVIE GENERATION
# ==========================================

def create_movie(story, output):

    scenes = split_story(story)

    if not scenes:

        raise ValueError("القصة فارغة")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as folder:

        temp = Path(folder)

        audio = temp / "narration.mp3"

        audio_ready = False
        audio_duration = 0

        # Arabic narration

        try:

            gTTS(
                text=story,
                lang="ar",
                slow=False
            ).save(str(audio))

            audio_duration = MP3(str(audio)).info.length

            audio_ready = audio_duration > 0

        except Exception as error:

            print("TTS ERROR:", repr(error))

        # Scene durations

        if audio_ready:

            weights = [
                max(1, len(s))
                for s in scenes
            ]

            total = sum(weights)

            durations = [
                max(2.5, audio_duration * w / total)
                for w in weights
            ]

            scale = (
                audio_duration + 0.2
            ) / sum(durations)

            durations = [
                d * scale
                for d in durations
            ]

        else:

            durations = [5.5] * len(scenes)

        # Generate FLUX images

        images = []

        previous_reference = None

        for index, scene in enumerate(scenes, start=1):

            image_path = temp / f"scene_{index}.png"

            prompt = build_prompt(
                scene,
                index,
                len(scenes)
            )

            print(
                f"Generating scene {index}/{len(scenes)}"
            )

            generate_flux(
                prompt,
                image_path,
                previous_reference
            )

            images.append(image_path)

            reference_path = (
                temp / f"reference_{index}.png"
            )

            create_reference(
                image_path,
                reference_path
            )

            previous_reference = reference_path

        # Create moving clips

        clips = []

        for index, (image, duration) in enumerate(
            zip(images, durations),
            start=1
        ):

            clip = temp / f"clip_{index}.mp4"

            make_clip(
                ffmpeg,
                image,
                clip,
                duration
            )

            clips.append(clip)

        # Join clips

        concat = temp / "clips.txt"

        with open(concat, "w", encoding="utf-8") as f:

            for clip in clips:

                safe_path = str(clip).replace(
                    "'", "'\\''"
                )

                f.write(
                    f"file '{safe_path}'\n"
                )

        command = [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat)
        ]

        if audio_ready:

            command += [
                "-i", str(audio)
            ]

        command += [
            "-c:v", "copy"
        ]

        if audio_ready:

            command += [
                "-c:a", "aac",
                "-b:a", "128k",
                "-shortest"
            ]

        else:

            command += ["-an"]

        command += [
            "-movflags", "+faststart",
            str(output)
        ]

        run_ffmpeg(command)

    return len(scenes), audio_ready


# ==========================================
# TELEGRAM BOT
# ==========================================

@dp.message(CommandStart())
async def start(message: Message):

    name = message.from_user.first_name or "صديقي"

    await message.answer(
        f"🎬 أهلاً بيك يا <b>{name}</b>!\n\n"
        "❤️ نورت Abosalah Studio\n\n"
        "أنا استوديو تحويل القصص إلى أفلام Reels.\n\n"
        "📖 ابعتلي قصتك.\n"
        "🎞️ هقسمها لمشاهد سينمائية.\n"
        "🖼️ هولّد صور واقعية باستخدام FLUX.\n"
        "🎙️ هضيف راوي عربي.\n"
        "📱 وهتستلم فيديو عمودي.\n\n"
        "✨ يلا نبدأ!"
    )


@dp.message(F.text)
async def receive_story(message: Message):

    story = message.text.strip()

    if story.startswith("/"):

        return

    if len(story) < 50:

        await message.answer(
            "❤️ ابعتلي قصة أطول شوية، "
            "على الأقل 50 حرف."
        )

        return

    if len(story) > MAX_STORY_LENGTH:

        await message.answer(
            "⚠️ اختصر القصة إلى 2500 حرف."
        )

        return

    if generation_lock.locked():

        await message.answer(
            "⏳ فيه فيلم بيتجهز حاليًا. "
            "استنى شوية وجرب تاني."
        )

        return

    status = await message.answer(
        "🎬 استلمت قصتك!\n\n"
        "📖 جاري تقسيم الأحداث...\n"
        "🖼️ جاري توليد المشاهد باستخدام FLUX...\n"
        "🎙️ جاري تجهيز الراوي العربي...\n\n"
        "قد تستغرق العملية عدة دقائق."
    )

    async with generation_lock:

        try:

            with tempfile.TemporaryDirectory() as folder:

                output = Path(folder) / "movie.mp4"

                scene_count, audio_ready = await asyncio.to_thread(
                    create_movie,
                    story,
                    output
                )

                if not output.exists():

                    raise RuntimeError(
                        "لم يتم إنشاء الفيديو"
                    )

                if output.stat().st_size > MAX_VIDEO_SIZE:

                    raise RuntimeError(
                        "حجم الفيديو أكبر من الحد المسموح"
                    )

                caption = (
                    "🎬 <b>تم إنتاج فيلمك بنجاح!</b>\n\n"
                    f"🎞️ عدد المشاهد: {scene_count}\n"
                    "🖼️ الصور: FLUX.2 Klein 9B\n"
                    f"🎙️ الراوي العربي: "
                    f"{'تمت إضافته' if audio_ready else 'غير متوفر'}\n"
                    "📱 المقاس: Reels 9:16\n\n"
                    "❤️ إنتاج Abosalah Studio"
                )

                await bot.send_video(
                    chat_id=message.chat.id,
                    video=FSInputFile(output),
                    caption=caption,
                    supports_streaming=True
                )

            await status.delete()

        except Exception as error:

            print(
                "MOVIE ERROR:",
                repr(error)
            )

            await status.edit_text(
                "⚠️ حصلت مشكلة أثناء إنتاج الفيلم.\n\n"
                "راجع Railway Logs لمعرفة الخطأ.\n\n"
                "❤️ هنحل المشكلة ونكمل التطوير."
            )


# ==========================================
# START
# ==========================================

async def main():

    print("Abosalah Studio is running!")

    print(
        "Cloudflare model:",
        CLOUDFLARE_MODEL_ID
    )

    await dp.start_polling(bot)


if __name__ == "__main__":

    asyncio.run(main())
