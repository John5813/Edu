"""3D Slides: taqdimotni havola orqali ko'rsatish (slides3d.cloud/p/<token>) — slayd-shou va 3D Morph.

1) Server: havolani yoqish/o'chirish (faqat egasi), doimiy nusxa (yordamchi slaydlarsiz, GLB mazmuni bo'yicha),
   noindex + og:*, o'chirilganda 404, tahrirdan keyin yangi versiya, edufayl.org/p/... → slides3d.cloud.
2) Brauzer (kompyuter): jonli modellar, Morph (nomi bir xil modellar silliq o'tadi, yangisi paydo bo'ladi,
   yo'qolgani so'nadi, orqaga ham), klaviatura, bosish, slayd-shou (butun ekran, yashirinadigan boshqaruv, Esc).
3) Telefon: iPhone (Fullscreen API yo'q — kengaytirilgan ko'rinish, surish) va Android; WebGL'siz — rasmlar.
4) Sayt: «🔗 Share link» tugmasi (My files va tahrirlash oynasi).

    BOT_TOKEN=1:x python test_g3d_share.py
"""
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import uuid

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

TMP = tempfile.mkdtemp(prefix="g3dshare_")
dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
from services import web_jobs  # noqa: E402
web_jobs.RESULTS_DIR = os.path.join(TMP, "results")
os.makedirs(web_jobs.RESULTS_DIR, exist_ok=True)

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402

from database import global3d as store, web_accounts, web_store  # noqa: E402
from services import g3d_share, pptx_model_edit, web_decks  # noqa: E402
from webapp import global3d_api  # noqa: E402

PORTAL = "slides3d.cloud"
SHOTS = os.path.join(TMP, "shots")
os.makedirs(SHOTS, exist_ok=True)
EXAMPLE = "webapp/site/static/g3d/examples/animal-cell-3d-presentation.pptx"   # 6 slayd: 2,1,1,1,3,4 model


async def new_job(owner, title="Animal Cell"):
    job_id = uuid.uuid4().hex
    path = os.path.join(web_jobs.RESULTS_DIR, f"{job_id}.pptx")
    shutil.copy(EXAMPLE, path)
    await web_store.create_job(job_id, owner, "global3d_new", title, {"topic": title}, 0, charged=False)
    await web_store.update_job(job_id, status="done", result_path=path, result_name="Animal_Cell.pptx")
    return job_id, path


async def main():
    from webapp.server import create_web_app
    await init_db()
    anna = await web_accounts.create_web_user("google", "sub-a", "anna@example.com", "Anna", "en")
    bob = await web_accounts.create_web_user("google", "sub-b", "bob@example.com", "Bob", "en")
    job_id, path = await new_job(anna)
    port = 8797
    base = f"http://127.0.0.1:{port}"
    runner = web.AppRunner(create_web_app())
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anna_cookie = await web_accounts.create_session(anna)
    bob_cookie = await web_accounts.create_session(bob)
    try:
        async with aiohttp.ClientSession() as http:
            async def call(method, p, host=PORTAL, cookie=None, **kw):
                headers = {"Host": host, **kw.pop("headers", {})}
                if cookie:
                    headers["Cookie"] = f"edu_session={cookie}"
                async with http.request(method, base + p, headers=headers, allow_redirects=False, **kw) as r:
                    body = await r.read()
                    return r.status, r.headers, body

            def js(body):
                return json.loads(body.decode())

            print("1) Havola: yaratish, nusxa, ochiq sahifa")
            st, _, _ = await call("POST", f"/api/v1/g3d/deck/{job_id}/share", json={"on": True})
            check("kirmagan — havola yaratolmaydi", st == 401, st)
            st, _, _ = await call("POST", f"/api/v1/g3d/deck/{job_id}/share", cookie=bob_cookie, json={"on": True})
            check("boshqa mijoz — 404", st == 404, st)
            st, _, body = await call("GET", f"/api/v1/g3d/deck/{job_id}/share", cookie=anna_cookie)
            check("avval havola yo'q", st == 200 and js(body)["on"] is False and js(body)["url"] == "", body[:200])
            st, _, body = await call("POST", f"/api/v1/g3d/deck/{job_id}/share", cookie=anna_cookie, json={"on": True})
            d = js(body)
            m = re.fullmatch(r"https://slides3d\.cloud/p/([A-Za-z0-9_-]{20,})", d.get("url", ""))
            check("havola yaratildi: slides3d.cloud/p/<taxmin qilib bo'lmaydigan token>", st == 200 and d["on"] and m, d)
            token = m.group(1) if m else ""
            man = g3d_share.manifest(job_id)
            counts = [len(s["models"]) for s in man["slides"]]
            check("nusxa: 6 slayd, modellar 2-1-1-1-3-4", counts == [2, 1, 1, 1, 3, 4], counts)
            glbs = {mm["glb"] for s in man["slides"] for mm in s["models"]}
            check("GLB lar mazmuni bo'yicha bitta nusxada (5 xil model)", len(glbs) == 5 and all(re.fullmatch(r"g/[0-9a-f]{20}\.glb", g) for g in glbs), glbs)
            check("modelli slaydda modelsiz fon bor", all(s.get("bare") for s in man["slides"] if s["models"]))
            m5 = {mm["name"] for mm in man["slides"][4]["models"]}
            m6 = {mm["name"] for mm in man["slides"][5]["models"]}
            check("5→6 (3 → 4 model): 2 tasining nomi bir xil (Morph), 2 tasi yangi, 1 tasi yo'qoladi",
                  len(m5 & m6) == 2 and len(m6 - m5) == 2 and len(m5 - m6) == 1, (m5, m6))
            g3 = {g["name"] for g in man["slides"][2]["ghosts"]}
            m4 = {mm["name"] for mm in man["slides"][3]["models"]}
            g4 = {g["name"] for g in man["slides"][3]["ghosts"]}
            m3 = {mm["name"] for mm in man["slides"][2]["models"]}
            check("slayd tashqarisidagi Morph nusxalari saqlandi: 4-slayd modeli 3-slaydda chetda kutadi, "
                  "3-slayd modeli 4-slaydda chetga chiqadi", m4 <= g3 and m3 <= g4 and man.get("format") == g3d_share.FORMAT,
                  (g3, m4, g4, m3))

            st, headers, body = await call("GET", f"/p/{token}", headers={"Accept-Language": "en-US,en;q=0.9"})
            html = body.decode()
            check("ko'rish sahifasi ochiladi (kirishsiz)", st == 200 and 'id="pv-stage"' in html, st)
            check("noindex (meta va sarlavha)", '<meta name="robots" content="noindex, nofollow">' in html
                  and "noindex" in headers.get("X-Robots-Tag", ""), headers.get("X-Robots-Tag"))
            og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
            check("og:image — 1-slayd (to'liq manzil)", og and og.group(1).startswith(f"https://{PORTAL}/p/{token}/i/"), og and og.group(1))
            check("og:title — taqdimot nomi", '<meta property="og:title" content="Animal Cell">' in html)
            check("pastda «Made with 3D Slides → Create yours»", "Made with 3D Slides" in html and "Create yours" in html)
            check("sahifa keshlanmaydi (tahrirdan keyin yangisi)", headers.get("Cache-Control") == "no-cache", headers.get("Cache-Control"))
            check("JS/CSS versiyali (?v=)", re.search(r"/static/p3d\.js\?v=\w+", html) and re.search(r"/static/p3d\.css\?v=\w+", html)
                  and re.search(r'"m3d": "/static/g3d/m3d\.js\?v=\w+"', html), "")
            st, _, ru = await call("GET", f"/p/{token}", headers={"Accept-Language": "ru-RU,ru;q=0.9"})
            st2, _, uz = await call("GET", f"/p/{token}?lang=uz")
            st3, _, kk = await call("GET", f"/p/{token}", headers={"Accept-Language": "kk"})
            check("matnlar RU / UZ / KK", "Слайд-шоу" in ru.decode() and "Slayd-shou" in uz.decode()
                  and "Шығу" in kk.decode() and '<html lang="kk">' in kk.decode())
            shot = man["slides"][0]["shot"]
            st, headers, body = await call("GET", f"/p/{token}/{shot}")
            check("slayd rasmi: bir yil keshlanadi (Cloudflare)", st == 200 and "immutable" in headers.get("Cache-Control", "")
                  and headers.get("Content-Type") == "image/jpeg" and body[:2] == b"\xff\xd8", (st, headers.get("Cache-Control")))
            glb = sorted(glbs)[0]
            st, headers, body = await call("GET", f"/p/{token}/{glb}")
            check("GLB: model/gltf-binary, keshlanadi", st == 200 and body[:4] == b"glTF" and "immutable" in headers.get("Cache-Control", ""), st)
            st, _, _ = await call("GET", f"/p/{token}/i/../../test.db")
            st2, _, _ = await call("GET", f"/p/{token}/i/{'0' * 20}.jpg")
            st3, _, _ = await call("GET", f"/p/{token}/g/{shot[2:]}")
            check("begona yo'l / yo'q fayl / noto'g'ri tur — 404", st == 404 and st2 == 404 and st3 == 404, (st, st2, st3))
            st, headers, _ = await call("GET", f"/p/{token}", host="edufayl.org")
            check("edufayl.org/p/... → slides3d.cloud/p/...", st == 302 and headers.get("Location") == f"https://{PORTAL}/p/{token}", headers.get("Location"))
            st, _, body = await call("GET", "/p/nonexistent-token-xxxxxxxx")
            check("noma'lum havola — 404 sahifa (noindex)", st == 404 and b"noindex" in body, st)

            print("2) O'chirish / qayta yoqish")
            st, _, body = await call("POST", f"/api/v1/g3d/deck/{job_id}/share", cookie=anna_cookie, json={"on": False})
            check("o'chirildi", st == 200 and js(body)["on"] is False)
            st, headers, body = await call("GET", f"/p/{token}")
            st2, _, _ = await call("GET", f"/p/{token}/{shot}")
            check("o'chirilgan havola — 404 (sahifa ham, rasm ham)", st == 404 and st2 == 404 and "no-store" in headers.get("Cache-Control", ""), (st, st2))
            check("404 sahifada nima bo'lgani yozilgan", b"not available" in body)
            st, _, body = await call("POST", f"/api/v1/g3d/deck/{job_id}/share", cookie=anna_cookie, json={"on": True})
            check("qayta yoqilganda — o'sha havola", js(body)["url"].endswith("/p/" + token), js(body))
            st, _, _ = await call("GET", f"/p/{token}")
            check("yana ochiladi", st == 200, st)

            print("3) Tahrirdan keyin havolada yangi versiya; yordamchi slaydlar tashlab ketiladi")
            before = man["slides"][1]["models"][0]
            info = pptx_model_edit.slide_models(path, 2)["models"][0]
            deck = web_decks.load(job_id)
            await web_decks.pptx_models(job_id, path, 2, deck["version"],
                                        [{"id": info["id"], "x": 0.1, "y": 0.2, "w": info["w"], "rot": [0, 45, 0]}], {})
            g3d_share.REBUILD_DELAY = 0.1
            global3d_api.ARCHIVE_DELAY = 999
            global3d_api._schedule_archive(job_id)              # har saqlashdan keyin chaqiriladi
            for _ in range(200):
                await asyncio.sleep(0.1)
                after = g3d_share.manifest(job_id)["slides"][1]["models"][0]
                if abs(after["x"] - 0.1) < 1e-3:
                    break
            check("model surildi — havolada yangi joyi", abs(after["x"] - 0.1) < 1e-3 and abs(after["rot"][1] - 45) < 0.1
                  and abs(before["x"] - 0.1) > 1e-3, (before["x"], after["x"], after["rot"]))
            check("yangi sahifa surati yangi nom oldi (eski kesh ko'rinmaydi)", g3d_share.manifest(job_id)["slides"][1]["shot"] != man["slides"][1]["shot"])
            old_file = os.path.join(g3d_share.root(), job_id, man["slides"][1]["shot"])
            check("eskirgan fayl o'chirildi", not os.path.exists(old_file))
            deck = web_decks.load(job_id)
            kinds = ["", "", "helper", "", "", ""]
            deck["kinds"] = kinds
            web_decks.save(job_id, deck)
            data = await g3d_share.build(await web_store.get_job(job_id), path)
            check("yordamchi (o'tish) slayd ko'rsatilmaydi, raqamlar 1..5", [s["n"] for s in data["slides"]] == [1, 2, 3, 4, 5]
                  and [s["src"] for s in data["slides"]] == [1, 2, 4, 5, 6], [(s["n"], s["src"]) for s in data["slides"]])
            deck["kinds"] = [""] * 6
            web_decks.save(job_id, deck)
            await g3d_share.build(await web_store.get_job(job_id), path)

            print("4) Buyurtma muddati tugasa — havola ham o'chadi")
            gone_id, gone_path = await new_job(anna, "Gone")
            await store.set_share(gone_id, anna, True, "tok_" + uuid.uuid4().hex)
            os.makedirs(os.path.join(g3d_share.root(), gone_id), exist_ok=True)
            import aiosqlite
            async with aiosqlite.connect(dbmod.DATABASE_FILE) as conn:
                await conn.execute("DELETE FROM web_jobs WHERE id = ?", (gone_id,))
                await conn.commit()
            await g3d_share.purge_orphans()
            check("o'chgan buyurtmaning havolasi va nusxasi tozalandi", await store.share_of(gone_id) is None
                  and not os.path.exists(os.path.join(g3d_share.root(), gone_id)) and await store.share_of(job_id) is not None)

        await browser_checks(base, port, token, job_id, anna_cookie)
    finally:
        await runner.cleanup()


INIT_NO_GL = """
(() => { const g = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (t, o) { return /webgl/.test(t) ? null : g.call(this, t, o); }; })();
"""
INIT_IOS = """
(() => { Element.prototype.requestFullscreen = undefined; Element.prototype.webkitRequestFullscreen = undefined; })();
"""


async def browser_checks(base, port, token, job_id, cookie):
    from playwright.async_api import async_playwright
    from services.premium_presentation import html_render

    url = f"http://{PORTAL}:{port}/p/{token}"
    async with async_playwright() as pw:
        args = [a for a in html_render._LAUNCH_ARGS if a not in ("--disable-gpu", "--disable-software-rasterizer")]
        browser = await pw.chromium.launch(executable_path=html_render._executable(),
                                           args=args + ["--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                                                        f"--host-resolver-rules=MAP {PORTAL} 127.0.0.1"])

        async def open_page(ctx_kw, init=None):
            ctx = await browser.new_context(**ctx_kw)
            if init:
                await ctx.add_init_script(init)
            page = await ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            return ctx, page, errors

        async def live(page, n, timeout=30000):
            """n ta jonli model chizildi va fon modelsiz fonga almashdi."""
            await page.wait_for_function(
                f"window.__pv && __pv.views().length === {n} && __pv.views().every(v => v.view && !v.box.classList.contains('hide'))"
                " && !__pv.trans() && document.querySelector('#pv-bg img:last-child').src.indexOf(__pv_bare()) >= 0",
                timeout=timeout)

        print("5) Kompyuter (Chrome, 1366×800): ko'rish, Morph, klaviatura")
        ctx, page, errors = await open_page({"viewport": {"width": 1366, "height": 800}})
        await page.add_init_script("")
        await page.goto(url)
        await page.evaluate("window.__pv_bare = () => { const s = JSON.parse(document.getElementById('pv-data').textContent);"
                            " const c = s.slides[__pv.cur()]; return c.bare ? s.base + c.bare : '~'; }")
        await live(page, 2)
        box = await page.evaluate("(() => { const r = document.getElementById('pv-stage').getBoundingClientRect(); return [r.width, r.height]; })()")
        check("slayd 16:9 va oynaga sig'adi", abs(box[0] / box[1] - 16 / 9) < 0.01 and box[1] <= 800, box)
        check("1-slayd: 2 ta jonli 3D model (WebGL), hisob «1 / 6»", "1 / 6" in await page.inner_text(".pv-bar"))
        px = await page.evaluate("""(() => { const c = document.querySelector('.pv-mdl canvas'); const g = c.getContext('webgl2') || c.getContext('webgl');
          const p = new Uint8Array(4 * 64 * 64); g.readPixels(c.width / 2 - 32, c.height / 2 - 32, 64, 64, g.RGBA, g.UNSIGNED_BYTE, p);
          let n = 0; for (let i = 3; i < p.length; i += 4) if (p[i] > 0) n++; return n; })()""")
        check("model haqiqatan chizildi (canvas bo'sh emas)", px > 50, px)
        await page.screenshot(path=os.path.join(SHOTS, "1_desktop_slide1.png"))
        await page.keyboard.press("ArrowRight")
        await page.wait_for_timeout(900)
        mid = await page.evaluate("__pv.views().map(v => [v.name, v.box.style.left, v.box.classList.contains('hide')])")
        check("Morph davomida (1→2): umumiy model yo'lda, yo'qolgani so'nmoqda", any(not h for _, _, h in mid), mid)
        await page.screenshot(path=os.path.join(SHOTS, "2_desktop_morph_1to2.png"))
        await live(page, 1)
        check("2-slayd: 1 model, «2 / 6»", "2 / 6" in await page.inner_text(".pv-bar"))

        # 5→6 (3 → 4 model): nomi bir xil 2 tasi o'sha WebGL oynasida yangi joyiga silliq o'tadi, 2 tasi paydo
        # bo'ladi, 1 tasi so'nadi. Har kadrdagi ramka yozib boriladi (dasturiy WebGL sekin — bitta nuqtaga ishonilmaydi).
        await page.evaluate("__pv.go(4, true)")
        await live(page, 3)
        await page.evaluate("""__pv.views().forEach((v, i) => v.box.dataset.mark = 'k' + i); window.__tr = [];
          const raf = window.requestAnimationFrame.bind(window);
          window.requestAnimationFrame = (cb) => raf((t) => { if (typeof cb === 'function') cb(t); if (__pv.trans()) __tr.push([t, Object.fromEntries(__pv.views().map(v => [v.name, [v.pose.x, v.pose.y, v.pose.w, v.pose.rot[1]]]))]); });""")
        start = await page.evaluate("Object.fromEntries(__pv.views().map(v => [v.name, [v.pose.x, v.pose.y, v.pose.w, v.pose.rot[1]]]))")
        await page.keyboard.press(" ")
        await page.wait_for_timeout(500)
        await page.screenshot(path=os.path.join(SHOTS, "3_desktop_morph_5to6.png"))
        await live(page, 4)
        end = await page.evaluate("Object.fromEntries(__pv.views().map(v => [v.name, [v.pose.x, v.pose.y, v.pose.w, v.pose.rot[1], v.box.dataset.mark || '']]))")
        trace = await page.evaluate("__tr")
        kept = [n for n in end if end[n][4]]
        sl = g3d_share.manifest(job_id)["slides"]
        common = {m["name"] for m in sl[4]["models"]} & {m["name"] for m in sl[5]["models"]}
        check("5→6: nomi bir xil 2 model o'sha WebGL oynasida qoldi, jami 4 model", sorted(kept) == sorted(common) and len(end) == 4, end)
        # Playwright ham kutish uchun requestAnimationFrame ishlatadi — faqat ramka o'zgargan kadrlar sanaladi.
        moved, prev = [], None
        for f in trace:
            key = [f[1].get(n) for n in kept]
            if key != prev:
                moved.append(f)
                prev = key
        trace = [f for f in moved if [f[1].get(n) for n in kept] != [start.get(n) for n in kept]]
        steps = {n: [f[1][n] for f in trace if n in f[1]] for n in kept}
        smooth = [n for n in kept if any(
            any(min(a, b) + 1e-4 < c < max(a, b) - 1e-4 for a, b, c in zip(start[n], end[n][:4], q)) for q in steps[n])]
        frames = len(trace)
        span = (trace[-1][0] - trace[0][0]) if frames > 1 else 0
        check(f"Morph: oraliq kadrlar bor ({frames} kadr, {span / 1000:.1f} s), ramka boshidan oxiriga silliq",
              len(smooth) == len(kept) and frames >= 8 and 1700 <= span <= 4000, (frames, span, start, end))
        print(f"       Morph 5→6: {frames} kadr / {span:.0f} ms (dasturiy WebGL, 4 ta canvas)")
        await page.screenshot(path=os.path.join(SHOTS, "4_desktop_slide6.png"))
        check("«6 / 6», ▶ o'chiq", "6 / 6" in await page.inner_text(".pv-bar") and await page.is_disabled(".pv-bar [data-go='1']"))
        await page.keyboard.press("PageUp")
        await page.wait_for_timeout(700)
        back = await page.evaluate("__pv.views().map(v => [v.name, getComputedStyle(v.box).opacity])")
        await live(page, 3)
        check("orqaga (◀ 6→5): 4 → 3 model, ortiqchasi so'ndi", len(back) == 3 and "5 / 6" in await page.inner_text(".pv-bar"), back)
        # 3→4: har slaydda bitta, boshqa model. PowerPoint'dagidek: eskisi chetga uchib chiqadi, yangisi chetdan uchib kiradi.
        await page.evaluate("__pv.go(2, true)")
        await live(page, 1)
        await page.evaluate("""window.__fly = []; const raf2 = window.requestAnimationFrame.bind(window);
          window.requestAnimationFrame = (cb) => raf2((t) => { if (typeof cb === 'function') cb(t);
            if (__pv.trans()) __fly.push([...document.querySelectorAll('#pv-m3 .pv-mdl')].map(b => [b.style.top, getComputedStyle(b).opacity])); });""")
        old_top = await page.evaluate("__pv.views()[0].box.style.top")
        await page.keyboard.press("ArrowRight")
        await page.wait_for_timeout(900)
        await page.screenshot(path=os.path.join(SHOTS, "2b_desktop_fly_3to4.png"))
        await live(page, 1)
        fly = await page.evaluate("__fly")
        two = [f for f in fly if len(f) == 2]
        tops = sorted({float(b[0].rstrip('%')) for f in two for b in f})
        check("3→4: ikkala model bir vaqtda uchadi (biri chiqadi, biri kiradi), so'nmaydi",
              len(two) >= 10 and all(o == "1" for f in two for _, o in f), (len(two), two[:2]))
        check("3→4: yangi model yuqoridan (slayd tashqarisidan, top < 0) kirib keladi", tops and tops[0] < -20 and len(tops) > 10,
              tops[:5])
        await page.keyboard.press("Home")
        await live(page, 2)
        check("Home → 1-slayd", "1 / 6" in await page.inner_text(".pv-bar"))
        for _ in range(5):                                  # tez-tez bosish: Morph o'rtasida keyingisi
            await page.keyboard.press("ArrowRight")
            await page.wait_for_timeout(90)
        await live(page, 4)
        n_canvas = await page.evaluate("document.querySelectorAll('#pv-m3 canvas').length")
        for _ in range(5):
            await page.keyboard.press("ArrowLeft")
            await page.wait_for_timeout(60)
        await live(page, 2)
        left = await page.evaluate("[document.querySelectorAll('#pv-m3 .pv-mdl').length, document.querySelectorAll('#pv-bg img').length]")
        check("tez bosishda ham to'g'ri: oxirida 4 model, qaytganda 2 model, ortiqcha canvas/rasm qolmaydi",
              n_canvas == 4 and left[0] == 2 and left[1] == 1, (n_canvas, left))
        await page.keyboard.press("PageDown")
        await page.wait_for_function("__pv.cur() === 1")
        await page.keyboard.press("ArrowLeft")
        await page.wait_for_function("__pv.cur() === 0")
        r = await page.evaluate("(() => { const r = document.getElementById('pv-stage').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
        await page.mouse.click(r[0] + r[2] * 0.8, r[1] + r[3] / 2)
        await page.wait_for_function("__pv.cur() === 1")
        await page.mouse.click(r[0] + r[2] * 0.1, r[1] + r[3] / 2)
        await page.wait_for_function("__pv.cur() === 0")
        check("PageDown / ← / slaydni bosish (o'ng — keyingi, chap — oldingi) ishlaydi", True)
        await page.keyboard.press("End")
        await page.wait_for_function("__pv.cur() === 5")
        check("manzilda slayd raqami (#6)", page.url.endswith("#6"), page.url)

        print("6) Slayd-shou (butun ekran)")
        await page.evaluate("__pv.go(2, true)")
        await live(page, 1)
        await page.click("#pv-play")
        await page.wait_for_timeout(400)
        fs = await page.evaluate("[document.getElementById('pv').classList.contains('show'), !!document.fullscreenElement]")
        check("▶ Slideshow: butun ekran (Fullscreen API)", fs[0] and fs[1], fs)
        st = await page.evaluate("(() => { const r = document.getElementById('pv-stage').getBoundingClientRect(); return [r.width, r.height, innerWidth, innerHeight]; })()")
        check("slayd butun ekranga sig'di", abs(st[0] - st[2]) < 2 or abs(st[1] - st[3]) < 2, st)
        check("boshqaruv ko'rinadi: ✕ Exit, ◀ 3 / 6 ▶", await page.is_visible("#pv-exit") and "3 / 6" in await page.inner_text(".pv-ovbar"))
        await page.wait_for_timeout(700)
        bgs = await page.evaluate("[...document.querySelectorAll('#pv-bg img.on')].map(i => i.naturalWidth)")
        check("slayd-shouda fon rasmi joyida (tez almashtirishdan keyin ham)", bgs and bgs[-1] == 1280, bgs)
        await page.screenshot(path=os.path.join(SHOTS, "5_slideshow_controls.png"))
        await page.wait_for_timeout(3400)
        check("3 s dan keyin boshqaruv yashirinadi", await page.evaluate("document.getElementById('pv').classList.contains('idle')"))
        await page.screenshot(path=os.path.join(SHOTS, "6_slideshow_clean.png"))
        await page.mouse.move(300, 300)
        await page.mouse.move(320, 310)
        check("sichqoncha qimirlasa — qaytadi", not await page.evaluate("document.getElementById('pv').classList.contains('idle')"))
        await page.keyboard.press("ArrowRight")
        await page.wait_for_function("__pv.cur() === 3")
        await live(page, 1)
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(500)
        after = await page.evaluate("[document.getElementById('pv').classList.contains('show'), !!document.fullscreenElement, __pv.cur()]")
        check("Esc — chiqadi, o'sha slaydda qoladi (4)", after == [False, False, 3], after)
        await page.click("#pv-play")
        await page.wait_for_timeout(300)
        await page.click("#pv-exit")
        await page.wait_for_timeout(300)
        check("✕ Exit tugmasi ham chiqaradi", not await page.evaluate("document.getElementById('pv').classList.contains('show')"))
        check("xatolar yo'q (kompyuter)", not errors, errors)
        await ctx.close()

        print("7) iPhone (Safari'dagidek: Fullscreen API yo'q) — kengaytirilgan ko'rinish, surish")
        iphone = dict(pw.devices["iPhone 13"])
        iphone.pop("default_browser_type", None)
        ctx, page, errors = await open_page(iphone, INIT_IOS)
        await page.goto(url)
        await page.evaluate("window.__pv_bare = () => { const s = JSON.parse(document.getElementById('pv-data').textContent);"
                            " const c = s.slides[__pv.cur()]; return c.bare ? s.base + c.bare : '~'; }")
        await live(page, 2)
        width = await page.evaluate("document.documentElement.scrollWidth")
        check("telefonda gorizontal siljish yo'q", width <= iphone["viewport"]["width"] + 1, width)
        await page.screenshot(path=os.path.join(SHOTS, "7_iphone_portrait.png"))

        async def swipe(dx):
            await page.evaluate("""(dx) => { const s = document.getElementById('pv-stage'), r = s.getBoundingClientRect();
              const x = r.left + r.width / 2, y = r.top + r.height / 2;
              const t = (cx) => new Touch({identifier: 1, target: s, clientX: cx, clientY: y});
              s.dispatchEvent(new TouchEvent('touchstart', {touches: [t(x)], changedTouches: [t(x)], bubbles: true}));
              s.dispatchEvent(new TouchEvent('touchend', {touches: [], changedTouches: [t(x + dx)], bubbles: true})); }""", dx)
        await swipe(-120)
        await page.wait_for_function("__pv.cur() === 1")
        await swipe(120)
        await page.wait_for_function("__pv.cur() === 0")
        check("surish: chapga — keyingi, o'ngga — oldingi", True)
        await page.wait_for_timeout(2500)
        await page.tap("#pv-play")
        await page.wait_for_timeout(400)
        ios = await page.evaluate("(() => { const p = document.getElementById('pv'), r = p.getBoundingClientRect(); return [p.classList.contains('show'), !!document.fullscreenElement, getComputedStyle(p).position, r.width, r.height, innerWidth, innerHeight]; })()")
        check("iPhone: kengaytirilgan ko'rinish (butun oyna, Fullscreen API'siz)", ios[0] and not ios[1] and ios[2] == "fixed"
              and abs(ios[3] - ios[5]) < 2 and abs(ios[4] - ios[6]) < 2, ios)
        bar = await page.evaluate("(() => { const r = document.querySelector('.pv-ovbar').getBoundingClientRect(); return [r.bottom, innerHeight]; })()")
        check("iPhone (tik): boshqaruv ekran pastida, slayd ustida emas", bar[1] - bar[0] < 40, bar)
        await page.screenshot(path=os.path.join(SHOTS, "8_iphone_slideshow.png"))
        await page.wait_for_timeout(3300)
        idle = await page.evaluate("document.getElementById('pv').classList.contains('idle')")
        await page.tap("#pv-stage", position={"x": 200, "y": 100})
        await page.wait_for_timeout(200)
        shown = await page.evaluate("[document.getElementById('pv').classList.contains('idle'), __pv.cur()]")
        check("teginish avval yashirin boshqaruvni ko'rsatadi (slayd almashmaydi)", idle and shown == [False, 0], (idle, shown))
        await page.tap("#pv-stage", position={"x": 300, "y": 100})
        await page.wait_for_function("__pv.cur() === 1")
        await page.tap("#pv-exit")
        await page.wait_for_timeout(300)
        check("iPhone: ✕ Exit — oddiy ko'rinish, o'sha slayd", not await page.evaluate("document.getElementById('pv').classList.contains('show')")
              and await page.evaluate("__pv.cur()") == 1)
        await page.set_viewport_size({"width": 844, "height": 390})
        await page.wait_for_timeout(300)
        await page.tap("#pv-play")
        await page.wait_for_timeout(2500)
        await page.screenshot(path=os.path.join(SHOTS, "9_iphone_landscape_slideshow.png"))
        check("xatolar yo'q (iPhone)", not errors, errors)
        await ctx.close()

        print("8) Android (Pixel 7) va WebGL'siz brauzer")
        pixel = dict(pw.devices["Pixel 7"])
        pixel.pop("default_browser_type", None)
        ctx, page, errors = await open_page(pixel)
        await page.goto(url)
        await page.evaluate("window.__pv_bare = () => { const s = JSON.parse(document.getElementById('pv-data').textContent);"
                            " const c = s.slides[__pv.cur()]; return c.bare ? s.base + c.bare : '~'; }")
        await live(page, 2)
        await page.tap("#pv-play")
        await page.wait_for_timeout(400)
        check("Android: butun ekran", await page.evaluate("!!document.fullscreenElement"))
        await page.screenshot(path=os.path.join(SHOTS, "10_android_slideshow.png"))
        check("xatolar yo'q (Android)", not errors, errors)
        await ctx.close()

        ctx, page, errors = await open_page({"viewport": {"width": 1280, "height": 760}}, INIT_NO_GL)
        await page.goto(url)
        await page.wait_for_timeout(800)
        await page.keyboard.press("ArrowRight")
        await page.wait_for_timeout(900)
        state = await page.evaluate("[__pv.cur(), __pv.views().length, document.querySelector('#pv-bg img:last-child').src]")
        man = g3d_share.manifest(job_id)
        check("WebGL'siz: slayd rasmlari (modellar rasmi bilan), almashish ishlaydi", state[0] == 1 and state[1] == 0
              and state[2].endswith(man["slides"][1]["shot"]), state)
        check("WebGL'siz: izoh ko'rsatildi", "3D is not supported" in await page.inner_text("#pv-hint"))
        check("xatolar yo'q (WebGL'siz)", not errors, errors)
        await ctx.close()

        print("9) Sayt: «🔗 Share link» tugmasi")
        ctx, page, errors = await open_page({"viewport": {"width": 1366, "height": 860}})
        await ctx.add_cookies([{"name": "edu_session", "value": cookie, "url": f"http://{PORTAL}:{port}"}])
        await page.goto(f"http://{PORTAL}:{port}/#/my")
        await page.wait_for_selector("[data-share]")
        await page.click("[data-share]")
        await page.wait_for_selector("#sh-url")
        got = await page.input_value("#sh-url")
        check("My files: havola oynasi, havola tayyor", got.endswith("/p/" + token), got)
        await page.screenshot(path=os.path.join(SHOTS, "11_share_dialog.png"))
        await page.click(".g-share-sw")
        await page.wait_for_function("!document.querySelector('#sh-url')")
        check("o'chirish — havola yashirindi", "Link is off" in await page.inner_text("#g-share"))
        async with aiohttp.ClientSession() as http:
            async with http.get(f"{base}/p/{token}", headers={"Host": PORTAL}) as r:
                check("…va havola 404", r.status == 404, r.status)
        await page.click(".g-share-sw")
        await page.wait_for_selector("#sh-url")
        check("qayta yoqish — o'sha havola", (await page.input_value("#sh-url")).endswith("/p/" + token))
        await page.keyboard.press("Escape")
        check("Esc — oyna yopildi", await page.locator("#g-share").count() == 0)
        await page.goto(f"http://{PORTAL}:{port}/#/e/{job_id}")
        await page.wait_for_selector("#ed-share", timeout=60000)
        await page.click("#ed-share")
        await page.wait_for_selector("#sh-url")
        check("tahrirlash oynasida ham «Share link»", (await page.input_value("#sh-url")).endswith("/p/" + token))
        await page.screenshot(path=os.path.join(SHOTS, "12_editor_share.png"))
        src = open("webapp/site/static/g3d.js", encoding="utf-8").read()
        check("sayt matnlari 4 tilda (EN/RU/KK/UZ)", src.count("sh_btn:") == 4 and all(w in src for w in ("Поделиться", "Havola bilan", "бөлісу")))
        check("xatolar yo'q (sayt)", not [e for e in errors if "favicon" not in e], errors)
        await ctx.close()
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\nRasmlar: {SHOTS}")
    print("HAMMASI OK" if not FAILS else f"XATOLAR ({len(FAILS)}): {FAILS}")
    sys.exit(1 if FAILS else 0)
