"""Mavzu bo'yicha katalogdan mos 3D modellarni topish (to'lovdan oldin, mavzu yozilishi bilan).

1. AI mavzuni kalit so'zlarga yoyadi (o'zbekcha va inglizcha: joy, davr, buyum, jonzot nomlari).
2. Katalogdagi modellar (serverdagilari va avtomatik yuklab olinadiganlari) nomi va teglari bo'yicha ball
   oladi — eng yaxshi 80 tasi.
3. AI ulardan mavzuga haqiqatan mosini tanlaydi: «asosiy» (mavzuning o'zi), «yordamchi» (shu mavzuni
   ko'rsatishga yaraydigan yaqin buyum) va «ramziy» (mavhum g'oyaning ramzi: iqtisodiyotga Yer shari, tarozi,
   kema) — va mavzuning necha foizini 3D bilan ko'rsatish mumkinligini baholaydi.
4. Daraja: «full» — mavzu 3D ga to'liq mos (to'g'ridan-to'g'ri 3D taqdimot); «partial» — qisman yoki ramziy
   mos (mijozga uch yo'l: to'liq 3D, aralash 3D, 3D'siz); «none» — mos model yo'q.

AI ishlamasa — faqat model nomida mavzuning aniq so'zi borlari olinadi (umumiy «qadimgi», «davri» yetmaydi).
"""
import io
import logging
import os
import re
from typing import Dict, List, Optional, Sequence

from . import ai

log = logging.getLogger(__name__)

CANDIDATES = 80
MAX_PICK = 12
MAX_CHOICES = 20              # aralash rejimda mijoz tanlaydigan modellar (2 ustun × 10)
FULL_COVERAGE = 70            # mavzuning shuncha foizi 3D bilan ko'rsatilsa — to'liq mos
MAX_MB = 15.0                 # bitta modeldan og'iri taqdimotga olinmaydi (Telegram 50 MB chegarasi)
_STOP = {"va", "bilan", "uchun", "haqida", "hamda", "ham", "the", "of", "and", "in", "a", "an", "to", "for",
         "on", "de", "la", "le", "и", "в", "на", "о", "об", "по", "для", "с", "из", "mavzu", "taqdimot",
         "presentation", "тема", "презентация"}
# Mavzuni "ramkalaydigan" umumiy so'zlar: «Dinozavrlar davri», «Qadimgi Misr», «Avtomobil tarixi». Ular ko'p
# model nomida bor (qadimgi it, bronza davri...) — ballda kam vaznli, AI ishlamaganda esa hisobga olinmaydi.
_FRAME = {"qadimgi", "qadimiy", "qadim", "davr", "davri", "davrida", "davrlar", "davrlari", "asr", "asrlar", "asrda",
          "tarix", "tarixi", "tarixiy", "zamon", "zamonaviy", "tur", "turi", "turlari", "tuzilishi", "ahamiyati",
          "rivojlanish", "rivojlanishi", "xususiyatlari", "umumiy", "asosiy", "asoslari", "dunyo", "dunyosi", "olam",
          "olami", "hayot", "hayoti", "madaniyat", "madaniyati", "sivilizatsiya", "sivilizatsiyasi", "yangi", "buyuk",
          "mashhur", "ishlash", "ishlashi", "prinsip", "prinsipi", "prinsiplari", "tamoyili", "ichki", "tashqi",
          "ularning", "uning", "qanday", "nima", "roli", "orni", "tasiri", "oqibatlari", "usullari", "vazifalari",
          "model", "models", "modeli", "modellari", "модель", "модели", "ancient", "old", "history", "historical", "era", "age", "ages", "period", "modern", "type",
          "types", "world", "life", "culture", "civilization", "great", "famous", "new", "introduction", "basics",
          "древний", "древние", "древнего", "история", "истории", "эпоха", "эпохи", "век", "века", "мир",
          "мира", "жизнь", "культура", "цивилизация", "современный", "виды",
          # «Shar va uning qismlari», «Строение клетки», «Structure of the atom» — so'zlar ko'p model kalitida bor
          "qism", "qismi", "qismlari", "nazariya", "nazariyasi", "structure", "structures", "parts", "theory",
          "properties", "строение", "структура", "свойства", "типы", "основы", "теория", "введение", "части"}
_APOS = re.compile(r"[ʻʼ'`‘’]")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _tokens(text: str) -> List[str]:
    return [w for w in _WORD.findall(_APOS.sub("", str(text or "").lower())) if len(w) > 1 and w not in _STOP]


_CYR = re.compile(r"[а-яё]")
_CYR_END = re.compile(r"[аеёиоуыэюяйь]{1,2}$")
# So'z oxiridagi qo'shimchalar: shular bo'lsa so'z o'sha so'zning shakli («molekulasi», «misrlik», «pyramids»);
# boshqa davomi — boshqa so'z («shar» ≠ «sharob», «mars» ≠ «marshallensis», «benz» ≠ «benzol»).
_SUFFIX = re.compile(r"^(lar|ler|ning|ni|ga|ka|qa|da|ta|dan|tan|dagi|dek|lik|li|lig|chi|siz|si|i|in|im|ing|"
                     r"imiz|ingiz|ni|s|es|ed|ing|al|ы|а|и|е|у|ой|ей|ов|ам|ами|ах|ом|ою|ям|ями|ях|ия|ии|ий|ая|ое)")


def _match(word: str, key: str) -> bool:
    """Qo'shimchalarga chidamli moslik: «misrlik» ~ «misr», «pyramids» ~ «pyramid», «воды» ~ «вода»."""
    if word == key:
        return True
    if len(key) < 4 or len(word) < 4:
        return False
    if _CYR.search(key) and _CYR.search(word):       # ruscha kelishik: oxirgi unli almashadi («клетки» ~ «клетка»)
        a, b = _CYR_END.sub("", word), _CYR_END.sub("", key)
        if len(a) >= 3 and len(b) >= 3 and (a == b or (min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a)))):
            return True
    stem = key[:max(4, len(key) - 2)]
    return word.startswith(stem) or key.startswith(word[:max(4, len(word) - 2)])


def _strength(word: str, key: str) -> float:
    """Moslik kuchi: 1 — aynan shu so'z; 0.75 — shu so'zning qo'shimchali shakli; 0.3 — boshlanishi o'xshash
    boshqa so'z («shar» ~ «sharob»); 0 — mos emas. Model nomida aynan so'z bo'lsa u o'xshashlaridan oldin turadi."""
    if word == key:
        return 1.0
    if not _match(word, key):
        return 0.0
    if _CYR.search(word):
        return 0.75
    common = len(os.path.commonprefix([word, key]))
    rests = (word[common:], key[common:])
    return 0.75 if all(not r or _SUFFIX.match(r) for r in rests) else 0.3


EXPAND_SYSTEM = """You help find 3D models for a school/university presentation.
Given a topic (any language), list search keywords that a museum/3D-model catalog would use for objects
that SHOW this topic: concrete places, buildings, artefacts, organisms, machines, instruments, people,
foods — and the general field. Include synonyms and singular nouns. No weapons.
For abstract topics (economics, law, chemistry, mathematics, literature, psychology...) also list concrete
SYMBOLIC objects that can stand for their ideas (economy: globe, scales, coins, bank building, container ship,
truck; law: scales, books, courthouse; literature: old book, typewriter, writer's house, statue).
Return ONLY JSON: {"en": ["15-30 English keywords"], "uz": ["10-20 Uzbek (Latin) keywords"],
"fan": ["1-3 of: tarix, biologiya, geografiya, fizika, kimyo, astronomiya, texnika, informatika, san'at,
arxitektura, musiqa, oshxona, transport, sport, tibbiyot, adabiyot, matematika"],
"kategoriya": ["1-4 names copied EXACTLY from the CATEGORIES list given below that hold models for this topic"],
"bolalar": true or false}
"bolalar" is true ONLY when the topic itself is about children: childhood, parenting, upbringing, babies,
kindergarten, school-age children, toys, games and play, fairy tales for kids. Children's toys and baby items are
kept apart from serious real-world models, so for any other topic (history, medicine, economics...) it is false."""

SELECT_SYSTEM = """You choose real 3D models for a presentation on the given topic.
Candidates are lines "code | Uzbek name | original name | category".
Categories "o'yinchoqlar", "o'yin maydonchasi", "chaqaloq buyumlari", "maktab va sinf", "bolalar xonasi" and
"hayvonchalar" are children's items (toys, baby things, school things): choose them only when the topic itself
is about children; never for a serious real-world topic.
- "asosiy": the model directly shows the topic's subject (the place, artefact, organism, machine, person or
  object the topic is about, or a clear part of it).
- "yordamchi": not the subject itself but a clearly related item a teacher would gladly show in THIS
  presentation (same culture, era, field or process).
- "ramziy": not about the topic, but a clear symbol or metaphor for one of its ideas that a teacher could use
  (globe for the world economy, scales for balance or justice, ship and containers for trade, old book for
  literature).
Never include unrelated models that only share a word, toys, or weapons. Order each list by usefulness.
At most 8 asosiy, 8 yordamchi and 8 ramziy.
Also estimate "coverage": what percent (0-100) of a presentation on this topic can be honestly illustrated
by the asosiy and yordamchi models alone (an abstract topic like inflation is low even with good symbols).
Return ONLY JSON: {"asosiy": ["c3", ...], "yordamchi": ["c9", ...], "ramziy": ["c5", ...], "coverage": 40}"""


# Mavzu bolalar haqidami — AI javobi bo'lmasa shu so'zlar bo'yicha (bolalar modellari faqat shunda taklif qilinadi).
_KIDS = re.compile(r"\b(bola|bolalar|bolalik|bolaning|bolalarni|tarbiya|bog'?cha|chaqaloq|go'dak|o'yinchoq|o'yin|ertak|"
                   r"maktabgacha|boshlang'ich|child|children|kid|kids|baby|babies|toy|toys|kindergarten|parenting|"
                   r"ребен|дет|малыш|игруш|детск|воспитан|школьник)", re.IGNORECASE)


def kids_topic(topic: str) -> bool:
    return bool(_KIDS.search(_APOS.sub("'", str(topic or ""))))


def categories() -> List[str]:
    """Katalogdagi toifalar (kategoriya) — AI shu ro'yxatdan tanlaydi."""
    from services import katalog3d

    return sorted({m["kategoriya"] for m in katalog3d.katalog().values() if m.get("kategoriya")})


def expand(topic: str, language: str = "uz") -> dict:
    user = f"Topic: {topic}\n\nCATEGORIES: {'; '.join(categories())}\n"
    data = ai.call_json(EXPAND_SYSTEM, user, 600, language=language, model=ai.SEARCH_MODEL,
                        where="3D katalog qidiruv", temperature=0.2)
    words = []
    for key in ("en", "uz"):
        words += [str(w) for w in (data.get(key) or []) if isinstance(w, (str, int))]
    fan = [str(f) for f in (data.get("fan") or []) if isinstance(f, str)]
    known = set(categories())
    kategoriya = [str(k) for k in (data.get("kategoriya") or []) if isinstance(k, str) and k in known]
    return {"words": words, "fan": fan, "kategoriya": kategoriya,
            "bolalar": bool(data.get("bolalar")) or kids_topic(topic)}


def score(topic: str, words: Sequence[str], fan: Sequence[str] = (), limit: int = CANDIDATES,
          available: Optional[frozenset] = None, kategoriya: Sequence[str] = (), kids: bool = False) -> List[tuple]:
    """[(ball, id)] — katalog modellarining kalit so'zlarga mosligi (eng yuqorisi birinchi).

    `kids` — mavzu bolalar haqida: bolalar modellari (o'yinchoq, chaqaloq buyumlari...) faqat shunda hisobga olinadi, aks
    holda ular jiddiy (tarix, tibbiyot...) mavzularga aralashib ketadi. `kategoriya` — AI mavzuga mos deb topgan toifalar."""
    from services import katalog3d

    keys = []
    for w in [topic, *words]:
        for t in _tokens(w):
            if t not in keys:
                keys.append(t)
    if not keys:
        return []
    if available is None:
        from . import yukla

        available = yukla.mumkin()           # diskdagilar + avtomatik yuklab olinadiganlar
    have = available
    out = []
    for mid, m in katalog3d.katalog().items():
        if mid not in have or m.get("hajm", 0) > MAX_MB * 1e6:
            continue
        if m.get("tur") == "bolalar" and not kids:
            continue
        name = _tokens(m.get("nom_uz", "") + " " + m.get("nom", ""))
        tags = _tokens(" ".join(m.get("kalit", [])))
        total = 0.0
        for k in keys:
            weight = 0.3 if k in _FRAME else 1.0
            hit = max((_strength(t, k) for t in name), default=0.0)
            if hit:
                total += 3 * weight * hit
            else:
                hit = max((_strength(t, k) for t in tags), default=0.0)
                total += weight * hit
        if total and name:                    # nomi mavzu so'zlaridan iborat model («Kub», «Shar») — sal oldinda
            total += 0.4 * sum(any(_strength(t, k) >= 0.75 for k in keys) for t in name) / len(name)
        if total and m.get("fan") in fan:
            total += 0.5
        if total and m.get("kategoriya") in kategoriya:
            total += 0.7
        if total:
            out.append((total + m.get("sifat", 0) * 0.05, mid))
    out.sort(reverse=True)
    return out[:limit]


def select(topic: str, ids: Sequence[str], language: str = "uz") -> Dict[str, List[str]]:
    from services import katalog3d

    cat = katalog3d.katalog()
    codes = {f"c{i}": mid for i, mid in enumerate(ids)}
    lines = "\n".join(f"{c} | {cat[m]['nom_uz']} | {cat[m]['nom'][:70]} | {cat[m].get('kategoriya') or cat[m]['fan']}"
                      for c, m in codes.items())
    data = ai.call_json(SELECT_SYSTEM, f"Topic: {topic}\n\nCandidates:\n{lines}\n", 500, language=language,
                        model=ai.SELECT_MODEL, where="3D katalog qidiruv", temperature=0.1)
    out: Dict[str, object] = {}
    seen = set()
    for key in ("asosiy", "yordamchi", "ramziy"):
        out[key] = []
        for c in data.get(key) or []:
            mid = codes.get(str(c).strip())
            if mid and mid not in seen:
                seen.add(mid)
                out[key].append(mid)
    try:
        out["coverage"] = max(0, min(100, int(float(data.get("coverage")))))
    except (TypeError, ValueError):
        out["coverage"] = None
    return out


def by_name(topic: str, ids: Sequence[str], limit: int = 6) -> List[str]:
    """AIsiz tanlov (ehtiyotkor): model nomida mavzuning aniq so'zlari bor — 1-2 so'zli mavzuda hammasi,
    uzunida kamida ikkitasi («Qadimgi Misr» → misr; «qadimgi» yetmaydi; «Samarqand me'morchiligi» uchun
    London bezagi olinmaydi). Ko'proq so'zi mos kelgani birinchi."""
    from services import katalog3d

    cat = katalog3d.katalog()
    keys = [k for k in dict.fromkeys(_tokens(topic)) if k not in _FRAME]
    need = min(len(keys), 2)
    found = []
    for order, mid in enumerate(ids):
        name = _tokens(cat[mid].get("nom_uz", "") + " " + cat[mid].get("nom", ""))
        hits = sum(any(_match(t, k) for t in name) for k in keys)
        if keys and hits >= need:
            found.append((-hits, order, mid))
    return [mid for *_, mid in sorted(found)[:limit]]


def top(topic: str, language: str = "uz") -> dict:
    """Mavzu tekshiruvi: {level, ok, ids, choices, asosiy, coverage, checked}.

    level — "full" (to'g'ridan-to'g'ri 3D), "partial" (mijozga uch yo'l), "none". ids — avtomatik tanlov
    (muhimi birinchi), choices — aralash rejimda mijoz tanlaydigan modellar (≤ 20)."""
    try:
        exp = expand(topic, language)
    except Exception as exc:                          # noqa: BLE001
        log.warning("3D katalog: kalit so'zlar olinmadi (%s) — faqat mavzu so'zlari", exc)
        exp = {"words": [], "fan": [], "kategoriya": [], "bolalar": kids_topic(topic)}
    ranked = score(topic, exp["words"], exp["fan"], kategoriya=exp.get("kategoriya", ()),
                   kids=bool(exp.get("bolalar")) or kids_topic(topic))
    if not ranked:
        return _result("none", [], [], [], None, True)
    try:
        picked = select(topic, [mid for _, mid in ranked], language)
    except Exception as exc:                          # noqa: BLE001
        log.warning("3D katalog: AI tanlovi o'tmadi (%s) — nom bo'yicha", exc)
        strong = by_name(topic, [mid for _, mid in ranked])
        level = "full" if len(strong) >= 3 else "partial" if strong else "none"
        return _result(level, strong, strong, strong, None, False, direct=strong)
    asosiy, yordamchi, ramziy = picked["asosiy"], picked["yordamchi"], picked["ramziy"]
    coverage = picked.get("coverage")
    direct = asosiy + yordamchi
    if coverage is None:                              # eski javob shakli — avvalgi qoida
        full = len(asosiy) >= 1 or len(yordamchi) >= 3
    else:
        full = coverage >= FULL_COVERAGE and len(asosiy) >= 1 and len(direct) >= 3
    choices = (direct + ramziy)[:MAX_CHOICES]
    level = "full" if full else "partial" if len(choices) >= 2 else "none"
    log.info("3D katalog: «%s» — %d nomzod, %d asosiy, %d yordamchi, %d ramziy, qamrov %s%% → %s", topic,
             len(ranked), len(asosiy), len(yordamchi), len(ramziy), coverage, level)
    return _result(level, (direct + ramziy)[:MAX_PICK], choices, asosiy, coverage, True, direct=direct)


def _result(level: str, ids, choices, asosiy, coverage, checked: bool, direct=()) -> dict:
    """`direct` — mavzuni bevosita ko'rsatadigan modellar (asosiy + yordamchi, ramziysiz): sayt qarori uchun."""
    ok = level != "none"
    return {"level": level, "ok": ok, "ids": list(ids) if ok else [], "choices": list(choices) if ok else [],
            "asosiy": list(asosiy) if ok else [], "direct": list(direct) if ok else [], "coverage": coverage,
            "checked": checked}


def collage(ids: Sequence[str], language: str = "uz", limit: int = 8, numbered: bool = False) -> Optional[bytes]:
    """Topilgan modellar rasmi (mijozga to'lovdan oldin ko'rsatiladi): 4 ustunli to'r, ostida nomi
    (`numbered` — tanlash tugmalaridagi raqam bilan)."""
    from PIL import Image, ImageDraw, ImageFont

    from services import katalog3d

    cat = katalog3d.katalog()
    items = [(k, i, katalog3d.preview_yoli(i)) for k, i in enumerate(ids[:limit])]
    items = [(k, i, p) for k, i, p in items if p]
    if not items:
        return None
    cols = min(4, len(items))
    rows = (len(items) + cols - 1) // cols
    cell, label = 300, 46
    sheet = Image.new("RGB", (cols * cell, rows * (cell + label)), (242, 242, 240))
    draw = ImageDraw.Draw(sheet)
    font = None
    for name in ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "arial.ttf"):
        try:
            font = ImageFont.truetype(name, 17)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    for pos, (k, mid, path) in enumerate(items):
        x, y = (pos % cols) * cell, (pos // cols) * (cell + label)
        with Image.open(path) as im:                      # nisbati saqlanadi: model cho'zilmaydi va kesilmaydi
            im = im.convert("RGB")
            im.thumbnail((cell, cell), Image.LANCZOS)
            sheet.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
        name = cat[mid]["nom_uz"] if language in ("uz", "uz_cyrl", "kk") else cat[mid]["nom"]
        if numbered:
            name = f"{k + 1}. {name}"
        name = name if len(name) <= 30 else name[:29] + "…"
        draw.text((x + 10, y + cell + 12), name, fill=(40, 40, 46), font=font)
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=85)
    return buf.getvalue()
