
import asyncio
import os
import random
import re
import uuid
from pathlib import Path
from html import escape
from urllib.parse import quote

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    Message, CallbackQuery, FSInputFile,
    InlineKeyboardMarkup, InlineKeyboardButton
)

# =========================
# الإعدادات
# =========================

TOKEN = os.getenv("BOT_TOKEN", "PUT_YOUR_BOT_TOKEN_HERE")
OWNER = "@abosaalaah"

MAX_SIZE = 48 * 1024 * 1024
BASE = Path(__file__).resolve().parent
TEMP = BASE / "tmp"
TEMP.mkdir(exist_ok=True)

dp = Dispatcher()
session = None
busy = set()
favorites = {}

CAPTIONS = [
    "🎶 الموسيقى بتحلي اليوم 💜",
    "🎧 اسمع بقلبك واستمتع ✨",
    "💜 نورت عالم الموسيقى!",
    "🔥 اختيارك جامد يا نجم!",
    "🎼 خلي يومك مليان موسيقى!",
    "✨ أحلى ناس تستاهل أحلى أغاني!",
    "🎵 استمتع باللحن يا صاحبي!",
    "💫 الموسيقى لغة القلوب!",
    "🎧 مزاج رايق وموسيقى حلوة!",
    "🤍 نورت عالمنا الموسيقي!",
    "🔥 اسمع واستمتع يا أسطورة!",
    "🎶 كل الحب من صاحب البوت 💜",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 MusicBot/1.0"
}

# =========================
# البحث
# =========================

async def get_json(url, params=None):
    try:
        async with session.get(
            url,
            params=params,
            headers=HEADERS,
            timeout=aiohttp.ClientTimeout(total=25)
        ) as response:

            if response.status != 200:
                return None

            return await response.json(content_type=None)

    except Exception:
        return None


async def search_music(query):

    params = [
        ("q", f'mediatype:audio AND format:MP3 AND licenseurl:*creativecommons* AND (title:"{query}" OR creator:"{query}")'),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("rows", "15"),
        ("output", "json")
    ]

    data = await get_json(
        "https://archive.org/advancedsearch.php",
        params
    )

    if not data:
        return []

    docs = data.get("response", {}).get("docs", [])
    tracks = []

    for item in docs:

        ident = item.get("identifier")

        if not ident:
            continue

        creator = item.get("creator", "Unknown")

        if isinstance(creator, list):
            creator = creator[0] if creator else "Unknown"

        tracks.append({
            "id": ident,
            "title": str(item.get("title") or ident),
            "artist": str(creator),
            "page": f"https://archive.org/details/{ident}"
        })

    return tracks


# =========================
# تجهيز الأغنية
# =========================

async def get_audio(track):

    ident = track["id"]

    data = await get_json(
        f"https://archive.org/metadata/{ident}"
    )

    if not data:
        return None

    # التحقق من الترخيص
    metadata = data.get("metadata", {})
    license_url = str(metadata.get("licenseurl", "")).lower()

    if "creativecommons.org" not in license_url:
        return None

    files = data.get("files", [])

    mp3_files = [
        f for f in files
        if str(f.get("name", "")).lower().endswith(".mp3")
    ]

    # اختيار ملف مناسب للحجم
    mp3_files = [
        f for f in mp3_files
        if 0 < int(f.get("size", 0) or 0) <= MAX_SIZE
    ]

    if not mp3_files:
        return None

    best = max(
        mp3_files,
        key=lambda f: int(f.get("size", 0) or 0)
    )

    name = best["name"]

    return (
        f"https://archive.org/download/{ident}/"
        + quote(name, safe="/")
    )


async def download_audio(url, path):

    try:
        async with session.get(
            url,
            headers=HEADERS,
            timeout=aiohttp.ClientTimeout(total=180)
        ) as response:

            if response.status != 200:
                return False

            size = int(response.headers.get("Content-Length", 0))

            if size > MAX_SIZE:
                return False

            total = 0

            with open(path, "wb") as file:

                async for chunk in response.content.iter_chunked(65536):

                    total += len(chunk)

                    if total > MAX_SIZE:
                        return False

                    file.write(chunk)

        return path.exists() and path.stat().st_size > 2048

    except Exception:
        return False


# =========================
# إرسال الأغنية
# =========================

async def send_track(message, track):

    user_id = message.from_user.id

    if user_id in busy:
        await message.answer("⏳ استنى التحميل الحالي يخلص يا نجم 💜")
        return False

    busy.add(user_id)

    status = await message.answer(
        f"🎧 بجهزلك أغنية {escape(track['title'])}...\n"
        "⏳ لحظات وتكون عندك!"
    )

    path = TEMP / f"{uuid.uuid4().hex}.mp3"

    try:

        url = await get_audio(track)

        if not url:
            return False

        success = await download_audio(url, path)

        if not success:
            return False

        caption = (
            f"{random.choice(CAPTIONS)}\n\n"
            f"🎵 <b>{escape(track['title'])}</b>\n"
            f"🎤 {escape(track['artist'])}\n"
            f"📀 Internet Archive 🏛️\n"
            f"📜 Creative Commons\n"
            f"👤 {OWNER}"
        )

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="⭐ احفظ الأغنية",
                        callback_data=f"fav:{track['id']}"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="🔗 صفحة الأغنية",
                        url=track["page"]
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="💜 المطور",
                        url="https://t.me/" + OWNER.lstrip("@")
                    )
                ]
            ]
        )

        await message.answer_audio(
            FSInputFile(path),
            title=track["title"][:64],
            performer=track["artist"][:64],
            caption=caption,
            reply_markup=keyboard
        )

        return True

    except Exception:
        return False

    finally:

        path.unlink(missing_ok=True)
        busy.discard(user_id)

        try:
            await status.delete()
        except Exception:
            pass


# =========================
# البحث والإرسال التلقائي
# =========================

@dp.message(CommandStart())
async def start(message: Message):

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎲 أغنية عشوائية",
                    callback_data="random"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⭐ مفضلتي",
                    callback_data="favorites"
                )
            ],
            [
                InlineKeyboardButton(
                    text="👤 صاحب البوت",
                    url="https://t.me/" + OWNER.lstrip("@")
                )
            ]
        ]
    )

    await message.answer(
        "🎧 <b>أهلاً بيك في بوت الموسيقى</b> 💜\n\n"
        "🎤 ابعت اسم الأغنية أو المطرب.\n"
        "🔎 وأنا هدور وأبعتلك الأغنية المتاحة مباشرة!\n\n"
        "🎶 استمتع يا نجم ✨",
        reply_markup=keyboard
    )


@dp.message(F.text)
async def search(message: Message):

    query = message.text.strip()

    if query.startswith("/"):
        return

    if len(query) < 2 or len(query) > 100:
        await message.answer("⚠️ اكتب اسم أغنية أو مطرب بشكل صحيح.")
        return

    status = await message.answer(
        "🔎 بدورلك على الأغنية يا نجم... 🎧"
    )

    try:

        tracks = await search_music(query)

        if not tracks:

            await status.edit_text(
                "😕 ملقيتش أغنية مرخصة بالاسم ده.\n"
                "🎤 جرب اسم تاني."
            )
            return

        await status.edit_text(
            f"🎶 لقيت {len(tracks)} نتيجة!\n"
            "🎧 بجرب الأغاني المتاحة وببعتلك أول واحدة شغالة..."
        )

        for track in tracks:

            success = await send_track(message, track)

            if success:
                try:
                    await status.delete()
                except Exception:
                    pass
                return

        await status.edit_text(
            "😕 النتائج الموجودة مش متاحة للتحميل حاليًا.\n"
            "💜 جرب اسم أغنية تانية."
        )

    except Exception:

        await status.edit_text(
            "⚠️ حصل خطأ في البحث، حاول تاني."
        )


# =========================
# المفضلة
# =========================

@dp.callback_query(F.data.startswith("fav:"))
async def save_favorite(callback: CallbackQuery):

    ident = callback.data.split(":", 1)[1]
    user_id = callback.from_user.id

    favorites.setdefault(user_id, set())
    favorites[user_id].add(ident)

    await callback.answer(
        "⭐ اتحفظت في مفضلتك!",
        show_alert=True
    )


@dp.callback_query(F.data == "favorites")
async def show_favorites(callback: CallbackQuery):

    saved = favorites.get(callback.from_user.id, set())

    if not saved:
        await callback.answer(
            "⭐ مفضلتك لسه فاضية!",
            show_alert=True
        )
        return

    await callback.answer(
        f"⭐ عندك {len(saved)} أغنية محفوظة.",
        show_alert=True
    )


# =========================
# أغنية عشوائية
# =========================

@dp.callback_query(F.data == "random")
async def random_music(callback: CallbackQuery):

    await callback.answer("🎲 بدورلك على أغنية!")

    keywords = [
        "lofi",
        "jazz",
        "piano",
        "ambient",
        "classical",
        "acoustic",
        "relax"
    ]

    query = random.choice(keywords)

    tracks = await search_music(query)

    random.shuffle(tracks)

    for track in tracks:

        if await send_track(callback.message, track):
            return

    await callback.message.answer(
        "😕 مفيش أغنية متاحة دلوقتي، جرب تاني."
    )


# =========================
# التشغيل
# =========================

async def main():

    global session

    if TOKEN == "PUT_YOUR_BOT_TOKEN_HERE":
        raise ValueError("حط توكن البوت في BOT_TOKEN الأول")

    session = aiohttp.ClientSession(
        trust_env=True
    )

    bot = Bot(
        TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML
        )
    )

    print("🎧 Music Bot Started Successfully!")

    try:
        await dp.start_polling(bot)

    finally:
        await session.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
