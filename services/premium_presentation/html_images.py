"""Slayddagi fotosurat o'rinlarini to'ldiradi: avval internetdan haqiqiy
foto (Brave, `services/photo_search.py`), topilmasa Together chizadi.

AI slaydni HTML qilib chizadi va rasm kerak joyga shunchaki belgi
qo'yadi:

    <img data-prompt="wide documentary photograph of ..." class="photo">

Bu modul o'sha belgilarni topadi, har biri uchun rasm yaratadi va uni
HTML ichiga to'g'ridan-to'g'ri joylaydi (data URI). Brauzer rasmni
o'zining CSS qoidalari bilan (object-fit, border-radius) joylashtiradi,
chizuvchi esa uni shundayligicha PowerPointga o'tkazadi.

Ikonkalar boshqacha ishlaydi: ular `assets/icons/` da tayyor turadi,
faqat slayd rangiga bo'yaladi. Shuning uchun ular tekin, tez va har
safar bir xil sifatda chiqadi.

Rasm yoki ikonka chiqmasa, `<img>` o'rniga o'sha o'lchamdagi rangli
blok qoladi — slaydda teshik ochilmaydi va joylashuv buzilmaydi.
"""

import asyncio
import base64
import html
import logging
import mimetypes
import os
import re
from typing import Callable, List, Optional, Tuple

log = logging.getLogger("html_images")

# Taqdimotda nechta fotosurat bo'lishi. Pastki chegara mijoz so'ragani —
# rasmsiz taqdimot quruq ko'rinadi; yuqorisi narx va vaqt uchun.
MIN_PHOTOS = 3
MAX_PHOTOS = 10


def photo_limit(slide_count: int, volume: str = "kop") -> int:
    """Bitta taqdimotda chizdiriladigan rasmlar chegarasi: kvota (`deck_logic.photo_quota`) va ozgina zaxira.

    `slide_count` — mijoz tanlagan son (muqova va reja bunga kirmaydi). Kam matnli taqdimotda rasm ko'p:
    30 slaydda 18 tagacha, shuning uchun eski qat'iy 10 ta chegarasi kvotaga qarab kengayadi.
    """
    from . import deck_logic

    return max(MAX_PHOTOS, deck_logic.photo_quota(int(slide_count or 0) + 2, volume) + 2)

_IMG_TAG = re.compile(r"<img\b[^>]*\bdata-prompt\s*=\s*([\"'])(.*?)\1[^>]*>",
                      re.IGNORECASE | re.DOTALL)
_ICON_TAG = re.compile(r"<img\b[^>]*\bdata-icon\s*=\s*([\"'])(.*?)\1[^>]*>",
                       re.IGNORECASE | re.DOTALL)
_ICON_COLOUR = re.compile(r"\bdata-icon-color\s*=\s*([\"'])(.*?)\1",
                          re.IGNORECASE)
# Har qanday <img>. Model ba'zan `data-prompt` o'rniga oddiy
# `<img src="..." alt="...">` yozadi; unday rasm hech qachon
# to'ldirilmaydi va brauzer uning o'rniga "buzuq rasm" belgisini
# alt matni bilan chizadi. Slaydda u ingichka chiziq bo'lib qoladi.
_ANY_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE | re.DOTALL)
_HAS_DATA_SRC = re.compile(r"\bsrc\s*=\s*([\"'])\s*data:", re.IGNORECASE)
_ALT = re.compile(r"\balt\s*=\s*([\"'])(.*?)\1", re.IGNORECASE | re.DOTALL)
_CLASS = re.compile(r"\bclass\s*=\s*([\"'])(.*?)\1", re.IGNORECASE | re.DOTALL)
_STYLE = re.compile(r"\bstyle\s*=\s*([\"'])(.*?)\1", re.IGNORECASE | re.DOTALL)


def normalize(pages: List[str]) -> List[str]:
    """Belgilanmagan `<img>` larni rasm so'roviga aylantiradi.

    Promptda `data-prompt` yozish aytilgan, lekin model uni ba'zan
    unutib, oddiy `<img src="..." alt="Laboratoriya">` yozadi. Bunday
    rasm to'ldirilmaydi va slaydda buzuq rasm belgisi bo'lib qoladi.
    Shunday `<img>` ning `alt` matni tavsif sifatida ishlatiladi.
    """
    result = []
    for page in pages:
        def fix(match):
            tag = match.group(0)
            if ("data-prompt" in tag.lower() or "data-icon" in tag.lower()
                    or _HAS_DATA_SRC.search(tag)):
                return tag
            alt = _ALT.search(tag)
            text = alt.group(2).strip() if alt else ""
            if not text:
                return tag
            # `src` ni olib tashlaymiz: u yaroqsiz, brauzer uni yuklay
            # olmaydi va rasm buzuq bo'lib chiqadi.
            cleaned = re.sub(r"\bsrc\s*=\s*([\"'])(.*?)\1", "", tag,
                             flags=re.IGNORECASE | re.DOTALL)
            return cleaned.replace("<img", f'<img data-prompt="{text}"', 1)

        result.append(_ANY_IMG.sub(fix, page))
    return result


def sweep(pages: List[str], theme) -> List[str]:
    """To'ldirilmay qolgan `<img>` larni rangli blokka almashtiradi.

    Chegaradan oshgan yoki xato tufayli chiqmagan rasm slaydda buzuq
    belgi bo'lib turmasin — uning o'rnida toza rangli maydon qolsin.
    """
    result = []
    for page in pages:
        def fix(match):
            tag = match.group(0)
            if _HAS_DATA_SRC.search(tag):
                return tag
            return _placeholder(tag, theme.accent_soft)

        result.append(_ANY_IMG.sub(fix, page))
    return result


def requests_in(html: str) -> List[str]:
    """Shu slaydda so'ralgan rasm tavsiflari."""
    return [match.group(2).strip() for match in _IMG_TAG.finditer(html)
            if match.group(2).strip()]


def count_requests(pages: List[str]) -> int:
    return sum(len(requests_in(page)) for page in pages)


def _data_uri(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        log.warning("Rasm o'qilmadi (%s): %s", path, exc)
        return None
    kind = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{kind};base64," + base64.b64encode(raw).decode("ascii")


def _placeholder(tag: str, fill: str) -> str:
    """Rasm chiqmasa — o'sha o'lchamdagi rangli blok.

    `<img>` ni shunchaki o'chirib tashlasak, slaydning joylashuvi
    buziladi: yonidagi bloklar surilib ketadi.
    """
    classes = _CLASS.search(tag)
    style = _STYLE.search(tag)
    parts = []
    if classes:
        parts.append(f'class="{classes.group(2)}"')
    extra = style.group(2).rstrip("; ") + "; " if style else ""
    parts.append(f'style="{extra}background:#{fill}"')
    return "<div " + " ".join(parts) + "></div>"


def apply_icons(pages: List[str], theme) -> Tuple[List[str], int]:
    """Ikonka belgilarini tayyor ikonkalarga almashtiradi.

    `assets/icons/` da 142 ta bir rangli siluet turadi. Ular mavzuga
    qarab tanlanadi va slaydning rangiga bo'yaladi — rasm chizdirish
    shart emas, ya'ni pul ham, kutish ham yo'q. Eski taqdimot tizimida
    aynan shular ishlatilardi va chiroyli chiqardi.
    """
    try:
        from . import icon_render
    except Exception as exc:
        log.warning("Ikonka moduli mavjud emas: %s", exc)
        return pages, 0

    used = set()
    placed = 0
    result = []

    for page in pages:
        def swap(match):
            nonlocal placed
            tag, name = match.group(0), match.group(2).strip()
            # Ikonkasi allaqachon qo'yilgan bo'lsa tegilmaydi: slayd
            # qayta chizilganda bu ikkinchi marta chaqiriladi.
            if _HAS_DATA_SRC.search(tag):
                return tag
            colour = _ICON_COLOUR.search(tag)
            tint = (colour.group(2) if colour else theme.accent).lstrip("#")

            path = icon_render.resolve(name, used=used)
            if not path:
                return _placeholder(tag, theme.accent_soft)
            painted = icon_render.tinted(path, tint) or path
            uri = _data_uri(painted)
            if not uri:
                return _placeholder(tag, theme.accent_soft)
            placed += 1
            return tag.replace("<img", f'<img src="{uri}"', 1)

        result.append(_ICON_TAG.sub(swap, page))

    log.info("Ikonkalar qo'yildi: %d ta", placed)
    return result, placed


async def illustrate(pages: List[str], theme, topic: str = "",
                     limit: int = MAX_PHOTOS,
                     progress_cb: Optional[Callable] = None) -> Tuple[List[str], int]:
    """Rasm o'rinlarini to'ldiradi. (slaydlar, chiqqan rasmlar soni)."""
    wanted: List[Tuple[int, str]] = []
    for index, page in enumerate(pages):
        for prompt in requests_in(page):
            wanted.append((index, prompt))

    if not wanted:
        log.info("Slaydlarda rasm so'ralmagan")
        return pages, 0

    # Chegaradan oshgani oddiy blok bo'lib qoladi: birinchi so'ralganlari
    # muhimroq (muqova va boshlang'ich slaydlar).
    wanted = wanted[:max(1, int(limit))]

    try:
        from services.together_service import get_together_service

        together = get_together_service()
    except Exception as exc:
        log.error("Together xizmati mavjud emas: %s", exc)
        together = None

    made = {}
    for number, (index, prompt) in enumerate(wanted, 1):
        if progress_cb:
            try:
                progress_cb(number - 1, len(wanted))
            except Exception:
                pass
        if together is None:
            continue
        try:
            path = await together.generate_image(prompt, aspect_ratio="16:9",
                                                 target="premium")
        except Exception as exc:
            log.warning("Rasm chizilmadi (%s): %s", prompt[:50], exc)
            path = None
        if not path or not os.path.exists(path):
            continue
        uri = _data_uri(path)
        try:
            os.remove(path)
        except OSError:
            pass
        if uri:
            made[(index, prompt)] = uri

    filled = 0
    result = []
    for index, page in enumerate(pages):
        def swap(match):
            nonlocal filled
            tag, prompt = match.group(0), match.group(2).strip()
            uri = made.get((index, prompt))
            if not uri:
                return _placeholder(tag, theme.accent_soft)
            filled += 1
            return tag.replace("<img", f'<img src="{uri}"', 1)

        result.append(_IMG_TAG.sub(swap, page))

    log.info("Fotosuratlar: %d ta so'ralgan, %d tasi chiqdi",
             len(wanted), filled)
    return result, filled


# ─────────────────────────────────────────── matn va rasm bloki

# `<div class="rasm" data-prompt="...">` — model rasm so'ragan joy.
# Ichida rasm chiqmasa turadigan qo'shimcha matn bor, shuning uchun
# rasm chiqmasa hech narsa qilinmaydi: matn o'z joyida qoladi.
_RASM_OPEN = re.compile(
    r'<div\b[^>]*\bclass\s*=\s*(["\'])[^"\']*(?<![-\w])rasm(?![-\w])'
    r'[^"\']*\1[^>]*>', re.IGNORECASE)
_DIV = re.compile(r"<div\b[^>]*>|</div\s*>", re.IGNORECASE)
_PROMPT = re.compile(r"\bdata-prompt\s*=\s*([\"'])(.*?)\1",
                     re.IGNORECASE | re.DOTALL)


def photos_enabled() -> bool:
    """Rasm chizdirish yoqilganmi.

    Rasm API kaliti bo'lsa — yoqilgan. Hisobda mablag' tugasa uni
    `PREMIUM_PHOTOS=0` bilan o'chirish mumkin: har so'rov bekorga vaqt
    olmasin. O'chiq bo'lsa rasm o'rnida qo'shimcha matn turadi.
    """
    flag = os.getenv("PREMIUM_PHOTOS", "").strip().lower()
    if flag in ("0", "false", "no", "off", "yo'q"):
        return False
    if flag in ("1", "true", "yes", "on", "ha"):
        return True
    from services import sub_bots
    return bool(sub_bots.key("together") or os.getenv("TOGETHER_API_KEY")
                or sub_bots.key("openrouter") or os.getenv("AI_INTEGRATIONS_OPENROUTER_API_KEY")
                or os.getenv("OPENROUTER_API_KEY"))


def photo_blocks(page: str) -> List[Tuple[int, int, str]]:
    """Sahifadagi rasm bloklari: (boshi, oxiri, inglizcha tavsif)."""
    found = []
    for opening in _RASM_OPEN.finditer(page):
        prompt = _PROMPT.search(opening.group(0))
        if not prompt or not prompt.group(2).strip():
            continue
        depth = 1
        for tag in _DIV.finditer(page, opening.end()):
            depth += -1 if tag.group(0).startswith("</") else 1
            if depth == 0:
                found.append((opening.start(), tag.end(),
                              prompt.group(2).strip()))
                break
    return found


# Rasm faqat oddiy realistik fotosurat bo'lsin: diagramma, sxema va
# infografika emas. Arzon model "diagram" so'zini ko'rsa yozuvli chizma
# chizadi, shuning uchun bunday so'zlar tavsifdan olib tashlanadi.
# Ro'yxat ataylab qisqa: "map", "table", "poster" kabi oddiy so'zlar
# real fotoda ham bo'ladi — ularni olib tashlash tavsifni buzadi.
#
# Yozuv taqiqini `TogetherService._render` o'zi qo'shadi; bu yerda
# qo'shilsa taqiq ikki marta, uzun va buzilgan holda chiqadi — rasm
# bo'sh yoki g'alati bo'lib qoladi.
_DIAGRAM_WORDS = re.compile(
    r"\b(?:diagrams?|infographics?|charts?|graphs?|schemes?|schematics?|"
    r"flow\s?charts?|mind\s?maps?|blueprints?|formulas?|equations?|"
    r"labell?ed|annotated)\b", re.IGNORECASE)

# Tavsif tozalangach deyarli hech narsa qolmasa — umumiy sahna.
_FALLBACK_SCENE = "one person thinking quietly by a bright window in a calm modern room"


def _unphotographable(text: str) -> bool:
    """Tavsifning fotosi bo'lmaydi (diagramma, sxema so'ralgan) yoki deyarli bo'sh."""
    return bool(_DIAGRAM_WORDS.search(text)) or len(re.findall(r"[A-Za-z]{3,}", text)) < 3


# Chizmasi a'zoning o'zi bo'la oladigan so'zlar (grafik/formula emas): bular «illustration» ga almashadi.
_SHAPE_WORDS = re.compile(r"\b(?:diagrams?|schemes?|schematics?|infographics?|blueprints?)\b", re.IGNORECASE)
_LABEL_WORDS = re.compile(r"\b(?:labell?ed|annotated|with\s+(?:labels|annotations|captions)|"
                          r"showing\s+labels)\b", re.IGNORECASE)
_DATA_WORDS = re.compile(r"\b(?:charts?|graphs?|flow\s?charts?|mind\s?maps?|formulas?|equations?)\b",
                         re.IGNORECASE)
_BIOLOGY = {"cell", "blood", "gland", "vessel", "virus", "bacterium", "dna", "neuron", "tissue", "organ",
            "anatomy", "anatomical", "chromosome", "embryo", "fetus"}


def _anatomical(text: str) -> bool:
    """Tavsif odam tanasi a'zosi, hujayra yoki boshqa biologik tuzilma haqida (grafik emas)."""
    if _DATA_WORDS.search(text):
        return False
    try:
        from services.medlib import match
    except Exception:                                   # noqa: BLE001 — modul bo'lmasa oddiy yo'l
        return False
    ws = set(match.words(text))
    return bool(ws & (match.ORGANS | set(match.PARENT) | _BIOLOGY))


def _as_illustration(text: str) -> str:
    """«a labeled diagram of the heart chambers» → «a clean illustration of the heart chambers, without text»."""
    out = _LABEL_WORDS.sub(" ", text)
    out = _SHAPE_WORDS.sub("illustration", out)
    out = re.sub(r"\b(illustration)(?:\s+\1)+\b", r"\1", out, flags=re.IGNORECASE)
    out = re.sub(r"\b[Aa]n?\s+illustration\b", "a clean illustration", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;.")
    if "illustration" not in out.lower():
        out = f"clean illustration of {out}"
    return f"{out}, without any text or labels"


def photo_prompt(prompt: str, spare: str = "") -> str:
    """Rasm tavsifini oddiy realistik fotosuratga yo'naltiradi (yumshoq).

    `spare` — shu taqdimotning boshqa slaydidagi yaroqli tavsif: fotosi bo'lmaydigan tavsif o'rniga shu mavzudagi
    sahna chiziladi. Ilgari har qanday mavzuda umumiy «zamonaviy ofisdagi odamlar» chizilardi — XIX asr
    iqtisodchilari haqidagi taqdimotga ham."""
    text = re.sub(r"\s{2,}", " ", prompt or "").strip(" ,;.")
    # Anatomiya/biologiya: «labeled diagram of the heart chambers» — a'zoning o'zi chiziladi (yozuvsiz
    # illyustratsiya). Ilgari bunday tavsif «chizib bo'lmaydi» deb boshqa slaydning sahnasi bilan
    # almashtirilardi: «To'rt kamera va klapanlar» slaydiga yugurayotgan odam tushardi.
    if _unphotographable(text) and _anatomical(text):
        drawn = _as_illustration(text)
        if not _unphotographable(drawn):
            return drawn
    # Diagramma so'ralgan tavsifning bir qismini olib tashlash uni
    # buzadi ("an of a pyramid"); fotosi bo'lmaydigan narsa o'rniga
    # mavzudagi boshqa sahna (bo'lmasa — umumiy sahna) chiziladi.
    if _unphotographable(text):
        spare = re.sub(r"\s{2,}", " ", spare or "").strip(" ,;.")
        text = f"{spare}, another angle, different composition" if spare and not _unphotographable(spare) \
            else _FALLBACK_SCENE
    # Uslub (fotosurat yoki chizma) bu yerda qo'shilmaydi: taqdimotning yagona uslubi rasm chizilishidan oldin
    # mavzudan qo'yiladi (`image_prompt_rules.polish`).
    return text


def _take_uri(path: Optional[str]) -> Optional[str]:
    """Rasm faylini data URI ga aylantirib, faylni o'chiradi."""
    if not path or not os.path.exists(path):
        return None
    uri = _data_uri(path)
    try:
        os.remove(path)
    except OSError:
        pass
    return uri


def _photo_position(path: Optional[str], box_ratio: float) -> str:
    if not path:
        return "50% 50%"
    try:
        from services import photo_search

        return photo_search.object_position(path, box_ratio)
    except Exception as exc:
        log.warning("Rasm fokus joyi aniqlanmadi: %s", exc)
        return "50% 50%"


_HEADING = re.compile(r"<h[1-3]\b[^>]*>(.*?)</h[1-3]\s*>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def slide_heading(page: str) -> str:
    """Slayd sarlavhasi (birinchi h1–h3 matni)."""
    match = _HEADING.search(page or "")
    if not match:
        return ""
    return re.sub(r"\s+", " ", _TAG.sub(" ", match.group(1))).strip()[:120]


async def _search_photos(topic: str, slots: List[str], find=None, formulas: bool = False) -> List[Optional[str]]:
    """Avval internetdan (Brave) haqiqiy foto: topilmagan slot — None."""
    empty: List[Optional[str]] = [None] * len(slots)
    if not slots or not topic:
        return empty
    try:
        if find is None:
            from services import photo_search

            if not photo_search.enabled():
                return empty
            found = list(await photo_search.find_photos(topic, slots, formulas=formulas))
        else:
            found = list(await find(topic, slots))
        return (found + empty)[:len(slots)]
    except Exception as exc:
        log.warning("Internetdan rasm qidirilmadi: %s", exc)
        return empty


def _together_generate(aspect: str = "4:3", topic: str = ""):
    """Together bilan chizuvchi funksiya yoki None (o'chiq/kalit yo'q). `topic` — taqdimot uslubi shundan."""
    if not photos_enabled():
        return None
    try:
        from services.together_service import get_together_service

        together = get_together_service()
    except Exception as exc:
        log.error("Together xizmati mavjud emas: %s", exc)
        return None

    async def generate(prompt):
        return await together.generate_image(prompt, aspect_ratio=aspect, target="premium", topic=topic)

    return generate


_LIB_KEY = re.compile(r'\bdata-lib\s*=\s*(["\'])(.*?)\1', re.IGNORECASE)


def pinned_key(page: str, start: int) -> str:
    """Rejada shu rasm blokiga biriktirilgan kutubxona rasmi kaliti (`data-lib`) yoki ""."""
    opening = page[start:page.find(">", start) + 1]
    match = _LIB_KEY.search(opening)
    return html.unescape(match.group(2)).strip() if match else ""


async def _library_photos(topic: str, pages: List[str], wanted, library=None,
                          pinned=None) -> Tuple[List[Optional[dict]], bool]:
    """Tibbiy taqdimot uchun kutubxonadan rasmlar: (har slotga {path, credit, license} yoki None, kutubxona
    ishladimi).

    1) Rejada biriktirilgan rasm (`data-lib`) — aynan o'sha (`pinned(key)`).
    2) Biriktirilmagan blok — qidiruv (`library(topic, slots)`), faqat tavsifning O'ZI a'zo/tuzilma haqida
       bo'lsa: «yugurayotgan odam» tavsifli slaydga mavzu nomi tufayli yurak to'qimasi qo'yilmasin.
    """
    empty: List[Optional[dict]] = [None] * len(wanted)
    keys = [pinned_key(pages[item[0]], item[1]) for item in wanted]
    slots = [{"prompt": item[3], "heading": slide_heading(pages[item[0]])} for item in wanted]
    try:
        if library is None:
            from services import medlib, web_archive

            if not web_archive.enabled():
                return empty, False
            if not any(keys) and not medlib.is_medical_deck(topic, [s["prompt"] for s in slots]):
                return empty, False
            library, pinned = medlib.find, pinned or medlib.by_key
        found: List[Optional[dict]] = list(empty)
        for k, key in enumerate(keys):
            if key and pinned is not None:
                try:
                    found[k] = await pinned(key)
                except Exception as exc:                # noqa: BLE001
                    log.warning("Biriktirilgan rasm olinmadi (%s): %s", key, exc)
        ask = [k for k in range(len(wanted)) if not found[k] and _anatomical(wanted[k][3] or "")]
        if ask:
            taken = {hit.get("key") for hit in found if hit}
            hits = list(await library(topic, [slots[k] for k in ask]))
            for k, hit in zip(ask, hits):
                if hit and hit.get("key") not in taken:
                    found[k] = hit
                    taken.add(hit.get("key"))
        return (found + empty)[:len(wanted)], True
    except Exception as exc:
        log.warning("Tibbiy kutubxonadan rasm olinmadi: %s", exc)
        return empty, False


async def _library_spares(topic: str, used: set, count: int, pinned=None, spare=None) -> List[dict]:
    """Oxirgi chora: mavzudagi hali ishlatilmagan kutubxona rasmlari (ko'pi bilan `count`).

    Aniq anatomiyani AI chizmaydi (kamera, tomir joyi xato chiqadi) — internetdan ham topilmasa, shu
    mavzuning boshqa aniq rasmi qo'yiladi, rasm joyi bo'sh qolmaydi."""
    if count <= 0:
        return []
    try:
        if spare is None or pinned is None:
            from services import medlib

            spare = spare or (lambda t: [p["key"] for p in medlib.topic_pictures(t, 30)])
            pinned = pinned or medlib.by_key
        keys = [k for k in await asyncio.to_thread(spare, topic) if k not in used]
        out = []
        for key in keys:
            if len(out) >= count:
                break
            hit = await pinned(key)
            if hit:
                out.append(hit)
        return out
    except Exception as exc:                            # noqa: BLE001
        log.warning("Kutubxonadan zaxira rasm olinmadi: %s", exc)
        return []


def _credit_text(hit: dict) -> str:
    """Rasm muallifi qatori: «Servier Medical Art · CC BY 4.0» (litsenziya muallifni ko'rsatishni talab qiladi)."""
    return " · ".join(part for part in (hit.get("credit") or "", hit.get("license") or "") if part)


_BODY_OPEN = re.compile(r'<div\b[^>]*\bclass\s*=\s*(["\'])(?:[^"\']*\s)?body(?:\s[^"\']*)?\1[^>]*>', re.IGNORECASE)


def with_credit(page: str, text: str) -> str:
    """Slayd pastiga kichik manba qatori (`.foot`) — `.body` oxiriga, u topilmasa `</section>` oldiga."""
    if not text or html.escape(text) in page:
        return page
    line = f'<p class="foot rasm-manba">{html.escape(text)}</p>'
    opening = None
    for opening in _BODY_OPEN.finditer(page):
        pass                                            # oxirgi slaydning `.body` si
    if opening:
        depth = 1
        for tag in _DIV.finditer(page, opening.end()):
            depth += -1 if tag.group(0).startswith("</") else 1
            if depth == 0:
                return page[:tag.start()] + line + page[tag.start():]
    cut = page.lower().rfind("</section>")
    if cut < 0:
        return page + line
    return page[:cut] + line + page[cut:]


# Rasm manbasi (mijoz tanlaydi): "web" — doim avval internetdagi haqiqiy foto (topilmaganini AI chizadi:
# rasm bloki bo'sh qolmaydi), "ai" — hammasini AI chizadi (internetga qaralmaydi), "mix" — avval internet,
# topilmasa AI (sukut); mavhum/futuristik mavzuda esa AI birinchi (`photo_search.prefer_ai`).
PHOTO_SOURCES = ("mix", "web", "ai")


def _source(value: str) -> str:
    return value if value in PHOTO_SOURCES else "mix"


async def fill_photos(pages: List[str], limit: int = MAX_PHOTOS,
                      generate=None, topic: str = "", find=None, formulas: bool = False,
                      source: str = "mix", library=None, pinned=None, spare=None) -> Tuple[List[str], int]:
    """Rasm bloklariga rasm qo'yadi. (slaydlar, qo'yilgan rasmlar soni).

    `topic` berilsa avval internetdan haqiqiy foto qidiriladi (mavzuga bitta
    Brave so'rovi); topilmagan blokka rasm AI bilan chiziladi. Rasm chiqmagan
    blok tegilmaydi — unda qo'shimcha matn qoladi.
    """
    wanted = []
    for index, page in enumerate(pages):
        for start, end, prompt in photo_blocks(page):
            wanted.append((index, start, end, prompt))
    # Kutubxona rasmi biriktirilgan bloklar (tibbiy reja) chegaradan tashqarida qolmaydi: ular bepul va slayd
    # matni aynan shu rasm haqida yozilgan.
    room = max(0, int(limit))
    pinned_count = sum(1 for item in wanted if pinned_key(pages[item[0]], item[1]))
    kept, free = [], max(0, room - pinned_count)
    for item in wanted:
        if pinned_key(pages[item[0]], item[1]):
            kept.append(item)
        elif free > 0:
            kept.append(item)
            free -= 1
    wanted = kept

    source = _source(source)
    searched: List[Optional[str]] = [None] * len(wanted)
    ai_first = False
    if source == "mix":
        try:
            from services import photo_search

            ai_first = photo_search.prefer_ai(topic)
        except Exception as exc:
            log.warning("Mavzu uchun rasm strategiyasi aniqlanmadi: %s", exc)
    # Tibbiy mavzu: avval o'z kutubxonamizdagi aniq tibbiy chizma (Servier Medical Art); topilmagan slot —
    # odatdagi yo'l (internet → AI).
    credits: List[str] = [""] * len(wanted)
    medical = False
    used_keys: set = set()
    if source != "ai" and wanted:
        found_lib, medical = await _library_photos(topic, pages, wanted, library, pinned)
        for k, hit in enumerate(found_lib):
            if hit:
                searched[k], credits[k] = hit["path"], _credit_text(hit)
                used_keys.add(hit.get("key"))
    rest = [k for k in range(len(wanted)) if not searched[k]]
    if rest and topic and source != "ai" and not ai_first and (find is not None or generate is None):
        slots = []
        for k in rest:
            index, prompt = wanted[k][0], wanted[k][3]
            heading = slide_heading(pages[index])
            slots.append(f"{heading} — {prompt}" if heading else prompt)
        for k, path in zip(rest, await _search_photos(topic, slots, find, formulas)):
            searched[k] = path
    # Tibbiy taqdimot: aniq anatomiya (a'zo, tuzilma) AI ga chizdirilmaydi — topilmagan bunday blokka
    # mavzudagi boshqa kutubxona rasmi qo'yiladi; AI faqat sahnalar uchun (shifokor, bemor, sport).
    no_ai: set = set()
    if medical:
        exact = [k for k in range(len(wanted)) if not searched[k] and _anatomical(wanted[k][3] or "")]
        for k, hit in zip(exact, await _library_spares(topic, used_keys, len(exact), pinned, spare)):
            searched[k], credits[k] = hit["path"], _credit_text(hit)
            used_keys.add(hit.get("key"))
        no_ai = {k for k in exact if not searched[k]}

    # Rasm albatta bo'lishi shart: internetdan topilmasa har qanday rejimda AI chizadi.
    if generate is None:
        generate = _together_generate("4:3", topic)
    searched_web = bool(topic) and source != "ai" and not ai_first

    # Rasmlar bir vaqtda chizdiriladi: ketma-ket bo'lsa har biri
    # bir daqiqagacha kutadi va taqdimot juda sekinlashadi.
    gate = asyncio.Semaphore(3)
    usable = [item[3] for item in wanted if not _unphotographable(item[3] or "")]
    spares = {id(item): usable[k % len(usable)] for k, item in enumerate(wanted)} if usable else {}

    async def one(prompt, found, spare="", skip_ai=False):
        if found:
            position = _photo_position(found, 0.78)
            return _take_uri(found), position
        if generate is None or skip_ai:
            return None, "50% 50%"
        path = None
        async with gate:
            for attempt in (1, 2):
                try:
                    path = await generate(photo_prompt(prompt, spare))
                except Exception as exc:
                    log.warning("Rasm chizilmadi (%s, %d-urinish): %s", prompt[:50], attempt, exc)
                    path = None
                if path:
                    break
        if not path and not searched_web and source != "ai":
            # AI chiza olmadi va internetdan hali qidirilmagan — oxirgi chora sifatida Brave.
            path = (await _search_photos(topic, [prompt], find, formulas))[0]
        if not path:
            return None, "50% 50%"
        position = _photo_position(path, 0.78)
        return _take_uri(path), position

    photos = await asyncio.gather(*(one(item[3], found, spares.get(id(item), ""), k in no_ai)
                                    for k, (item, found) in enumerate(zip(wanted, searched))))
    result, placed, tried = list(pages), 0, len(wanted)
    page_credits: dict = {}
    # Oxiridan boshlab almashtiriladi — oldingi o'rinlar siljimaydi.
    for (index, start, end, prompt), uri, credit in sorted(
            zip(wanted, photos, credits), key=lambda triple: (triple[0][0], -triple[0][1])):
        uri, position = uri
        if not uri:
            continue
        page = result[index]
        # Aniq fanda formula/grafikli rasm kesilmaydi: "Form of a Quadratic Equation" yozuvi chetidan
        # "rm of a Quadratic..." bo'lib qolardi — butunligicha sig'diriladi. Kutubxonadagi tibbiy chizma ham
        # kesilmaydi (a'zoning bir qismi qirqilib qolmasin).
        fit = " fit" if formulas or credit else ""
        result[index] = (page[:start] + '<div class="rasm photo-in"><img '
                         f'class="photo{fit}" src="{uri}" alt="" '
                         f'style="object-position:{position}"></div>'
                         + page[end:])
        placed += 1
        if credit:
            page_credits.setdefault(index, [])
            if credit not in page_credits[index]:
                page_credits[index].append(credit)
    for index, lines in page_credits.items():
        result[index] = with_credit(result[index], " · ".join(lines))
    if medical:     # boshqa taqdimotlarda rasmsiz blok zaxira matni bilan qoladi (avvalgi dizayn)
        result = _drop_empty(result, {wanted[k][0] for k, (uri, _) in enumerate(photos) if not uri},
                             {wanted[k][0] for k, (uri, _) in enumerate(photos) if uri})
    log.info("Rasm bloklari: %d tasi sinaldi, %d tasiga rasm qo'yildi",
             tried, placed)
    return result, placed


_KAM_SECTION = re.compile(r'<section\b[^>]*\bclass\s*=\s*["\'](?:[^"\']*\s)?k(?:\s[^"\']*)?["\']', re.IGNORECASE)


def _drop_empty(pages: List[str], empty: set, filled: set) -> List[str]:
    """Rasm topilmagan blok bo'sh quti bo'lib qolmasin: ichidagi zaxira matn slayd matniga qo'shilib, blok
    olib tashlanadi (ko'p matnli slayd). Kam matnli kompozitsiyani dizayner o'zi rasmsiz ko'rinishga o'tkazadi."""
    if not empty:
        return pages
    from . import html_slides

    out = list(pages)
    for index in empty - filled:
        if _KAM_SECTION.search(out[index]):
            continue
        try:
            out[index] = html_slides._no_photo(out[index])
        except Exception as exc:                        # noqa: BLE001
            log.warning("%d-slayd: bo'sh rasm bloki olinmadi: %s", index + 1, exc)
    return out


# ───────────────────────────────────────────────── xira fon

# Fon uchun faqat oddiy foto: formulali/grafikli rasm (`photo fit`) fonda yozuvlari bilan chalkash ko'rinadi.
_PLACED_PHOTO = re.compile(r'<img class="photo" src="(data:image/[^"]+)"')
_SECTION_OPEN = re.compile(r"<section\b[^>]*>", re.IGNORECASE)
# Ikonka va boshqa rasmli varaqqa ham qo'yilmaydi: ikonka suratga olinganda tagidagi fon bilan birga
# olinib, PowerPointda ikonka atrofida kvadrat dog' qolardi.
_NO_BACKDROP = re.compile(r'<img\b|photo-in|cover-photo|backdrop|<svg|<table|class="chart|\bslide dark\b|'
                          r'class="slide\s+dark', re.IGNORECASE)
BACKDROP_EVERY = 3        # rasmsiz och varaqlarning har uchinchisida
BACKDROP_LIMIT = 0           # 0 — fon rasmi takrorlanmasin (boshqa varaq rasmi qayta ishlatilmaydi)


def add_backdrops(pages: List[str]) -> List[str]:
    """Rasmsiz och matnli varaqlarning bir qismiga taqdimotdagi rasmlardan birini xira fon qilib qo'yadi.

    To'q varaqlar, diagramma va jadvalli varaqlarga qo'yilmaydi. Rasmlar navbat bilan almashadi.

    O'chirilgan: fon uchun taqdimotdagi rasm qayta ishlatilardi (mijoz bir xil rasmni ikki varaqda ko'rardi).
    Takrorlanmaydigan rasm yo'q, shuning uchun varaqlar o'zgarishsiz qaytadi.
    """
    if not BACKDROP_LIMIT:
        return pages
    uris: List[str] = []
    for page in pages:
        for uri in _PLACED_PHOTO.findall(page):
            if uri not in uris:
                uris.append(uri)
    if not uris:
        return pages
    def plain(page: str) -> bool:
        opening = _SECTION_OPEN.search(page)      # sahifadagi CSS emas, faqat slaydning o'zi tekshiriladi
        return bool(opening) and not _NO_BACKDROP.search(page, opening.start())

    candidates = [i for i, page in enumerate(pages) if 0 < i and plain(page)]
    chosen = candidates[1::BACKDROP_EVERY][:BACKDROP_LIMIT]
    result = list(pages)
    for k, index in enumerate(chosen):
        page = result[index]
        opening = _SECTION_OPEN.search(page)
        result[index] = (page[:opening.end()] + '<div class="backdrop"><img class="photo" src="'
                         + uris[k % len(uris)] + '" alt=""></div>' + page[opening.end():])
    if chosen:
        log.info("Xira fon rasmi: %d ta varaqqa", len(chosen))
    return result


# ───────────────────────────────────────────────── muqova rasmi

_COVER_SECTION = re.compile(
    r'(<section\b[^>]*\bclass\s*=\s*")([^"]*\bslide\b[^"]*)(")', re.IGNORECASE)
_COVER_BODY = re.compile(r'<div\b([^>]*)\bclass\s*=\s*"([^"]*\bbody\b[^"]*)"([^>]*)>', re.IGNORECASE)
_COVER_END = re.compile(r"</div>\s*</section>\s*(?=<!--|</body>|$)", re.IGNORECASE)


_HAS_COVER_PHOTO = re.compile(r'<section\b[^>]*\bclass\s*=\s*"[^"]*\bcover-photo\b', re.IGNORECASE)


def with_cover_photo(page: str, uri: str, position: str = "50% 50%") -> str:
    """Muqova sahifasini rasmli qiladi: chapda rasm, o'ngda sarlavha va izoh.

    Oddiy taqdimot muqovasi ham shunday (chap yarmi rasm). Rasm bo'lmasa bu
    funksiya chaqirilmaydi — muqova avvalgidek matnli qoladi.
    """
    opening = _COVER_SECTION.search(page)
    body = _COVER_BODY.search(page, opening.end() if opening else 0)
    end = None
    for end in _COVER_END.finditer(page):
        pass
    if not opening or not body or end is None or end.start() < body.end():
        return page
    photo = ('<div class="rasm photo-in cover-img"><img class="photo" '
             f'src="{uri}" alt="" style="object-position:{position}"></div><div class="cover-text">')
    result = (page[:opening.start()]
              + opening.group(1) + opening.group(2) + " cover-photo" + opening.group(3)
              + page[opening.end():body.start()]
              + f'<div{body.group(1)}class="{body.group(2)} cover-split"{body.group(3)}>' + photo
              + page[body.end():end.start()]
              + "</div></div></section>" + page[end.end():])
    return result


async def fill_cover(pages: List[str], topic: str, generate=None,
                     find=None, source: str = "mix") -> Tuple[List[str], bool]:
    """Muqovaga mavzuga oid rasm qo'yadi (oddiy taqdimotdagi kabi).

    Avval internetdan (Brave) haqiqiy foto qidiriladi; topilmasa rasm AI
    orqali mavzudan inglizcha sahnaga aylantirilib chizdiriladi. Rasm
    chiqmasa — muqova o'zgarishsiz qoladi (xato ko'tarilmaydi).
    """
    if not pages or _HAS_COVER_PHOTO.search(pages[0]) or not topic:
        return pages, False
    source = _source(source)
    uri = None
    position = "50% 50%"
    ai_first = False
    if source == "mix":
        try:
            from services import photo_search

            ai_first = photo_search.prefer_ai(topic)
        except Exception as exc:
            log.warning("Muqova uchun rasm strategiyasi aniqlanmadi: %s", exc)
    if source != "ai" and not ai_first and (find is not None or generate is None):
        found = await _search_photos(
            topic, [f"Cover: the most iconic, wide photo of the whole topic «{topic}»"], find)
        position = _photo_position(found[0], 0.71)
        uri = _take_uri(found[0])
    if not uri and generate is None and photos_enabled():
        try:
            from services.together_service import get_together_service

            together = get_together_service()

            async def generate(subject):
                scene = await together._generate_image_prompt(subject, subject)
                return await together.generate_image(scene + ", wide composition", aspect_ratio="4:3",
                                                     target="premium", topic=subject)
        except Exception as exc:
            log.error("Together xizmati mavjud emas: %s", exc)
    if not uri and generate is not None:
        for attempt in (1, 2):
            try:
                path = await generate(topic)
                position = _photo_position(path, 0.71)
                uri = _take_uri(path)
            except Exception as exc:
                log.warning("Muqova rasmi chizilmadi (%d-urinish): %s", attempt, exc)
                uri = None
            if uri:
                break
    if not uri and source != "ai" and ai_first:
        found = await _search_photos(
            topic, [f"Cover: the most iconic, wide photo of the whole topic «{topic}»"], find)
        position = _photo_position(found[0], 0.71)
        uri = _take_uri(found[0])
    if not uri:
        return pages, False
    updated = with_cover_photo(pages[0], uri, position)
    if updated == pages[0]:
        return pages, False
    return [updated] + list(pages[1:]), True
