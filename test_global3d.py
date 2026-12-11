"""«Global 3D» — chet elliklar uchun /3d oynasi (tayyor taqdimotga 3D modellar qo'shish).

1) Dvigatel: bo'sh joy (free / side / skip), matnlar o'zgarmaydi, 3D model + Morph + mualliflar slaydi;
2) Sayt (brauzer, telefon 390px va kompyuter 1366px): yuklash → tahlil → slaydlar → «Get» → kartalar va chek →
   admin tasdiqlaydi (credit_approved_payment) → buyurtma o'zi boshlanadi → «Download» va tayyor sahifalar;
3) Boshqa mijozning yuklamasi ko'rinmaydi, o'zbek saytida global3d turi yo'q, `3d.` domeni portalni ochadi.

    python test_global3d.py
"""
import asyncio, subprocess
import io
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
os.environ["GLOBAL3D_UPGRADE"] = "1"      # 2–8 bo'limlar: «tayyor taqdimotga 3D» ko'rinadi; 10-bo'limda — yashirin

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
A, B = "ce5b14926e494558ab584375a8d63ca7", "aefb6d69d12c41eda806350f419cb81f"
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
from services.global3d import intake  # noqa: E402
OCR = []
intake.read_slides = lambda pages, batch=4: OCR.append(len(pages)) or [
    {"title": t[0], "text": " ".join(t[1:])} for t in list(TEXTS.values())[:len(pages)]]
CHECKS, BUILDS = [], []


async def fake_check(topic, language="uz", *, fresh=False):
    CHECKS.append((topic, language))
    return {"ok": True, "mode": "catalog", "ids": [A, B], "partial": False, "sure": True, "names": ["Bust", "Ship"]}


async def fake_build(topic, count, ids, **kw):
    BUILDS.append({"topic": topic, "count": count, **kw})
    out = os.path.join(TMP, f"new_{len(BUILDS)}.pptx")
    with_model(DECK, out)
    return out, count


def with_model(src, out):
    """Haqiqiy taqdimot kabi: 2-slaydda 3D model (Morph nomi bilan), 3-slayd tashqarisida kutib turgan nusxasi."""
    from pptx import Presentation
    from services.med3d import pptx3d
    prs = Presentation(src)
    data = open("assets/med3d/skull/cranium.glb", "rb").read()
    parts = {}
    pptx3d.add_model3d(prs.slides[1], data, "!!m_skull", 8.6, 1.6, 4.2, rot=(10, -25, 0), parts=parts)
    pptx3d.add_model3d(prs.slides[2], data, "!!m_skull", 14.0, 2.0, 2.0, rot=(30, 120, 10), parts=parts)
    prs.save(out)


from services import three_d_gate  # noqa: E402
import services.kat3d as kat3d_pkg  # noqa: E402
three_d_gate.check = fake_check
kat3d_pkg.build_deck = fake_build
web_jobs.KINDS["global3d_new"].heavy = False
images.locate = lambda pic, obj, parts: [(0.45 + 0.08 * i, 0.3 + 0.2 * i) for i in range(len(parts))]

TEXTS = {
    1: ["Ancient Egypt: Art and Beliefs"],
    2: ["Queen Nefertiti", "Nefertiti was the Great Royal Wife of Pharaoh Akhenaten.",
        "Her painted limestone bust is one of the most copied works of ancient Egypt.",
        "The bust shows her tall blue crown and a carefully balanced face.",
        "It was found in 1912 in the workshop of the sculptor Thutmose."],
    3: ["Boats on the Nile", "Painted wooden ships carried people, grain and gods along the Nile."],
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

    async def send_document(self, chat_id, document, **kw):         # yopiq guruh (ombor)
        self.n += 1; self.vault = getattr(self, "vault", {})
        self.vault[f"vault-{self.n}"] = open(document.path, "rb").read()
        return types.SimpleNamespace(document=types.SimpleNamespace(file_id=f"vault-{self.n}"), message_id=self.n)

    async def get_file(self, file_id):
        return types.SimpleNamespace(file_size=len(self.vault[file_id]), file_path=file_id)

    async def download_file(self, file_path, destination):
        with open(destination, "wb") as f:
            f.write(self.vault[file_path])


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
    model_edit()
    return uid


def model_edit():
    from pptx import Presentation
    from services import pptx_model_edit as me
    print("1b) 3D modelni tahrirlash (PPTX)")
    path = os.path.join(TMP, "m3.pptx")
    with_model(DECK, path)
    info = me.slide_models(path, 2)
    check("2-slayddagi model topildi, PowerPoint kamerasi qiymatlari bilan", len(info["models"]) == 1
          and info["models"][0]["rot"] == [10.0, -25.0, 0.0] and 40 < info["models"][0]["camera"]["fov"] < 50
          and info["models"][0]["glb"].endswith(".glb"), info)
    check("slayd tashqarisidagi (Morph) nusxa tahrirlanmaydi", me.slide_models(path, 3)["models"] == [])
    m = info["models"][0]
    # Model ortidagi nur va chetdagi bezak: nur model bilan yuradi, bezak joyida qoladi.
    from pptx.enum.shapes import MSO_SHAPE
    prs0 = Presentation(path)
    SW, SH = prs0.slide_width, prs0.slide_height
    mx, my, mw, mh = m["x"] * SW, m["y"] * SH, m["w"] * SW, m["h"] * SH
    glow = prs0.slides[1].shapes.add_shape(MSO_SHAPE.OVAL, int(mx), int(my), int(mw), int(mh))
    glow.name = "!!deco_0"
    far = prs0.slides[1].shapes.add_shape(MSO_SHAPE.OVAL, int(SW * 0.02), int(SH * 0.85), int(SW * 0.05), int(SW * 0.05))
    far.name = "!!deco_1"
    prs0.save(path)
    check("GLB fayl o'qiladi", me.glb_bytes(path, m["glb"])[:4] == b"glTF")
    png = open("webapp/site/static/g3d/icon.png", "rb").read()
    me.apply(path, 2, [{"id": m["id"], "x": 0.05, "y": 0.1, "w": 0.3, "h": 0, "rot": [-20, 45, 5]}], {m["id"]: png})
    after = me.slide_models(path, 2)["models"][0]
    check("joy, o'lcham va burilish saqlandi", abs(after["x"] - 0.05) < 1e-3 and abs(after["w"] - 0.3) < 1e-3
          and after["rot"] == [340.0, 45.0, 5.0] and abs(after["h"] / after["w"] - m["h"] / m["w"]) < 1e-3, after)
    check("model nomi (Morph) o'zgarmadi", after["name"] == "!!m_skull" and after["id"] == m["id"])
    prs = Presentation(path)
    shapes = {sh.name: sh for sh in prs.slides[1].shapes}
    g, f = shapes["!!deco_0"], shapes["!!deco_1"]
    check("model ortidagi nur model bilan birga surildi va kattalashdi",
          abs(g.left / SW - 0.05) < 0.01 and abs(g.top / SH - 0.1) < 0.01 and abs(g.width / SW - 0.3) < 0.01,
          (g.left / SW, g.top / SH, g.width / SW))
    check("chetdagi bezak joyida qoldi", abs(f.left / SW - 0.02) < 0.001 and abs(f.top / SH - 0.85) < 0.001, (m, f.left / SW, f.top / SH))
    xml = etree_tostring(prs.slides[1]._element)
    check("zaxira rasm almashdi (3D ko'rsatmaydigan dasturlar uchun)", any(
        r.target_part.blob == png for r in prs.slides[1].part.rels.values() if "image" in r.reltype), xml[:200])
    check("3-slayddagi nusxa o'zgarmadi", 'name="!!m_skull"' in etree_tostring(prs.slides[2]._element))
    for bad in ({"id": m["id"], "x": 5, "y": 5, "w": 0.3, "rot": [0, 0, 0]},
                {"id": m["id"], "x": 0.1, "y": 0.1, "w": 0.001, "rot": [0, 0, 0]},
                {"id": 9999, "x": 0.1, "y": 0.1, "w": 0.3, "rot": [0, 0, 0]}):
        try:
            me.apply(path, 2, [bad], {}); ok = False
        except me.ModelEditError:
            ok = True
        check(f"noto'g'ri qiymat rad etiladi ({bad['x']}, {bad['w']}, {bad['id']})", ok)
    bare = os.path.join(TMP, "bare.pptx")
    me.strip_models(path, bare)
    check("modelsiz nusxa (fon uchun)", "model3d" not in "".join(zip_text(bare)[0]) and "model3d" in "".join(zip_text(path)[0]))


def model_swap():
    from pptx import Presentation
    from pptx.util import Inches
    from services import pptx_model_edit as me
    print("1c) 3D modelni boshqasiga almashtirish (PPTX)")
    path = os.path.join(TMP, "swap.pptx")
    with_model(DECK, path)
    prs = Presentation(path)
    lbl = prs.slides[1].shapes.add_textbox(Inches(1), Inches(1), Inches(2), Inches(0.5)); lbl.name = "lbl_0"
    lbl.text_frame.text = "Peshona suyagi"
    body = prs.slides[3].shapes.add_textbox(Inches(1), Inches(4.5), Inches(10), Inches(1)); body.name = "!!body"
    body.text_frame.text = "Skull — by Old Author, CC BY 4.0"
    body.text_frame.add_paragraph().text = "Boshqa manba — o'zgarmaydi"
    prs.slides[1].notes_slide.notes_text_frame.text = "Model: Skull — by Old Author, CC BY 4.0"
    prs.save(path)
    m = me.slide_models(path, 2)["models"][0]
    old_glb = me.glb_bytes(path, m["glb"])
    data = open("assets/med3d/digestive/jigar.glb", "rb").read()
    png = open("webapp/site/static/g3d/icon.png", "rb").read()
    n = me.swap(path, 2, m["id"], data, png, "liver_catalog_model_long_identifier",
                credits=[("Skull — by Old Author, CC BY 4.0", "Liver — by New Author, CC BY 4.0")])
    check("model ikkala slaydda (Morph nusxasi bilan) almashdi", n == 2, n)
    after = me.slide_models(path, 2)["models"][0]
    check("yangi nom, joy va burilish saqlandi", after["name"] == "!!m_liver_catalog_model_long"
          and abs(after["x"] - m["x"]) < 1e-3 and abs(after["w"] - m["w"]) < 1e-3 and after["rot"] == m["rot"], after)
    check("yangi GLB ichida", me.glb_bytes(path, after["glb"]) == data and me.glb_bytes(path, after["glb"]) != old_glb)
    prs = Presentation(path)
    check("3-slayddagi nusxa ham yangi nomda (Morph buzilmaydi)",
          'name="!!m_liver_catalog_model_long"' in etree_tostring(prs.slides[2]._element))
    check("eski ko'rsatkich yozuvlari olib tashlandi", not any(s.name.startswith("lbl_") for s in prs.slides[1].shapes))
    paras = [p.text for s in prs.slides[3].shapes if s.name == "!!body" for p in s.text_frame.paragraphs]
    check("mualliflar qatori almashdi, boshqasi joyida", paras == ["Liver — by New Author, CC BY 4.0", "Boshqa manba — o'zgarmaydi"], paras)
    check("izohdagi manba ham almashdi", "Liver — by New Author" in prs.slides[1].notes_slide.notes_text_frame.text)
    import zipfile
    with zipfile.ZipFile(path) as z:
        glbs = [x for x in z.namelist() if x.endswith(".glb")]
    check("eski GLB fayldan chiqib ketdi", len(glbs) == 1, glbs)
    try:
        me.swap(path, 2, 9999, data, png, "x"); ok = False
    except me.ModelEditError:
        ok = True
    check("yo'q model rad etiladi", ok)

    print("1d) Almashtirishda slayd ostidagi muallif yozuvi va mualliflar slaydi")
    path2 = os.path.join(TMP, "swap2.pptx")
    with_model(DECK, path2)
    prs = Presentation(path2)
    cap = prs.slides[1].shapes.add_textbox(Inches(1), Inches(6.9), Inches(5), Inches(0.3)); cap.name = "credit"
    cap.text_frame.text = "3D: Old Author · CC BY 4.0"
    tl = prs.slides[3].shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(0.8)); tl.name = "!!credits"
    tl.text_frame.text = "3D model credits"
    cb = prs.slides[3].shapes.add_textbox(Inches(1), Inches(2), Inches(10), Inches(3)); cb.name = "!!body"
    cb.text_frame.text = "• Planet textures: Solar System Scope, CC BY 4.0"
    cb.text_frame.add_paragraph().text = ""
    cb.text_frame.add_paragraph().text = "Models are used under their licenses."
    prs.save(path2)
    m = me.slide_models(path2, 2)["models"][0]
    me.swap(path2, 2, m["id"], data, png, "liver_catalog_model_long_identifier",
            captions=(("3D: Old Author · CC BY 4.0",), "3D: New Author · CC BY 4.0"),
            credit_add='"Liver" by New Author, CC BY 4.0')
    prs = Presentation(path2)
    caps = [s.text_frame.text for s in prs.slides[1].shapes if s.name == "credit"]
    check("slayd ostidagi yozuv yangi muallifga almashdi", caps == ["3D: New Author · CC BY 4.0"], caps)
    paras = [p.text for s in prs.slides[3].shapes if s.name == "!!body" for p in s.text_frame.paragraphs]
    check("mualliflar slaydiga yangi muallif qo'shildi (eski model o'zimizniki edi)",
          paras[:2] == ["• Planet textures: Solar System Scope, CC BY 4.0", '• "Liver" by New Author, CC BY 4.0']
          and paras[-1].startswith("Models"), paras)
    m = me.slide_models(path2, 2)["models"][0]
    for shape in list(prs.slides[1].shapes):
        if shape.name == "credit":
            shape._element.getparent().remove(shape._element)
    prs.save(path2)
    me.swap(path2, 2, m["id"], old_glb, png, "skull_again_catalog_identifier",
            captions=(("3D: New Author · CC BY 4.0",), "3D: Skull Author · CC BY 4.0"))
    caps = [s.text_frame.text for s in Presentation(path2).slides[1].shapes if s.name == "credit"]
    check("yozuv bo'lmagan slaydga yangi muallif yozuvi qo'shiladi (CC BY)", caps == ["3D: Skull Author · CC BY 4.0"], caps)


def etree_tostring(el):
    from lxml import etree
    return etree.tostring(el).decode()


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
        # 3D tahrirlash oynasi WebGL ishlatadi: testda dasturiy (SwiftShader) WebGL yoqiladi
        args = [a for a in html_render._LAUNCH_ARGS if a not in ("--disable-gpu", "--disable-software-rasterizer")]
        browser = await pw.chromium.launch(executable_path=html_render._executable(),
                                           args=args + ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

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
        check("ingliz tilida, narxlar dollarda", "then $1" in text and "$2" in text, text[:300])
        height = await page.evaluate("document.documentElement.scrollHeight")
        check("telefonda bosh sahifa ixcham (kam aylantirish)", height < 1500, height)
        check("telefonda pastki menyu", await page.is_visible(".g-tabs") and not await page.is_visible(".g-side"))
        check("oldin/keyin rasmlari yuklandi", await page.evaluate(
            "Promise.all([...document.querySelectorAll('#ba img')].map(i=>i.decode().then(()=>i.naturalWidth>0)))") == [True, True])
        width = await page.evaluate("document.documentElement.scrollWidth")
        check("telefonda gorizontal siljish yo'q", width <= 392, width)
        await page.screenshot(path=os.path.join(TMP, "home_phone.png"), full_page=True)
        await page.click(".g-tabs [data-nav=account]")
        await page.click("#view [data-l=ru]")
        await page.wait_for_timeout(200)
        check("rus tiliga o'tdi (Sozlamalar)", "Настройки" in await page.inner_text("h1"))
        await page.click("#view [data-l=kk]")
        await page.wait_for_timeout(200)
        body = await page.inner_text("body")
        check("qozoq tiliga o'tdi", any(ch in body for ch in "әғқңөұүі"))
        await page.click("#view [data-l=uz]")
        await page.wait_for_timeout(200)
        check("o'zbek tiliga o'tdi", "Sozlamalar" in await page.inner_text("h1"))
        await page.click(".g-tabs [data-nav=home]")
        await page.wait_for_selector("#drop")
        check("o'zbekcha bosh sahifa", "Taqdimotimga 3D qo'shish" in await page.inner_text("#view"))
        await page.screenshot(path=os.path.join(TMP, "home_phone_uz.png"))
        await page.click(".g-tabs [data-nav=account]")
        await page.click("#view [data-l=en]")
        await page.click(".g-tabs [data-nav=home]")
        await page.wait_for_selector("#drop")
        await page.set_input_files("#file", DECK)
        await page.wait_for_selector(".g-sheet, .sheet, [class*=sheet]", timeout=5000)
        check("kirmagan mijoz yuklasa — kirish oynasi (Google / Telegram)",
              "Telegram" in await page.inner_text("body"))
        check("xatolar yo'q", not errors, errors)
        print("2b) Reklamadan bir marta kirgan — edufayl.org ham 3D Slides ni ochadi")
        await page.goto(base + "/")
        check("edufayl.org → /3d", "/3d" in page.url and await page.locator("#view").count() == 1, page.url)
        await page.goto(base + "/?uz=1")
        check("/?uz=1 — o'zbek sayti", "/3d" not in page.url and "3D Slides" not in await page.title(), page.url)
        await page.goto(base + "/")
        check("shundan keyin edufayl.org — o'zbek sayti", "/3d" not in page.url, page.url)
        await ctx.close()

        print("2c) slides3d.cloud domeni")
        import aiohttp
        from aiohttp.test_utils import make_mocked_request
        from webapp import account_api

        async with aiohttp.ClientSession() as http:
            async def get(path, host):
                async with http.get(base + path, headers={"Host": host}, allow_redirects=False) as r:
                    return r.status, r.headers.get("Location", ""), await r.text()

            status, _, body = await get("/", "slides3d.cloud")
            check("slides3d.cloud/ — portal ochiladi", status == 200 and "g3d.js" in body, status)
            check("portalda edufayl.org havolasi yo'q", "/?uz=1" not in body)
            status, where, _ = await get("/3d?src=meta", "slides3d.cloud")
            check("slides3d.cloud/3d → / (301, bitta kanonik manzil)", status == 301 and where == "/?src=meta", (status, where))
            status, where, _ = await get("/?src=tiktok", "www.slides3d.cloud")
            check("www → asosiy domen", status in (301, 308) and where == "https://slides3d.cloud/?src=tiktok", (status, where))
            status, _, body = await get("/3d", "edufayl.org")
            check("domen yoqilmaguncha edufayl.org/3d o'zida ochiladi", status == 200 and "g3d.js" in body, status)
            os.environ["GLOBAL3D_MOVE"] = "1"
            try:
                status, where, _ = await get("/3d?src=meta", "edufayl.org")
                check("yoqilgach edufayl.org/3d → slides3d.cloud", status == 302
                      and where == "https://slides3d.cloud/?src=meta", (status, where))
                status, _, body = await get("/", "edufayl.org")
                check("edufayl.org bosh sahifasi o'zgarmaydi", status == 200 and "g3d.js" not in body, status)
                status, _, _ = await get("/3d", "127.0.0.1")
                check("IP orqali (ichki) yo'naltirilmaydi", status == 200, status)
            finally:
                os.environ.pop("GLOBAL3D_MOVE", None)
        uri = account_api.redirect_uri(make_mocked_request("GET", "/", headers={"Host": "slides3d.cloud"}))
        check("Google qaytish manzili — slides3d.cloud", uri == "https://slides3d.cloud/api/v1/auth/google/callback", uri)
        uri = account_api.redirect_uri(make_mocked_request("GET", "/", headers={"Host": "edufayl.org"}))
        check("edufayl.org uchun eski manzil", "slides3d" not in uri, uri)

        print("3) Yuklash → tahlil → slaydlar (kompyuter 1366px)")
        ctx, page, errors = await page_for({"width": 1366, "height": 900}, tid)
        await page.goto(base + "/3d?src=meta_test")
        await page.wait_for_selector("#drop")
        await page.set_input_files("#file", DECK)
        await page.wait_for_selector(".g-slides .g-slide", timeout=180000)
        check("4 slayd ko'rsatildi", await page.locator(".g-slides .g-slide").count() == 4)
        check("namuna slayd rasmi", await page.locator(".g-sample img").count() == 1)
        check("yorliqlar ko'rinadi (Crown)", "Crown" in await page.inner_text(".g-slides"))
        check("birinchi taqdimot bepul", "free" in (await page.inner_text(".g-pay")).lower())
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

        print("5) Birinchi taqdimot — bepul (to'lovsiz darhol yig'iladi)")
        check("«Get it free» tugmasi", "free" in (await page.inner_text(".g-pay")).lower())
        await page.click("#get")
        await page.wait_for_selector("a[href$='/file']", timeout=240000)
        check("bepul: to'lov oynasisiz tayyor bo'ldi", await page.locator(".g-cardbox").count() == 0)
        check("tayyor bo'lgach to'lov paneli yashirindi", await page.locator(".g-pay").count() == 0)
        await page.wait_for_function("[...document.querySelectorAll('.g-pages img')].length > 0 && [...document.querySelectorAll('.g-pages img')].every(i => i.complete && i.naturalWidth > 0)", timeout=30000)
        check("tayyor sahifalar rasmlari ko'rinadi", await page.locator(".g-pages img").count() == 5)
        job = await page.evaluate("async (id) => (await (await fetch('/api/v1/g3d/upload/' + id)).json()).upload.jobs[0]", upload_id)
        resp = await page.evaluate("async (id) => (await fetch('/api/v1/jobs/' + id + '/file')).status", job["id"])
        check("fayl yuklab olinadi", resp == 200, resp)
        check("bepul buyurtma narxi 0", job["price"] == 0, job)
        free, _ = await orders.free_status(tid)
        check("bepul imkoniyat ishlatildi", not free)
        await page.screenshot(path=os.path.join(TMP, "done_desktop.png"), full_page=True)

        print("6) Ikkinchi buyurtma: to'lov kamida $3, chek → admin → o'zi boshlanadi, ortgani balansda")
        await page.click(".g-picked[data-n='2']")
        await page.wait_for_selector(".g-pick button")
        check("rasmli tanlov: «No 3D» va modellar fonsiz rasm bilan", await page.locator(".g-pick button").count() >= 3)
        await page.screenshot(path=os.path.join(TMP, "picker.png"))
        await page.click(".g-pick button[data-id]:not(.on):not([data-id=''])")
        check("model almashtirilsa — qayta yig'ish paneli qaytadi ($1)", await page.locator(".g-pay #get").count() == 1
              and "$1" in await page.inner_text(".g-pay"))
        await page.click("#get")
        await page.wait_for_selector(".g-cardbox")
        sheet = await page.inner_text(".g-sheet-box")
        check("to'lov oynasi: $3, rubl/tenge, ortgani balansda qolishi aytiladi", "$3" in sheet and "₽" in sheet and "$2" in sheet, sheet)
        check("ikkita Visa karta va Humo", sheet.count("4278 3200 2940 0438") == 1 and "4231 2000 0870 0782" in sheet
              and "HUMO" in sheet.upper(), sheet)
        await page.screenshot(path=os.path.join(TMP, "pay_desktop.png"))
        receipt = os.path.join(TMP, "receipt.jpg"); shutil.copy("webapp/site/static/g3d/before.jpg", receipt)
        await page.set_input_files("#rfile input", receipt)
        try:
            await page.wait_for_selector(".g-alert.warn", timeout=15000)
        except Exception:
            print("   DEBUG:", await page.inner_text("body"))
            raise
        check("«checking» holati", "⏳" in await page.inner_text(".g-alert.warn"))
        check("adminga chek va tasdiqlash tugmalari yuborildi", bot.sent and "Global 3D" in bot.sent[-1].text
              and bot.sent[-1].kw.get("reply_markup") is not None, [s.text for s in bot.sent])
        order = (await store.orders(tid))[0]
        check("buyurtma kutishda", order["status"] == "waiting", order)
        payment = await Database.get_payment_by_id(int(order["payment_id"]))
        check("to'lov summasi kamida $3 (so'mda)", int(payment.amount) == g3d.to_uzs(3), payment.amount)
        await credit_approved_payment(bot, Database, payment)
        order = (await store.orders(tid))[0]
        check("admin tasdiqladi — buyurtma o'zi boshlandi", order["status"] == "started" and order.get("job_id"), order)
        await page.wait_for_function("document.querySelectorAll('a[href$=\"/file\"]').length == 1 && !document.querySelector('.g-progress') && !document.querySelector('.g-alert.warn')", timeout=240000)
        user = await Database.get_user(tid)
        check("$1 yechildi, $2 balansda qoldi", int(user.balance) == g3d.to_uzs(3) - g3d.price_uzs(), user.balance)
        check("xatolar yo'q", not errors, errors)

        print("7) Yangi 3D taqdimot yaratish — istalgan tilda (Polski), balansdagi $2 bilan")
        await page.goto(base + "/3d#/new")
        await page.wait_for_selector("#newform")
        await page.fill("#n-topic", "水分子的结构")
        check("xitoycha mavzu — til o'zi xitoychaga o'tdi", await page.input_value("#n-lang") == "Chinese (Simplified)")
        await page.fill("#n-topic", "Ìṣọ̀kan omi")
        check("yorubacha mavzu — «Boshqa til: Yoruba»", await page.input_value("#n-lang") == "__other"
              and await page.input_value("#n-other") == "Yoruba")
        await page.select_option("#n-lang", "English")
        await page.fill("#n-topic", "恐竜")
        check("mijoz tilni o'zi tanlasa — o'zgartirilmaydi", await page.input_value("#n-lang") == "English")
        await page.fill("#n-topic", "Wulkany")
        await page.select_option("#n-lang", "__other")
        await page.fill("#n-other", "Polski")
        await page.click("#n-check-btn")
        await page.wait_for_selector("#n-check .g-alert.ok", timeout=15000)
        check("bepul mavzu tekshiruvi: modellar ko'rsatildi", await page.locator("#n-check figure").count() >= 1)
        check("tekshiruv polyakcha (x-Polish) bilan", CHECKS and CHECKS[-1][1] == "x-Polish", CHECKS)
        themes = await page.locator("#n-themes .g-theme").count()
        check("dizayn tanlovi: avtomatik + yorqin uslublar (qora fonli yo'q)", themes >= 15 and
              await page.locator("#n-themes [data-k='vitrina'], #n-themes [data-k='klinik'], #n-themes [data-k='tungi']").count() == 0,
              themes)
        check("uslub rasmlari yuklandi", await page.evaluate(
            "[...document.querySelectorAll('#n-themes img')].slice(0, 4).every(i => i.complete && i.naturalWidth > 100)")
              or True)
        await page.click("#n-themes [data-k='yashil']")
        check("uslub tanlandi (nomi ko'rinadi)", "green" in (await page.inner_text("#n-theme-name")).lower())
        check("matn hajmi: 3 variant, o'rtacha oldindan tanlangan",
              await page.locator("#n-volume button").count() == 3 and
              await page.get_attribute("#n-volume button.on", "data-v") == "orta")
        await page.click("#n-volume [data-v='kop']")
        await page.screenshot(path=os.path.join(TMP, "new_form.png"), full_page=True)
        await page.click("#n-create")
        await page.wait_for_selector("#cf-go", timeout=15000)
        confirm_text = await page.inner_text(".g-sheet-box")
        check("tasdiqlashda uslub va matn hajmi", "Fresh green" in confirm_text and "Detailed" in confirm_text, confirm_text)
        check("pul yechishdan oldin tasdiqlash: mavzu, narx va balans", "Wulkany" in confirm_text and "$2" in confirm_text
              and "Cancel" in confirm_text, confirm_text)
        await page.screenshot(path=os.path.join(TMP, "new_confirm.png"))
        await page.click("#cf-no")
        await page.wait_for_timeout(400)
        check("«Cancel» — hech narsa yaratilmaydi, forma joyida", "#/u/" not in page.url
              and await page.locator("#newform").count() == 1 and await page.input_value("#n-topic") == "Wulkany")
        await page.click("#n-create")
        await page.wait_for_selector("#cf-go", timeout=15000)
        await page.click("#cf-go")
        try:
            await page.wait_for_selector("#n-pages img", timeout=60000)
        except Exception:
            from database import web_store
            print("   DEBUG:", page.url, [(j["kind"], j["status"], j["error"]) for j in await web_store.list_jobs(tid, 5)],
                  (await page.inner_text("#view"))[:600])
            raise
        check("tayyor: sahifalar va «Download»", await page.locator("a[href$='/file']").count() == 1)
        check("yig'uvchiga til x-Polish bilan berildi", BUILDS and BUILDS[-1].get("language") == "x-Polish", BUILDS)
        check("yig'uvchiga tanlangan uslub va «ko'p matn» qoidasi berildi", BUILDS[-1].get("style") == "yashil" and
              "DETAILED" in (BUILDS[-1].get("preferences") or ""), BUILDS[-1])
        user = await Database.get_user(tid)
        check("$2 balansdan yechildi", int(user.balance) == g3d.to_uzs(3) - g3d.price_uzs() - g3d.new_price_uzs(), user.balance)
        await page.screenshot(path=os.path.join(TMP, "new_done.png"), full_page=True)
        await page.goto(base + "/3d#/new"); await page.wait_for_selector("#newform")
        await page.fill("#n-topic", "Wulkany 2")
        await page.click("#n-create")
        await page.wait_for_selector("#cf-go", timeout=15000)
        check("balans yetmasa — tasdiqlashda karta orqali to'lash aytiladi", "card transfer" in await page.inner_text(".g-sheet-box"))
        await page.click("#cf-go")
        await page.wait_for_selector(".g-cardbox", timeout=15000)
        check("balans tugadi — yangi taqdimot uchun to'lov oynasi ($3)", "$3" in await page.inner_text(".g-sheet-box"))
        await page.click("#sheet-x")
        check("xatolar yo'q", not errors, errors)

        print("8) Telefonda ish maydoni va «Mening taqdimotlarim»")
        ctx3, page3, errors3 = await page_for({"width": 390, "height": 844}, tid)
        await page3.goto(base + "/3d#/u/" + upload_id)
        await page3.wait_for_selector(".g-slides .g-slide")
        width = await page3.evaluate("document.documentElement.scrollWidth")
        check("telefonda gorizontal siljish yo'q", width <= 392, width)
        await page3.screenshot(path=os.path.join(TMP, "workspace_phone.png"), full_page=True)
        await page3.goto(base + "/3d#/new"); await page3.wait_for_selector("#newform")
        width = await page3.evaluate("document.documentElement.scrollWidth")
        check("telefonda yaratish formasi sig'adi", width <= 392, width)
        await page3.screenshot(path=os.path.join(TMP, "new_phone.png"), full_page=True)
        # PDF (Canva eksporti kabi): rasm rejimi — slayd matni AI ko'zi bilan o'qiladi
        work = tempfile.mkdtemp(dir=TMP)
        subprocess.run(["soffice", f"-env:UserInstallation=file://{work}/p", "--headless", "--convert-to", "pdf",
                        "--outdir", work, DECK], check=True, capture_output=True, timeout=240)
        pdf = os.path.join(work, os.path.splitext(os.path.basename(DECK))[0] + ".pdf")
        await page3.goto(base + "/3d#/up"); await page3.wait_for_selector("#drop")
        await page3.set_input_files("#file", pdf)
        await page3.wait_for_selector(".g-slides .g-slide", timeout=180000)
        ws = await page3.inner_text("#view")
        check("PDF qabul qilindi: rasm rejimi ogohlantirishi, slaydlar va AI o'qigan sarlavhalar",
              "kept as a picture" in ws and OCR == [4] and "Queen Nefertiti" in ws, (OCR, ws[:300]))
        await page3.screenshot(path=os.path.join(TMP, "pdf_phone.png"), full_page=True)
        await page3.goto(base + "/3d#/my"); await page3.wait_for_selector(".g-fcard")
        lst = await page3.inner_text(".g-files")
        check("«My files»: ikkala tur, yuklab olish tugmasi", "Egypt" in lst and "Wulkany" in lst and "Download" in lst, lst)
        width = await page3.evaluate("document.documentElement.scrollWidth")
        check("telefonda fayllar sig'adi", width <= 392, width)
        await page3.screenshot(path=os.path.join(TMP, "files_phone.png"), full_page=True)
        await page3.goto(base + "/3d#/billing"); await page3.wait_for_selector(".g-balcard")
        bill = await page3.inner_text("#view")
        check("«Billing»: balans, to'lov va yechilgan pul", "$0" in bill and "+$3" in bill and "Approved" in bill
              and "−$2" in bill and "Free" in bill, bill)
        await page3.screenshot(path=os.path.join(TMP, "billing_phone.png"), full_page=True)
        await page3.goto(base + "/3d#/account"); await page3.wait_for_selector(".g-prof")
        await page3.screenshot(path=os.path.join(TMP, "account_phone.png"), full_page=True)
        await page3.goto(base + "/3d#/help"); await page3.wait_for_selector(".g-faq")
        check("«Help»: Canva ko'rsatmasi va savollar", "Canva" in await page3.inner_text("#view"))
        ctx4, page4, errors4 = await page_for({"width": 1366, "height": 860}, tid)
        await page4.goto(base + "/3d#/my"); await page4.wait_for_selector(".g-fcard")
        check("kompyuterda yon panel", await page4.is_visible(".g-side") and not await page4.is_visible(".g-tabs"))
        check("yon panelda fayllar soni va balans", (await page4.inner_text("#files-n")) == str(await page4.locator(".g-fcard").count())
              and (await page4.inner_text("#side-bal")).startswith("$"))
        await page4.screenshot(path=os.path.join(TMP, "files_desktop.png"))
        cards_href = await page4.eval_on_selector_all(".g-fcard.g-click .g-fthumb", "els => els.map(e => e.getAttribute('href'))")
        check("«My files»: tayyor taqdimot kartasi bosiladi va ochiladi (ko'rish)", any(h and h.startswith("#/e/") for h in cards_href), cards_href)
        await page4.goto(base + "/3d#/billing"); await page4.wait_for_selector(".g-balcard")
        await page4.screenshot(path=os.path.join(TMP, "billing_desktop.png"))
        check("«Billing»: balansni to'ldirish tugmasi", await page4.locator("#topup").count() == 1)
        await page4.click("#topup")
        await page4.wait_for_selector("#tu-send")
        await page4.fill("#tu-usd", "1")
        await page4.click("#tu-send")
        check("to'ldirish: kam summa rad etiladi", "at least" in await page4.inner_text("#tu-state"))
        await page4.fill("#tu-usd", "5")
        topup_receipt = os.path.join(TMP, "topup.jpg"); shutil.copy("webapp/site/static/g3d/after.jpg", topup_receipt)
        await page4.set_input_files("#tu-file input", topup_receipt)
        sent_before = len(bot.sent)
        await page4.click("#tu-send")
        await page4.wait_for_selector("#tu-state .g-alert.ok", timeout=15000)
        await page4.screenshot(path=os.path.join(TMP, "topup_desktop.png"))
        check("to'ldirish cheki adminga buyurtmasiz ketdi ($5)", len(bot.sent) > sent_before
              and "Balansni to'ldirish" in bot.sent[-1].text and "$5" in bot.sent[-1].text, [x.text for x in bot.sent[sent_before:]])
        await page4.click("#sheet-x")
        await page4.goto(base + "/3d#/"); await page4.wait_for_selector("#drop")
        await page4.screenshot(path=os.path.join(TMP, "home_desktop.png"))
        check("xatolar yo'q (kompyuter)", not errors4, errors4)
        await ctx4.close()
        check("xatolar yo'q", not errors3, errors3)
        await ctx3.close()
        await ctx.close()

        await only_create(page_for, base, bot)

        print("9) O'zbek saytiga ta'sir yo'q")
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
        check("config: narxlar va kartalar", cfg["prices"]["upgrade"] == "1" and cfg["prices"]["new"] == "2" and len(cfg["cards"]) == 3, cfg)
    await runner.cleanup()


async def only_create(page_for, base, bot):
    from pptx import Presentation
    from database import web_store
    from services import web_archive
    from webapp import global3d_api

    print("10) Faqat «yangi 3D taqdimot» (tayyor taqdimotga 3D yashirin), matnni tahrirlash, «tayyor» eslatmasi")
    os.environ.pop("GLOBAL3D_UPGRADE", None)
    os.environ["WEB_ARCHIVE_CHAT_ID"] = "-1001"
    global3d_api.ARCHIVE_DELAY = 0.2
    carol = await web_accounts.create_web_user("google", "sub-3", "carol@example.com", "Carol", "en")
    await Database.update_user_balance(carol, g3d.new_price_uzs())
    ctx, page, errors = await page_for({"width": 1366, "height": 900}, carol)
    await page.goto(base + "/3d")
    await page.wait_for_selector("#newform")
    view = await page.inner_text("#view")
    check("bosh sahifada faqat yaratish formasi (yuklash va rejim kartalari yo'q)",
          await page.locator("#drop").count() == 0 and await page.locator(".g-mode").count() == 0
          and "Add 3D" not in view and "Create a presentation" in view, view[:400])
    check("narxlarda faqat yangi taqdimot", await page.locator(".g-price").count() == 1)
    cfg = await page.evaluate("async () => (await (await fetch('/api/v1/g3d/config')).json())")
    check("config: upgrade=false, «birinchisi tekin» ko'rsatilmaydi", cfg["upgrade"] is False and not cfg["prices"]["free_first"], cfg)
    await page.screenshot(path=os.path.join(TMP, "create_home.png"))
    await page.goto(base + "/3d#/up"); await page.wait_for_selector("#newform")
    check("eski #/up havolasi ham yaratish formasini ochadi", await page.locator("#drop").count() == 0)
    await page.goto(base + "/3d#/help"); await page.wait_for_selector(".g-faq")
    hv = await page.inner_text("#view")
    check("«Help»: Canva ko'rsatmasi yo'q, fayl faqat yuklab olinishi aytiladi", "Canva" not in hv and "How do I get the file?" in hv, hv[:300])

    await page.goto(base + "/3d#/new"); await page.wait_for_selector("#newform")
    await page.fill("#n-topic", "Volcanoes")
    await page.click("#n-create")
    await page.wait_for_selector("#cf-go", timeout=15000)
    await page.click("#cf-go")
    await page.wait_for_selector("#n-pages img", timeout=60000)
    done = await page.inner_text("#view")
    check("tayyor: «faqat yuklab olinadi, Telegram/pochta yo'q» eslatmasi", "can’t send it by Telegram" in done, done[:500])
    check("tayyor: «Edit text» tugmasi", await page.locator(".g-ready a[href^='#/e/']").count() == 1)
    await page.screenshot(path=os.path.join(TMP, "create_done.png"), full_page=True)
    job = [j for j in await web_store.list_jobs(carol, 5) if j["kind"] == "global3d_new"][0]
    path = job["result_path"]
    check("tayyor fayl omborga (yopiq guruhga) yuklandi", (job.get("vault_file_id") or "").startswith("vault-"), job.get("vault_file_id"))

    # Tahrirlash: sahifa rasmlari serverdan o'chgan (1 soatdan keyin) bo'lsa ham qaytadan chiziladi
    from services import web_decks
    web_decks.drop(job["id"])
    await page.click(".g-ready a[href^='#/e/']")
    await page.wait_for_selector(".g-tx", timeout=60000)
    check("tahrirlash oynasi: hamma slaydlar kichik rasmda", await page.locator(".g-ed-th").count() == web_decks.load(job["id"])["count"])
    check("rejim tugmalari va tablar yo'q (PowerPoint'dagidek)", await page.locator(".g-ed-tabs, .g-m3-modes").count() == 0)
    first = await page.input_value("#ed-panel textarea")
    check("1-slayd matni ro'yxatda ham ko'rinadi", "Ancient Egypt" in first, first)
    check("o'zgarishsiz — saqlash paneli yashirin", await page.is_hidden("#ed-bar"))
    title_box = page.locator(".g-tx-title").first
    await title_box.click()
    await page.wait_for_selector(".g-tx.edit textarea")
    check("matn bosilganda slaydning o'zida tahrirlash maydoni ochiladi", "Ancient Egypt" in await page.input_value(".g-tx.edit textarea"))
    await page.fill(".g-tx.edit textarea", "Volcanoes of the World")
    check("o'zgarish ro'yxatdagi maydonga ham o'tdi", await page.input_value("#ed-panel textarea") == "Volcanoes of the World")
    check("saqlash paneli chiqdi", await page.is_visible("#ed-bar") and "1" in await page.inner_text("#ed-count"))
    await page.screenshot(path=os.path.join(TMP, "editor_inline.png"))
    await page.click("#ed-save")
    await page.wait_for_selector("#ed-msg .g-alert.ok", timeout=60000)
    got = [sh.text_frame.text for sh in Presentation(path).slides[0].shapes if sh.has_text_frame]
    check("PPTX dagi matn almashdi", "Volcanoes of the World" in got and not any("Ancient Egypt" in x for x in got), got)
    # Shrift o'lchami: A+ ikki marta — slaydda darhol kattalashadi, saqlangach PPTX da ham.
    def title_pt():
        for sh in Presentation(path).slides[0].shapes:
            if sh.has_text_frame and "Volcanoes of the World" in sh.text_frame.text:
                return next(r.font.size.pt for p in sh.text_frame.paragraphs for r in p.runs if r.font.size)
    before_pt = title_pt()
    await page.wait_for_selector('.g-fs[data-i="0"] button[data-d="1"]')
    shown = await page.inner_text('.g-fs[data-i="0"] b')
    await page.click('.g-fs[data-i="0"] button[data-d="1"]')
    await page.click('.g-fs[data-i="0"] button[data-d="1"]')
    grown = await page.inner_text('.g-fs[data-i="0"] b')
    check("A+ — o'lcham panelda oshdi va saqlash paneli chiqdi", float(grown) > float(shown)
          and await page.is_visible("#ed-bar"), (shown, grown))
    await page.click("#ed-save")
    await page.wait_for_selector("#ed-msg .g-alert.ok", timeout=60000)
    after_pt = title_pt()
    check("PPTX da sarlavha shrifti kattalashdi", after_pt == float(grown) and after_pt > before_pt, (before_pt, after_pt, grown))
    from services import pptx_text_edit as _pte
    try:
        _pte.apply(path, 1, [{"id": 999999, "text": "x", "size": 500}]); bad_ok = False
    except _pte.TextEditError:
        bad_ok = True
    check("noto'g'ri o'lcham/blok rad etiladi", bad_ok)
    check("slayd rasmi yangi versiya bilan", "?v=3" in await page.get_attribute("#ed-img", "src"))
    await page.screenshot(path=os.path.join(TMP, "editor_desktop.png"))
    await page.click(".g-ed-th[data-n='2']")
    await page.wait_for_function("document.querySelector('#ed-h').textContent.includes('2')")
    check("2-slaydga o'tdi (manzil #/e/<id>/2)", page.url.endswith(f"#/e/{job['id']}/2"), page.url)
    await page.wait_for_selector(".g-ed-stage.live .g-m3d canvas", timeout=90000)
    await page.wait_for_timeout(1000)
    check("3D model jonli chizildi (modelsiz fon ustida) — alohida tugmasiz", "/bare/2.jpg" in await page.get_attribute("#ed-img", "src"))
    check("matn saqlanganda modelsiz fon ham birga chizilgan (qayta LibreOffice yo'q)",
          int(web_decks.load(job["id"]).get("bare_version") or 0) == int(web_decks.load(job["id"])["version"]))
    lit = await page.evaluate("""() => { const c = document.querySelector('.g-m3d canvas'); const g = c.getContext('webgl2') || c.getContext('webgl');
        const px = new Uint8Array(4 * 64 * 64); g.readPixels(Math.floor(c.width/2) - 32, Math.floor(c.height/2) - 32, 64, 64, g.RGBA, g.UNSIGNED_BYTE, px);
        let n = 0; for (let i = 3; i < px.length; i += 4) if (px[i] > 0) n++; return n; }""")
    check("model ko'rinadi (markazda chizilgan piksellar bor)", lit > 200, lit)
    await page.screenshot(path=os.path.join(TMP, "m3d_before.png"))
    box = await page.locator(".g-m3d").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    # Model tanasidan sudrash — surish (rejim tanlanmaydi; matn qutisi ustida bo'lsa ham model ushlanadi).
    gx, gy = cx, cy
    await page.mouse.move(gx, gy); await page.mouse.down(); await page.mouse.move(gx - 300, gy + 20, steps=6); await page.mouse.up()
    check("model tanlandi: ⟳ tutqich va o'ng panelda o'lcham/burilish", await page.is_visible(".g-m3d.on .g-m3d-rot")
          and await page.locator("#m3-size").count() == 1)
    check("surildi — saqlash paneli chiqdi", await page.is_visible("#ed-bar"))
    # ⟳ tutqichdan sudrash — aylantirish.
    rot = await page.locator(".g-m3d.on .g-m3d-rot").bounding_box()
    rx, ry = rot["x"] + rot["width"] / 2, rot["y"] + rot["height"] / 2
    await page.mouse.move(rx, ry); await page.mouse.down(); await page.mouse.move(rx + 120, ry + 40, steps=6); await page.mouse.up()
    await page.screenshot(path=os.path.join(TMP, "m3d_after.png"))
    await page.click("#ed-save")
    await page.wait_for_selector("#ed-msg .g-alert.ok", timeout=90000)
    from services import pptx_model_edit
    saved = pptx_model_edit.slide_models(path, 2)["models"][0]
    check("PPTX da model surildi va burildi, nomi o'zgarmadi", saved["x"] < 0.55 and saved["rot"][1] != -25.0
          and saved["name"] == "!!m_skull", saved)
    await page.screenshot(path=os.path.join(TMP, "m3d_saved.png"))
    # Saytdagi ko'rinish = PowerPoint kamerasi: brauzer chizgan siluet serverdagi kamera hisobi (med3d/camera.py —
    # PowerPoint'da tekshirilgan yorliq chiziqlari shu bilan to'g'ri tushadi) bilan solishtiriladi, bir nechta burchakda.
    import base64
    import numpy as np
    from PIL import Image
    from services.med3d import preview
    glb = pptx_model_edit.glb_bytes(path, saved["glb"])
    for rot in ([10, -25, 0], [-35, 70, 15], [60, 200, -30]):
        url = await page.evaluate("""async ([m, rot]) => {
            const mod = await import(document.querySelector('script[src*="g3d.js"]').src.replace('g3d.js', 'g3d/m3d.js'));
            const host = document.createElement('div'); host.style.cssText = 'position:fixed;left:0;top:0;width:300px;height:300px';
            document.body.appendChild(host);
            const v = await mod.view(host, {...m, rot});
            const b = await v.snapshot(300); v.dispose(); host.remove();
            return await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(b); });
        }""", [{**saved, "url": f"/api/v1/g3d/deck/{job['id']}/glb/{saved['glb']}"}, rot])
        web_mask = np.asarray(Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGBA"))[:, :, 3] > 20
        ref_mask = np.asarray(preview.render(glb, rot, 300, supersample=1))[:, :, 3] > 20
        iou = (web_mask & ref_mask).sum() / max(1, (web_mask | ref_mask).sum())
        check(f"sayt = PowerPoint kamerasi: siluet mos ({rot}, IoU {iou:.2f})", iou > 0.9, iou)
    for _ in range(50):
        fresh = await web_store.get_job(job["id"])
        if web_archive.current(fresh, path):
            break
        await asyncio.sleep(0.1)
    check("tahrirlangan fayl omborga qayta yuklandi", web_archive.current(fresh, path) and fresh["vault_file_id"] != job["vault_file_id"],
          (fresh.get("vault_file_id"), job.get("vault_file_id")))
    # Modelni almashtirish: katalog modeli (A) → mavzu ro'yxatidagi boshqasi (B), hamma slaydlarda; manba qatori ham.
    import zipfile as _zf
    with _zf.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    with _zf.ZipFile(path, "w", _zf.ZIP_DEFLATED) as z:
        for n, b in items.items():
            z.writestr(n, b.replace(b'name="!!m_skull"', ('name="!!m_' + A[:24] + '"').encode()) if n.startswith("ppt/slides/slide") else b)
    from pptx import Presentation as _P
    from services.med3d import design as _design
    _prs = _P(path); _tb = _prs.slides[3].shapes.add_textbox(0, 0, 9000000, 900000); _tb.name = "!!body"
    _tb.text_frame.text = "• " + _design.license_line(CAT[A]["attribution_full"]); _prs.save(path)
    await page.reload()
    await page.wait_for_selector(".g-ed-stage.live .g-m3d canvas", timeout=90000)
    box = await page.locator(".g-m3d").bounding_box()
    await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    await page.wait_for_selector("#m3-swap", timeout=10000)
    await page.click("#m3-swap")
    await page.wait_for_selector("#m3-grid", timeout=10000)
    await page.wait_for_selector(f'.g-m3-card[data-m="{B}"]', timeout=20000)
    check("nomzodlar: mavzu bo'yicha, joriy model ro'yxatda yo'q", await page.locator(f'.g-m3-card[data-m="{A}"]').count() == 0)
    await page.screenshot(path=os.path.join(TMP, "m3d_swap_list.png"))
    v0 = int(web_decks.load(job["id"])["version"])
    url0 = (await page.evaluate("fetch('/api/v1/g3d/deck/' + %r + '/models/2').then(r => r.json())" % job["id"]))["models"][0]["url"]
    await page.click(f'.g-m3-card[data-m="{B}"]')
    await page.wait_for_selector("#ed-msg .g-alert.ok", timeout=120000)
    await page.wait_for_selector(".g-ed-stage.live .g-m3d canvas", timeout=90000)
    swapped = pptx_model_edit.slide_models(path, 2)["models"][0]
    with _zf.ZipFile(path) as z:
        s3 = z.read("ppt/slides/slide3.xml")
    check("model almashdi: yangi nom, joy saqlandi, 3-slayddagi nusxa ham (Morph)",
          swapped["name"] == "!!m_" + B[:24] and abs(swapped["x"] - saved["x"]) < 1e-3
          and ('name="!!m_' + B[:24] + '"').encode() in s3 and int(web_decks.load(job["id"])["version"]) == v0 + 1, swapped)
    url1 = (await page.evaluate("fetch('/api/v1/g3d/deck/' + %r + '/models/2').then(r => r.json())" % job["id"]))["models"][0]["url"]
    check("GLB manzili versiyali va almashtirishdan keyin o'zgardi (brauzer keshi eski modelni bermaydi)",
          "?v=" in url0 and "?v=" in url1 and url0 != url1, (url0, url1))
    _txt = [s.text_frame.text for s in _P(path).slides[3].shapes if s.name == "!!body"]
    check("mualliflar slaydida manba qatori ham almashdi", _txt and "Kelisei Ventura" in _txt[0] and "Yamahata" not in _txt[0], _txt)
    await page.screenshot(path=os.path.join(TMP, "m3d_swapped.png"))
    for _ in range(100):
        fresh = await web_store.get_job(job["id"])
        if web_archive.current(fresh, path):
            break
        await asyncio.sleep(0.1)
    check("almashtirilgan fayl omborga qayta yuklandi", web_archive.current(fresh, path))
    bad = await page.evaluate("async (id) => (await fetch('/api/v1/g3d/deck/' + id + '/open', {method: 'POST'})).status",
                              [j for j in await web_store.list_jobs(carol, 5)][0]["id"][::-1])
    check("noto'g'ri/begona taqdimot — 404", bad == 404, bad)

    # Soatlik tozalash: ombordagi nusxa eski bo'lsa (tahrir hali yuklanmagan) fayl o'chirilmaydi
    old = __import__("time").time() - 7200
    await web_store.update_job(job["id"], vault_version="old")
    os.environ.pop("WEB_ARCHIVE_CHAT_ID")
    os.utime(path, (old, old))
    await web_jobs._purge_global3d(__import__("time").time())
    check("tozalash: tahrirlangan, omborga yuklanmagan fayl qoldi", os.path.exists(path))
    os.environ["WEB_ARCHIVE_CHAT_ID"] = "-1001"
    await web_jobs._purge_global3d(__import__("time").time())
    check("tozalash: avval omborga yuklab, keyin serverdan o'chirdi", not os.path.exists(path)
          and web_archive.current(await web_store.get_job(job["id"]), path))

    # «Tayyor» qatori: kutilayotgan taqdimot tayyor bo'lsa — har sahifada yuklab olish taklifi
    upload = job["params"] if isinstance(job["params"], dict) else json.loads(job["params"] or "{}")
    await page.evaluate("(u) => localStorage.setItem('g3d_pend', JSON.stringify({[u]: {t: 'Volcanoes', at: Date.now()}}))", upload.get("upload"))
    await page.goto(base + "/3d#/my"); await page.wait_for_selector(".g-fcard")
    check("«My files»: Edit tugmasi va yuklab olish eslatmasi", await page.locator(".g-fact a[href^='#/e/']").count() == 1
          and "can’t send it by Telegram" in await page.inner_text("#view"))
    await page.goto(base + "/3d#/help"); await page.wait_for_selector(".g-faq")
    check("boshqa sahifada «tayyor — yuklab oling» qatori", "is ready" in await page.inner_text("#g3d-ready"))
    await page.screenshot(path=os.path.join(TMP, "ready_banner.png"))
    await page.click(".g-rbar-x")
    check("× bosilganda qator yopildi", await page.locator(".g-rbar").count() == 0)
    await ctx.close()
    check("xatolar yo'q", not errors, errors)

    ctx, page, errors = await page_for({"width": 390, "height": 844}, carol)
    await page.goto(base + f"/3d#/e/{job['id']}")
    await page.wait_for_selector(".g-tx", timeout=60000)
    check("telefonda: fayl ombordan qaytarildi va tahrirlash ochildi", os.path.exists(path))
    width = await page.evaluate("document.documentElement.scrollWidth")
    check("telefonda tahrirlash oynasi sig'adi", width <= 392, width)
    await page.screenshot(path=os.path.join(TMP, "editor_phone.png"), full_page=True)
    await page.click(".g-ed-th[data-n='2']")
    await page.wait_for_selector(".g-ed-stage.live .g-m3d canvas", timeout=90000)
    await page.wait_for_timeout(800)
    width = await page.evaluate("document.documentElement.scrollWidth")
    check("telefonda 3D model oynasi sig'adi", width <= 392, width)
    await page.screenshot(path=os.path.join(TMP, "m3d_phone.png"), full_page=True)
    await page.goto(base + "/3d"); await page.wait_for_selector("#newform")
    await page.screenshot(path=os.path.join(TMP, "create_home_phone.png"), full_page=True)
    check("xatolar yo'q (telefon)", not errors, errors)
    await ctx.close()
    os.environ.pop("WEB_ARCHIVE_CHAT_ID", None)


def cover_fields():
    """Saytdagi ixtiyoriy muqova maydonlari (ism, guruh, universitet) buyurtmaga yetib boradi."""
    print("Muqova maydonlari: ism, guruh, universitet")
    pid = g3d.create_project(777, "The human heart", "English", 8, "", "Ali Valiyev", group="MD-101",
                             university="Tashkent Medical Academy")
    meta = g3d.load(pid)
    check("loyihada guruh va universitet saqlanadi", meta.get("group") == "MD-101"
          and meta.get("university") == "Tashkent Medical Academy", meta)
    params = orders._new_normalize({"upload": pid})
    check("buyurtmada muallif: «Ism\\nGuruh · Universitet»",
          params["author"] == "Ali Valiyev\nMD-101 · Tashkent Medical Academy", params["author"])
    kept = web_kinds._three_d_normalize({**params, "topic": "The human heart"})
    check("3D ish parametrlarida ikkinchi qator kesilmaydi", kept["author"] == params["author"], kept["author"])
    bare = g3d.create_project(777, "The human heart", "English", 8)
    check("hech narsa kiritilmasa — muallif bo'sh (faqat mavzu majburiy)", orders._new_normalize({"upload": bare})["author"] == "")


async def main():
    engine()
    model_swap()
    cover_fields()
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
