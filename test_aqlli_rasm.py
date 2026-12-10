"""Aqlli rasm tanlash: admin panel (toifa modellari, yoqish/o'chirish), bot yangilangach sukut modellari.

    python test_aqlli_rasm.py
"""
import asyncio, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("TOGETHER_API_KEY", "test")
for name in ("IMAGE_ROUTING", "TOGETHER_IMAGE_MODEL", "PREMIUM_TOGETHER_IMAGE_MODEL"):
    os.environ.pop(name, None)

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

import database.database as dbmod
TMP = tempfile.mkdtemp()
dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
from database.database import Database, init_db
import config
from services import together_service as ts
from bot.handlers import admin
from bot.keyboards import IMAGE_TARGET_TITLES, get_ai_target_keyboard

ADMIN = next(iter(config.ADMIN_IDS))
QWEN, GEM, JUG = "Qwen/Qwen-Image", "google/flash-image-3.1", "RunDiffusion/Juggernaut-pro-flux"


class Msg:
    def __init__(self):
        self.edits, self.answers, self.deleted = [], [], False

    async def edit_text(self, text, reply_markup=None, **kw):
        self.edits.append((text, reply_markup))

    async def answer(self, text, **kw):
        self.answers.append(text)

    async def delete(self):
        self.deleted = True


class Callback:
    def __init__(self, data, user=ADMIN):
        self.data, self.message, self.toasts = data, Msg(), []
        self.from_user = type("U", (), {"id": user})()

    async def answer(self, text="", **kw):
        self.toasts.append(text)


def buttons(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


async def main():
    await init_db()
    db = Database()
    ts.forget_image_model_choice()

    print("1) Bot yangilangach — sukut modellari")
    check("oddiy rasmlar: Juggernaut", await ts.chosen_image_model("presentation") == JUG
          and await ts.chosen_image_model("premium") == JUG and await ts.chosen_image_model("docs") == JUG)
    check("odam/bemor sahnalari: Qwen Image", await ts.chosen_image_model("human_action") == QWEN)
    check("anatomiya: Qwen Image (Gemini faqat qo'lda)", await ts.chosen_image_model("medical_anatomy") == QWEN)
    check("aqlli tanlash yoqilgan", await ts.routing_on())
    chain = await ts.routed_chain("presentation", "medical_anatomy")
    F2DEV = "black-forest-labs/FLUX.2-dev"
    check("anatomiya zanjiri: Qwen → FLUX.2 Dev (Gemini va Juggernaut yo'q)", chain == [QWEN, F2DEV], chain)
    check("odam sahnasi zanjiri: Qwen → FLUX.2 Dev", (await ts.routed_chain("premium", "human_action")) == [QWEN, F2DEV])
    check("oddiy taqdimot zanjiri: Juggernaut → FLUX.2 Dev → Qwen (FLUX.2 Pro yo'q)",
          (await ts.routed_chain("presentation", "general")) == [JUG, F2DEV, QWEN])
    check("oddiy zanjir: Juggernaut boshida", (await ts.routed_chain("docs", "general"))[0] == JUG)

    print("2) Admin panel")
    keyboard = get_ai_target_keyboard(True)
    check("toifa modellari tugmalari", "img_model_target_human_action" in buttons(keyboard)
          and "img_model_target_medical_anatomy" in buttons(keyboard), buttons(keyboard))
    check("yoqish/o'chirish tugmasi", "img_routing_toggle" in buttons(keyboard))
    text = await admin._ai_settings_text(db)
    check("matnda toifa modellari va holat", "Qwen Image" in text
          and "Aqlli tanlash" in text and "yoqilgan" in text, text)

    cb = Callback("img_routing_toggle")
    await admin.image_routing_toggle(cb, db)
    check("o'chirildi (bazada)", not await ts.routing_on() and await Database.get_bot_setting("image_routing") == "0")
    check("panel yangilandi", cb.message.edits and "o'chiq" in cb.message.edits[-1][0], cb.message.edits)
    cb = Callback("img_routing_toggle")
    await admin.image_routing_toggle(cb, db)
    check("qayta yoqildi", await ts.routing_on())
    cb = Callback("img_routing_toggle", user=1)
    await admin.image_routing_toggle(cb, db)
    check("admin bo'lmagan o'zgartira olmaydi", await ts.routing_on() and not cb.message.edits)

    cb = Callback("img_model_target_medical_anatomy")
    await admin.image_model_target(cb, db)
    check("anatomiya modeli ro'yxati ochiladi (Gemini qo'lda tanlanadi), zaxira — haqiqiy zanjir",
          cb.message.edits and "Qwen Image" in cb.message.edits[-1][0]
          and "Qwen Image → FLUX.2 Dev" in cb.message.edits[-1][0] and "FLUX.2 Pro" not in cb.message.edits[-1][0]
          and "select_img_model_medical_anatomy_nano_banana2" in buttons(cb.message.edits[-1][1]), cb.message.edits[-1][0])

    real_list = ts.list_account_image_models
    ts.list_account_image_models = lambda: {m["id"].lower() for m in config.IMAGE_MODELS.values()}
    cb = Callback("select_img_model_medical_anatomy_imagen4")
    await admin.select_image_model(cb, db)
    check("admin anatomiya modelini almashtirdi", await ts.chosen_image_model("medical_anatomy") == "google/imagen-4.0-preview",
          cb.message.answers)
    cb = Callback("select_img_model_medical_anatomy_nano_banana2")
    await admin.select_image_model(cb, db)
    check("qaytarildi", await ts.chosen_image_model("medical_anatomy") == GEM)
    cb = Callback("select_img_model_human_action_hidream_full")
    await admin.select_image_model(cb, db)
    check("odam sahnasi modelini ham almashtirsa bo'ladi", await ts.chosen_image_model("human_action") == "HiDream-ai/HiDream-I1-Full")
    check("oddiy xizmat modeli o'zgarmadi", await ts.chosen_image_model("presentation") == JUG)
    ts.list_account_image_models = real_list
    check("toifa nomlari panelda", IMAGE_TARGET_TITLES["human_action"] and IMAGE_TARGET_TITLES["medical_anatomy"])


asyncio.run(main())
print("\nNATIJA:", "HAMMASI O'TDI" if not FAILS else f"{len(FAILS)} ta XATO")
sys.exit(1 if FAILS else 0)
