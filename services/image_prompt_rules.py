"""Taqdimot rasmlari uchun prompt qoidalari — klassik, zamonaviy va infografik taqdimotda bir xil.

Rasm tavsifini ikki xil AI yozadi: klassik taqdimotda alohida prompt yozuvchi (`together_service.image_prompt_and_category`,
OpenRouter), zamonaviy/infografik taqdimotda — slaydni yozgan AI o'zi (`data-prompt`). Ikkalasiga bitta `WRITER_RULES`
beriladi, keyin har tavsif rasm modeliga ketishidan oldin `polish` va `shape` dan o'tadi (AI qoidani buzsa ham):

* bitta asosiy ob'ekt, 1–2 odam, oddiy poza (olomon, jang, murakkab harakatda arzon modellar qo'l-oyoqni chalkashtiradi);
* yozuvli buyumlar (narx yorlig'i, ekran, kitob, xarita...) tilga olinmaydi — ularda buzuq harf va raqamlar chiqadi;
* atlas/muallif nomlari (Netter) yo'q — atlas uslubi rasmga chiziq va yozuv olib keladi;
* inkorlar («no text, no letters...») promptga YOZILMAYDI: Juggernaut/FLUX/Qwen inkorni tushunmaydi, bu so'zlar teskari
  yozuv chaqiradi. Taqiqlar faqat `negative_prompt` qabul qiladigan modelga (Qwen) o'sha maydonda ketadi;
* bir taqdimotda bitta uslub: mavzudan aniqlanadi (`deck_style`) — fotosurat yoki toza ta'limiy chizma.
"""
import re
from typing import Tuple

PHOTO = "photo"
ILLUSTRATION = "illustration"

# Uslub iborasi (promptga pozitiv qo'shiladi). «clean unmarked surfaces» — yozuvsizlikni inkorsiz aytadi.
STYLE_TEXT = {
    PHOTO: "realistic photograph, natural light, clean unmarked surfaces",
    ILLUSTRATION: "clean educational illustration, soft lighting, plain white background, clean unmarked surfaces",
}
ANATOMY_STYLE = ("unlabeled educational anatomical illustration, anatomically accurate shape, single organ, "
                 "clean white background, soft lighting")
HUMAN_STYLE = "normal clothed bodies with clearly separate arms and legs, true-to-life proportions"

# Faqat negative_prompt maydoniga (Qwen) — pozitiv promptga hech qachon qo'shilmaydi.
NEGATIVE_BASE = "text, letters, numbers, words, captions, labels, watermark, logo, signature, blurry"
NEGATIVE_EXTRA = {
    "human_action": ("x-ray, skeleton, translucent body, see-through skin, anatomy overlay, extra limbs, extra fingers, "
                     "fused legs, merged bodies, crowd"),
    "medical_anatomy": "annotation lines, pointer lines, photograph of people",
}

WRITER_RULES = """IMAGE DESCRIPTION RULES (the description is always in English, 25-45 words):
1. One main subject or one scene. At most 1-2 people. Never crowds, armies, battles, groups, audiences or full
   classrooms: show such ideas symbolically or from far away (for example "distant silhouettes of cavalry on the
   steppe at sunset").
2. A person stands, sits or walks in a simple natural pose and holds at most one object. No jumping, fighting,
   acrobatics or complex movement, and no two people touching each other.
3. History and Uzbek or Central Asian topics: name the period and the region precisely ("14th-century Central Asian
   Timurid", "Uzbek", "Samarkand, Bukhara or Khiva architecture", "traditional Central Asian clothing"). Never use the
   word "medieval" alone.
4. Never mention objects that carry writing or numbers: price tags, receipts, money, coins, book pages, newspapers,
   screens, monitors, laptops, phones, signs, plaques, maps, posters, charts, blackboards, whiteboards, documents,
   labels, packaging, clocks. For economics and other abstract ideas choose a symbolic scene without writing.
5. Anatomy and biology: "unlabeled educational anatomical illustration, single organ, clean white background, soft
   lighting". No atlas or author names (Netter, Gray's). Do not list the names of inner parts — describe only how the
   structure looks, starting from its real overall shape (for example "a realistic human heart seen from the front,
   with the large vessels rising from its top").
6. Use only positive, concrete phrases. Never write negations such as "no text", "without letters" or "no people":
   picture models do not understand them and draw exactly the forbidden thing.
7. Use exactly the one picture style given for this presentation; never mix photograph and illustration.
Examples in these rules only show the format: never copy their objects or scenes — describe what THIS slide is about."""

# Prompt yozuvchiga (OpenRouter) toifa qoidasi — rasm modeli toifaga qarab tanlanadi.
CATEGORY_RULES = """Also choose "image_category":
   - "general": history, economics, literature, geography, business, nature, buildings, objects;
   - "human_action": a scene where a person is the subject (doctor and patient, sport, a person showing where it
     hurts) — give the camera angle (medium shot or eye-level shot) and the simple pose of each person;
   - "medical_anatomy": heart, brain, vessels, bones, joints, muscles, internal organs, cells, DNA, tissues."""

# ── mavzudan uslub (bir taqdimotda bitta)
_ILLUSTRATION_TOPIC = re.compile(
    r"(anatom|organ|organizm|yurak|miya|mushak|muscle|suyak|skelet|bone|hujayra|\bcell|to'qima|tissue|\bdnk\b|\bdna\b|"
    r"gen(?:etik|etics|e\b)|xromosom|chromosom|fotosintez|photosynth|mitoz|meyoz|mitosis|meiosis|bakteri|bacteri|virus|"
    r"biolog|botanik|botany|zoolog|embrion|embryo|qon aylanish|nerv|neuron|ovqat hazm|digest|nafas olish|respirat|"
    r"сердц|мозг|мышц|кост|скелет|клетк|ткан|днк|ген|хромосом|фотосинтез|бактер|вирус|биолог|анатом|органи|нерв|"
    r"пищеварен|дыхан)", re.IGNORECASE)


def deck_style(topic: str) -> str:
    """Taqdimot uslubi mavzudan: anatomiya/biologiya — toza ta'limiy chizma, qolgani — realistik fotosurat.
    Mavzuga bog'liq (slaydga emas), shuning uchun bir taqdimotning hamma rasmi bir uslubda."""
    return ILLUSTRATION if _ILLUSTRATION_TOPIC.search(topic or "") else PHOTO


def style_hint(style: str) -> str:
    """Prompt yozuvchi AI ga: shu taqdimotning yagona uslubi."""
    return ("Picture style for EVERY image of this presentation: "
            + ("realistic photograph." if style == PHOTO else "clean educational illustration on a plain background."))


# ── tozalash (AI qoidani buzsa ham)
# Yolg'iz "no" ham (yozuv so'zi oldinroq olib tashlangan bo'lsa, "no text" dan "no" qoladi).
_NEGATION = re.compile(r",?\s*\b(?:no|without|avoid|free of)\b(?:\s+[^,.;]*)?", re.IGNORECASE)
_ATLAS = re.compile(r"[^,.;]*\b(?:netter|gray'?s(?: anatomy)?|anatomy atlas|atlas style)\b[^,.;]*[,.;]?", re.IGNORECASE)
_WRITING_OBJECT = re.compile(
    r"\b(?:price[- ]?tags?|receipts?|banknotes?|money|cash|coins?|book pages?|open books?|books?|newspapers?|"
    r"magazines?|screens?|monitors?|laptops?|smartphones?|phones?|signboards?|signage|(?:road|street|shop|store|"
    r"warning|neon) signs?|plaques?|maps?|posters?|charts?|graphs?|diagrams?|blackboards?|whiteboards?|"
    r"chalkboards?|documents?|papers?|labels?|packaging|banners?|billboards?|menus?|calendars?|clocks?)\b",
    re.IGNORECASE)
_MEDIEVAL = re.compile(r"\bmedieval\b", re.IGNORECASE)
_REGION = re.compile(r"(central asian|timurid|uzbek|islamic|persian|european|byzantine|chinese|japanese|arab|"
                     r"samarkand|bukhara|khiva|ottoman|indian|mughal)", re.IGNORECASE)
_CENTRAL_ASIA_TOPIC = re.compile(
    r"(temur|timur|samarqand|samarkand|buxoro|bukhara|xiva|khiva|xorazm|xwarazm|ulug'?bek|navoiy|bobur|"
    r"o'zbek|uzbek|turkiston|movarounnahr|qo'qon|kokand|shayboniy|somoniy|termiz|shahrisabz|amir|ibn sino|beruniy|"
    r"xorazmiy|темур|самарканд|бухар|хива|узбек)", re.IGNORECASE)
_PHOTO_WORD = re.compile(r"\b(?:photograph(?:y)?|photo)\b", re.IGNORECASE)
_DRAWING_WORD = re.compile(r"\b(?:illustration|painting|drawing|artwork|render(?:ing)?)\b", re.IGNORECASE)
_MAX_WORDS = 55


def _clauses(text: str):
    return [c.strip() for c in re.split(r"(?<=[,;.])\s+", text) if c.strip()]


def _tidy(text: str) -> str:
    text = re.sub(r"\s+([,;.])", r"\1", text)
    text = re.sub(r"([,;.])\s*[,;.]+", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip(" ,;.")


def drop_writing_objects(text: str) -> str:
    """Yozuvli buyum tilga olingan bo'laklar olib tashlanadi; asosiy (birinchi) bo'lakda bo'lsa — faqat so'zi."""
    parts = _clauses(text)
    kept = [c for k, c in enumerate(parts) if k == 0 or not _WRITING_OBJECT.search(c)]
    if kept and _WRITING_OBJECT.search(kept[0]):
        kept[0] = _WRITING_OBJECT.sub("", kept[0])
    return _tidy(" ".join(kept))


def clean(prompt: str, style: str, topic: str = "") -> str:
    """AI yozgan tavsifni qoidaga keltiradi (uslub iborasisiz): inkorlar, atlas nomlari, yozuvli buyumlar olinadi,
    yolg'iz «medieval» (O'rta Osiyo mavzusida) hudud bilan aniqlashtiriladi, uslub so'zi bittaga keltiriladi."""
    text = re.sub(r"\s{2,}", " ", prompt or "").strip()
    text = _NEGATION.sub("", text)
    text = _ATLAS.sub("", text)
    text = drop_writing_objects(text)
    if _MEDIEVAL.search(text) and not _REGION.search(text) and _CENTRAL_ASIA_TOPIC.search(topic or ""):
        text = _MEDIEVAL.sub("14th-century Central Asian Timurid", text, count=1)
    text = _PHOTO_WORD.sub("illustration", text) if style == ILLUSTRATION else _DRAWING_WORD.sub("photograph", text)
    words = text.split()
    if len(words) > _MAX_WORDS:
        text = " ".join(words[:_MAX_WORDS])
    return _tidy(text)


# Oxiriga qo'shiladigan iboralar: (ibora, shu so'zlardan biri matnda bo'lsa — qo'shilmaydi).
_TAILS = {
    PHOTO: (("realistic photograph", r"photograph"), ("natural light", r"\blight"),
            ("clean unmarked surfaces", r"unmarked")),
    ILLUSTRATION: (("clean educational illustration", r"illustration"), ("soft lighting", r"\blight"),
                   ("plain white background", r"background"), ("clean unmarked surfaces", r"unmarked")),
    "human_action": (("normal clothed bodies with clearly separate arms and legs", r"clearly separate"),
                     ("true-to-life proportions", r"proportion")),
    "medical_anatomy": (("unlabeled educational anatomical illustration", r"unlabeled"),
                        ("single organ", r"single (?:organ|structure)"), ("clean white background", r"background"),
                        ("soft lighting", r"\blight")),
}


def _add_tails(text: str, *groups: str) -> str:
    for group in groups:
        for phrase, present in _TAILS.get(group, ()):
            if not re.search(present, text, re.IGNORECASE):
                text = f"{text}, {phrase}"
    return text


_XRAY_PHRASE = re.compile(r",?\s*\b(?:x-?ray|translucent|see-?through|skeleton overlay)\b[^,.;]*", re.IGNORECASE)


def finish(text: str, style: str, category: str = "general") -> Tuple[str, str]:
    """Toifa va uslubga mos pozitiv iboralar (takrorlanmaydi) va negative_prompt: (prompt, negative).
    Inkor so'zlar faqat `negative` da — u faqat `negative_prompt` qabul qiladigan modelga yuboriladi."""
    text = text or ""
    if category == "medical_anatomy":
        text = _tidy(_PHOTO_WORD.sub("illustration", text))
        text = _add_tails(text, "medical_anatomy", ILLUSTRATION)
    elif category == "human_action":
        text = _add_tails(_tidy(_XRAY_PHRASE.sub("", text)), "human_action", style)
    else:
        text = _add_tails(text, style)
    negative = NEGATIVE_BASE + (", " + NEGATIVE_EXTRA[category] if category in NEGATIVE_EXTRA else "")
    return text, negative


def polish(prompt: str, style: str, topic: str = "", category: str = "general") -> str:
    """clean + finish: rasm modeliga ketadigan pozitiv prompt."""
    return finish(clean(prompt, style, topic), style, category)[0]
