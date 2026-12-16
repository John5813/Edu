"""Saytning umumiy ochiq qismi: uslub fayli, robots.txt, sitemap.xml, IndexNow kaliti va eski do'kon manzillari.

Do'kon olib tashlangach ham xizmat sahifalari (/taqdimot ...) va huquqiy sahifalar shu uslub va sayt xaritasidan
foydalanadi. Eski /shop/... havolalari (Google'da va odamlarning saqlaganlarida) 301 bilan mos xizmat sahifasiga
yo'naltiriladi; ko'rgazma rasmlari va do'kon API'si esa 410 «yo'q» qaytaradi.
"""

import hashlib
import html
import re
from pathlib import Path

from aiohttp import web

import webapp

_HERE = Path(__file__).parent
PAGES_CSS = _HERE / "pages.css"
CSS_URL = "/pages/style.css"
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{1,32}$")


def with_style_version(page: str) -> str:
    """Uslub havolasiga fayl mazmunidan olingan belgi qo'shadi: fayl o'zgarsa brauzer yangisini darhol yuklaydi."""
    try:
        version = hashlib.sha1(PAGES_CSS.read_bytes()).hexdigest()[:10]
    except OSError:
        return page
    return page.replace(f'href="{CSS_URL}"', f'href="{CSS_URL}?v={version}"')


def bot_url(payload: str = "") -> str:
    """Botga havola. Nom hali olinmagan bo'lsa bo'sh satr."""
    name = webapp.BOT_USERNAME or ""
    if not _USERNAME_RE.match(name):
        return ""
    return f"https://t.me/{name}" + (f"?start={payload}" if payload else "")


def origin(request: web.Request) -> str:
    """Sayt manzili (qidiruv tizimlari uchun havolalar to'liq bo'lishi kerak); proksi sarlavhalari hisobga olinadi."""
    scheme = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip()
    host = request.headers.get("X-Forwarded-Host", "").split(",")[0].strip()
    host = host or request.headers.get("Host", "") or webapp.WEBAPP_DOMAIN
    return f"{scheme or request.scheme}://{host}" if host else ""


def public_paths() -> list:
    """Sayt xaritasidagi va IndexNow e'lonidagi sahifalar."""
    from webapp.landing import LANDINGS
    from webapp.legal import PAGES as LEGAL_PAGES

    return (["/"] + [f"/{slug}" for slug in LANDINGS]
            + [f"{prefix}/{slug}" for prefix in ("", "/ru") for slug in LEGAL_PAGES])


async def handle_style(request: web.Request) -> web.Response:
    return web.FileResponse(PAGES_CSS, headers={
        "Content-Type": "text/css; charset=utf-8",
        "Cache-Control": "public, max-age=3600",
    })


async def handle_robots(request: web.Request) -> web.Response:
    base = origin(request)
    lines = [
        "User-agent: *",
        # Tahrirlovchi shaxsiy hujjatlar bilan ishlaydi — indekslanmasin.
        "Disallow: /edit",
        "Disallow: /api/",
        "Disallow: /app",
        "",
        f"Sitemap: {base}/sitemap.xml" if base else "",
    ]
    return web.Response(text="\n".join(filter(None, lines)) + "\n", content_type="text/plain")


async def handle_sitemap(request: web.Request) -> web.Response:
    base = html.escape(origin(request))
    urls = [f"  <url><loc>{base}{html.escape(path)}</loc></url>" for path in public_paths()]
    body = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(urls) + "\n</urlset>\n")
    return web.Response(text=body, content_type="application/xml")


async def handle_indexnow_key(request: web.Request) -> web.Response:
    from services.indexnow import indexnow_key

    return web.Response(text=indexnow_key(), content_type="text/plain")


# ─────────────────────────────────────────────── eski do'kon manzillari

def _landing_for(text: str) -> str:
    """Eski do'kon manzilidagi ish turidan (masalan «...-kurs-ishi» yoki /shop/tur/kurs-ishi) xizmat sahifasi."""
    from webapp.landing import LANDINGS

    text = (text or "").lower().strip("/")
    best = (0, "/")
    for slug, page in LANDINGS.items():
        for name in {slug} | {t.replace("_", "-") for t in page.get("types", ())}:
            matched = text == name or text.endswith("-" + name) or text.startswith(name + "/")
            if matched and len(name) > best[0]:          # eng uzun mos nom («premium-taqdimot» > «taqdimot»)
                best = (len(name), f"/{slug}")
    return best[1]


async def handle_old_shop(request: web.Request) -> web.Response:
    """Eski /shop sahifalari: 301 bilan mos xizmat sahifasiga (topilmasa — bosh sahifaga)."""
    rest = request.match_info.get("rest", "")
    if rest == "style.css":
        raise web.HTTPMovedPermanently(CSS_URL)
    if rest.startswith(("img/", "preview/")):
        raise web.HTTPGone(text="Bu rasm endi mavjud emas.")
    if rest.startswith("tur/"):
        target = _landing_for(rest[4:])
    elif rest.startswith("fan/") or not rest:
        target = "/"
    else:
        target = _landing_for(rest.split("/", 1)[1] if "/" in rest else "")
    raise web.HTTPMovedPermanently(target)


async def handle_old_shop_api(request: web.Request) -> web.Response:
    return web.json_response({"ok": False, "error": "Tayyor ishlar bo'limi yopilgan"}, status=410)


def setup_site_routes(app: web.Application) -> None:
    from services.indexnow import indexnow_key

    app.router.add_get(CSS_URL, handle_style)
    app.router.add_get("/robots.txt", handle_robots)
    app.router.add_get("/sitemap.xml", handle_sitemap)
    app.router.add_get(f"/{indexnow_key()}.txt", handle_indexnow_key)
    app.router.add_get("/shop", handle_old_shop)
    app.router.add_get("/shop/{rest:.*}", handle_old_shop)
    app.router.add_get("/api/shop/{rest:.*}", handle_old_shop_api)
