"""3D Slides: taqdimotni havola orqali ko'rsatish — slides3d.cloud/p/<token>.

- Egasi «My files» yoki tahrirlash oynasida «🔗 Share link» ni bosadi: havola yoqiladi/o'chiriladi
  (`POST /api/v1/g3d/deck/<id>/share`). O'chirilgan havola — 404. Ko'rish uchun kirish ham, to'lov ham kerak emas.
- Sahifa qidiruvga chiqmaydi (noindex), chatlarda esa sarlavha va 1-slayd rasmi bilan ko'rinadi (og:*).
- Slaydlar, modelsiz fon va GLB lar doimiy nusxadan beriladi (`services/g3d_share.py`); fayl nomlari mazmuniga
  qarab — Cloudflare va brauzer bir yil saqlaydi, tahrirdan keyin sahifa yangi fayllarni ko'rsatadi.
- Ko'rish, slayd-shou (butun ekran) va 3D Morph — brauzerda (`static/p3d.js`, `static/g3d/m3d.js`).
"""
import asyncio
import json
import logging
import os
import re
import secrets
from html import escape

from aiohttp import web

log = logging.getLogger(__name__)

PAGE = "share3d.html"
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,40}$")
LANGS = ("en", "ru", "uz", "kk")

TEXT = {
    "en": {"show": "Slideshow", "exit": "Exit", "prev": "Previous slide", "next": "Next slide",
           "made": "Made with 3D Slides", "create": "Create yours", "gone_t": "This link is not available",
           "gone_p": "The owner has turned it off, or the presentation was removed.", "home": "Go to 3D Slides",
           "hint": "← → keys, click or swipe to change slides", "nogl": "3D is not supported in this browser — showing pictures."},
    "ru": {"show": "Слайд-шоу", "exit": "Выйти", "prev": "Предыдущий слайд", "next": "Следующий слайд",
           "made": "Сделано в 3D Slides", "create": "Создать свою", "gone_t": "Ссылка недоступна",
           "gone_p": "Владелец отключил её, или презентация удалена.", "home": "Перейти в 3D Slides",
           "hint": "Клавиши ← →, клик или свайп — смена слайдов", "nogl": "Браузер не поддерживает 3D — показываем картинки."},
    "uz": {"show": "Slayd-shou", "exit": "Chiqish", "prev": "Oldingi slayd", "next": "Keyingi slayd",
           "made": "3D Slides da yaratilgan", "create": "O'zingiznikini yarating", "gone_t": "Havola mavjud emas",
           "gone_p": "Egasi uni o'chirib qo'ygan yoki taqdimot o'chirilgan.", "home": "3D Slides ga o'tish",
           "hint": "← → tugmalari, bosish yoki surish — slaydni almashtirish",
           "nogl": "Brauzer 3D ni ko'rsatmaydi — rasmlar ko'rsatilmoqda."},
    "kk": {"show": "Слайд-шоу", "exit": "Шығу", "prev": "Алдыңғы слайд", "next": "Келесі слайд",
           "made": "3D Slides-та жасалған", "create": "Өзіңізге жасаңыз", "gone_t": "Сілтеме қолжетімсіз",
           "gone_p": "Иесі оны өшірген немесе презентация жойылған.", "home": "3D Slides-қа өту",
           "hint": "← → пернелері, басу немесе сырғыту — слайдты ауыстыру",
           "nogl": "Браузер 3D-ны көрсетпейді — суреттер көрсетілуде."},
}


def _api():
    from webapp import api
    return api


def _g3d():
    from webapp import global3d_api
    return global3d_api


def lang_of(request: web.Request) -> str:
    """Brauzer tili (Accept-Language) — en / ru / uz / kk."""
    want = str(request.query.get("lang") or "").lower()
    if want in LANGS:
        return want
    for part in str(request.headers.get("Accept-Language") or "").lower().split(","):
        code = part.split(";")[0].strip()[:2]
        if code in LANGS:
            return code
    return "en"


def share_url(token: str) -> str:
    return _g3d().portal_url(f"/p/{token}")


def _m3d_src() -> str:
    from webapp.api import SITE_DIR
    try:
        tag = format((SITE_DIR / "static" / "g3d" / "m3d.js").stat().st_mtime_ns // 1000, "x")
    except OSError:
        tag = "0"
    return f"/static/g3d/m3d.js?v={tag}"


def _json_script(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")


def _gone(request: web.Request) -> web.Response:
    lang = lang_of(request)
    s = TEXT[lang]
    html = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(s["gone_t"])} · 3D Slides</title>'
            f'<link rel="stylesheet" href="/static/p3d.css"></head><body class="pv-gone"><main><h1>{escape(s["gone_t"])}</h1>'
            f'<p>{escape(s["gone_p"])}</p><a class="pv-cta" href="{escape(_g3d().portal_url("/?src=share"))}">'
            f'{escape(s["home"])} →</a></main></body></html>')
    return web.Response(status=404, text=_api().versioned_text(html), content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


async def _live(token: str):
    """Yoqilgan havola va uning nusxasi. Bo'lmasa — (None, None)."""
    from database import global3d as store
    from services import g3d_share

    if not _TOKEN.match(token or ""):
        return None, None
    share = await store.share_by_token(token)
    if not share or not share["enabled"]:
        return None, None
    data = g3d_share.manifest(share["job_id"])
    if data is None or data.get("format") != g3d_share.FORMAT:
        # Nusxa yo'qolgan (server ko'chirilgan) yoki eski turdagi — qayta yig'iladi (bo'lmasa eskisi ko'rsatiladi).
        data = await _rebuild(share["job_id"]) or data
    return (share, data) if data and data.get("slides") else (None, None)


async def _rebuild(job_id: str):
    from database import web_store
    from services import g3d_share

    job = await web_store.get_job(job_id)
    if not job:
        return None
    try:
        path, error = await _g3d()._local(job)
        if error:
            return None
        return await g3d_share.build(job, path)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("Ko'rish nusxasi yig'ilmadi (%s): %s", job_id, exc)
        return None


async def viewer(request: web.Request) -> web.StreamResponse:
    token = request.match_info["token"]
    g3d = _g3d()
    if not g3d.is_portal_host(request):              # edufayl.org/p/... → slides3d.cloud/p/...
        raise web.HTTPFound(share_url(token) if _TOKEN.match(token or "") else g3d.portal_url("/"))
    share, data = await _live(token)
    if not share:
        return _gone(request)
    lang = lang_of(request)
    s = TEXT[lang]
    base = f"/p/{token}/"
    title = (data.get("title") or "").strip() or "3D Slides"
    first = data["slides"][0]
    image = g3d.portal_url(base + first["shot"])
    page = {"base": base, "ratio": data.get("ratio") or 16 / 9, "slides": data["slides"], "title": title,
            "m3d": _m3d_src(), "t": s, "lang": lang}
    from webapp.api import SITE_DIR
    html = (SITE_DIR / PAGE).read_text(encoding="utf-8")
    fills = {
        "lang": lang, "title": escape(title), "url": escape(share_url(token)), "image": escape(image),
        "first": escape(base + first["shot"]), "ratio": str(page["ratio"]), "count": str(len(data["slides"])),
        "show": escape(s["show"]), "exit": escape(s["exit"]), "prev": escape(s["prev"]), "next": escape(s["next"]),
        "made": escape(s["made"]), "create": escape(s["create"]), "hint": escape(s["hint"]),
        "home": escape(g3d.portal_url("/?src=share")), "data": _json_script(page),
        "desc": escape(f'{s["made"]} · {len(data["slides"])} slides'),
    }
    html = re.sub(r"\{\{(\w+)\}\}", lambda m: fills.get(m.group(1), m.group(0)), html)
    return web.Response(text=_api().versioned_text(html), content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow",
                                 "Referrer-Policy": "same-origin"})


async def asset(request: web.Request) -> web.StreamResponse:
    """Slayd rasmi yoki GLB. Nomi mazmunidan olingan — o'zgarmaydi (bir yil keshlanadi)."""
    from database import global3d as store
    from services import g3d_share

    token = request.match_info["token"]
    share = await store.share_by_token(token) if _TOKEN.match(token or "") else None
    if not share or not share["enabled"]:
        return web.Response(status=404, headers={"Cache-Control": "no-store"})
    path = g3d_share.file_path(share["job_id"], request.match_info["kind"], request.match_info["name"])
    if not path:
        return web.Response(status=404, headers={"Cache-Control": "no-store"})
    kind = "model/gltf-binary" if path.endswith(".glb") else "image/jpeg"
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable",
                                           "Content-Type": kind, "X-Robots-Tag": "noindex"})


async def share_get(request: web.Request) -> web.Response:
    from database import global3d as store

    _, job = await _g3d()._own_new_job(request)
    share = await store.share_of(job["id"])
    on = bool(share and share["enabled"])
    return web.json_response({"ok": True, "on": on, "url": share_url(share["token"]) if share else ""},
                             headers={"Cache-Control": "no-store"})


async def share_set(request: web.Request) -> web.Response:
    """Havolani yoqish/o'chirish. Yoqilganda nusxa joriy taqdimotdan yig'iladi (birinchi marta bir necha soniya)."""
    from database import global3d as store
    from services import g3d_share

    api, g3d = _api(), _g3d()
    telegram_id, job = await g3d._own_new_job(request)
    if api._limited(f"g3dshare:{telegram_id}", 20, 60):
        return api._error("Too many changes. Please wait a minute.", 429, "rate")
    data = await api._json(request)
    on = bool(data.get("on"))
    if on:
        path, error = await g3d._local(job)
        if error:
            return error
        have = g3d_share.manifest(job["id"])
        if not have or have.get("format") != g3d_share.FORMAT \
                or have.get("source") != await asyncio.to_thread(g3d_share.source_tag, path):
            try:
                await g3d_share.build(job, path)
            except Exception:                                      # noqa: BLE001
                log.exception("Ko'rish havolasi uchun nusxa yig'ilmadi (%s)", job["id"])
                return api._error("Could not create the link. Please try again later.", 500, "share")
    share = await store.set_share(job["id"], telegram_id, on, secrets.token_urlsafe(16))
    return web.json_response({"ok": True, "on": bool(share["enabled"]), "url": share_url(share["token"])},
                             headers={"Cache-Control": "no-store"})


def setup(app: web.Application) -> None:
    add = app.router.add_route
    add("GET", "/api/v1/g3d/deck/{id}/share", share_get)
    add("POST", "/api/v1/g3d/deck/{id}/share", share_set)
    add("GET", "/p/{token}", viewer)
    add("GET", "/p/{token}/{kind:[ig]}/{name}", asset)
