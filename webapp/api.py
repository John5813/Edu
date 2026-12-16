"""Sayt API (`/api/v1`): Telegram orqali kirish, buyurtmalar, hamyon.

Mijoz ma'lumotlari bot bilan bir xil: kirish Telegram ID bilan bo'ladi, balans esa bir xil jadvalda
turadi. Parol yo'q: brauzer bir martalik token oladi, bot uni `/start weblogin_<token>` bilan
tasdiqlaydi, brauzer so'rab turib sessiya cookie'sini oladi.
"""
import asyncio
import json
import hashlib
import hmac
import logging
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, Optional
from urllib.parse import parse_qsl, quote as url_quote

from aiohttp import web

import webapp
from database import web_store
from database.database import Database
from services import web_jobs
from services import web_kinds  # xizmatlarni ro'yxatga oladi

log = logging.getLogger(__name__)

SITE_DIR = Path(__file__).parent / "site"
COOKIE = "edu_session"
_MAX_JSON = 64 * 1024
_MAX_JOB_JSON = 400 * 1024       # buyurtma: mijoz manbasi (60 000 belgigacha, kirillda 2 bayt) bilan birga

_hits: Dict[str, Deque[float]] = defaultdict(deque)


def _limited(key: str, limit: int, per: float) -> bool:
    """Oddiy tezlik chegarasi: `per` soniyada `limit` tadan ko'p emas."""
    now = time.monotonic()
    queue = _hits[key]
    while queue and now - queue[0] > per:
        queue.popleft()
    if len(queue) >= limit:
        return True
    queue.append(now)
    if len(_hits) > 5000:           # xotira o'smasligi uchun eskilari tozalanadi
        for stale in [k for k, q in _hits.items() if not q or now - q[-1] > per]:
            _hits.pop(stale, None)
    return False


def _ip(request: web.Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    return (forwarded.split(",")[0].strip() if forwarded else request.remote) or "?"


def _secure(request: web.Request) -> bool:
    return request.secure or request.headers.get("X-Forwarded-Proto", "") == "https"


def _error(message: str, status: int = 400, code: str = "error") -> web.Response:
    return web.json_response({"ok": False, "error": message, "code": code}, status=status)


async def _json(request: web.Request, limit: int = _MAX_JSON) -> Dict:
    if request.content_length and request.content_length > limit:
        raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=request.content_length)
    try:
        data = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text='{"ok": false, "error": "JSON kerak"}', content_type="application/json")
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text='{"ok": false, "error": "JSON obyekt kerak"}', content_type="application/json")
    return data


@web.middleware
async def guard(request: web.Request, handler):
    """POST so'rovlar faqat shu saytdan kelsin (Origin tekshiruvi) — begona sahifa nomidan buyurtma bo'lmasin."""
    if request.method in ("POST", "PUT", "DELETE") and request.path.startswith("/api/v1/"):
        origin = request.headers.get("Origin")
        if origin:
            host = request.headers.get("X-Forwarded-Host") or request.host
            if origin.split("://", 1)[-1].rstrip("/") != host:
                return _error("Ruxsat yo'q", 403, "origin")
    return await handler(request)


async def _user_id(request: web.Request) -> Optional[int]:
    return await web_store.session_user(request.cookies.get(COOKIE, ""))


async def _require(request: web.Request) -> int:
    telegram_id = await _user_id(request)
    if telegram_id is None:
        raise web.HTTPUnauthorized(text='{"ok": false, "error": "Kirish kerak", "code": "auth"}',
                                   content_type="application/json")
    return telegram_id


def _admin_init_data(request: web.Request) -> Optional[int]:
    """Validate Telegram Mini App initData and return its user ID only for central-bot admins."""
    scope = _admin_scope(request)
    return scope[0] if scope is not None and scope[1] is None else None


def _admin_scope(request: web.Request):
    """Mini App kimdan va qaysi botdan ochilgan: (admin ID, qo'shimcha bot yoki None — markaziy bot).

    initData qaysi bot kaliti bilan imzolangani tekshiriladi: markaziy bot yoki ishlab turgan qo'shimcha bot
    (`services/sub_bots.py`). Admin bo'lmasa yoki imzo mos kelmasa — None."""
    from config import BOT_TOKEN
    from services import sub_bots

    for record in [None] + sub_bots.running_records():
        token = BOT_TOKEN if record is None else record.token
        with sub_bots.using(record):
            user_id = _verify_admin_init_data(request, token)
        if user_id is not None:
            return user_id, record
    return None


def _verify_admin_init_data(request: web.Request, bot_token: str) -> Optional[int]:
    from config import ADMIN_IDS

    BOT_TOKEN = bot_token
    raw = request.headers.get("X-Telegram-Init-Data", "")
    if not raw or len(raw) > 16_384 or not BOT_TOKEN:
        return None
    try:
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True)
        if len({key for key, _ in pairs}) != len(pairs):
            return None
        data = dict(pairs)
        received_hash = data.pop("hash", "")
        if not re.fullmatch(r"[0-9a-f]{64}", received_hash):
            return None
        check_string = "\n".join(f"{key}={data[key]}" for key in sorted(data))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash):
            return None
        auth_date = int(data.get("auth_date", "0"))
        now = int(time.time())
        if auth_date <= 0 or now - auth_date > 24 * 60 * 60 or auth_date > now + 60:
            return None
        user = json.loads(data.get("user", ""))
        user_id = int(user["id"])
        return user_id if user_id in ADMIN_IDS else None
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


async def admin_statistics(request: web.Request) -> web.Response:
    scope = _admin_scope(request)
    if scope is None:
        return _error("Faqat adminlar uchun", 403, "admin")
    try:
        days = int(request.query.get("days", "30"))
    except (TypeError, ValueError):
        return _error("Davr 1, 7, 30 yoki 90 kun bo‘lishi kerak")
    if days not in (1, 7, 30, 90):
        return _error("Davr 1, 7, 30 yoki 90 kun bo‘lishi kerak")
    try:
        from services import sub_bots
        from services.admin_analytics import dashboard

        with sub_bots.using(scope[1]):          # qo'shimcha botdan ochilgan — o'sha botning o'z statistikasi
            report = await dashboard(days)
        return web.json_response(report, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("Admin statistikasi tayyorlanmadi")
        return _error("Statistikani yuklab bo‘lmadi", 500, "statistics")


async def admin_statistics_costs(request: web.Request) -> web.Response:
    if _admin_init_data(request) is None:
        return _error("Faqat adminlar uchun", 403, "admin")
    try:
        data = await _json(request)
        from services.admin_analytics import save_costs

        raw_days = data.get("days", 30)
        if isinstance(raw_days, bool) or str(raw_days) not in ("1", "7", "30", "90"):
            raise ValueError("Davr 1, 7, 30 yoki 90 kun bo‘lishi kerak")
        await save_costs(int(raw_days),
                         data.get("service_costs", {}),
                         data.get("campaign_costs", {}),
                         data.get("image_costs", {}),
                         data.get("usd_rate"))
        return web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})
    except web.HTTPException:
        raise
    except ValueError as exc:
        return _error(str(exc))
    except Exception:
        log.exception("Admin xarajatlari saqlanmadi")
        return _error("Xarajatlarni saqlab bo‘lmadi", 500, "costs")


# ───────────────────────────────────────────────────────────────────────── kirish

async def auth_start(request: web.Request) -> web.Response:
    if _limited("auth:" + _ip(request), 12, 60):
        return _error("Juda ko'p urinish. Bir daqiqadan keyin qayta urining.", 429, "rate")
    if not webapp.BOT_USERNAME:
        return _error("Bot hali ishga tushmoqda, birozdan keyin urining.", 503, "bot")
    token = await web_store.start_login()
    return web.json_response({"ok": True, "token": token, "expires_in": web_store.LOGIN_TTL,
                              "url": f"https://t.me/{webapp.BOT_USERNAME}?start=weblogin_{token}",
                              "bot": webapp.BOT_USERNAME})


async def auth_poll(request: web.Request) -> web.Response:
    token = request.query.get("token", "")
    if not token or len(token) > 80:
        return _error("Token yo'q")
    if _limited("poll:" + _ip(request), 120, 60):
        return _error("Juda ko'p so'rov", 429, "rate")
    session = await web_store.poll_login(token)
    if not session:
        return web.json_response({"ok": True, "status": "pending"})
    response = web.json_response({"ok": True, "status": "ok"})
    response.set_cookie(COOKIE, session, max_age=web_store.SESSION_TTL, httponly=True, samesite="Lax",
                        secure=_secure(request), path="/")
    return response


# ─────────────────────────────────────────── botdan saytga bir bosishda kirish (/go)
#
# Bot tugmasi: /go?t=<token>&to=<joy>. GET sahifaning o'zi hech narsani o'zgartirmaydi — tokenni sahifadagi
# skript POST bilan almashtiradi. Shunda havolani oldindan ochib ko'radigan robotlar (havola ko'rinishi,
# antiviruslar) bir martalik tokenni "yeb qo'ymaydi". Eski sessiya har doim yangisiga almashadi (telefonda
# boshqa Telegram akkaunt bilan kirilgan bo'lsa ham to'g'ri odam ko'rinadi); eski sessiya Telegramsiz
# Google akkaunti bo'lsa, u 10 daqiqa `edu_prev` da saqlanadi va mijozdan birlashtirish so'raladi.

PREV_COOKIE = "edu_prev"
PREV_TTL = 10 * 60
GO_PLACES = {"home": "/", "docs": "/app#/docs", "profile": "/app#/profile", "wallet": "/app#/wallet"}


def go_target(to: str) -> str:
    """Saytdagi ichki manzil (ochiq yo'naltirish yo'q: faqat ma'lum joylar)."""
    to = str(to or "")
    if re.fullmatch(r"job_[0-9a-f]{32}", to):             # botdagi «✏️ Saytda tahrirlash»: o'sha taqdimot sahifasi
        return f"/app#/job/{to[4:]}"
    if to.startswith("buy_") and _STORE_CODE.match(to[4:]):
        return f"/app#/buy/{to[4:]}"
    kind = web_jobs.KINDS.get(to)
    if kind and to != "slide_rewrite":
        return f"/#yaratish?kind={to}"
    return GO_PLACES.get(to, "/")


async def _switch_session(request: web.Request, response: web.StreamResponse, session: str) -> int:
    """Yangi sessiyani cookie ga yozadi, eskisini yopadi (Telegramsiz Google akkaunti bo'lsa — vaqtincha saqlaydi)."""
    from database import web_accounts

    new_tid = await web_store.session_user(session)
    old = request.cookies.get(COOKIE, "")
    old_tid = await web_store.session_user(old) if old else None
    if old and old != session:
        if old_tid is not None and old_tid != new_tid and web_accounts.is_web_only(old_tid):
            response.set_cookie(PREV_COOKIE, old, max_age=PREV_TTL, httponly=True, samesite="Lax",
                                secure=_secure(request), path="/")
            request["merge_offer"] = True
        else:
            await web_store.end_session(old)
    response.set_cookie(COOKIE, session, max_age=web_store.SESSION_TTL, httponly=True, samesite="Lax",
                        secure=_secure(request), path="/")
    return int(new_tid or 0)


async def auth_go(request: web.Request) -> web.Response:
    if _limited("go:" + _ip(request), 30, 60):
        return _error("Juda ko'p urinish. Bir daqiqadan keyin qayta urining.", 429, "rate")
    data = await _json(request)
    token = str(data.get("token") or "")
    target = go_target(str(data.get("to") or ""))
    if not token or len(token) > 80:
        return _error("Havola noto'g'ri.", 400, "bad_token")
    session = await web_store.poll_login(token)
    if not session:
        await web_store.go_seen(token, used=False)
        return web.json_response({"ok": False, "code": "expired", "to": target,
                                  "error": "Havola eskirgan yoki ishlatilgan."}, status=410)
    await web_store.go_seen(token, used=True)
    response = web.json_response({"ok": True, "to": target})
    await _switch_session(request, response, session)
    if request.get("merge_offer"):          # Google akkauntini birlashtirish so'raladi — sahifa skripti ochiladi
        response.text = json.dumps({"ok": True, "to": target, "merge": True})
    return response


_SEEN_TG_LOGINS: Dict[str, float] = {}
TG_LOGIN_TTL = 10 * 60


def telegram_login_user(query) -> Optional[int]:
    """Telegram «Login URL» tugmasi ma'lumotini tekshiradi (core.telegram.org/widgets/login#checking-authorization).

    Qaytaradi: Telegram ID yoki None (imzo noto'g'ri, eskirgan yoki qayta ishlatilgan).
    """
    from config import BOT_TOKEN

    fields = {k: str(v) for k, v in query.items() if k not in ("to",)}
    received = fields.pop("hash", "")
    if not BOT_TOKEN or not re.fullmatch(r"[0-9a-f]{64}", received) or "id" not in fields:
        return None
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    expected = hmac.new(hashlib.sha256(BOT_TOKEN.encode()).digest(), check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        auth_date, user_id = int(fields.get("auth_date", "0")), int(fields["id"])
    except ValueError:
        return None
    now = time.time()
    if auth_date <= 0 or now - auth_date > TG_LOGIN_TTL or auth_date > now + 60:
        return None
    for stale in [h for h, t in _SEEN_TG_LOGINS.items() if now - t > TG_LOGIN_TTL]:
        _SEEN_TG_LOGINS.pop(stale, None)
    if received in _SEEN_TG_LOGINS:        # bir xil havola ikkinchi marta ishlamaydi
        return None
    _SEEN_TG_LOGINS[received] = now
    return user_id


async def go_telegram(request: web.Request) -> web.StreamResponse:
    """Telegram «Login URL» tugmasi orqali kelgan mijoz: imzo tekshiriladi, sessiya ochiladi, kerakli joyga."""
    target = go_target(request.query.get("to", ""))
    telegram_id = telegram_login_user(request.query)
    if telegram_id is None or await Database.get_user(telegram_id) is None:
        raise web.HTTPFound(f"/go?to={url_quote(request.query.get('to', ''))}&bad=1")
    from database import web_accounts

    session = await web_accounts.create_session(telegram_id)
    await web_store.go_login_seen(telegram_id, request.query.get("hash", ""))
    response = web.HTTPFound(f"/go?to={url_quote(request.query.get('to', ''))}&done=1")
    await _switch_session(request, response, session)
    raise response


async def merge_offer(request: web.Request) -> web.Response:
    """Shu brauzerda avval Google akkaunti bilan kirilgan bo'lsa — uni birlashtirish taklifi."""
    from database import web_accounts

    telegram_id = await _require(request)
    prev_tid = await web_store.session_user(request.cookies.get(PREV_COOKIE, ""))
    if prev_tid is None or not web_accounts.is_web_only(prev_tid) or web_accounts.is_web_only(telegram_id):
        return web.json_response({"ok": True, "offer": None})
    identity = await web_accounts.identity_of(prev_tid) or {}
    user = await Database.get_user(prev_tid)
    return web.json_response({"ok": True, "offer": {"email": identity.get("email", ""),
                                                    "balance": int(getattr(user, "balance", 0) or 0)}})


async def merge_answer(request: web.Request) -> web.Response:
    """Mijoz javobi: «Ha» — Google akkaunti shu Telegram akkauntiga qo'shiladi; «Yo'q» — eski sessiya yopiladi."""
    from database import web_accounts

    telegram_id = await _require(request)
    data = await _json(request)
    prev = request.cookies.get(PREV_COOKIE, "")
    prev_tid = await web_store.session_user(prev)
    moved = 0
    if data.get("accept") and prev_tid is not None:
        try:
            moved = await web_accounts.merge(prev_tid, telegram_id)
        except web_accounts.MergeError as exc:
            return _error(str(exc), 409, "merge")
    if prev:
        await web_store.end_session(prev)
    response = web.json_response({"ok": True, "moved": moved})
    response.del_cookie(PREV_COOKIE, path="/")
    return response


async def auth_logout(request: web.Request) -> web.Response:
    await web_store.end_session(request.cookies.get(COOKIE, ""))
    await web_store.end_session(request.cookies.get(PREV_COOKIE, ""))
    response = web.json_response({"ok": True})
    response.del_cookie(COOKIE, path="/")
    response.del_cookie(PREV_COOKIE, path="/")
    return response


async def me(request: web.Request) -> web.Response:
    from database import web_accounts

    telegram_id = await _user_id(request)
    if telegram_id is None:
        return web.json_response({"ok": True, "user": None})
    user = await Database.get_user(telegram_id)
    if not user:
        return web.json_response({"ok": True, "user": None, "needs_bot": True})
    from database import free_trial

    identity = await web_accounts.identity_of(telegram_id)
    return web.json_response({"ok": True, "user": {
        "free_trial": free_trial.SITE_ENABLED and await free_trial.available(telegram_id),
        "id": telegram_id, "name": user.first_name or user.username or "Foydalanuvchi",
        "username": user.username or "", "balance": int(user.balance or 0),
        "language": web_accounts.user_language(user), "telegram": not web_accounts.is_web_only(telegram_id),
        "email": (identity or {}).get("email", "")}})


# ──────────────────────────────────────────────────────────────────── katalog va narx

# «Sahifani o'zgartirish» da chat ostida turadigan tayyor iltimoslar (bosilsa, yuboriladi).
REWRITE_PROMPTS = [
    {"icon": "📊", "text": "Sahifani doirasimon diagrammali qilib ber"},
    {"icon": "📈", "text": "Ustunli diagramma bilan ko'rsat"},
    {"icon": "🖼", "text": "Rasm va matn qo'yib ber"},
    {"icon": "🧩", "text": "Kartochkalar ko'rinishida qilib ber"},
    {"icon": "🪜", "text": "Qadamma-qadam jarayon ko'rinishida yoz"},
    {"icon": "⚖️", "text": "Ikki ustunli taqqoslash qilib ber"},
    {"icon": "⏳", "text": "Vaqt o'qi (xronologiya) ko'rinishida yoz"},
    {"icon": "🔢", "text": "Asosiy raqamlarni yirik ko'rsat"},
    {"icon": "✨", "text": "Qisqaroq va ta'sirliroq qilib ber"},
    {"icon": "📚", "text": "Ko'proq tafsilot va misol qo'sh"},
    {"icon": "💬", "text": "Mashhur iqtibos bilan boshla"},
]

# Tayyor ko'rsatmalar TAQDIMOT tilida: ruscha taqdimotga ruscha ko'rsatma ketadi (sayt tili boshqa bo'lsa ham).
_REWRITE_TEXTS = {
    "ru": ["Сделай слайд с круговой диаграммой", "Покажи столбчатой диаграммой", "Добавь изображение и текст",
           "Сделай в виде карточек", "Опиши как пошаговый процесс", "Сделай сравнение в две колонки",
           "Опиши в виде временной шкалы (хронологии)", "Покажи ключевые цифры крупно",
           "Сделай короче и выразительнее", "Добавь больше деталей и примеров", "Начни с известной цитаты"],
    "en": ["Turn the slide into a pie chart", "Show it with a bar chart", "Add an image and text",
           "Make it into cards", "Write it as a step-by-step process", "Make a two-column comparison",
           "Write it as a timeline (chronology)", "Show the key numbers large", "Make it shorter and more impactful",
           "Add more detail and examples", "Start with a famous quote"],
    "kk": ["Слайдты дөңгелек диаграммамен жаса", "Бағанды диаграммамен көрсет", "Сурет пен мәтін қос",
           "Карточкалар түрінде жаса", "Қадамдық процесс түрінде жаз", "Екі бағанды салыстыру жаса",
           "Уақыт осі (хронология) түрінде жаз", "Негізгі сандарды ірі көрсет", "Қысқарақ әрі әсерлірек жаса",
           "Көбірек мәлімет пен мысал қос", "Әйгілі дәйексөзбен баста"],
}
# Taqdimot yaratishdagi «AI ga taqdimot qanday bo'lishini tushuntiring» namunalari — ular ham taqdimot tilida.
_PREF_EXAMPLES = {
    "uz": ["Investorlar uchun ishonchli", "Ko'proq vizual", "Qisqa va ta'sirli", "Talabalar uchun sodda tilda",
           "Raqam va faktlar ko'proq"],
    "ru": ["Убедительно для инвесторов", "Больше визуала", "Кратко и ярко", "Простым языком для студентов",
           "Больше цифр и фактов"],
    "en": ["Convincing for investors", "More visual", "Short and impactful", "Simple language for students",
           "More numbers and facts"],
    "kk": ["Инвесторлар үшін сенімді", "Көбірек көрнекі", "Қысқа әрі әсерлі", "Студенттер үшін қарапайым тілде",
           "Көбірек сандар мен фактілер"],
}


def _by_language(uz: list, others: dict, wrap=None) -> dict:
    """{til: ro'yxat}: o'zbekchaning kirill va yangi alifbodagi shakli o'zbekchadan o'giriladi."""
    from services import uz_script
    wrap = wrap or (lambda items: items)
    out = {"uz": wrap(uz), "uz-cyrl": wrap([uz_script.to_cyrillic(t) for t in uz]),
           "uz-yangi": wrap([uz_script.to_latin_new(t) for t in uz])}
    out.update({lang: wrap(items) for lang, items in others.items()})
    return out


REWRITE_PROMPTS_BY_LANG = _by_language(
    [p["text"] for p in REWRITE_PROMPTS], _REWRITE_TEXTS,
    lambda texts: [{"icon": p["icon"], "text": t} for p, t in zip(REWRITE_PROMPTS, texts)])
PREF_EXAMPLES_BY_LANG = _by_language(_PREF_EXAMPLES["uz"], {k: v for k, v in _PREF_EXAMPLES.items() if k != "uz"})


def _rewrite_price() -> int:
    from config import SLIDE_REWRITE_PRICE
    return int(SLIDE_REWRITE_PRICE)


STYLE_NOTES = {"toza": "Yengil va ixcham", "jurnal": "Klassik va nafis", "blok": "Yorqin va kuchli",
               "kontur": "Aniq va texnik", "qorongu": "Zamonaviy va jasur"}


def _catalog() -> Dict:
    from database import free_trial
    from services.premium_presentation import pipeline, themes

    return {
        "bot": webapp.BOT_USERNAME or "Edufayl_bot",
        "kinds": [{"key": kind.key, "label": kind.label, "heavy": kind.heavy, "options": kind.options or {}}
                  for kind in (web_jobs.KINDS[key] for key in web_kinds.KINDS_ORDER if key in web_jobs.KINDS)],
        "languages": [{"key": "uz", "label": "O'zbek (lotin)"}, {"key": "uz-cyrl", "label": "Ўзбек (кирилл)"},
                      {"key": "uz-yangi", "label": "Özbek (yangi alifbo)"},
                      {"key": "ru", "label": "Русский"}, {"key": "en", "label": "English"},
                      {"key": "kk", "label": "Қазақша"}],
        "styles": [{"key": key, "label": label, "note": STYLE_NOTES[key]} for key, label in
                   (("toza", "Toza"), ("jurnal", "Jurnal"), ("blok", "Blok"), ("kontur", "Kontur"),
                    ("qorongu", "Qorong'u"))],
        "themes": [{"key": t.key, "label": t.name, "background": "#" + t.background, "accent": "#" + t.accent,
                    "heading": "#" + t.heading} for t in themes.choices()],
        # Taqdimot rangi (botdagi «🎨 Rang» bilan bir xil ro'yxat; tanlanmasa — mavzuga qarab).
        "colors": [{"key": t.key, "label": t.name, "accent": "#" + t.accent, "background": "#" + t.background}
                   for t in themes.choices() if t.key in web_kinds.COLOR_KEYS],
        "templates": [{"id": tid, "name": t["name"].get("uz", tid), "url": f"/api/template-image/{tid}"}
                      for tid, t in web_kinds._simple_templates().items()],
        # Slayd sonini mijoz o'zi belgilaydi (5–30): har son uchun narx.
        "premium_prices": [{"slides": n, "price": pipeline.price_for(n)}
                           for n in range(pipeline.MIN_SLIDES, pipeline.MAX_SLIDES + 1)],
        "rewrite": {"price": _rewrite_price(), "prompts": REWRITE_PROMPTS, "by_language": REWRITE_PROMPTS_BY_LANG},
        "pref_examples": PREF_EXAMPLES_BY_LANG,
        "premium_range": {"min": pipeline.MIN_SLIDES, "max": pipeline.MAX_SLIDES, "popular": [5, 8, 10, 12, 15, 20, 25, 30]},
        # Bepul sinov: har akkauntga bir marta, varaq soni qat'iy, rasmlar internetdan (kimda borligi — /me da `free_trial`).
        "free_trial": {"slides": free_trial.SLIDES, "photos": False} if free_trial.SITE_ENABLED else None,
    }


_CATALOG_CACHE: Dict[str, object] = {"at": 0.0, "data": None}
CATALOG_TTL = 30          # katalog hamma uchun bir xil: 30 soniya xotirada (har sahifa ochilishida qayta yig'ilmaydi)


async def catalog(request: web.Request) -> web.Response:
    if _CATALOG_CACHE["data"] is not None and time.monotonic() - float(_CATALOG_CACHE["at"]) < CATALOG_TTL:
        return web.json_response(_CATALOG_CACHE["data"], headers={"Cache-Control": "public, max-age=30"})
    data = await _catalog_full()
    _CATALOG_CACHE.update(at=time.monotonic(), data=data)
    return web.json_response(data, headers={"Cache-Control": "public, max-age=30"})


async def _catalog_full() -> Dict:
    # Botdagi kabi: yozuvlar animatsiyasi admin yoqqanda, «Rahmat» personaji admin o'chirmagan bo'lsa taklif qilinadi.
    from services.premium_presentation import slide_anim
    from services.thanks_anim import FEATURE as THANKS_FEATURE, catalog as thanks_catalog
    db = Database()
    extras = {"text_anim": bool(await db.get_feature_status(slide_anim.FEATURE, default=False)),
              "thanks": bool(thanks_catalog.available()) and bool(await db.get_feature_status(THANKS_FEATURE, default=True))}
    return {"ok": True, **_catalog(), **extras}


async def quote(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    data = await _json(request, _MAX_JOB_JSON)
    kind = web_jobs.KINDS.get(str(data.get("kind")))
    if not kind:
        return _error("Bunday xizmat yo'q", 404, "unknown_kind")
    try:
        params = kind.normalize(dict(data.get("params") or {}))
    except web_jobs.JobError as exc:
        return _error(str(exc), 400, exc.code)
    user = await Database.get_user(telegram_id)
    balance = int(getattr(user, "balance", 0) or 0)
    price = int(kind.price(params))
    return web.json_response({"ok": True, "price": price, "balance": balance, "enough": balance >= price,
                              "missing": max(price - balance, 0)})


async def suggest(request: web.Request) -> web.Response:
    """Mavzuga qarab til va rang tavsiyasi (bot ham shunday tavsiya qiladi)."""
    from services.premium_presentation import themes

    data = await _json(request)
    topic = str(data.get("topic") or "").strip()[:300]
    theme = themes.suggest(topic)
    language = web_kinds.detect_language(topic) if len(topic) >= 3 else ""
    return web.json_response({"ok": True, "language": language,
                              "theme": {"key": theme.key, "label": theme.name}})


async def three_d_check(request: web.Request) -> web.Response:
    """«🧊 3D taqdimot»: mavzu 3D ga mosmi — to'lovdan OLDIN, bepul (pul yechilmaydi). Natija bir soat eslab qolinadi
    va buyurtmada aynan shu qaror ishlatiladi. Kirmagan mehmon ham tekshira oladi (tezlik chegarasi IP bo'yicha)."""
    from services import three_d_gate, uz_script

    data = await _json(request)
    topic = " ".join(str(data.get("topic") or "").split())[:300]
    if len(topic) < 3:
        return _error("Mavzu kamida 3 ta belgidan iborat bo'lsin.", 400, "bad_request")
    language = str(data.get("language") or "")
    if language not in web_kinds.THREE_D_LANGUAGES:
        language = uz_script.base_language(web_kinds.detect_language(topic))
        if language not in web_kinds.THREE_D_LANGUAGES:
            language = "uz"
    hit = three_d_gate.cached(topic, language)
    if hit is None and (_limited(f"3dcheck:{_ip(request)}", 8, 60) or _limited(f"3dcheck-h:{_ip(request)}", 60, 3600)):
        return _error("Juda tez-tez tekshirildi. Bir daqiqa kuting.", 429, "rate")
    try:
        result = hit if hit is not None else await three_d_gate.check(topic, language)
    except Exception:
        log.exception("3D tekshiruv ishlamadi")
        return _error("Tekshirib bo'lmadi. Birozdan keyin qayta urinib ko'ring.", 503, "check_failed")
    return web.json_response({"ok": True, "topic": topic, "language": language, "result": three_d_gate.public(result)},
                             headers={"Cache-Control": "no-store"})


async def three_d_models(request: web.Request) -> web.Response:
    """«🧩 Modellarni o'zim tanlayman»: katalogdan sahifalab (fan, bo'lim, qidiruv). Bepul, AI chaqirilmaydi —
    mavzuga mos modellar (tekshiruv natijasi, bir soat eslab qolingan) boshida turadi."""
    from services import three_d_gate
    from services.kat3d import tanlov

    if _limited(f"3dmodels:{_ip(request)}", 90, 60):
        return _error("Juda tez-tez so'raldi. Bir daqiqa kuting.", 429, "rate")
    q = request.query
    topic = " ".join(str(q.get("topic") or "").split())[:300]
    language = str(q.get("language") or "")
    suggested: list = []
    if len(topic) >= 3:
        if language not in web_kinds.THREE_D_LANGUAGES:
            language = "uz"
        hit = three_d_gate.cached(topic, language)
        if hit and hit.get("mode") == "catalog":
            suggested = list(hit.get("ids") or [])
    try:
        offset = int(q.get("offset") or 0)
    except ValueError:
        offset = 0
    page = await asyncio.to_thread(tanlov.royxat, str(q.get("fan") or "")[:40], str(q.get("kat") or "")[:120],
                                   str(q.get("q") or "")[:80], offset, suggested, tanlov.PAGE, topic)
    page["topic_fans"] = tanlov.mavzu_fanlari(suggested)
    page["suggested"] = suggested[:tanlov.MAX_MODELS]
    page["max"], page["min"] = tanlov.MAX_MODELS, tanlov.MIN_MODELS
    ids = [i for i in str(q.get("ids") or "").split(",") if i][:tanlov.MAX_MODELS]
    if ids:
        page["chosen"] = tanlov.kartalar(ids)
    return web.json_response({"ok": True, **page}, headers={"Cache-Control": "no-store"})


async def three_d_model_preview(request: web.Request) -> web.StreamResponse:
    """Katalogdagi 3D modelning rasmi (tekshiruv natijasida mijozga «shu modellar bo'ladi» deb ko'rsatiladi)."""
    from services import katalog3d

    model_id = request.match_info["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,80}", model_id) or model_id not in katalog3d.katalog():
        return web.Response(status=404)
    path = katalog3d.preview_yoli(model_id)
    if not path:
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=86400", "Content-Type": "image/jpeg"})


SOURCE_EXTS = (".pdf", ".docx", ".pptx")
SOURCE_MAX_BYTES = 10 * 1024 * 1024


async def source(request: web.Request) -> web.Response:
    """Mijoz manbasi: fayl (PDF/DOCX/PPTX) yoki sayt havolalari → matn (bot bilan bir xil o'qish)."""
    import tempfile

    from services import document_source
    from services.project_work import source as source_module

    telegram_id = await _require(request)
    if _limited(f"source:{telegram_id}", 8, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    try:
        if (request.content_type or "").startswith("multipart/"):
            reader = await request.multipart()
            part = await reader.next()
            name = (getattr(part, "filename", "") or "").strip()
            if part is None or part.name != "file" or not name.lower().endswith(SOURCE_EXTS):
                return _error("PDF, DOCX yoki PPTX fayl yuboring.", 415, "type")
            folder = tempfile.mkdtemp(prefix="websrc_")
            path = os.path.join(folder, "source" + os.path.splitext(name.lower())[1])
            try:
                size = 0
                with open(path, "wb") as handle:
                    while True:
                        chunk = await part.read_chunk(256 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > SOURCE_MAX_BYTES:
                            return _error("Fayl 10 MB dan katta.", 413, "too_big")
                        handle.write(chunk)
                material = await source_module.from_file(path, name)
            finally:
                import shutil
                shutil.rmtree(folder, ignore_errors=True)
        else:
            data = await _json(request)
            from services.url_book_service import extract_urls_from_text, validate_url
            urls = [u for u in extract_urls_from_text(str(data.get("urls") or "")[:2000]) if validate_url(u)[0]]
            if not urls:
                return _error("To'g'ri sayt havolasini kiriting (https://...).", 400, "urls")
            material = await source_module.from_urls(urls[:5])
    except document_source.SourceTooLarge:
        return _error("Fayl 10 MB dan katta.", 413, "too_big")
    except document_source.SourceUnreadable:
        return _error("Fayldan yetarli matn o'qib bo'lmadi. Matnli PDF yoki DOCX yuboring.", 422, "unreadable")
    except web.HTTPException:
        raise
    except Exception as exc:
        log.warning("Manba o'qilmadi: %s", exc)
        return _error("Manbadan matn olib bo'lmadi. Boshqa fayl yoki havola sinab ko'ring.", 422, "source")
    return web.json_response({"ok": True, "kind": material.kind, "label": material.label,
                              "words": len(material.text.split()), "text": material.text})


# ───────────────────────────────────────────────────────────────────────── ishlar

async def jobs_create(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    if _limited(f"job:{telegram_id}", 6, 60):
        return _error("Juda tez-tez buyurtma. Bir daqiqa kuting.", 429, "rate")
    data = await _json(request, _MAX_JOB_JSON)
    try:
        job = await web_jobs.submit(telegram_id, str(data.get("kind")), dict(data.get("params") or {}))
    except web_jobs.JobError as exc:
        status = 402 if exc.code == "no_balance" else 409 if exc.code in ("busy", "trial_used") else 400
        return _error(str(exc), status, exc.code)
    if str(data.get("kind")) != "slide_rewrite":     # mijoz o'zi buyurtma berdi — kutayotgani va qoralamasi kerak emas
        await web_store.clear_pending(telegram_id)
        await web_store.clear_draft(telegram_id)
    user = await Database.get_user(telegram_id)
    return web.json_response({"ok": True, "job": job, "balance": int(getattr(user, "balance", 0) or 0)})


# ───────────────────────────────────── to'lovni kutayotgan buyurtma va chala buyurtma qoralamasi

async def pending_create(request: web.Request) -> web.Response:
    """Balans yetmaydi: buyurtma saqlanadi va to'lov tushishi bilan o'zi boshlanadi (web_jobs.start_pending)."""
    telegram_id = await _require(request)
    if _limited(f"pending:{telegram_id}", 10, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    data = await _json(request, _MAX_JOB_JSON)
    kind = web_jobs.KINDS.get(str(data.get("kind")))
    if not kind or kind.key == "slide_rewrite":
        return _error("Bunday xizmat yo'q", 404, "unknown_kind")
    raw = dict(data.get("params") or {})
    if raw.get("trial"):
        return _error("Bepul sinov to'lov talab qilmaydi.", 400, "trial")
    try:
        params = kind.normalize(dict(raw))
    except web_jobs.JobError as exc:
        return _error(str(exc), 400, exc.code)
    price = int(kind.price(params))
    user = await Database.get_user(telegram_id)
    balance = int(getattr(user, "balance", 0) or 0)
    if balance >= price:
        return web.json_response({"ok": True, "enough": True, "price": price, "balance": balance})
    await web_store.set_pending(telegram_id, kind.key, kind.title(params)[:200], raw, price)
    from services.receipts import web as receipt_web
    missing = max(price - balance, receipt_web.MIN_AMOUNT)
    return web.json_response({"ok": True, "enough": False, "price": price, "balance": balance, "missing": missing})


async def pending_get(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    row = await web_store.get_pending(telegram_id)
    if not row:
        return web.json_response({"ok": True, "pending": None})
    job_id = row.get("job_id")
    if job_id and job_id != "starting":
        job = await web_store.get_job(job_id, telegram_id)
        await web_store.clear_pending(telegram_id)        # mijozga bir marta ko'rsatiladi
        return web.json_response({"ok": True, "pending": None, "started": web_jobs.public(job) if job else None})
    user = await Database.get_user(telegram_id)
    balance = int(getattr(user, "balance", 0) or 0)
    from services.receipts import web as receipt_web
    return web.json_response({"ok": True, "pending": {
        "kind": row["kind"], "title": row["title"], "price": int(row["price"]), "starting": job_id == "starting",
        "missing": max(int(row["price"]) - balance, receipt_web.MIN_AMOUNT) if balance < int(row["price"]) else 0}})


async def pending_delete(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    await web_store.clear_pending(telegram_id)
    return web.json_response({"ok": True})


_MAX_DRAFT_JSON = 200 * 1024


async def draft_get(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    draft = await web_store.get_draft(telegram_id)
    return web.json_response({"ok": True, "draft": draft})


async def draft_put(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    if _limited(f"draft:{telegram_id}", 40, 60):
        return _error("Juda tez-tez", 429, "rate")
    data = await _json(request, _MAX_DRAFT_JSON)
    draft = data.get("draft")
    if not isinstance(draft, dict):
        return _error("Qoralama kerak", 400, "bad_draft")
    if not str(draft.get("topic") or "").strip():
        await web_store.clear_draft(telegram_id)
    else:
        await web_store.save_draft(telegram_id, draft)
    return web.json_response({"ok": True})


# ─────────────────────────────────────────── do'kon: tayyor ishni saytda sotib olish (sayt rejimi)

_STORE_CODE = re.compile(r"^[A-Z0-9]{8}$")


async def _store_item(request: web.Request):
    code = str(request.match_info.get("code") or "").upper()
    item = await Database.get_store_item(code) if _STORE_CODE.match(code) else None
    if not item:
        raise web.HTTPNotFound(text='{"ok": false, "error": "Bu ish topilmadi — katalogdan olib tashlangan bo\'lishi mumkin.", '
                                    '"code": "not_found"}', content_type="application/json")
    return item


async def store_info(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    item = await _store_item(request)
    user = await Database.get_user(telegram_id)
    from config import work_label
    return web.json_response({"ok": True, "item": {
        "code": item["public_code"], "title": item["title"], "price": int(item["price"] or 0),
        "kind": work_label(item.get("work_type") or ""), "pages": int(item.get("slide_count") or 0),
        "file_type": item.get("file_type") or "pptx"},
        "owned": await Database.has_bought_store_item(telegram_id, item["id"]),
        "balance": int(getattr(user, "balance", 0) or 0)})


async def _store_file(item: dict) -> Optional[str]:
    """Faylni Telegram omboridan serverga yuklab oladi (saytdan yuklab olish uchun). 20 MB dan katta — None."""
    bot = webapp.BOT
    if bot is None:
        return None
    os.makedirs(web_jobs.RESULTS_DIR, exist_ok=True)
    ext = "." + (item.get("file_type") or "pptx").lower().strip(".")
    path = os.path.join(web_jobs.RESULTS_DIR, f"store_{item['public_code']}_{int(time.time())}{ext}")
    try:
        file = await bot.get_file(item["file_id"])
        await bot.download_file(file.file_path, destination=path)
        return path
    except Exception as exc:
        log.warning("Do'kon fayli serverga olinmadi (%s): %s", item["public_code"], exc)
        return None


async def store_buy(request: web.Request) -> web.Response:
    """Balansdan sotib olish: fayl «Hujjatlarim» ga tushadi va mijozning botiga yuboriladi."""
    import uuid
    from database import web_accounts

    telegram_id = await _require(request)
    if _limited(f"storebuy:{telegram_id}", 10, 60):
        return _error("Juda tez-tez. Bir daqiqa kuting.", 429, "rate")
    item = await _store_item(request)
    price = int(item["price"] or 0)
    owned = await Database.has_bought_store_item(telegram_id, item["id"])
    if not owned and not await Database.charge_balance(telegram_id, price):
        user = await Database.get_user(telegram_id)
        balance = int(getattr(user, "balance", 0) or 0)
        from services.receipts import web as receipt_web
        return web.json_response({"ok": False, "code": "no_balance", "error": "Balans yetmaydi.",
                                  "missing": max(price - balance, receipt_web.MIN_AMOUNT)}, status=402)
    path = await _store_file(item)
    sent = False
    if not web_accounts.is_web_only(telegram_id) and webapp.BOT is not None:
        try:
            await webapp.BOT.send_document(telegram_id, item["file_id"], caption=f"📊 {item['title']}"[:1000])
            sent = True
        except Exception as exc:
            log.info("Do'kon fayli botga yuborilmadi (%s): %s", telegram_id, exc)
    if not path and not sent:
        if not owned:
            await Database.update_user_balance(telegram_id, price)       # yetkazilmadi — pul qaytadi
        return _error("Faylni berib bo'lmadi, pul hisobingizga qaytarildi. Birozdan keyin qayta urinib ko'ring.",
                      500, "deliver")
    if not owned:
        await Database.record_store_sale(item["id"], telegram_id, price)
    job_id = uuid.uuid4().hex
    ext = os.path.splitext(path or "")[1] or "." + (item.get("file_type") or "pptx")
    name = re.sub(r"[^\w-]+", "_", item["title"])[:40].strip("_") + ext
    await web_store.create_job(job_id, telegram_id, "store_item", item["title"][:200], {}, 0 if owned else price,
                               charged=False)
    await web_store.update_job(job_id, status="done", stage="done", progress=100, result_path=path,
                               result_name=name, finished_at=time.time(), tg_sent=1 if sent else -1)
    user = await Database.get_user(telegram_id)
    return web.json_response({"ok": True, "job_id": job_id, "file": bool(path), "telegram": sent,
                              "balance": int(getattr(user, "balance", 0) or 0)})


async def jobs_list(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    jobs = [job for job in await web_store.list_jobs(telegram_id, 40) if job["kind"] != "slide_rewrite"][:30]
    from services import web_archive
    return web.json_response({"ok": True, "jobs": [web_jobs.public(job) for job in jobs],
                              "ttl_hours": web_store.JOB_TTL_HOURS,
                              "ttl_days": (web_store.ARCHIVE_TTL_HOURS if web_archive.enabled()
                                           else web_store.JOB_TTL_HOURS) // 24})


async def jobs_get(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    job = await web_store.get_job(request.match_info["id"], telegram_id)
    if not job:
        return _error("Topilmadi", 404, "not_found")
    user = await Database.get_user(telegram_id)
    return web.json_response({"ok": True, "job": web_jobs.public(job),
                              "balance": int(getattr(user, "balance", 0) or 0)})


_bg: set = set()


async def _fresh_pptx(job: Dict, path: str) -> None:
    """Qo'lda tahrirdan keyin PPTX hali yig'ilmagan bo'lsa — hozir yig'adi."""
    if job["kind"] != "premium_presentation":
        return
    from services import web_decks
    deck = web_decks.load(job["id"])
    if deck and deck.get("pptx_stale"):
        try:
            await web_decks.ensure_pptx(job["id"], path)
        except Exception as exc:
            log.warning("PPTX yuklashdan oldin yig'ilmadi (%s): %s", job["id"], exc)


async def jobs_telegram(request: web.Request) -> web.Response:
    """«📩 Telegramga yuborish»: tayyor faylni mijozning botiga (qayta) yuboradi — avtomatik yuborish yetmagan
    bo'lsa (bot bloklangan edi, Telegram keyin ulandi, xato) mijoz o'zi qayta oladi."""
    from database import web_accounts
    telegram_id = await _require(request)
    job = await web_store.get_job(request.match_info["id"], telegram_id)
    path = (job or {}).get("result_path") or ""
    if not job or job["status"] != "done" or not (os.path.exists(path) or job.get("vault_file_id")):
        return _error("Fayl topilmadi yoki muddati o'tgan", 404, "not_found")
    if web_accounts.is_web_only(telegram_id):
        return _error("Telegram ulanmagan. «Profil» bo'limida «Telegramni ulash» tugmasini bosing.", 400, "no_telegram")
    if webapp.BOT is None:
        return _error("Bot hali ishga tushmoqda, birozdan keyin urining.", 503, "bot")
    if _limited(f"tgsend:{telegram_id}", 3, 60):
        return _error("Juda tez-tez bosildi. Bir daqiqa kuting.", 429, "rate")
    await _fresh_pptx(job, path)
    status = await web_jobs.send_current(job, telegram_id, force=True)
    job = await web_store.get_job(job["id"], telegram_id)
    if status < 0:
        return _error("Telegramga yuborib bo'lmadi. Botni ochib, «Start» bosing, keyin qayta urining.", 502, "tg_failed")
    return web.json_response({"ok": True, "job": web_jobs.public(job)})


_NOFILE = {
    "login": ("🔐", "Avval kiring", "Faylni yuklab olish uchun akkauntingizga kiring — fayl «Hujjatlarim» bo‘limida turadi."),
    "gone": ("📁", "Bu fayl endi mavjud emas",
             "Saqlash muddati tugagan yoki buyurtma o‘chirilgan. Tayyor fayllar «Hujjatlarim» da 30 kun turadi."),
    "not_ready": ("⏳", "Fayl hali tayyor emas", "Tayyor bo‘lgach «Hujjatlarim» da ko‘rinadi va Telegramga ham keladi."),
    "telegram": ("📩", "Fayl Telegram orqali beriladi",
                 "Fayl katta — uni saytdan ochib bo‘lmaydi. Tugmani bosing, fayl Telegram chatingizga keladi."),
    "sent": ("📩", "Fayl Telegram chatingizda",
             "Bu fayl serverda saqlanmagan, lekin avval Telegram chatingizga yuborilgan — o‘sha yerdan oching."),
    "lost": ("😔", "Fayl saqlanmay qolgan", "Kechirasiz, bu fayl serverda topilmadi. Yordam kerak bo‘lsa, adminga yozing:"),
}


def _nofile_page(request: web.Request, reason: str, job: Optional[dict] = None) -> web.StreamResponse:
    """Fayl yo'q: brauzerda — tushunarli sahifa (xom JSON emas), API so'rovida — avvalgidek JSON."""
    status = 401 if reason == "login" else 404
    if "text/html" not in (request.headers.get("Accept") or ""):
        return _error("Fayl topilmadi yoki muddati o'tgan", status, "auth" if reason == "login" else "not_found")
    import html as _h
    from config import ADMIN_CONTACT
    icon, title, text = _NOFILE.get(reason, _NOFILE["gone"])
    parts = [f'<div class="nf-ic">{icon}</div><h2>{_h.escape(title)}</h2><p>{_h.escape(text)}</p>']
    if reason == "lost":
        parts.append(f'<p><b>{_h.escape(ADMIN_CONTACT)}</b></p>')
    if reason == "telegram" and job:
        parts.append(f'<button type="button" class="btn" data-tg-send="{_h.escape(job["id"])}">📩 Telegramga yuborish</button>'
                     '<div class="nf-out" id="nf-out"></div>')
    if reason == "sent":
        parts.append(f'<a class="btn" href="https://t.me/{_h.escape(webapp.BOT_USERNAME or "Edufayl_bot")}">Botni ochish</a>')
    if reason == "login":
        parts.append('<a class="btn" href="/app#/docs">Kirish</a>')
    else:
        parts.append('<a class="btn out" href="/app#/docs">Hujjatlarim</a>')
    if reason in ("gone", "lost"):
        parts.append('<a class="btn ghost" href="/#yaratish">Yangi taqdimot yaratish</a>')
    page = versioned_html("nofile.html").replace("<!--BODY-->", "".join(parts))
    return web.Response(text=page, status=status, content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-store"})


async def jobs_file(request: web.Request) -> web.StreamResponse:
    from services import web_archive
    telegram_id = await _user_id(request)
    if telegram_id is None:
        return _nofile_page(request, "login")
    job = await web_store.get_job(request.match_info["id"], telegram_id)
    if not job:
        return _nofile_page(request, "gone")
    if job["status"] != "done":
        return _nofile_page(request, "not_ready" if job["status"] in ("queued", "running") else "gone", job)
    path = job.get("result_path") or os.path.join(web_jobs.RESULTS_DIR, f"{job['id']}.pptx")
    if not os.path.exists(path) and job.get("vault_file_id"):
        # Serverdagi nusxa o'chgan (3 kundan eski yoki server tozalangan) — yopiq guruhdagi ombordan qaytariladi.
        if not await web_archive.fetch(job, path):
            return _nofile_page(request, "telegram", job)
        if not job.get("result_path"):
            await web_store.update_job(job["id"], result_path=path)
    if not os.path.exists(path):
        return _nofile_page(request, "sent" if int(job.get("tg_sent") or 0) > 0 else "lost", job)
    name = job.get("result_name") or os.path.basename(path)
    await _fresh_pptx(job, path)
    # Telegram orqali kirgan mijozga fayl har safar botga ham boradi. Fonda: yuklab olish kutib qolmaydi. Vazifa
    # `_bg` da saqlanadi — havolasiz vazifani Python yarim yo'lda o'chirib yuborishi mumkin.
    task = asyncio.ensure_future(web_jobs.send_current(job, telegram_id))
    _bg.add(task)
    task.add_done_callback(lambda t: (_bg.discard(t), t.cancelled() or t.exception()))
    return web.FileResponse(path, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{url_quote(name)}",
        "Cache-Control": "private, no-store"})


# ───────────────────────────────────────────────── taqdimotni ko'rish va sahifani qayta yozish

async def _own_deck(request: web.Request):
    """(telegram_id, buyurtma, taqdimot) — faqat egasiga va faqat tayyor zamonaviy taqdimotga."""
    from services import web_decks

    telegram_id = await _require(request)
    job_id = request.match_info["id"]
    job = await web_store.get_job(job_id, telegram_id)
    if not job or job["kind"] not in ("premium_presentation", "simple_presentation", "presentation_3d", "global3d_new"):
        raise web.HTTPNotFound(text='{"ok": false, "error": "Topilmadi", "code": "not_found"}',
                               content_type="application/json")
    deck = web_decks.load(job_id) if job["status"] == "done" else None
    return telegram_id, job, deck


async def _active_rewrite(telegram_id: int, parent: str) -> Optional[dict]:
    for row in await web_store.list_jobs(telegram_id, 20):
        if row["kind"] != "slide_rewrite" or row["status"] not in ("queued", "running"):
            continue
        try:
            if json.loads(row.get("params") or "{}").get("parent") == parent:
                return row
        except ValueError:
            continue
    return None


async def deck_info(request: web.Request) -> web.Response:
    from services import web_decks

    telegram_id, job, deck = await _own_deck(request)
    if not deck:
        return web.json_response({"ok": True, "available": False, "status": job["status"]})
    busy = await _active_rewrite(telegram_id, job["id"])
    return web.json_response({"ok": True, "available": True, "status": job["status"],
                              "deck": web_decks.public(job["id"], deck), "price": _rewrite_price(),
                              "busy": busy["id"] if busy else None,
                              "file_name": job.get("result_name") or "",
                              "expires_at": web_store.expires_at(job)})


async def deck_slide(request: web.Request) -> web.StreamResponse:
    from services import web_decks

    _, job, deck = await _own_deck(request)
    try:
        number = int(request.match_info["n"])
    except ValueError:
        return web.Response(status=404)
    path = web_decks.preview_path(job["id"], number) if deck and 1 <= number <= web_decks.count(deck) else ""
    if not path or not os.path.exists(path):
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


async def deck_rewrite(request: web.Request) -> web.Response:
    """Tanlangan sahifani AI ga qayta yozdirish (pulli: har urinish uchun SLIDE_REWRITE_PRICE)."""
    telegram_id, job, deck = await _own_deck(request)
    if not deck:
        return _error("Bu taqdimotni qayta yozib bo'lmaydi (yangi buyurtmalarda ishlaydi).", 404, "no_deck")
    if deck.get("view_only"):
        return _error("Sahifani AI ga qayta yozdirish «Zamonaviy taqdimot» da mavjud.", 400, "view_only")
    data = await _json(request)
    try:
        index = int(data.get("index")) - 1
    except (TypeError, ValueError):
        return _error("Sahifani tanlang.", 400, "bad_request")
    pages = len(deck["pages"])
    if not 0 <= index < pages:
        return _error("Bunday sahifa yo'q.", 400, "bad_request")
    if index == 1 and pages > 3:
        return _error("Reja sahifasi boshqa sahifalar sarlavhalaridan o'zi yig'iladi. "
                      "Kerakli sahifani o'zgartiring — reja o'zi yangilanadi.", 400, "plan_slide")
    if _limited(f"rewrite:{telegram_id}", 10, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    if await _active_rewrite(telegram_id, job["id"]):
        return _error("Avvalgi o'zgartirish tugashini kuting.", 409, "busy")
    try:
        row = await web_jobs.submit(telegram_id, "slide_rewrite", {
            "parent": job["id"], "index": index, "instruction": str(data.get("instruction") or "")})
    except web_jobs.JobError as exc:
        status = 402 if exc.code == "no_balance" else 409 if exc.code == "busy" else 400
        return _error(str(exc), status, exc.code)
    user = await Database.get_user(telegram_id)
    return web.json_response({"ok": True, "job": row, "balance": int(getattr(user, "balance", 0) or 0)})


async def deck_texts(request: web.Request) -> web.Response:
    """3D / Klassik taqdimot: sahifadagi tahrirlanadigan matnlar (PPTX ning o'zidan)."""
    from services import pptx_text_edit

    _, job, deck = await _own_deck(request)
    path = job.get("result_path") or ""
    if not deck or not deck.get("pptx_text") or not path or not os.path.exists(path):
        return _error("Bu taqdimotni tahrirlab bo'lmaydi.", 404, "no_deck")
    try:
        items = await asyncio.to_thread(pptx_text_edit.slide_texts, path, int(request.match_info["n"]))
    except (ValueError, pptx_text_edit.TextEditError) as exc:
        return _error(str(exc) or "Bunday sahifa yo'q.", 404, "not_found")
    return web.json_response({"ok": True, "version": int(deck.get("version") or 1), "items": items},
                             headers={"Cache-Control": "private, no-store"})


async def deck_texts_save(request: web.Request) -> web.Response:
    """3D / Klassik taqdimot: matnni saqlash (bepul) — PPTX yangilanadi, sahifa rasmlari qayta chiziladi."""
    from services import pptx_text_edit, web_decks

    telegram_id, job, deck = await _own_deck(request)
    path = job.get("result_path") or ""
    if not deck or not deck.get("pptx_text") or not path or not os.path.exists(path):
        return _error("Bu taqdimotni tahrirlab bo'lmaydi.", 404, "no_deck")
    if _limited(f"pptxtext:{telegram_id}", 20, 60):
        return _error("Juda tez-tez saqlandi. Bir daqiqa kuting.", 429, "rate")
    data = await _json(request)
    items = data.get("items")
    if not isinstance(items, list) or len(items) > 60:
        return _error("O'zgarish yo'q.", 400, "bad_request")
    try:
        deck = await web_decks.pptx_text(job["id"], path, int(request.match_info["n"]), int(data.get("version") or 0), items)
    except (ValueError, pptx_text_edit.TextEditError) as exc:
        return _error(str(exc) or "Saqlab bo'lmadi.", 409, "edit")
    except Exception:
        log.exception("3D/Klassik taqdimot matni saqlanmadi (%s)", job["id"])
        return _error("Saqlab bo'lmadi. Birozdan keyin qayta urinib ko'ring.", 500, "edit")
    if job.get("kind") == "presentation_3d":
        from services import g3d_share              # «▶️ 3D ko'rish» havolasi ham yangi matnni ko'rsatsin
        g3d_share.schedule(job["id"])
    return web.json_response({"ok": True, "deck": web_decks.public(job["id"], deck)})


async def deck_page(request: web.Request) -> web.Response:
    """Qo'lda tahrirlash uchun sahifaning o'zi (HTML), tahrirlanadigan bloklar qoidasi va diagrammalari."""
    from services.premium_presentation import manual_edit

    _, job, deck = await _own_deck(request)
    if not deck or deck.get("view_only"):
        return _error("Bu taqdimotni tahrirlab bo'lmaydi.", 404, "no_deck")
    try:
        index = int(request.match_info["n"]) - 1
    except ValueError:
        index = -1
    if not 0 <= index < len(deck["pages"]):
        return _error("Bunday sahifa yo'q.", 404, "not_found")
    info = manual_edit.text_info(deck, index)
    return web.json_response({"ok": True, "version": int(deck.get("version") or 1), "html": info["html"],
                              "selector": info["selector"], "locked": info["locked"],
                              "charts": manual_edit.charts(deck, index)},
                             headers={"Cache-Control": "private, no-store"})


async def deck_edit(request: web.Request) -> web.Response:
    """Qo'lda tahrirlash — bepul: matn (`text`), diagramma raqamlari (`chart`), sahifalar tartibi (`order`)."""
    from services import web_decks
    from services.premium_presentation import manual_edit

    telegram_id, job, deck = await _own_deck(request)
    if not deck or deck.get("view_only"):
        return _error("Bu taqdimotni tahrirlab bo'lmaydi.", 404, "no_deck")
    data = await _json(request, _MAX_JOB_JSON)
    if _limited(f"manual:{telegram_id}", 30, 60):
        return _error("Juda tez-tez saqlandi. Bir daqiqa kuting.", 429, "rate")
    if await _active_rewrite(telegram_id, job["id"]):
        return _error("AI sahifani o'zgartirib bo'lishini kuting.", 409, "busy")
    op = str(data.get("op") or "")
    kw = {}
    try:
        if op in ("text", "chart"):
            kw["index"] = int(data.get("n")) - 1
        if op == "text":
            edits = data.get("edits")
            if not isinstance(edits, list):
                return _error("O'zgarish yo'q.", 400, "bad_request")
            kw.update(edits=edits, count=int(data.get("count")))
        elif op == "chart":
            if not isinstance(data.get("chart"), dict):
                return _error("Diagramma ma'lumoti yo'q.", 400, "bad_request")
            kw.update(k=int(data.get("k") or 0), spec=data["chart"])
        elif op == "order":
            if not isinstance(data.get("order"), list):
                return _error("Tartib noto'g'ri.", 400, "bad_request")
            kw["order"] = [int(x) - 1 for x in data["order"]]
        else:
            return _error("Noma'lum amal.", 400, "bad_request")
        version = int(data.get("version") or 0)
    except (TypeError, ValueError):
        return _error("Noto'g'ri so'rov.", 400, "bad_request")
    try:
        fresh = await web_decks.manual(job["id"], job.get("result_path") or "", op, version, **kw)
    except manual_edit.ManualEditError as exc:
        return _error(str(exc), 409 if "boshqa joyda" in str(exc) else 400, "manual")
    except Exception as exc:
        log.exception("Qo'lda tahrirlash bajarilmadi (%s): %s", job["id"], exc)
        return _error("Saqlab bo'lmadi. Qayta urinib ko'ring.", 500, "failed")
    return web.json_response({"ok": True, "deck": web_decks.public(job["id"], fresh)})


# ──────────────────────────────────────────────────────────────────────── hamyon

async def wallet(request: web.Request) -> web.Response:
    from services import click_pay, payme_pay, uzum_pay
    from services.receipts import web as receipt_web

    telegram_id = await _require(request)
    user = await Database.get_user(telegram_id)
    if not user:
        return _error("Avval botda /start bosing.", 409, "no_user")
    history = await Database.get_recent_payments(user.id, 10)
    return web.json_response({
        "ok": True, "balance": int(user.balance or 0), "methods": receipt_web.methods(
            click_on=await click_pay.available(), payme_on=await payme_pay.available(),
            uzum_on=await uzum_pay.available(), card_on=await receipt_web.card_available()),
        "presets": list(receipt_web.PRESETS), "min": receipt_web.MIN_AMOUNT, "max": receipt_web.MAX_AMOUNT,
        "history": [{"id": row["id"], "amount": int(row["amount"] or 0), "status": row["status"],
                     "created_at": str(row["created_at"])[:16]} for row in history]})


# Chek tekshiruvi (AI o'qishi, adminga yuborish) ba'zan 30–100+ soniya oladi. Sayt Cloudflare orqasida: 100 soniyadan
# uzun so'rov 524 (HTML sahifa) bilan uziladi, telefonda esa mijoz boshqa ilovaga o'tsa ulanish uziladi — ikkalasida
# ham mijoz «Aloqa yo'q» ko'rardi, chek esa serverda tekshirilishda davom etardi. Endi tekshiruv alohida vazifada
# ishlaydi: javob RECEIPT_WAIT soniyada tayyor bo'lsa — darhol, bo'lmasa {checking, check} qaytadi va sahifa
# `GET /wallet/receipt/{check}` bilan natijani so'raydi. Bir xil `nonce` bilan qayta yuborilgan forma (uzilgan
# ulanishdan keyin sahifa o'zi qayta yuboradi) yangi tekshiruv boshlamaydi — o'sha vazifaga ulanadi.
RECEIPT_WAIT = 20
_RECEIPT_KEEP = 30 * 60
_receipt_checks: Dict[str, dict] = {}


def _receipt_gc() -> None:
    old = time.monotonic() - _RECEIPT_KEEP
    for key in [k for k, v in _receipt_checks.items() if v["at"] < old and v["task"].done()]:
        _receipt_checks.pop(key, None)


async def _receipt_answer(telegram_id: int, key: str) -> web.Response:
    item = _receipt_checks.get(key)
    if not item or item["tg"] != telegram_id:
        return _error("Chek tekshiruvi topilmadi. Chekni qayta yuboring.", 404, "gone")
    task = item["task"]
    if not task.done():
        await asyncio.wait({task}, timeout=RECEIPT_WAIT)        # vazifa bekor qilinmaydi
    if not task.done():
        return web.json_response({"ok": True, "checking": True, "check": key})
    try:
        result = task.result()
    except ValueError as exc:
        return _error(str(exc), 400, "invalid")
    except Exception as exc:
        log.error("Sayt chekini tekshirishda xato (%s): %s", telegram_id, exc, exc_info=exc)
        return _error("Chekni tekshirib bo'lmadi. Birozdan keyin qayta urining.", 500, "error")
    user = await Database.get_user(telegram_id)
    return web.json_response({"ok": True, **result, "balance": int(getattr(user, "balance", 0) or 0)})


async def wallet_receipt_status(request: web.Request) -> web.Response:
    telegram_id = await _require(request)
    return await _receipt_answer(telegram_id, str(request.match_info.get("check", ""))[:80])


async def wallet_receipt(request: web.Request) -> web.Response:
    """Chek yuklash: multipart (amount, file, nonce). Bot bilan bir xil tekshiruv (yuqoridagi izohga qarang)."""
    from services.receipts import web as receipt_web

    telegram_id = await _require(request)
    if _limited(f"receipt:{telegram_id}", 5, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    if webapp.BOT is None:
        return _error("Bot hali ishga tushmoqda, birozdan keyin urining.", 503, "bot")
    if not await receipt_web.card_available():          # admin kartaga to'lovni vaqtincha o'chirgan
        return _error(receipt_web.CARD_OFF_TEXT, 409, "card_off")
    amount, started, data, filename, mime, nonce = None, "", b"", "", "", ""
    try:
        reader = await request.multipart()
        async for part in reader:
            if part.name == "file":
                if data:
                    return _error("Faqat bitta chek faylini yuboring.", 400, "many_files")
                filename, mime = part.filename or "", part.headers.get("Content-Type", "")
                chunks, size = [], 0
                while True:
                    chunk = await part.read_chunk(256 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > receipt_web.MAX_FILE:
                        return _error(f"Fayl {receipt_web.MAX_MB} MB dan katta.", 413, "too_big")
                    chunks.append(chunk)
                data = b"".join(chunks)
            elif part.name in ("amount", "started", "nonce"):
                value = (await part.text())[:40]
                if part.name == "amount":
                    amount = value
                elif part.name == "nonce":
                    nonce = re.sub(r"[^\w-]", "", value)
                else:
                    started = value
    except Exception:
        return _error("Forma noto'g'ri yuborildi.", 400, "bad_form")
    _receipt_gc()
    key = f"{telegram_id}-{nonce or os.urandom(8).hex()}"
    if key not in _receipt_checks:
        task = asyncio.ensure_future(
            receipt_web.submit(webapp.BOT, telegram_id, amount, started, data, filename, mime))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())   # «exception never retrieved» bo'lmasin
        _receipt_checks[key] = {"tg": telegram_id, "task": task, "at": time.monotonic()}
    return await _receipt_answer(telegram_id, key)


# ──────────────────────────────────────────────────────────────────────── sahifalar

_ASSET = re.compile(r'(/static/[\w.-]+\.(?:js|css|jpg|png|webp|mp4))(?=["\'])')


def _asset_tag(name: str) -> str:
    """Fayl o'zgarganda o'zgaradigan belgi (yangilangandan keyin brauzer/CDN eski faylni ushlab turmasin)."""
    try:
        return format((SITE_DIR / "static" / name).stat().st_mtime_ns // 1000, "x")
    except OSError:
        return "0"


def versioned_html(name: str) -> str:
    """Sahifadagi /static/... havolalariga `?v=<belgi>` qo'shadi."""
    return versioned_text((SITE_DIR / name).read_text(encoding="utf-8"))


def versioned_text(text: str) -> str:
    return _ASSET.sub(lambda m: f"{m.group(1)}?v={_asset_tag(m.group(1).rsplit('/', 1)[1])}", text)


def site_page(name: str) -> web.Response:
    return web.Response(text=versioned_html(name), content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-cache"})


def _page(name: str):
    async def handler(request: web.Request) -> web.StreamResponse:
        return site_page(name)
    return handler


_COMMIT = ""


def _commit() -> str:
    """Ishlab turgan kodning commit raqami (yangilash bajarilganini tekshirish uchun)."""
    global _COMMIT
    if not _COMMIT:
        import subprocess
        try:
            _COMMIT = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(SITE_DIR.parent.parent),
                                     capture_output=True, text=True, timeout=5).stdout.strip() or "noma'lum"
        except Exception:
            _COMMIT = "noma'lum"
    return _COMMIT


async def version(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "commit": _commit(), "app_js": _asset_tag("app.js"),
                              "site_css": _asset_tag("site.css")}, headers={"Cache-Control": "no-store"})


_STATIC_TYPES = {".woff2": "font/woff2", ".webp": "image/webp", ".mp4": "video/mp4"}


async def static_file(request: web.Request) -> web.StreamResponse:
    base = SITE_DIR.resolve()
    path = (SITE_DIR / "static" / request.match_info["name"]).resolve()
    if base not in path.parents or not path.is_file():
        return web.Response(status=404)
    # Versiyali havola (?v=<fayl belgisi>) o'zgarmaydi: brauzer va Cloudflare bir yil saqlaydi — qayta kirishda
    # fayllar umuman yuklanmaydi. Shriftlar ham o'zgarmaydi. Qolganlari — 5 daqiqa.
    lasting = request.query.get("v") or path.suffix == ".woff2"
    headers = {"Cache-Control": "public, max-age=31536000, immutable" if lasting else "public, max-age=300"}
    if path.suffix in _STATIC_TYPES:
        headers["Content-Type"] = _STATIC_TYPES[path.suffix]
    return web.FileResponse(path, headers=headers)


async def wallet_click(request: web.Request) -> web.Response:
    """Click orqali to'ldirish: invoys yaratib, my.click.uz havolasini qaytaradi."""
    from services import click_pay

    telegram_id = await _require(request)
    if not await click_pay.available():
        return _error("Click hozircha ulanmagan.", 409, "click_off")
    if _limited(f"click:{telegram_id}", 10, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    try:
        body = await request.json()
    except Exception:
        return _error("Noto'g'ri so'rov.", 400, "bad_request")
    try:
        url = await click_pay.new_payment(telegram_id, (body or {}).get("amount"), "web",
                                          return_url=webapp.public_url("/app#/wallet"))
    except ValueError as exc:
        return _error(str(exc), 400, "invalid")
    return web.json_response({"ok": True, "url": url})


async def wallet_payme(request: web.Request) -> web.Response:
    """Payme orqali to'ldirish: buyurtma yaratib, checkout.paycom.uz havolasini qaytaradi."""
    from services import payme_pay

    telegram_id = await _require(request)
    if not await payme_pay.available():
        return _error("Payme hozircha ulanmagan.", 409, "payme_off")
    if _limited(f"payme:{telegram_id}", 10, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    try:
        body = await request.json()
    except Exception:
        return _error("Noto'g'ri so'rov.", 400, "bad_request")
    try:
        url = await payme_pay.new_payment(telegram_id, (body or {}).get("amount"), "web",
                                          return_url=webapp.public_url("/app#/wallet"))
    except ValueError as exc:
        return _error(str(exc), 400, "invalid")
    return web.json_response({"ok": True, "url": url})


async def payme_endpoint(request: web.Request) -> web.Response:
    """Payme serveri chaqiradigan manzil (JSON-RPC). Javob doim HTTP 200."""
    from services import payme_pay

    try:
        body = await request.json()
    except Exception:
        body = None
    answer = await payme_pay.handle(body, request.headers.get("Authorization", ""))
    log.info("Payme %s → %s", (body or {}).get("method") if isinstance(body, dict) else None,
             answer.get("error", {}).get("code", "ok"))
    return web.json_response(answer)


async def wallet_uzum(request: web.Request) -> web.Response:
    """Uzum Bank orqali to'ldirish: Uzum ilovasini ochadigan deeplink."""
    from services import uzum_pay

    telegram_id = await _require(request)
    if not await uzum_pay.available():
        return _error("Uzum hozircha ulanmagan.", 409, "uzum_off")
    if _limited(f"uzum:{telegram_id}", 10, 60):
        return _error("Juda tez-tez yuborildi. Bir daqiqa kuting.", 429, "rate")
    try:
        body = await request.json()
    except Exception:
        return _error("Noto'g'ri so'rov.", 400, "bad_request")
    try:
        url = await uzum_pay.new_payment(telegram_id, (body or {}).get("amount"), "web")
    except ValueError as exc:
        return _error(str(exc), 400, "invalid")
    return web.json_response({"ok": True, "url": url})


async def uzum_endpoint(request: web.Request) -> web.Response:
    """Uzum serveri chaqiradigan manzillar: /uzum/webhook/{check,create,confirm,reverse,status}."""
    from services import uzum_pay

    try:
        body = await request.json()
    except Exception:
        body = None
    action = request.match_info["action"]
    code, answer = await uzum_pay.handle(action, body, request.headers.get("Authorization", ""))
    log.info("Uzum /%s %s → %s", action, (body or {}).get("transId") if isinstance(body, dict) else None,
             answer.get("errorCode", "ok"))
    return web.json_response(answer, status=code)


def _click_endpoint(action: Optional[int]):
    """Click serveri chaqiradigan manzil (Prepare / Complete). Javob — Click kutgan JSON, doim HTTP 200."""
    async def handler(request: web.Request) -> web.Response:
        from services import click_pay

        try:
            form = dict(await request.post())
        except Exception:
            form = {}
        params = {key: str(value) for key, value in form.items()}
        try:
            answer = await click_pay.handle(params, action)
        except Exception as exc:
            log.exception("Click so'rovi bajarilmadi: %s", exc)
            answer = click_pay._answer(params, click_pay.UPDATE_FAILED)
        log.info("Click %s: invoys %s, click %s → %s", params.get("action"), params.get("merchant_trans_id"),
                 params.get("click_trans_id"), answer.get("error"))
        return web.json_response(answer)
    return handler


def setup_api_routes(app: web.Application) -> None:
    app.middlewares.append(guard)
    from webapp import account_api, global3d_api
    account_api.setup(app)
    global3d_api.setup(app)          # chet elliklar uchun alohida oyna: /3d
    add = app.router.add_route
    add("POST", "/api/v1/auth/start", auth_start)
    add("GET", "/api/v1/auth/poll", auth_poll)
    add("POST", "/api/v1/auth/logout", auth_logout)
    add("POST", "/api/v1/auth/go", auth_go)
    add("GET", "/api/v1/auth/merge", merge_offer)
    add("POST", "/api/v1/auth/merge", merge_answer)
    add("GET", "/go", _page("go.html"))
    add("GET", "/go/tg", go_telegram)
    add("GET", "/api/v1/me", me)
    add("GET", "/api/v1/version", version)
    add("GET", "/api/v1/catalog", catalog)
    add("POST", "/api/v1/quote", quote)
    add("POST", "/api/v1/suggest", suggest)
    add("POST", "/api/v1/3d/check", three_d_check)
    add("GET", "/api/v1/3d/model/{id}.jpg", three_d_model_preview)
    add("GET", "/api/v1/3d/models", three_d_models)
    add("POST", "/api/v1/source", source)
    add("POST", "/api/v1/jobs", jobs_create)
    add("GET", "/api/v1/jobs", jobs_list)
    add("GET", "/api/v1/jobs/{id}", jobs_get)
    add("GET", "/api/v1/jobs/{id}/file", jobs_file)
    add("POST", "/api/v1/jobs/{id}/telegram", jobs_telegram)
    add("GET", "/api/v1/jobs/{id}/deck", deck_info)
    add("GET", "/api/v1/jobs/{id}/slide/{n}", deck_slide)
    add("POST", "/api/v1/jobs/{id}/rewrite", deck_rewrite)
    add("GET", "/api/v1/jobs/{id}/page/{n}", deck_page)
    add("GET", "/api/v1/jobs/{id}/texts/{n}", deck_texts)
    add("POST", "/api/v1/jobs/{id}/texts/{n}", deck_texts_save)
    add("POST", "/api/v1/jobs/{id}/edit", deck_edit)
    add("POST", "/api/v1/pending", pending_create)
    add("GET", "/api/v1/pending", pending_get)
    add("DELETE", "/api/v1/pending", pending_delete)
    add("GET", "/api/v1/draft", draft_get)
    add("PUT", "/api/v1/draft", draft_put)
    add("GET", "/api/v1/store/{code}", store_info)
    add("POST", "/api/v1/store/{code}/buy", store_buy)
    add("GET", "/api/v1/wallet", wallet)
    add("POST", "/api/v1/wallet/receipt", wallet_receipt)
    add("GET", "/api/v1/wallet/receipt/{check}", wallet_receipt_status)
    add("POST", "/api/v1/wallet/click", wallet_click)
    add("POST", "/click/prepare", _click_endpoint(0))
    add("POST", "/click/complete", _click_endpoint(1))
    add("POST", "/click", _click_endpoint(None))
    add("POST", "/api/v1/wallet/payme", wallet_payme)
    add("POST", "/payme", payme_endpoint)
    add("POST", "/api/v1/wallet/uzum", wallet_uzum)
    add("POST", "/uzum/webhook/{action}", uzum_endpoint)
    add("GET", "/app", _page("app.html"))
    add("GET", "/admin/statistics", _page("admin_statistics.html"))
    add("GET", "/api/v1/admin/statistics", admin_statistics)
    add("POST", "/api/v1/admin/statistics/costs", admin_statistics_costs)
    add("GET", "/static/{name:.+}", static_file)
