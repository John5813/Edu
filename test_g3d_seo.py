"""3D Slides (slides3d.cloud) qidiruv tizimlari uchun: til sahifalari, hreflang, kalit so'z sahifalari, namunalar,
JSON-LD, robots/sitemap, yo'naltirishlar va brauzerda (JS bilan) til tugmalari.

    BOT_TOKEN=1:x python test_g3d_seo.py
"""
import asyncio
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.pop("GLOBAL3D_DOMAIN", None)
os.environ.pop("GLOBAL3D_MOVE", None)

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


import database.database as dbmod  # noqa: E402
from database.database import init_db  # noqa: E402

TMP = tempfile.mkdtemp(prefix="g3dseo_")
dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")

import aiohttp  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402

from webapp import g3d_seo  # noqa: E402
from webapp.g3d_examples import EXAMPLES  # noqa: E402
from webapp.g3d_seo_text import HOME, LANGS, PAGES  # noqa: E402

PORTAL = "slides3d.cloud"
BASE = "https://slides3d.cloud"


def ld_blocks(body):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S)]


def hreflangs(body):
    return dict(re.findall(r'<link rel="alternate" hreflang="([\w-]+)" href="([^"]+)">', body))


def words(body):
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<head>.*?</head>", " ", body, flags=re.S)
    return len(re.sub(r"<[^>]+>", " ", text).split())


async def main():
    from webapp.server import create_web_app
    await init_db()
    server = TestServer(create_web_app())
    await server.start_server()
    base = f"http://{server.host}:{server.port}"

    async with aiohttp.ClientSession() as http:
        async def get(path, host=PORTAL, **kw):
            async with http.get(base + path, headers={"Host": host, **kw.pop("headers", {})},
                                allow_redirects=False, **kw) as r:
                body = await r.read()
                return r.status, r.headers, body.decode("utf-8", "replace")

        print("1) Bosh sahifa 10 tilda")
        for lang, conf in LANGS.items():
            path = conf["prefix"] + "/"
            status, headers, body = await get(path)
            t = HOME[lang]
            ok = (status == 200 and f'<html lang="{lang}">' in body and f"<title>{t['title']}</title>" in body.replace("&#x27;", "'")
                  and f'<link rel="canonical" href="{BASE}{path}">' in body)
            check(f"{path}: lang, title, canonical", ok, (status, body[:300]))
            alts = hreflangs(body)
            check(f"{path}: hreflang 10 til + x-default", len(alts) == 11 and alts["x-default"] == BASE + "/"
                  and alts["ru"] == BASE + "/ru/" and alts[lang] == BASE + path, alts)
            check(f"{path}: JS'siz matn (h1, narx $2, savol-javob, namunalar)",
                  body.count("<h1") == 1 and "$2" in body and 'id="faq"' in body and "/examples/solar-system" in body)
            types = {b["@type"] for b in ld_blocks(body)}
            check(f"{path}: JSON-LD", {"Organization", "SoftwareApplication", "FAQPage", "HowTo"} <= types, types)
            check(f"{path}: og va twitter", 'property="og:image" content="https://slides3d.cloud/static/g3d/after.jpg"' in body
                  and 'name="twitter:card" content="summary_large_image"' in body)
            check(f"{path}: ilova JS ulangan, SEO til ma'lumoti", "g3d.js?v=" in body and f'"lang": "{lang}"' in body)
        status, headers, body = await get("/ru")
        check("/ru → /ru/ (301)", status == 301 and headers["Location"] == "/ru/", (status, headers.get("Location")))
        app = next(b for b in ld_blocks((await get("/"))[2]) if b["@type"] == "SoftwareApplication")
        check("SoftwareApplication: PresentationApplication, $2 USD", app["applicationCategory"] == "PresentationApplication"
              and app["offers"]["price"] == "2.00" and app["offers"]["priceCurrency"] == "USD", app)
        status, _, body = await get("/", headers={"Accept-Language": "ru-RU,ru;q=0.9"})
        check("Accept-Language yo'naltirmaydi (faqat taklif)", status == 200 and '<html lang="en">' in body, status)

        print("2) Kalit so'z sahifalari")
        for path, conf in PAGES.items():
            status, headers, body = await get(path)
            n = words(body)
            ok = (status == 200 and f'<html lang="{conf["lang"]}">' in body and body.count("<h1") == 1
                  and f'<link rel="canonical" href="{BASE}{path}">' in body and "3D Slides" in body
                  and "public" in headers.get("Cache-Control", ""))
            check(f"{path}: sahifa, canonical, kesh ({n} so'z)", ok and n >= 400, (status, n))
            alts = hreflangs(body)
            if conf["group"]:
                check(f"{path}: hreflang guruhi", len(alts) == 9 and alts["x-default"] == BASE + "/3d-presentation-maker"
                      and alts[conf["lang"]] == BASE + path, alts)
            else:
                check(f"{path}: yakka sahifa — hreflang yo'q", not alts, alts)
            types = {b["@type"] for b in ld_blocks(body)}
            check(f"{path}: JSON-LD (Breadcrumb, FAQ)", {"BreadcrumbList", "FAQPage"} <= types, types)
            imgs = re.findall(r"<img [^>]*>", body)
            check(f"{path}: rasmlarda alt", imgs and all(re.search(r'alt="[^"]{8,}"', i) for i in imgs))
            check(f"{path}: CTA → {conf['lang']} bosh sahifasi", f'href="{LANGS[conf["lang"]]["prefix"]}/#/new"' in body)

        print("3) Namunalar")
        status, _, body = await get("/examples/")
        check("/examples/ — hammasi ro'yxatda", status == 200 and all(f"/examples/{x['slug']}" in body for x in EXAMPLES))
        status, headers, _ = await get("/examples")
        check("/examples → /examples/", status == 301 and headers["Location"] == "/examples/")
        for x in EXAMPLES:
            status, _, body = await get(f"/examples/{x['slug']}")
            imgs = re.findall(r'<img src="(/static/g3d/examples/[^"]+)" alt="([^"]+)"', body)
            check(f"{x['slug']}: slaydlar alt bilan, .pptx havolasi",
                  status == 200 and len(imgs) >= 6 and f"/static/g3d/examples/{x['slug']}.pptx" in body, (status, len(imgs)))
            s2, h2, _ = await get(imgs[0][0]) if imgs else (0, {}, "")
            s3, h3, _ = await get(f"/static/g3d/examples/{x['slug']}.pptx")
            check(f"{x['slug']}: rasm va .pptx beriladi", s2 == 200 and s3 == 200, (s2, s3))
            types = {b["@type"] for b in ld_blocks(body)}
            check(f"{x['slug']}: JSON-LD", {"BreadcrumbList", "PresentationDigitalDocument"} <= types, types)
        status, _, _ = await get("/examples/yoq-namuna")
        check("noma'lum namuna — 404", status == 404)

        print("4) robots, sitemap, llms.txt, manifest")
        status, _, body = await get("/robots.txt")
        check("robots: hammasi ochiq, /api/ yopiq, sitemap", status == 200 and "Allow: /\n" in body
              and "Disallow: /api/" in body and f"Sitemap: {BASE}/sitemap.xml" in body and "/shop" not in body, body)
        status, _, body = await get("/sitemap.xml")
        root = ET.fromstring(body)
        locs = [el.text for el in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        check("sitemap.xml — index → sitemap-3d.xml", root.tag.endswith("sitemapindex") and locs == [f"{BASE}/sitemap-3d.xml"], locs)
        status, _, body = await get("/sitemap-3d.xml")
        root = ET.fromstring(body)
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
        urls = {u.find("s:loc", ns).text: u for u in root.findall("s:url", ns)}
        expected = {BASE + c["prefix"] + "/" for c in LANGS.values()} | {BASE + p for p in PAGES} \
            | {BASE + "/examples/"} | {f"{BASE}/examples/{x['slug']}" for x in EXAMPLES}
        check("sitemap-3d: hamma sahifa, do'kon yo'q", set(urls) == expected and "shop" not in body,
              sorted(set(urls) ^ expected))
        ru = {l.get("hreflang"): l.get("href") for l in urls[BASE + "/ru/"].findall("x:link", ns)}
        check("sitemap-3d: hreflang (xhtml:link)", len(ru) == 11 and ru["x-default"] == BASE + "/", ru)
        status, _, body = await get("/llms.txt")
        check("llms.txt", status == 200 and "3D Slides" in body and "/examples/" in body)
        status, _, body = await get("/site.webmanifest")
        check("manifest", status == 200 and json.loads(body)["name"] == "3D Slides")
        status, headers, _ = await get("/favicon.ico")
        check("favicon", status == 200 and headers["Content-Type"] == "image/png")

        print("5) Yo'naltirishlar va boshqa domen")
        status, headers, _ = await get("/3d?src=meta")
        check("portalda /3d → / (301)", status == 301 and headers["Location"] == "/?src=meta", (status, headers.get("Location")))
        status, headers, _ = await get("/shop")
        check("portalda do'kon → edufayl.org (301)", status == 301 and headers["Location"] == "https://edufayl.org/shop",
              headers.get("Location"))
        status, headers, _ = await get("/taqdimot")
        check("portalda o'zbek landingi → edufayl.org", status == 301 and headers["Location"].startswith("https://edufayl.org/"))
        status, _, body = await get("/robots.txt", "edufayl.org")
        check("edufayl.org robots o'zbek saytniki (sitemap.xml, /edit yopiq)",
              "Disallow: /edit" in body and "sitemap-3d" not in body, body)
        status, _, body = await get("/sitemap.xml", "edufayl.org")
        check("edufayl.org sitemap o'zgarmagan (urlset)", "<urlset" in body and "sitemap-3d" not in body)
        for path in ("/ru/", "/3d-presentation-maker", "/examples/"):
            status, _, _ = await get(path, "edufayl.org")
            check(f"edufayl.org{path} — yo'q (404)", status == 404, status)
        status, _, body = await get("/3d", "edufayl.org")
        check("edufayl.org/3d: canonical /3d, hreflang va SEO matn yo'q", status == 200
              and 'rel="canonical" href="http://edufayl.org/3d"' in body and not hreflangs(body) and 'id="seo"' not in body
              and "<!--seo" not in body, body[:600])
        status, _, body = await get("/", "3d.edufayl.org")
        check("3d. subdomen — canonical asosiy domenga", 'rel="canonical" href="https://slides3d.cloud/"' in body)

        print("6) Brauzerda: til tugmalari URL'ga o'tadi, interfeys URL tilida, taklif majburiy emas")
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            from services.premium_presentation import html_render
            browser = await pw.chromium.launch(executable_path=html_render._executable(),
                                               args=list(html_render._LAUNCH_ARGS)
                                               + [f"--host-resolver-rules=MAP {PORTAL} 127.0.0.1"])
            ctx = await browser.new_context(locale="ru-RU", extra_http_headers={"Accept-Language": "ru-RU"})
            page = await ctx.new_page()
            base = f"http://{PORTAL}:{server.port}"
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            await page.goto(base + "/")
            await page.wait_for_selector(".g-hero")
            check("ruscha brauzer: / da qoladi, ruscha taklif chiqadi",
                  page.url.rstrip("/") == base and await page.locator(".g-langhint").count() == 1
                  and "русском" in await page.inner_text(".g-langhint"), page.url)
            check("bitta ko'rinadigan h1 (server matni)", await page.locator("h1:visible").count() == 1
                  and HOME["en"]["h1"] in await page.inner_text("h1:visible"))
            check("SEO bo'limi bosh sahifada ko'rinadi", await page.locator("#seo").is_visible())
            await page.click(".g-hero a[href='#examples']")
            await page.wait_for_timeout(300)
            check("#examples bosilsa — forma o'chmaydi, sahifa joyida", await page.locator("#newform").count() == 1
                  and await page.evaluate("window.scrollY") > 300)
            await page.goto(base + "/#/help")
            await page.wait_for_timeout(300)
            check("boshqa bo'limda SEO matn yashirin", not await page.locator("#seo").is_visible())
            await page.click("#langs [data-l='ru']")
            await page.wait_for_url("**/ru/**")
            await page.wait_for_selector("#view > *")
            check("RU tugmasi → /ru/ (hash saqlanadi), interfeys ruscha",
                  "/ru/#/help" in page.url and await page.evaluate("document.documentElement.lang") == "ru", page.url)
            await page.goto(base + "/")
            await page.wait_for_url("**/ru/**")
            check("qaytgan mijoz / ga kirsa — o'zi tanlagan /ru/ ga o'tadi", "/ru/" in page.url, page.url)
            await page.goto(base + "/es/")
            await page.wait_for_selector(".g-hero")
            check("/es/: sahifa matni ispancha, h1 ispancha", HOME["es"]["h1"] in await page.inner_text("h1:visible")
                  and "Preguntas" in await page.inner_text("#seo"))
            await page.goto(base + "/3d-presentation-maker")
            check("kalit so'z sahifasi brauzerda", await page.locator("h1").count() == 1)
            check("JS xatolari yo'q", not errors, errors)
            await browser.close()

    await server.close()
    print("\n" + ("✅ hammasi o'tdi" if not FAILS else f"❌ {len(FAILS)} ta xato: {FAILS}"))
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
