"""Taqdimot rasmlari: arzon va sifatli modellar, kichik o'lchamlar, haqiqiy narx hisobi, prompt qoidalari,
admin paneldan sozlanadigan rasm soni (oddiy, zamonaviy va infografik taqdimot; 3D bunga kirmaydi).

    BOT_TOKEN=1:x python test_rasm_arzon.py
"""
import asyncio
import os
import re
import sys
import tempfile

os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ["TOGETHER_API_KEY"] = os.environ.get("TOGETHER_API_KEY") or "test-dummy"

import config
from services import together_service as ts
from services import image_prompt_rules as rules

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


JUG, QWEN, GEM = "RunDiffusion/Juggernaut-pro-flux", "Qwen/Qwen-Image", "google/flash-image-3.1"
F2DEV, F2PRO = "black-forest-labs/FLUX.2-dev", "black-forest-labs/FLUX.2-pro"

print("1) Model tanlash (routing)")
check("odam va anatomiya sukuti — Qwen", config.IMAGE_ROUTE_DEFAULTS == {"human_action": QWEN, "medical_anatomy": QWEN})
check("toifa zaxirasi — faqat FLUX.2 Dev", config.IMAGE_ROUTE_FALLBACKS == [F2DEV])
check("taqdimot zaxirasi — FLUX.2 Dev, keyin Qwen (FLUX.2 Pro yo'q)",
      config.PRESENTATION_IMAGE_FALLBACKS == [F2DEV, QWEN])
check("3D zaxirasi o'zgarmagan", config.IMAGE_MODEL_FALLBACKS[0] == F2PRO)
check("Juggernaut Lightning katalogda yo'q",
      not any("lightning" in info["id"].lower() for info in config.IMAGE_MODELS.values()))
check("Gemini avtomatik zanjirlarda yo'q", GEM not in config.IMAGE_ROUTE_DEFAULTS.values()
      and GEM not in config.IMAGE_ROUTE_FALLBACKS and GEM not in config.PRESENTATION_IMAGE_FALLBACKS)
check("Gemini katalogda qoladi (admin qo'lda tanlay oladi)", any(i["id"] == GEM for i in config.IMAGE_MODELS.values()))

print("2) O'lchamlar")
check("Qwen 16:9 — 1024×576", ts._model_params(QWEN, "16:9", "")["width"] == 1024
      and ts._model_params(QWEN, "16:9", "")["height"] == 576)
check("Qwen 4:3 — 960×720", (ts._model_params(QWEN, "4:3", "")["width"], ts._model_params(QWEN, "4:3", "")["height"])
      == (960, 720))
check("Qwen'da katta o'lcham qolmadi", all(w * h <= 1024 * 768 for w, h in
                                         config.IMAGE_MODELS["qwen_image"]["sizes"].values()))
check("negative_prompt faqat qabul qiladigan modelga (Qwen)", "negative_prompt" in ts._model_params(QWEN, "16:9", "n")
      and "negative_prompt" not in ts._model_params(JUG, "16:9", "n")
      and "negative_prompt" not in ts._model_params(F2DEV, "16:9", "n"))

print("3) Narx hisobi")
check("Qwen narxi pikselga qarab (16:9 ≈ $0.011, 4:3 ≈ $0.013)",
      0.009 < ts.image_price(QWEN, "16:9") < 0.012 and 0.011 < ts.image_price(QWEN, "4:3") < 0.014,
      (ts.image_price(QWEN, "16:9"), ts.image_price(QWEN, "4:3")))
check("Qwen eski katta o'lchami (1664×928) ~ $0.029 ga yaqin hisoblanadi",
      abs(1664 * 928 / 1e6 * config.IMAGE_MODELS["qwen_image"]["usd_per_mp"] - 0.029) < 0.002)
check("Gemini 1K — $0.09", ts.image_price(GEM) == 0.09)
check("Juggernaut — $0.005, FLUX.2 Dev — $0.013", ts.image_price(JUG) == 0.005 and ts.image_price(F2DEV) == 0.013)

from database import database as dbmod
from services import ai_usage

tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp.close()
old_file = dbmod.DATABASE_FILE
dbmod.DATABASE_FILE = tmp.name
try:
    for _ in range(3):
        ts._count_image(JUG, "presentation", "16:9")
    for _ in range(2):
        ts._count_image(QWEN, "premium", "4:3")
    today = asyncio.run(ai_usage.day_counts())
    costs = ai_usage.image_costs(today)
    check("kunlik $ = rasm soni × haqiqiy narx (o'lchamga qarab)",
          abs(costs[JUG] - 0.015) < 1e-6 and abs(costs[QWEN] - 2 * ts.image_price(QWEN, "4:3")) < 1e-5, costs)
    text = ai_usage.report_text(today, [])
    check("AI nazoratida rasm xarajati qatori", "Rasmlar xarajati" in text and "$0.04" in text, text)
    check("narx yozilmagan kun — soni × katalog narxi",
          abs(ai_usage.image_costs({"image": {GEM: 10}})[GEM] - 0.9) < 1e-9)
finally:
    dbmod.DATABASE_FILE = old_file
    os.unlink(tmp.name)

print("4) Prompt qoidalari")
check("yozuvchi qoidalari: 1-2 odam, olomon yo'q, davr va hudud, yozuvli buyum yo'q, 25-45 so'z, bitta uslub",
      all(w in rules.WRITER_RULES for w in ("One main subject", "crowds", "Timurid", "price tags", "25-45", "never mix")),
      rules.WRITER_RULES)
check("bitta taqdimot — bitta uslub", rules.deck_style("Yurakning tuzilishi") == rules.ILLUSTRATION
      and rules.deck_style("Odam mushaklari") == rules.ILLUSTRATION
      and rules.deck_style("Inflyatsiya") == rules.PHOTO and rules.deck_style("Amir Temur") == rules.PHOTO)

NEG = re.compile(r"\b(no|without|avoid|free of)\b", re.IGNORECASE)
p, n = rules.finish(rules.clean("A supermarket shelf with price tags and receipts, no text, no letters, "
                                "a worried woman holding a basket", rules.PHOTO, "Inflyatsiya"), rules.PHOTO)
check("inkorlar pozitiv promptda yo'q", not NEG.search(p), p)
check("yozuvli buyumlar (narx yorlig'i, chek) olib tashlandi", "price tag" not in p and "receipt" not in p, p)
check("taqiqlar negative_prompt da", "text" in n and "letters" in n and "watermark" in n, n)
check("foto uslubi bitta marta", p.lower().count("photograph") == 1, p)

p = rules.clean("medieval warriors gathered near a fortress", rules.PHOTO, "Amir Temur")
check("O'rta Osiyo mavzusida «medieval» o'rniga davr va hudud", "14th-century Central Asian Timurid" in p
      and "medieval" not in p.lower(), p)
p = rules.clean("medieval castle on a hill", rules.PHOTO, "Fransiya qirollari")
check("boshqa mavzuda «medieval» tegilmaydi", "medieval" in p.lower(), p)

p, n = rules.finish(rules.clean("Human heart in Netter atlas style, realistic photograph, without labels",
                                rules.ILLUSTRATION, "Yurakning tuzilishi"), rules.ILLUSTRATION, "medical_anatomy")
check("anatomiya: yozuvsiz o'quv rasmi, oq fon, Netter yo'q, foto so'zi yo'q",
      "unlabeled educational anatomical illustration" in p and "white background" in p
      and "netter" not in p.lower() and "photograph" not in p.lower() and not NEG.search(p), p)
check("anatomiya negativi", "labels" in n, n)

p, n = rules.finish(rules.clean("a nurse helping a patient walk, x-ray view of bones", rules.PHOTO, "Tibbiyot"),
                    rules.PHOTO, "human_action")
check("odamli sahna: rentgen effekti olib tashlanadi, tana qoidalari pozitiv", "x-ray" not in p.lower()
      and "separate arms and legs" in p, p)
check("odamli sahna negativi: ortiqcha qo'l-oyoq", "extra limbs" in n or "fused" in n, n)
long = " ".join(["word"] * 120)
check("prompt uzunligi cheklanadi", len(rules.clean(long, rules.PHOTO).split()) <= 60)

print("5) _render: taqdimot prompti yozuv taqiqisiz, negative faqat Qwen'ga")
sent = []


async def run(prompt, topic, target="presentation", fail=()):
    sent.clear()
    service = ts.TogetherImageService()

    async def call_model(p, model, aspect="", negative=""):
        sent.append((model, p, negative))
        return None if model in fail else {"ok": model}

    async def save(response, stem):
        return "/tmp/rasm.png"

    service._call_model, service._save_response = call_model, save
    return await service._render(prompt, target, "t", topic=topic, aspect="16:9")


async def yes():
    return True


async def chosen(target):
    return config.IMAGE_ROUTE_DEFAULTS.get(target, JUG)


async def together_provider():
    return "together"


real = (ts.routing_on, ts.chosen_image_model, ts.image_provider)
ts.routing_on, ts.chosen_image_model = yes, chosen
ts.image_provider = together_provider
ts._unavailable.clear()
try:
    asyncio.run(run("Samarkand Registan square at sunset, no text", "Samarqand me'morchiligi"))
    check("oddiy mavzu — Juggernaut, promptda inkor yo'q", sent[0][0] == JUG and not NEG.search(sent[0][1]), sent)
    asyncio.run(run("A doctor talks with a patient in a hospital room", "Tibbiyot", target="premium"))
    check("odamli sahna — Qwen + negative", sent[0][0] == QWEN and sent[0][2], sent)
    asyncio.run(run("Human heart cross-section showing four chambers", "Yurakning tuzilishi"))
    check("anatomiya — Qwen, illustration uslubi", sent[0][0] == QWEN and "illustration" in sent[0][1], sent)
    asyncio.run(run("A doctor talks with a patient", "Tibbiyot", fail={QWEN}))
    check("Qwen ishlamasa — FLUX.2 Dev (Gemini/Pro emas)", [s[0] for s in sent] == [QWEN, F2DEV], sent)
    asyncio.run(run("a quiet library", "", target="docs"))
    check("hujjatlar eski yo'lida (yozuv taqiqi suffiksi)", "text" in sent[0][1].lower(), sent)
finally:
    ts.routing_on, ts.chosen_image_model = real[0], real[1]
    ts.image_provider = real[2]
    ts._unavailable.clear()

print("6) Har 10 slaydga rasm soni (admin)")
from services import image_quota, slide_layouts
from services.premium_presentation import deck_logic

image_quota._cache.clear()
check("sukut: oddiy — yarmi (ilgarigidek)", [slide_layouts.image_budget(n) for n in (4, 10, 20)] == [2, 5, 10])
check("sukut: zamonaviy — 10 ga 4", deck_logic.photo_quota(12) == 4 and deck_logic.photo_quota(12, "kam") == 4)
image_quota.set_local("classic", 3)
image_quota.set_local("premium", 2)
check("admin qiymati: oddiy 10 ga 3", slide_layouts.image_budget(10) == 3 and slide_layouts.image_budget(20) == 6)
check("admin qiymati: zamonaviy 10 ga 2", deck_logic.photo_quota(12) == 2 and deck_logic.photos_per_10() == 2)
image_quota.set_local("classic", 0)
check("0 — AI rasmsiz", slide_layouts.image_budget(10) == 0)
image_quota._cache.clear()
check("noto'g'ri qiymat — sukut", image_quota.parse("abc") is None and image_quota.parse("11") is None
      and image_quota.parse("7") == 7)


class Msg:
    def __init__(self):
        self.edits = []

    async def edit_text(self, text, reply_markup=None, **kw):
        self.edits.append((text, reply_markup))


class User:
    def __init__(self, uid):
        self.id = uid


class Callback:
    def __init__(self, data, user=None):
        self.data, self.message, self.answers = data, Msg(), []
        self.from_user = User(user if user is not None else config.ADMIN_IDS[0] if config.ADMIN_IDS else 1)

    async def answer(self, text="", **kw):
        self.answers.append(text)


async def admin_flow():
    from bot.handlers import admin
    from bot.keyboards import get_ai_target_keyboard
    from database.database import Database

    tmpdb = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmpdb.close()
    old = dbmod.DATABASE_FILE
    dbmod.DATABASE_FILE = tmpdb.name
    old_admin = admin.is_admin
    admin.is_admin = lambda uid: uid == 7
    try:
        await dbmod.init_db()
        buttons = [b.callback_data for row in get_ai_target_keyboard(True).inline_keyboard for b in row]
        check("AI sozlamalarida «har 10 slaydga rasm» tugmasi", "img_quota" in buttons, buttons)
        cb = Callback("img_quota", user=7)
        await admin.image_quota_menu(cb, None)
        check("menyu: sukut 5 va 4", cb.message.edits and "<b>5</b>" in cb.message.edits[-1][0]
              and "<b>4</b>" in cb.message.edits[-1][0], cb.message.edits)
        cb = Callback("img_quota_dec_classic", user=7)
        await admin.image_quota_change(cb, None)
        cb = Callback("img_quota_inc_premium", user=7)
        await admin.image_quota_change(cb, None)
        image_quota._cache.clear()
        await image_quota.refresh()
        check("−/+ bazaga yoziladi", image_quota.per10("classic") == 4 and image_quota.per10("premium") == 5,
              (image_quota.per10("classic"), image_quota.per10("premium")))
        cb = Callback("img_quota_inc_classic", user=1)
        await admin.image_quota_change(cb, None)
        check("admin bo'lmagan o'zgartira olmaydi", image_quota.per10("classic") == 4 and not cb.message.edits)
        cb = Callback("img_quota_reset", user=7)
        await admin.image_quota_change(cb, None)
        image_quota._cache.clear()
        await image_quota.refresh()
        check("sukutga qaytarish", image_quota.per10("classic") == 5 and image_quota.per10("premium") == 4
              and image_quota.override("classic") is None)
    finally:
        admin.is_admin = old_admin
        dbmod.DATABASE_FILE = old
        os.unlink(tmpdb.name)
        image_quota._cache.clear()


asyncio.run(admin_flow())

print("\nNATIJA:", "HAMMASI O'TDI" if not FAILS else f"{len(FAILS)} ta XATO")
sys.exit(1 if FAILS else 0)
