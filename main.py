import os, asyncio, tempfile, random, requests, yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler,
    CommandHandler, ContextTypes, MessageHandler, filters)

TOKEN = os.environ["BOT_TOKEN"]
NAME = "Abosalah"
CHAT_URL = "https://t.me/abosaalaah"
LINKS = {}
EMOJIS = ["🎧 ", "🎶 ", "🔥 ", "💎 ", "🌙 ", "✨ ", "🎵 ", "🚀 "]

LINES = [
    "اسمع وانسى الدنيا مع {n}",
    "اختار وسيب الباقي على {n}",
    "من عند {n}، والموسيقى بتوصل",
    "بوت {n} بيقولك: اسمع بقلبك",
    "اختار الأحلى، وبصمة {n} موجودة",
    "{n} جهزلك الأغنية، دوس بس",
    "كل أغنية بتتحمل بحب من {n}",
    "أسرع تحميل بإشراف {n}",
    "اختيارك حلو، و{n} موافق",
    "نغمة تحلي يومك من {n}",
    "جاهز؟ اختار، و{n} يشتغل",
    "مزاجك عالي، وبوت {n} معاك",
    "أغاني من القلب، من {n}",
    "علّي الصوت، {n} وصّلها لك",
    "كل يوم أغنية جديدة مع {n}",
    "اختار واستمتع، تقديم {n}",
    "عايز تدردش؟ كلم {n}",
]

def deezer_search(q):
    r = requests.get("https://api.deezer.com/search", params={"q": q, "limit": 8}, timeout=15)
    return r.json().get("data", [])

def deezer_track(tid):
    return requests.get("https://api.deezer.com/track/" + str(tid), timeout=15).json()

def flat_search(prefix, q):
    opts = {"quiet": True, "extract_flat": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(prefix + "8:" + q, download=False)
        return [e for e in info.get("entries", []) if e and e.get("url")]
    except Exception:
        return []

def download_one(target, folder):
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": os.path.join(folder, "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(target, download=True)
        if "entries" in info:
            info = info["entries"][0
