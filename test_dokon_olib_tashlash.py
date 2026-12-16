"""Eski «Tayyor mavzular» do'koni olib tashlandi.

1) Baza nusxasida bir martalik tozalash: jadvallar (sotuvlar ham) va rasmlar o'chadi, boshqa jadvallar qoladi, joy bo'shaydi,
   ikkinchi ishga tushishda hech narsa qilinmaydi.
2) Sayt: xizmat va huquqiy sahifalar yangi uslub manzili bilan, sitemap/robots/IndexNow, eski /shop havolalari 301 bilan
   mos xizmat sahifasiga, rasmlar va API 410, bosh sahifada do'kon izi yo'q, reklama havolasi botga olib boradi.
3) Bot: admin panelda do'kon tugmalari yo'q, «Funksiyalar boshqaruvi» yopiladi, /start buy_... xatosiz.

    BOT_TOKEN=1:x python test_dokon_olib_tashlash.py
"""
import asyncio
import json
import os
import re
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import AsyncMock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
TMP = tempfile.mkdtemp(prefix="dokon_")
os.environ["STORE_PREVIEW_DIR"] = os.path.join(TMP, "store_previews")

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


import config  # noqa: E402
import database.database as dbmod  # noqa: E402

dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
config.ADMIN_IDS = [1]

OLD_SCHEMA = """
CREATE TABLE store_items (id INTEGER PRIMARY KEY AUTOINCREMENT, public_code TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
    description TEXT DEFAULT '', file_id TEXT NOT NULL, price INTEGER NOT NULL DEFAULT 0, is_active BOOLEAN DEFAULT 1,
    outline TEXT DEFAULT '', excerpt TEXT DEFAULT '');
CREATE TABLE store_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL, telegram_id INTEGER,
    price INTEGER NOT NULL DEFAULT 0, status TEXT DEFAULT 'pending', paid_at TIMESTAMP,
    FOREIGN KEY (item_id) REFERENCES store_items (id));
CREATE INDEX idx_store_items_active ON store_items (is_active);
"""


def tables(path):
    conn = sqlite3.connect(path)
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


async def part_cleanup():
    print("1) Baza nusxasida tozalash")
    from database.database import Database, init_db
    from services import store_cleanup

    await init_db()                                     # yangi kod: do'kon jadvallari endi yaratilmaydi
    check("yangi bazada do'kon jadvallari yo'q", not ({"store_items", "store_orders"} & tables(dbmod.DATABASE_FILE)))

    # Eski server bazasini taqlid qilamiz: jadvallar, ko'p qator (joy egallasin) va mijoz ma'lumoti.
    conn = sqlite3.connect(dbmod.DATABASE_FILE)
    conn.executescript(OLD_SCHEMA)
    blob = "x" * 3000
    conn.executemany("INSERT INTO store_items (public_code, title, file_id, price, outline, excerpt) VALUES (?,?,?,?,?,?)",
                     [(f"C{n:07d}", f"Ish {n}", f"FILE{n}", 5000, blob, blob) for n in range(800)])
    conn.executemany("INSERT INTO store_orders (item_id, telegram_id, price, status, paid_at) VALUES (?,?,?,?,?)",
                     [(n + 1, 500 + n, 5000, "paid", "2026-09-01") for n in range(40)])
    conn.execute("INSERT INTO users (telegram_id, username, balance) VALUES (77, 'mijoz', 12345)")
    conn.commit()
    conn.close()
    folder = store_cleanup.preview_dir()
    for code in ("C0000001", "C0000002"):
        os.makedirs(os.path.join(folder, code))
        for n in range(1, 4):
            with open(os.path.join(folder, code, f"{n}.jpg"), "wb") as fh:
                fh.write(os.urandom(50_000))
    before = os.path.getsize(dbmod.DATABASE_FILE)

    report = await store_cleanup.run(dbmod.DATABASE_FILE)
    after = os.path.getsize(dbmod.DATABASE_FILE)
    left = tables(dbmod.DATABASE_FILE)
    check("ikkala jadval o'chdi (sotuvlar tarixi ham)", not ({"store_items", "store_orders"} & left)
          and report["tables"] == ["store_orders", "store_items"] and report["rows"] == 840, report)
    check("rasmlar papkasi o'chdi", not os.path.exists(folder) and report["preview_bytes"] == 300_000, report)
    check("baza ixchamlandi (VACUUM)", after < before / 3, (before, after))
    check("hisobotda bo'shagan joy", report["freed"] >= (before - after) + 300_000, report)
    user = await Database.get_user(77)
    check("boshqa jadvallar va mijoz balansi joyida", user and user.balance == 12345 and "users" in left, user)
    conn = sqlite3.connect(dbmod.DATABASE_FILE)
    check("baza butun (integrity_check)", conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok")
    conn.close()

    again = await store_cleanup.run(dbmod.DATABASE_FILE)
    check("ikkinchi ishga tushishda hech narsa qilinmaydi", again == {"tables": [], "rows": 0, "preview_bytes": 0,
                                                                         "freed": 0}, again)

    # init_db ning o'zi ham tozalaydi (bot «Botni yangilash» dan keyin qayta ishga tushganda).
    conn = sqlite3.connect(dbmod.DATABASE_FILE)
    conn.executescript(OLD_SCHEMA)
    conn.execute("INSERT INTO store_items (public_code, title, file_id) VALUES ('A1', 'x', 'f')")
    conn.commit()
    conn.close()
    os.makedirs(os.path.join(folder, "A1"))
    await init_db()
    check("bot ishga tushganda (init_db) avtomatik tozalanadi",
          not ({"store_items", "store_orders"} & tables(dbmod.DATABASE_FILE)) and not os.path.exists(folder))

    from services import disk_report
    text = disk_report.render(disk_report.collect())
    check("Xotira hisobotida eski do'kon bo'limi endi yo'q", "Eski do'kon" not in text, text[-300:])


async def part_site():
    print("2) Sayt")
    import webapp
    from aiohttp.test_utils import TestClient, TestServer

    from services import indexnow
    from webapp.landing import LANDINGS
    from webapp.legal import PAGES as LEGAL
    from webapp.server import create_web_app

    webapp.BOT_USERNAME = "Edufayl_bot"
    client = TestClient(TestServer(create_web_app()))
    await client.start_server()
    try:
        for slug in LANDINGS:
            r = await client.get("/" + slug)
            check(f"/{slug} ochiladi", r.status == 200, r.status)
        page = await (await client.get("/kurs-ishi")).text()
        title = re.search(r"<title>(.*?)</title>", page).group(1)
        check("xizmat sahifasi: sarlavha, h1, «Hoziroq yaratish»", "Kurs ishi tayyorlash" in title
              and "<h1>Kurs ishi tayyorlash" in page and 'href="/#yaratish?kind=course_work"' in page, title)
        check("xizmat sahifasida do'kon izi yo'q", "/shop" not in page and "Tayyor kurs ishlari" not in page
              and "{{" not in page and "Tayyor mavzular" not in page)
        check("yangi uslub manzili (versiya bilan)", re.search(r'href="/pages/style\.css\?v=[0-9a-f]{10}"', page))
        check("bot havolasi", 'href="https://t.me/Edufayl_bot"' in page)
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
        check("JSON-LD: Service, FAQPage, BreadcrumbList", [n["@type"] for n in ld["@graph"]]
              == ["Service", "FAQPage", "BreadcrumbList"])
        r = await client.get("/pages/style.css")
        check("uslub fayli", r.status == 200 and "text/css" in r.headers["Content-Type"])
        page = await (await client.get("/oferta")).text()
        check("huquqiy sahifa yangi uslub bilan", "/pages/style.css?v=" in page and "/shop" not in page)

        home = await (await client.get("/")).text()
        check("bosh sahifada do'kon izi yo'q", "/shop" not in home and "api/shop" not in home
              and "Tayyor mavzular" not in home and "SearchAction" not in home)
        check("bosh sahifa JSON-LD to'g'ri", json.loads(re.search(
            r'<script type="application/ld\+json">(.*?)</script>', home, re.S).group(1))["@graph"][1]["@type"] == "WebSite")
        for name in ("app.js", "site.js", "go.js"):
            text = open(f"webapp/site/static/{name}", encoding="utf-8").read()
            check(f"{name}: do'kon havolasi yo'q", "/shop" not in text and "/store/" not in text and "buy_" not in text)

        r = await client.get("/sitemap.xml")
        root = ET.fromstring(await r.text())
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [u.find("s:loc", ns).text for u in root.findall("s:url", ns)]
        expected = {"/"} | {f"/{s}" for s in LANDINGS} | {f"{p}/{s}" for p in ("", "/ru") for s in LEGAL}
        paths = {re.sub(r"^https?://[^/]+", "", loc) for loc in locs}
        check("sitemap: bosh, xizmat va huquqiy sahifalar, do'konsiz", r.status == 200 and paths == expected
              and len(locs) == len(set(locs)), sorted(paths ^ expected))
        robots = await (await client.get("/robots.txt")).text()
        check("robots: sitemap, shaxsiy sahifalar yopiq, do'konsiz", "Sitemap: http" in robots
              and "Disallow: /app" in robots and "Disallow: /api/" in robots and "shop" not in robots, robots)
        key = indexnow.indexnow_key()
        r = await client.get(f"/{key}.txt")
        check("IndexNow kalit fayli", r.status == 200 and (await r.text()) == key)
        check("IndexNow localhost'da yuborilmaydi", await indexnow.ping(["/"]) is False)

        cases = {
            "/shop": "/",
            "/shop?q=bank": "/",
            "/shop/tur/kurs-ishi": "/kurs-ishi",
            "/shop/tur/kurs-ishi/iqtisodiyot": "/kurs-ishi",
            "/shop/tur/premium-taqdimot": "/taqdimot",
            "/shop/tur/mustaqil-ish": "/mustaqil-ish",
            "/shop/fan/ekologiya": "/",
            "/shop/KURS0001/bank-tizimi-va-uning-ahamiyati-kurs-ishi": "/kurs-ishi",
            "/shop/TQ000001/ekologiya-muammolari-zamonaviy-taqdimot": "/taqdimot",
            "/shop/ZZ000001/nomsiz-ish": "/",
            "/shop/TQ000002/ekologiya-taqdimot": "/taqdimot",
            "/shop/AB000003/iqtisodiyot-diplom-ishi": "/diplom-ishi",
            "/shop/AB000004/tarix-bitiruv-ishi": "/bitiruv-ishi",
            "/shop/AB000005/fizika-referat": "/referat",
            "/shop/AB000006": "/",
            "/shop/style.css": "/pages/style.css",
        }
        wrong = {}
        for old, new in cases.items():
            r = await client.get(old, allow_redirects=False)
            if r.status != 301 or r.headers.get("Location") != new:
                wrong[old] = (r.status, r.headers.get("Location"))
        check("eski /shop manzillari 301 bilan mos sahifaga", not wrong, wrong)
        r1 = await client.get("/shop/img/KURS0001/bank-1.jpg")
        r2 = await client.get("/shop/preview/KURS0001/1.jpg")
        r3 = await client.get("/api/shop/items?sort=new")
        check("eski rasmlar va API — 410", (r1.status, r2.status, r3.status) == (410, 410, 410),
              (r1.status, r2.status, r3.status))
        r = await client.get("/api/v1/store/ABCD1234")
        check("saytdan sotib olish API yo'q", r.status in (401, 404), r.status)

        r = await client.get("/go/Ab12Cd", allow_redirects=False, headers={"User-Agent": "Mozilla/5.0"})
        check("reklama havolasi (/go/<kod>) botga olib boradi", r.status == 302
              and r.headers["Location"].startswith("https://t.me/Edufayl_bot"), (r.status, r.headers.get("Location")))
    finally:
        await client.close()


async def part_bot():
    print("3) Bot")
    from bot.handlers import admin
    from bot.keyboards import get_admin_keyboard
    from database.database import Database

    import main as main_module
    src = open(main_module.__file__, encoding="utf-8").read()
    check("main.py: do'kon routeri va nashr yo'q", "handlers import store" not in src and "store_seo" not in src
          and "store_publisher" not in src and "indexnow.startup" in src)
    buttons = [b.text for row in get_admin_keyboard().keyboard for b in row]
    check("admin panelda do'kon tugmasi yo'q, xotira hisoboti bor", "🏪 Do'kon katalogi" not in buttons
          and "💾 Xotira hisoboti" in buttons, buttons)
    kb = await admin._feature_keyboard(Database())
    datas = [b.callback_data for row in kb.inline_keyboard for b in row]
    check("«Funksiyalar boshqaruvi»da do'konga chiqarish tugmasi yo'q", not any("store" in d for d in datas), datas)
    check("oxirida «❌ Yopish»", datas[-1] == "features_close")
    msg = SimpleNamespace(delete=AsyncMock(), edit_reply_markup=AsyncMock())
    await admin.close_feature_management(SimpleNamespace(answer=AsyncMock(), message=msg))
    check("yopish: xabar o'chdi", msg.delete.await_count == 1)
    msg = SimpleNamespace(delete=AsyncMock(side_effect=Exception("eski")), edit_reply_markup=AsyncMock())
    await admin.close_feature_management(SimpleNamespace(answer=AsyncMock(), message=msg))
    check("o'chmasa tugmalar olib tashlandi", msg.edit_reply_markup.await_args.kwargs == {"reply_markup": None})

    from services import web_jobs, web_kinds  # noqa: F401
    check("sayt ishlari do'konga yuborilmaydi (publish_as yo'q)",
          not any(hasattr(k, "publish_as") for k in web_jobs.KINDS.values()))
    check("ombor kanali sozlamasi qoldi", hasattr(config, "STORE_VAULT_CHAT_ID")
          and not hasattr(config, "STORE_PREVIEW_DIR") and not hasattr(config, "STORE_PRICES"))
    from services import store_taxonomy
    check("fan turini aniqlash qoldi (taqdimot tuzishda kerak)", callable(store_taxonomy.classify))
    from services import reengage
    photo = reengage.sample_photo()
    check("qayta jalb xabarining namuna rasmi bor", photo and os.path.isfile(photo) and "home-deck-" in photo, photo)
    leftovers = [p for p in ("bot/handlers/store.py", "services/store_publisher.py", "services/store_seo.py",
                             "webapp/store.py", "webapp/store.html", "webapp/store_item.html") if os.path.exists(p)]
    check("do'kon fayllari o'chirilgan", not leftovers, leftovers)


async def main():
    await part_cleanup()
    await part_site()
    await part_bot()
    print("\nHAMMASI OK" if not FAILS else f"\n{len(FAILS)} ta XATO: {FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
