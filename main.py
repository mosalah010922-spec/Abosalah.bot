import os, asyncio, tempfile, random, requests, yt_dlp
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (ApplicationBuilder, CallbackQueryHandler,
    CommandHandler, ContextTypes, MessageHandler, filters)

TOKEN = os.environ["BOT_TOKEN"]
NAME = "Abosalah"
CHAT_URL = "https://t.me/abosaalaah"

LINES = [
    "🌙 اسمع وانسى الدنيا مع {n}",
    "🎧 اختار وسيب الباقي على {n}",
    "🎶 من عند {n}، والموسيقى بتوصل",
    "✨ بوت {n} بيقولك: اسمع بقلبك",
    "🔥 اختار الأحلى، وبصمة {n} موجودة",
    "🎵 {n} جهزلك الأغنية، دوس بس",
    "💿 كل أغنية بتتحمل بحب من {n}",
    "🎤 الأغنية على بعد ضغطة، تحيات {n}",
    "🚀 أسرع تحميل بإشراف {n}",
    "💎 اختيارك حلو، و{n} موافق",
    "🎸 نغمة تحلي يومك من {n}",
    "🥁 جاهز؟ اختار، و{n} يشتغل",
    "📻 إذاعة {n} للأغاني على طول",
    "🎹 مزاجك عالي، وبوت {n} معاك",
    "☕ اطلب أغنيتك، و{n} عليه الباقي",
    "🌟 أغاني من القلب، من {n}",
    "🎼 اختار اللي يريّح دماغك، مع {n}",
    "🕺 افرح، وخلي {n} يظبط لك الموسيقى",
    "🔊 علّي الصوت، {n} وصّلها لك",
    "🌈 كل يوم أغنية جديدة مع {n}",
    "💫 {n} مش بيخلي مزاجك يقع",
    "🎶 اختار واستمتع، تقديم {n}",
    "🏆 أحلى اختيار من أحلى بوت، {n}",
    "💬 عايز تدردش؟ كلم {n}",
]

def deezer_search(q):
    r = requests.get("https://api.deezer.com/search", params={"q": q, "limit": 8}, timeout=15)
    return r.json().get("data", [])

def deezer_track(tid):
    return requests.get(f"https://api.deezer.com/track/{tid}", timeout=15).json()

def download(query, folder):
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": os.path.join(folder, "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch1:{query}", download=True)
        entry = info["entries"][0]
        return ydl.prepare_filename(entry)

async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("اكتب اسم الأغنية أو الفنان وأنا أدور لك.")

async def search(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    results = await asyncio.to_thread(deezer_search, update.message.text)
    if not results:
        await update.message.reply_text("ملقيتش حاجة، جرب اسم تاني.")
        return
    buttons = [[InlineKeyboardButton(
        f'{t["artist"]["name"]} - {t["title"]}'[:60],
        callback_data=f't:{t["id"]}')] for t in results]
    buttons.append([InlineKeyboardButton(
        random.choice(LINES).format(n=NAME), url=CHAT_URL)])
    await update.message.reply_text(
        "🎵", reply_markup=InlineKeyboardMarkup(buttons))

async def pick(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    tid = q.data.split(":")[1]
    track = await asyncio.to_thread(deezer_track, tid)
    title = track["title"]
    artist = track["artist"]["name"]
    msg = await q.message.reply_text("جاري التحميل...")
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = await asyncio.to_thread(download, f"{artist} {title}", folder)
            cover = requests.get(track["album"]["cover_medium"], timeout=15).content
            with open(path, "rb") as f:
                await q.message.reply_audio(
                    f, title=title, performer=artist,
                    duration=track.get("duration"), thumbnail=cover)
        await msg.delete()
    except Exception as e:
        await msg.edit_text(f"حصلت مشكلة: {e}")

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CallbackQueryHandler(pick, pattern="^t:"))
app.add_handler(MessageHandler(filters.TEXT & ~
