"""Tibbiy rasm kutubxonasi: manifest → katalog → omborga import → qidiruv → taqdimotga rasm va muallif qatori.

    python test_tibbiy_kutubxona.py

Tarmoq ham, haqiqiy Telegram ham ishlatilmaydi: manba yuklash va bot soxta.
"""
import asyncio
import re
import io
import json
import os
import sys
import tempfile
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


TMP = tempfile.mkdtemp()
os.environ["MEDLIB_CACHE_DIR"] = os.path.join(TMP, "cache")
os.environ["WEB_ARCHIVE_CHAT_ID"] = "-100123"

from PIL import Image  # noqa: E402

from services.medlib import library, match  # noqa: E402
from services.premium_presentation import html_images  # noqa: E402


def png(w=400, h=300, color=(200, 40, 40, 255)):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for x in range(w // 4, 3 * w // 4):
        for y in range(h // 4, 3 * h // 4):
            im.putpixel((x, y), color)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class FakeBot:
    """Yopiq guruh o'rnida: yuklangan fayllar xotirada, `file_id` bo'yicha qaytariladi."""

    def __init__(self):
        self.files, self.sent = {}, 0

    async def send_document(self, chat, document, caption="", **kw):
        self.sent += 1
        fid = f"F{self.sent}"
        self.files[fid] = document.data
        return SimpleNamespace(document=SimpleNamespace(file_id=fid))

    async def get_file(self, file_id):
        return SimpleNamespace(file_path=file_id)

    async def download_file(self, file_path, destination):
        with open(destination, "wb") as fh:
            fh.write(self.files[file_path])


MANIFEST = {
    "source": "servier", "credit": "Servier Medical Art", "license": "CC BY 4.0",
    "items": [
        {"k": "heart", "t": "Heart", "u": "https://x/heart.png", "w": 600, "h": 600,
         "c": ["Cardiovascular system", "Heart"], "g": ["Organs"]},
        {"k": "heart-sections", "t": "Heart sections", "u": "https://x/hs.png", "w": 600, "h": 500,
         "c": ["Cardiovascular system", "Heart"], "g": ["Organs"]},
        {"k": "lungs", "t": "Lungs", "u": "https://x/lungs.png", "w": 600, "h": 600,
         "c": ["Respiratory system", "Lungs"], "g": ["Organs"]},
        {"k": "muscle", "t": "Muscle", "u": "https://x/muscle.png", "w": 600, "h": 600,
         "c": ["Locomotor system", "Muscles"], "g": ["Muscles"]},
        {"k": "monocyte", "t": "Monocyte", "u": "https://x/mono.png", "w": 300, "h": 300,
         "c": ["Cardiovascular system", "Blood"], "g": ["Cells"]},
        {"k": "broken", "t": "Kidney", "u": "https://x/broken.png", "w": 300, "h": 300,
         "c": ["Urinary system"], "g": ["Organs"]},
    ],
}


def download(url):
    if "broken" in url:
        return b"not an image"
    return png()


# To'liq hujjat (`deck_style.page`), `.body` dan keyin sahifa raqami bloki ham bor.
SLIDE = ('<!DOCTYPE html><html><head><style></style></head><body>'
         '<section class="slide split-slide"><div class="head"><h2 class="title">{h}</h2></div>'
         '<div class="body"><div class="split">'
         '<div class="matn"><p>Matn</p></div>'
         '<div class="rasm" data-prompt="{p}"><p>zaxira matn</p></div></div></div>'
         '<div class="num">3</div></section></body></html>')


async def main():
    db = os.path.join(TMP, "bot.db")
    mdir = os.path.join(TMP, "manifest")
    os.makedirs(mdir)
    with open(os.path.join(mdir, "servier.json"), "w") as fh:
        json.dump(MANIFEST, fh)

    print("1) Manifest → katalog")
    n = library.sync_manifest(db, mdir)
    check("manifestdan 6 ta rasm", n == 6, n)
    st = library.stats(db)
    check("hammasi «kutmoqda»", st.get("kutmoqda") == 6 and st.get("tayyor") == 0, st)
    library.sync_manifest(db, mdir)
    check("qayta sinxron — takror yozuv yo'q", library.stats(db).get("jami") == 6)

    print("2) Omborga import")
    bot = FakeBot()
    done = await library.import_pending(bot, db, download=download, pause=0)
    check("5 ta yuklandi, 1 ta yaroqsiz", done == {"ok": 5, "bad": 1, "fail": 0}, done)
    check("botga 5 ta fayl yuborildi", bot.sent == 5, bot.sent)
    st = library.stats(db)
    check("katalog: 5 tayyor, 1 xato", st.get("tayyor") == 5 and st.get("xato") == 1, st)
    stored = Image.open(io.BytesIO(bot.files["F1"]))
    check("omborda oq fonli (shaffof emas) PNG", stored.mode == "RGB" and stored.getpixel((1, 1)) == (255, 255, 255),
          (stored.mode, stored.getpixel((1, 1))))
    again = await library.import_pending(bot, db, download=download, pause=0)
    check("ikkinchi marta hech narsa yuklanmaydi", again == {"ok": 0, "bad": 0, "fail": 0} and bot.sent == 5, again)
    check("serverda (keshda) yuklangan rasmlar qolmadi", not os.path.exists(library.CACHE_DIR)
          or not os.listdir(library.CACHE_DIR))

    from services import disk_report
    med = disk_report._medlib_stats(db)
    check("xotira hisobotida kutubxona holati", med.get("tayyor") == 5 and med.get("jami") == 6, med)

    print("2b) Fonda import uzilishlarda to'xtamaydi")
    await resilient_import()

    print("3) Qidiruv")
    slots = [
        {"prompt": "detailed illustration of the human heart cross section", "heading": "Yurak tuzilishi"},
        {"prompt": "coronary blood supply of the heart muscle", "heading": "Yurak mushagi"},
        {"prompt": "white blood cell fighting infection", "heading": "Leykotsitlar"},
        {"prompt": "doctor talking with a patient in a clinic", "heading": "Bemor bilan muloqot"},
        {"prompt": "human heart anatomy", "heading": "Yurak"},
    ]
    found = await library.find("Yurak anatomiyasi", slots, bot=bot, path=db)
    titles = [f and f["title"] for f in found]
    check("yurak tuzilishi → yurak rasmi", titles[0] in ("Heart", "Heart sections"), titles)
    check("«yurak mushagi» → tayanch-harakat «Muscle» emas", titles[1] != "Muscle", titles)
    check("leykotsit → yurak rasmi emas", titles[2] in (None, "Monocyte"), titles)
    check("shifokor-bemor sahnasi → kutubxonadan emas", titles[3] is None, titles)
    check("bir taqdimotda bir rasm ikki marta qo'yilmaydi",
          len([t for t in titles if t]) == len({t for t in titles if t}), titles)
    check("muallif va litsenziya bor", found[0]["credit"] == "Servier Medical Art" and found[0]["license"] == "CC BY 4.0")
    check("fayl vaqtinchalik nusxa (kesh saqlanadi)", os.path.exists(found[0]["path"])
          and os.path.basename(found[0]["path"]).startswith("use_"))
    cached = [f for f in os.listdir(library.CACHE_DIR) if not f.startswith("use_")]
    check("ombordan keshga olindi", len(cached) == len([t for t in titles if t]), cached)
    for f in found:
        if f:
            os.remove(f["path"])
    check("o'zbekcha/ruscha a'zo nomlari", match.foreign_words("Yurak va o'pka") == ["heart", "lung"]
          and match.foreign_words("Строение сердца") == ["heart"], match.foreign_words("Yurak va o'pka"))
    check("«sil» — «silliq» emas", match.foreign_words("silliq mushak") == ["muscle"], match.foreign_words("silliq mushak"))
    check("tibbiy mavzu aniqlanadi (o'zbekcha)", library.is_medical_deck("Buyrak kasalliklari", []))
    check("tibbiy bo'lmagan mavzu", not library.is_medical_deck("Amir Temur davri", ["medieval city"]))

    print("4) Taqdimotga ulash (fill_photos)")
    pages = [SLIDE.format(h="Yurak tuzilishi", p="human heart cross section showing chambers"),
             SLIDE.format(h="Bemor bilan muloqot", p="doctor talking with a patient")]
    web_calls, ai_calls = [], []

    async def fake_find(topic, slot_list):
        web_calls.append(list(slot_list))
        return [None] * len(slot_list)

    async def fake_generate(prompt):
        ai_calls.append(prompt)
        path = os.path.join(TMP, f"ai_{len(ai_calls)}.png")
        with open(path, "wb") as fh:
            fh.write(png(color=(40, 40, 200, 255)))
        return path

    async def lib(topic, slot_list):
        return await library.find(topic, slot_list, bot=bot, path=db)

    out, placed = await html_images.fill_photos(pages, limit=4, topic="Yurak anatomiyasi", find=fake_find,
                                                generate=fake_generate, library=lib)
    check("ikkala blokka rasm qo'yildi", placed == 2, placed)
    check("1-slayd: kutubxona rasmi, kesilmaydi (fit)", 'class="photo fit"' in out[0], out[0][:300])
    check("1-slayd: muallif qatori .body ichida",
          '<p class="foot rasm-manba">Servier Medical Art · CC BY 4.0</p></div><div class="num">3</div></section>'
          in out[0], out[0][-200:])
    check("2-slayd: kutubxonada yo'q → internet/AI yo'li", "rasm-manba" not in out[1] and len(ai_calls) == 1, ai_calls)
    check("internet qidiruvi faqat topilmagan slot uchun", len(web_calls) == 1 and len(web_calls[0]) == 1, web_calls)

    out_ai, _ = await html_images.fill_photos(pages, limit=4, topic="Yurak anatomiyasi", find=fake_find,
                                              generate=fake_generate, library=lib, source="ai")
    check("«faqat AI» tanlansa kutubxona ishlatilmaydi", "rasm-manba" not in out_ai[0])

    async def broken(topic, slot_list):
        raise RuntimeError("katalog buzuq")

    out_b, placed_b = await html_images.fill_photos(pages, limit=4, topic="Yurak anatomiyasi", find=fake_find,
                                                    generate=fake_generate, library=broken)
    check("kutubxona xatosi taqdimotni to'xtatmaydi", placed_b == 2 and "rasm-manba" not in out_b[0])

    check("with_credit takrorlamaydi",
          html_images.with_credit(out[0], "Servier Medical Art · CC BY 4.0").count("rasm-manba") == 1)
    check("body bo'lmasa ham qo'shiladi", html_images.with_credit('<section class="slide">x</section>', "A")
          == '<section class="slide">x<p class="foot rasm-manba">A</p></section>')

    print("4b) Klassik taqdimot (document_service)")
    await classic(bot, db)

    print("4e) Olib tashlangan rasm katalogdan ham o'chadi")
    import sqlite3 as _sq
    con = _sq.connect(db)
    with con:
        con.execute("INSERT OR REPLACE INTO medlib_images(key,source,title,url,status,file_id) "
                    "VALUES('atlas3d:teri-0','atlas3d','Skin (whole body surface)','u','ok','F1')")
        con.execute("INSERT OR REPLACE INTO medlib_images(key,source,title,url,status,file_id) "
                    "VALUES('boshqa:x','boshqa','X','u','ok','F2')")
    con.close()
    library.sync_manifest(db, mdir)
    con = _sq.connect(db)
    keys = {r[0] for r in con.execute("SELECT key FROM medlib_images")}
    con.close()
    check("taqiqlangan rasm (yalang'och tana) o'chirildi", "atlas3d:teri-0" not in keys)
    check("o'qilmagan manba tegilmaydi", "boshqa:x" in keys)
    check("repoda yalang'och tana rasmi yo'q", not any("teri-" in r["key"] for r in library.manifest_items()))

    print("4d) Tibbiy taqdimot: avval rasm, keyin matn")
    await picture_first(TMP)

    print("4c) JPEG / WEBP surat")
    import io as _io
    from PIL import Image as _Im
    for fmt in ("JPEG", "WEBP"):
        buf = _io.BytesIO()
        _Im.new("RGB", (300, 200), (200, 80, 80)).save(buf, fmt)
        got = library.prepare(buf.getvalue())
        check(f"{fmt} → JPEG bo'lib qoladi", got[:3] == b"\xff\xd8\xff")
    buf = _io.BytesIO()
    _Im.new("RGBA", (300, 200), (0, 0, 0, 0)).save(buf, "WEBP")
    check("shaffof WEBP → PNG", library.prepare(buf.getvalue())[:4] == b"\x89PNG")

    print("5) Repodagi haqiqiy manifest")
    real = library.manifest_items()
    check("manifestda kamida 500 ta rasm", len(real) >= 500, len(real))
    hosts = {"servier": "https://smart.servier.com/", "openstax": "https://openstax.org/apps/image-cdn/",
             "atlas3d": "https://raw.githubusercontent.com/John5813/Edu/",
             "models3d": "https://raw.githubusercontent.com/John5813/Edu/"}
    check("har birida havola va muallif",
          all(r["url"].startswith(hosts[r["source"]]) and r["credit"] and r["title"] for r in real))
    check("Servier va OpenStax — CC BY 4.0",
          all(r["license"] == "CC BY 4.0" for r in real if r["source"] in ("servier", "openstax")))
    check("3D havolalari aniq commitga bog'langan",
          all(re.search(r"/Edu/[0-9a-f]{40}/", r["url"]) and r["url"].endswith(".jpg")
              for r in real if r["source"] in ("atlas3d", "models3d")))
    check("katalog modellari — CC BY 4.0 yoki CC0",
          all(r["license"] in ("CC BY 4.0", "CC0") for r in real if r["source"] == "models3d"))
    check("atlas litsenziyalari to'g'ri",
          all(r["license"] in ("", "CC BY 4.0", "CC BY-SA 4.0", "CC BY 4.0, CC BY-SA 4.0")
              for r in real if r["source"] == "atlas3d"))
    by_src = {}
    for r in real:
        by_src[r["source"]] = by_src.get(r["source"], 0) + 1
    check("to'rt manba ham bor", all(by_src.get(s, 0) > 20 for s in hosts), by_src)
    check("kalitlar takrorlanmaydi", len({r["key"] for r in real}) == len(real))
    idx = match.Index(real)
    for topic, head, prompt, want in [
        ("Yurak anatomiyasi", "Yurak", "human heart anatomy", "heart"),
        ("Nafas olish tizimi", "Alveolalar", "alveoli and capillaries gas exchange", "gas"),
        ("Bosh miya", "Gippokamp", "brain hippocampus", "hippocampus"),
        ("Skelet", "Son suyagi", "femur bone", "femur"),
        ("Qon", "Leykotsitlar", "white blood cell immune defense", "cyte"),
        ("Qandli diabet", "Insulin", "pancreas insulin secretion", "pancreas"),
    ]:
        terms = match.query_terms(prompt, head, topic)
        res = idx.search(terms, limit=1, subject=match.subject_of(prompt, head, topic))
        title = idx.items[res[0]]["title"] if res else ""
        check(f"«{head}» → {title or '—'}", want in title.lower(), title)


class FloodError(Exception):
    def __init__(self):
        super().__init__("Too Many Requests")
        self.retry_after = 0.01


class FlakyBot(FakeBot):
    """Telegram vaqti-vaqti bilan «juda tez» deydi."""

    def __init__(self):
        super().__init__()
        self.calls = 0

    async def send_document(self, chat, document, caption="", **kw):
        self.calls += 1
        if self.calls % 7 == 0:
            raise FloodError()
        return await super().send_document(chat, document, caption, **kw)


async def resilient_import():
    """Ilgari: bo'lakdagi 50 ta rasm vaqtinchalik xato bilan o'tmasa sikl butunlay to'xtardi (270 da qotib qolgan)."""
    db = os.path.join(TMP, "resilient.db")
    mdir = os.path.join(TMP, "manifest_big")
    os.makedirs(mdir)
    items = [{"k": f"img{i:03d}", "t": f"Organ {i}", "u": f"https://x/{i}.png", "w": 300, "h": 300} for i in range(130)]
    with open(os.path.join(mdir, "atlas.json"), "w") as fh:
        json.dump({"source": "atlas3d", "credit": "X", "license": "CC BY 4.0", "items": items}, fh)

    calls = {"n": 0}

    def flaky_download(url):
        calls["n"] += 1
        if 40 <= calls["n"] < 190:        # uzoq uzilish: GitHub javob bermaydi (bir necha bo'lak to'liq o'tmaydi)
            raise OSError("HTTP Error 429: Too Many Requests")
        return png()

    saved = (library.db_file, library.MANIFEST_DIR, library._download, library.UPLOAD_PAUSE)
    library.db_file = lambda: db
    library.MANIFEST_DIR = mdir
    library._download = flaky_download
    library.UPLOAD_PAUSE = 0
    bot = FlakyBot()
    try:
        await asyncio.wait_for(library.startup(bot, delay=0, retry_wait=0), timeout=120)
    finally:
        library.db_file, library.MANIFEST_DIR, library._download, library.UPLOAD_PAUSE = saved
    st = library.stats(db)
    check("uzilishlar va Telegram cheklovidan keyin ham 130 tasi yuklandi", st.get("tayyor") == 130, st)
    check("navbatda hech narsa qolmadi", library.pending_count(db) == 0 and library.stuck_count(db) == 0,
          (library.pending_count(db), library.stuck_count(db)))


async def classic(bot, db):
    from pptx import Presentation
    from services import medlib
    from services.document_service import DocumentService
    from services.template_service import TemplateService

    class FakeTogether:
        def __init__(self):
            self.calls = []

        async def _img(self, w, h):
            path = tempfile.mktemp(suffix=".jpg", dir=TMP)
            Image.new("RGB", (w, h), (90, 120, 160)).save(path)
            return path

        async def generate_cover_image(self, *a, **k):
            return await self._img(800, 1200)

        async def generate_slide_image(self, topic, title, *a, **k):
            self.calls.append(title)
            return await self._img(1024, 768)

        async def generate_panoramic_image(self, *a, **k):
            return await self._img(1344, 576)

    text = ("Yurak to'rt kamerali mushak a'zo. Ikki bo'lmacha va ikki qorinchadan iborat. "
            "Klapanlar qonni bir tomonga o'tkazadi. Devori uch qavatli.")
    titles = ["Yurakning tuzilishi", "Bemor bilan muloqot", "O'pkaning tuzilishi", "Tibbiyot tarixi",
              "Yurak bo'limlari", "Shifokor etikasi", "Yurak qatlamlari", "Davolash usullari"]
    slides = ([{"title": "Yurak anatomiyasi", "layout": "cover", "content": ""}]
              + [{"title": t, "layout": "right_image" if k % 2 == 0 else "left_image", "content": text}
                 for k, t in enumerate(titles)]
              + [{"title": "Xulosa", "layout": "conclusion", "content": "Xulosa matni."}])
    organ_titles = {t for t in titles if "Yurak" in t or "O'pka" in t}

    async def fake_find(topic, slot_list, bot_=None, path=""):
        return await library.find(topic, slot_list, bot=bot, path=db)

    real_find = medlib.find
    medlib.find = fake_find
    try:
        svc = DocumentService.__new__(DocumentService)
        svc.documents_dir = tempfile.mkdtemp(dir=TMP)
        svc.together = FakeTogether()
        svc.use_icons = False
        svc._last_used_icons = set()
        out = await svc.create_presentation_with_smart_images("Yurak anatomiyasi", {"slides": slides}, "Talaba",
                                                              "uz", TemplateService(), "template_20")
    finally:
        medlib.find = real_find
    prs = Presentation(out)
    texts = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
    credited = [t for t in texts if "Servier Medical Art · CC BY 4.0" in t]
    check("klassik: kamida bitta slaydda kutubxona rasmi va muallif qatori", credited, texts)
    check("klassik: muallif qatori faqat a'zo haqidagi slaydlarda",
          all(any(o in t for o in organ_titles) for t in credited), credited)
    check("klassik: kutubxona rasmi qo'yilgan slayd uchun AI chaqirilmadi",
          not any(c in t for c in svc.together.calls for t in credited), svc.together.calls)
    check("klassik: tibbiy bo'lmagan slaydlarga AI rasm (avvalgidek)",
          any(c not in organ_titles for c in svc.together.calls), svc.together.calls)
    check("klassik: muallif xaritasida qoldiq yo'q", not DocumentService._library_credits,
          DocumentService._library_credits)


async def picture_first(tmp):
    from services.premium_presentation import html_slides, llm_client
    from services.premium_presentation import prompts as P
    from services.premium_presentation.designer import parse as dparse

    real = library.manifest_items()
    idx = match.Index(real, corpus=real)
    titles = [idx.items[i]["title"] for i in match.topic_pictures(idx, "Yurak qon tomirlari")]
    check("mavzu rasmlari: yurak ham, tomirlar ham", any("Heart" in t for t in titles)
          and any(w in " ".join(titles) for w in ("Aorta", "Vein", "Arter")), titles)
    check("mavzu rasmlari: bir xil nom takrorlanmaydi", len({t.lower() for t in titles}) == len(titles), titles)
    sick = [idx.items[i] for i in match.topic_pictures(idx, "Yurak qon tomirlari kasalliklari", 10)]
    check("kasallik mavzusida kasallik rasmlari oldinda",
          sum(1 for it in sick if "Diseases" in (it.get("tags") or [])) >= 4, [it["title"] for it in sick])
    check("tibbiy bo'lmagan mavzu — ro'yxat bo'sh", match.topic_pictures(idx, "Amir Temur davri") == [])

    pictures = [{"key": "servier:a", "title": "Heart", "about": "Heart"},
                {"key": "servier:b", "title": "Arterial wall", "about": "Arteries"},
                {"key": "atlas3d:c", "title": "Coronary arteries", "about": "3D model"}]
    asked = []

    def fake_plan(system, prompt, **kw):
        asked.append(prompt)
        return {"fan": "biologiya", "slides": [
            {"title": "Yurak", "brief": "muqova", "category": "muqova"},
            {"title": "Reja", "brief": "reja", "category": "reja"},
            {"title": "Yurak tuzilishi", "brief": "to'rt kamera", "category": "matn_rasm", "picture": 1},
            {"title": "Kasallik raqamlari", "brief": "statistika", "category": "korsatkichlar", "picture": 2},
            {"title": "Toj arteriyalar", "brief": "yurakni oziqlantiradi", "category": "kartalar", "picture": 3},
            {"title": "Sog'lom turmush", "brief": "sport va ovqat", "category": "jarayon"},
            {"title": "Arteriya devori", "brief": "uch qavat", "category": "matn_rasm", "picture": 3},
            {"title": "Xulosa", "brief": "xulosa: asosiy fikrlar", "category": "yakun"}]}

    saved = llm_client._call_openrouter
    llm_client._call_openrouter = fake_plan
    try:
        with P.use("uz"):
            plan = html_slides.plan_outline("Yurak qon tomirlari", 8, "uz", pictures=pictures)
    finally:
        llm_client._call_openrouter = saved
    slides = plan["slides"]
    check("reja so'roviga rasmlar ro'yxati qo'shiladi", "TIBBIY RASMLAR" in asked[0]
          and "2. Arterial wall (Arteries)" in asked[0], asked[0][-600:])
    check("rasmli slaydga reja tanlagan rasm", slides[2].get("picture", {}).get("key") == "servier:a"
          and "«Heart»" in slides[2]["brief"], slides[2])
    check("raqamli slaydga rasm biriktirilmaydi", "picture" not in slides[3] and slides[3]["category"] == "korsatkichlar",
          slides[3])
    check("kartalar → rasmli slayd (rasm reja tanlagani)", slides[4]["category"] == "matn_rasm"
          and slides[4]["picture"]["key"] == "atlas3d:c", slides[4])
    check("bitta rasm ikki slaydga emas", "picture" not in slides[6], slides[6])

    body = ('<section class="slide"><div class="body"><div class="rasm" data-prompt="human heart">'
            '<p class="rasm-matn">x</p></div></div></section>')
    pinned_body = html_slides.pin_pictures([body, body, body], slides[:3])[2]
    check("rasm blokiga kutubxona kaliti", 'data-lib="servier:a"' in pinned_body, pinned_body)

    # fill_photos: biriktirilgan rasm aynan o'zi; sahna slaydiga kutubxona qidirilmaydi; anatomiyaga AI yo'q.
    def page(h, p, key=""):
        lib = f' data-lib="{key}"' if key else ""
        return SLIDE.format(h=h, p=p).replace('data-prompt=', lib.strip() + ' data-prompt=', 1) if key \
            else SLIDE.format(h=h, p=p)

    pages = [page("Toj arteriyalar", "coronary arteries of the heart", "atlas3d:c"),
             page("Sog'lom yurak uchun qoidalar", "person jogging in a park at sunrise"),
             page("Yurak klapanlari", "heart valves opening and closing")]
    fetched, searched, ai = [], [], []

    def img(name, color):
        path = os.path.join(tmp, name)
        with open(path, "wb") as fh:
            fh.write(png(color=color))
        return path

    async def pinned(key):
        fetched.append(key)
        return {"path": img(f"pin_{len(fetched)}.png", (10, 200, 10, 255)), "credit": "BodyParts3D (DBCLS)",
                "license": "CC BY 4.0", "title": "Coronary arteries", "key": key}

    async def lib(topic, slot_list):
        searched.append([s["prompt"] for s in slot_list])
        return [None] * len(slot_list)

    async def web(topic, slot_list):
        return [None] * len(slot_list)

    def spare(topic):
        return ["atlas3d:c", "servier:valves"]

    async def gen(prompt):
        ai.append(prompt)
        return img(f"ai_{len(ai)}.png", (200, 200, 10, 255))

    out, placed = await html_images.fill_photos(pages, limit=1, topic="Yurak qon tomirlari", find=web,
                                                generate=gen, library=lib, pinned=pinned, spare=spare)
    check("biriktirilgan rasm chegaradan tashqarida qolmaydi va aynan o'zi olinadi",
          fetched[0] == "atlas3d:c" and "BodyParts3D (DBCLS) · CC BY 4.0" in out[0], fetched)
    check("sahna tavsifli slaydga kutubxona qidirilmaydi",
          all("jogging" not in p for batch in searched for p in batch), searched)

    out, placed = await html_images.fill_photos(pages, limit=6, topic="Yurak qon tomirlari", find=web,
                                                generate=gen, library=lib, pinned=pinned, spare=spare)
    check("anatomiya topilmasa — mavzudagi boshqa kutubxona rasmi (ishlatilgani emas)",
          "servier:valves" in fetched and placed == 3, fetched)
    check("AI faqat sahnani chizadi", len(ai) == 1 and all("jogging" in a for a in ai), ai)

    sec = ('<html><body><section class="slide k k-rasm-chap"><div class="rasm photo-in">'
           f'<img class="photo fit" src="data:image/png;base64,{__import__("base64").b64encode(png()).decode()}">'
           '</div><div class="k-text"><h2 class="title">Toj arteriyalar</h2><p class="lead">Lead</p>'
           '<p class="k-p">Matn</p></div><p class="foot rasm-manba">BodyParts3D (DBCLS) · CC BY 4.0</p>'
           '</section></body></html>')
    spec = dparse.spec_of(sec, 3, 10)
    check("vektor dizaynga rasm muallifi o'tadi", spec and spec.get("photo_credit") == "BodyParts3D (DBCLS) · CC BY 4.0",
          spec and {k: v for k, v in spec.items() if k != "photo"})


asyncio.run(main())
print("\nNATIJA:", "hammasi o'tdi" if not FAILS else f"{len(FAILS)} ta xato: {FAILS}")
sys.exit(1 if FAILS else 0)
