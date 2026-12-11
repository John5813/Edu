"""«Global 3D» sahifasi va API: chet ellik mijozlar uchun alohida oyna (`/3d`, yoki `3d.` bilan boshlanuvchi domen).

O'zbek saytiga ta'sir qilmaydi: sahifa, matnlar (ingliz / rus / qozoq), narxlar (dollar) va to'lov (kartaga, chek
bilan) alohida. Kirish — Google (asosiy) yoki Telegram; akkaunt «global» deb belgilanadi (`database.global3d`),
qaysi reklamadan kelgani (`?src=`) saqlanadi.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from typing import Dict, List

from aiohttp import web

import webapp
from database import global3d as store
from database.database import Database

log = logging.getLogger(__name__)

PAGE = "global3d.html"
SRC_COOKIE = "g3d_src"
# Chet el reklamasi havolasidan (`/3d?src=...`) yoki `3d.` domenidan bir marta kirgan tashrifchi keyin edufayl.org ga
# kirsa ham o'zbek bosh sahifasi emas, 3D Slides oynasi ochiladi. `/?uz=1` — belgini olib tashlaydi.
HOME_COOKIE = "g3d_home"
HOME_DAYS = 365


def remember_portal(request: web.Request, response: web.StreamResponse) -> None:
    response.set_cookie(HOME_COOKIE, "1", max_age=HOME_DAYS * 86400, samesite="Lax", secure=_api()._secure(request),
                        path="/", httponly=True)


def wants_portal(request: web.Request) -> bool:
    return request.cookies.get(HOME_COOKIE) == "1"
_JOB_ID = re.compile(r"^[0-9a-f]{32}$")


def _api():
    from webapp import api
    return api


def _host(request: web.Request) -> str:
    return (request.headers.get("X-Forwarded-Host") or request.host or "").lower().split(",")[0].strip().split(":")[0]


def is_portal_host(request: web.Request) -> bool:
    """3D Slides ning o'z domeni (slides3d.cloud, www.slides3d.cloud) yoki `3d.` bilan boshlanuvchi domen."""
    import services.global3d as g3d

    host, domain = _host(request), g3d.portal_domain()
    return host.startswith("3d.") or bool(domain) and host in (domain, "www." + domain)


def portal_url(path: str = "/") -> str:
    import services.global3d as g3d
    return f"https://{g3d.portal_domain()}{path}"


def _moved(request: web.Request) -> bool:
    """edufayl.org/3d → yangi domen (admin yoqqan bo'lsa; testdagi 127.0.0.1 / localhost — yo'q)."""
    import services.global3d as g3d

    host = _host(request)
    return (g3d.move_on() and not is_portal_host(request) and "." in host and not host.startswith("127.")
            and not re.match(r"^[\d.]+$", host))


def _www(request: web.Request) -> bool:
    import services.global3d as g3d
    return bool(g3d.portal_domain()) and _host(request) == "www." + g3d.portal_domain()


async def page(request: web.Request, lang: str = "en") -> web.StreamResponse:
    api = _api()
    query = f"?{request.query_string}" if request.query_string else ""
    if _www(request) or _moved(request):                # www. → asosiy domen; edufayl.org/3d → yangi domen
        raise web.HTTPMovedPermanently(portal_url("/") + query) if _www(request) else web.HTTPFound(portal_url("/") + query)
    text = api.versioned_html(PAGE)
    if is_portal_host(request):                         # o'z domenida o'zbek saytiga havola kerak emas
        text = text.replace(' · <a href="/?uz=1">edufayl.org</a>', "")
    from webapp import g3d_seo                          # title, hreflang, JSON-LD va JS'siz o'qiladigan matn
    text = g3d_seo.fill_portal(text, request, lang)
    response = web.Response(text=text, content_type="text/html", charset="utf-8", headers={"Cache-Control": "no-cache"})
    src = re.sub(r"[^\w\-.]", "", request.query.get("src", ""))[:40]
    if src:
        response.set_cookie(SRC_COOKIE, src, max_age=30 * 86400, samesite="Lax", secure=api._secure(request), path="/")
    if src or is_portal_host(request):
        remember_portal(request, response)
    return response


def _usd(uzs: int) -> float:
    import services.global3d as g3d
    return round(int(uzs or 0) / g3d.usd_rate(), 2)


async def _user_info(telegram_id: int) -> Dict:
    from database import web_accounts

    user = await Database.get_user(telegram_id)
    identity = await web_accounts.identity_of(telegram_id)
    from services.global3d import orders

    from database import web_store

    free, _ = await orders.free_status(telegram_id)
    try:                                                    # yon paneldagi «My files» soni
        rows = await web_store._rows("SELECT COUNT(*) AS n FROM web_jobs WHERE telegram_id = ? AND kind IN (?, ?)",
                                     (int(telegram_id), _orders().KIND, _orders().NEW_KIND))
        count = int(rows[0]["n"]) if rows else 0
    except Exception:                                       # noqa: BLE001
        count = 0
    return {"id": telegram_id, "name": (user.first_name if user else "") or "Student",
            "email": (identity or {}).get("email", ""), "credit_usd": _usd(int(getattr(user, "balance", 0) or 0)),
            "telegram": not web_accounts.is_web_only(telegram_id), "free": free, "files": count}


def _themes() -> list:
    """Dizayn uslublari (tanlov uchun): faqat yorqin/ochiq fonlilar. Rasm — namuna muqova."""
    from services.kat3d import uslub
    from services.med3d import design

    out = []
    for key in uslub.ORDER:
        st = uslub.STYLES[key]
        names = {lang: design.style_name(key, lang) for lang in ("en", "ru", "kk", "uz")}
        out.append({"key": key, "name": names, "bg": st.bg, "bg2": st.bg2 or st.bg,
                    "accent": st.accent, "img": f"/static/g3d/themes/{key}.jpg"})
    return out


async def config_(request: web.Request) -> web.Response:
    import services.global3d as g3d
    from webapp import account_api

    if not g3d._settings:
        await g3d.load_settings()
    telegram_id = await _api()._user_id(request)
    user = None
    if telegram_id is not None and await Database.get_user(telegram_id):
        user = await _user_info(telegram_id)
    from services import world_language

    prices = {"upgrade": g3d.money(g3d.price_usd()), "new": g3d.money(g3d.new_price_usd()),
              "min_topup": g3d.money(g3d.min_topup_usd()), "free_first": g3d.free_first() and g3d.upgrade_on()}
    return web.json_response({"ok": True, "user": user, "prices": prices, "rates": g3d.local_rates(),
                              "upgrade": g3d.upgrade_on(),
                              "languages": [{"key": english, "label": own} for english, own in world_language.COMMON],
                              "sizes": list(g3d.NEW_SIZES), "cards": g3d.cards(), "owner": g3d.owner(),
                              "google": account_api.google_enabled(), "bot": webapp.BOT_USERNAME or "",
                              "max_mb": g3d.MAX_BYTES // (1024 * 1024), "max_slides": g3d.MAX_SLIDES,
                              "themes": _themes()},
                             headers={"Cache-Control": "no-store"})


async def hello(request: web.Request) -> web.Response:
    """Kirgandan keyin sahifa chaqiradi: akkaunt «global» deb belgilanadi (reklama manbasi bilan)."""
    api = _api()
    telegram_id = await api._require(request)
    data = await api._json(request)
    src = str(data.get("src") or request.cookies.get(SRC_COOKIE, ""))
    await store.mark_user(telegram_id, src)
    response = web.json_response({"ok": True, "user": await _user_info(telegram_id)})
    if src:                          # reklamadan kelgan (manba saqlangan) — keyingi safar ham /3d ochiladi
        remember_portal(request, response)
    return response


# ─────────────────────────────────────────────────────────────────── yuklash

MAX_PER_DAY = 12


async def upload(request: web.Request) -> web.Response:
    import services.global3d as g3d

    api = _api()
    telegram_id = await api._require(request)
    if api._limited(f"g3dup:{telegram_id}", 4, 60):
        return api._error("Too many uploads. Please wait a minute.", 429, "rate")
    if await store.uploads_today(telegram_id) >= MAX_PER_DAY:
        return api._error("You reached today's upload limit. Please come back tomorrow.", 429, "daily")
    await store.mark_user(telegram_id, request.cookies.get(SRC_COOKIE, ""))
    data, filename = b"", ""
    try:
        reader = await request.multipart()
        async for part in reader:
            if part.name != "file":
                continue
            filename = part.filename or "presentation.pptx"
            chunks, size = [], 0
            while True:
                chunk = await part.read_chunk(512 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > g3d.MAX_BYTES:
                    return api._error(f"The file is larger than {g3d.MAX_BYTES // (1024 * 1024)} MB.", 413, "too_big")
                chunks.append(chunk)
            data = b"".join(chunks)
    except Exception:                                       # noqa: BLE001
        return api._error("The upload was interrupted. Please try again.", 400, "bad_form")
    try:
        upload_id = await asyncio.to_thread(g3d.save_upload, telegram_id, data, filename)
    except g3d.UploadError as exc:
        return api._error(str(exc), 400, exc.code)
    await store.add_upload(telegram_id, upload_id, g3d.clean_name(filename))
    g3d.start_analysis(upload_id)
    return web.json_response({"ok": True, "upload": upload_id})


def _model_card(mid: str) -> Dict:
    from services import katalog3d

    m = katalog3d.katalog().get(mid) or {}
    return {"id": mid, "name": (m.get("nom") or m.get("nom_uz") or mid)[:70], "license": m.get("litsenziya", ""),
            "thumb": f"/api/v1/3d/model/{mid}.jpg",
            "cut": f"/api/v1/g3d/cut/{mid}.png" if katalog3d.maska_yoli(mid) else ""}


def _cutout(mid: str) -> str:
    """Katalog rasmi + niqob → fonsiz PNG (chetlari qirqilgan, 360px gacha). Diskda saqlanadi."""
    import services.global3d as g3d
    from PIL import Image
    from services import katalog3d

    out = os.path.join(g3d.STORE, "_cut", f"{mid}.png")
    if os.path.isfile(out) and os.path.getsize(out) > 200:      # bo'sh/buzuq fayl qayta yasaladi
        return out
    pic, mask = katalog3d.preview_yoli(mid), katalog3d.maska_yoli(mid)
    if not pic or not mask:
        return ""
    image = Image.open(pic).convert("RGBA")
    alpha = Image.open(mask).convert("L").resize(image.size)
    image.putalpha(alpha)
    box = alpha.point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.01 * image.size[0] * image.size[1]:
        return ""                                       # niqob bo'sh — karta oddiy rasmni ko'rsatadi
    image = image.crop(box)
    image.thumbnail((360, 360))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + f".{os.getpid()}.tmp"
    image.save(tmp, "PNG", optimize=True)
    os.replace(tmp, out)
    return out


async def cutout(request: web.Request) -> web.StreamResponse:
    from services import katalog3d

    mid = request.match_info["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,80}", mid) or mid not in katalog3d.katalog():
        return web.Response(status=404)
    try:
        path = await asyncio.to_thread(_cutout, mid)
    except Exception as exc:                                # noqa: BLE001
        log.warning("Global 3D: fonsiz rasm chiqmadi (%s): %s", mid, exc)
        path = ""
    if not path:
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=604800", "Content-Type": "image/png"})


async def _order_view(telegram_id: int, upload_id: str) -> Dict:
    from services import web_jobs
    from database import web_store

    order = await store.order_for(telegram_id, upload_id)
    if not order:
        return {}
    view = {"id": order["id"], "status": order["status"], "usd": order["usd"], "created": order["created_at"]}
    if order.get("payment_id"):
        payment = await Database.get_payment_by_id(int(order["payment_id"]))
        view["payment"] = str(getattr(payment, "status", "") or "") if payment else ""
    if order.get("job_id"):
        job = await web_store.get_job(order["job_id"], telegram_id)
        if job:
            view["job"] = web_jobs.public(job)
    return view


async def _jobs_for(telegram_id: int, meta: Dict) -> list:
    from services import web_jobs
    from database import web_store

    out = []
    for job_id in reversed(meta.get("jobs") or []):
        job = await web_store.get_job(job_id, telegram_id)
        if job:
            out.append(web_jobs.public(job))
    return out


async def _new_view(telegram_id: int, upload_id: str, meta: Dict) -> Dict:
    import services.global3d as g3d
    from services import world_language

    jobs = await _jobs_for(telegram_id, meta)
    return {"id": upload_id, "type": "new", "name": meta.get("name"), "topic": meta.get("topic"),
            "language": world_language.name(meta.get("language")), "slides": meta.get("slides"), "status": "ready",
            "models": [_model_card(m) for m in meta.get("models") or []],
            "price": {"usd": g3d.money(g3d.new_price_usd()), "uzs": g3d.new_price_uzs(), "free": False},
            "order": await _order_view(telegram_id, upload_id), "jobs": jobs}


async def upload_get(request: web.Request) -> web.Response:
    import services.global3d as g3d
    from services.global3d import orders

    api = _api()
    telegram_id = await api._require(request)
    upload_id = request.match_info["id"]
    meta = g3d.owned(upload_id, telegram_id)
    if not meta:
        return api._error("Presentation not found.", 404, "not_found")
    if meta.get("type") == "new":
        return web.json_response({"ok": True, "upload": await _new_view(telegram_id, upload_id, meta)},
                                 headers={"Cache-Control": "no-store"})
    view = {"id": upload_id, "name": meta.get("name"), "status": meta.get("status"), "stage": meta.get("stage"),
            "stage_text": g3d.STAGES.get(meta.get("stage") or "", ""), "progress": int(meta.get("progress") or 0),
            "error": meta.get("error") or "", "code": meta.get("code") or "", "slides": meta.get("slides"),
            "mode": meta.get("mode") or "pptx", "kind": meta.get("kind") or "pptx"}
    if meta.get("status") == "ready":
        rows = []
        for r in meta.get("rows") or []:
            alts = [_model_card(m) for m in (r.get("alt") or [])]
            rows.append({"n": r["n"], "title": r.get("title", ""), "mode": r["spot"]["mode"], "frac": r["spot"]["frac"],
                         "content": r["spot"].get("content_frac"), "model": r.get("model"),
                         "alts": alts, "labels": r.get("labels") or [], "dark": bool(r.get("dark")),
                         "reason": r["spot"].get("reason", "")})
        pool = [_model_card(m) for m in (meta.get("pool") or [])[:24]]
        count = int(meta.get("slides") or len(rows))
        view.update(rows=rows, pool=pool, topic=meta.get("topic", ""), language=meta.get("language", "en"),
                    ratio=round(float(meta.get("W", 13.333)) / float(meta.get("H", 7.5)), 4),
                    sample=meta.get("sample"), price={"usd": g3d.money(g3d.price_usd(count)), "uzs": g3d.price_uzs(count),
                                                      "free": (await orders.free_status(telegram_id))[0]},
                    order=await _order_view(telegram_id, upload_id), jobs=await _jobs_for(telegram_id, meta),
                    after=meta.get("after_pages") or {})
    return web.json_response({"ok": True, "upload": view}, headers={"Cache-Control": "no-store"})


async def uploads_list(request: web.Request) -> web.Response:
    import services.global3d as g3d

    api = _api()
    telegram_id = await api._require(request)
    out = []
    for row in await store.uploads(telegram_id):
        meta = g3d.load(row["id"])
        if not meta:
            continue
        order = await _order_view(telegram_id, row["id"])
        out.append({"id": row["id"], "name": row["name"], "created": row["created_at"], "status": meta.get("status"),
                    "type": meta.get("type") or "upgrade",
                    "slides": meta.get("slides"), "order": order})
    return web.json_response({"ok": True, "uploads": out, "user": await _user_info(telegram_id)},
                             headers={"Cache-Control": "no-store"})


async def image(request: web.Request) -> web.StreamResponse:
    """before/NN, sample, after/<job>/NN — faqat egasiga."""
    import services.global3d as g3d

    api = _api()
    telegram_id = await api._require(request)
    upload_id = request.match_info["id"]
    meta = g3d.owned(upload_id, telegram_id)
    if not meta:
        return web.Response(status=404)
    what = request.match_info["what"]
    base = g3d.folder(upload_id)
    if what == "sample":
        path = os.path.join(base, "sample.jpg")
    elif what.startswith("before-") and what[7:].isdigit():
        path = os.path.join(base, "before", f"{int(what[7:]):02d}.jpg")
    else:
        m = re.fullmatch(r"after-([0-9a-f]{32})-(\d{1,3})", what)
        if not m:
            return web.Response(status=404)
        path = os.path.join(base, "after", m.group(1), f"{int(m.group(2)):02d}.jpg")
    if not os.path.isfile(path):
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600", "Content-Type": "image/jpeg"})


# ─────────────────────────────────────────────────────────────────── buyurtma

def _order_raw(data: Dict) -> Dict:
    picks = data.get("picks") if isinstance(data.get("picks"), dict) else {}
    return {"upload": str(data.get("upload") or "")[:40],
            "picks": {str(k)[:4]: (str(v)[:64] if v else None) for k, v in list(picks.items())[:80]},
            "labels": bool(data.get("labels", True))}


async def order(request: web.Request) -> web.Response:
    from services.global3d import orders
    from services.web_jobs import JobError

    api = _api()
    telegram_id = await api._require(request)
    if api._limited(f"g3dorder:{telegram_id}", 8, 60):
        return api._error("Too many requests. Please wait a minute.", 429, "rate")
    data = await api._json(request)
    try:
        result = await orders.place(telegram_id, _order_raw(data))
    except JobError as exc:
        return api._error(_english(exc), 400, exc.code)
    return web.json_response({"ok": True, **result})


_ENGLISH_ERRORS = {"busy": "Please wait until your previous presentation is ready (2 at a time).",
                   "no_balance": "Not enough credit.", "no_3d": "We could not find 3D models for this topic."}


def _english(exc) -> str:
    """Umumiy buyurtma xatolari o'zbekcha — chet ellik mijozga inglizchasi."""
    return _ENGLISH_ERRORS.get(getattr(exc, "code", ""), str(exc))


# ─────────────────────────────────────────────────────────────── yangi taqdimot

def _topic(data: Dict) -> str:
    return " ".join(str(data.get("topic") or "").split())[:300]


async def new_check(request: web.Request) -> web.Response:
    """Mavzu 3D ga mosmi — bepul, kirmasdan ham (IP bo'yicha chegara). Mos modellar rasmi bilan qaytadi."""
    from services import three_d_gate, world_language

    api = _api()
    data = await api._json(request)
    topic = _topic(data)
    if len(topic) < 3:
        return api._error("Please write a topic (at least 3 characters).", 400, "bad_topic")
    try:
        language = world_language.parse(data.get("language") or "English")
    except world_language.LanguageError as exc:
        return api._error(str(exc), 400, "bad_language")
    hit = three_d_gate.cached(topic, language)
    if hit is None and (api._limited(f"g3dcheck:{api._ip(request)}", 8, 60)
                        or api._limited(f"g3dcheck-h:{api._ip(request)}", 60, 3600)):
        return api._error("Too many checks. Please wait a minute.", 429, "rate")
    try:
        result = hit if hit is not None else await three_d_gate.check(topic, language)
    except Exception:                                       # noqa: BLE001
        log.exception("Global 3D: mavzu tekshiruvi ishlamadi")
        return api._error("Could not check the topic right now. Please try again.", 503, "check_failed")
    ok = bool(result.get("ok"))
    ids = list(result.get("ids") or []) if result.get("mode") == "catalog" else []
    models = [_model_card(m) for m in ids[:8]]
    if ok and result.get("mode") == "anatomy":
        models = []
    return web.json_response({"ok": True, "fits": ok, "mode": result.get("mode") or "", "language": language,
                              "language_name": world_language.name(language), "models": models},
                             headers={"Cache-Control": "no-store"})


async def new_create(request: web.Request) -> web.Response:
    """Yangi 3D taqdimot: loyiha yaratiladi va buyurtma beriladi (balans yetsa boshlanadi, aks holda — to'lov)."""
    import services.global3d as g3d
    from services import three_d_gate, world_language
    from services.global3d import orders
    from services.web_jobs import JobError

    api = _api()
    telegram_id = await api._require(request)
    if api._limited(f"g3dnew:{telegram_id}", 6, 60):
        return api._error("Too many requests. Please wait a minute.", 429, "rate")
    data = await api._json(request)
    topic = _topic(data)
    if len(topic) < 3:
        return api._error("Please write a topic (at least 3 characters).", 400, "bad_topic")
    try:
        language = world_language.parse(data.get("language") or "English")
    except world_language.LanguageError as exc:
        return api._error(str(exc), 400, "bad_language")
    try:
        slides = int(data.get("slides") or 8)
    except (TypeError, ValueError):
        slides = 8
    slides = min(g3d.NEW_SIZES, key=lambda n: abs(n - slides))
    hit = three_d_gate.cached(topic, language) or {}
    if hit and not hit.get("ok"):
        return api._error("We could not find 3D models for this topic. Try a more concrete topic.", 400, "no_3d")
    await store.mark_user(telegram_id, request.cookies.get(SRC_COOKIE, ""))
    project = g3d.create_project(telegram_id, topic, language, slides,
                                 " ".join(str(data.get("preferences") or "").split())[:1000],
                                 " ".join(str(data.get("author") or "").split())[:80],
                                 group=" ".join(str(data.get("group") or "").split())[:60],
                                 university=" ".join(str(data.get("university") or "").split())[:120],
                                 style=str(data.get("style") or "")[:20], volume=str(data.get("volume") or "")[:8])
    await store.add_upload(telegram_id, project, topic[:80])
    try:
        result = await orders.place(telegram_id, {"upload": project})
    except JobError as exc:
        return api._error(_english(exc), 400, exc.code)
    return web.json_response({"ok": True, "upload": project, **result})


async def receipt(request: web.Request) -> web.Response:
    from services.global3d import orders
    from services.receipts.accept import MAX_BYTES as RECEIPT_MAX
    from services.web_jobs import JobError

    api = _api()
    telegram_id = await api._require(request)
    if api._limited(f"g3drcpt:{telegram_id}", 5, 60):
        return api._error("Too many attempts. Please wait a minute.", 429, "rate")
    if webapp.BOT is None:
        return api._error("The service is starting. Please try again in a minute.", 503, "bot")
    fields, data, filename, mime = {}, b"", "", ""
    try:
        reader = await request.multipart()
        async for part in reader:
            if part.name == "file":
                filename, mime = part.filename or "receipt.jpg", part.headers.get("Content-Type", "")
                chunks, size = [], 0
                while True:
                    chunk = await part.read_chunk(256 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > RECEIPT_MAX:
                        return api._error("The receipt file is too large (max 5 MB).", 413, "too_big")
                    chunks.append(chunk)
                data = b"".join(chunks)
            elif part.name in ("upload", "picks", "labels"):
                fields[part.name] = (await part.text())[:20000]
    except Exception:                                       # noqa: BLE001
        return api._error("The form was not sent correctly. Please try again.", 400, "bad_form")
    try:
        picks = json.loads(fields.get("picks") or "{}")
    except ValueError:
        picks = {}
    raw = _order_raw({"upload": fields.get("upload"), "picks": picks, "labels": fields.get("labels", "1") != "0"})
    try:
        result = await orders.submit_receipt(webapp.BOT, telegram_id, raw, data, filename, mime)
    except JobError as exc:
        return api._error(_english(exc), 400, exc.code)
    except ValueError as exc:
        return api._error(str(exc), 400, "invalid")
    except RuntimeError as exc:
        return api._error(str(exc), 503, "admin")
    return web.json_response({"ok": True, **result})


async def topup(request: web.Request) -> web.Response:
    """Buyurtmasiz balans to'ldirish: summa (USD) va chek. Admin tasdiqlasa summa balansga tushadi."""
    from services.global3d import orders
    from services.receipts.accept import MAX_BYTES as RECEIPT_MAX

    api = _api()
    telegram_id = await api._require(request)
    if api._limited(f"g3drcpt:{telegram_id}", 5, 60):
        return api._error("Too many attempts. Please wait a minute.", 429, "rate")
    if webapp.BOT is None:
        return api._error("The service is starting. Please try again in a minute.", 503, "bot")
    usd, data, filename, mime = "", b"", "", ""
    try:
        reader = await request.multipart()
        async for part in reader:
            if part.name == "file":
                filename, mime = part.filename or "receipt.jpg", part.headers.get("Content-Type", "")
                chunks, size = [], 0
                while True:
                    chunk = await part.read_chunk(256 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > RECEIPT_MAX:
                        return api._error("The receipt file is too large (max 5 MB).", 413, "too_big")
                    chunks.append(chunk)
                data = b"".join(chunks)
            elif part.name == "usd":
                usd = (await part.text())[:20]
    except Exception:                                       # noqa: BLE001
        return api._error("The form was not sent correctly. Please try again.", 400, "bad_form")
    try:
        result = await orders.submit_topup(webapp.BOT, telegram_id, usd, data, filename, mime)
    except ValueError as exc:
        return api._error(str(exc), 400, "invalid")
    except RuntimeError as exc:
        return api._error(str(exc), 503, "admin")
    return web.json_response({"ok": True, **result})


# ───────────────────────────────────────────── yon panel: fayllar va to'lovlar

def _orders():
    from services.global3d import orders
    return orders


def _thumb(job: Dict, params: Dict) -> str:
    """Faylning birinchi sahifasi (bor bo'lsa): 3D qo'shilgan — yuklama papkasidan, yangisi — sahifalar ko'rinishidan."""
    import services.global3d as g3d
    from services import web_decks

    upload = str(params.get("upload") or "")
    if job["kind"] == _orders().KIND and upload:
        try:
            if os.path.isfile(os.path.join(g3d.folder(upload), "after", job["id"], "01.jpg")):
                return f"/api/v1/g3d/upload/{upload}/img/after-{job['id']}-1.jpg"
            if os.path.isfile(os.path.join(g3d.folder(upload), "sample.jpg")):
                return f"/api/v1/g3d/upload/{upload}/img/sample.jpg"
        except Exception:                                   # noqa: BLE001
            return ""
    try:
        thumb = web_decks.thumb_path(job["id"])
        if not os.path.exists(thumb):
            path = web_decks.preview_path(job["id"], 1)
            if path and os.path.exists(path):                  # eski buyurtmalar: muqova birinchi ko'rishda saqlanadi
                web_decks.save_thumb(job["id"], path)
        if os.path.exists(thumb):
            return f"/api/v1/g3d/thumb/{job['id']}.jpg?v={int(os.path.getmtime(thumb))}"
    except Exception:                                       # noqa: BLE001
        pass
    return ""


async def deck_thumb(request: web.Request) -> web.StreamResponse:
    """«Fayllarim» dagi muqova surati (sahifa suratlari o'chgandan keyin ham saqlanadi)."""
    from services import web_decks

    telegram_id = await _api()._require(request)
    from database import web_store

    job_id = request.match_info["id"]
    job = await web_store.get_job(job_id, telegram_id) if _JOB_ID.match(job_id or "") else None
    if not job:
        return web.Response(status=404)
    path = web_decks.thumb_path(job["id"])
    if not os.path.exists(path):
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


async def _g3d_jobs(telegram_id: int, limit: int = 200) -> list:
    from database import web_store

    rows = await web_store._rows(
        "SELECT * FROM web_jobs WHERE telegram_id = ? AND kind IN (?, ?) ORDER BY created_at DESC LIMIT ?",
        (int(telegram_id), _orders().KIND, _orders().NEW_KIND, int(limit)))
    for row in rows:
        try:
            row["params"] = json.loads(row.get("params") or "{}") if isinstance(row.get("params"), str) else (row.get("params") or {})
        except ValueError:
            row["params"] = {}
    return rows


async def files(request: web.Request) -> web.Response:
    """«My files»: tayyor va tayyorlanayotgan taqdimotlar (fayl yopiq Telegram guruhida saqlanadi) va hali
    buyurtma qilinmagan yuklamalar."""
    import services.global3d as g3d
    from services import web_jobs

    telegram_id = await _api()._require(request)
    out, used = [], set()
    uploads = await store.uploads(telegram_id)
    metas = {row["id"]: g3d.load(row["id"]) for row in uploads}
    owner = {jid: uid for uid, meta in metas.items() if meta for jid in (meta.get("jobs") or [])}
    for job in await _g3d_jobs(telegram_id):
        params = job["params"]
        upload = str(params.get("upload") or "") or owner.get(job["id"], "")   # tugagan ishda parametrlar tozalanadi
        used.add(upload)
        view = web_jobs.public(job)
        out.append({"id": job["id"], "title": job["title"] or params.get("title") or "Presentation",
                    "type": "new" if job["kind"] == _orders().NEW_KIND else "upgrade", "status": job["status"],
                    "progress": view["progress"], "ready": view["ready"], "created": job["created_at"],
                    "expires": view["expires_at"], "free": bool(params.get("free")) or not int(job.get("price") or 0),
                    "slides": params.get("slides") or 0, "usd": _usd(int(job.get("price") or 0)),
                    "thumb": _thumb(job, params),
                    "open": upload if upload and (metas.get(upload) or g3d.load(upload)) else ""})
    drafts = []
    for row in uploads:
        if row["id"] in used:
            continue
        meta = metas.get(row["id"])
        if not meta or meta.get("jobs"):
            continue
        order = await _order_view(telegram_id, row["id"])
        drafts.append({"id": row["id"], "title": row["name"], "type": meta.get("type") or "upgrade",
                       "status": meta.get("status"), "created": row["created_at"], "slides": meta.get("slides"),
                       "waiting": order.get("status") == "waiting"})
    return web.json_response({"ok": True, "files": out, "drafts": drafts, "user": await _user_info(telegram_id)},
                             headers={"Cache-Control": "no-store"})


async def billing(request: web.Request) -> web.Response:
    """Balans, karta orqali to'lovlar (cheklar) va qaysi taqdimotga qancha yechilgani."""
    telegram_id = await _api()._require(request)
    payments = []
    for order in await store.orders(telegram_id, 50):
        status, usd = order["status"], order["usd"]
        if order.get("payment_id"):
            payment = await Database.get_payment_by_id(int(order["payment_id"]))
            pay = str(getattr(payment, "status", "") or "") if payment else ""
            if payment and getattr(payment, "amount", 0):
                usd = _usd(int(payment.amount))         # o'tkazilgan summa (kamida to'ldirish), narx emas
            if pay == "rejected":
                status = "rejected"
            elif pay == "approved":
                status = "approved"
        if status in ("starting", "started"):
            status = "approved"
        if status not in ("approved", "rejected", "waiting"):
            continue
        payments.append({"created": order["created_at"], "usd": usd, "status": status})
    charges = []
    for job in await _g3d_jobs(telegram_id, 100):
        params = job["params"]
        free = bool(params.get("free")) or not int(job.get("price") or 0)
        charges.append({"created": job["created_at"], "title": job["title"] or params.get("title") or "",
                        "type": "new" if job["kind"] == _orders().NEW_KIND else "upgrade",
                        "usd": 0 if free else _usd(int(job.get("price") or 0)),
                        "free": free, "refunded": job["status"] == "failed" and not free})
    return web.json_response({"ok": True, "user": await _user_info(telegram_id), "payments": payments,
                              "charges": charges}, headers={"Cache-Control": "no-store"})


# ───────────────────────────────────────────── yaratilgan 3D taqdimotni saytda tahrirlash (matnlar)

ARCHIVE_DELAY = 120.0          # oxirgi saqlashdan shuncha soniya keyin tahrirlangan fayl omborga qayta yuklanadi
_archive_tasks: Dict[str, asyncio.Task] = {}


async def _own_new_job(request: web.Request):
    from database import web_store

    telegram_id = await _api()._require(request)
    job_id = request.match_info["id"]
    job = await web_store.get_job(job_id, telegram_id) if _JOB_ID.match(job_id or "") else None
    if not job or job["kind"] != _orders().NEW_KIND:
        raise web.HTTPNotFound(text='{"ok": false, "error": "Not found", "code": "not_found"}',
                               content_type="application/json")
    return telegram_id, job


async def _local(job: Dict):
    """Taqdimot fayli serverda bo'lsin (bo'lmasa — yopiq guruhdagi ombordan). Qaytaradi: (yo'l, xato javobi)."""
    from services import web_archive, web_jobs

    api = _api()
    if job["status"] != "done":
        return "", api._error("The presentation is not ready yet.", 409, "not_ready")
    path = job.get("result_path") or os.path.join(web_jobs.RESULTS_DIR, f"{job['id']}.pptx")
    if not os.path.exists(path):
        if not job.get("vault_file_id"):
            return "", api._error("The file is no longer available.", 410, "gone")
        if not await web_archive.fetch(job, path):
            return "", api._error("The file is too large to open in the editor. You can still download it.",
                                  413, "too_big")
        if not job.get("result_path"):
            from database import web_store
            await web_store.update_job(job["id"], result_path=path)
    fresh = job.get("vault_version") and job.get("vault_version") == web_jobs.file_version(path)
    try:
        os.utime(path)                             # tahrir davomida soatlik tozalash faylni o'chirmaydi
    except OSError:
        pass
    else:
        if fresh:                                  # ombordagi nusxa hamon dolzarb — faqat vaqt yangilandi
            from database import web_store
            job["vault_version"] = web_jobs.file_version(path)
            await web_store.update_job(job["id"], vault_version=job["vault_version"])
    return path, None


async def deck_open(request: web.Request) -> web.Response:
    """Tahrirlash oynasi ochilganda: fayl serverda bo'lmasa — yopiq guruhdagi ombordan olinadi, sahifa rasmlari
    chiziladi. Fayl serverda vaqtincha turadi (1 soatdan keyin yana faqat omborda qoladi)."""
    from services import web_decks

    api = _api()
    _, job = await _own_new_job(request)
    async with web_decks.lock(job["id"]):
        path, error = await _local(job)
        if error:
            return error
        deck = web_decks.load(job["id"])
        if not deck or not deck.get("pptx_text"):
            title = job.get("title") or ""
            count = await asyncio.to_thread(web_decks.create_view, job["id"], {"topic": title}, path, True)
            deck = web_decks.load(job["id"]) if count else None
            if not deck:
                return api._error("Could not open the editor. Please try again later.", 500, "render")
    if deck.get("three_d") and int(deck.get("bare_version") or 0) != int(deck.get("version") or 1):
        # Eski taqdimot: modelsiz fon oldindan (fonda) chiziladi — 3D model ushlanganda kutish bo'lmasin.
        asyncio.get_running_loop().create_task(_prefetch_bare(job["id"], path))
    return web.json_response({"ok": True, "deck": web_decks.public(job["id"], deck), "title": job.get("title") or "",
                              "file_name": job.get("result_name") or ""}, headers={"Cache-Control": "no-store"})


async def _prefetch_bare(job_id: str, path: str) -> None:
    from services import web_decks

    try:
        await web_decks.ensure_bare(job_id, path)
    except Exception as exc:                                # noqa: BLE001
        log.debug("Modelsiz fon oldindan chizilmadi (%s): %s", job_id, exc)


async def deck_models(request: web.Request) -> web.Response:
    """Sahifadagi 3D modellar (PowerPoint kamerasi qiymatlari bilan) va modelsiz fon surati."""
    from services import pptx_model_edit, web_decks

    api = _api()
    _, job = await _own_new_job(request)
    path, error = await _local(job)
    if error:
        return error
    if not web_decks.load(job["id"]):
        return api._error("Open the editor again.", 404, "no_deck")
    try:
        number = int(request.match_info["n"])
        info = await asyncio.to_thread(pptx_model_edit.slide_models, path, number)
    except (ValueError, pptx_model_edit.ModelEditError):
        return api._error("Not found", 404, "not_found")
    deck = await web_decks.ensure_bare(job["id"], path) if info["models"] else web_decks.load(job["id"])
    base = f"/api/v1/g3d/deck/{job['id']}"
    for model in info["models"]:
        # Fayl nomi (model3d1.glb) almashtirishdan keyin boshqa modelga qayta berilishi mumkin — manzilga model
        # belgisi qo'shiladi, aks holda brauzer (va m3d.js xotirasi) eski modelni ko'rsatardi.
        tag = hashlib.sha1(f"{model['glb']}|{model.get('name') or ''}".encode()).hexdigest()[:10]
        model["url"] = f"{base}/glb/{model['glb']}?v={tag}"
        model["swap"] = bool(pptx_model_edit.model_key(model.get("name") or ""))   # faqat katalog modeli almashadi
    version = int(deck.get("version") or 1)
    return web.json_response({"ok": True, "version": version, **info,
                              "bare": f"{base}/bare/{number}.jpg?v={deck.get('bare_version') or version}"},
                             headers={"Cache-Control": "no-store"})


async def deck_bare(request: web.Request) -> web.StreamResponse:
    from services import web_decks

    _, job = await _own_new_job(request)
    try:
        path = web_decks.bare_path(job["id"], int(request.match_info["n"]))
    except ValueError:
        return web.Response(status=404)
    if not os.path.exists(path):
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


async def deck_glb(request: web.Request) -> web.Response:
    from services import pptx_model_edit

    _, job = await _own_new_job(request)
    path, error = await _local(job)
    if error:
        return error
    try:
        data = await asyncio.to_thread(pptx_model_edit.glb_bytes, path, request.match_info["name"])
    except (pptx_model_edit.ModelEditError, OSError):
        return web.Response(status=404)
    return web.Response(body=data, content_type="model/gltf-binary",
                        headers={"Cache-Control": "private, max-age=86400"})


async def deck_models_save(request: web.Request) -> web.Response:
    """3D modelning yangi joyi, o'lchami, burilishi va o'sha holatdagi rasmi (brauzerda chizilgan PNG)."""
    from services import pptx_model_edit, web_decks

    api = _api()
    telegram_id, job = await _own_new_job(request)
    if api._limited(f"g3dmodel:{telegram_id}", 20, 60):
        return api._error("Too many saves. Please wait a minute.", 429, "rate")
    path, error = await _local(job)
    if error:
        return error
    data, pictures = {}, {}
    try:
        reader = await request.multipart()
        async for part in reader:
            if part.name == "data":
                data = json.loads(await part.text())
            elif part.name and part.name.startswith("png_"):
                pictures[int(part.name[4:])] = await part.read(decode=False)
                if len(pictures) > 12:
                    break
    except (ValueError, TypeError):
        return api._error("Bad request", 400, "bad_request")
    changes = data.get("changes")
    if not isinstance(changes, list) or not 0 < len(changes) <= 12:
        return api._error("Nothing to save.", 400, "bad_request")
    try:
        deck = await web_decks.pptx_models(job["id"], path, int(request.match_info["n"]), int(data.get("version") or 0),
                                           changes, pictures, bool(data.get("hide_labels")))
    except (ValueError, pptx_model_edit.ModelEditError) as exc:
        return api._error(str(exc) or "Could not save.", 409, "edit")
    except Exception:                                          # noqa: BLE001
        log.exception("3D model saqlanmadi (%s)", job["id"])
        return api._error("Could not save. Please try again later.", 500, "edit")
    _schedule_archive(job["id"])
    return web.json_response({"ok": True, "deck": web_decks.public(job["id"], deck)})


async def deck_candidates(request: web.Request) -> web.Response:
    """Modelni almashtirish uchun nomzodlar: mavzu tekshiruvi topgan modellar (mavzu bo'yicha) yoki `q` so'zi
    bo'yicha katalogdan qidiruv. Faqat serverda bor modellar."""
    from services import katalog3d, three_d_gate

    api = _api()
    telegram_id, job = await _own_new_job(request)
    params = job.get("params") or {}
    if isinstance(params, str):
        try:
            params = json.loads(params or "{}")
        except ValueError:
            params = {}
    query = re.sub(r"\s+", " ", str(request.query.get("q") or "")).strip()[:80]
    skip = str(request.query.get("skip") or "")
    have = katalog3d.mavjud()
    ids: List[str] = []
    if query:
        if api._limited(f"g3dcand:{telegram_id}", 30, 60):
            return api._error("Too many searches. Please wait a minute.", 429, "rate")
        ids = [m["id"] for m in await asyncio.to_thread(katalog3d.qidir, query, None, 40, False, True)]
    else:
        from services import web_decks

        deck = web_decks.load(job["id"]) or {}            # ish tugagach parametrlar tozalanadi — mavzu ish nomida
        topic = str(params.get("topic") or job.get("title") or deck.get("topic") or "")
        language = str(params.get("language") or deck.get("language") or "en")
        result = three_d_gate.cached(topic, language)
        if result is None and topic and not api._limited(f"g3dcand:{telegram_id}", 30, 60):
            try:
                result = await three_d_gate.check(topic, language)
            except Exception:                                   # noqa: BLE001
                log.warning("Global 3D: nomzodlar uchun mavzu tekshiruvi ishlamadi (%s)", job["id"])
                result = None
        result = result or {}
        ids = list(params.get("models") or []) + list(result.get("ids") or []) + list(result.get("choices") or [])
        if len(ids) < 6 and topic:
            ids += [m["id"] for m in await asyncio.to_thread(katalog3d.qidir, topic, None, 20, False, True)]
    seen, out = set(), []
    for mid in ids:
        if mid in seen or mid not in have or mid[:24] == skip[:24]:
            continue
        seen.add(mid)
        if not katalog3d.preview_yoli(mid) or katalog3d.sahna(mid):   # rasmsiz yoki ko'cha/xona skani
            continue
        seen.add(mid)
        out.append(_model_card(mid))
        if len(out) >= 16:
            break
    return web.json_response({"ok": True, "models": out}, headers={"Cache-Control": "no-store"})


async def deck_model_swap(request: web.Request) -> web.Response:
    """Sahifadagi 3D modelni katalogdagi boshqasiga almashtirish (shu model turgan hamma slaydlarda)."""
    from services import pptx_model_edit, web_decks

    api = _api()
    telegram_id, job = await _own_new_job(request)
    if api._limited(f"g3dswap:{telegram_id}", 10, 60):
        return api._error("Too many changes. Please wait a minute.", 429, "rate")
    path, error = await _local(job)
    if error:
        return error
    data = await api._json(request)
    try:
        number, frame_id = int(request.match_info["n"]), int(data.get("id"))
        new_key = str(data.get("model") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,80}", new_key):
            raise ValueError
        deck = await web_decks.pptx_swap(job["id"], path, number, int(data.get("version") or 0), frame_id, new_key)
    except (TypeError, ValueError):
        return api._error("Bad request", 400, "bad_request")
    except pptx_model_edit.ModelEditError as exc:
        return api._error(str(exc) or "Could not replace the model.", 409, "edit")
    except FileNotFoundError:
        return api._error("This model is not available right now.", 409, "edit")
    except Exception:                                          # noqa: BLE001
        log.exception("3D model almashtirilmadi (%s)", job["id"])
        return api._error("Could not replace the model. Please try again later.", 500, "edit")
    _schedule_archive(job["id"])
    return web.json_response({"ok": True, "deck": web_decks.public(job["id"], deck)})


def _schedule_archive(job_id: str) -> None:
    """Tahrirdan keyin faylni omborga qayta yuklash — bir necha saqlash bitta yuklash bo'ladi. Ko'rish havolasi
    yoqilgan bo'lsa — uning nusxasi ham yangilanadi (havolada oxirgi versiya ko'rinadi)."""
    from services import g3d_share
    g3d_share.schedule(job_id)
    old = _archive_tasks.pop(job_id, None)
    if old and not old.done():
        old.cancel()

    async def later():
        from database import web_store
        from services import web_archive
        try:
            await asyncio.sleep(ARCHIVE_DELAY)
            job = await web_store.get_job(job_id)
            path = (job or {}).get("result_path") or ""
            if job and path and os.path.exists(path):
                await web_archive.ensure(job, path)
        except asyncio.CancelledError:
            raise
        except Exception as exc:                                 # noqa: BLE001
            log.warning("Tahrirlangan 3D taqdimot omborga yuklanmadi (%s): %s", job_id, exc)
        finally:
            if _archive_tasks.get(job_id) is task:
                _archive_tasks.pop(job_id, None)

    task = asyncio.ensure_future(later())
    _archive_tasks[job_id] = task


async def deck_texts_save(request: web.Request) -> web.Response:
    _, job = await _own_new_job(request)
    _, error = await _local(job)                # fayl 1 soatdan keyin serverdan o'chgan bo'lsa — ombordan
    if error:
        return error
    response = await _api().deck_texts_save(request)
    if response.status == 200:
        _schedule_archive(request.match_info["id"])
    return response


def setup(app: web.Application) -> None:
    add = app.router.add_route
    add("GET", "/3d", page)
    add("GET", "/3d/", page)
    from webapp import g3d_seo                          # til sahifalari, kalit so'z sahifalari, namunalar, sitemap
    g3d_seo.setup(app)
    add("GET", "/api/v1/g3d/config", config_)
    add("POST", "/api/v1/g3d/hello", hello)
    add("POST", "/api/v1/g3d/upload", upload)
    add("GET", "/api/v1/g3d/uploads", uploads_list)
    add("GET", "/api/v1/g3d/files", files)
    add("GET", "/api/v1/g3d/billing", billing)
    add("GET", "/api/v1/g3d/upload/{id}", upload_get)
    add("GET", "/api/v1/g3d/upload/{id}/img/{what}.jpg", image)
    add("POST", "/api/v1/g3d/order", order)
    add("POST", "/api/v1/g3d/receipt", receipt)
    add("POST", "/api/v1/g3d/new/check", new_check)
    add("POST", "/api/v1/g3d/new", new_create)
    add("POST", "/api/v1/g3d/topup", topup)
    add("GET", "/api/v1/g3d/cut/{id}.png", cutout)
    add("POST", "/api/v1/g3d/deck/{id}/open", deck_open)
    add("POST", "/api/v1/g3d/deck/{id}/texts/{n}", deck_texts_save)
    add("GET", "/api/v1/g3d/deck/{id}/models/{n}", deck_models)
    add("POST", "/api/v1/g3d/deck/{id}/models/{n}", deck_models_save)
    add("POST", "/api/v1/g3d/deck/{id}/models/{n}/swap", deck_model_swap)
    add("GET", "/api/v1/g3d/deck/{id}/candidates", deck_candidates)
    add("GET", "/api/v1/g3d/thumb/{id}.jpg", deck_thumb)
    add("GET", "/api/v1/g3d/deck/{id}/bare/{n}.jpg", deck_bare)
    add("GET", "/api/v1/g3d/deck/{id}/glb/{name}", deck_glb)
    from webapp import g3d_share                        # havola orqali ko'rish: /p/<token>, slayd-shou, 3D Morph
    g3d_share.setup(app)
