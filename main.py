import os, asyncio, tempfile, random, requests, yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler,
    CommandHandler, ContextTypes, MessageHandler, filters)

TOKEN = os.environ["BOT_TOKEN"]
NAME = "Abosalah"
CHAT_URL = "https://t.me/abosaalaah"
LINKS = {}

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
            info = info["entries"][0]
        return ydl.prepare_filename(info), info

def download_any(targets, folder):
    last = None
    for t in targets:
        try:
            return download_one(t, folder)
        except Exception as e:
            last = e
    raise last

def chat_button():
    label = random.choice(LINES).format(n=NAME)
    return [InlineKeyboardButton(label, url=CHAT_URL)]

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("اكتب اسم الأغنية أو الفنان وأنا أدور لك.")

async def search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    results = await asyncio.to_thread(deezer_search, text)
    buttons = []
    if results:
        for t in results:
            label = (t["artist"]["name"] + " - " + t["title"])[:60]
            buttons.append([InlineKeyboardButton(label, callback_data="t:" + str(t["id"]))])
    else:
        found = await asyncio.to_thread(flat_search, "scsearch", text)
        if not found:
            found = await asyncio.to_thread(flat_search, "ytsearch", text)
        if len(LINKS) > 500:
            LINKS.clear()
        for e in found:
            key = str(random.randint(10**7, 10**8))
            LINKS[key] = e["url"]
            label = (e.get("title") or "بدون اسم")[:60]
            buttons.append([InlineKeyboardButton(label, callback_data="u:" + key)])
    if not buttons:
        await update.message.reply_text("ملقيتش حاجة، جرب اسم تاني.")
        return
    buttons.append(chat_button())
    await update.message.reply_text("🎵", reply_markup=InlineKeyboardMarkup(buttons))

async def pick(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    kind, ident = q.data.split(":", 1)
    msg = await q.message.reply_text("جاري التحميل...")
    try:
        with tempfile.TemporaryDirectory() as folder:
            cover = None
            if kind == "t":
                track = await asyncio.to_thread(deezer_track, ident)
                title = track["title"]
                artist = track["artist"]["name"]
                duration = track.get("duration")
                name = artist + " " + title
                path, info = await asyncio.to_thread(
                    download_any, ["ytsearch1:" + name, "scsearch1:" + name], folder)
                cover = requests.get(track["album"]["cover_medium"], timeout=15).content
            else:
                url = LINKS.get(ident)
                if not url:
                    await msg.edit_text("القايمة قديمة، دور على الأغنية تاني.")
                    return
                path, info = await asyncio.to_thread(download_any, [url], folder)
                title = info.get("title", "أغنية")
                artist = info.get("uploader", "")
                duration = info.get("duration")
                thumb = info.get("thumbnail")
                if thumb:
                    try:
                        cover = requests.get(thumb, timeout=15).content
                    except Exception:
                        cover = None
            with open(path, "rb") as f:
                await q.message.reply_audio(
                    f, title=title, performer=artist,
                    duration=duration, thumbnail=cover)
        await msg.delete()
    except Exception as e:
        await msg.edit_text("حصلت مشكلة: " + str(e)[:200])

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CallbackQueryHandler(pick, pattern="^(t|u):"))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search))
app.run_polling()
