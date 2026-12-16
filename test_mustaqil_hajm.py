"""Mustaqil ish / referat hajmi: model so'ralganidan kam yozsa ham tanlangan varaq chiqadi.

Mijoz 25-30 varoq tanlab 19 varoqlik mustaqil ish olgan edi: model har bo'limda
so'ralgan so'zlarning ~65 foizini yozgan, kod esa yarmini ham qabul qilardi.

    python test_mustaqil_hajm.py
"""
import asyncio, os, random, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

from services import doc_toc
from services.ai_service import AIService
from services.document_service import DocumentService

WORDS = ("iqtisodiy rivojlanish jarayonida muhim ahamiyat kasb etadi chunki zamonaviy texnologiyalar "
         "bozor sharoitida samaradorlikni oshiradi va natijada mamlakat taraqqiyoti uchun asos yaratadi").split()
RANGE = re.compile(r"(\d{2,4})\s*-\s*(\d{2,4})\s*(?:so'z|слов|words)")


def text(n, seed):
    r = random.Random(seed); out = []
    while len(out) < n:
        s = [r.choice(WORDS) for _ in range(r.randint(10, 16))]
        s[0] = s[0].capitalize(); s[-1] += "."
        out += s
    return " ".join(out[:n]).rstrip(".") + "."


def make_ai(ratio):
    ai = AIService.__new__(AIService)
    calls = []

    async def fake_request(messages, **kw):
        prompt = messages[-1]["content"]
        m = RANGE.search(prompt)
        want = int(m.group(2)) if m else 300
        calls.append(want)
        return text(max(20, int(want * ratio)), len(calls))

    async def outline(topic, count, kind, lang):
        return {"sections": ["Kirish"] + [f"Asosiy savol {i}" for i in range(1, count - 1)] + ["Xulosa"]}

    async def refs(topic, lang):
        return [f"Muallif {i}. Kitob {i}. Toshkent: Nashriyot, 2020. 200 b." for i in range(12)]

    async def opening(content, topic, lang):
        return content

    ai._make_request = fake_request
    ai._generate_document_outline = outline
    ai._generate_references = refs
    ai.add_uzbek_opening = opening
    return ai, calls


async def pages_for(kind, low, high, sections, ratio):
    ai, calls = make_ai(ratio)
    content = await AIService.generate_document_content.__wrapped__(ai, "Sinov", sections, kind, "uz", low, high)
    content.update(language="uz", author_name="Aliyev Jasur")
    svc = DocumentService.__new__(DocumentService)
    svc.documents_dir = tempfile.mkdtemp(); svc.use_icons = True
    make = svc.create_independent_work if kind == "independent_work" else svc.create_referat
    path = await make("Sinov", content, extras=None)
    return len(doc_toc._page_lines(path)) - 2, len(calls)        # titul va reja varag'isiz


async def main():
    print("1) Model so'ralganining 65 foizini yozadi")
    for kind in ("independent_work", "referat"):
        for low, high, sections in ((10, 15, 6), (20, 25, 12), (25, 30, 15)):
            pages, calls = await pages_for(kind, low, high, sections, 0.65)
            check(f"{kind} {low}-{high}: {pages} varaq (kamida {low}), {calls} so'rov",
                  low <= pages <= high, pages)
    print("1b) Mijoz rejasi (savollar soni har xil), model 65 foiz yozadi")
    for questions, low, high in ((3, 25, 30), (6, 20, 25)):
        ai, calls = make_ai(0.65)
        content = await AIService.generate_independent_work_from_plan.__wrapped__(
            ai, "Sinov", [f"Savol {i}" for i in range(questions)], "uz", low, high)
        content.update(language="uz", author_name="Aliyev Jasur")
        svc = DocumentService.__new__(DocumentService)
        svc.documents_dir = tempfile.mkdtemp(); svc.use_icons = True
        path = await svc.create_independent_work("Sinov", content, extras=None)
        pages = len(doc_toc._page_lines(path)) - 2
        check(f"{questions} savol, {low}-{high}: {pages} varaq", low <= pages <= high, pages)
    print("2) Model to'liq yozadi — ortiqcha so'rov yo'q, hajm oshib ketmaydi")
    for low, high, sections in ((10, 15, 6), (25, 30, 15)):
        pages, calls = await pages_for("independent_work", low, high, sections, 1.0)
        check(f"{low}-{high}: {pages} varaq, {calls} so'rov (bo'lim soniga teng)",
              low <= pages <= high and calls == sections, (pages, calls))


asyncio.run(main())
print("\nNATIJA:", "hammasi o'tdi" if not FAILS else f"{len(FAILS)} ta xato: {FAILS}")
sys.exit(1 if FAILS else 0)
