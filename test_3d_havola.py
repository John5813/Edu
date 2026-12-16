"""O'zbek saytidagi 3D taqdimot: botga «▶️ 3D ko'rish» va «✏️ Saytda tahrirlash» tugmalari bilan boradi.

1) Taqdimot tayyor bo'lganda: fayl omborga, mijozga — fayl va 2 tugma (ochiq ko'rish havolasi edufayl.org/p/... va
   faqat egasi uchun tahrirlash — bot har bosishda yangi kirish havolasi beradi). Oddiy taqdimot — 1 tugma, hujjat — yo'q.
2) Ko'rish nusxasi serverda vaqtincha: paket (zip) yopiq guruhga yuklanadi; ko'rilmagan nusxa o'chadi, ochilganda
   ombordan tiklanadi (sahifa ham, rasm/GLB fayllari ham). Paketi yo'q nusxa o'chirilmaydi. Kesh chegarasi.
   Paket 20 MB (bot qaytara oladigan) dan katta bo'lsa — bo'laklarga bo'linadi.
3) Sahifa: edufayl.org da Edufayl nomi bilan, o'zbekcha; slides3d.cloud dan ochilsa edufayl.org ga o'tadi.
   Saytda matn tahrirlansa — havola yangi matnni ko'rsatadi (yangi paket).
4) Saytdagi taqdimot sahifasida «▶️ 3D ko'rish» (faqat egasiga havola beriladi). Telefonda (iPhone) ochiladi.

    BOT_TOKEN=1:x python test_3d_havola.py
"""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ["WEB_ARCHIVE_CHAT_ID"] = "-100777"
os.environ.pop("GLOBAL3D_DOMAIN", None)
os.environ.pop("GLOBAL3D_MOVE", None)
os.environ.pop("SITE_LOGIN_URL", None)
TMP = tempfile.mkdtemp(prefix="havola3d_")
os.environ["WEB_JOBS_DIR"] = os.path.join(TMP, "data_web_jobs")

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


import database.database as dbmod  # noqa: E402
from database.database import Database, init_db  # noqa: E402

dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
import webapp  # noqa: E402
from services import web_jobs  # noqa: E402

web_jobs.RESULTS_DIR = os.path.join(TMP, "results")
os.makedirs(web_jobs.RESULTS_DIR, exist_ok=True)
webapp.WEBAPP_DOMAIN = "edufayl.org"

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402

from database import global3d as store, web_accounts, web_store  # noqa: E402
from services import g3d_share, web_archive, web_decks, web_kinds  # noqa: E402,F401
from webapp import g3d_share as share_web  # noqa: E402

EXAMPLE = "webapp/site/static/g3d/examples/animal-cell-3d-presentation.pptx"   # 6 slayd, 3D modellar va Morph
MAIN, PORTAL = "edufayl.org", "slides3d.cloud"
SHOTS = os.path.join(TMP, "shots")
os.makedirs(SHOTS, exist_ok=True)


class Bot:
    """Telegram o'rnida: yopiq guruh (-100777) fayllarni saqlaydi va qaytaradi, mijozga yuborilganlar yoziladi."""

    def __init__(self):
        self.files, self.vault, self.user_docs, self.msgs, self.fetches, self.n = {}, [], [], [], 0, 0

    async def send_document(self, chat_id, document, caption=None, reply_markup=None, **kw):
        self.n += 1
        if str(chat_id) == "-100777":
            fid = f"FID{self.n}"
            data = document.data if hasattr(document, "data") else open(document.path, "rb").read()
            self.files[fid] = data
            self.vault.append((fid, caption, getattr(document, "filename", "")))
            return types.SimpleNamespace(document=types.SimpleNamespace(file_id=fid))
        self.user_docs.append({"chat": chat_id, "caption": caption, "markup": reply_markup})
        return types.SimpleNamespace(document=types.SimpleNamespace(file_id=f"U{self.n}"))

    async def send_message(self, chat_id, text, reply_markup=None, **kw):
        self.msgs.append({"chat": chat_id, "text": text, "markup": reply_markup})
        return types.SimpleNamespace(message_id=1, chat=types.SimpleNamespace(id=chat_id))

    async def send_video(self, *a, **kw):
        return types.SimpleNamespace(video=None)

    async def get_file(self, file_id):
        self.fetches += 1
        return types.SimpleNamespace(file_path="f/" + file_id, file_size=len(self.files.get(file_id, b"")))

    async def download_file(self, file_path, destination):
        with open(destination, "wb") as out:
            out.write(self.files[file_path.split("/", 1)[1]])


BOT = Bot()
webapp.BOT, webapp.BOT_USERNAME = BOT, "Edufayl_bot"
g3d_share.REBUILD_DELAY = 0.2


def buttons(markup):
    return [b for row in (markup.inline_keyboard if markup else []) for b in row]


async def new_job(owner, kind="presentation_3d", title="Hayvon hujayrasi", view=True):
    job_id = uuid.uuid4().hex
    path = os.path.join(web_jobs.RESULTS_DIR, f"{job_id}.pptx")
    shutil.copy(EXAMPLE, path)
    await web_store.create_job(job_id, owner, kind, title, {"topic": title}, 0, charged=False)
    await web_store.update_job(job_id, status="done", result_path=path, result_name="Hayvon_hujayrasi.pptx")
    if view:   # 3D taqdimot yaratilganda sahifa rasmlari (va modelsiz fon) chiziladi — xuddi shunday
        await asyncio.to_thread(web_decks.create_view, job_id, {"topic": title}, path, kind == "presentation_3d")
    return job_id, path


async def settle():
    for _ in range(600):
        busy = share_web._preparing or any(not t.done() for t in g3d_share._backups.values()) \
            or any(not t.done() for t in g3d_share._pending.values())
        if not busy:
            return
        await asyncio.sleep(0.1)


async def main():
    from bot.handlers import site_mode as site_handlers
    from webapp.server import create_web_app

    await init_db()
    await Database.create_user(100, "ali", "Ali", "uz")
    await Database.create_user(200, "vali", "Vali", "uz")
    kind = web_jobs.KINDS["presentation_3d"]

    print("1) Tayyor 3D taqdimot botga tugmalar bilan boradi")
    job_id, path = await new_job(100)
    await web_jobs._after_done(job_id, 100, kind, {"topic": "Hayvon hujayrasi"}, path, "Hayvon_hujayrasi.pptx")
    sent = [d for d in BOT.user_docs if d["chat"] == 100]
    check("fayl mijozga yuborildi", len(sent) == 1, BOT.user_docs)
    btns = buttons(sent[0]["markup"]) if sent else []
    view = [b for b in btns if b.url]
    edit = [b for b in btns if b.callback_data]
    m = re.fullmatch(r"https://edufayl\.org/p/([A-Za-z0-9_-]{20,})", view[0].url) if view else None
    check("1-tugma: «▶️ 3D ko'rish» — edufayl.org/p/<token> (ochiq havola)",
          bool(m) and view[0].text.startswith("▶️"), [(b.text, b.url) for b in btns])
    check("2-tugma: «✏️ Saytda tahrirlash» — faqat egasi uchun (golink:job_<id>)",
          len(edit) == 1 and edit[0].callback_data == f"golink:job_{job_id}" and edit[0].text.startswith("✏️"),
          [(b.text, b.callback_data) for b in btns])
    token = m.group(1) if m else ""
    await settle()
    share = await store.share_of(job_id)
    check("havola o'zi yoqildi", bool(share and share["enabled"] and share["token"] == token), share)
    ids = json.loads(share["pkg"] or "[]") if share else []
    pkgs = [v for v in BOT.vault if v[0] in ids]
    check("ko'rish paketi yopiq guruhga yuklandi (zip), bazada faqat file_id",
          len(ids) == 1 and pkgs and pkgs[0][2].endswith(".zip") and share["pkg_size"] > 100_000, (ids, share))
    man = g3d_share.manifest(job_id)
    check("nusxada 6 slayd va 3D modellar", man and len(man["slides"]) == 6
          and sum(len(s["models"]) for s in man["slides"]) == 12, man and [len(s["models"]) for s in man["slides"]])
    check("paket belgisi nusxaga mos (o'chirsa bo'ladi)", g3d_share.backed(share, man))

    simple_id, spath = await new_job(100, kind="simple_presentation", title="Oddiy", view=False)
    sb = buttons(await web_jobs.job_buttons(await web_store.get_job(simple_id), "uz"))
    check("oddiy taqdimot: bitta «✏️ Saytda ko'rish va tahrirlash» tugmasi",
          len(sb) == 1 and sb[0].callback_data == f"golink:job_{simple_id}" and "ko'rish va tahrirlash" in sb[0].text,
          [(b.text, b.callback_data) for b in sb])
    doc_id = uuid.uuid4().hex
    await web_store.create_job(doc_id, 100, "mustaqil_ish", "Hujjat", {"topic": "Hujjat"}, 0, charged=False)
    await web_store.update_job(doc_id, status="done")
    check("hujjat (DOCX): tugma yo'q", await web_jobs.job_buttons(await web_store.get_job(doc_id), "uz") is None)
    rb = buttons(await web_jobs.job_buttons(await web_store.get_job(job_id), "ru"))
    check("tugmalar mijoz tilida (ruscha)", rb and "3D" in rb[0].text and "Смотреть" in rb[0].text, [b.text for b in rb])
    share_count = len(await store.shares())
    await web_jobs.job_buttons(await web_store.get_job(job_id), "uz")
    check("qayta yuborishda o'sha havola (yangisi yaratilmaydi)",
          len(await store.shares()) == share_count and (await store.share_of(job_id))["token"] == token)

    from webapp.api import go_target
    check("«Saytda tahrirlash» → o'sha taqdimot sahifasi", go_target(f"job_{job_id}") == f"/app#/job/{job_id}",
          go_target(f"job_{job_id}"))
    check("noto'g'ri raqam — bosh sahifa", go_target("job_../../x") == "/", go_target("job_../../x"))

    class Msg:
        def __init__(self):
            self.answers = []

        async def answer(self, text, reply_markup=None, **kw):
            self.answers.append((text, reply_markup))

    async def noop(*a, **kw):
        return None

    msg = Msg()
    cb = types.SimpleNamespace(data=f"golink:job_{job_id}", from_user=types.SimpleNamespace(id=100), message=msg,
                               answer=noop)
    await site_handlers.fresh_link(cb, "uz")
    link = buttons(msg.answers[0][1])[0].url if msg.answers else ""
    check("tugma bosilganda: yangi bir martalik kirish havolasi o'sha taqdimotga",
          bool(re.fullmatch(rf"https://edufayl\.org/go\?t=[A-Za-z0-9_-]+&to=job_{job_id}", link))
          and "Taqdimotingiz saytda" in msg.answers[0][0], msg.answers)

    port = 8799
    base = f"http://127.0.0.1:{port}"
    runner = web.AppRunner(create_web_app())
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    ali_cookie = await web_accounts.create_session(100)
    vali_cookie = await web_accounts.create_session(200)
    try:
        async with aiohttp.ClientSession() as http:
            async def call(method, p, host=MAIN, cookie=None, **kw):
                headers = {"Host": host, **kw.pop("headers", {})}
                if cookie:
                    headers["Cookie"] = f"edu_session={cookie}"
                async with http.request(method, base + p, headers=headers, allow_redirects=False, **kw) as r:
                    return r.status, r.headers, await r.read()

            print("2) Sahifa: edufayl.org, Edufayl nomi, o'zbekcha")
            st, hd, body = await call("GET", f"/p/{token}", headers={"Accept-Language": "en-US,en;q=0.9"})
            html = body.decode()
            check("edufayl.org/p/<token> ochiladi", st == 200, st)
            check("Edufayl nomi bilan, 3D Slides emas", "Edufayl" in html and "3D Slides" not in html, html[:400])
            check("sinf kompyuteri inglizcha bo'lsa ham — o'zbekcha", 'lang="uz"' in html and "Slayd-shou" in html)
            check("«O'zingiz ham 3D taqdimot yarating» → edufayl.org", "https://edufayl.org/#yaratish?kind=presentation_3d" in html)
            check("qidiruvga chiqmaydi (noindex)", "noindex" in hd.get("X-Robots-Tag", ""))
            st, _, body = await call("GET", f"/p/{token}", headers={"Accept-Language": "ru-RU,ru;q=0.9"})
            check("ruscha brauzer — ruscha", st == 200 and 'lang="ru"' in body.decode())
            st, hd, _ = await call("GET", f"/p/{token}", host=PORTAL)
            check("slides3d.cloud dan ochilsa — edufayl.org ga", st == 302 and hd.get("Location") == f"https://edufayl.org/p/{token}",
                  (st, hd.get("Location")))
            st, _, body = await call("GET", "/p/NoSuchTokenAtAll12345")
            check("yo'q havola — 404, Edufayl sahifasi", st == 404 and "Edufayl" in body.decode())

            st, _, body = await call("GET", f"/api/v1/jobs/{job_id}/view-link", cookie=ali_cookie)
            check("saytdagi taqdimot sahifasi: egasiga ko'rish havolasi", st == 200 and json.loads(body)["url"] == f"https://edufayl.org/p/{token}",
                  body[:200])
            st, _, _ = await call("GET", f"/api/v1/jobs/{job_id}/view-link", cookie=vali_cookie)
            check("boshqa mijozga — 404", st == 404, st)
            st, _, _ = await call("GET", f"/api/v1/jobs/{job_id}/view-link")
            check("kirmaganga — 401", st == 401, st)

            print("3) Server diskida faqat vaqtincha: ombordan tiklash")
            folder = g3d_share._dir(job_id)
            first = man["slides"][0]
            glb = next(mm["glb"] for s in man["slides"] for mm in s["models"])
            old = time.time() - 3 * 3600
            os.utime(os.path.join(folder, ".seen") if os.path.exists(os.path.join(folder, ".seen"))
                     else os.path.join(folder, "manifest.json"), (old, old))
            g3d_share._touched.clear()
            removed = await g3d_share.purge_cache()
            check("2 soat ko'rilmagan nusxa serverdan o'chdi (paketi omborda)", removed >= 1 and not os.path.exists(folder),
                  (removed, os.path.exists(folder)))
            fetches = BOT.fetches
            st, _, body = await call("GET", f"/p/{token}")
            check("havola ochilganda — ombordan tiklandi va ko'rsatildi", st == 200 and BOT.fetches == fetches + 1
                  and g3d_share.manifest(job_id) == man, (st, BOT.fetches - fetches))
            st, hd, data = await call("GET", f"/p/{token}/{glb}")
            check("3D model fayli beriladi (bir yil keshlanadi)", st == 200 and data[:4] == b"glTF"
                  and "immutable" in hd.get("Cache-Control", ""), (st, data[:4]))
            shutil.rmtree(folder)
            st, _, data = await call("GET", f"/p/{token}/{first['shot']}")
            check("sahifa ochiq turganda nusxa o'chgan bo'lsa ham rasm ombordan qaytadi", st == 200 and data[:2] == b"\xff\xd8",
                  st)
            st, _, _ = await call("GET", f"/p/{token}/i/{'0' * 20}.jpg")
            check("yo'q fayl — 404", st == 404, st)

            other_id, _ = await new_job(100, title="Ombor o'chiq")
            web_archive_chat = os.environ.pop("WEB_ARCHIVE_CHAT_ID")
            await share_web.enable_for(await web_store.get_job(other_id))
            await share_web.prepare(await web_store.get_job(other_id))
            os.environ["WEB_ARCHIVE_CHAT_ID"] = web_archive_chat
            ofolder = g3d_share._dir(other_id)
            os.utime(os.path.join(ofolder, "manifest.json"), (old, old))
            before = len(BOT.vault)
            await g3d_share.purge_cache()
            check("paketi yo'q nusxa o'chirilmaydi (havola baribir ishlashi kerak)", os.path.exists(ofolder))
            await settle()
            check("…va keyingi tozalashda omborga yuklanadi", len(BOT.vault) > before
                  and g3d_share.backed(await store.share_of(other_id), g3d_share.manifest(other_id)))

            g3d_share.CACHE_LIMIT_MB = 0
            os.utime(os.path.join(ofolder, "manifest.json"), (time.time() - 1200,) * 2)
            if os.path.exists(os.path.join(ofolder, ".seen")):
                os.utime(os.path.join(ofolder, ".seen"), (time.time() - 1200,) * 2)
            g3d_share._touched.clear()
            g3d_share.touch(job_id)
            await g3d_share.purge_cache()
            check("chegaradan oshsa — eng uzoq ko'rilmagani o'chadi, hozir ko'rilayotgani qoladi",
                  not os.path.exists(ofolder) and os.path.exists(folder), (os.path.exists(ofolder), os.path.exists(folder)))
            g3d_share.CACHE_LIMIT_MB = 300

            print("4) Saytda tahrirlash → havola yangilanadi; katta paket bo'laklarga bo'linadi")
            web_archive.FETCH_LIMIT = int(1.5 * 1024 * 1024)          # bot qaytara oladigan hajm (test uchun kichik)
            st, _, body = await call("GET", f"/api/v1/jobs/{job_id}/texts/1", cookie=ali_cookie)
            items = json.loads(body).get("items") or []
            version = json.loads(body).get("version")
            target = next((it for it in items if (it.get("text") or "").strip()), None)
            new_title = "Hujayra tuzilishi — yangi sarlavha"
            st, _, body = await call("POST", f"/api/v1/jobs/{job_id}/texts/1", cookie=ali_cookie,
                                     json={"version": version, "items": [dict(target, text=new_title)]} if target else {})
            check("saytda matn saqlandi", st == 200, body[:300])
            await asyncio.sleep(0.5)
            await settle()
            share2 = await store.share_of(job_id)
            man2 = g3d_share.manifest(job_id)
            ids2 = json.loads(share2["pkg"] or "[]")
            check("havola nusxasi yangilandi (1-sahifa rasmi boshqa)", man2 and man2["slides"][0]["shot"] != first["shot"],
                  man2 and man2["slides"][0]["shot"])
            check("yangi paket omborda; 1,5 MB dan katta — bo'laklarga bo'lingan", g3d_share.backed(share2, man2)
                  and len(ids2) >= 2 and all(len(BOT.files[i]) <= 1024 * 1024 for i in ids2), (len(ids2), share2["pkg_size"]))
            shutil.rmtree(folder)
            st, _, body = await call("GET", f"/p/{token}")
            check("bo'laklardan tiklanadi", st == 200 and g3d_share.manifest(job_id) == man2)
            web_archive.FETCH_LIMIT = 20 * 1024 * 1024

            print("5) Brauzer: telefonda (iPhone) Morph bilan ochiladi")
            await browser(port, token)
    finally:
        await runner.cleanup()


async def browser(port, token):
    from playwright.async_api import async_playwright

    from services.premium_presentation import html_render

    async with async_playwright() as pw:
        args = [a for a in html_render._LAUNCH_ARGS if a not in ("--disable-gpu", "--disable-software-rasterizer")]
        browser = await pw.chromium.launch(executable_path=html_render._executable(),
                                           args=args + ["--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                                        f"--host-resolver-rules=MAP {MAIN} 127.0.0.1"])
        ctx = await browser.new_context(**pw.devices["iPhone 13"])
        page = await ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(f"http://{MAIN}:{port}/p/{token}")
        await page.wait_for_function("window.__pv && window.__pv.views && window.__pv.views().length > 0", timeout=60000)
        brand = await page.inner_text(".pv-foot")
        check("telefonda ochildi, Edufayl nomi bilan", "Edufayl" in brand, brand)
        await page.screenshot(path=os.path.join(SHOTS, "iphone_1.png"))
        await page.evaluate("""() => window.__pv.go(1)""")
        await page.wait_for_function("window.__pv.cur() === 1 && !window.__pv.trans() && window.__pv.views().length === 1", timeout=30000)
        check("keyingi slaydga o'tdi (3D modellar bilan)", await page.evaluate("window.__pv.views().length") > 0)
        await page.screenshot(path=os.path.join(SHOTS, "iphone_2.png"))
        check("sahifada JS xatosi yo'q", not errors, errors)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
    print("\nRasmlar:", SHOTS)
    if FAILS:
        print(f"\nXATOLAR ({len(FAILS)}):", *FAILS, sep="\n  ")
        sys.exit(1)
    print("\nHAMMASI OK")
