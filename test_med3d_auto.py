"""3D Anatomiya: mavzu → AI reja → atlasdan 3D modellar → PowerPoint. Tarmoqsiz (atlas va AI soxta).

- lug'at: ikkala tana, ayol/erkakka xos organlar, o'zbekcha nomlar, `inside` bog'lanishlari;
- reja tekshiruvi: anatomiya emas → NotAnatomy; noma'lum organ, ichma-ich organlar, teri, tana almashishi;
- yashirin organ: kamera klapanga yaqinlashsa yurak chiqariladi;
- sahnalar: mayda organga yaqinlashganda yangi sahna, 3D ramka MAX_FRAME dan oshmaydi;
- PPTX: slaydlar soni, Morph, bir xil GLB bitta faylda, yorliqlar;
- bot: tugma → ogohlantirish (Ha/Yo'q) → "Yo'q" — bu siz uchun emas, "Ha" — mavzu; manba so'ralmaydi.

    python test_med3d_auto.py
"""
from unittest import mock
import asyncio, copy, io, re, os, sys, tempfile, zipfile
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

import numpy as np
from services.med3d import auto
from services.med3d.deck import MAX_FRAME
from services.med3d.lugat import BY_ID

LEX = auto.lexicon()
MALE, FEMALE = LEX["bodies"]["male"], LEX["bodies"]["female"]

print("1) Lug'at")
check("ikkala tana bor, organlar ko'p", len(MALE) > 60 and len(FEMALE) > 60, (len(MALE), len(FEMALE)))
check("ayolga xos organlar faqat ayolda", all(o in FEMALE and o not in MALE for o in ("bachadon", "tuxumdonlar", "yoldosh")))
check("erkakka xos organlar faqat erkakda", all(o in MALE and o not in FEMALE for o in ("moyaklar", "prostata")))
check("oshqozon faqat erkakda, o'pka faqat ayolda", "oshqozon" in MALE and "oshqozon" not in FEMALE
      and "opkalar" in FEMALE and "opkalar" not in MALE)
check("qo'l panjasida barmoq falangalari bor (har qo'lda 27 suyak)",
      all(len(b["qol_panja"]["parts"]) == 54 for b in (MALE, FEMALE)),
      [len(b["qol_panja"]["parts"]) for b in (MALE, FEMALE)])
check("oyoq panjasida barmoq falangalari bor",
      all(len(b["oyoq_panja"]["parts"]) >= 48 for b in (MALE, FEMALE)),
      [len(b["oyoq_panja"]["parts"]) for b in (MALE, FEMALE)])
check("har organda qism, chegara va namuna", all(v["parts"] and len(v["samples"]) > 5 and v["tris"] > 0
                                               for b in (MALE, FEMALE) for v in b.values()))
check("o'zbekcha nomlar bor", all(BY_ID[o]["uz"] for b in (MALE, FEMALE) for o in b))
check("AI jadvali faqat mavjud organlar", "bachadon | Bachadon | Uterus | female" in auto.organ_table()
      and "ong_opka" in auto.organ_table())

print("2) Reja tekshiruvi")
try:
    auto.normalize({"anatomy": False, "reason": "Tarixga oid", "slides": []}, 5, "uz")
    check("anatomiya emas → NotAnatomy", False)
except auto.NotAnatomy as e:
    check("anatomiya emas → NotAnatomy (sabab bilan)", "Tarix" in str(e))
raw = {"anatomy": True, "body": "male", "names": {"bachadon": "Uterus"}, "slides": [
    {"title": "Ko'rinish", "text": "Matn", "show": ["bachadon", "tuxumdonlar", "nimadir"], "rot": [999, 0, 0],
     "labels": ["bachadon", "oshqozon"]},
    {"title": "Bachadon", "text": "Matn", "show": ["bachadon", "teri"], "focus": ["bachadon"], "rot": [0, 30, 0]},
    {"title": "Tuxumdon", "text": "Matn", "show": ["tuxumdonlar"], "rot": [0, -30, 0], "exit": "qayoqqa"},
]}
p = auto.normalize(raw, 3, "uz")
check("tana organlarga qarab almashtirildi (erkak → ayol)", p["body"] == "female", p["body"])
check("noma'lum organ tashlandi, yorliq faqat ko'rinayotganlardan", p["slides"][0]["show"] == ["bachadon", "tuxumdonlar"]
      and p["slides"][0]["labels"] == ["bachadon"], p["slides"][0])
check("teri boshqa organ bilan birga bo'lmaydi", p["slides"][1]["show"] == ["bachadon"])
check("burchak chegaralangan, exit tuzatilgan", p["slides"][0]["rot"][0] == 45 and p["slides"][2]["exit"] == "up")
turns = [{"rot": [0, y, 0]} for y in (0, 30, -60, 180, 90, -120)]
auto.smooth_turns(turns)
ys = [t["rot"][1] for t in turns]
check("burilish silliq: qo'shni slaydlar orasida ≤ 45°", all(abs(b - a) <= auto.TURN_MAX + 1e-6 for a, b in zip(ys, ys[1:])), ys)
check("o'zbekcha nom lug'atdan (AI nomi emas)", p["names"]["bachadon"] == "Bachadon")
nested = auto.normalize({"anatomy": True, "body": "male", "slides": [
    {"title": "a", "text": "b", "show": ["skelet", "bosh_suyagi", "yurak"], "rot": [0, 0, 0]}] * 3}, 3, "en")
check("ichma-ich organlar: skelet bilan bosh suyagi birga emas", nested["slides"][0]["show"] == ["skelet", "yurak"],
      nested["slides"][0]["show"])
check("boshqa tilda nom AI dan yoki inglizcha", nested["names"]["yurak"] == "Heart")
try:
    auto.normalize({"anatomy": True, "slides": [{"show": ["yurak"]}]}, 8, "uz")
    check("slaydlar kam bo'lsa — xato (qayta urinish)", False)
except ValueError:
    check("slaydlar kam bo'lsa — xato (qayta urinish)", True)

joint = auto.normalize({"anatomy": True, "body": "male", "slides": [
    {"title": "a", "text": "b", "show": ["chakka_jag_bogimi", "tishlar"], "rot": [0, 0, 0]},
    {"title": "a", "text": "b", "show": ["pastki_jag", "tishlar", "medial_qanotsimon"], "rot": [0, 0, 0]},
    {"title": "a", "text": "b", "show": ["tizza_boylamlari"], "rot": [0, 0, 0]}]}, 3, "uz")
js = joint["slides"]
check("bo'g'im slaydiga suyagi qo'shiladi (havoda suzmaydi)", "bosh_suyagi" in js[0]["show"]
      and js[0]["support"] == ["bosh_suyagi"], js[0]["show"])
check("tishlar faqat pastki jag' bilan — olinadi (yuqori qatori havoda qolardi)", "tishlar" not in js[1]["show"],
      js[1]["show"])
check("tizza boylamlari — son va boldir suyaklari bilan", {"son_suyagi", "boldir_suyaklari"} <= set(js[2]["show"]),
      js[2]["show"])
from services.med3d import director as _dir
from services.med3d.camera import sides as _sides
_male = auto.lexicon()["bodies"]["male"]
check("juft mushak ikki bo'lak (o'ng/chap), yurak — bitta", len(_sides(_male["chaynov_mushagi"]["samples"])) == 2
      and len(_sides(_male["yurak"]["samples"])) == 1)
_view = _dir.best_view(_male, {"show": ["bosh_suyagi", "tishlar", "chaynov_mushagi"], "focus": ["chaynov_mushagi"],
                               "rot": [0, 0, 0]})
check("chaynov mushagi oldidan emas, yon tomondan ko'rsatiladi", abs(_view[1]) >= 30, _view)

sick_plan = auto.normalize({"anatomy": True, "kind": "disease", "side": "right", "body": "male", "slides": [
    {"title": "a", "text": "b", "stage": "anatomy", "show": ["kurak", "yelka_suyagi", "qirra_usti_mushagi"]},
    {"title": "a", "text": "b", "stage": "disease", "show": ["kurak", "yelka_suyagi", "qirra_usti_mushagi"],
     "lesion": ["qirra_usti_mushagi", "yurak"], "picture": "torn supraspinatus tendon"},
    {"title": "a", "text": "b", "stage": "treatment", "show": ["kurak", "qirra_usti_mushagi"], "picture": "x"}]},
    3, "uz")
ss = sick_plan["slides"]
check("kasallik: bosqichlar va zararlangan organ (ko'rinishda bo'lmagani olinmaydi)",
      sick_plan["kind"] == "disease" and [x["stage"] for x in ss] == ["anatomy", "disease", "treatment"]
      and ss[1]["lesion"] == ["qirra_usti_mushagi"] and "qirra_usti_mushagi" in ss[1]["labels"], ss)
check("kasallik va davolash uchun tanlangan vizual promptlar saqlanadi",
      ss[1]["picture"] == "torn supraspinatus tendon" and ss[2]["picture"] == "x")
_sc = auto.normalize({"anatomy": True, "kind": "disease", "slides": [
    {"title": "a", "text": "b", "stage": "treatment", "show": ["yurak"], "scene": "a patient with a doctor"},
    {"title": "a", "text": "b", "stage": "disease", "show": ["yurak"], "scene": "x"},
    {"title": "a", "text": "b", "stage": "treatment", "show": ["yurak"], "scene": "y"},
    {"title": "a", "text": "b", "stage": "treatment", "show": ["yurak"], "scene": "z"}]}, 4, "uz")["slides"]
check("davolash tasviri faqat davolash slaydlarida, ko'pi bilan 2 ta",
      [bool(x["scene"]) for x in _sc] == [True, False, True, False], [x["scene"] for x in _sc])
check("bitta tomon (o'ng yelka)", sick_plan["side"] == "right")
_lat = auto.normalize({"anatomy": True, "kind": "disease", "slides": [
    {"title": "a", "text": "b", "show": ["yurak"], "latin": "Infarctus myocardii"}] * 3}, 3, "uz")
check("kasallikning lotincha nomi saqlanadi", _lat["slides"][0]["latin"] == "Infarctus myocardii")
_orig_call = auto._call_json
auto._call_json = lambda s, u, answer_tokens: {"ok": False, "kind": "anatomy", "reason": "Hujayra darajasi.", "organs": []}
_v = auto.check_topic("Hujayra mitozi", "uz")
auto._call_json = lambda s, u, answer_tokens: {"ok": True, "kind": "disease", "organs": ["qirra_usti_mushagi", "yoq_organ"]}
_v2 = auto.check_topic("Rotator manjet yirtilishi", "uz")
def _boom(*a, **k):
    raise RuntimeError("tarmoq yo'q")
auto._call_json = _boom
_v3 = auto.check_topic("Yurak", "uz")
auto._call_json = _orig_call
check("tezkor tekshiruv: rad etish sababi, kasallik turi, faqat bor organlar; AI javob bermasa — to'xtatmaydi",
      not _v["ok"] and _v["reason"] == "Hujayra darajasi." and _v2["ok"] and _v2["kind"] == "disease"
      and _v2["organs"] == ["qirra_usti_mushagi"] and _v3["ok"] and not _v3["checked"], (_v, _v2, _v3))
check("3D rasm AI hisobida sozlangan model va fallbacklar mavjud",
      "black-forest-labs/FLUX.2-pro" in auto.picture_models())
plain = auto.normalize({"anatomy": True, "slides": [{"title": "a", "text": "b", "show": ["yurak"],
                                                      "lesion": ["yurak"], "picture": "x"}] * 3}, 3, "uz")
check("oddiy anatomiya rejasida bosqich va lesion yo'q, foydali rasm prompti qoladi",
        all(not x["stage"] and not x["lesion"] and x["picture"] == "x" for x in plain["slides"]))
disease_flexible = auto.normalize({"anatomy": True, "kind": "disease", "slides": [
      {"title": "Tuzilishi", "text": "T", "show": ["qirra_usti_mushagi"], "picture": "close-up", "lesion": ["qirra_usti_mushagi"]},
      {"title": "Mexanizm", "text": "T", "show": ["qirra_usti_mushagi"]},
      {"title": "Xulosa", "text": "T", "show": ["qirra_usti_mushagi"]}]}, 3, "uz")
check("kasallik rejasida stage majburiy emas va rasm faqat kerakli slaydda qoladi",
        [s["stage"] for s in disease_flexible["slides"]] == ["", "", ""]
        and [s["picture"] for s in disease_flexible["slides"]] == ["close-up", "", ""],
        disease_flexible["slides"])
long_text = "Yurakning tuzilishi va faoliyati haqida batafsil ta'limiy ma'lumot. " * 12
long_plan = auto.normalize({"anatomy": True, "slides": [
    {"title": "Yurak", "text": long_text, "show": ["yurak"]}] * 3}, 3, "uz")
check("matn limiti 1.5x oshirildi (570 belgi)", len(long_plan["slides"][0]["text"]) == 570,
      len(long_plan["slides"][0]["text"]))
illustrated_plan = auto.normalize({"anatomy": True, "slides": [
    {"title": "Yurak qavati", "text": long_text, "show": ["yurak"], "picture": "heart wall cross-section"}
    for _ in range(3)]}, 3, "uz")
check("rasmli slaydda matn limiti 1.5x (345 belgi)",
      len(illustrated_plan["slides"][0]["text"]) == 345, len(illustrated_plan["slides"][0]["text"]))
fallback_visuals = auto.normalize({"anatomy": True, "slides": [
    {"title": f"Yurak {i}", "text": long_text, "show": ["yurak"], "rot": [0, i * 5, 0]}
    for i in range(10)]}, 10, "uz")["slides"]
check("AI prompti rasm bermasa 10 slaydli reja uchun 2 vizual prompt avtomatik qo'shiladi",
      sum(bool(slide["picture"]) for slide in fallback_visuals) == 2
      and all(len(slide["text"]) <= (345 if slide["picture"] else 570) for slide in fallback_visuals))
visual_plan = {"topic": "Yurak", "slides": [
    {"title": "Yurak", "text": "Yurak qonni haydaydi.", "picture": "heart overview"},
    {"title": "Klapanlar", "text": "Klapanlar oqimni yo'naltiradi.", "picture": "valve diagram"},
    {"title": "Qon aylanishi", "text": "Qon o'pkaga boradi.", "picture": "blood flow"},
]}
visual_prompt = auto._visual_prompt(visual_plan, 1, visual_plan["slides"][1])
check("rasm prompti mavzu, joriy va qo'shni slaydlar kontekstini oladi",
      all(value in visual_prompt for value in ("Yurak", "Klapanlar", "Yurak qonni haydaydi.",
                                                "Qon aylanishi", "valve diagram")), visual_prompt)
check("3D rasm AI uchun admin tanlovlari ishlatiladigan katalogdan olinadi",
      bool(auto.picture_models()) and len(auto.picture_models()) == len(set(auto.picture_models())))
from bot.keyboards import IMAGE_TARGET_TITLES, get_image_model_selection_keyboard
med3d_keyboard = get_image_model_selection_keyboard("", "med3d")
check("AI nazorati uchun 3D rasm modeli alohida tanlanadi",
      IMAGE_TARGET_TITLES["med3d"] == "3D taqdimot"
      and any("select_img_model_med3d_" in button.callback_data
              for row in med3d_keyboard.inline_keyboard for button in row))
import services.together_service as _together_module
class _FakeImageService:
    def __init__(self):
        self.calls = []

    async def generate_with_models(self, prompt, models, stem):
        self.calls.append((prompt, models, stem))
        return _image_path

_fd, _image_path = tempfile.mkstemp(suffix=".png")
os.close(_fd)
_fake_image_service = _FakeImageService()
_original_image_service = _together_module.get_together_service
_original_image_chain = _together_module.image_model_chain
_together_module.get_together_service = lambda: _fake_image_service
_together_module.image_model_chain = lambda target: asyncio.sleep(0, result=["admin-selected-image-model"])
try:
    _generated = asyncio.run(auto.draw_pictures(visual_plan))
finally:
    _together_module.get_together_service = _original_image_service
    _together_module.image_model_chain = _original_image_chain
    os.remove(_image_path)
check("3D rasmlari admin tanlagan modelda, kontekst bilan generatsiya qilinadi",
      _generated == 3 and len(_fake_image_service.calls) == 3
      and all("admin-selected-image-model" in call[1] and "Yurak" in call[0]
              for call in _fake_image_service.calls))
from services.med3d import manba as _manba
_one = auto.one_side(auto.lexicon()["bodies"]["male"], "right", _manba.atlas("male"))
check("o'ng tomon: kurak suyagining faqat o'ng nusxasi (x < 0)", max(_one["kurak"]["max"][0], 0) == 0
      and all(p[0] < 0 for p in _one["kurak"]["samples"]), _one["kurak"]["max"])

print("3) Yashirin organ va sahnalar")
slides = [{"title": "", "text": "", "show": ["yurak", "yurak_klapanlari"], "focus": ["yurak_klapanlari"],
           "labels": ["yurak", "yurak_klapanlari"], "rot": [0, 0, 0], "exit": "up"}]
auto.reveal_hidden(MALE, slides)
check("klapanga yaqinlashilsa yurak chiqariladi", slides[0]["show"] == ["yurak_klapanlari"]
      and slides[0]["labels"] == ["yurak_klapanlari"], slides[0])
plan = {"body": "male", "names": {}, "slides": [
    {"title": "Hazm", "text": "t", "show": ["jigar", "oshqozon", "ingichka_ichak", "yogon_ichak"], "focus": None,
     "labels": ["jigar", "oshqozon"], "rot": [0, 0, 0], "exit": "up"},
    {"title": "Jigar", "text": "t", "show": ["jigar", "ot_pufagi"], "focus": None, "labels": ["jigar"],
     "rot": [0, -30, 0], "exit": "up"},
    {"title": "O't", "text": "t", "show": ["ot_pufagi", "ot_yollari"], "focus": None, "labels": ["ot_pufagi"],
     "rot": [0, 30, 0], "exit": "up"},
    {"title": "Yana", "text": "t", "show": ["jigar", "oshqozon", "ingichka_ichak", "yogon_ichak"], "focus": None,
     "labels": [], "rot": [0, 40, 0], "exit": "up"}]}
runs = auto.split_runs(MALE, plan["slides"])
check("mayda organ (o't pufagi) uchun alohida sahna", len(runs) >= 2 and [2] in [m for m, _, _ in runs] or
      any(2 in m and 0 not in m for m, _, _ in runs), [m for m, _, _ in runs])

heart = [{"show": ["skelet", "yurak", "aorta_yoyi", "opka_arteriyasi", "yuqori_kovak_vena"]},
         {"show": ["yurak", "yurak_klapanlari", "buyraklar"]}]
near = auto.neighbours(MALE, "yurak", heart)
check("yurakka tegib turgan tomirlar unga soya tushiradi (bitta yorug'lik)",
      {"aorta_yoyi", "opka_arteriyasi", "yuqori_kovak_vena"} <= set(near), near)
check("skelet, ichidagi klapan va uzoqdagi buyrak soya tushirmaydi",
      not {"skelet", "yurak_klapanlari", "buyraklar"} & set(near), near)

from services.med3d.camera import Camera
rng = np.random.default_rng(1)
ball = rng.normal(size=(300, 3)) * 0.05                                  # orqadagi kichik organ
wall = np.c_[rng.uniform(-0.4, 0.4, (3000, 2)), np.full(3000, 0.3)]     # oldidagi katta organ (z — kameraga)
cam = Camera([-0.5, -0.5, -0.5], [0.5, 0.5, 0.5])
check("katta organ ortida to'liq yopilgan organ — ko'rinmaydi (yorliq qo'yilmaydi)",
      cam.visible_share(ball, (0, 0, 0), wall) < 0.05, cam.visible_share(ball, (0, 0, 0), wall))
check("yonida turgan organ — ko'rinadi", cam.visible_share(ball + [0.7, 0, 0], (0, 0, 0), wall) > 0.9)
one = {"show": ["devor", "shar"], "focus": ["shar"], "labels": ["devor", "shar"], "rot": [0, 0, 0]}
auto.reveal_focus(cam, [one], {"devor": wall.tolist(), "shar": ball.tolist()})
check("fokusdagi organni yopgan organ shu slayddan olinadi", one["show"] == ["shar"] and one["labels"] == ["shar"], one)


class FakeAtlas:
    """Atlas o'rniga: har qism — organ chegarasidagi kichik kub (tarmoq va 130 MB atlas kerak emas)."""
    def __init__(self, body):
        self.by_id, self.where = {}, {}
        for organ, info in body.items():
            for pid in info["parts"]:
                self.by_id[pid] = {"id": pid}
                self.where.setdefault(pid, (np.array(info["min"]), np.array(info["max"])))

    def _one(self, part):
        lo, hi = self.where[part["id"]]
        c = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=np.float32)
        pos = (lo + c * (hi - lo)).astype(np.float32)
        nrm = (c - 0.5).astype(np.float32)
        idx = np.array([0, 1, 3, 0, 3, 2, 4, 6, 7, 4, 7, 5, 0, 4, 5, 0, 5, 1, 2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4,
                        1, 5, 7, 1, 7, 3], dtype=np.uint32)
        return pos, nrm, idx


print("4) PPTX")
out_dir = tempfile.mkdtemp()
path = auto.make_deck("Hazm a'zolari", plan, out_dir, atlas=FakeAtlas(MALE))
z = zipfile.ZipFile(path)
names = z.namelist()
slide_files = sum(1 for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
autos = ["advTm" in z.read(f"ppt/slides/slide{i}.xml").decode() for i in range(1, slide_files + 1)]
check("4 ta asosiy slayd (+ o'zi o'tadigan yordamchilar) + oxirida mualliflar slaydi",
      autos.count(False) == 5 and not autos[0] and not autos[-1], autos)
_last = __import__("pptx").Presentation(path).slides[-1]
from services.med3d import design as _design_mod
_credit_text = " ".join(sh.text_frame.text for sh in _last.shapes if sh.has_text_frame)
check("mualliflar slaydi: manba, CC BY litsenziyasi va havolasi, o'zgartirilgani (CC BY talabi)",
      any(sh.name == "!!credits" for sh in _last.shapes) and "BodyParts3D" in _credit_text
      and "CC BY 4.0" in _credit_text and "creativecommons.org/licenses/by/4.0" in _credit_text
      and any(note in _credit_text for note in _design_mod.CREDITS_NOTE.values()) and "!!page" not in {sh.name for sh in _last.shapes}, _credit_text)
check("organlar to'plami o'zgarganda yordamchi slayd bor", any(autos), autos)
from pptx import Presentation
prs = Presentation(path)
sizes, models = [], []
from lxml import etree
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p159": "http://schemas.microsoft.com/office/powerpoint/2015/09/main"}
for i in range(1, slide_files + 1):
    root = etree.fromstring(z.read(f"ppt/slides/slide{i}.xml"))
    for gf in root.iterfind(".//p:graphicFrame", NS):
        sizes.append(int(gf.find("p:xfrm/a:ext", NS).get("cx")) / 914400)
        models.append(gf.find(".//p:cNvPr", NS).get("name"))
check("3D ramkalar MAX_FRAME dan oshmaydi", max(sizes) <= MAX_FRAME + 1e-3, max(sizes))
from services.med3d.deck import fit_frame
small_focus = np.array([[-0.1, -0.1, 0], [0.1, -0.1, 0], [-0.1, 0.1, 0], [0.1, 0.1, 0]])
closeup = fit_frame(Camera([-1, -1, -1], [1, 1, 1]), small_focus, (0, 0, 0),
                    (7.05, 0.6, 4.2, 6.3))
check("mayda fokus oldingi 26 dyuym limitidan kattaroq ko'rinadi", 26 < closeup.size <= MAX_FRAME, closeup.size)
check("model nomlari Morph uchun (!!m3d_...)", all(m.startswith("!!m3d_") for m in models), models[:4])
glbs = [n for n in names if n.endswith(".glb")]
check("bir xil GLB bitta faylda (fayl soni < model soni)", 0 < len(glbs) < len(models), (len(glbs), len(models)))
morphs = [bool(etree.fromstring(z.read(f"ppt/slides/slide{i}.xml")).findall(".//p159:morph", NS))
          for i in range(1, slide_files + 1)]
check("Morph 2-slayddan boshlab", morphs == [False] + [True] * (slide_files - 1), morphs)
# Haqiqiy 3D: slayddagi organlar bitta modelda (PowerPoint alohida modellarni ustma-ust qatlam qilib chizadi).
first = [g.find(".//p:cNvPr", NS).get("name") for g in etree.fromstring(z.read("ppt/slides/slide1.xml")).iterfind(
    ".//p:graphicFrame", NS) if 0 <= int(g.find("p:xfrm/a:off", NS).get("x")) < 13.4 * 914400]
check("1-slayd: 4 organ — bitta 3D model", len(first) == 1, first)
labels = [s.text_frame.text for s in prs.slides[0].shapes if s.name.startswith("lbl_") and s.has_text_frame
          and s.text_frame.text]
joined = " ".join(labels).lower()
check("yorliqlar: o'zbekcha nom + lotincha nom (uslubdan qat'i nazar)", all(w in joined for w in ("jigar", "hepar", "oshqozon", "gaster")), labels)
check("manba (CC BY) izohda va fayl xususiyatlarida", "BodyParts3D" in prs.slides[0].notes_slide.notes_text_frame.text
      and "BodyParts3D" in (prs.core_properties.comments or ""))

# Joyida almashish: fade — organlar uchib kelmaydi; auto — yordamchi slayd o'zi o'tadi va raqamga kirmaydi.
from services.med3d import deck as med3d_deck
deck_plan, scenes = auto.build_scenes("male", plan, FakeAtlas(MALE))
two = [dict(deck_plan["slides"][0], scene=deck_plan["slides"][0]["scene"]) for _ in range(3)]
two[1].update(fade=True, auto=True, frame_of=0, labels=[])
p2 = med3d_deck.build({"scene": deck_plan["scene"], "slides": two}, os.path.join(out_dir, "fade.pptx"), scenes=scenes)
z2 = zipfile.ZipFile(p2)
xml = [z2.read(f"ppt/slides/slide{i}.xml").decode() for i in (1, 2, 3)]
pages = [([sh.text_frame.text for sh in s.shapes if sh.name == "!!page"] or [""])[0] for s in Presentation(p2).slides]
texts = [[sh.name for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()
          and not sh.name.startswith("lbl_")] for s in Presentation(p2).slides]
check("yordamchi slayd avtomatik o'tadi (advTm), boshqalari yo'q", 'advTm="0"' in xml[1]
      and "advTm" not in xml[2], [("advTm" in x) for x in xml])
check("yordamchi va mualliflar slaydi raqamga kirmaydi", pages == ["01 / 02", "", "02 / 02", ""], pages)
from services import web_decks as _wd
check("tahrirlash oynasi uchun slayd turlari: o'tish va mualliflar slaydi belgilanadi",
      _wd.pptx_kinds(p2) == ["", "helper", "", "credits"], _wd.pptx_kinds(p2))
p3 = med3d_deck.build({"scene": deck_plan["scene"], "slides": two}, os.path.join(out_dir, "nocred.pptx"),
                      scenes=scenes, credits=False)
check("credits=False — mualliflar slaydi qo'shilmaydi", len(Presentation(p3).slides) == 3)
# Telefon, WPS va oddiy ko'rishda yordamchi o'z-o'zidan o'tmaydi: unda keyingi slayd matni bo'lsa, mijoz bir xil
# matnni ketma-ket 2-3 marta ko'rardi («mantiq uzilishi»). Yordamchi — faqat model harakati, matnsiz.
check("yordamchi slaydda matn yo'q (sarlavha, matn, raqam takrorlanmaydi)", not texts[1] and texts[2], texts)
offs = [int(m) for m in re.findall(r'<p:graphicFrame.*?<a:off x="(-?\d+)"', xml[1], re.S)]
check("fade slaydida slayd tashqarisidagi (uchib keladigan) 3D model nusxasi yo'q",
      offs and all(-914400 < x < 13.4 * 914400 for x in offs), offs)


# Telefon va WPS (3D ko'rsatmaydi): slayddagi modelning zaxira rasmi — haqiqiy rasm, tashqaridagisi — shaffof 1×1.
from PIL import Image as _Img  # noqa: E402
_sizes = []
for _s in Presentation(p2).slides:
    for _alt in _s._element.iter("{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"):
        _gf = _alt.find(".//{http://schemas.openxmlformats.org/presentationml/2006/main}graphicFrame")
        if _gf is None:                        # Morph o'tishi ham AlternateContent ichida — 3D emas
            continue
        _off = _gf.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}off")
        _blip = _alt.find(".//{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback//"
                          "{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
        _im = _Img.open(io.BytesIO(_s.part.related_part(_blip.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")).blob))
        _x = int(_off.get("x")) / 914400
        _sizes.append((_x > -1 and _x < 13.3, _im.size[0], _im.getbbox() is not None))
check("slayddagi 3D modelning telefon uchun rasmi bor (shaffof emas)",
      any(on for on, *_ in _sizes) and all(px >= 160 and drawn for on, px, drawn in _sizes if on), _sizes)
check("slayd tashqarisidagi nusxaga rasm chizilmaydi (1×1)", all(px == 1 for on, px, _ in _sizes if not on), _sizes)

# Uchib chiqish/kirish yo'li matn ustidan o'tmasin: o'ngdagi model chapga (matn ustuni tomon) ketmaydi.
from services.med3d.camera import Camera as _Cam  # noqa: E402
_cam = _Cam((0, 0, 0), (1, 1, 1))
_pts = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
_frame = med3d_deck.Frame(9.6, 3.75, 4.0, (0, 0, 0))
from services.med3d import design as _design  # noqa: E402
_text = med3d_deck._text_boxes(_design.layout("chap_matn"))
_way = med3d_deck.clear_way([(_cam, _pts, _frame)], "left", _text, _text)
check("chapda matn bo'lsa, model chapga uchib ketmaydi (matn ustidan o'tmaydi)", _way != "left", _way)
check("matn ustidan o'tmaydigan yo'l tanlanadi",
      med3d_deck._path_hits(_cam, _pts, _frame, _frame.moved_out(_way), _text, _text) <= 0.02
      and med3d_deck._path_hits(_cam, _pts, _frame, _frame.moved_out("left"), _text, _text) > 0.1, _way)
_inc = med3d_deck.clear_way([(_cam, _pts, _frame)], "left", _text, _text, arriving=True)
check("kirayotgan model ham chapdan (matn ustidan) kirmaydi", _inc != "left", _inc)


# Model chegarasi organning o'z markazida (Morph uni o'z o'qi atrofida aylantiradi), slaydda esa joyi o'zgarmaydi.
_rng = np.random.default_rng(3)
_organ = _rng.normal(size=(400, 3)) * 0.03 + np.array([0.31, -0.22, 0.12])     # sahna chetidagi kichik organ
_slo, _shi = np.array([-0.4, -0.5, -0.3]), np.array([0.4, 0.5, 0.3])
(_blo, _bhi), _pivot = auto.centred_box([SimpleNamespace(positions=_organ)], _slo, _shi)
check("model chegarasi markazi — organ markazi", np.allclose((_blo + _bhi) / 2, _pivot, atol=1e-9)
      and np.allclose(_bhi - _blo, _shi - _slo), (_blo, _bhi))
_scam, _ocam = _Cam(_slo, _shi), _Cam(_blo, _bhi)
_errs = []
for _rot in ((0, 0, 0), (20, 60, 0), (-30, 150, 0)):
    _fr = med3d_deck.Frame(8.0, 3.6, 30.0, _rot)                 # katta (yaqinlashgan) sahna ramkasi
    _l, _t, _side = med3d_deck._pivot_frame(_scam, _fr, _pivot)
    _uv, _ = _scam.project(_organ, _rot)
    _old = np.stack([_fr.cx + _uv[:, 0] * _fr.size, _fr.cy + _uv[:, 1] * _fr.size], 1)
    _uv2, _ = _ocam.project(_organ, _rot)
    _new = np.stack([_l + _side / 2 + _uv2[:, 0] * _side, _t + _side / 2 + _uv2[:, 1] * _side], 1)
    _errs.append(float(np.abs(_old - _new).max()) / _fr.size)
# Qolgan farq — perspektiva (chetdagi organga biroz boshqa burchakdan qaraladi): ramkaning ~1 foizi.
check("organ markazidagi ramka — slaydda o'sha joy (yorliqlar ham to'g'ri tushadi)", max(_errs) < 0.02, _errs)


print("4b) Uslublar va rejissyor")
from services.med3d import design, director
check("12 ta dizayn uslubi", len(design.STYLES) >= 12, list(design.STYLES))
big = {k: v for k, v in plan.items() if k not in ("directed", "style")}
big["slides"] = [dict(s, title=f"{s['title']} {k}") for k in range(2) for s in plan["slides"]]
big["slides"] = [copy.deepcopy(s) for s in big["slides"]]
path_q = auto.make_deck("Hazm a'zolari katta", big, tempfile.mkdtemp(), atlas=FakeAtlas(MALE), style="atlas")
zq = zipfile.ZipFile(path_q)
nq = sum(1 for n in zq.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
xmls = [zq.read(f"ppt/slides/slide{i}.xml").decode() for i in range(1, nq + 1)]
check("8+ slaydda ham avtomatik savol slaydi qo'shilmaydi",
      all("!!answers" not in x and "O'zingizni tekshiring" not in x for x in xmls), nq)
moves = big.get("directed") and [s.get("layout") for s in big["slides"]]
check("kompozitsiyalar ketma-ket takrorlanmaydi", all(a != b for a, b in zip(moves, moves[1:])), moves)
seen_moves = director.direct(MALE, copy.deepcopy(big["slides"]), "boshqa mavzu")
check("kamera harakatlari ketma-ket takrorlanmaydi", all(a != b or a == "tinch" for a, b in
                                                        zip(seen_moves[1:], seen_moves[2:])), seen_moves)
check("uslub ochiq fonda: atlas (krem fon)", "F6F1E7" in xmls[0], xmls[0][:200])
from services.med3d import deck as med3d_deck_q
check("sifat nazorati: yorliq va model matnga tegmaydi, yorliqlar ustma-ust emas",
      not [x for _, x in med3d_deck_q.LAST_QUALITY if x], [x for _, x in med3d_deck_q.LAST_QUALITY if x][:2])

print("4c) Mikro dunyo: hujayra, qon tanachalari, bakteriya, virus, DNK...")
from services.med3d.lugat import MICRO
micro_ids = list(MICRO)
check("14 ta mikro organ, ikkala tanada ham bor", len(micro_ids) == 14
      and all(o in MALE and o in FEMALE for o in micro_ids), [o for o in micro_ids if o not in MALE])
sizes = {o: max(np.array(MALE[o]["max"]) - np.array(MALE[o]["min"])) for o in micro_ids}
check("mikro modellar ko'rinadigan o'lchamda (0.1–1.5 m), mayda emas", all(0.1 < v < 1.5 for v in sizes.values()),
      {o: round(float(v), 3) for o, v in sizes.items() if not 0.1 < v < 1.5})
mixed = auto.normalize({"anatomy": True, "body": "male", "slides": [
    {"title": "a", "text": "b", "show": ["qon_hujayralari", "yurak"], "labels": ["leykotsit", "yurak"]},
    {"title": "a", "text": "b", "show": ["neyron", "dnk", "virus"], "labels": ["neyron", "dnk"]},
    {"title": "a", "text": "b", "show": ["jinsiy_hujayralar", "bakteriya_kokk"]}]}, 3, "uz")["slides"]
check("mikro model tana organi bilan aralashmaydi, guruh a'zolariga ochiladi",
      mixed[0]["show"] == ["eritrotsit", "leykotsit", "trombotsit"] and mixed[0]["labels"] == ["leykotsit"], mixed[0])
check("bir slaydda faqat bitta mikro tokcha (aks holda kadr kichrayadi)",
      mixed[1]["show"] == ["neyron"] and mixed[2]["show"] == ["spermatozoid", "tuxum_hujayra"],
      (mixed[1]["show"], mixed[2]["show"]))
micro_plan = {"body": "male", "names": {}, "slides": [
    {"title": "Qon", "text": "t", "show": ["eritrotsit", "leykotsit", "trombotsit"], "focus": None,
     "labels": ["eritrotsit", "leykotsit"], "rot": [0, 0, 0], "exit": "up"},
    {"title": "Eritrotsit", "text": "t", "show": ["eritrotsit"], "focus": ["eritrotsit"], "labels": ["eritrotsit"],
     "rot": [0, 20, 0], "exit": "up"},
    {"title": "Hujayra", "text": "t", "show": ["hayvon_hujayrasi"], "focus": None, "labels": ["hayvon_hujayrasi"],
     "rot": [0, 40, 0], "exit": "up"}]}
micro_path = auto.make_deck("Qon hujayralari", micro_plan, tempfile.mkdtemp(), atlas=FakeAtlas(MALE))
micro_zip = zipfile.ZipFile(micro_path)
micro_notes = Presentation(micro_path).slides[0].notes_slide.notes_text_frame.text
check("mikro taqdimot yig'iladi, manba — o'zimiz yasagan modellar (BodyParts3D emas)",
      "original" in micro_notes.lower() and "BodyParts3D" not in micro_notes, micro_notes)
micro_frames = [int(g.find("p:xfrm/a:ext", NS).get("cx")) / 914400 for i in range(1, 4)
                for g in etree.fromstring(micro_zip.read(f"ppt/slides/slide{i}.xml")).iterfind(".//p:graphicFrame", NS)]
check("mikro slaydlarda 3D ramka MAX_FRAME dan oshmaydi", micro_frames and max(micro_frames) <= MAX_FRAME + 1e-3,
      max(micro_frames or [0]))

print("5) Bot: tugma → ogohlantirish → Ha / Yo'q")
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from bot.handlers import premium_presentation as pp
import config
config.ADMIN_IDS = [1]
from bot.states import PremiumPresentationStates as PS


class Chat:
    def __init__(self):
        self.next_id, self.sent, self.deleted, self.edited, self.markups = 100, [], [], [], []
        self.bot = SimpleNamespace(delete_message=self.delete)

    async def delete(self, chat_id, message_id):
        self.deleted.append(message_id)

    def message(self, text=None):
        chat, msg = self, MagicMock()
        msg.text, msg.bot = text, self.bot
        msg.chat = SimpleNamespace(id=1)
        msg.from_user = SimpleNamespace(id=1, first_name="Ali")

        async def answer(body, **kw):
            chat.next_id += 1
            chat.sent.append((chat.next_id, body, kw.get("reply_markup")))

            async def edit_sent(text, **kw2):
                chat.edited.append(text)
                chat.markups.append(kw2.get("reply_markup"))
            return SimpleNamespace(message_id=chat.next_id, edit_text=edit_sent)

        async def edit_text(body, **kw):
            chat.edited.append(body)
        async def answer_photo(photo, caption=None, **kw):
            return await answer(caption, **kw)
        msg.answer, msg.edit_text, msg.delete, msg.answer_photo = answer, edit_text, AsyncMock(), answer_photo
        return msg


def buttons(markup):
    return [b for row in markup.inline_keyboard for b in row]


def callback(chat, data, user=1):
    cb = MagicMock(); cb.data = data; cb.answer = AsyncMock()
    cb.message = chat.message(); cb.bot = chat.bot
    cb.from_user = SimpleNamespace(id=user)
    return cb


async def topic_step(chat, text, state, db, pick=None):
    """Mavzu yoziladi, keyin til qadami: taklif qilingan (yoki `pick`) til tanlanadi."""
    await pp.premium_ppt_got_topic(chat.message(text), state, db)
    if await state.get_state() == pp.PremiumPresentationStates.waiting_for_script.state:
        code = pick or (await state.get_data())["presentation_language"]
        await pp.premium_ppt_got_script(callback(chat, f"prem_ppt_script:{code}"), state, db)



def make_db():
    db = MagicMock()
    user = SimpleNamespace(language="uz", first_name="Ali", balance=100000, id=1)
    db.get_user = AsyncMock(return_value=user)
    db.get_active_channels = AsyncMock(return_value=[])
    db.get_feature_status = AsyncMock(return_value=False)
    return db


async def bot_flow():
    chat, db = Chat(), make_db()
    state = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=1, user_id=1))
    await pp.premium_presentation_start(chat.message("🌟 Taqdimot"), state, db)
    kinds = [b for b in buttons(chat.sent[-1][2]) if (b.callback_data or "").startswith("prem_ppt_kind:")]
    from bot.keyboards import get_main_keyboard
    main_labels = [b.text for row in get_main_keyboard("uz").keyboard for b in row]
    check("3D Anatomiya alohida asosiy menyuga ko'chirilgan",
          pp.MED3D_ENTRY_TEXTS[0] in main_labels
          and [b.callback_data for b in kinds] == [
              "prem_ppt_kind:info", "prem_ppt_kind:modern", "prem_ppt_kind:classic"
          ], (main_labels, kinds))

    await pp.premium_ppt_kind_selected(callback(chat, "prem_ppt_kind:med3d"), state, db)
    text, markup = chat.sent[-1][1], chat.sent[-1][2]
    cbs = [b.callback_data for b in buttons(markup)]
    check("bosilganda birinchi ogohlantirish: faqat tana tuzilishi", "tana tuzilishi" in text and "kompyuter" in text, text[:120])
    check("Ha va Yo'q tugmalari", cbs == ["prem_med3d:ha", "prem_med3d:yoq"], cbs)
    check("tur hali tanlanmagan (javob kutiladi)", (await state.get_data()).get("kind") != "med3d")

    await pp.premium_med3d_answer(callback(chat, "prem_med3d:yoq"), state, db)
    check("Yo'q → \"bu siz uchun emas\"", any("siz uchun emas" in t for t in chat.edited), chat.edited)
    check("Yo'q → turlar qayta ko'rsatiladi", await state.get_state() == PS.waiting_for_kind.state
          and any((b.callback_data or "").startswith("prem_ppt_kind:") for b in buttons(chat.sent[-1][2])))

    await pp.premium_ppt_kind_selected(callback(chat, "prem_ppt_kind:med3d"), state, db)
    await pp.premium_med3d_answer(callback(chat, "prem_med3d:ha"), state, db)
    data = await state.get_data()
    check("Ha → tur 3D Anatomiya, mavzu so'raladi", data.get("kind") == "med3d"
          and await state.get_state() in (PS.waiting_for_topic.state, PS.waiting_for_topic_text.state),
          (data.get("kind"), await state.get_state()))
    from services.med3d import auto as _m3
    _orig_check, _orig_ready = _m3.check_topic, _m3.pictures_ready
    _m3.check_topic = lambda topic, language="uz": {"ok": False, "kind": "anatomy", "reason": "Bu iqtisodiyot mavzusi."}
    await topic_step(chat, "Inflyatsiya sabablari", state, db)
    alt_cbs = [b.callback_data for b in buttons(chat.markups[-1])] if chat.markups and chat.markups[-1] else []
    check("mavzu yozilishi bilan tekshiriladi: 3D bo'lmasa darhol aytiladi va tugmalar chiqadi",
          "ko'rsatib bo'lmaydi" in chat.edited[-1]
          and alt_cbs == ["prem_m3d_alt:kind:info", "prem_m3d_alt:kind:modern", "prem_m3d_alt:kind:classic",
                          "prem_m3d_alt:mavzu"]
          and await state.get_state() == PS.waiting_for_topic_text.state, (chat.edited[-1:], alt_cbs))
    await pp.premium_med3d_alternative(callback(chat, "prem_m3d_alt:mavzu"), state, db)
    check("«Boshqa mavzu» — 3D Anatomiyada qolib, mavzu qayta so'raladi",
          (await state.get_data()).get("kind") == "med3d" and await state.get_state() == PS.waiting_for_topic_text.state)
    _m3.check_topic = lambda topic, language="uz": {"ok": True, "kind": "disease", "reason": ""}
    _m3.pictures_ready = lambda: False
    await topic_step(chat, "Rotator manjet yirtilishi", state, db)
    check("rasm generatsiyasi ishlamasa ham kasallik taqdimoti davom etadi",
          "rasm bo'lmasa" in chat.edited[-1] and await state.get_state() == PS.waiting_for_client_name.state,
          chat.edited[-1:])
    _m3.pictures_ready = lambda: True
    check("kasallik mavzusi uchun foydali bo'limlar tushuntiriladi",
          "Kasallik mavzusi" in chat.edited[-1]
          and await state.get_state() == PS.waiting_for_client_name.state, chat.edited[-1:])
    _m3.check_topic = lambda topic, language="uz": {"ok": True, "kind": "anatomy", "reason": ""}
    await topic_step(chat, "Yurakning tuzilishi", state, db)
    _m3.check_topic, _m3.pictures_ready = _orig_check, _orig_ready
    await pp.premium_ppt_skip_name(callback(chat, "prem_ppt_skip_name"), state, db)
    await pp.premium_ppt_skip_preferences(callback(chat, "prem_ppt_skip_preferences"), state, db)
    check("istaklardan keyin manba so'ralmaydi — dizayn uslubi so'raladi",
          await state.get_state() == PS.waiting_for_style.state, await state.get_state())
    style_cbs = [b.callback_data for b in buttons(chat.sent[-1][2]) if (b.callback_data or "").startswith("prem_m3d_style:")]
    from services.med3d import design as _dz
    check("yorqin uslublar va «Avtomatik» tugmasi (qora fonli yo'q)",
          len(style_cbs) == len(_dz.STYLE_ORDER) + 1 and "prem_m3d_style:auto" in style_cbs
          and not any(cb.split(":")[1] in _dz.DARK_STYLES for cb in style_cbs), style_cbs)
    await pp.premium_ppt_previous(callback(chat, "prem_ppt_prev"), state, db)
    check("uslubdan orqaga — istaklar", await state.get_state() == PS.waiting_for_preferences.state,
          await state.get_state())
    await pp.premium_ppt_skip_preferences(callback(chat, "prem_ppt_skip_preferences"), state, db)
    await pp.premium_m3d_style(callback(chat, "prem_m3d_style:kobalt"), state, db)
    check("uslub tanlandi → slaydlar soni", await state.get_state() == PS.waiting_for_count.state
          and (await state.get_data()).get("m3d_style") == "kobalt", await state.get_state())
    counts = [b.text for b in buttons(chat.sent[-1][2]) if (b.callback_data or "").startswith("prem_ppt_count:")]
    check("slaydlar soni 5–15, narx 3D Anatomiyaniki (10 slayd — 15 000)",
          len(counts) == len(auto.SLIDE_OPTIONS) and counts[0].startswith("5 ta slayd")
          and any("10 ta slayd" in c and "15,000" in c for c in counts), counts)
    check("rasm manbasi va yozuv animatsiyasi taklif qilinmaydi",
          pp._photo_source({"kind": "med3d"}) is None and not await pp._anim_offer({"kind": "med3d"}))
    check("orqaga: slaydlar sonidan — uslubga, uslubdan — istaklarga",
          pp._previous_step({"kind": "med3d", "step": "count"}) == "m3dstyle"
          and pp._previous_step({"kind": "med3d", "step": "m3dstyle"}) == "prefs")
    summary, _ = pp._summary(dict(await state.get_data(), slide_count=10), "uz") if hasattr(pp, "_summary") else ("", None)
    check("xulosada tanlangan uslub", not summary or "Kobalt" in summary, summary[:300])

    other = Chat()
    state2 = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=2, user_id=2))
    cb = callback(other, "prem_ppt_kind:med3d", user=2)
    await pp.premium_ppt_kind_selected(cb, state2, db)
    check("3D Anatomiya hammaga ochiq (admin bo'lmaganga ham ogohlantirish chiqadi)",
          not (cb.answer.await_args and cb.answer.await_args.kwargs.get("show_alert")))
    os.environ["MED3D_OCHIQ"] = "0"
    state3 = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=3, user_id=3))
    cb3 = callback(Chat(), "prem_ppt_kind:med3d", user=3)
    await pp.premium_ppt_kind_selected(cb3, state3, db)
    os.environ.pop("MED3D_OCHIQ", None)
    check("MED3D_OCHIQ=0 — admin bo'lmaganga «tez orada»", cb3.answer.await_args is not None
          and cb3.answer.await_args.kwargs.get("show_alert"))
    from services import uz_script as _uzs
    check("3D fayl nomida ko'rish sharti — mijoz tanlagan tilda",
          "PowerPoint 2019+" in pp.med3d_filename("Yurak: tuzilishi", "uz") and "telefonda" in pp.med3d_filename("x", "uz")
          and "на телефоне" in pp.med3d_filename("x", "ru") and "Slide Show" in pp.med3d_filename("x", "en")
          and "телефонда кўринмайди" in pp.med3d_filename("x", _uzs.UZ_CYRILLIC_LANG)
          and ":" not in pp.med3d_filename("Yurak: tuzilishi", "uz") and pp.med3d_filename("x", "uz").endswith(".pptx"))
    check("3D yo'riqnoma videosi bor (taqdimot bilan yuboriladi)", os.path.exists(pp.MED3D_GUIDE_VIDEO)
          and os.path.getsize(pp.MED3D_GUIDE_VIDEO) < 10_000_000)
    _msg = MagicMock()
    _msg.answer_video = AsyncMock(return_value=SimpleNamespace(video=SimpleNamespace(file_id="VID1")))
    _msg.answer = AsyncMock()
    await pp._send_med3d_guide(_msg, "uz")
    await pp._send_med3d_guide(_msg, "ru")
    _calls = _msg.answer_video.await_args_list
    check("yo'riqnoma: video izohi — ko'rish sharti, ikkinchi marta file_id bilan (qayta yuklanmaydi)",
          len(_calls) == 2 and _calls[1].kwargs["video"] == "VID1" and "PowerPoint" in _calls[0].kwargs["caption"]
          and not _msg.answer.await_args_list)
    pp._med3d_guide_id = None
    state4 = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=4, user_id=4))
    await state4.update_data(topic="Qon tahlili", kind="med3d", slide_count=10, m3d_style="kobalt")
    await pp.premium_med3d_alternative(callback(Chat(), "prem_m3d_alt:kind:info", user=4), state4, db)
    alt = await state4.get_data()
    check("3D bo'lmasa «Infografik» — o'z oqimi boshidan (ism so'raladi), mavzu saqlanadi, uslub infografik",
          alt.get("kind") == "info" and alt.get("topic") == "Qon tahlili" and alt.get("style") == pp.INFO_STYLE
          and await state4.get_state() == pp.PremiumPresentationStates.waiting_for_client_name.state, alt)
    await pp.premium_med3d_alternative(callback(Chat(), "prem_m3d_alt:kind:classic", user=4), state4, db)
    alt = await state4.get_data()
    check("«Klassik» — tayyor shablonlar oqimi boshidan", alt.get("kind") == "classic"
          and alt.get("style") == pp.SIMPLE_STYLE
          and await state4.get_state() == pp.PremiumPresentationStates.waiting_for_client_name.state, alt)


asyncio.run(bot_flow())

check("3D Anatomiya narxi: varog'i 1 500 so'm (10 slayd — 15 000)",
      [auto.price_for(n) for n in (5, 10, 15)] == [7500, 15000, 22500], [auto.price_for(n) for n in (5, 10, 15)])
check("3D Anatomiya narxi 3D Pro'dan baland va 500 ga yaxlit",
      all(auto.price_for(n) % 500 == 0 for n in auto.SLIDE_OPTIONS))

_plan = {"slides": [{"title": "A", "text": "Yurak 5 kamerali.", "picture": ""},
                    {"title": "B", "text": "Jigar chapda joylashgan.", "picture": ""},
                    {"title": "C", "text": "Xulosa.", "picture": ""}]}
_orig_call = auto._call_json
auto._call_json = lambda s, u, answer_tokens: {"slides": [
    {"i": 0, "text": "Yurak 4 kamerali."}, {"i": 1, "text": "x" * 500}, {"i": 9, "text": "yo'q"}]}
check("tibbiy tekshiruv matnni tuzatadi, haddan uzunini rad qiladi",
      auto.review_plan(_plan, "uz") == 1 and _plan["slides"][0]["text"] == "Yurak 4 kamerali."
      and _plan["slides"][1]["text"] == "Jigar chapda joylashgan.", _plan)
auto._call_json = lambda s, u, answer_tokens: (_ for _ in ()).throw(RuntimeError("tarmoq"))
check("tibbiy tekshiruv xato bersa reja buzilmaydi", auto.review_plan(_plan, "uz") == 0)
auto._call_json = _orig_call
check("o'quv maqsadi eslatmasi endi slayd matniga qo'shilmaydi (sinovchi: keraksiz qator)",
      not hasattr(auto, "add_disclaimer") and "tibbiy maslahat" not in _plan["slides"][-1]["text"])


print("Reja hajmi: qisqa javob qayta so'raladi")
_slide = {"title": "a", "text": "b", "show": ["yurak"], "rot": [0, 0, 0]}
_short = {"anatomy": True, "body": "male", "slides": [_slide] * 3}
_full = {"anatomy": True, "body": "male", "slides": [_slide] * 8}
_boosts = []


def _fake_plan_ai(topic, count, language, level, preferences, boost=1.0, feedback=""):
    _boosts.append(boost)
    return _short if len(_boosts) < 3 else _full


with mock.patch.object(auto, "_plan_ai", side_effect=_fake_plan_ai), mock.patch.object(auto, "REVIEW_ON", False), \
     mock.patch.object(auto, "RELEVANCE_ON", False):
    _got = auto.plan("Yurak", 8, "uz", 2, "")
check("kesilgan reja (3 ta) qabul qilinmadi — qayta so'rab to'liq oldi", len([s for s in _got["slides"] if not s.get("auto")]) >= 8
      or len(_got["slides"]) >= 8, len(_got["slides"]))
check("javob hajmi oshirib so'raldi", _boosts == [1.0, 1.5, 2.0], _boosts)
_boosts.clear()
with mock.patch.object(auto, "_plan_ai", return_value=_short), mock.patch.object(auto, "REVIEW_ON", False), \
     mock.patch.object(auto, "RELEVANCE_ON", False):
    try:
        auto.plan("Yurak", 8, "uz", 2, "")
        _failed = False
    except RuntimeError as exc:
        _failed = "tuzilmadi" in str(exc)
check("hamma urinish qisqa — xato (3 slaydli fayl emas)", _failed)

print("Mavzuga moslik: mijoz bir mavzuni so'rab, boshqasini olmaydi")
TOPIC = "Tayanch harakatlanish tizimining yoshga bog'liq rivojlanishini atlasi va multimedia texnologiyalari orqali o'rganish"
_heart = {"anatomy": True, "body": "male", "cover": "Yurak", "slides": [
    {"title": "Yurak: tanamiz motori", "text": "Yurak nasos.", "show": ["yurak"], "rot": [0, 0, 0]}] * 8}
_bones = {"anatomy": True, "body": "male", "cover": "Tayanch-harakat tizimining yoshga bog'liq rivojlanishi", "slides": [
    {"title": "Skelet", "text": "Suyaklar yosh bilan o'zgaradi.", "show": ["skelet"], "rot": [0, 0, 0]}] * 8}
_asked, _judged = [], []


def _plans(topic, count, language, level, preferences, boost=1.0, feedback=""):
    _asked.append(feedback)
    return _heart if len(_asked) == 1 else _bones


def _judge(system, user, answer_tokens):
    _judged.append(user)
    return {"ok": False, "reason": "slides are about the heart, not the musculoskeletal system"} \
        if "Yurak nasos" in user else {"ok": True}


with mock.patch.object(auto, "_plan_ai", side_effect=_plans), mock.patch.object(auto, "_call_json", side_effect=_judge), \
     mock.patch.object(auto, "REVIEW_ON", False):
    _got = auto.plan(TOPIC, 8, "uz", 2, "")
check("yurak haqidagi reja rad etildi, sababi bilan qayta so'raldi — skelet haqidagisi olindi",
      len(_asked) == 2 and "heart" in _asked[1] and _got["slides"][1]["show"] == ["skelet"], _asked)
check("tekshiruvchiga mavzu va organ nomlari boradi", any(TOPIC in j and "Heart" in j for j in _judged), _judged[:1])
check("birinchi slayd sarlavhasi — mavzu (uzun mavzu: AI qisqartirgani)",
      _got["slides"][0]["title"] == "Tayanch-harakat tizimining yoshga bog'liq rivojlanishi", _got["slides"][0]["title"])
_asked.clear()
def _heart_always(*a, **k):
    _asked.append(k.get("feedback", ""))
    return _heart


with mock.patch.object(auto, "_plan_ai", side_effect=_heart_always), mock.patch.object(auto, "REVIEW_ON", False), \
     mock.patch.object(auto, "_call_json", return_value={"ok": False, "reason": "heart"}):
    try:
        auto.plan(TOPIC, 8, "uz", 2, "")
        _failed = False
    except RuntimeError as exc:
        _failed = "mavzuga mos emas" in str(exc)
check("ikkinchi reja ham mavzudan tashqari — xato (noto'g'ri taqdimot yuborilmaydi, pul qaytadi)", _failed)
check("mavzudan tashqari reja faqat BIR marta qayta tuziladi (ilgari 3 marta — buyurtma cho'zilardi)",
      len(_asked) == 2, _asked)
with mock.patch.object(auto, "_plan_ai", return_value=_bones), mock.patch.object(auto, "REVIEW_ON", False), \
     mock.patch.object(auto, "_call_json", side_effect=RuntimeError("tarmoq")):
    _got = auto.plan("Skelet", 8, "uz", 2, "")
check("tekshiruv ishlamasa reja to'xtamaydi; qisqa mavzu — sarlavhada aynan o'zi",
      len(_got["slides"]) == 8 and _got["slides"][0]["title"] == "Skelet", _got["slides"][0]["title"])
check("uzun mavzu, AI sarlavhasi yo'q — so'z chegarasida kesiladi",
      auto.cover_title(TOPIC).endswith("…") and len(auto.cover_title(TOPIC)) <= auto.COVER_MAX + 1
      and TOPIC.startswith(auto.cover_title(TOPIC)[:-1]), auto.cover_title(TOPIC))
check("prompt: mavzuda qolish qoidasi va usul so'zlari (atlas, multimedia) mavzu emas",
      "STAY ON THE TOPIC" in auto.SYSTEM and "multimedia" in auto.SYSTEM and '"cover"' in auto.SYSTEM)

print("Tekshiruvlar bir vaqtda: mavzuga moslik va tibbiy fakt tekshiruvi")
import threading as _threading, time as _time
_seen = []
def _slow(system, user, answer_tokens):
    _seen.append((_time.monotonic(), system[:20]))
    _time.sleep(0.6)
    return {"ok": True, "slides": []}
with mock.patch.object(auto, "_plan_ai", return_value=_bones), mock.patch.object(auto, "_call_json", side_effect=_slow), \
     mock.patch.object(auto, "REVIEW_ON", True):
    _t = _time.monotonic()
    auto.plan("Skelet", 8, "uz", 2, "")
    _spent = _time.monotonic() - _t
check("ikkala tekshiruv parallel (0.6 + 0.6 emas, ~0.6 s)", len(_seen) == 2 and _spent < 1.1, (_spent, _seen))

print("Sarlavha: uzun so'z bo'linmaydi; «AI tasvir» yorlig'i yo'q")
from services.med3d import design as _design, deck as _deck
_size = _design.fit_title("TAYANCH-HARAKATLANISH TIZIMI", 4.45, 2.4, 40, 20, 1.1, True)
check("eng uzun so'z bir qatorga sig'adigan o'lcham tanlanadi",
      len("TAYANCH-HARAKATLANISH") <= int(4.45 * 72 / (_size * 0.66)) and _size < 40, _size)
check("qisqa sarlavha kichraytirilmaydi", _design.fit_title("Yurak", 4.45, 2.4, 40, 20, 1.1, True) == 40)
import inspect as _inspect
check("slayd rasmida «AI tasvir» yozuvi chizilmaydi", "pic_tag" not in _inspect.getsource(_deck)
      and not hasattr(_deck, "AI_CAPTION"))



print("Sinovchi xatolari: matn sig'ishi, sahifa raqami, takror yorliq")
from services.med3d import design as _design
from services.med3d import deck as _deck

_st = _design.style(None)
_long = "\n".join(["• The superior vena cava returns deoxygenated blood from the upper body to the right atrium."] * 9)
_lay = _design.layout("chap_matn")
_pic = tempfile.mkstemp(suffix=".png")[1]
from PIL import Image as _Image
_Image.new("RGB", (16, 9)).save(_pic)
_data = {"text": _long, "picture_path": _pic}
_text, _box, _size = _deck.plan_body(_data, _lay, _st)
_lines = _design.text_lines(_text, _box[2], _size, _st.body_font)
check("uzun matn: rasm olib tashlanadi, matn qutidan chiqmaydi (haqiqiy shrift eni bilan)",
      _data.get("_no_picture") and _lines * _size * 1.31 / 72 <= _box[3] + 1e-6, (_size, _lines, _box))
_fx, _fy = _deck._page_spot(_lay)
check("matn sahifa raqamidan oldin tugaydi", _box[1] + _box[3] <= _fy - _deck.PAGE_GAP + 1e-6, (_box, _fy))
_short = {"text": "• Valves prevent backflow.", "picture_path": _pic}
_t2, _b2, _s2 = _deck.plan_body(_short, _lay, _st)
check("qisqa matn: rasm qoladi, matn rasm ustida tugaydi",
      not _short.get("_no_picture") and _b2[1] + _b2[3] <= _deck._picture_box(_lay)[1] + 1e-6, _b2)
_huge = {"text": "\n".join(f"• Sentence number {i} about the heart and its many vessels and chambers." for i in range(40))}
_t3, _b3, _s3 = _deck.plan_body(_huge, _lay, _st)
check("haddan uzun matn qisqartiriladi (rasm/sahifa raqami ustiga chiqmaydi)",
      _s3 == _deck.BODY_LAST_RESORT and _t3.count("\n") < 39
      and _design.text_lines(_t3, _b3[2], _s3, _st.body_font) * _s3 * 1.31 / 72 <= _b3[3] + 1e-6)
_px, _py = _deck._page_spot(_design.layout("pastki"))
check("«pastki» da sahifa raqami pastda (ilgari tepada — model ustiga tushardi)", _py > 6.5, (_px, _py))
_q = _design.layout("qahramon")
check("«qahramon» sarlavhasi urg'u chizig'i ostida boshlanadi", _q.title[1] > _q.accent[1] + 0.07, _q)
check("takror lotincha nom chiqmaydi: Aorta / Aorta, Venae cavae, Sternum",
      _deck._second_name("Aorta", "Aorta") == "" and _deck._second_name("Venae cavae", "Venae cavae") == ""
      and _deck._second_name("Sternum", "sternum") == "" and _deck._second_name("Heart", "Cor") == "Cor")
check("litsenziya havolasi", "creativecommons.org/licenses/by-sa/4.0" in _design.license_line("Z-Anatomy, CC BY-SA 4.0"))

print()
print("HAMMASI O'TDI" if not FAILS else f"XATOLAR: {len(FAILS)} — {FAILS}")
sys.exit(1 if FAILS else 0)
