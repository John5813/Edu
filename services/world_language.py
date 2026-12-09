"""Istalgan til: o'zbek / rus / ingliz / qozoqdan boshqa tilda taqdimot (chet elliklar oynasi, /3d).

Tizimning qolgan qismi (promptlar, sarlavhalar, shriftlar) to'rtta tilga moslangan. Boshqa tillar uchun alohida
prompt yozilmaydi: ko'rsatma inglizcha (`en` moduli), AI ga esa «hamma matnni shu tilda yoz» degan qoida beriladi —
zamonaviy AI deyarli hamma yozma tilda yaxshi yozadi. Til kaliti — `x-<Inglizcha nomi>`, masalan `x-Polish`,
`x-Turkish`, `x-Spanish`. Tayyor yozuvlar (mualliflar, manbalar) — inglizcha.

O'ngdan chapga yoziladigan tillar (arab, fors, ivrit, urdu) hozircha qabul qilinmaydi: slayd joylashuvi
chapdan o'ngga qurilgan, matn teskari chiqardi.
"""
import re
from typing import Optional

PREFIX = "x-"

# Oynada tanlash uchun (qolganini mijoz o'zi yozadi). Nomi — inglizcha, yonida o'z tilida.
COMMON = (
    ("English", "English"), ("Russian", "Русский"), ("Kazakh", "Қазақша"), ("Uzbek", "O‘zbekcha"),
    ("Spanish", "Español"), ("French", "Français"), ("German", "Deutsch"), ("Italian", "Italiano"),
    ("Portuguese", "Português"), ("Polish", "Polski"), ("Ukrainian", "Українська"), ("Turkish", "Türkçe"),
    ("Azerbaijani", "Azərbaycanca"), ("Kyrgyz", "Кыргызча"), ("Tajik", "Тоҷикӣ"), ("Turkmen", "Türkmençe"),
    ("Georgian", "ქართული"), ("Armenian", "Հայերեն"), ("Romanian", "Română"), ("Czech", "Čeština"),
    ("Dutch", "Nederlands"), ("Swedish", "Svenska"), ("Greek", "Ελληνικά"), ("Hungarian", "Magyar"),
    ("Indonesian", "Bahasa Indonesia"), ("Malay", "Bahasa Melayu"), ("Vietnamese", "Tiếng Việt"),
    ("Hindi", "हिन्दी"), ("Chinese (Simplified)", "简体中文"), ("Japanese", "日本語"), ("Korean", "한국어"),
)

# Tizimning o'z tillari — maxsus kalit emas, o'z kodi bilan ishlaydi (prompt, shrift, yorliqlar tayyor).
NATIVE = {"english": "en", "russian": "ru", "kazakh": "kk", "uzbek": "uz", "o'zbek": "uz", "o‘zbekcha": "uz",
          "русский": "ru", "қазақша": "kk", "ingliz": "en", "rus": "ru", "qozoq": "kk"}

RTL = re.compile(r"arab|persian|farsi|dari|pashto|hebrew|urdu|yiddish|sindhi|kurdish \(sorani\)|uyghur|"
                 r"عرب|فارس|עברית|اردو", re.IGNORECASE)

_CLEAN = re.compile(r"[^\w\s\-()'’.]", re.UNICODE)


class LanguageError(ValueError):
    pass


def is_custom(language: Optional[str]) -> bool:
    return str(language or "").startswith(PREFIX)


def name(language: Optional[str]) -> str:
    """`x-Polish` → `Polish`; tizim tillari — inglizcha nomi."""
    language = str(language or "")
    if is_custom(language):
        return language[len(PREFIX):]
    return {"uz": "Uzbek", "uz-cyrl": "Uzbek (Cyrillic)", "ru": "Russian", "en": "English", "kk": "Kazakh"}.get(
        language, "English")


def base(language: Optional[str]) -> str:
    """Prompt moduli, sana qoidasi va tayyor yozuvlar uchun: maxsus til — inglizcha."""
    return "en" if is_custom(language) else (language or "uz")


def parse(text: str) -> str:
    """Mijoz yozgan til nomi → til kaliti (`en`/`ru`/`kk`/`uz` yoki `x-<Nomi>`). Noto'g'ri bo'lsa — LanguageError."""
    raw = re.sub(r"\s+", " ", _CLEAN.sub("", str(text or ""))).strip(" -.")
    if not raw:
        return "en"
    low = raw.lower()
    if low in NATIVE:
        return NATIVE[low]
    for english, own in COMMON:
        if low in (english.lower(), own.lower()):
            return NATIVE.get(english.lower(), PREFIX + english)
    if RTL.search(raw):
        raise LanguageError("Right-to-left languages (Arabic, Persian, Hebrew, Urdu) are not supported yet.")
    if len(raw) < 2 or len(raw) > 40 or not re.search(r"[^\W\d_]", raw):
        raise LanguageError("Please write the language name, for example: Polish, Türkçe, Español.")
    return PREFIX + raw[:1].upper() + raw[1:]


def instruction(language: str) -> str:
    """AI ga ko'rsatma: hamma matn shu tilda."""
    lang = name(language)
    return (f"All slide text, headings, captions, labels and speaker notes must be written ONLY in {lang}, "
            f"with correct {lang} grammar, spelling and native script. Keep proper names, formulas and numbers. "
            f"Do not mix in English or any other language (except internationally used terms).")
