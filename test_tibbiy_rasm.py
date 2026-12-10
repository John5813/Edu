"""Tibbiy rasm: admin tanlagan arzon modeldan BIR POG'ONA yuqori o'rta model; FLUX.2 Pro va undan qimmatiga o'tilmaydi.

    python test_tibbiy_rasm.py
"""
import asyncio, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
os.environ.setdefault("TOGETHER_API_KEY", "test")
os.environ.pop("MEDICAL_IMAGE_MODEL", None)

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

import config
from services import together_service as ts

JUG, QWEN = "RunDiffusion/Juggernaut-pro-flux", "Qwen/Qwen-Image"
F2DEV, F2PRO, F11PRO, SCHNELL = ("black-forest-labs/FLUX.2-dev", "black-forest-labs/FLUX.2-pro",
                                 "black-forest-labs/FLUX.1.1-pro", "black-forest-labs/FLUX.1-schnell")
EXPENSIVE = {m for m in (info["id"] for info in config.IMAGE_MODELS.values())
             if (ts.image_price(m) or 0) >= ts.image_price(F2PRO)}

print("1) Zanjir")
check("narx yozuvdan o'qiladi", ts.image_price(F2PRO) == 0.03 and ts.image_price(JUG) == 0.005 and ts.image_price("x") is None)
chain = ts.medical_chain([JUG, *config.IMAGE_MODEL_FALLBACKS])
check("Juggernaut → bir pog'ona yuqori FLUX.2 Dev, keyin admin modeli", chain[:2] == [F2DEV, JUG], chain)
check("tibbiy zanjirda FLUX.2 Pro va undan qimmati yo'q", not EXPENSIVE & set(chain), chain)
check("o'rta model FLUX.2 Pro'dan arzon", ts.image_price(chain[0]) < ts.image_price(F2PRO))
check("Qwen ham → FLUX.2 Dev", ts.medical_chain([QWEN, F2PRO, SCHNELL])[0] == F2DEV)
check("admin modeli ishlamay oxiriga surilgan bo'lsa ham (zanjir boshi FLUX.2 Pro)",
      ts.medical_chain([F2PRO, F11PRO, SCHNELL, JUG], JUG)[:2] == [F2DEV, JUG])
check("admin kuchli modelni o'zi tanlagan — o'zgarmaydi", ts.medical_chain([F2PRO, F11PRO, SCHNELL]) == [F2PRO, F11PRO, SCHNELL])
check("admin o'rta modelni tanlagan — o'zgarmaydi", ts.medical_chain([F2DEV, F2PRO]) == [F2DEV, F2PRO])
os.environ["MEDICAL_IMAGE_MODEL"] = "google/imagen-4.0-fast"
config.MEDICAL_IMAGE_MODEL = os.environ["MEDICAL_IMAGE_MODEL"]
check("MEDICAL_IMAGE_MODEL — aniq model", ts.medical_chain([JUG, F2PRO])[0] == "google/imagen-4.0-fast")
config.MEDICAL_IMAGE_MODEL = ""
os.environ.pop("MEDICAL_IMAGE_MODEL")

print("2) Rasm chizish (_render)")
calls, sent = [], []

async def fake_chain(target):
    return [JUG, *config.IMAGE_MODEL_FALLBACKS]

async def fake_chosen(target):
    return JUG

async def run(prompt, topic, fail=(), target="presentation", category=""):
    calls.clear(); sent.clear()
    service = ts.TogetherImageService()

    async def call_model(p, model, aspect="", negative=""):
        calls.append(model)
        sent.append((model, p, negative))
        return None if model in fail else {"ok": model}

    async def save(response, stem):
        return "/tmp/rasm.png"

    service._call_model, service._save_response = call_model, save
    return await service._render(prompt, target, "t", topic=topic, aspect="16:9", category=category)

ts.image_model_chain, ts.chosen_image_model = fake_chain, fake_chosen

async def routing_off():
    return False

real_routing = ts.routing_on
ts.routing_on = routing_off
print("   (aqlli tanlash o'chiq — eski zinapoya)")
asyncio.run(run("A doctor talks with a patient in a hospital room", "Tibbiyot"))
check("tibbiy rasm — avval FLUX.2 Dev", calls == [F2DEV], calls)
asyncio.run(run("A doctor examines a patient", "Kardiologiya", fail={F2DEV, JUG, SCHNELL}))
check("hamma o'rta va arzon model ishlamasa ham FLUX.2 Pro'ga o'tilmaydi", not EXPENSIVE & set(calls)
      and calls[:2] == [F2DEV, JUG], calls)
asyncio.run(run("Mountain landscape at sunrise", "Geografiya"))
check("tibbiy bo'lmagan mavzu — admin modeli (o'zgarmagan)", calls == [JUG], calls)

print("2b) Aqlli tanlash (toifa → model)")
GEM = "google/flash-image-3.1"

async def routing_yes():
    return True

async def chosen_routed(target):
    return {"human_action": QWEN, "medical_anatomy": GEM}.get(target, JUG)

ts.routing_on, ts.chosen_image_model = routing_yes, chosen_routed
cat = ts.image_category
check("toifalar", cat("Mountain landscape at sunrise") == "general"
      and cat("A doctor talks with a patient in a hospital room") == "human_action"
      and cat("newborn baby lying in a hospital bassinet") == "human_action"
      and cat("a man placing his right hand on his lower back to indicate pain") == "human_action"
      and cat("athlete doing squats in a gym") == "human_action"
      and cat("Human heart, anterior view with coronary arteries") == "medical_anatomy"
      and cat("the human brain hemispheres") == "medical_anatomy"
      and cat("cross-section of a neuron") == "medical_anatomy", "")
check("adashtirmaydi: quyosh panellari, shahar «yuragi»", cat("solar cells on a rooftop") == "general"
      and cat("heart of the old city at dusk") == "general")
check("AI bergan toifa ustun", cat("Mountain landscape", hint="medical_anatomy") == "medical_anatomy"
      and cat("x", hint="nonsense") == "general")
check("AI JSON javobi o'qiladi", ts.parse_image_answer(
    '```json\n{"image_category": "human_action", "image_prompt": "a nurse"}\n```') == ("a nurse", "human_action"))
check("JSON bo'lmasa — matn prompt", ts.parse_image_answer('"Mountain lake"') == ("Mountain lake", "general"))

asyncio.run(run("Mountain landscape at sunrise", "Geografiya"))
check("oddiy mavzu — xizmat modeli (Juggernaut)", calls == [JUG], calls)
asyncio.run(run("A newborn baby lying in a hospital bed, no X-ray effect", "Pediatriya"))
check("chaqaloq/bemor — Qwen", calls == [QWEN], calls)
check("Qwen'ga negative_prompt (rentgen, ortiqcha qo'l), promptda «X-ray» yo'q",
      "x-ray" in sent[0][2] and "fused legs" in sent[0][2] and "x-ray" not in sent[0][1].lower(), sent)
asyncio.run(run("Human heart, anterior view with aorta, realistic natural photograph, natural light", "Kardiologiya"))
check("anatomiya — Gemini", calls == [GEM], calls)
check("anatomiya prompti: yozuvsiz o'quv rasmi (Netter yo'q), inkor so'zlari faqat negative_prompt da, foto so'zi yo'q",
      "Netter" not in sent[0][1] and "unlabeled educational anatomical illustration" in sent[0][1]
      and " no " not in f" {sent[0][1].lower()} " and "natural photograph" not in sent[0][1]
      and "labels" in sent[0][2], sent[0])
asyncio.run(run("Human heart, anterior view", "Kardiologiya", fail={GEM}))
check("Gemini ishlamasa — arzon zaxira (avval Qwen), FLUX.2 Pro kabi qimmatlari yo'q",
      calls == [GEM, QWEN] and not (EXPENSIVE - {GEM}) & set(calls), calls)
alerts = []
import services.admin_alerts as _alerts
_real_alert = _alerts.alert
_alerts.alert = lambda key, text, cooldown=0: alerts.append((key, text))

async def run_402(prompt, topic):
    calls.clear(); sent.clear()
    service = ts.TogetherImageService()

    async def call_model(p, model, aspect="", negative=""):
        calls.append(model)
        if model == QWEN:
            raise ts._NoCredits(model, Exception("Error code: 402 - Credit limit exceeded, please add credits"))
        return {"ok": model}

    async def save(response, stem):
        return "/tmp/rasm.png"

    service._call_model, service._save_response = call_model, save
    return await service._render(prompt, "presentation", "t", topic=topic, aspect="16:9")

asyncio.run(run_402("A newborn baby lying in a hospital bed", "Pediatriya"))
keys = [k for k, _ in alerts]
check("402 da Qwen o'rniga zaxira chizadi, chalg'ituvchi «Passthrough» xabari yo'q",
      calls == [QWEN, F2DEV] and "image_route_human_action" not in keys and "together_model_402" in keys, (calls, keys))
check("402 xabari balans haqida (5 daqiqa, o'zi qayta sinaladi)",
      any("to'lov hali yangilanmagan" in t for k, t in alerts if k == "together_model_402"), alerts)
alerts.clear()
asyncio.run(run("Human heart, anterior view", "Kardiologiya", fail={GEM}))
check("model boshqa sababdan ishlamasa — toifa xabari boradi", [k for k, _ in alerts] == ["image_route_medical_anatomy"], alerts)
_alerts.alert = _real_alert
ts._unavailable.clear()
asyncio.run(run("Mountain landscape", "", category="medical_anatomy"))
check("AI toifasi (category) hisobga olinadi", calls == [GEM], calls)
asyncio.run(run("A doctor talks with a patient", "Tibbiyot", target="med3d"))
check("3D xizmatlarda toifa ishlamaydi", calls and calls[0] != QWEN, calls)

print("2d) Himoya qoidalari rasm mazmuniga aylanmaydi")
shaped = lambda p: ts.shape_prompt(p, ts.image_category(p))[0]
check("shifokor qabuli — yugurish yo'lakchasi yo'q", "treadmill" not in shaped("A doctor talks with a patient in a clinic").lower())
check("biznes ayol — oddiy toifa, hech narsa qo'shilmaydi",
      ts.image_category("A businesswoman presenting to colleagues in a meeting room") == "general"
      and shaped("A businesswoman presenting to colleagues in a meeting room") == "A businesswoman presenting to colleagues in a meeting room")
check("yo'lakcha faqat o'zi bor joyda — pult tomonga yurish qoidasi",
      "facing its console" in shaped("Patients walking on treadmills in a rehabilitation gym")
      and "facing its console" not in shaped("A nurse helps an elderly man in a wheelchair")
      and "wheelchair facing forward" in shaped("A nurse helps an elderly man in a wheelchair"))
import inspect
from services.premium_presentation import prompts as _prompts
llm_rules = ts.IMAGE_CATEGORY_RULES + ts._MEDICAL_PROMPT_RULE + inspect.getsource(ts.shape_prompt) + "".join(
    _prompts.get(lang).PHOTO_CATEGORY for lang in ("uz", "ru", "en", "kk"))
check("AI'ga boradigan qoidalarda aniq jihoz/sahna misoli yo'q (yo'lakcha, divan, yurak)",
      not any(w in llm_rules.lower() for w in ("treadmill", "sofa", "aorta")), "")

print("2c) Model parametrlari")
check("Qwen: kichik 16:9 o'lchami (1024×576) va negative_prompt", ts._model_params(QWEN, "16:9", "neg")
      == {"width": 1024, "height": 576, "negative_prompt": "neg"})
check("Qwen: 4:3 — 960×720", ts._model_params(QWEN, "4:3", "")["width"] == 960
      and ts._model_params(QWEN, "4:3", "")["height"] == 720)
check("Gemini: o'z ro'yxatidagi o'lcham, negative yo'q", ts._model_params(GEM, "16:9", "neg") == {"width": 1376, "height": 768})
check("Juggernaut: ilgarigidek (parametrsiz)", ts._model_params(JUG, "16:9", "neg") == {})
check("katalogda Gemini 3.1 (1K ~$0.09, faqat qo'lda) va sukut — Juggernaut; odam va anatomiya — Qwen",
      ts.image_price(GEM) == 0.09
      and config.IMAGE_MODELS[config.DEFAULT_IMAGE_MODEL]["id"] == JUG
      and config.IMAGE_ROUTE_DEFAULTS == {"human_action": QWEN, "medical_anatomy": QWEN})
ts.routing_on = real_routing

print("3) 3D taqdimotlar o'z modellarida qoladi")
import services.kat3d as kat3d
check("aralash 3D rasmlari — o'rta narxli FLUX.2 Dev, qimmat modellar yo'q",
      kat3d.AI_IMAGE_MODELS[0] == F2DEV and not EXPENSIVE & set(kat3d.AI_IMAGE_MODELS)
      and all(ts.image_price(m) is not None for m in kat3d.AI_IMAGE_MODELS), kat3d.AI_IMAGE_MODELS)
import inspect
from services.med3d import auto as med3d_auto
check("3D Anatomiya tibbiy zanjirga o'tkazilmaydi", "medical_chain" not in inspect.getsource(med3d_auto))

print("\nNATIJA:", "HAMMASI O'TDI" if not FAILS else f"{len(FAILS)} ta XATO")
sys.exit(1 if FAILS else 0)
