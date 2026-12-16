"""Bot liniyasi: markaziy botga ulangan qo'shimcha botlar (admin panel «🤖 Botlar»).

Har bir qo'shimcha bot:
  * o'z Telegram kaliti bilan, markaziy bot bilan BITTA jarayon va bitta dispatcher'da ishlaydi —
    xizmatlar (taqdimot, referat, kurs ishi ...) bitta tizimda yaratiladi;
  * o'z bazasiga ega (`data/bots/<bot_id>.db`): mijozlar, balans, to'lovlar, buyurtmalar, reklama,
    promokod, kanallar va statistika har botda ALOHIDA, bir-biriga aralashmaydi;
  * markaziy sozlamalarni (AI modeli, funksiyalar, namunalar, do'kon, sayt, Click/Payme/Uzum hisoblari)
    markaziy bazadan o'qiydi — ular `SHARED` ro'yxatida.

Qanday ishlaydi:
  * Yangilanish qo'shimcha botdan kelsa, `context_middleware` kontekstga shu botni qo'yadi (`CURRENT`).
    Handler ichida boshlangan fon vazifalari ham shu kontekstda qoladi (asyncio kontekstni ko'chiradi).
  * `aiosqlite.connect(<markaziy baza>)` kontekstda qo'shimcha bot bo'lsa, botning o'z faylini ochadi va
    markaziy bazani `shared` nomi bilan ulaydi (ATTACH). SQLite jadval nomini avval botning bazasidan,
    topilmasa markaziydan qidiradi: `SHARED` jadvallar faqat markaziyda, qolganlari botning o'zida.
    `CREATE TABLE IF NOT EXISTS <shared>` botning bazasida soyali nusxa yaratmasligi uchun authorizer uni
    jimgina o'tkazib yuboradi.
  * `config.ADMIN_IDS` kontekstga qaraydi: `in` — panelga kira oladiganlar (markaziy adminlar + botning
    yangi adminlari), `for` — to'lov cheklari boradiganlar (botning admin rejimi bo'yicha).
  * API kalitlari: bot «yangi API» bilan yaratilgan bo'lsa `key()` uning kalitini beradi, aks holda "" —
    xizmatlar markaziy kalitni ishlatadi.
"""
import asyncio
import contextvars
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

import aiosqlite

log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────── kontekst

CURRENT: contextvars.ContextVar = contextvars.ContextVar("sub_bot", default=None)

FULL, LIMITED = "full", "limited"                       # imkoniyatlar
ADMIN_MAIN, ADMIN_NEW, ADMIN_BOTH = "main", "new", "both"  # chek kimga boradi
API_MAIN, API_NEW = "main", "new"
KEY_NAMES = ("openrouter", "together", "brave")


@dataclass
class SubBot:
    bot_id: int
    token: str
    username: str = ""
    title: str = ""
    mode: str = FULL
    features: List[str] = field(default_factory=list)
    admin_mode: str = ADMIN_MAIN
    admins: List[int] = field(default_factory=list)
    api_mode: str = API_MAIN
    keys: Dict[str, str] = field(default_factory=dict)
    card_mode: str = "main"                # main — markaziy karta, new — botning o'z kartasi, mix — ikkalasi
    cards: List[str] = field(default_factory=list)
    card_owner: str = ""
    created_by: int = 0
    created_at: float = 0.0
    toggles: Dict[str, bool] = field(default_factory=dict)   # «🎛 Funksiyalar boshqaruvi»: shu botning o'zi

    @property
    def db_path(self) -> str:
        return os.path.join(bots_dir(), f"{self.bot_id}.db")

    @property
    def gateways(self) -> bool:
        """Click / Payme / Uzum shu botda ham ishlaydimi: faqat «asosiy + yangi admin» rejimida
        (pul markaziy hisobga tushadi, asosiy admin ham ko'radi)."""
        return self.admin_mode == ADMIN_BOTH

    def receipt_admins(self, main_admins: Iterable[int]) -> List[int]:
        """To'lov cheklari boradigan adminlar: asosiy / yangi / ikkalasi."""
        main = [int(a) for a in main_admins]
        if self.admin_mode == ADMIN_NEW:
            return list(self.admins)
        if self.admin_mode == ADMIN_BOTH:
            return main + [a for a in self.admins if a not in main]
        return main


def current() -> Optional[SubBot]:
    """Hozirgi yangilanish qo'shimcha botdan kelgan bo'lsa — o'sha bot, markaziy botda — None."""
    return CURRENT.get()


@contextmanager
def using(record: Optional[SubBot]):
    """Kod bo'lagini shu bot kontekstida bajarish (baza, adminlar, kalitlar)."""
    token = CURRENT.set(record)
    try:
        yield record
    finally:
        CURRENT.reset(token)


# Har botda doim bor (tanlanmaydi): namunalar, yordam, sozlamalar.
ALWAYS = ("samples", "help", "settings")
# Qo'shimcha botda hech qachon yo'q: tayyor ishlanmalar do'koni (sotish ham, do'konga chiqarish ham — markaziy).
NEVER = ("store",)
NEVER_DEEPLINKS = ("buy_",)


def allowed(feature: str) -> bool:
    """Imkoniyat shu botda bormi (markaziy va «hamma imkoniyat»li botlarda — doim bor)."""
    record = CURRENT.get()
    if record is not None and feature in NEVER:
        return False
    if record is None or record.mode != LIMITED or feature in ALWAYS:
        return True
    return feature in record.features


def key(name: str) -> str:
    """Botning o'z API kaliti (openrouter / together / brave); yo'q bo'lsa "" — markaziy kalit ishlatiladi."""
    record = CURRENT.get()
    if record is None or record.api_mode != API_NEW:
        return ""
    return (record.keys or {}).get(name, "") or ""


def panel_admins(main_admins: Iterable[int]) -> List[int]:
    """Admin paneliga kira oladiganlar: markaziy adminlar + botning yangi adminlari."""
    main = [int(a) for a in main_admins]
    record = CURRENT.get()
    if record is None:
        return main
    return main + [a for a in record.admins if a not in main]


# ─────────────────────────────────────────────────────────────── imkoniyatlar katalogi
# Har imkoniyat: kalit, admin ko'radigan nom, guruh va uni tanish belgilari — menyu tugmasi (barcha
# tillarda, `translations` kaliti), `os:<kalit>` callback, buyruq yoki /start havolasi.

GROUPS = (("menu", "Asosiy menyu"), ("other", "Boshqa xizmatlar"), ("hidden", "Yashirin imkoniyatlar"))

FEATURES: List[dict] = [
    {"key": "presentation", "label": "🌟 Taqdimot", "group": "menu",
     "texts": ["main_menu.presentation", "main_menu.premium_presentation"]},
    {"key": "presentation_3d", "label": "🧊 3D taqdimot Pro", "group": "menu",
     "texts": ["main_menu.presentation_3d"],
     "extra": ["🧊 3D taqdimot", "🧊 3D-презентация", "🧊 3D presentation", "🧊 3D презентация",
               "🫀 3D taqdimot — tana tuzilishi", "🫀 3D презентация — строение тела",
               "🫀 3D presentation — human body", "🫀 3D Анатомия — дене құрылысы"]},
    {"key": "independent_work", "label": "💥 Mustaqil ish", "group": "menu", "texts": ["main_menu.independent_work"]},
    {"key": "referat", "label": "⚡ Referat", "group": "menu", "texts": ["main_menu.referat"]},
    {"key": "course_work", "label": "✨ Kurs ishi", "group": "menu", "texts": ["main_menu.course_work"]},
    {"key": "project_work", "label": "📐 Loyiha ishi", "group": "menu", "texts": ["main_menu.project_work"]},
    {"key": "my_account", "label": "💎 Mening hisobim", "group": "menu", "texts": ["main_menu.my_account"]},
    {"key": "payment", "label": "💳 To'lov qilish", "group": "menu", "texts": ["main_menu.payment"]},
    {"key": "prices", "label": "💵 Narxlar", "group": "menu", "texts": ["main_menu.prices"]},

    {"key": "dissertatsiya", "label": "📕 Magistrlik dissertatsiyasi", "group": "other", "os": True},
    {"key": "bitiruv_ishi", "label": "🎓 Bitiruv malakaviy ishi", "group": "other", "os": True},
    {"key": "diploma_work", "label": "🏆 Diplom ishi", "group": "other", "os": True,
     "texts": ["main_menu.diploma_work"]},
    {"key": "tezis", "label": "📝 Tezis", "group": "other", "os": True, "texts": ["main_menu.tezis"]},
    {"key": "maqola", "label": "📰 Maqola", "group": "other", "os": True, "texts": ["main_menu.maqola"]},
    {"key": "pdf_convert", "label": "📄 PDF → DOCX", "group": "other", "os": True,
     "texts": ["main_menu.pdf_convert"]},
    {"key": "pptx_to_pdf", "label": "📑 PPTX → PDF", "group": "other", "os": True},
    {"key": "edit_file", "label": "✏️ Faylni tahrirlash", "group": "other", "os": True},
    {"key": "test", "label": "📝 Test yaratish", "group": "other", "os": True, "texts": ["main_menu.test"]},
    {"key": "add_thanks", "label": "🎬 Personaj qo'shish", "group": "other", "deeplinks": ["thxadd_"]},

    {"key": "referral", "label": "💰 Pul ishlab topish", "group": "hidden", "texts": ["main_menu.referral"]},
    {"key": "book_translate", "label": "📚 Kitob tarjimasi (/book)", "group": "hidden",
     "texts": ["main_menu.book_translate"], "commands": ["book"]},
    {"key": "media", "label": "🎨 Video va rasm yaratish", "group": "hidden", "texts": ["main_menu.media"]},
    {"key": "mahsus_ishlanma", "label": "🔬 Mahsus ishlanma", "group": "hidden",
     "texts": ["main_menu.mahsus_ishlanma"]},
    {"key": "abs", "label": "🔤 PPTX lotin ↔ kirill (/abs)", "group": "hidden", "commands": ["abs"]},
]
FEATURE_KEYS = [f["key"] for f in FEATURES]
OTHER_KEYS = [f["key"] for f in FEATURES if f.get("os")]

# Faqat markaziy botdagi admin bo'limlari: qo'shimcha botda ko'rinmaydi va ishlamaydi.
CENTRAL_ADMIN_BUTTONS = (
    "🤖 Botlar", "🧠 AI nazorati",
    "🤖 AI modelni almashtirish", "🔑 Brave kalitlari", "🔄 Botni yangilash", "💾 Xotira hisoboti", "🏪 Do'kon katalogi",
    "🔁 Qayta jalb", "🌍 3D Slides paneli",
)
CENTRAL_ADMIN_COMMANDS = ("nashr", "nashr_ochir", "dokon", "emojiid", "admin2", "global")

# Qo'shimcha botning «🎛 Funksiyalar boshqaruvi»: faqat shu 4 tugma, har biri shu botning o'zida saqlanadi.
# Qolganlari (sayt rejimi, do'konga chiqarish, to'lov tizimlari, chek AI, animatsiyalar...) — faqat markaziy botda.
BOT_TOGGLES = ("startup_bonus", "ai_reasoning", "reengage", "reengage_weekly")
BOT_TOGGLE_CALLBACKS = tuple(f"toggle_{name}_{action}" for name in BOT_TOGGLES for action in ("on", "off")) + (
    "features_close",)
# Qo'shimcha botda doim o'chiq (markaziy sozlamadan qat'i nazar).
BOT_DISABLED = ("reengage_old", "bot_site_mode", "store_publish")


def toggle(name: str, default=None):
    """Hozirgi qo'shimcha botning funksiya holati (`BOT_TOGGLES`); tanlanmagan bo'lsa — `default`."""
    record = CURRENT.get()
    if record is None:
        return default
    return bool(record.toggles[name]) if name in record.toggles else default


async def set_toggle(name: str, enabled: bool) -> None:
    """Qo'shimcha botning funksiyasini yoqish/o'chirish (reestrda va ishlab turgan nusxada)."""
    record = CURRENT.get()
    if record is None or name not in BOT_TOGGLES:
        return
    record.toggles[name] = bool(enabled)
    runtime = _RUNNING.get(record.bot_id)
    if runtime is not None and runtime.record is not record:
        runtime.record.toggles[name] = bool(enabled)
    await save(record)

_TEXT_INDEX: Dict[str, str] = {}


def _text_index() -> Dict[str, str]:
    """Menyu tugmasi matni → imkoniyat kaliti (barcha tillarda)."""
    if not _TEXT_INDEX:
        from translations import label_variants
        for feature in FEATURES:
            names = [f"main_menu.{feature['key']}"] + list(feature.get("texts") or [])
            for name in names:
                for text in label_variants(name):
                    _TEXT_INDEX.setdefault(text, feature["key"])
            for text in feature.get("extra") or ():
                _TEXT_INDEX.setdefault(text, feature["key"])
    return _TEXT_INDEX


def feature_of_text(text: str) -> Optional[str]:
    """Xabar qaysi imkoniyatga kiradi (menyu tugmasi, buyruq yoki /start havolasi); hech biriga — None."""
    text = (text or "").strip()
    if not text:
        return None
    if text.startswith("/"):
        command, _, args = text[1:].partition(" ")
        command = command.split("@", 1)[0].lower()
        if command == "start":
            if any(args.strip().startswith(p) for p in NEVER_DEEPLINKS):
                return NEVER[0]
            for feature in FEATURES:
                if any(args.strip().startswith(p) for p in feature.get("deeplinks") or ()):
                    return feature["key"]
            return None
        for feature in FEATURES:
            if command in (feature.get("commands") or ()):
                return feature["key"]
        return None
    return _text_index().get(text)


# Markaziy namuna qaysi xizmatniki — nomi/izohidagi so'z bo'yicha (birinchi mos kelgani; tartib muhim).
_SAMPLE_WORDS = (
    ("presentation_3d", ("3d",)),
    ("independent_work", ("mustaqil", "самостоят", "independent", "өзіндік")),
    ("course_work", ("kurs ish", "курсов", "course work", "coursework", "курстық")),
    ("project_work", ("loyiha", "проект", "project", "жоба")),
    ("dissertatsiya", ("dissertat", "диссертац")),
    ("bitiruv_ishi", ("bitiruv", "выпускн")),
    ("diploma_work", ("diplom", "диплом")),
    ("referat", ("referat", "реферат", "essay")),
    ("tezis", ("tezis", "тезис", "thesis")),
    ("maqola", ("maqola", "статья", "статьи", "article", "мақала")),
    ("test", ("test", "тест")),
    ("presentation", ("taqdimot", "презентац", "presentation", "slayd", "слайд", "pptx", "ppt")),
)


def sample_feature(text: str) -> Optional[str]:
    """Namuna qaysi xizmatga tegishli (topilmasa — None)."""
    low = (text or "").lower()
    for feature, words in _SAMPLE_WORDS:
        if any(word in low for word in words):
            return feature
    return None


def sample_allowed(text: str) -> bool:
    """Markaziy namunani shu botda ko'rsatish mumkinmi: xizmati shu botda bor (yoki umumiy namuna)."""
    feature = sample_feature(text)
    return feature is None or allowed(feature)


def feature_of_callback(data: str) -> Optional[str]:
    if (data or "").startswith("os:") and data[3:] in OTHER_KEYS:
        return data[3:]
    if data == "show_referral":
        return "referral"
    return None


def feature_label(key_: str) -> str:
    return next((f["label"] for f in FEATURES if f["key"] == key_), key_)


# ─────────────────────────────────────────────────────────────── baza: har botga alohida fayl

# Faqat markaziy bazada turadigan (umumiy) jadvallar. Qolgan hamma jadval — har botda alohida.
SHARED = frozenset({
    "sub_bots",                                      # botlar ro'yxatining o'zi
    "bot_settings", "feature_toggles",               # AI modeli, funksiyalar — markaziy sozlama
    "sample_files", "store_items",                   # namunalar va do'kon katalogi
    "ai_usage", "ai_usage_where", "admin_cost_settings", "admin_cost_history",
    "payme_keys",
    "click_invoices", "payme_orders", "payme_transactions", "uzum_transactions", "uzum_link_source",
    "web_drafts", "web_go_log", "web_identities", "web_jobs", "web_link", "web_login", "web_pending",
    "web_sessions",
    "sub_bot_pay", "sub_bot_uzum",                   # Click/Payme/Uzum to'lovi qaysi botdan
})

_orig_connect = aiosqlite.connect


def bots_dir() -> str:
    from database import database as _db
    return os.path.join(os.path.dirname(os.path.abspath(_db.DATABASE_FILE)), "data", "bots")


def _is_main_db(database) -> bool:
    from database import database as _db
    try:
        return os.path.abspath(os.fspath(database)) == os.path.abspath(_db.DATABASE_FILE)
    except TypeError:
        return False


def _authorizer(action, arg1, arg2, dbname, _source):
    """Botning bazasida umumiy jadvalning soyasi (bo'sh nusxasi) yaratilmasin."""
    if dbname == "main":
        if action == sqlite3.SQLITE_CREATE_TABLE and arg1 in SHARED:
            return sqlite3.SQLITE_IGNORE
        if action == sqlite3.SQLITE_CREATE_INDEX and arg2 in SHARED:
            return sqlite3.SQLITE_IGNORE
    return sqlite3.SQLITE_OK


_SHARED_TABLE = re.compile(r"^(\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?)\"?(\w+)\"?", re.IGNORECASE)
_SHARED_INDEX = re.compile(r"^(\s*CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?)\"?(\w+)\"?(\s+ON\s+)\"?(\w+)",
                           re.IGNORECASE)


def _to_shared(sql: str) -> str:
    """Umumiy jadval (yoki uning indeksi) yaratilishi — markaziy bazada (`shared.`), bot faylida emas.

    Masalan, markaziy botda hali Click to'lovi bo'lmagan bo'lsa `click_invoices` jadvali yo'q; qo'shimcha
    botdan birinchi to'lovda u markaziy bazada yaratiladi."""
    match = _SHARED_TABLE.match(sql)
    if match and match.group(2) in SHARED:
        return f"{match.group(1)}shared.{match.group(2)}{sql[match.end():]}"
    match = _SHARED_INDEX.match(sql)
    if match and match.group(4) in SHARED:
        return f"{match.group(1)}shared.{match.group(2)}{match.group(3)}{match.group(4)}{sql[match.end():]}"
    return sql


class _BotConnection(sqlite3.Connection):
    """Bot bazasiga ulanish: umumiy jadval va uning indeksini yaratish markaziy bazaga yo'naltiriladi.

    (Aks holda SQLite jadvalni bot faylida — bo'sh soya qilib — yaratardi, indeksni esa bot faylida jadval
    yo'qligi uchun xato bilan rad etardi.)"""

    def execute(self, sql, *args, **kwargs):
        if isinstance(sql, str):
            sql = _to_shared(sql)
        return super().execute(sql, *args, **kwargs)


def _routed_connect(database, *args, iter_chunk_size=64, loop=None, **kwargs):
    record = CURRENT.get()
    if record is None or not _is_main_db(database):
        if loop is not None:
            kwargs["loop"] = loop
        return _orig_connect(database, *args, iter_chunk_size=iter_chunk_size, **kwargs)
    main_path = os.path.abspath(os.fspath(database))
    own_path = record.db_path            # yo'l shu yerda (to'g'ri kontekstda) olinadi, ulanish — oqimda

    def connector() -> sqlite3.Connection:
        conn = sqlite3.connect(own_path, *args, factory=_BotConnection, **kwargs)
        conn.execute("ATTACH DATABASE ? AS shared", (main_path,))
        conn.set_authorizer(_authorizer)
        return conn

    return aiosqlite.Connection(connector, iter_chunk_size)


def install() -> None:
    """`aiosqlite.connect` ni bot kontekstiga qarab yo'naltiradigan qilib almashtirish (bir marta)."""
    if aiosqlite.connect is not _routed_connect:
        aiosqlite.connect = _routed_connect


install()


# ─────────────────────────────────────────────────────────────── ro'yxat (markaziy bazada)

SCHEMA = """CREATE TABLE IF NOT EXISTS sub_bots (
    bot_id INTEGER PRIMARY KEY,
    token TEXT NOT NULL,
    username TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'full',
    features TEXT NOT NULL DEFAULT '[]',
    admin_mode TEXT NOT NULL DEFAULT 'main',
    admins TEXT NOT NULL DEFAULT '[]',
    api_mode TEXT NOT NULL DEFAULT 'main',
    keys TEXT NOT NULL DEFAULT '{}',
    card_mode TEXT NOT NULL DEFAULT 'main',
    cards TEXT NOT NULL DEFAULT '[]',
    card_owner TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL DEFAULT 0,
    toggles TEXT NOT NULL DEFAULT '{}'
)"""
# Keyin qo'shilgan ustunlar: eski jadvalga ALTER bilan qo'shiladi.
_LATE_COLUMNS = {
    "card_mode": "TEXT NOT NULL DEFAULT 'main'", "cards": "TEXT NOT NULL DEFAULT '[]'",
    "card_owner": "TEXT NOT NULL DEFAULT ''", "toggles": "TEXT NOT NULL DEFAULT '{}'",
}


async def _ensure_schema(conn) -> None:
    await conn.execute(SCHEMA)
    async with conn.execute("PRAGMA table_info(sub_bots)") as cur:
        have = {row[1] for row in await cur.fetchall()}
    for column, kind in _LATE_COLUMNS.items():
        if column not in have:
            await conn.execute(f"ALTER TABLE sub_bots ADD COLUMN {column} {kind}")


def _main_db() -> str:
    from database import database as _db
    return _db.DATABASE_FILE


def _row_to_record(row) -> SubBot:
    return SubBot(bot_id=int(row["bot_id"]), token=row["token"], username=row["username"] or "",
                  title=row["title"] or "", mode=row["mode"] or FULL,
                  features=json.loads(row["features"] or "[]"), admin_mode=row["admin_mode"] or ADMIN_MAIN,
                  admins=[int(a) for a in json.loads(row["admins"] or "[]")], api_mode=row["api_mode"] or API_MAIN,
                  keys=json.loads(row["keys"] or "{}"), card_mode=row["card_mode"] or "main",
                  cards=json.loads(row["cards"] or "[]"), card_owner=row["card_owner"] or "", created_by=int(row["created_by"] or 0),
                  created_at=float(row["created_at"] or 0),
                  toggles={k: bool(v) for k, v in json.loads(row["toggles"] or "{}").items()})


async def list_all() -> List[SubBot]:
    with using(None):
        async with aiosqlite.connect(_main_db()) as conn:
            await _ensure_schema(conn)
            conn.row_factory = aiosqlite.Row
            async with conn.execute("SELECT * FROM sub_bots ORDER BY created_at") as cur:
                return [_row_to_record(r) for r in await cur.fetchall()]


async def get(bot_id: int) -> Optional[SubBot]:
    return next((r for r in await list_all() if r.bot_id == int(bot_id)), None)


async def save(record: SubBot) -> None:
    with using(None):
        async with aiosqlite.connect(_main_db()) as conn:
            await _ensure_schema(conn)
            await conn.execute(
                "INSERT OR REPLACE INTO sub_bots (bot_id, token, username, title, mode, features, admin_mode, admins,"
                " api_mode, keys, card_mode, cards, card_owner, created_by, created_at, toggles)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (record.bot_id, record.token, record.username, record.title, record.mode,
                 json.dumps(record.features), record.admin_mode, json.dumps(record.admins), record.api_mode,
                 json.dumps(record.keys), record.card_mode, json.dumps(record.cards), record.card_owner,
                 record.created_by, record.created_at or time.time(), json.dumps(record.toggles)))
            await conn.commit()


async def delete(bot_id: int) -> None:
    """Botni ro'yxatdan o'chirish. Uning bazasi o'chirilmaydi — `<id>.db.deleted-<vaqt>` bo'lib arxivda qoladi."""
    await stop(bot_id)
    with using(None):
        async with aiosqlite.connect(_main_db()) as conn:
            await conn.execute(SCHEMA)
            await conn.execute("DELETE FROM sub_bots WHERE bot_id = ?", (int(bot_id),))
            await conn.commit()
    path = os.path.join(bots_dir(), f"{int(bot_id)}.db")
    if os.path.exists(path):
        try:
            os.replace(path, f"{path}.deleted-{int(time.time())}")
        except OSError as exc:
            log.warning("Bot bazasi arxivga ko'chirilmadi (%s): %s", path, exc)


async def count_users(record: SubBot) -> int:
    """Botning o'z mijozlari soni (boshqa botlar va markaziy bot hisobga kirmaydi)."""
    if not os.path.exists(record.db_path):
        return 0
    try:
        with using(record):
            async with aiosqlite.connect(_main_db()) as conn:
                async with conn.execute("SELECT COUNT(*) FROM main.users") as cur:
                    return int((await cur.fetchone())[0])
    except Exception:
        return 0


# ─────────────────────────────────────────────────────────────── ishga tushirish

@dataclass
class _Runtime:
    record: SubBot
    bot: object
    task: asyncio.Task
    background: List[asyncio.Task] = field(default_factory=list)   # qayta jalb va h.k. — shu bot kontekstida


_RUNNING: Dict[int, _Runtime] = {}
_DISPATCHER = None
_SESSION_FACTORY = None
_update_tasks: set = set()


def running(bot_id: int) -> bool:
    runtime = _RUNNING.get(int(bot_id))
    return runtime is not None and not runtime.task.done()


def record_of_bot(bot) -> Optional[SubBot]:
    runtime = _RUNNING.get(getattr(bot, "id", None) or 0)
    return runtime.record if runtime else None


def bot_of(bot_id: int):
    runtime = _RUNNING.get(int(bot_id))
    return runtime.bot if runtime else None


def running_records() -> List[SubBot]:
    return [r.record for r in _RUNNING.values()]


async def context_middleware(handler, event, data):
    """Dispatcher `update` middleware: qo'shimcha botdan kelgan yangilanish o'sha bot kontekstida ishlaydi."""
    record = record_of_bot(data.get("bot"))
    if record is None:
        return await handler(event, data)
    with using(record):
        return await handler(event, data)


def _make_bot(token: str):
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    from aiogram.enums import ParseMode
    kwargs = _SESSION_FACTORY() if _SESSION_FACTORY else {}
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML), **kwargs)
    bot.session.middleware(Rebrand())
    return bot


# ─────────────────────────────────────────────────────────────── botning o'z nomi

# Markaziy brend: «@Edufayl_bot» (havolalarda ham) va «Edufayl» so'zi. Sayt manzili (edufayl.org) va
# qo'llab-quvvatlash akkaunti (Edufail) tegilmaydi.
_BRAND_HANDLE = re.compile(r"edufayl_bot", re.IGNORECASE)
_BRAND_WORD = re.compile(r"(?<![\w/.@-])edu ?fayl(?![\w]|\.(?:org|uz|com)\b)", re.IGNORECASE)
_BRAND_FIELDS = ("text", "caption", "title", "description", "short_description", "question", "explanation")


def brand_name(record: Optional[SubBot] = None) -> str:
    """Botning foydalanuvchiga ko'rinadigan nomi: Telegram'dagi nomi, bo'lmasa @username."""
    record = record or CURRENT.get()
    if record is None:
        return "Edufayl"
    return record.title or (f"@{record.username}" if record.username else "Bot")


def rebrand(text, record: Optional[SubBot] = None):
    """Matndagi markaziy brendni shu botning nomi bilan almashtirish (markaziy botda — o'zgarishsiz)."""
    record = record or CURRENT.get()
    if record is None or not isinstance(text, str) or not text:
        return text
    if record.username:
        text = _BRAND_HANDLE.sub(record.username, text)
    return _BRAND_WORD.sub(lambda m: brand_name(record), text)


def _rebrand_markup(markup, record: SubBot) -> None:
    rows = getattr(markup, "inline_keyboard", None)
    for row in rows or ():
        for button in row:
            button.text = rebrand(button.text, record)
            if getattr(button, "url", None) and record.username:
                button.url = _BRAND_HANDLE.sub(record.username, button.url)


def _rebrand_method(method, record: SubBot) -> None:
    for name in _BRAND_FIELDS:
        value = getattr(method, name, None)
        if isinstance(value, str):
            setattr(method, name, rebrand(value, record))
    for item in getattr(method, "media", None) or ():
        if isinstance(getattr(item, "caption", None), str):
            item.caption = rebrand(item.caption, record)
    markup = getattr(method, "reply_markup", None)
    if markup is not None:
        _rebrand_markup(markup, record)


class Rebrand:
    # aiogram so'rov middleware'i — oddiy chaqiriladigan obyekt yetarli (aiogram bu yerda import qilinmaydi:
    # `services.sub_bots` yengil qolishi kerak, uni ko'p modul birinchi so'rovda chaqiradi).
    """Qo'shimcha botdan chiqadigan har bir xabar, izoh, tugma va hisob-faktura sarlavhasida «Edufayl» —
    shu botning o'z nomi (yordam, salomlashish, qayta jalb xabarlari, admin hisobotlari — hammasida)."""

    async def __call__(self, make_request, bot, method):
        runtime = _RUNNING.get(getattr(bot, "id", None))
        record = runtime.record if runtime is not None else CURRENT.get()
        if record is not None:
            try:
                _rebrand_method(method, record)
            except Exception as exc:          # nom almashmasa ham xabar ketaveradi
                log.debug("rebrand: %s", exc)
        return await make_request(bot, method)


async def _prepare_db(record: SubBot, bot) -> None:
    """Botning bazasi (birinchi marta — yaratiladi) va o'tgan safar uzilgan buyurtmalar."""
    os.makedirs(bots_dir(), exist_ok=True)
    from database.database import init_db
    with using(record):
        await init_db()
        try:
            from database import bot_orders
            await bot_orders.recover(bot)
        except Exception as exc:
            log.warning("@%s: uzilgan buyurtmalar tiklanmadi: %s", record.username, exc)


async def _poll(record: SubBot, bot) -> None:
    """Telegram'dan yangilanishlarni olib, markaziy dispatcher'ga beradi (aiogram'ning ommaviy API'si)."""
    from aiogram.exceptions import TelegramUnauthorizedError
    dp = _DISPATCHER
    allowed_updates = dp.resolve_used_update_types()
    offset, delay = None, 1.0
    log.info("Qo'shimcha bot ishga tushdi: @%s (%s)", record.username, record.bot_id)
    while True:
        try:
            updates = await bot.get_updates(offset=offset, timeout=25, allowed_updates=allowed_updates,
                                            request_timeout=40)
            delay = 1.0
        except asyncio.CancelledError:
            raise
        except TelegramUnauthorizedError:
            log.error("@%s: kalit bekor qilingan (Unauthorized) — bot to'xtatildi", record.username)
            return
        except Exception as exc:
            log.warning("@%s: yangilanish olinmadi: %s", record.username, exc)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30.0)
            continue
        for update in updates:
            offset = update.update_id + 1
            task = asyncio.create_task(dp.feed_update(bot, update, dispatcher=dp, bots=(bot,), **dp.workflow_data))
            _update_tasks.add(task)
            task.add_done_callback(_update_tasks.discard)


async def launch(record: SubBot) -> None:
    """Botni ishga tushirish (ishlab turgan bo'lsa — qayta)."""
    if _DISPATCHER is None:
        raise RuntimeError("dispatcher hali tayyor emas")
    await stop(record.bot_id)
    bot = _make_bot(record.token)
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await _prepare_db(record, bot)
    except Exception:
        await bot.session.close()
        raise
    task = asyncio.create_task(_poll(record, bot))
    _RUNNING[record.bot_id] = _Runtime(record, bot, task, [asyncio.create_task(_reengage(record, bot))])


async def _reengage(record: SubBot, bot) -> None:
    """Qayta jalb xabarlari va juma bonusi — shu botning mijozlariga, shu botning bazasi bilan
    (yoqish/o'chirish — shu botning «🎛 Funksiyalar boshqaruvi»)."""
    from services import reengage
    with using(record):
        await reengage.run(bot)


async def stop(bot_id: int) -> None:
    runtime = _RUNNING.pop(int(bot_id), None)
    if runtime is None:
        return
    for task in (runtime.task, *runtime.background):
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    try:
        await runtime.bot.session.close()
    except Exception:
        pass


async def start_all(dispatcher, session_factory=None) -> int:
    """Ishga tushishda: ro'yxatdagi hamma botni yoqish. Bittasi xato bersa, qolganlari ishlayveradi."""
    global _DISPATCHER, _SESSION_FACTORY
    _DISPATCHER, _SESSION_FACTORY = dispatcher, session_factory
    started = 0
    for record in await list_all():
        try:
            await launch(record)
            started += 1
        except Exception as exc:
            log.error("@%s ishga tushmadi: %s", record.username or record.bot_id, exc)
    return started


async def stop_all() -> None:
    for bot_id in list(_RUNNING):
        await stop(bot_id)


# ─────────────────────────────────────────────────────────────── Click / Payme / Uzum

PAY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS sub_bot_pay (
        provider TEXT NOT NULL, ref TEXT NOT NULL, bot_id INTEGER NOT NULL, created_at REAL NOT NULL,
        PRIMARY KEY (provider, ref))""",
    """CREATE TABLE IF NOT EXISTS sub_bot_uzum (
        id INTEGER PRIMARY KEY AUTOINCREMENT, bot_id INTEGER NOT NULL, telegram_id INTEGER NOT NULL,
        UNIQUE (bot_id, telegram_id))""",
)
# Uzum'da hisob raqami — Telegram ID. Qo'shimcha bot mijozi uchun alohida raqam beriladi (shundan boshlab),
# aks holda bir odam ikki botda bo'lsa pul qaysi botga tushishi noma'lum bo'lardi.
UZUM_ALIAS_BASE = 10 ** 13


async def _pay_conn():
    conn = await _orig_connect(_main_db())
    for statement in PAY_SCHEMA:
        await conn.execute(statement)
    return conn


def current_bot():
    """Hozirgi qo'shimcha botning Bot obyekti (markaziy botda — None)."""
    record = CURRENT.get()
    return bot_of(record.bot_id) if record is not None else None


def username() -> str:
    """Hozirgi botning @username'i (to'lovdan keyin qaytish havolasi uchun)."""
    record = CURRENT.get()
    if record is not None:
        return record.username
    import webapp
    return webapp.BOT_USERNAME or ""


async def remember_payment(provider: str, ref) -> None:
    """Click/Payme buyurtmasi qaysi botdan ochilgani (markaziy botda hech narsa yozilmaydi)."""
    record = CURRENT.get()
    if record is None:
        return
    conn = await _pay_conn()
    try:
        await conn.execute("INSERT OR REPLACE INTO sub_bot_pay (provider, ref, bot_id, created_at) VALUES (?,?,?,?)",
                           (provider, str(ref), record.bot_id, time.time()))
        await conn.commit()
    finally:
        await conn.close()


async def payment_origin(provider: str, ref) -> Optional[SubBot]:
    """To'lov qaysi botniki: qo'shimcha bot yoki None (markaziy)."""
    conn = await _pay_conn()
    try:
        async with conn.execute("SELECT bot_id FROM sub_bot_pay WHERE provider = ? AND ref = ?",
                                (provider, str(ref))) as cur:
            row = await cur.fetchone()
    finally:
        await conn.close()
    if not row:
        return None
    runtime = _RUNNING.get(int(row[0]))
    return runtime.record if runtime else await get(int(row[0]))


async def uzum_account(telegram_id: int) -> int:
    """Uzum hisob raqami: markaziy botda — Telegram ID, qo'shimcha botda — shu bot va mijozga xos raqam."""
    record = CURRENT.get()
    if record is None:
        return int(telegram_id)
    conn = await _pay_conn()
    try:
        await conn.execute("INSERT OR IGNORE INTO sub_bot_uzum (bot_id, telegram_id) VALUES (?, ?)",
                           (record.bot_id, int(telegram_id)))
        await conn.commit()
        async with conn.execute("SELECT id FROM sub_bot_uzum WHERE bot_id = ? AND telegram_id = ?",
                                (record.bot_id, int(telegram_id))) as cur:
            row = await cur.fetchone()
    finally:
        await conn.close()
    return UZUM_ALIAS_BASE + int(row[0])


async def resolve_uzum(account: int) -> tuple:
    """Uzum hisob raqami → (bot yoki None, Telegram ID). Noma'lum raqam — (None, raqamning o'zi)."""
    account = int(account)
    if account < UZUM_ALIAS_BASE:
        return None, account
    conn = await _pay_conn()
    try:
        async with conn.execute("SELECT bot_id, telegram_id FROM sub_bot_uzum WHERE id = ?",
                                (account - UZUM_ALIAS_BASE,)) as cur:
            row = await cur.fetchone()
    finally:
        await conn.close()
    if not row:
        return None, account
    runtime = _RUNNING.get(int(row[0]))
    record = runtime.record if runtime else await get(int(row[0]))
    return record, int(row[1])


# ─────────────────────────────────────────────────────────────── kalitlarni sinash

def card_ok(number: str) -> bool:
    """Karta raqami: 16 raqam va Luhn nazorat soni to'g'ri."""
    if not re.fullmatch(r"\d{16}", number or ""):
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def card_view(number: str) -> str:
    return " ".join(number[i:i + 4] for i in range(0, len(number), 4))


def mask(secret: str) -> str:
    secret = secret or ""
    return secret[:6] + "…" + secret[-4:] if len(secret) > 12 else "…"


async def _http_get(url: str, headers: dict, params: Optional[dict] = None):
    import aiohttp
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
        async with session.get(url, headers=headers, params=params) as resp:
            try:
                body = await resp.json(content_type=None)
            except Exception:
                body = None
            return resp.status, body


async def test_key(name: str, secret: str) -> tuple:
    """Kalitni kichik so'rov bilan sinash: (ishladi, izoh). Pullik ish qilinmaydi."""
    secret = (secret or "").strip()
    if len(secret) < 16 or any(ch.isspace() for ch in secret):
        return False, "kalit ko'rinishi noto'g'ri"
    try:
        if name == "openrouter":
            status, body = await _http_get("https://openrouter.ai/api/v1/key",
                                           {"Authorization": f"Bearer {secret}"})
            if status == 404:
                status, body = await _http_get("https://openrouter.ai/api/v1/auth/key",
                                               {"Authorization": f"Bearer {secret}"})
            if status != 200:
                return False, _status_note(status)
            data = (body or {}).get("data") or {}
            remaining = data.get("limit_remaining")
            if remaining is not None and float(remaining) <= 0:
                return False, "kalit ishlaydi, lekin krediti tugagan"
            return True, "ishladi" + (f" · qolgan limit: {remaining}" if remaining is not None else "")
        if name == "together":
            status, _ = await _http_get("https://api.together.xyz/v1/models",
                                        {"Authorization": f"Bearer {secret}"})
            return (True, "ishladi") if status == 200 else (False, _status_note(status))
        if name == "brave":
            status, _ = await _http_get("https://api.search.brave.com/res/v1/web/search",
                                        {"X-Subscription-Token": secret, "Accept": "application/json"},
                                        {"q": "education", "count": "1"})
            if status == 429:
                return False, "kalit limiti tugagan (429)"
            return (True, "ishladi") if status == 200 else (False, _status_note(status))
    except asyncio.TimeoutError:
        return False, "javob kelmadi (vaqt tugadi)"
    except Exception as exc:
        return False, f"tekshirib bo'lmadi: {type(exc).__name__}"
    return False, "noma'lum kalit turi"


def _status_note(status: int) -> str:
    if status in (401, 403):
        return f"kalit noto'g'ri yoki bekor qilingan ({status})"
    if status == 402:
        return "hisobda mablag' yo'q (402)"
    if status == 429:
        return "so'rovlar limiti tugagan (429)"
    return f"xizmat {status} javob berdi"
