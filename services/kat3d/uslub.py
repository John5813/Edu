"""3D taqdimot uslublari va kompozitsiyalari.

Uslublar 3D Anatomiya dizayn tizimidan (`services.med3d.design`) olinadi — fon gradienti, shriftlar, ranglar,
Morph bilan suriladigan fon bezaklari, 3D yorug'ligi. Tibbiyotga xoslari (rentgen, laboratoriya) olinmaydi.
Mijoz uslubni o'zi tanlaydi (saytda va botda); tanlamasa — AI mavzuga qarab faqat yorqin/ochiq uslublardan
tanlaydi (tarix — klassik, tabiat — yam-yashil, koinot — aurora va h.k.). Qora/to'q fonli uslublar taklif qilinmaydi.
"""
from services.med3d.design import STYLE_ORDER as _ALL_ORDER, STYLES as _ALL, Style

# «Avtomatik» (mijoz uslub tanlamagan) — AI faqat shu yorqin/ochiq uslublardan tanlaydi: qora fon o'zi chiqmaydi.
STYLE_GUIDE = {
    "osmon": "sky blue on white, soft bubbles — space, physics, technology, any modern topic",
    "yashil": "fresh green with soft waves — nature, plants, ecology, biology, health",
    "quyosh": "sunny yellow with bold diamonds — children, everyday life, energy, food, geography",
    "marjon": "coral red with a diagonal ribbon — history, sport, cars, bright energetic topics",
    "gul": "pink blossom with bubbles — flowers, fashion, art, gentle topics",
    "binafsha": "violet with a large ring — art, music, culture, psychology, astronomy",
    "klassik": "classic white with a navy double frame and serif — history, literature, law, archaeology",
    "mint": "mint teal with a floating white card — chemistry, medicine, water, science",
    "apelsin": "warm orange with waves — food, travel, culture, crafts",
    "aurora": "vivid violet-to-pink gradient, white text — space, technology, art, anything spectacular",
    "moviy": "bright blue gradient with white waves, white text — oceans, transport, engineering, inventions",
    "tropik": "tropical green gradient, white text — animals, jungle, geography, travel",
    "kobalt": "bright cobalt blue — technology, inventions, transport, engineering",
    "atlas": "old book: warm parchment, serif — history, culture, literature, old maps",
    "pastel": "soft pastel — food, flowers, everyday life, gentle topics",
    "oq": "clean white minimal — any subject, modern and calm",
}
# Faqat 3D taqdimotga: to'q ko'k fon, qiya nur chiziqlari Morph bilan slayddan slaydga suriladi.
_OWN = {"tungi": Style("tungi", "Tungi ko'k", bg="051230", bg2="0B2B66", bg_angle=135, ink="FFFFFF", body="C9D8F2",
                       muted="7F95BF", accent="FFC94D", panel="0E2752", panel_alpha=0.82, deco="lines",
                       deco_color="5AA9FF", deco_alpha=0.32, lights="studio")}
# To'q fonli uslublar — mijozga umuman taklif qilinmaydi; ta'rifi faqat eski rejalar uchun qoladi.
DARK = ("vitrina", "klinik", "zumrad", "okean", "grafit", "shafaq", "tungi")
AUTO = tuple(STYLE_GUIDE)
ORDER = tuple(k for k in _ALL_ORDER if k in STYLE_GUIDE)           # tanlov: faqat yorqin/ochiq (eng to'qi — ko'k)
STYLES = {k: _ALL.get(k) or _OWN[k] for k in ORDER + DARK}
BY_FAN = {"tarix": "klassik", "san'at": "binafsha", "arxitektura": "klassik", "biologiya": "yashil",
          "geografiya": "tropik", "astronomiya": "aurora", "fizika": "osmon", "kimyo": "mint", "texnika": "moviy",
          "informatika": "kobalt", "transport": "moviy", "musiqa": "binafsha", "oshxona": "apelsin",
          "sport": "marjon", "tibbiyot": "mint", "adabiyot": "atlas", "matematika": "osmon", "bolalar": "quyosh"}
LAYOUTS = ("muqova", "matn", "chap", "ong", "xronologiya", "taqqoslash", "kartalar", "bosqichlar", "fikr", "savol",
           "raqamlar", "qahramon", "uchlik", "jadval", "diagramma", "rasm", "yakun")


def style_guide() -> str:
    return "\n".join(f"- {k}: {v}" for k, v in STYLE_GUIDE.items() if k in STYLES)
