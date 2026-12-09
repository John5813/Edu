"""«Global 3D» — chet elliklar uchun /3d oynasi (tayyor taqdimotga 3D modellar qo'shish).

1) Dvigatel: bo'sh joy (free / side / skip), matnlar o'zgarmaydi, 3D model + Morph + mualliflar slaydi;
2) Sayt (brauzer, telefon 390px va kompyuter 1366px): yuklash → tahlil → slaydlar → «Get» → kartalar va chek →
   admin tasdiqlaydi (credit_approved_payment) → buyurtma o'zi boshlanadi → «Download» va tayyor sahifalar;
3) Boshqa mijozning yuklamasi ko'rinmaydi, o'zbek saytida global3d turi yo'q, `3d.` domeni portalni ochadi.

    python test_global3d.py
"""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import types
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
TMP = tempfile.mkdtemp()
os.environ["GLOBAL3D_DIR"] = os.path.join(TMP, "store")
MODELS = os.path.join(TMP, "models")
os.environ["KATALOG3D_DIR"] = MODELS

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


import config  # noqa: E402
import database.database as dbmod  # noqa: E402
from database.database import Database, init_db  # noqa: E402
from database import global3d as store, web_accounts  # noqa: E402
from services import katalog3d, web_jobs, web_kinds  # noqa: E402,F401
import services.global3d as g3d  # noqa: E402
from services.global3d import orders, planner, slides as sl  # noqa: E402
from services.pro3d import images  # noqa: E402
import webapp  # noqa: E402

dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
web_jobs.RESULTS_DIR = os.path.join(TMP, "results")
web_jobs.KINDS["global3d"].heavy = False                  # og'ir navbat ishchisi (bot) testda ishlamaydi
webapp.BOT_USERNAME = "Edufayl_bot"

CAT = katalog3d.katalog()
A, B = "ce5b14926e494558ab584375a8d63ca7", "c8a568f1c1a746d4b2939b2f9a46f3d9"
for mid in (A, B):
    path = os.path.join(MODELS, CAT[mid]["fayl"]); os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copy("assets/med3d/skull/cranium.glb", path)
katalog3d.mavjud(ttl=0)

UNDERSTOOD = {"topic": "Ancient Egypt", "language": "en", "slides": {
    1: {"role": "cover"}, 2: {"role": "content"}, 3: {"role": "content"}, 4: {"role": "end"}}}
ASSIGNED = {1: {"model": A, "alt": [B], "labels": []}, 2: {"model": A, "alt": [B], "labels": ["Crown", "Face", "Neck"]},
            3: {"model": B, "alt": [A], "labels": ["Head", "Body"]}, 4: {"model": None, "alt": [], "labels": []}}
planner.understand = lambda slides: UNDERSTOOD
planner.candidates = lambda understood, slides, limit=40: [A, B]
planner.assign = lambda slides, understood, pool: ASSIGNED
images.locate = lambda pic, obj, parts: [(0.45 + 0.08 * i, 0.3 + 0.2 * i) for i in range(len(parts))]

TEXTS = {
    1: ["Ancient Egypt: Art and Beliefs"],
    2: ["Queen Nefertiti", "Nefertiti was the Great Royal Wife of Pharaoh Akhenaten.",
        "Her painted limestone bust is one of the most copied works of ancient Egypt.",
        "The bust shows her tall blue crown and a carefully balanced face.",
        "It was found in 1912 in the workshop of the sculptor Thutmose."],
    3: ["The sacred scarab", "Egyptians linked the scarab beetle with the sun god Khepri."],
    4: ["Thank you!"],
}


def make_deck(path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def slide(color):
        s = prs.slides.add_slide(blank); f = s.background.fill; f.solid(); f.fore_color.rgb = RGBColor.from_string(color)
        return s

    def box(s, x, y, w, h, lines, size, white=False):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); tb.text_frame.word_wrap = True
        for i, line in enumerate(lines):
            p = tb.text_frame.paragraphs[0] if i == 0 else tb.text_frame.add_paragraph()
            r = p.add_run(); r.text = line; r.font.size = Pt(size)
            if white:
                r.font.color.rgb = RGBColor(255, 255, 255)

    s = slide("F4EFE6"); box(s, 0.8, 2.6, 7, 1.6, TEXTS[1], 48)
    s = slide("FFFFFF"); box(s, 0.7, 0.5, 12, 1, TEXTS[2][:1], 36); box(s, 0.7, 1.6, 12, 5, TEXTS[2][1:], 22)
    s = slide("1E293B"); box(s, 0.7, 0.6, 6, 6, TEXTS[3], 26, white=True)
    s = slide("F4EFE6"); box(s, 3, 3, 7, 1.2, TEXTS[4], 54)
    prs.save(path)


def texts_of(path):
    from pptx import Presentation
    out = {}
    for n, s in enumerate(Presentation(path).slides, 1):
        out[n] = [p.text for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs if p.text]
    return out


def zip_text(path):
    z = zipfile.ZipFile(path)
    slides = sorted(n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
    return [z.read(n).decode("utf8", "ignore") for n in slides], [n for n in z.namelist() if n.endswith(".glb")]


class Sent:
    def __init__(self, chat_id, text, kw, message_id):
        self.chat = types.SimpleNamespace(id=chat_id); self.message_id = message_id; self.text, self.kw = text, kw


class FakeBot:
    id = 1

    def __init__(self):
        self.sent, self.n = [], 1000

    async def send_message(self, chat_id, text, **kw):
        self.n += 1; item = Sent(chat_id, text, kw, self.n); self.sent.append(item); return item


async def fake_copy(self, bot, admin_id, silent=False):
    return "file-id"


DECK = os.path.join(TMP, "Egypt.pptx")


def engine():
    print("1) Dvigatel")
    make_deck(DECK)
    uid = g3d.save_upload(1, open(DECK, "rb").read(), "Egypt.pptx")
    res = g3d.analyze_sync(uid, lambda st, p: None)
    meta = g3d.load(uid)
    modes = {r["n"]: r["spot"]["mode"] for r in meta["rows"]}
    check("tahlil tugadi", res.get("ok"), res)
    check("muqova — bo'sh joy, matnli slayd — surish yoki bo'sh joy, oxirgi slaydda model yo'q",
          modes[1] == "free" and modes[2] in ("side", "free") and meta["rows"][3]["model"] is None, modes)
    check("namuna slayd rasmi tayyor", os.path.isfile(os.path.join(g3d.folder(uid), "sample.jpg")))
    check("oldingi sahifalar rasmi (4 ta)", len(os.listdir(os.path.join(g3d.folder(uid), "before"))) == 4)
    out = os.path.join(TMP, "result.pptx")
    g3d.build_sync(uid, {r["n"]: r["model"] for r in meta["rows"]}, True, out_path=out)
    got = texts_of(out)
    for n, lines in TEXTS.items():
        check(f"{n}-slayd: mijoz matni so'zma-so'z o'zgarmadi", all(line in got[n] for line in lines), got[n])
    xml, glbs = zip_text(out)
    check("3D modellar qo'shildi (model3d + .glb)", sum("model3d" in x for x in xml) >= 3 and glbs, (len(glbs),))
    check("Morph o'tishi bor", any("morph" in x for x in xml))
    check("yorliqlar (2-slayd)", all(word in xml[1] for word in ("Crown", "Face", "Neck")))
    check("oxirida mualliflar (litsenziya) slaydi", len(xml) == 5, len(xml))
    check("oxirgi «Thank you» slaydiga model qo'yilmadi", "model3d" not in xml[3])
    # yorliqlar slayd ichida va matn ustiga chiqmaydi
    from pptx import Presentation
    prs = Presentation(out); W = prs.slide_width
    s2 = prs.slides[1]
    names = [sh.name for sh in s2.shapes]
    body = [sh for sh in s2.shapes if sh.has_text_frame and "Nefertiti was" in sh.text_frame.text][0]
    labels = [sh for sh in s2.shapes if sh.has_text_frame and sh.text_frame.text in ("Crown", "Face", "Neck")]
    check("yorliqlar slayd chegarasida", labels and all(0 <= sh.left and sh.left + sh.width <= W for sh in labels))
    spot = meta["rows"][1]["spot"]; E = 914400
    check("yorliqlar topilgan bo'sh joy ichida (matn ustiga tushmaydi)", all(
        spot["x"] - 0.05 <= sh.left / E and (sh.left + sh.width) / E <= spot["x"] + spot["w"] + 0.05
        and spot["y"] - 0.05 <= sh.top / E and (sh.top + sh.height) / E <= spot["y"] + spot["h"] + 0.05 for sh in labels),
        (spot, [(sh.left / E, sh.top / E) for sh in labels]))
    check("asl matn qutilari joyida qoldi (bo'sh joy rejimi)", body.left == 640080 and body.width == 10972800, names)
    # bo'sh taqdimot va noto'g'ri fayl
    try:
        g3d.save_upload(1, b"hello", "x.pptx"); bad = False
    except g3d.UploadError:
        bad = True
    check("PPTX bo'lmagan fayl rad etiladi", bad)
    return uid


async def web_flow():
    from aiohttp import web
    from playwright.async_api import async_playwright
    from bot.handlers.admin import credit_approved_payment
    from services import admin_bot
    from services.premium_presentation import html_render
    from services.receipts.web import WebMessage
    from webapp.server import create_web_app

    WebMessage.send_copy = fake_copy
    bot = FakeBot()
    webapp.BOT = bot
    admin_bot.for_admins = lambda b: b

    await init_db()
    tid = await web_accounts.create_web_user("google", "sub-1", "anna@example.com", "Anna", "en")
    other = await web_accounts.create_web_user("google", "sub-2", "bob@example.com", "Bob", "en")
    port = 8796; base = f"http://127.0.0.1:{port}"
    runner = web.AppRunner(create_web_app()); await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=html_render._executable(), args=html_render._LAUNCH_ARGS)

        async def page_for(vp, who):
            ctx = await browser.new_context(viewport=vp)
            if who:
                await ctx.add_cookies([{"name": "edu_session", "value": await web_accounts.create_session(who), "url": base}])
            page = await ctx.new_page(); errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            return ctx, page, errors

        print("2) Bosh sahifa (kirmagan, telefon 390px)")
        ctx, page, errors = await page_for({"width": 390, "height": 844}, None)
        await page.goto(base + "/3d?src=meta_test")
        await page.wait_for_selector("#drop")
        text = await page.inner_text("body")
        check("ingliz tilida, narxlar dollarda", "$1" in text and "up to 60 slides" in text, text[:300])
        check("oldin/keyin rasmlari yuklandi", await page.evaluate(
            "Promise.all([...document.querySelectorAll('#ba img')].map(i=>i.decode().then(()=>i.naturalWidth>0)))") == [True, True])
        width = await page.evaluate("document.documentElement.scrollWidth")
        check("telefonda gorizontal siljish yo'q", width <= 392, width)
        await page.screenshot(path=os.path.join(TMP, "home_phone.png"), full_page=True)
        await page.select_option("header select", "ru")
        await page.wait_for_timeout(200)
        check("rus tiliga o'tdi", any("а" <= ch <= "я" for ch in await page.inner_text("h1")))
        await page.select_option("header select", "kk")
        await page.wait_for_timeout(200)
        body = await page.inner_text("body")
        check("qozoq tiliga o'tdi", any(ch in body for ch in "әғқңөұүі"))
        await page.select_option("header select", "en")
        await page.set_input_files("#file", DECK)
        await page.wait_for_selector(".g-sheet, .sheet, [class*=sheet]", timeout=5000)
        check("kirmagan mijoz yuklasa — kirish oynasi (Google / Telegram)",
              "Telegram" in await page.inner_text("body"))
        check("xatolar yo'q", not errors, errors)
        await ctx.close()

        print("3) Yuklash → tahlil → slaydlar (kompyuter 1366px)")
        ctx, page, errors = await page_for({"width": 1366, "height": 900}, tid)
        await page.goto(base + "/3d?src=meta_test")
        await page.wait_for_selector("#drop")
        await page.set_input_files("#file", DECK)
        await page.wait_for_selector(".g-slides .g-slide", timeout=180000)
        check("4 slayd ko'rsatildi", await page.locator(".g-slides .g-slide").count() == 4)
        check("namuna slayd rasmi", await page.locator(".g-sample img").count() == 1)
        check("yorliqlar ko'rinadi (Crown)", "Crown" in await page.inner_text(".g-slides"))
        check("narx $1", "$1" in await page.inner_text(".g-pay"))
        check("akkaunt global deb belgilandi, manba saqlandi", await store.is_user(tid) and await store.source_of(tid) == "meta_test")
        await page.screenshot(path=os.path.join(TMP, "workspace_desktop.png"), full_page=True)
        upload_id = page.url.split("#/u/")[1]

        print("4) Begona mijoz bu yuklamani ko'ra olmaydi")
        ctx2, page2, _ = await page_for({"width": 800, "height": 600}, other)
        await page2.goto(base + "/3d")
        got = await page2.evaluate("async (id) => (await fetch('/api/v1/g3d/upload/' + id)).status", upload_id)
        check("boshqa akkaunt — 404", got == 404, got)
        got = await page2.evaluate("async (id) => (await fetch('/api/v1/g3d/upload/' + id + '/img/sample.jpg')).status", upload_id)
        check("rasmlari ham — 404", got == 404, got)
        got = await page2.evaluate("""async (id) => (await (await fetch('/api/v1/g3d/order', {method: 'POST',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({upload: id, picks: {}})})).json())""", upload_id)
        check("begona buyurtma — rad etildi", not got.get("ok"), got)
        await ctx2.close()

        print("5) To'lov: kartalar, chek → admin → o'zi boshlanadi")
        await page.click("#get")
        await page.wait_for_selector(".g-cardbox")
        sheet = await page.inner_text(".g-cardbox >> xpath=..")
        check("to'lov oynasida karta raqami va summa", "$1" in await page.inner_text("body") and await page.locator(".g-cardbox").count() >= 1, sheet)
        await page.screenshot(path=os.path.join(TMP, "pay_desktop.png"))
        receipt = os.path.join(TMP, "receipt.jpg"); shutil.copy("webapp/site/static/g3d/before.jpg", receipt)
        await page.set_input_files("#rfile input", receipt)
        await page.wait_for_selector(".g-alert.warn", timeout=15000)
        check("«checking» holati", "⏳" in await page.inner_text(".g-alert.warn"))
        check("adminga chek va tasdiqlash tugmalari yuborildi", bot.sent and "Global 3D" in bot.sent[-1].text
              and bot.sent[-1].kw.get("reply_markup") is not None, [s.text for s in bot.sent])
        order = (await store.orders(tid))[0]
        check("buyurtma kutishda", order["status"] == "waiting", order)
        payment = await Database.get_payment_by_id(int(order["payment_id"]))
        check("to'lov summasi narxga teng (so'mda)", int(payment.amount) == g3d.price_uzs(4), payment.amount)
        await credit_approved_payment(bot, Database, payment)
        order = (await store.orders(tid))[0]
        check("admin tasdiqladi — buyurtma o'zi boshlandi", order["status"] == "started" and order.get("job_id"), order)
        await page.wait_for_selector("a[href$='/file']", timeout=240000)
        check("tayyor: «Download»", await page.locator("a[href$='/file']").count() == 1)
        check("tayyor bo'lgach to'lov paneli yashirindi", await page.locator(".g-pay").count() == 0)
        await page.wait_for_function("[...document.querySelectorAll('.g-pages img')].length > 0 && [...document.querySelectorAll('.g-pages img')].every(i => i.complete && i.naturalWidth > 0)", timeout=30000)
        check("tayyor sahifalar rasmlari ko'rinadi", await page.locator(".g-pages img").count() == 5)
        user = await Database.get_user(tid)
        check("pul yechildi, balans 0", int(user.balance) == 0, user.balance)
        job = await page.evaluate("async (id) => (await (await fetch('/api/v1/g3d/upload/' + id)).json()).upload.jobs[0]", upload_id)
        resp = await page.evaluate("async (id) => (await fetch('/api/v1/jobs/' + id + '/file')).status", job["id"])
        check("fayl yuklab olinadi", resp == 200, resp)
        await page.screenshot(path=os.path.join(TMP, "done_desktop.png"), full_page=True)
        check("xatolar yo'q", not errors, errors)

        print("6) Telefonda ish maydoni va «Mening taqdimotlarim»")
        ctx3, page3, errors3 = await page_for({"width": 390, "height": 844}, tid)
        await page3.goto(base + "/3d#/u/" + upload_id)
        await page3.wait_for_selector(".g-slides .g-slide")
        width = await page3.evaluate("document.documentElement.scrollWidth")
        check("telefonda gorizontal siljish yo'q", width <= 392, width)
        await page3.screenshot(path=os.path.join(TMP, "workspace_phone.png"), full_page=True)
        await page3.select_option(".g-slides select[data-n='2']", index=1)
        check("model almashtirilsa — qayta yig'ish paneli qaytadi", await page3.locator(".g-pay #get").count() == 1)
        await page3.goto(base + "/3d#/my"); await page3.wait_for_selector(".g-row")
        check("ro'yxatda taqdimot bor", "Egypt" in await page3.inner_text(".g-list"))
        check("xatolar yo'q", not errors3, errors3)
        await ctx3.close()
        await ctx.close()

        print("7) O'zbek saytiga ta'sir yo'q")
        ctx, page, _ = await page_for({"width": 1200, "height": 800}, None)
        from webapp.api import _catalog
        check("o'zbek katalogida global3d yo'q", all(k["key"] != "global3d" for k in _catalog()["kinds"]))
        await page.goto(base + "/")
        check("oddiy domen — o'zbek bosh sahifasi", "3D Slides" not in await page.title())
        await ctx.close()
        await browser.close()

    import aiohttp
    async with aiohttp.ClientSession() as s:
        async with s.get(base + "/", headers={"Host": "3d.example.com"}) as r:
            body = await r.text()
        check("`3d.` domeni — portal", "g3d.js" in body)
        async with s.get(base + "/api/v1/g3d/config") as r:
            cfg = await r.json()
        check("config: narxlar va kartalar", cfg["prices"][0]["usd"] == 1 and cfg["cards"], cfg)
    await runner.cleanup()


async def main():
    engine()
    from services.premium_presentation import html_render
    if not html_render.available() or not shutil.which("soffice"):
        print("brauzer yoki LibreOffice yo'q — sayt qismi o'tkazib yuborildi")
    else:
        await web_flow()
    print("\nRasmlar:", TMP)
    print("NATIJA:", "hammasi o'tdi" if not FAILS else f"{len(FAILS)} ta xato: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    asyncio.run(main())
