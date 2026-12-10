"""Taqdimotdagi matn hajmi — mijoz tanlaydi (Gamma'dagidek): kam, o'rtacha, ko'p.

Tanlov AI rejaga ko'rsatma bo'lib qo'shiladi (mijoz istaklaridan oldin). Joylashuv baribir matnni slaydga
sig'diradi: ko'p bo'lsa shrift kichrayadi, sig'masa qisqartiriladi — matn rasm yoki raqam ustiga chiqmaydi.
"""
from typing import Optional

LEVELS = ("kam", "orta", "kop")
DEFAULT = "orta"

RULES = {
    "kam": ("TEXT AMOUNT: BRIEF (the client's choice — overrides the lengths above). Keep every slide light and "
            "visual: subtitle — one short sentence (≤ 90 chars); 2-3 points of ≤ 70 chars each; paragraphs — 1-2 "
            "short sentences (≤ 200 chars); card/item/step texts — one sentence (≤ 80 chars). The 3D model carries "
            "the slide."),
    "orta": ("TEXT AMOUNT: MEDIUM (the client's choice). Balanced slides: subtitle — one sentence (≤ 140 chars); "
             "3-4 points of 60-120 chars; paragraphs of 2 sentences (≤ 300 chars); card/item/step texts — 1 "
             "sentence (≤ 120 chars)."),
    "kop": ("TEXT AMOUNT: DETAILED (the client's choice). Write rich, informative slides that use the upper end of "
            "every allowed length: 4-5 points of 110-160 chars with concrete facts, names, dates and numbers; "
            "paragraphs of 3 sentences; card/item/step texts of 2 sentences."),
}

NAMES = {
    "uz": {"kam": "Kam", "orta": "O'rtacha", "kop": "Ko'p"},
    "ru": {"kam": "Мало", "orta": "Средне", "kop": "Много"},
    "en": {"kam": "Brief", "orta": "Medium", "kop": "Detailed"},
    "kk": {"kam": "Аз", "orta": "Орташа", "kop": "Көп"},
}


def clean(value: Optional[str]) -> str:
    value = str(value or "").strip().lower().replace("'", "").replace("ʻ", "")
    aliases = {"brief": "kam", "short": "kam", "less": "kam", "medium": "orta", "ortacha": "orta",
               "detailed": "kop", "more": "kop", "long": "kop"}
    value = aliases.get(value, value)
    return value if value in LEVELS else DEFAULT


def with_rule(level: Optional[str], preferences: str = "") -> str:
    """AI rejaga beriladigan istaklar: avval matn hajmi qoidasi, keyin mijozning o'z istaklari."""
    rule = RULES[clean(level)]
    preferences = (preferences or "").strip()
    return f"{rule}\n{preferences}" if preferences else rule
