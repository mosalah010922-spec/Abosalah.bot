import os
import re
import math
import asyncio
import tempfile
import subprocess
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, FSInputFile
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS
from mutagen.mp3 import MP3
import arabic_reshaper
from bidi.algorithm import get_display
import imageio_ffmpeg


# ==============================
# إعدادات البوت
# ==============================

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN غير موجود في Variables")

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()

WIDTH = 1280
HEIGHT = 720


# ==============================
# معالجة النص العربي
# ==============================

def arabic_text(text):
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def get_font(size):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"
    ]

    for path in paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


def split_story(story):
    sentences = re.split(r'(?<=[.!؟?])\s+|\n+', story.strip())
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        return []

    if len(sentences) == 1 and len(sentences[0]) > 400:
        sentence = sentences[0]
        sentences = [
            sentence[i:i + 350]
            for i in range(0, len(sentence), 350)
        ]

    max_scenes = 8
    group_size = math.ceil(len(sentences) / max_scenes)

    scenes = []

    for i in range(0, len(sentences), group_size):
        scenes.append(" ".join(sentences[i:i + group_size]))

    return scenes[:max_scenes]


# ==============================
# تصميم المشاهد السينمائية
# ==============================

def create_scene_image(text, number, output_path):

    img = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        (15, 19, 35)
    )

    draw = ImageDraw.Draw(img)

    draw.rectangle(
        (30, 30, WIDTH - 30, HEIGHT - 30),
        outline=(210, 165, 90),
        width=3
    )

    draw.text(
        (WIDTH // 2, 100),
        arabic_text(f"الفصل السينمائي - المشهد {number}"),
        font=get_font(36),
        fill=(235, 190, 110),
        anchor="mm"
    )

    draw.line(
        (250, 155, WIDTH - 250, 155),
        fill=(130, 105, 75),
        width=2
    )

    font = get_font(39)

    words = text.split()
    lines = []
    current = ""

    for word in words:
        test = current + " " + word if current else word
        shaped = arabic_text(test)

        if draw.textbbox((0, 0), shaped, font=font)[2] > 1000:
            if current:
                lines.append(current)
            current = word
        else:
            current = test

    if current:
        lines.append(current)

    lines = lines[:7]

    shaped_lines = [
        arabic_text(line) for line in lines
    ]

    draw.multiline_text(
        (WIDTH // 2, 360),
        "\n".join(shaped_lines),
        font=font,
        fill=(255, 255, 255),
        anchor="mm",
        align="center",
        spacing=24
    )

    draw.text(
        (WIDTH // 2, 635),
        arabic_text("قصة من إنتاج Abosalah Studio"),
        font=get_font(23),
        fill=(170, 170, 180),
        anchor="mm"
    )

    img.save(output_path)


# ==============================
# تحويل القصة إلى فيديو
# ==============================

def create_movie(story, output_path):

    scenes = split_story(story)

    if not scenes:
        raise ValueError("القصة فارغة")

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as temp:

        temp = Path(temp)

        image_files = []

        for index, scene in enumerate(scenes, start=1):

            image_path = temp / f"scene_{index}.png"

            create_scene_image(
                scene,
                index,
                image_path
            )

            image_files.append(image_path)

        audio_path = temp / "narration.mp3"
        audio_ready = False

        # إنشاء الراوي العربي
        try:
            gTTS(
                text=story,
                lang="ar",
                slow=False
            ).save(str(audio_path))

            audio_duration = MP3(str(audio_path)).info.length
            audio_ready = True

        except Exception:
            audio_duration = 0
            audio_ready = False

        # توزيع مدة المشاهد
        if audio_ready:
            weights = [max(1, len(s)) for s in scenes]
            total_weight = sum(weights)

            durations = [
                max(3, audio_duration * w / total_weight)
                for w in weights
            ]

            scale = (audio_duration + 0.5) / sum(durations)
            durations = [d * scale for d in durations]

        else:
            durations = [6] * len(scenes)

        # إنشاء ملف ترتيب المشاهد
        concat_file = temp / "scenes.txt"

        with open(concat_file, "w", encoding="utf-8") as f:

            for image_path, duration in zip(image_files, durations):

                f.write(f"file '{image_path}'\n")
                f.write(f"duration {duration:.3f}\n")

            # تكرار آخر صورة حتى يعمل ملف الفيديو بشكل صحيح
            f.write(f"file '{image_files[-1]}'\n")

        command = [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file)
        ]

        if audio_ready:
            command += ["-i", str(audio_path)]

        command += [
            "-vf", "scale=1280:720,format=yuv420p",
            "-r", "24",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p"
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
            str(output_path)
        ]

        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        if result.returncode != 0:
            raise RuntimeError("تعذر إنشاء الفيديو")

        return len(scenes), audio_ready


# ==============================
# واجهة تليجرام
# ==============================

@dp.message(CommandStart())
async def start(message: Message):

    name = message.from_user.first_name or "صديقي"

    await message.answer(
        f"🎬 أهلاً بيك يا <b>{name}</b>!\n\n"
        "❤️ نورت Abosalah Studio\n\n"
        "أنا بوت تحويل القصص إلى فيديو.\n\n"
        "📖 ابعتلي قصتك في رسالة واحدة.\n"
        "🎞️ وأنا هقسمها لمشاهد سينمائية.\n"
        "🎙️ وهحاول أضيف راوي عربي.\n"
        "📹 وفي النهاية هتستلم ملف MP4.\n\n"
        "✨ يلا نبدأ أول فيلم!"
    )


@dp.message(F.text)
async def receive_story(message: Message):

    story = message.text.strip()

    if story.startswith("/"):
        return

    if len(story) < 50:
        await message.answer(
            "❤️ ابعتلي قصة أطول شوية، "
            "على الأقل 50 حرف علشان نقدر نحولها لمشاهد."
        )
        return

    if len(story) > 2500:
        await message.answer(
            "⚠️ القصة طويلة على النسخة الأولى.\n"
            "من فضلك اختصرها إلى 2500 حرف."
        )
        return

    status = await message.answer(
        "🎬 استلمت قصتك بنجاح!\n\n"
        "📖 جاري تقسيم الأحداث...\n"
        "🎞️ جاري تصميم المشاهد...\n"
        "🎙️ جاري تجهيز الراوي..."
    )

    try:

        with tempfile.TemporaryDirectory() as temp:

            output = Path(temp) / "movie.mp4"

            scene_count, audio_ready = await asyncio.to_thread(
                create_movie,
                story,
                output
            )

            if output.stat().st_size > 45 * 1024 * 1024:
                raise RuntimeError("حجم الفيديو أكبر من الحد المسموح.")

            caption = (
                "🎬 <b>تم إنتاج فيلمك بنجاح!</b>\n\n"
                f"🎞️ عدد المشاهد: {scene_count}\n"
                f"🎙️ الراوي العربي: {'تمت إضافته' if audio_ready else 'لم تتوفر خدمة الصوت'}\n\n"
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

        print("ERROR:", repr(error))

        await status.edit_text(
            "⚠️ حصلت مشكلة أثناء إنتاج الفيديو.\n\n"
            "تأكد من اتصال الخدمة بالإنترنت، "
            "وحاول مرة تانية.\n\n"
            "❤️ هنطور النظام مع بعض."
        )


# ==============================
# تشغيل البوت
# ==============================

async def main():

    print("Abosalah Studio is running...")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
