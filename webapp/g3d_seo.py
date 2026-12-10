"""3D Slides (slides3d.cloud) — qidiruv tizimlari uchun sahifalar.

* Bosh sahifa 10 tilda: `/`, `/ru/`, `/uz/`, `/kk/`, `/es/`, `/de/`, `/pl/`, `/tr/`, `/fr/`, `/it/`. Ilova (SPA) o'sha
  `global3d.html`; serverda har tilga o'z title/description/canonical/hreflang/og va JSON-LD, sahifa ichida esa
  JS'siz ham o'qiladigan matn (h1, qanday ishlaydi, narx, namunalar, savol-javob) chiziladi.
* Kalit so'z sahifalari (`g3d_seo_text.PAGES`) va namunalar (`/examples/`, `/examples/<slug>`) — oddiy HTML.
* Faqat portal domenida: robots.txt, sitemap index → /sitemap-3d.xml (hreflang bilan), /llms.txt, manifest,
  `/3d` → `/` (301), do'kon sahifalari → edufayl.org (301). edufayl.org dagi sayt xaritasi o'zgarmaydi.

Brauzer tili (Accept-Language) hech qachon majburan yo'naltirmaydi — sahifada faqat taklif chiqadi (g3d.js)."""
from __future__ import annotations

import html
import json
import os
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from aiohttp import web

from webapp.g3d_examples import BY_SLUG, EXAMPLES
from webapp.g3d_seo_text import HOME, LANGS, PAGES, UI

SITE_NAME = "3D Slides"
EXAMPLE_DIR = Path(__file__).parent / "site" / "static" / "g3d" / "examples"
_STAMP = date.fromtimestamp(Path(__file__).with_name("g3d_seo_text.py").stat().st_mtime).isoformat()

e = html.escape


# ─────────────────────────────────────────────────────────────── yordamchilar

def _portal(request: web.Request) -> bool:
    from webapp.global3d_api import is_portal_host
    return is_portal_host(request)


def base_url(request: web.Request) -> str:
    """Kanonik manzillar uchun domen: portal domeni (https://slides3d.cloud), bo'lmasa so'rovning o'zi."""
    import services.global3d as g3d
    domain = g3d.portal_domain()
    if domain and _portal(request):
        return f"https://{domain}"
    from webapp.store import _origin
    return _origin(request)


def main_site() -> str:
    """O'zbek sayti (do'kon shu yerda). Portal domenidagi do'kon havolalari shu yerga yo'naltiriladi."""
    return (os.getenv("MAIN_SITE_URL") or "https://edufayl.org").rstrip("/")


def price() -> str:
    try:
        from services.global3d import orders
        value = float(orders.new_price_usd())
    except Exception:                                   # noqa: BLE001
        value = 2.0
    return f"{value:g}"


def home_path(lang: str) -> str:
    return LANGS[lang]["prefix"] + "/"


def home_urls() -> Dict[str, str]:
    return {lang: home_path(lang) for lang in LANGS}


def group_urls(group: str) -> Dict[str, str]:
    return {conf["lang"]: path for path, conf in PAGES.items() if group and conf["group"] == group}


def lang_pages(lang: str) -> List[str]:
    return [path for path, conf in PAGES.items() if conf["lang"] == lang]


def _versioned(text: str) -> str:
    from webapp import api
    return api.versioned_text(text)


def _jsonld(data) -> str:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def _img(slug: str, n: int = 1) -> str:
    return f"/static/g3d/examples/{slug}/{n:02d}.jpg"


def _slide_count(slug: str) -> int:
    folder = EXAMPLE_DIR / slug
    return len(list(folder.glob("*.jpg"))) if folder.is_dir() else 0


def _slide_alt(example: dict, n: int) -> str:
    slides = example["slides"]
    if n <= len(slides):
        s = slides[n - 1]
        return f'{example["title"]} — slide {n}: {s.get("title", "")}'
    return f'{example["title"]} — slide {n}: 3D model credits'


def head(base: str, lang: str, title: str, description: str, path: str, alternates: Optional[Dict[str, str]] = None,
         image: str = "/static/g3d/after.jpg", image_alt: str = "", ld: Optional[list] = None) -> str:
    """<head> ichidagi qidiruv teglari: title, description, canonical, hreflang (+ x-default), og, twitter, JSON-LD."""
    url = base + path
    out = [f"<title>{e(title)}</title>",
           f'<meta name="description" content="{e(description)}">',
           f'<link rel="canonical" href="{e(url)}">']
    if alternates and len(alternates) > 1:
        for code, alt in alternates.items():
            out.append(f'<link rel="alternate" hreflang="{code}" href="{e(base + alt)}">')
        default = alternates.get("en") or next(iter(alternates.values()))
        out.append(f'<link rel="alternate" hreflang="x-default" href="{e(base + default)}">')
    img = image if image.startswith("http") else base + image
    out += [f'<meta property="og:type" content="website">',
            f'<meta property="og:site_name" content="{SITE_NAME}">',
            f'<meta property="og:locale" content="{LANGS[lang]["locale"]}">',
            f'<meta property="og:title" content="{e(title)}">',
            f'<meta property="og:description" content="{e(description)}">',
            f'<meta property="og:url" content="{e(url)}">',
            f'<meta property="og:image" content="{e(img)}">',
            f'<meta property="og:image:alt" content="{e(image_alt or title)}">',
            '<meta name="twitter:card" content="summary_large_image">',
            f'<meta name="twitter:title" content="{e(title)}">',
            f'<meta name="twitter:description" content="{e(description)}">',
            f'<meta name="twitter:image" content="{e(img)}">',
            '<link rel="icon" type="image/png" sizes="128x128" href="/static/g3d/icon.png">',
            '<link rel="apple-touch-icon" href="/static/g3d/icon.png">',
            '<link rel="manifest" href="/site.webmanifest">']
    out += [_jsonld(item) for item in (ld or [])]
    return "\n".join(out)


def _org(base: str) -> dict:
    return {"@context": "https://schema.org", "@type": "Organization", "name": SITE_NAME, "url": base + "/",
            "logo": base + "/static/g3d/icon.png"}


def _app(base: str, lang: str, description: str) -> dict:
    return {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": SITE_NAME,
            "applicationCategory": "PresentationApplication", "operatingSystem": "Web",
            "url": base + home_path(lang), "description": description, "inLanguage": lang,
            "image": base + "/static/g3d/after.jpg",
            "offers": {"@type": "Offer", "price": f"{float(price()):.2f}", "priceCurrency": "USD"}}


def _faq(items) -> dict:
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                           for q, a in items]}


def _howto(base: str, lang: str, t: dict) -> dict:
    return {"@context": "https://schema.org", "@type": "HowTo", "name": t["h1"], "inLanguage": lang,
            "totalTime": "PT5M", "estimatedCost": {"@type": "MonetaryAmount", "currency": "USD", "value": price()},
            "step": [{"@type": "HowToStep", "position": i, "name": name, "text": text,
                      "url": f"{base}{home_path(lang)}#how"} for i, (name, text) in enumerate(t["steps"], 1)]}


def _crumbs(base: str, items) -> dict:
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": name, "item": base + path}
                                for i, (name, path) in enumerate(items, 1)]}


def _ui(lang: str, key: str) -> str:
    return UI.get(lang, {}).get(key) or UI["en"][key]


# ─────────────────────────────────────────────────────────────── bo'laklar

def _steps(t: dict) -> str:
    return ('<ol class="g-seo-steps">' + "".join(f"<li><b>{e(a)}</b><p>{e(b)}</p></li>" for a, b in t["steps"])
            + "</ol>")


def _why(t: dict) -> str:
    return ('<div class="g-seo-why">' + "".join(f'<div class="g-card"><h3>{e(a)}</h3><p>{e(b)}</p></div>'
                                               for a, b in t["why"]) + "</div>")


def _faq_html(items) -> str:
    return '<div class="g-faq">' + "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>"
                                           for q, a in items) + "</div>"


def _example_cards(slugs: List[str]) -> str:
    cards = []
    for slug in slugs:
        ex = BY_SLUG[slug]
        cards.append(f'<a class="g-card g-seo-ex" href="/examples/{slug}">'
                     f'<img src="{_img(slug)}" alt="{e(_slide_alt(ex, 1))}" width="1200" height="675" loading="lazy">'
                     f'<b>{e(ex["title"])}</b><small>{e(ex["subject"])}</small></a>')
    return '<div class="g-seo-exs">' + "".join(cards) + "</div>"


def _lang_links(urls: Dict[str, str], current: str) -> str:
    return '<ul class="g-seo-langs">' + "".join(
        f'<li><a href="{e(path)}" hreflang="{code}" lang="{code}"' + (' aria-current="page"' if code == current else "")
        + f'>{e(LANGS[code]["name"])}</a></li>' for code, path in urls.items()) + "</ul>"


def _more_links(lang: str, skip: str = "") -> str:
    links = [(path, PAGES[path]["h1"]) for path in lang_pages(lang) if path != skip]
    if lang != "en":
        links += [(path, PAGES[path]["h1"]) for path in lang_pages("en")]
    links.append(("/examples/", "3D presentation examples"))
    return '<ul class="g-seo-more">' + "".join(f'<li><a href="{e(p)}">{e(n)}</a></li>' for p, n in links) + "</ul>"


def _price(t: dict) -> str:
    return f'<p class="g-seo-price">{e(t["price"].replace("${price}", "$" + price()))}</p>'


# ─────────────────────────────────────────────────────────────── bosh sahifa (SPA)

def fill_portal(text: str, request: web.Request, lang: str = "en") -> str:
    """global3d.html dagi `<!--seo-*-->` joylarini to'ldiradi. Portal domenidan tashqarida (edufayl.org/3d) — faqat
    sarlavha teglari, hreflang va sahifa matnisiz (u yerda til sahifalari yo'q)."""
    t = HOME[lang]
    base = base_url(request)
    portal = _portal(request)
    path = home_path(lang) if portal else "/3d"
    ld = [_org(base), _app(base, lang, t["description"]), _faq(t["faq"]), _howto(base, lang, t)] if portal else []
    head_html = head(base, lang, t["title"], t["description"], path, home_urls() if portal else None,
                     image_alt=t["hero_alt"], ld=ld)
    text = text.replace('<html lang="en">', f'<html lang="{lang}">', 1).replace("<!--seo-head-->", head_html, 1)
    if not portal:
        return text.replace("<!--seo-body-->", "", 1).replace("<!--seo-script-->", "", 1)
    body = (
        '<section class="g-seo" id="seo">'
        f'<div class="g-wrap g-seo-hero" id="seo-hero"><h1 class="g-h1">{e(t["h1"])}</h1>'
        f'<p class="g-lead">{e(t["lead"])}</p>'
        f'<p class="g-seo-cta"><a class="g-btn" href="#/new">{e(t["cta"])}</a> '
        f'<a class="g-btn g-ghost" href="#examples">{e(t["examples_cta"])}</a></p>'
        f'<img src="/static/g3d/after.jpg" alt="{e(t["hero_alt"])}" width="1280" height="720"></div>'
        f'<div class="g-wrap"><section id="how"><h2 class="g-h2">{e(t["how_h"])}</h2>{_steps(t)}</section>'
        f'<section><h2 class="g-h2">{e(t["why_h"])}</h2>{_why(t)}</section>'
        f'<section id="price"><h2 class="g-h2">{e(t["price_h"])}</h2>{_price(t)}</section>'
        f'<section id="examples"><h2 class="g-h2">{e(t["examples_h"])}</h2>{_example_cards([x["slug"] for x in EXAMPLES])}'
        f'<p><a href="/examples/">{e(_ui(lang, "examples"))} →</a></p></section>'
        f'<section id="faq"><h2 class="g-h2">{e(t["faq_h"])}</h2>{_faq_html(t["faq"])}</section>'
        f'<section><h2 class="g-h2">{e(t["more_h"])}</h2>{_more_links(lang)}</section>'
        f'<nav aria-label="{e(t["langs_h"])}"><h2 class="g-h2">{e(t["langs_h"])}</h2>{_lang_links(home_urls(), lang)}</nav>'
        "</div></section>")
    seo = {"lang": lang, "urls": home_urls(), "hints": {code: _ui(code, "hint") for code in LANGS}}
    script = f"<script>window.G3D_SEO={json.dumps(seo, ensure_ascii=False)};</script>"
    return text.replace("<!--seo-body-->", body, 1).replace("<!--seo-script-->", script, 1)


def lang_home(lang: str):
    async def handler(request: web.Request) -> web.StreamResponse:
        if not _portal(request):
            raise web.HTTPNotFound()
        if not request.path.endswith("/"):
            raise web.HTTPMovedPermanently(home_path(lang) + (f"?{request.query_string}" if request.query_string else ""))
        from webapp.global3d_api import page
        return await page(request, lang)
    return handler


# ─────────────────────────────────────────────────────────────── oddiy sahifalar

_SHELL = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#ffffff">
<meta name="google" content="notranslate">
{head}
<link rel="preload" href="/static/fonts/jakarta-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/static/g3d.css">
</head>
<body class="g-seo-page">
<header class="g-seo-top"><div class="g-wrap"><a class="g-logo" href="{home}"><span class="g-cube" aria-hidden="true"></span><b>3D Slides</b></a>
<a class="g-btn g-btn-sm" href="{home}#/new">{cta}</a></div></header>
<main class="g-wrap g-seo-main">
{crumbs}
{body}
</main>
<footer class="g-foot"><span class="g-foot-links"><a href="{home}">3D Slides</a> · <a href="/examples/">{examples}</a> · <a href="/ru/oferta">Terms</a> · <a href="/ru/tolov-va-qaytarish">Payments &amp; refunds</a></span></footer>
</body>
</html>
"""


def _shell(lang: str, head_html: str, crumbs: List[tuple], body: str) -> web.Response:
    nav = ('<nav class="g-seo-crumbs" aria-label="Breadcrumb">'
           + " › ".join(f'<a href="{e(p)}">{e(n)}</a>' if i < len(crumbs) - 1 else f"<span>{e(n)}</span>"
                        for i, (n, p) in enumerate(crumbs)) + "</nav>")
    text = _SHELL.format(lang=lang, head=head_html, home=home_path(lang), cta=e(HOME[lang]["cta"]), crumbs=nav,
                         body=body, examples=e(_ui(lang, "examples")))
    return web.Response(text=_versioned(text), content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "public, max-age=600"})


def keyword_page(path: str):
    conf = PAGES[path]
    lang = conf["lang"]

    async def handler(request: web.Request) -> web.StreamResponse:
        if not _portal(request):
            raise web.HTTPNotFound()
        t, base = HOME[lang], base_url(request)
        crumbs = [(_ui(lang, "home"), home_path(lang)), (conf["h1"], path)]
        cover = conf["examples"][0]
        ld = [_crumbs(base, crumbs), _faq(conf["faq"]), _app(base, lang, conf["description"])]
        head_html = head(base, lang, conf["title"], conf["description"], path, group_urls(conf["group"]) or None,
                         image=_img(cover), image_alt=_slide_alt(BY_SLUG[cover], 1), ld=ld)
        body = (f'<h1 class="g-h1">{e(conf["h1"])}</h1>'
                + "".join(f'<p class="g-lead">{e(p)}</p>' for p in conf["intro"])
                + f'<p class="g-seo-cta"><a class="g-btn" href="{home_path(lang)}#/new">{e(t["cta"])}</a></p>'
                + f'<figure class="g-seo-fig"><img src="{_img(cover)}" alt="{e(_slide_alt(BY_SLUG[cover], 1))}" '
                  f'width="1200" height="675"></figure>'
                + "".join(f'<section><h2 class="g-h2">{e(h)}</h2><p>{e(p)}</p></section>' for h, p in conf["sections"])
                + f'<section><h2 class="g-h2">{e(t["how_h"])}</h2>{_steps(t)}</section>'
                + f'<section><h2 class="g-h2">{e(t["why_h"])}</h2>{_why(t)}</section>'
                + f'<section><h2 class="g-h2">{e(t["examples_h"])}</h2>{_example_cards(conf["examples"])}</section>'
                + f'<section><h2 class="g-h2">{e(t["price_h"])}</h2>{_price(t)}</section>'
                + f'<section><h2 class="g-h2">{e(t["faq_h"])}</h2>{_faq_html(conf["faq"])}</section>'
                + f'<p class="g-seo-cta"><a class="g-btn" href="{home_path(lang)}#/new">{e(t["cta"])}</a></p>'
                + f'<section><h2 class="g-h2">{e(t["more_h"])}</h2>{_more_links(lang, path)}</section>'
                + (f'<nav aria-label="{e(t["langs_h"])}"><h2 class="g-h2">{e(t["langs_h"])}</h2>'
                   f'{_lang_links(group_urls(conf["group"]), lang)}</nav>' if conf["group"] else ""))
        return _shell(lang, head_html, crumbs, body)
    return handler


async def examples_index(request: web.Request) -> web.StreamResponse:
    if not _portal(request):
        raise web.HTTPNotFound()
    if request.path == "/examples":
        raise web.HTTPMovedPermanently("/examples/")
    base, t = base_url(request), HOME["en"]
    title = "3D Presentation Examples — PowerPoint slides with 3D models | 3D Slides"
    description = ("Free 3D presentation examples made with 3D Slides: the Solar System, an animal cell, DNA, "
                   "volcanoes, molecules and geometric shapes. View the slides and download the .pptx.")
    crumbs = [("Home", "/"), ("Examples", "/examples/")]
    head_html = head(base, "en", title, description, "/examples/", image=_img(EXAMPLES[0]["slug"]),
                     ld=[_crumbs(base, crumbs)])
    items = "".join(
        f'<article class="g-card g-seo-exrow"><a href="/examples/{x["slug"]}"><img src="{_img(x["slug"])}" '
        f'alt="{e(_slide_alt(x, 1))}" width="1200" height="675" loading="lazy"></a><div><h2>'
        f'<a href="/examples/{x["slug"]}">{e(x["title"])}</a></h2><p>{e(x["description"])}</p>'
        f'<p><a href="/examples/{x["slug"]}">{e(UI["en"]["open"])} →</a> · '
        f'<a href="/static/g3d/examples/{x["slug"]}.pptx" download>{e(UI["en"]["download"])}</a></p></div></article>'
        for x in EXAMPLES)
    body = ('<h1 class="g-h1">3D presentation examples</h1>'
            '<p class="g-lead">Every example below was made by 3D Slides from a short topic. Open one to see all '
            'slides, or download the PowerPoint file: in PowerPoint for Microsoft 365 the 3D models rotate and move '
            'with Morph transitions.</p>'
            f'<div class="g-seo-list">{items}</div>'
            f'<p class="g-seo-cta"><a class="g-btn" href="/#/new">{e(t["cta"])}</a></p>'
            f'<section><h2 class="g-h2">{e(t["more_h"])}</h2>{_more_links("en")}</section>')
    return _shell("en", head_html, crumbs, body)


async def example_page(request: web.Request) -> web.StreamResponse:
    if not _portal(request):
        raise web.HTTPNotFound()
    ex = BY_SLUG.get(request.match_info["slug"])
    if not ex:
        raise web.HTTPNotFound()
    base, t, slug = base_url(request), HOME["en"], ex["slug"]
    path = f"/examples/{slug}"
    crumbs = [("Home", "/"), ("Examples", "/examples/"), (ex["title"], path)]
    count = _slide_count(slug) or len(ex["slides"])
    doc = {"@context": "https://schema.org", "@type": "PresentationDigitalDocument", "name": ex["title"],
           "description": ex["description"], "inLanguage": "en", "url": base + path, "isAccessibleForFree": True,
           "about": ex["subject"], "image": [base + _img(slug, n) for n in range(1, count + 1)],
           "encodingFormat": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
           "publisher": {"@type": "Organization", "name": SITE_NAME, "url": base + "/"}}
    head_html = head(base, "en", f'{ex["title"]} — free PowerPoint example | 3D Slides', ex["description"], path,
                     image=_img(slug), image_alt=_slide_alt(ex, 1), ld=[_crumbs(base, crumbs), doc])
    slides = []
    for n in range(1, count + 1):
        s = ex["slides"][n - 1] if n <= len(ex["slides"]) else {"title": "3D model credits"}
        notes = [p for p in s.get("points", [])] + [f'{x["value"]} — {x["label"]}' for x in s.get("stats", [])] \
            + [f'{x["name"]}: {x["text"]}' for x in s.get("items", [])]
        if s.get("subtitle"):
            notes.insert(0, s["subtitle"])
        slides.append(f'<figure class="g-card g-seo-slide"><img src="{_img(slug, n)}" alt="{e(_slide_alt(ex, n))}" '
                      f'width="1200" height="675" loading="{"eager" if n == 1 else "lazy"}"><figcaption>'
                      f'<b>{n}. {e(s.get("title", ""))}</b>'
                      + ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in notes) + "</ul>" if notes else "")
                      + "</figcaption></figure>")
    others = [x["slug"] for x in EXAMPLES if x["slug"] != slug][:3]
    body = (f'<h1 class="g-h1">{e(ex["title"])}</h1><p class="g-lead">{e(ex["description"])}</p>'
            f'<p class="g-seo-cta"><a class="g-btn" href="/static/g3d/examples/{slug}.pptx" download>'
            f'⬇ {e(UI["en"]["download"])}</a> <a class="g-btn g-ghost" href="/#/new">{e(UI["en"]["make_own"])}</a></p>'
            f'<p class="g-note">{count} slides · {e(ex["subject"])} · PowerPoint (.pptx). The 3D models rotate in '
            'PowerPoint for Microsoft 365 and PowerPoint 2019 or newer; other apps show a still picture.</p>'
            f'<section><h2 class="g-h2">{e(UI["en"]["slides"])}</h2><div class="g-seo-slides">{"".join(slides)}</div>'
            '</section>'
            f'<section><h2 class="g-h2">{e(t["how_h"])}</h2>{_steps(t)}</section>'
            f'<p class="g-seo-cta"><a class="g-btn" href="/#/new">{e(UI["en"]["make_own"])}</a></p>'
            f'<section><h2 class="g-h2">More examples</h2>{_example_cards(others)}'
            f'<p><a href="/examples/">{e(UI["en"]["all_examples"])} →</a></p></section>')
    return _shell("en", head_html, crumbs, body)


# ─────────────────────────────────────────────────────────────── robots, sitemap va boshqalar

def robots_text(base: str) -> str:
    return "\n".join([
        "User-agent: *",
        "Allow: /",
        "Allow: /api/v1/g3d/config",
        "Disallow: /api/",
        "Disallow: /edit",
        "Disallow: /app",
        "",
        f"Sitemap: {base}/sitemap.xml",
    ]) + "\n"


def sitemap_index(base: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <sitemap><loc>{e(base)}/sitemap-3d.xml</loc><lastmod>{_STAMP}</lastmod></sitemap>\n"
            "</sitemapindex>\n")


def sitemap_3d(base: str) -> str:
    rows = []

    def url(path: str, alternates: Optional[Dict[str, str]] = None, images: Optional[List[str]] = None):
        alt = ""
        if alternates and len(alternates) > 1:
            alt = "".join(f'<xhtml:link rel="alternate" hreflang="{c}" href="{e(base + p)}"/>'
                          for c, p in alternates.items())
            default = alternates.get("en") or next(iter(alternates.values()))
            alt += f'<xhtml:link rel="alternate" hreflang="x-default" href="{e(base + default)}"/>'
        imgs = "".join(f"<image:image><image:loc>{e(base + i)}</image:loc></image:image>" for i in images or [])
        rows.append(f"  <url><loc>{e(base + path)}</loc><lastmod>{_STAMP}</lastmod>{alt}{imgs}</url>")

    for lang in LANGS:
        url(home_path(lang), home_urls(), ["/static/g3d/after.jpg"])
    for path, conf in PAGES.items():
        url(path, group_urls(conf["group"]) or None, [_img(conf["examples"][0])])
    url("/examples/", None, [_img(x["slug"]) for x in EXAMPLES])
    for x in EXAMPLES:
        url(f'/examples/{x["slug"]}', None,
            [_img(x["slug"], n) for n in range(1, (_slide_count(x["slug"]) or len(x["slides"])) + 1)])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml" '
            'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def llms_text(base: str) -> str:
    t = HOME["en"]
    lines = [f"# {SITE_NAME}", "", f"> {t['description']}", "",
             f"{SITE_NAME} is a web app ({base}/) that turns a topic into a PowerPoint (.pptx) presentation with real, "
             "rotating 3D models, labels and Morph transitions. Slides can be edited on the site (text, text size, "
             f"3D model position, size, rotation, model swap). Price: first presentation free, then ${price()} per "
             "presentation, no subscription. 3D models come from open museum and Sketchfab collections (CC0 / CC BY) "
             "and own educational models; authors are credited on the last slide.", "",
             "## Pages"]
    lines += [f"- [{HOME[lang]['h1']}]({base}{home_path(lang)}): {LANGS[lang]['name']}" for lang in LANGS]
    lines += [f"- [{conf['h1']}]({base}{path})" for path, conf in PAGES.items()]
    lines += ["", "## Examples", f"- [All examples]({base}/examples/)"]
    lines += [f"- [{x['title']}]({base}/examples/{x['slug']}): {x['description']}" for x in EXAMPLES]
    return "\n".join(lines) + "\n"


def manifest(base: str) -> str:
    return json.dumps({"name": SITE_NAME, "short_name": SITE_NAME, "start_url": "/", "display": "standalone",
                       "background_color": "#ffffff", "theme_color": "#ffffff",
                       "icons": [{"src": "/static/g3d/icon.png", "sizes": "128x128", "type": "image/png"}]})


def _shop_path(path: str) -> bool:
    """Portal domenida o'zbek do'koni va landinglari bo'lmasin — ular edufayl.org ga ko'chiriladi."""
    if path == "/shop" or path.startswith("/shop/"):
        return True
    try:
        from webapp.landing import LANDINGS
        return path.strip("/") in LANDINGS
    except Exception:                                   # noqa: BLE001
        return False


@web.middleware
async def portal_middleware(request: web.Request, handler):
    if request.method in ("GET", "HEAD") and _portal(request):
        path = request.path
        base = base_url(request)
        plain = {"Cache-Control": "public, max-age=3600"}
        if path == "/robots.txt":
            return web.Response(text=robots_text(base), content_type="text/plain", headers=plain)
        if path == "/sitemap.xml":
            return web.Response(text=sitemap_index(base), content_type="application/xml", headers=plain)
        if path == "/sitemap-3d.xml":
            return web.Response(text=sitemap_3d(base), content_type="application/xml", headers=plain)
        if path == "/llms.txt":
            return web.Response(text=llms_text(base), content_type="text/plain", charset="utf-8", headers=plain)
        if path == "/site.webmanifest":
            return web.Response(text=manifest(base), content_type="application/manifest+json", headers=plain)
        if path == "/favicon.ico":
            return web.FileResponse(Path(__file__).parent / "site" / "static" / "g3d" / "icon.png",
                                    headers={"Content-Type": "image/png", **plain})
        if path in ("/3d", "/3d/"):
            raise web.HTTPMovedPermanently("/" + (f"?{request.query_string}" if request.query_string else ""))
        if _shop_path(path):
            raise web.HTTPMovedPermanently(main_site() + request.path_qs)
    return await handler(request)


def setup(app: web.Application) -> None:
    app.middlewares.append(portal_middleware)
    for lang, conf in LANGS.items():
        if conf["prefix"]:
            app.router.add_get(conf["prefix"] + "/", lang_home(lang))
            app.router.add_get(conf["prefix"], lang_home(lang))
    for path in PAGES:
        app.router.add_get(path, keyword_page(path))
    app.router.add_get("/examples", examples_index)
    app.router.add_get("/examples/", examples_index)
    app.router.add_get("/examples/{slug}", example_page)
