import asyncio
import os
import random
import re
import sqlite3
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

「==================================」
「الإعدادات」
「==================================」
TOKEN = os.getenv("BOT_TOKEN", "PUT_YOUR_BOT_TOKEN_HERE")
OWNER_USERNAME = "@abosaalaah"
JAMENDO_CLIENT_ID = os.getenv("JAMENDO_CLIENT_ID", "").strip()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
TMP_DIR = BASE_DIR / "tmp"
DATA_DIR.mkdir(exist_ok=True)
TMP_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "bot.db"

MAX_UPLOAD = 48 * 1024 * 1024   # حد تليجرام للرفع عبر البوت ~50 ميجا
SEARCH_TIMEOUT = 18
MAX_RESULTS = 24
PAGE_SIZE = 6
SEARCH_COOLDOWN = 2.0
CACHE_LIMIT = 1500
SEARCH_CACHE_LIMIT = 300

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

SOURCE_NAMES = {
    "archive": "Archive.org 🏛️",
    "fma": "Free Music Archive 🎼",
    "ccmixter": "ccMixter 🎚️",
    "jamendo": "Jamendo 🌍",
}

SOURCE_SHORT = {
    "archive": "🏛️",
    "fma": "🎼",
    "ccmixter": "🎚️",
    "jamendo": "🌍",
}

「==================================」
「كابشنات متغيّرة كتير  تعبّر عن الاستمتاع بالغنية」
「==================================」
CAPTIONS = [
    # --- الكابشنات المطلوبة ---
    "🎶 الموسيقى بتحلي اليوم 💜",
    "🎧 اسمع بقلبك واستمتع ✨",
    "💜 نورت عالم الموسيقى!",
    "🎵 يومك أحلى مع الموسيقى.",
    "✨️اخويا اوفا المدني عم مصر 🤝",
    "💯عم اعمام المطبعه هشام المدني🧨",
    "✨ اختياراتك دايمًا مميزة.",
    # --- إضافات جديدة ---
    "🎧 حط السماعة، اقفل عينيك… وسب نفسك للصوت ده 💜✨",
    "🎶 الأغنية دي بتعمل مزاج لوحدها… جرب واسمع 🎧💫",
    "🎵 اسمعها للنهاية… كل ثانية فيها تستاهل 🧡🔥",
    "✨ الصوت ده بياخدك لعالم تاني خالص 🌌🎧",
    "💜 حاسة إني طايرة مع اللحن ده… اسمع وهتحس 🕊️🎶",
    "🎧 الجودة دي واللحن ده… متعة حقيقية 😌🎵",
    "🎼 كل ما تشغلها تكتشف تفصيلة جديدة تحبها 🎶💎",
    "🔥 الأغنية دي لازم تبقى في قائمتك المفضلة 🎧⭐",
    "🎵 اسكت ثواني… واسمع أول نوتة 🎹💫",
    "💫 إحساس اللحن ده مش بيتوصف… اسمع بس 🎧🤍",
    "🎧 لو بتحب الموسيقى، دي هتكون من أحلى اللي سمعته 💜🎶",
    "🎶 اليوم ده اتحلّا من أول ما الأغنية دي اشتغلت 🌤️🎵",
    "🎧 اسمعها وحس بالفرق… الصوت ده فيه روح ✨🎼",
    "💜 مزاج رايق + لحن حلو = لحظة مثالية 🎧🍃",
    "🎵 كل ما تسمعها تحسها أحلى من اللي قبلها 🎶💜",
    "🔥 شغّلها بصوت عالي شوية… وهتفتهمني 😌🎧",
    "✨ من أول ثانية عرفت إنها هتعجبك 🎶👍",
    "🎧 موسيقى بتلمس القلب من غير كلام 💜🎼",
    "🎵 حلاوة اللحن دي مش هتلاقيها كتير 🍯🎧",
    "💫 قوللي بصراحة… مش دي تحفة؟ 🤩🎶",
    "🎶 الصوت ده بيغسل الدماغ من أي زهق 🧠✨",
    "🎧 اسمعها في العربية أو على السرير… هتظبط المزاج 🛏️💜",
    "🎼 لحظة صفا حقيقية مع اللحن ده 🕊️🎵",
    "🎵 دي مش مجرد أغنية… دي حالة مزاجية كاملة 🎧💫",
    "🔥 اختيار زي الفل 🔥🎶 استمتع 😉",
    "🎧 حطها في الخلفية وكمّل يومك… هتغيّر المود 🤍🎵",
    "🎶 جرب تستنى النتيجة وهي بتشتغل… سحر خالص 🎧✨",
    "🎵 اسمعها وابعتلي رأيك 😌🎧",
    "💜 الرزق الحلو واللحن الحلو 🎶😌",
    "🎧 الصوت ده فيه حاجة خاصة… مش هتفهمها غير لما تسمع 🎶💫",
    "🎼 لو يومك تعبان… الأغنية دي الدوا 🍀🎵",
    "✨ نغمة تفتح النفس من أول ثانية 🎧💜",
    "🎵 خلي المزيكا تحكي مكانك 🎧💫",
    "🔥 اقفل على كل حاجة وشغّل دي 🎶😌",
    "🎧 متعة نقية… من غير أي إعلان 😉🎵",
    "💜 تعال نسمعها مع بعض 🎶👥",
    "🎶 أحلى حاجة في اليوم: لحن جديد يعجبك ✨🎧",
    "🎵 الصوت ده بيخلي الوقت يجري بسرعة ⏳🎶",
    "😌 نفس عميق… واسمع 🎧💜",
    "🎼 نغمة بتفضل معاك حتى بعد ما تخلص 🎧💫",
    "✨ متتحضرش للأغنية… دلوقتي وقتها 🎶🔥",
    "🎧 كأنك في حلم… بس ده حقيقي 🎵💜",
    "🔥 حاسة إن اللحن ده هيبقى إدمانك الجديد 😅🎧",
    "🎶 اسمعها في الطريق… الطريق هيبقى أقصر 🚗🎵",
    "💜 نور عينيك، واسمع بقلبك 🎧✨",
    "🎵 من أحلى الأغاني اللي هتمر عليك النهاردة 💫🎶",
    "🎧 استمتع… مفيش أحلى من كدة 🎼💜",
    "🎶 لحن بيحضن القلب 🎧🤍",
]

「إيموجي تنويع لكل نتيجة」
SPARK = ["🎵", "🎶", "🎧", "🎼", "💜", "✨", "🔥", "💫", "🌟", "🎹", "🥁", "🎷", "🎸", "🪘"]

RANDOM_KEYWORDS = [
    "lofi", "chill", "jazz", "piano", "guitar", "ambient", "electronic",
    "hip hop", "rock", "soul", "blues", "classical", "funk", "reggae",
    "synth", "vocal", "relax", "night", "summer", "dream", "sunset",
    "rain", "love", "dance", "cinematic", "piano solo", "acoustic",
]

「==================================」
「الحالة العامة」
「==================================」
SESSION: Optional[aiohttp.ClientSession] = None
CACHE: "OrderedDict[str, Track]" = OrderedDict()          # sid -> Track
SEARCHES: "OrderedDict[str, dict]" = OrderedDict()        # sid -> {q, sids, ts}
LAST_SEARCH: dict = {}
BUSY: set = set()

「==================================」
「قاعدة البيانات (مفضلة + سجل بحث)」
「==================================」
def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def db_init():
    with _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS favs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                uid TEXT NOT NULL,
                source TEXT, title TEXT, artist TEXT,
                page_url TEXT, license TEXT, url TEXT,
                added INTEGER,
                UNIQUE(user_id, uid)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hist (
                user_id INTEGER NOT NULL,
                q TEXT NOT NULL,
                ts INTEGER NOT NULL,
                PRIMARY KEY(user_id, q)
            )
            """
        )

def add_fav(user_id: int, t: "Track") -> bool:
    with _db() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO favs
               (user_id, uid, source, title, artist, page_url, license, url, added)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (user_id, t.uid, t.source, t.title, t.artist, t.page_url,
             t.license, t.url, int(time.time())),
        )
        return cur.rowcount > 0

def list_favs(user_id: int, limit: int = 30) -> List[dict]:
    with _db() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM favs WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]

def get_fav(user_id: int, fid: int) -> Optional[dict]:
    with _db() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM favs WHERE user_id=? AND id=?", (user_id, fid)
        ).fetchone()
    return dict(row) if row else None

def del_fav(user_id: int, fid: int) -> bool:
    with _db() as conn:
        cur = conn.execute(
            "DELETE FROM favs WHERE user_id=? AND id=?", (user_id, fid)
        )
        return cur.rowcount > 0

def add_hist(user_id: int, q: str):
    with _db() as conn:
        conn.execute(
            "INSERT INTO hist(user_id, q, ts) VALUES(?,?,?) "
            "ON CONFLICT(user_id, q) DO UPDATE SET ts=excluded.ts",
            (user_id, q, int(time.time())),
        )
        conn.execute(
            "DELETE FROM hist WHERE user_id=? AND q NOT IN "
            "(SELECT q FROM hist WHERE user_id=? ORDER BY ts DESC LIMIT 12)",
            (user_id, user_id),
        )

def list_hist(user_id: int, limit: int = 6) -> List[str]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT q FROM hist WHERE user_id=? ORDER BY ts DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [r[0] for r in rows]

「==================================」
「نماذج البيانات + الكاش」
「==================================」
@dataclass
class Track:
    source: str
    uid: str
    title: str
    artist: str
    page_url: str = ""
    license: str = ""
    duration: str = ""
    url: str = ""
    size: int = 0

    @property
    def key(self) -> str:
        return f"{self.source}:{self.uid}"

def cache_track(t: Track) -> str:
    sid = uuid.uuid4().hex[:10]
    CACHE[sid] = t
    while len(CACHE) > CACHE_LIMIT:
        CACHE.popitem(last=False)
    return sid

def cache_search(q: str, tracks: List[Track]) -> str:
    sid = uuid.uuid4().hex[:10]
    sids = [cache_track(t) for t in tracks]
    SEARCHES[sid] = {"q": q, "sids": sids, "ts": time.time()}
    while len(SEARCHES) > SEARCH_CACHE_LIMIT:
        SEARCHES.popitem(last=False)
    return sid

「==================================」
「طبقة الشبكة」
「==================================」
async def _get_json(url: str, params=None, timeout: float = SEARCH_TIMEOUT):
    if SESSION is None:
        return None
    try:
        async with SESSION.get(
            url,
            params=params,
            timeout=aiohttp.ClientTimeout(total=timeout),
            headers=UA,
        ) as r:
            if r.status != 200:
                return None
            return await r.json(content_type=None)
    except Exception:
        return None

def _solr_phrase(q: str) -> str:
    q = re.sub(r'[\\:"()\[\]{}^~?!*|&<>]', " ", q)
    q = " ".join(q.split())
    return '"' + q + '"'

def _num(v) -> int:
    try:
        return int(v)
    except Exception:
        return 0

def _clean(text, limit: int = 120) -> str:
    s = " ".join(str(text or "").split())
    return s[:limit]

「---------------- Internet Archive ----------------」
async def search_archive(q: str, limit: int = 10) -> List[Track]:
    phrase = _solr_phrase(q)
    query = (
        f"mediatype:audio AND format:(MP3) AND licenseurl:*creativecommons* "
        f"AND (title:{phrase} OR creator:{phrase})"
    )
    params = [
        ("q", query),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("fl[]", "licenseurl"),
        ("rows", limit),
        ("page", "1"),
        ("output", "json"),
    ]
    data = await _get_json("https://archive.org/advancedsearch.php", params)
    if not data:
        return []
    docs = (data.get("response") or {}).get("docs") or []
    out = []
    for d in docs:
        ident = d.get("identifier")
        if not ident:
            continue
        creator = d.get("creator")
        if isinstance(creator, list):
            creator = creator[0] if creator else ""
        out.append(
            Track(
                source="archive",
                uid=str(ident),
                title=_clean(d.get("title") or ident),
                artist=_clean(creator or "Unknown"),
                page_url=f"https://archive.org/details/{ident}",
                license=_clean(d.get("licenseurl") or "", 80),
            )
        )
    return out

「---------------- Free Music Archive ----------------」
async def search_fma(q: str, limit: int = 10) -> List[Track]:
    phrase = _solr_phrase(q)
    query = (
        f"collection:freemusicarchive AND mediatype:audio "
        f"AND (title:{phrase} OR creator:{phrase})"
    )
    params = [
        ("q", query),
        ("fl[]", "identifier"),
        ("fl[]", "title"),
        ("fl[]", "creator"),
        ("rows", limit),
        ("page", "1"),
        ("output", "json"),
    ]
    data = await _get_json("https://archive.org/advancedsearch.php", params)
    if not data:
        return []
    docs = (data.get("response") or {}).get("docs") or []
    out = []
    for d in docs:
        ident = d.get("identifier")
        if not ident:
            continue
        creator = d.get("creator")
        if isinstance(creator, list):
            creator = creator[0] if creator else ""
        out.append(
            Track(
                source="fma",
                uid=str(ident),
                title=_clean(d.get("title") or ident),
                artist=_clean(creator or "Unknown"),
                page_url=f"https://archive.org/details/{ident}",
                license="Creative Commons",
            )
        )
    return out

「---------------- ccMixter ----------------」
async def search_ccmixter(q: str, limit: int = 10) -> List[Track]:
    data = await _get_json(
        "http://ccmixter.org/api/query",
        {"f": "json", "search": q, "limit": limit, "sort": "rank"},
    )
    if not data or not isinstance(data, list):
        return []
    out = []
    for item in data:
        files = item.get("files") or []
        mp3 = None
        for f in files:
            if str(f.get("file_nicname", "")).lower() == "mp3" and f.get("download_url"):
                mp3 = f
                break
        if not mp3:
            continue
        info = mp3.get("file_format_info") or {}
        out.append(
            Track(
                source="ccmixter",
                uid=str(item.get("upload_id")),
                title=_clean(item.get("upload_name") or "Unknown"),
                artist=_clean(item.get("user_real_name") or item.get("user_name") or "Unknown"),
                page_url=item.get("file_page_url") or "",
                license=_clean(item.get("license_name") or "", 60),
                duration=info.get("ps") or "",
                url=mp3.get("download_url") or "",
                size=_num(mp3.get("file_rawsize")),
            )
        )
    return out

「---------------- Jamendo (اختياري) ----------------」
async def search_jamendo(q: str, limit: int = 10) -> List[Track]:
    if not JAMENDO_CLIENT_ID:
        return []
    data = await _get_json(
        "https://api.jamendo.com/v3.0/tracks/",
        {
            "client_id": JAMENDO_CLIENT_ID,
            "format": "json",
            "limit": limit,
            "search": q,
            "include": "licenses",
            "audioformat": "mp32",
        },
    )
    if not data:
        return []
    out = []
    for t in data.get("results") or []:
        secs = _num(t.get("duration"))
        dur = f"{secs // 60}:{secs % 60:02d}" if secs else ""
        out.append(
            Track(
                source="jamendo",
                uid=str(t.get("id")),
                title=_clean(t.get("name") or "Unknown"),
                artist=_clean(t.get("artist_name") or "Unknown"),
                page_url=t.get("shareurl") or "",
                license="Creative Commons",
                duration=dur,
                url=t.get("audio") or "",
            )
        )
    return out

「==================================」
「تجميع البحث」
「==================================」
async def perform_search(q: str) -> List[Track]:
    results = await asyncio.gather(
        search_archive(q, 10),
        search_fma(q, 10),
        search_ccmixter(q, 10),
        search_jamendo(q, 10),
        return_exceptions=True,
    )
    lists = [r if isinstance(r, list) else [] for r in results]

    merged: List[Track] = []
    seen = set()
    idx = 0
    max_len = max((len(l) for l in lists), default=0)
    while len(merged) < MAX_RESULTS and idx < max_len:
        for lst in lists:
            if idx < len(lst):
                t = lst[idx]
                key = (t.title.strip().lower(), t.artist.strip().lower())
                if key not in seen:
                    seen.add(key)
                    merged.append(t)
                    if len(merged) >= MAX_RESULTS:
                        break
        idx += 1
    return merged

「==================================」
「تحميل الملف」
「==================================」
async def resolve_track(t: Track) -> bool:
    """يجيب لينك الـ mp3 الحقيقي لو لسه مش موجود."""
    if t.url:
        return True
    if SESSION is None:
        return False
    if t.source in ("archive", "fma"):
        meta = await _get_json(f"https://archive.org/metadata/{t.uid}", timeout=25)
        if not meta:
            return False
        files = [f for f in (meta.get("files") or [])
                 if str(f.get("name", "")).lower().endswith(".mp3")]
        if not files:
            return False
        good = []
        for f in files:
            size = _num(f.get("size"))
            if size <= 0 or size <= MAX_UPLOAD:
                good.append((size or 1, f))
        good.sort(key=lambda x: -x[0])
        if not good:
            good = [(_num(f.get("size")), f) for f in files]
        size, best = good[0]
        name = best.get("name")
        t.url = f"https://archive.org/download/{t.uid}/" + quote(name, safe="/")
        t.size = _num(best.get("size"))
        if not t.duration:
            t.duration = str(best.get("length") or "")
        md = meta.get("metadata") or {}
        if not t.license:
            t.license = _clean(md.get("licenseurl") or "", 80)
        return True
    return False

async def download_track(t: Track, dest: Path) -> bool:
    if SESSION is None:
        return False
    if not await resolve_track(t):
        return False
    if t.size and t.size > MAX_UPLOAD:
        return False
    headers = dict(UA)
    if t.source == "ccmixter":
        headers["Referer"] = "https://ccmixter.org/"
    try:
        async with SESSION.get(
            t.url, timeout=aiohttp.ClientTimeout(total=300), headers=headers
        ) as r:
            if r.status != 200:
                return False
            cl = _num(r.headers.get("Content-Length"))
            if cl > MAX_UPLOAD:
                return False
            written = 0
            with open(dest, "wb") as fh:
                async for chunk in r.content.iter_chunked(65536):
                    written += len(chunk)
                    if written > MAX_UPLOAD:
                        return False
                    fh.write(chunk)
        return dest.exists() and dest.stat().st_size > 2048
    except Exception:
        return False

「==================================」
「واجهة الرسائل」
「==================================」
def duration_seconds(d: str) -> int:
    try:
        parts = [int(x) for x in str(d).split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except Exception:
        pass
    return 0

def build_caption(t: Track) -> str:
    src = SOURCE_NAMES.get(t.source, t.source)
    line = random.choice(CAPTIONS)
    lic = f"\n📜 الترخيص: {escape(t.license)}" if t.license else ""
    dur = f" · ⏱ {escape(t.duration)}" if t.duration else ""
    return (
        f"{line}\n\n"
        f"🎵 <b>{escape(t.title)}</b>\n"
        f"🎤 {escape(t.artist)}\n"
        f"📀 {src}{dur}{lic}\n"
        f"👤 {OWNER_USERNAME}"
    )

def safe_filename(name: str) -> str:
    name = re.sub(r"[^\w\u0600-\u06FF\-\. ]+", "", name).strip() or "track"
    return name[:60] + ".mp3"

def render_page(search_sid: str, page: int):
    data = SEARCHES.get(search_sid)
    if not data:
        return "⌛ انتهت صلاحية النتائج، ابعت اسم الأغنية تاني 🙏", None

    q = data["q"]
    sids = data["sids"]
    total = len(sids)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))

    chunk = sids[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    lines = [
        f"🎶 <b>لقيتلك {total} أغنية</b> عن: <b>{escape(q)}</b>",
        "👇 اختار اللي تعجبك وأنا أبعتهالك mp3 🎧",
        "",
    ]

    kb_rows = []
    for i, sid in enumerate(chunk):
        t = CACHE.get(sid)
        if not t:
            continue
        num = page * PAGE_SIZE + i + 1
        emoji = SPARK[num % len(SPARK)]
        dur = f" · ⏱ {t.duration}" if t.duration else ""
        lines.append(
            f"<b>{num}.</b> {emoji} <b>{escape(t.title)}</b>\n"
            f"     🎤 {escape(t.artist)} · {SOURCE_SHORT.get(t.source, '🎵')}{dur}"
        )
        label = f"{emoji} {t.title[:26]}  {t.artist[:14]}"
        kb_rows.append([InlineKeyboardButton(text=label[:60], callback_data=f"d:{sid}")])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="◀️ السابق", callback_data=f"pg:{search_sid}:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"📄 {page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(text="التالي ▶️", callback_data=f"pg:{search_sid}:{page + 1}"))
    kb_rows.append(nav)

    kb_rows.append([
        InlineKeyboardButton(text="🎲 فاجئني بأغنية", callback_data="rnd"),
        InlineKeyboardButton(text="⭐ مفضلتي", callback_data="fav"),
    ])
    kb_rows.append([
        InlineKeyboardButton(text="🔁 بحث جديد", callback_data="newq"),
        InlineKeyboardButton(text="🕘 آخر بحث", callback_data="hist"),
    ])

    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb_rows)

def start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎲 فاجئني بأغنية", callback_data="rnd"),
                InlineKeyboardButton(text="⭐ مفضلتي", callback_data="fav"),
            ],
            [
                InlineKeyboardButton(text="🕘 آخر بحث", callback_data="hist"),
                InlineKeyboardButton(text="❓ مساعدة", callback_data="help"),
            ],
            [
                InlineKeyboardButton(
                    text="👤 المطوّر", url=f"https://t.me/{OWNER_USERNAME.lstrip('@')}"
                )
            ],
        ]
    )

「==================================」
「إرسال الأغنية」
「==================================」
async def deliver_track(chat, t: Track, user_id: int):
    """يحمّل الأغنية ويبعتها mp3."""
    if user_id in BUSY:
        await chat.send_message("⏳ استنى شوية، لسه بحمّل الأغنية اللي قبلها 😅")
        return
    BUSY.add(user_id)

    status = await chat.send_message(
        f"⏳ <b>بجهّزلك</b> {escape(t.title)} … 🎧\n"
        f"<i>لحظات وهتلاقيها mp3 معاك</i> 💜"
    )

    dest = TMP_DIR / f"{uuid.uuid4().hex}.mp3"
    try:
        ok = await download_track(t, dest)
        if not ok:
            await status.edit_text(
                "😕 مش قادر أحمّل الأغنية دي من المصدر، جرّب أغنية تانية 🙏"
            )
            return

        rows = [
            [
                InlineKeyboardButton(text="⭐ احفظها", callback_data=f"f:{cache_track(t)}"),
                InlineKeyboardButton(text="🎲 واحدة تانية", callback_data="rnd"),
            ]
        ]
        if t.page_url:
            rows.append([InlineKeyboardButton(text="🔗 صفحة الأغنية", url=t.page_url)])
        kb = InlineKeyboardMarkup(inline_keyboard=rows)

        await chat.send_audio(
            FSInputFile(dest, filename=safe_filename(t.title)),
            title=t.title[:64],
            performer=t.artist[:64],
            duration=duration_seconds(t.duration),
            caption=build_caption(t),
            reply_markup=kb,
        )
        try:
            await status.delete()
        except Exception:
            pass
    except Exception:
        try:
            await status.edit_text("😕 حصلت مشكلة وأنا ببعت الأغنية، جرّب تاني 🙏")
        except Exception:
            pass
    finally:
        dest.unlink(missing_ok=True)
        BUSY.discard(user_id)

「==================================」
「البوت」
「==================================」
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🎧 <b>أهلاً بيك في بوت الموسيقى</b> 🎶\n\n"
        "💜 ابعت اسم الأغنية أو المطرب 🎤\n"
        "🔎 أو ابعت جزء من كلمات الأغنية 🎼\n\n"
        "🎵 البوت بيدور في مصادر مرخّصة ومفتوحة الحقوق "
        "(Creative Commons) وبيبعتلك الأغنية <b>mp3</b> 🎧🔥\n\n"
        f"✨ تطوير: {OWNER_USERNAME}",
        reply_markup=start_keyboard(),
    )

@dp.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer(
        "📖 <b>طريقة الاستخدام</b>\n\n"
        "🎤 ابعت اسم أغنية أو مطرب → هجيبلك نتائج من مصادر مرخّصة\n"
        "🎧 دوس على الأغنية → هتوصلك <b>mp3</b> على طول\n\n"
        "🎲 <b>فاجئني</b>  أغنية عشوائية من غير ما تكتب حاجة\n"
        "⭐ <b>مفضلتي</b>  الأغاني اللي حفظتها\n"
        "🕘 <b>آخر بحث</b>  ترجع لآخر اللي دورت عليه\n\n"
        "🔗 <b>الأوامر</b>\n"
        "/start  البداية\n"
        "/random  أغنية عشوائية\n"
        "/fav  المفضلة\n"
        "/history  آخر بحث\n"
        "/help  المساعدة",
        reply_markup=start_keyboard(),
    )

@dp.message(Command("about"))
async def about_cmd(message: Message):
    await message.answer(
        "🎧 <b>بوت الموسيقى</b>\n\n"
        "🎼 بيدور في مصادر موسيقى مفتوحة ومرخّصة:\n"
        "🏛️ Internet Archive\n"
        "🎼 Free Music Archive\n"
        "🎚️ ccMixter\n"
        "🌍 Jamendo\n\n"
        f"👤 تطوير: {OWNER_USERNAME}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(
                    text="👤 تواصل مع المطوّر",
                    url=f"https://t.me/{OWNER_USERNAME.lstrip('@')}",
                )
            ]]
        ),
    )

@dp.message(Command("random"))
async def random_cmd(message: Message):
    await random_track(message, message.from_user.id)

@dp.message(Command("fav"))
async def fav_cmd(message: Message):
    await show_favs(message, message.from_user.id)

@dp.message(Command("history"))
async def history_cmd(message: Message):
    await show_history(message, message.from_user.id)

@dp.message(F.text)
async def search(message: Message):
    q = (message.text or "").strip()
    if q.startswith("/"):
        return
    if len(q) < 2:
        await message.answer("🔎 اكتب اسم أغنية أو مطرب (حرفين على الأقل) 🎤")
        return
    if len(q) > 150:
        await message.answer("⚠️ البحث طويل جدًا، اختصره شوية 🙏")
        return

    uid = message.from_user.id
    now = time.time()
    if now - LAST_SEARCH.get(uid, 0) < SEARCH_COOLDOWN:
        await message.answer("⏳ استنى ثانية واحدة بس وجرّب تاني 😅")
        return
    LAST_SEARCH[uid] = now

    tmp = await message.answer("🔎 <b>بيدور في المصادر…</b> 🎧\n<i>لحظات</i> ⏳")
    tracks = await perform_search(q)
    try:
        await tmp.delete()
    except Exception:
        pass

    if not tracks:
        await message.answer(
            "😕 ملقيتش نتايج عن: <b>" + escape(q) + "</b>\n"
            "🎼 جرّب كلمة تانية أو اسم مطرب مشهور 🎤"
        )
        return

    add_hist(uid, q)
    sid = cache_search(q, tracks)
    text, kb = render_page(sid, 0)
    await message.answer(text, reply_markup=kb)

「---------------- استعلامات (Callbacks) ----------------」
@dp.callback_query(F.data == "noop")
async def noop_cb(cb: CallbackQuery):
    await cb.answer()

@dp.callback_query(F.data.startswith("pg:"))
async def page_cb(cb: CallbackQuery):
    try:
        _, sid, page = cb.data.split(":")
        text, kb = render_page(sid, int(page))
    except Exception:
        await cb.answer("⌛ النتائج انتهت، اعمل بحث جديد 🙏", show_alert=True)
        return
    try:
        await cb.message.edit_text(text, reply_markup=kb)
    except Exception:
        pass
    await cb.answer()

@dp.callback_query(F.data.startswith("d:"))
async def download_cb(cb: CallbackQuery):
    sid = cb.data.split(":", 1)[1]
    t = CACHE.get(sid)
    if not t:
        await cb.answer("⌛ النتيجة دي انتهت صلاحيتها، اعمل بحث جديد 🙏", show_alert=True)
        return
    await cb.answer("🎧 جاري التحميل…")
    await deliver_track(cb.message.chat, t, cb.from_user.id)

@dp.callback_query(F.data.startswith("f:"))
async def fav_cb(cb: CallbackQuery):
    sid = cb.data.split(":", 1)[1]
    t = CACHE.get(sid)
    if not t:
        await cb.answer("⌛ انتهت صلاحية النتيجة 🙏", show_alert=True)
        return
    added = await asyncio.to_thread(add_fav, cb.from_user.id, t)
    await cb.answer("⭐ اتحفظت في مفضلتك!" if added else "⭐ موجودة في مفضلتك بالفعل 😉")

@dp.callback_query(F.data == "fav")
async def fav_list_cb(cb: CallbackQuery):
    await cb.answer()
    await show_favs(cb.message, cb.from_user.id)

@dp.callback_query(F.data.startswith("fd:"))
async def fav_dl_cb(cb: CallbackQuery):
    fid = int(cb.data.split(":", 1)[1])
    row = await asyncio.to_thread(get_fav, cb.from_user.id, fid)
    if not row:
        await cb.answer("😕 الأغنية دي مش موجودة 🙏", show_alert=True)
        return
    t = Track(
        source=row.get("source") or "archive",
        uid=row.get("uid") or "",
        title=row.get("title") or "Unknown",
        artist=row.get("artist") or "Unknown",
        page_url=row.get("page_url") or "",
        license=row.get("license") or "",
        url=row.get("url") or "",
    )
    await cb.answer("🎧 جاري التحميل…")
    await deliver_track(cb.message.chat, t, cb.from_user.id)

@dp.callback_query(F.data.startswith("fx:"))
async def fav_del_cb(cb: CallbackQuery):
    fid = int(cb.data.split(":", 1)[1])
    ok = await asyncio.to_thread(del_fav, cb.from_user.id, fid)
    await cb.answer("🗑️ اتحذفت من المفضلة" if ok else "😕 مش موجودة")
    await show_favs(cb.message, cb.from_user.id, edit=True)

@dp.callback_query(F.data == "rnd")
async def rnd_cb(cb: CallbackQuery):
    await cb.answer("🎲 جاري اختيار أغنية ليك…")
    await random_track(cb.message, cb.from_user.id)

@dp.callback_query(F.data == "newq")
async def newq_cb(cb: CallbackQuery):
    await cb.answer("🎤 ابعت اسم الأغنية أو المطرب في رسالة 📝")

@dp.callback_query(F.data == "hist")
async def hist_cb(cb: CallbackQuery):
    await cb.answer()
    await show_history(cb.message, cb.from_user.id)

@dp.callback_query(F.data.startswith("hq:"))
async def hist_q_cb(cb: CallbackQuery):
    idx = int(cb.data.split(":", 1)[1])
    hist = await asyncio.to_thread(list_hist, cb.from_user.id, 10)
    if idx >= len(hist):
        await cb.answer("⌛ مش متاح 🙏", show_alert=True)
        return
    q = hist[idx]
    await cb.answer(f"🔎 {q}")
    tracks = await perform_search(q)
    if not tracks:
        await cb.message.answer("😕 ملقيتش نتايج عن: <b>" + escape(q) + "</b>")
        return
    sid = cache_search(q, tracks)
    text, kb = render_page(sid, 0)
    await cb.message.answer(text, reply_markup=kb)

@dp.callback_query(F.data == "help")
async def help_cb(cb: CallbackQuery):
    await cb.answer()
    await help_cmd(cb.message)

「---------------- مساعدات ----------------」
async def random_track(message: Message, user_id: int):
    q = random.choice(RANDOM_KEYWORDS)
    tracks = await perform_search(q)
    if not tracks:
        await message.answer("🎲 ملقيتش حاجة عشوائية دلوقتي، جرّب تاني بعد شوية 🙏")
        return
    t = random.choice(tracks[:12])
    await deliver_track(message.chat, t, user_id)

async def show_favs(message: Message, user_id: int, edit: bool = False):
    rows = await asyncio.to_thread(list_favs, user_id, 30)
    if not rows:
        text = "⭐ <b>مفضلتك فاضية</b>\n\n🎧 ابعت اسم أي أغنية، وبعد ما توصلك دوس <b>⭐ احفظها</b> 🎶"
        kb = None
    else:
        lines = [f"⭐ <b>مفضلتك ({len(rows)})</b> 🎶", ""]
        kb_rows = []
        for i, r in enumerate(rows[:10], 1):
            lines.append(f"<b>{i}.</b> 🎵 <b>{escape(r['title'][:60])}</b>  🎤 {escape(r['artist'][:30])}")
            kb_rows.append([InlineKeyboardButton(
                text=f"🎧 {r['title'][:26]}  {r['artist'][:14]}"[:60],
                callback_data=f"fd:{r['id']}",
            )])
        kb_rows.append([InlineKeyboardButton(text="🗑️ احذف آخر أغنية", callback_data=f"fx:{rows[0]['id']}")])
        text = "\n".join(lines)
        kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    if edit:
        try:
            await message.edit_text(text, reply_markup=kb)
            return
        except Exception:
            pass
    await message.answer(text, reply_markup=kb)

async def show_history(message: Message, user_id: int):
    hist = await asyncio.to_thread(list_hist, user_id, 10)
    if not hist:
        await message.answer("🕘 <b>مفيش بحث قديم</b>\n\n🎤 ابعت اسم أغنية وابدأ 🎶")
        return
    lines = ["🕘 <b>آخر عمليات البحث</b> 🎼", ""]
    kb_rows = []
    for i, q in enumerate(hist):
        lines.append(f"<b>{i + 1}.</b> 🔎 {escape(q)}")
        kb_rows.append([InlineKeyboardButton(text=f"🔎 {q}"[:60], callback_data=f"hq:{i}")])
    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows),
    )

「==================================」
「التشغيل」
「==================================」
async def main():
    global SESSION
    db_init()
    SESSION = aiohttp.ClientSession(trust_env=True)

    bot = Bot(
        TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    print("🎵 Music Bot Started!")
    try:
        await dp.start_polling(bot)
    finally:
        await SESSION.close()
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())

ده الكود كامل. حاجتين بس وقت التشغيل:
① pip install aiogram aiohttp (أو pip install -r requirements.txt)
② حط التوكن: export BOT_TOKEN="توكنك" وبعدين python bot.py

متنساش تحدث بيانات البوت عند @BotFather لو حابب. وإذا الكود اتقطع عندك في النسخ قولي "الجزء اللي فات" وأبعتهولك على أجزاء 💜🎧
