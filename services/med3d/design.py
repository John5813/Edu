"""3D Anatomiya taqdimotining dizayn tizimi: uslublar, sahna kompozitsiyalari, fon bezaklari.

Har slaydda hamma narsa Morph bilan birga harakatlanadi: 3D model, sarlavha va matn (nomi har slaydda bir xil —
`!!title`, `!!body`), fon bezaklari (`!!deco_N` — har slaydda boshqa joyda), model ostidagi soya (`!!shadow`).
Kompozitsiya almashganda matn slayd bo'ylab suriladi, bezaklar aylanadi va kattalashadi — slayd jonli ko'rinadi.

Uslub (`Style`) — fon, shriftlar, ranglar, yorliq turi, chiziq turi, bezak oilasi, 3D model ohangi va yorug'ligi.
Kompozitsiya (`Layout`) — matn va model qayerda turishi (dyuymda, slayd 13.333 × 7.5).
"""
import math
import random
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from lxml import etree
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

W, H = 13.333, 7.5


# ───────────────────────────────────────────── uslublar

@dataclass(frozen=True)
class Style:
    key: str
    uz: str                          # mijozga ko'rinadigan nom
    bg: str                          # fon (gradient bo'lsa — boshlanishi)
    bg2: str = ""                    # gradient oxiri ("" — tekis fon)
    bg_angle: int = 135
    ink: str = "F3F6FB"              # sarlavha
    body: str = "B8C4D6"             # asosiy matn
    muted: str = "8796AD"            # sahifa raqami, manba
    accent: str = "38BDF8"
    panel: str = "14213A"            # "karta" kompozitsiyasidagi panel
    panel_alpha: float = 0.92
    pill: str = "14213A"             # yorliq foni
    pill_ink: str = "E8F3FF"
    pill_line: str = "38BDF8"
    latin: str = "9FB0C8"            # lotincha nom rangi
    line: str = "38BDF8"             # yorliq chizig'i
    connector: str = "straight"      # straight | elbow | curve
    label: str = "pill"              # pill | tag | plain
    pill_round: float = 0.5
    head_font: str = "Segoe UI Semibold"
    body_font: str = "Segoe UI"
    title_caps: bool = False
    deco: str = "orbs"               # bezak oilasi (`DECO`)
    deco_color: str = "38BDF8"
    deco_alpha: float = 0.10
    shadow: str = "000000"           # model ostidagi soya
    shadow_alpha: float = 0.0        # 0 — soya yo'q (to'q fonda ko'rinmaydi)
    tone: str = "real"               # 3D model ohangi: real | pastel | xray | ivory | warm
    lights: str = "studio"           # 3D yorug'lik: studio | soft | rim | spot | cool
    light: bool = False              # ochiq fon (matn to'q)
    panel_shadow: float = 0.0        # kartochka/panel ortidagi yumshoq soya (0 — yo'q)


STYLES: Dict[str, Style] = {s.key: s for s in [
    Style("klinik", "Klinik qorong'u", bg="0B1220", bg2="111C33", deco="orbs"),
    Style("kobalt", "Kobalt", bg="3B4FD8", bg2="5C6CF2", bg_angle=120, ink="FFFFFF", body="E3E7FF",
          muted="C9CFF7", accent="FFFFFF", panel="2F40C0", pill="FFFFFF", pill_ink="3B4FD8", pill_line="FFFFFF",
          latin="DCE1FF", line="FFFFFF", connector="curve", label="tag", deco="band", deco_color="FFFFFF",
          deco_alpha=0.15, shadow="1A247A", shadow_alpha=0.35, tone="pastel", lights="soft"),
    Style("atlas", "Atlas (kitob)", bg="F6F1E7", bg2="EFE7D6", ink="2B2118", body="4A3F33", muted="8A7D6B",
          accent="9C3D2E", panel="FFFDF8", pill="FFFDF8", pill_ink="2B2118", pill_line="2B2118", latin="7A6E5E",
          line="2B2118", connector="elbow", label="plain", head_font="Georgia", body_font="Georgia",
          deco="frame", deco_color="2B2118", deco_alpha=0.55, shadow="5A4630", shadow_alpha=0.22, tone="real",
          lights="warm", light=True),
    Style("rentgen", "Rentgen", bg="02060C", bg2="06182A", ink="E6FBFF", body="9FD8E6", muted="5C8FA0",
          accent="22D3EE", panel="06202E", pill="02121C", pill_ink="CFFAFE", pill_line="22D3EE", latin="67C7DB",
          line="22D3EE", deco="grid", deco_color="22D3EE", deco_alpha=0.10, tone="xray", lights="cool"),
    Style("vitrina", "Muzey vitrinasi", bg="08080A", bg2="141418", ink="F5F0E6", body="C9C2B4", muted="8C8577",
          accent="D4AF37", panel="18181C", pill="0E0E10", pill_ink="F5E7C0", pill_line="D4AF37", latin="BFA76A",
          line="D4AF37", connector="elbow", head_font="Georgia", deco="spot", deco_color="F5E7C0",
          deco_alpha=0.17, tone="ivory", lights="spot"),
    Style("laboratoriya", "Laboratoriya", bg="F2F5F9", bg2="DFE7F0", ink="0F2433", body="3A5161", muted="7C8F9C",
          accent="0EA5A4", panel="FFFFFF", pill="FFFFFF", pill_ink="0F2433", pill_line="0EA5A4", latin="5C7480",
          line="0EA5A4", connector="curve", deco="orbs", deco_color="0EA5A4", deco_alpha=0.08, shadow="2A4A5E",
          shadow_alpha=0.20, light=True),
    Style("zumrad", "Zumrad", bg="052620", bg2="0B3D33", ink="ECFDF5", body="A7D9C5", muted="6FA593",
          accent="34D399", panel="0A3329", pill="073027", pill_ink="D1FAE5", pill_line="34D399", latin="86C9AE",
          line="34D399", connector="curve", deco="blob", deco_color="34D399", deco_alpha=0.08),
    Style("pastel", "Pastel", bg="F6F0FF", bg2="FCE7F3", ink="3B1F4A", body="5E4A6B", muted="9A86A8",
          accent="DB2777", panel="FFFFFF", pill="FFFFFF", pill_ink="7E1D52", pill_line="F472B6", latin="9D6C8B",
          line="F472B6", connector="curve", label="tag", pill_round=0.5, deco="blob", deco_color="F9A8D4",
          deco_alpha=0.16, shadow="7E3A6A", shadow_alpha=0.18, tone="pastel", lights="soft", light=True),
    Style("okean", "Okean", bg="0B3A47", bg2="137080", ink="F0FDFF", body="BFE6EC", muted="7FB4BE",
          accent="FF8A65", panel="0A3440", pill="F0FDFF", pill_ink="0B3A47", pill_line="FF8A65", latin="CDEBF0",
          line="FF8A65", connector="curve", label="tag", deco="band", deco_color="FFFFFF", deco_alpha=0.07),
    Style("grafit", "Grafit", bg="1A1D21", bg2="25292F", ink="F8FAFC", body="C3C8D0", muted="858C96",
          accent="F97316", panel="23272D", pill="23272D", pill_ink="FFEDD5", pill_line="F97316", latin="B9A79A",
          line="F97316", connector="elbow", head_font="Bahnschrift", body_font="Segoe UI", title_caps=True,
          deco="stripes", deco_color="F97316", deco_alpha=0.12, tone="real", lights="rim"),
    Style("oq", "Oq minimal", bg="FFFFFF", ink="111111", body="3F3F46", muted="8A8A93", accent="E11D48",
          panel="F4F4F5", pill="FFFFFF", pill_ink="111111", pill_line="111111", latin="71717A", line="111111",
          label="plain", deco="none", shadow="000000", shadow_alpha=0.16, lights="soft", light=True),
    Style("shafaq", "Shafaq", bg="24163A", bg2="7A2E4D", bg_angle=160, ink="FFF7ED", body="F3D9C9",
          muted="C9A0A0", accent="FBBF24", panel="3A1F45", pill="FFF7ED", pill_ink="5B1E3A", pill_line="FBBF24",
          latin="F6CFB0", line="FBBF24", connector="curve", label="tag", deco="orbs", deco_color="FBBF24",
          deco_alpha=0.12, tone="warm", lights="warm"),
    # ── yorqin va ochiq uslublar (mijoz saytda va botda tanlaydi; «avtomatik» faqat shulardan tanlaydi)
    Style("osmon", "Osmon ko'k", bg="F8FBFF", bg2="D6E6FF", bg_angle=125, ink="0B2A5B", body="2F4A6E",
          muted="6B819E", accent="2563EB", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="0B2A5B",
          pill_line="2563EB", latin="52708F", line="2563EB", connector="curve", deco="bubbles",
          deco_color="60A5FA", deco_alpha=0.22, shadow="1E3A8A", shadow_alpha=0.20, lights="soft", light=True,
          panel_shadow=0.18),
    Style("yashil", "Yam-yashil", bg="F5FCF7", bg2="D3F3DE", bg_angle=150, ink="0F3D24", body="2E5641",
          muted="6B8F7A", accent="16A34A", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="0F3D24",
          pill_line="16A34A", latin="5E8170", line="16A34A", connector="curve", deco="waves", deco_color="4ADE80",
          deco_alpha=0.30, shadow="14532D", shadow_alpha=0.20, lights="soft", light=True, panel_shadow=0.16),
    Style("quyosh", "Quyoshli sariq", bg="FFFDF4", bg2="FFEDB0", bg_angle=135, ink="3D2B00", body="5C4A1E",
          muted="98845A", accent="C2410C", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="3D2B00",
          pill_line="F59E0B", latin="7D6A3E", line="D97706", connector="elbow", label="tag", deco="corner",
          deco_color="FBBF24", deco_alpha=0.95, shadow="78350F", shadow_alpha=0.20, tone="warm", lights="warm",
          light=True, panel_shadow=0.16),
    Style("marjon", "Marjon qizil", bg="FFF8F6", bg2="FFDCD6", bg_angle=140, ink="4A0F0F", body="6B2B2B",
          muted="A07070", accent="DC2626", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="4A0F0F",
          pill_line="DC2626", latin="8A5656", line="DC2626", connector="curve", label="tag", deco="ribbon",
          deco_color="F87171", deco_alpha=0.22, shadow="7F1D1D", shadow_alpha=0.20, lights="soft", light=True,
          panel_shadow=0.16),
    Style("gul", "Pushti gul", bg="FFF7FB", bg2="FBD9EA", bg_angle=120, ink="4A1035", body="6E3459",
          muted="A57A92", accent="DB2777", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="4A1035",
          pill_line="EC4899", latin="8E5D7A", line="EC4899", connector="curve", label="tag", deco="bubbles",
          deco_color="F472B6", deco_alpha=0.20, shadow="831843", shadow_alpha=0.18, tone="pastel", lights="soft",
          light=True, panel_shadow=0.16),
    Style("binafsha", "Binafsha", bg="FAF8FF", bg2="E4DCFF", bg_angle=135, ink="2E1065", body="4C3A7A",
          muted="8B7DB0", accent="7C3AED", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="2E1065",
          pill_line="8B5CF6", latin="6E5E9A", line="8B5CF6", connector="curve", deco="arc", deco_color="A78BFA",
          deco_alpha=0.22, shadow="4C1D95", shadow_alpha=0.18, lights="soft", light=True, panel_shadow=0.16),
    Style("klassik", "Klassik", bg="FFFFFF", bg2="F4F1EA", bg_angle=90, ink="1B2A4A", body="3D4658",
          muted="8A8F9C", accent="9A7B3F", panel="FFFFFF", panel_alpha=0.98, pill="FFFFFF", pill_ink="1B2A4A",
          pill_line="1B2A4A", latin="6B7280", line="1B2A4A", connector="elbow", label="plain", head_font="Georgia",
          body_font="Georgia", deco="frame2", deco_color="1B2A4A", deco_alpha=1.0, shadow="1B2A4A",
          shadow_alpha=0.16, lights="soft", light=True, panel_shadow=0.12),
    Style("mint", "Yalpiz", bg="F3FFFC", bg2="C9F5EA", bg_angle=135, ink="073B3A", body="285E5B",
          muted="6E9894", accent="0D9488", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="073B3A",
          pill_line="14B8A6", latin="4F7C78", line="14B8A6", connector="curve", deco="card", deco_color="2DD4BF",
          deco_alpha=0.55, shadow="134E4A", shadow_alpha=0.18, lights="soft", light=True, panel_shadow=0.16),
    Style("apelsin", "Apelsin", bg="FFFAF5", bg2="FFDDBF", bg_angle=150, ink="431407", body="6A3A22",
          muted="A07C66", accent="EA580C", panel="FFFFFF", panel_alpha=0.97, pill="FFFFFF", pill_ink="431407",
          pill_line="F97316", latin="8A6450", line="F97316", connector="elbow", label="tag", deco="waves",
          deco_color="FB923C", deco_alpha=0.30, shadow="7C2D12", shadow_alpha=0.20, tone="warm", lights="warm",
          light=True, panel_shadow=0.16),
    # ── yorqin gradientli (oq matn)
    Style("aurora", "Aurora", bg="5B21B6", bg2="DB2777", bg_angle=135, ink="FFFFFF", body="F7EAFF",
          muted="E9C9F2", accent="FDE68A", panel="FFFFFF", panel_alpha=0.16, pill="FFFFFF", pill_ink="5B21B6",
          pill_line="FFFFFF", latin="F3D9FF", line="FFFFFF", connector="curve", label="tag", deco="bubbles",
          deco_color="FFFFFF", deco_alpha=0.16, shadow="2E0A5E", shadow_alpha=0.30, lights="soft",
          panel_shadow=0.18),
    Style("moviy", "Yorqin moviy", bg="0EA5E9", bg2="1D4ED8", bg_angle=135, ink="FFFFFF", body="E6F6FF",
          muted="BFE6FB", accent="FDE047", panel="FFFFFF", panel_alpha=0.16, pill="FFFFFF", pill_ink="1D4ED8",
          pill_line="FFFFFF", latin="D6EEFF", line="FFFFFF", connector="curve", label="tag", deco="waves",
          deco_color="FFFFFF", deco_alpha=0.14, shadow="0B2A6B", shadow_alpha=0.30, lights="soft",
          panel_shadow=0.18),
    Style("tropik", "Tropik yashil", bg="10B981", bg2="0F766E", bg_angle=140, ink="FFFFFF", body="E7FBF3",
          muted="BDEFD9", accent="FEF08A", panel="FFFFFF", panel_alpha=0.16, pill="FFFFFF", pill_ink="0F766E",
          pill_line="FFFFFF", latin="D4F5E7", line="FFFFFF", connector="curve", label="tag", deco="corner",
          deco_color="FFFFFF", deco_alpha=0.22, shadow="064E3B", shadow_alpha=0.30, lights="soft",
          panel_shadow=0.18),
]}
DEFAULT_STYLE = "osmon"
# Bot tugmalaridagi nomlar (o'zbekchasi — `Style.uz`).
STYLE_NAMES = {
    "ru": {"klinik": "Клинический тёмный", "kobalt": "Кобальт", "atlas": "Атлас (книга)", "rentgen": "Рентген",
           "vitrina": "Музейная витрина", "laboratoriya": "Лаборатория", "zumrad": "Изумруд", "pastel": "Пастель",
           "okean": "Океан", "grafit": "Графит", "oq": "Белый минимал", "shafaq": "Закат",
           "osmon": "Небесно-голубой", "yashil": "Свежая зелень", "quyosh": "Солнечный жёлтый",
           "marjon": "Коралловый красный", "gul": "Розовый цветок", "binafsha": "Фиолетовый", "klassik": "Классика",
           "mint": "Мята", "apelsin": "Апельсин", "aurora": "Аврора", "moviy": "Ярко-синий",
           "tropik": "Тропический зелёный", "tungi": "Ночной синий"},
    "en": {"klinik": "Clinical dark", "kobalt": "Cobalt", "atlas": "Atlas (book)", "rentgen": "X-ray",
           "vitrina": "Museum showcase", "laboratoriya": "Laboratory", "zumrad": "Emerald", "pastel": "Pastel",
           "okean": "Ocean", "grafit": "Graphite", "oq": "White minimal", "shafaq": "Sunset",
           "osmon": "Sky blue", "yashil": "Fresh green", "quyosh": "Sunny yellow", "marjon": "Coral red",
           "gul": "Pink blossom", "binafsha": "Violet", "klassik": "Classic", "mint": "Mint", "apelsin": "Orange",
           "aurora": "Aurora", "moviy": "Bright blue", "tropik": "Tropical green", "tungi": "Night blue"},
    "kk": {"klinik": "Клиникалық қараңғы", "kobalt": "Кобальт", "atlas": "Атлас (кітап)", "rentgen": "Рентген",
           "vitrina": "Мұражай витринасы", "laboratoriya": "Зертхана", "zumrad": "Зүмірет", "pastel": "Пастель",
           "okean": "Мұхит", "grafit": "Графит", "oq": "Ақ минимал", "shafaq": "Шапақ",
           "osmon": "Аспан көк", "yashil": "Жап-жасыл", "quyosh": "Күн сары", "marjon": "Маржан қызыл",
           "gul": "Қызғылт гүл", "binafsha": "Күлгін", "klassik": "Классика", "mint": "Жалбыз", "apelsin": "Апельсин",
           "aurora": "Аврора", "moviy": "Ашық көк", "tropik": "Тропикалық жасыл", "tungi": "Түнгі көк"},
}
STYLE_EMOJI = {"klinik": "🌌", "kobalt": "🔷", "atlas": "📖", "rentgen": "🩻", "vitrina": "🏛", "laboratoriya": "🧪",
               "zumrad": "💚", "pastel": "🌸", "okean": "🌊", "grafit": "⚫", "oq": "⚪", "shafaq": "🌅",
               "osmon": "🩵", "yashil": "🌿", "quyosh": "☀️", "marjon": "❤️", "gul": "🌷", "binafsha": "💜",
               "klassik": "🎩", "mint": "🍃", "apelsin": "🍊", "aurora": "🌈", "moviy": "💙", "tropik": "🌴"}
# Qora/to'q fonli uslublar — mijozga taklif qilinmaydi (eski taqdimotlar uchun ta'rifi qoladi).
DARK_STYLES = ("klinik", "rentgen", "vitrina", "zumrad", "okean", "grafit", "shafaq")
# Tanlov tartibi (botda va saytda): faqat yorqin va ochiq uslublar; eng to'qi — ko'k.
STYLE_ORDER = ("osmon", "yashil", "quyosh", "marjon", "gul", "binafsha", "klassik", "mint", "apelsin", "aurora",
               "moviy", "tropik", "kobalt", "pastel", "atlas", "laboratoriya", "oq")
# Mijoz uslub tanlamasa («avtomatik») — faqat shulardan: qora/to'q fonli taqdimot o'zi chiqmaydi.
AUTO_STYLES = ("osmon", "yashil", "quyosh", "marjon", "gul", "binafsha", "klassik", "mint", "apelsin", "aurora",
               "moviy", "tropik", "kobalt", "pastel", "atlas", "laboratoriya")


def style_name(key: str, lang: str = "uz") -> str:
    if lang in STYLE_NAMES:
        return STYLE_NAMES[lang].get(key, key)
    return STYLES[key].uz if key in STYLES else {"tungi": "Tungi ko'k"}.get(key, key)


def style(key: Optional[str]) -> Style:
    return STYLES.get(key or "", STYLES[DEFAULT_STYLE])


def _hsl(hex_color: str):
    import colorsys
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)


def _hex(h: float, l: float, s: float) -> str:
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def tone(hex_color: str, kind: str) -> str:
    """3D model rangi uslubga moslanadi: real — atlas rangi, pastel — och va yumshoq (videodagi kabi),
    ivory — muzey haykali (fil suyagi), xray — rentgen (ko'kish nur), warm — iliqroq va to'qroq."""
    if kind == "real" or not kind:
        return hex_color
    h, l, s = _hsl(hex_color)
    if kind == "pastel":
        return _hex(h, l + (0.86 - l) * 0.42, s * 0.78)
    if kind == "ivory":
        # fil suyagi rangi, lekin asl rangdan ozgina iz qoladi — organlar bir-biridan ajralib turadi
        hx = hex_color.lstrip("#")
        r, g, b = (int(hx[i:i + 2], 16) for i in (0, 2, 4))
        ir, ig, ib = 0xEC, 0xE2, 0xCF
        # suyak (oqish, rangsiz) — deyarli fil suyagi; mushak, tomir (to'yingan rang) — rangi ko'proq qoladi,
        # aks holda suyak ustidagi mushak ajralmay, hammasi bir xil oq ko'rinadi
        k = 0.2 + 0.32 * s
        return "#%02X%02X%02X" % (round(ir + (r - ir) * k), round(ig + (g - ig) * k), round(ib + (b - ib) * k))
    if kind == "xray":
        # bitta rang emas: arteriya (qizil) — oqish-zangori, vena (ko'k) — to'q ko'k, suyak — deyarli oq
        import math as _m
        return _hex(0.53 + 0.05 * _m.cos(2 * _m.pi * h), 0.30 + l * 0.6, 0.45 + 0.2 * s)
    if kind == "warm":
        return _hex(h - 0.015, l * 0.96, min(1.0, s * 1.12))
    return hex_color


# ───────────────────────────────────────────── kompozitsiyalar

@dataclass(frozen=True)
class Layout:
    key: str
    title: Tuple[float, float, float, float]          # x, y, w, h
    body: Tuple[float, float, float, float]
    region: Tuple[float, float, float, float]         # model sig'adigan joy (yorliq bo'lsa)
    wide: Tuple[float, float, float, float]           # yorliqsiz slaydda
    area: Tuple[float, float, float, float]           # model chiqib turishi mumkin bo'lgan joy (matnga tegmaydi)
    labels_x: Tuple[float, float]
    labels_y: Tuple[float, float] = (0.6, H - 0.6)
    title_size: float = 34
    body_size: float = 16
    panel: Optional[Tuple[float, float, float, float]] = None   # matn ostidagi karta
    accent: Tuple[float, float] = (0.65, 0.75)                   # urg'u chizig'i joyi
    fill: float = 0.9
    zoom_limit: float = 2.2          # fokusga yaqinlashish: butun ko'rinishdan ko'pi bilan shuncha katta


LAYOUTS: Dict[str, Layout] = {lay.key: lay for lay in [
    # Chapda matn, o'ngda model (asosiy).
    Layout("chap_matn", title=(0.65, 1.05, 4.35, 1.7), body=(0.65, 2.9, 4.35, 3.6),
           region=(7.05, 0.6, 4.2, 6.3), wide=(5.4, 0.45, 7.5, 6.6), area=(5.15, -9, 99, 99),
           labels_x=(5.15, W - 0.2)),
    # O'ngda matn, chapda model — kompozitsiya almashganda model slayd bo'ylab suzib o'tadi.
    Layout("ong_matn", title=(8.6, 1.05, 4.2, 1.7), body=(8.6, 2.9, 4.2, 3.6),
           region=(2.05, 0.6, 4.2, 6.3), wide=(0.35, 0.45, 7.6, 6.6), area=(-99, -9, 8.25, 99),
           labels_x=(0.2, 8.2), accent=(8.6, 0.75)),
    # Model markazda, ikki yonida yorliqlar; sarlavha tepada, matn pastki chapda.
    Layout("markaz", title=(0.65, 0.5, 6.5, 0.9), body=(0.65, 4.5, 3.55, 2.5),
           region=(4.75, 0.9, 4.1, 6.2), wide=(4.4, 0.8, 5.4, 6.5), area=(4.35, 1.35, 99, 99),
           labels_x=(0.25, W - 0.25), labels_y=(1.6, 4.2), title_size=30, body_size=13, accent=(0.65, 0.35)),
    # Katta model (chetidan chiqib turadi), sarlavha tepada, matn yarim shaffof kartada.
    Layout("qahramon", title=(0.65, 1.0, 4.45, 2.3), body=(0.85, 4.75, 4.1, 2.0),
           region=(5.6, 0.1, 7.3, 7.3), wide=(4.8, 0.0, 8.3, 7.5), area=(5.2, 0.0, W - 0.05, H - 0.05),
           labels_x=(5.2, W - 0.2), title_size=40, body_size=14, panel=(0.55, 4.5, 4.7, 2.5), fill=0.97,
           zoom_limit=1.0),
    # Matn kartada (chap), model o'ngda.
    Layout("karta", title=(0.85, 1.0, 4.3, 1.7), body=(0.85, 2.85, 4.3, 3.6),
           region=(7.3, 0.6, 4.1, 6.3), wide=(5.9, 0.45, 7.1, 6.6), area=(5.75, -9, 99, 99),
           labels_x=(5.75, W - 0.2), panel=(0.45, 0.45, 5.05, 6.6), accent=(0.85, 0.75)),
    # Model tepada, matn pastki tasmada (ikki ustun).
    Layout("pastki", title=(0.65, 5.4, 4.6, 1.5), body=(5.6, 5.45, 7.1, 1.75),
           region=(4.55, 0.2, 4.3, 4.85), wide=(2.2, 0.2, 8.9, 4.85), area=(-99, -9, 99, 5.15),
           labels_x=(0.3, W - 0.3), labels_y=(0.45, 4.8), title_size=28, body_size=13, accent=(0.65, 5.15)),
]}
LAYOUT_ORDER = ("chap_matn", "ong_matn", "markaz", "qahramon", "karta", "pastki")


def layout(key: Optional[str]) -> Layout:
    return LAYOUTS.get(key or "", LAYOUTS["chap_matn"])


# ───────────────────────────────────────────── chizish yordamchilari

def rgb(hex_color: str) -> RGBColor:
    h = hex_color.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _alpha(shape, alpha: float) -> None:
    fill = shape._element.spPr.find(qn("a:solidFill"))
    if fill is None or not len(fill) or alpha >= 1:
        return
    node = etree.SubElement(fill[0], qn("a:alpha"))
    node.set("val", str(int(max(0.0, min(1.0, alpha)) * 100000)))


def _soft_edge(shape, inches: float) -> None:
    sp = shape._element.spPr
    eff = sp.find(qn("a:effectLst"))
    if eff is None:
        eff = etree.SubElement(sp, qn("a:effectLst"))
    node = etree.SubElement(eff, qn("a:softEdge"))
    node.set("rad", str(int(Inches(inches))))


def outer_shadow(shape, color: str, alpha: float, blur: float = 0.28, dist: float = 0.07) -> None:
    """Pastga tushgan yumshoq soya (PowerPoint «Tashqi soya»). Bezak, karta va panellar uchun."""
    sp = shape._element.spPr
    eff = sp.find(qn("a:effectLst"))
    if eff is None:
        eff = etree.SubElement(sp, qn("a:effectLst"))
    node = etree.Element(qn("a:outerShdw"))
    node.set("blurRad", str(int(Inches(blur))))
    node.set("dist", str(int(Inches(dist))))
    node.set("dir", "5400000")
    node.set("algn", "t")
    node.set("rotWithShape", "0")
    clr = etree.SubElement(node, qn("a:srgbClr"))
    clr.set("val", color.lstrip("#").upper())
    etree.SubElement(clr, qn("a:alpha")).set("val", str(int(max(0.0, min(1.0, alpha)) * 100000)))
    soft = eff.find(qn("a:softEdge"))                 # sxema tartibi: outerShdw softEdge dan oldin
    if soft is not None:
        soft.addprevious(node)
    else:
        eff.append(node)


def shape(slide, name: str, kind, x, y, w, h, color: str, *, alpha: float = 1.0, rotation: float = 0.0,
          soft: float = 0.0, line: Optional[str] = None, line_pt: float = 0.0, round_: Optional[float] = None,
          fill: bool = True, shadow: Optional[Tuple[str, float]] = None):
    """Oddiy shakl (Morph uchun nomi `name`). kind — MSO_SHAPE qiymati. shadow — (rang, shaffoflik): ostidagi
    yumshoq soya (shakl sahifadan "ko'tarilib" turadi)."""
    sp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(max(w, 0.01)), Inches(max(h, 0.01)))
    sp.name = name
    if round_ is not None and len(sp.adjustments):
        sp.adjustments[0] = max(0.0, min(0.5, round_))
    if fill:
        sp.fill.solid()
        sp.fill.fore_color.rgb = rgb(color)
        _alpha(sp, alpha)
    else:
        sp.fill.background()
    if line:
        sp.line.color.rgb = rgb(line)
        sp.line.width = Pt(line_pt or 1)
    else:
        sp.line.fill.background()
    sp.shadow.inherit = False
    if rotation:
        sp.rotation = rotation
    if shadow and shadow[1] > 0:
        outer_shadow(sp, shadow[0], shadow[1])
    if soft:
        _soft_edge(sp, soft)
    if sp.has_text_frame:
        sp.text_frame.text = ""
    return sp


def _wrapped_lines(text: str, per_line: int) -> int:
    """So'zlar bo'yicha o'ralganda qatorlar soni (so'z bo'linmaydi)."""
    lines = 0
    for para in str(text or "").split("\n") or [""]:
        used, count = 0, 1
        for word in para.split():
            need = len(word) + (1 if used else 0)
            if used and used + need > per_line:
                count, used = count + 1, len(word)
            else:
                used += need
        lines += count
    return lines


# ───────────────────────────────────────────── matnni o'lchash (haqiqiy shrift eni)
#
# Ilgari matn sig'ishi harflar soni × 0.53 em bilan taxmin qilinardi. So'z bo'linmasligi va sayt ko'rinishini
# chizadigan LibreOffice "Segoe UI" o'rniga kengroq shrift qo'yishi hisobga olinmasdi: oxirgi qatorlar qutidan
# chiqib, sahifa raqami yoki kasallik rasmi ustiga tushardi. Endi har so'z haqiqiy shriftda o'lchanadi (kengroq
# DejaVu — u sig'sa, PowerPoint'dagi Segoe UI ham, LibreOffice ham sig'adi).

_MEASURE_FONTS = {
    (False, False): ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Inter-Regular.otf"),
    (False, True): ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Inter-Bold.otf"),
    (True, False): ("DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"),
    (True, True): ("DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"),
}
_SERIF = ("georgia", "times", "garamond", "cambria", "serif", "book antiqua", "palatino")
_font_cache: Dict[Tuple[bool, bool], object] = {}


def _measure_font(font: str, bold: bool):
    """O'lchash shrifti (PIL, 100 pt) yoki None (topilmasa — taxminiy em ishlatiladi)."""
    serif = any(k in (font or "").lower() for k in _SERIF)
    key = (serif, bool(bold))
    if key not in _font_cache:
        found = None
        try:
            from PIL import ImageFont

            for name in _MEASURE_FONTS[key]:
                for folder in ("", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/truetype/liberation/",
                               "/usr/share/fonts/opentype/inter/"):
                    try:
                        found = ImageFont.truetype(folder + name, 100)
                        break
                    except OSError:
                        continue
                if found:
                    break
        except ImportError:
            found = None
        _font_cache[key] = found
    return _font_cache[key]


# So'zlar orasida bo'sh joy qo'yilmaydigan yozuvlar (xitoy, yapon, koreys bo'g'inlari ham qatorda istalgan belgida
# bo'linadi; tay, lao, kxmer, birma — so'z chegarasida, lekin bo'sh joysiz): har belgi alohida «so'z» deb o'lchanadi.
# Aks holda butun gap bitta uzun so'z bo'lib qolardi va matn eng kichik o'lchamga tushardi.
_NO_SPACE = re.compile(r"[\u0E00-\u0EFF\u1000-\u109F\u1780-\u17FF\u2E80-\u2FFF\u3000-\u30FF\u3100-\u31FF"
                       r"\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]")


def _pieces(word: str) -> List[Tuple[str, bool]]:
    """So'z bo'laklari: (matn, oldidan bo'sh joy kerakmi). Bo'sh joysiz yozuv belgilari — alohida bo'lak."""
    if not _NO_SPACE.search(word):
        return [(word, True)]
    out: List[Tuple[str, bool]] = []
    buf = ""
    for ch in word:
        if _NO_SPACE.match(ch):
            if buf:
                out.append((buf, not out))
                buf = ""
            out.append((ch, not out))
        else:
            buf += ch
    if buf:
        out.append((buf, not out))
    return out


def em_lines(text: str, w: float, size: float, em: float) -> int:
    """Shriftsiz taxmin: o'rtacha harf eni `em` (em ulushida) bilan necha qator. Xitoy/yapon/koreys belgilari —
    to'liq em va istalgan belgida bo'linadi (ilgari bo'sh joysiz gap bitta so'z sanalib, bir qator chiqardi)."""
    limit = max(em, w * 72.0 / size)
    lines = 0
    for para in str(text or "").split("\n"):
        used, count = 0.0, 1
        for word in para.split():
            for piece, spaced in _pieces(word):
                pw = sum(1.0 if unicodedata.east_asian_width(c) in ("W", "F") else em for c in piece)
                gap = em if (used and spaced) else 0.0
                if used and used + gap + pw > limit:
                    count, used = count + 1, pw
                else:
                    used += gap + pw
        lines += count
    return max(1, lines)


def text_lines(text: str, w: float, size: float, font: str = "", bold: bool = False) -> Optional[int]:
    """`w` dyuym enli qutida `size` pt matn necha qatorga o'raladi (so'z bo'linmaydi). Uzun so'z bir qatorga
    sig'masa — None (bunday o'lchamda so'z bo'linib ketadi). Xitoy/yapon/koreys belgilari to'liq em kengligida
    (o'lchash shriftida ular yo'q — taxmin kam chiqardi) va istalgan belgida bo'linadi."""
    f = _measure_font(font, bold)
    limit = w * 72.0
    if f is None:
        base = lambda s: len(s) * size * (0.62 if bold else 0.58)   # noqa: E731
    else:
        base = lambda s: f.getlength(s) * size / 100.0              # noqa: E731

    def width(s: str) -> float:
        wide = [c for c in s if unicodedata.east_asian_width(c) in ("W", "F")]     # koreys bo'g'inlari ham
        rest = "".join(c for c in s if unicodedata.east_asian_width(c) not in ("W", "F"))
        return size * len(wide) + (base(rest) if rest else 0.0)

    space = width(" ")
    lines = 0
    for para in str(text or "").split("\n") or [""]:
        used, count = 0.0, 1
        for word in para.split():
            for piece, spaced in _pieces(word):
                wl = width(piece)
                if wl > limit:
                    return None
                gap = space if (used and spaced) else 0.0
                if used and used + gap + wl > limit:
                    count, used = count + 1, wl
                else:
                    used += gap + wl
        lines += count
    return lines


def fit_text(text: str, w: float, h: float, start: float, smallest: float, line: float, font: str = "",
             bold: bool = False) -> Tuple[float, bool]:
    """Qutiga sig'adigan eng katta o'lcham (yarim pt qadam bilan). Qaytaradi: (o'lcham, sig'dimi)."""
    size = float(start)
    while size >= smallest - 1e-6:
        n = text_lines(text, w, size, font, bold)
        if n is not None and n * size * line / 72.0 <= h:
            return size, True
        size -= 0.5
    return float(smallest), False


def fit_title(text: str, w: float, h: float, start: float, smallest: float, line: float, wide: bool) -> float:
    """Sarlavha o'lchami: qutiga sig'sin VA eng uzun so'z bir qatorga sig'sin. Ilgari faqat harflar soni
    hisoblanardi: «TAYANCH-HARAKATLANISH» kabi uzun so'z qator oxirida bo'linib, «…HARAKATLANIS / H» chiqardi."""
    em = 0.66 if wide else 0.56                   # bosh harfli qalin sarlavha kengroq
    longest = max((len(word) for word in str(text or "").split()), default=1)
    size = start
    while size > smallest:
        per_line = max(1, int(w * 72 / (size * em)))
        if longest <= per_line and _wrapped_lines(text, per_line) * size * line / 72 <= h:
            return size
        size -= 1
    return smallest


def textbox(slide, name: str, x, y, w, h, value: str, *, size: float, color: str, font: str,
            bold: bool = False, italic: bool = False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
            smallest: Optional[float] = None, line: float = 1.15, caps: bool = False):
    from services.pro3d.build import fit_size

    value = str(value or "")
    if caps:
        value = value.upper()
    if smallest and bold:                         # sarlavha: so'z bo'linmasin
        size = min(fit_title(value, w, h, size, smallest, line + 0.06, caps),
                   fit_text(value, w, h, size, smallest, line + 0.06, font, True)[0])
    elif smallest:
        size = min(fit_size(value, w, h, size, smallest, line + 0.06),
                   fit_text(value, w, h, size, smallest, line + 0.06, font, bold)[0])
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tb.name = name
    frame = tb.text_frame
    frame.word_wrap = True
    frame.auto_size = None
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = anchor
    for index, part in enumerate(value.split("\n")):
        para = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        para.alignment = align
        para.line_spacing = line
        run = para.add_run()
        run.text = part
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = rgb(color)
    return tb


def background(slide, st: Style) -> None:
    fill = slide.background.fill
    if st.bg2:
        fill.gradient()
        fill.gradient_angle = st.bg_angle
        stops = fill.gradient_stops
        stops[0].color.rgb = rgb(st.bg)
        stops[0].position = 0.0
        stops[1].color.rgb = rgb(st.bg2)
        stops[1].position = 1.0
    else:
        fill.solid()
        fill.fore_color.rgb = rgb(st.bg)


# ───────────────────────────────────────────── fon bezaklari (Morph bilan harakatlanadi)

def _rng(seed: int) -> random.Random:
    return random.Random(seed * 7919 + 17)


def deco_specs(st: Style, lay: Layout, variant: int, model_box: Tuple[float, float, float, float]) -> List[dict]:
    """Bezak shakllari ro'yxati. Soni va nomlari uslubga bog'liq (har slaydda bir xil) — joyi, o'lchami va
    burchagi `variant` ga qarab o'zgaradi: Morph ularni slayddan slaydga suradi, aylantiradi, kattalashtiradi."""
    r = _rng(variant)
    cx = (model_box[0] + model_box[2]) / 2
    cy = (model_box[1] + model_box[3]) / 2
    out: List[dict] = []
    c, a = st.deco_color, st.deco_alpha
    if st.deco == "band":            # qiya shaffof yorug'lik tasmalari (videodagi kabi)
        angle = r.choice((-24, -18, -30, 20, 26))
        x0 = r.uniform(3.0, 8.0)
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=x0, y=-3.0, w=r.uniform(2.6, 4.2), h=H + 6, color=c,
                        alpha=a, rotation=angle))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=x0 + r.uniform(3.2, 5.0), y=-3.0, w=r.uniform(0.5, 1.2),
                        h=H + 6, color=c, alpha=a * 0.8, rotation=angle))
    elif st.deco == "orbs":          # yumshoq doiralar
        for k in range(3):
            d = r.uniform(1.6, 4.6) if k else r.uniform(4.5, 7.0)
            x = cx - d / 2 + r.uniform(-3.5, 3.5) if k else cx - d / 2
            y = cy - d / 2 + r.uniform(-2.8, 2.8) if k else cy - d / 2
            out.append(dict(kind=MSO_SHAPE.OVAL, x=x, y=y, w=d, h=d, color=c, alpha=a * (1.0 if k else 0.8),
                            soft=d * 0.18))
    elif st.deco == "blob":          # katta yumaloq dog'lar
        for k in range(2):
            w = r.uniform(4.5, 8.0)
            h = w * r.uniform(0.6, 0.9)
            out.append(dict(kind=MSO_SHAPE.OVAL, x=r.uniform(-2.5, W - w + 2.5), y=r.uniform(-2.5, H - h + 2.5),
                            w=w, h=h, color=c, alpha=a, rotation=r.uniform(-30, 30), soft=0.6))
    elif st.deco == "spot":          # muzey nuri: model ortida yorug' dog'
        d = max(model_box[2] - model_box[0], model_box[3] - model_box[1]) * 1.25 + 1.0
        out.append(dict(kind=MSO_SHAPE.OVAL, x=cx - d / 2, y=cy - d * 0.45, w=d, h=d * 0.9, color=c, alpha=a,
                        soft=d * 0.3))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=cx - 0.02, y=-0.2, w=0.04, h=0.5, color=st.accent, alpha=0.6))
    elif st.deco == "frame":         # atlas: ingichka ramka va burchak belgilar
        inset = r.choice((0.28, 0.34, 0.4))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=inset, y=inset, w=W - 2 * inset, h=H - 2 * inset, color=c,
                        fill=False, line=c, line_pt=0.75))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=r.uniform(5.5, 11.5), y=H - inset - 0.04, w=1.2, h=0.04,
                        color=st.accent, alpha=1.0))
    elif st.deco == "grid":          # rentgen: gorizontal skaner chiziqlari
        for k in range(5):
            y = r.uniform(0.3, H - 0.3)
            out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=-0.2, y=y, w=W + 0.4, h=0.012 if k % 2 else 0.025,
                            color=c, alpha=a * (1.6 if k == 0 else 1.0)))
    elif st.deco == "stripes":       # grafit: qiya chiziqlar
        angle = r.choice((32, 38, -32))
        x0 = r.uniform(8.0, 11.5)
        for k in range(3):
            out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=x0 + k * 0.55, y=-2.0, w=0.12, h=H + 4, color=c,
                            alpha=a * (1.6 - 0.4 * k), rotation=angle))
    elif st.deco == "lines":         # tungi ko'k: qiya nur chiziqlari, yorug' izlar va nuqtalar — Morph ularni suradi
        angle = r.uniform(-30, -14)
        for k in range(4):
            out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=r.uniform(-2.0, W - 1.0), y=-4.0, w=(0.035, 0.018, 0.05, 0.012)[k],
                            h=H + 8, color=c, alpha=a * (1.0, 0.7, 0.45, 0.9)[k], rotation=angle + r.uniform(-4, 4)))
        for k in range(2):
            w = r.uniform(3.5, 7.5)
            out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=r.uniform(-1.0, W - w + 1.0), y=r.uniform(0.4, H - 0.4), w=w,
                            h=0.018, color=c, alpha=a * 1.3))
        d = max(model_box[2] - model_box[0], model_box[3] - model_box[1]) * 1.1 + 1.0
        out.append(dict(kind=MSO_SHAPE.OVAL, x=cx - d / 2 + r.uniform(-0.6, 0.6), y=cy - d / 2 + r.uniform(-0.4, 0.4),
                        w=d, h=d, color=c, alpha=a * 0.45, soft=d * 0.3))
        for k in range(4):                # nuqtalar faqat chetlarda — matn ustiga tushmaydi
            s = r.uniform(0.06, 0.12)
            x, y = (r.uniform(0.2, W - 0.2), r.choice((r.uniform(0.15, 0.45), r.uniform(H - 0.4, H - 0.15)))) if k % 2 \
                else (r.choice((r.uniform(0.15, 0.45), r.uniform(W - 0.45, W - 0.15))), r.uniform(0.3, H - 0.3))
            out.append(dict(kind=MSO_SHAPE.OVAL, x=x, y=y, w=s, h=s, color=st.accent, alpha=r.uniform(0.55, 0.95)))
    elif st.deco in ("bubbles", "waves", "corner", "ribbon", "arc", "card", "frame2"):
        out.extend(_bright_deco(st, r, model_box))
    if not st.light and st.key not in DARK_STYLES:
        # Rangli (ko'k, binafsha, yashil) fonda model ortida yorug' nur — ko'k sayyora ham fondan ajralib turadi.
        d = max(model_box[2] - model_box[0], model_box[3] - model_box[1]) * 1.15 + 0.8
        out.insert(0, dict(kind=MSO_SHAPE.OVAL, x=cx - d / 2, y=cy - d / 2, w=d, h=d, color="FFFFFF", alpha=0.36,
                           soft=0.9, fit="halo"))
    for k, spec in enumerate(out):
        spec["name"] = f"!!deco_{k}"
    return out


def _bright_deco(st: Style, r: random.Random, model_box: Tuple[float, float, float, float]) -> List[dict]:
    """Yorqin uslublar bezaklari: pufakchalar, to'lqinlar, burchak shakllari, kamar, yoy, soyali karta, ramka.

    Kuchli rangli shakllar slayd chetlarida yoki 3D model ortida turadi — matn (odatda chapda va yuqorida),
    sahifa raqami (chap past, o'ng yuqori) ustiga tushmaydi. Shakllar soni har slaydda bir xil (Morph suradi)."""
    left, top, right, bottom = model_box
    cx, cy = (left + right) / 2, (top + bottom) / 2
    size = max(right - left, bottom - top)
    c, a, acc = st.deco_color, st.deco_alpha, st.accent
    sh = (st.shadow, 0.22 if st.light else 0.30)
    out: List[dict] = []
    if st.deco == "bubbles":          # model ortida katta yumshoq doira + chetlarda soyali pufakchalar
        d = size * 1.05 + 1.2
        out.append(dict(kind=MSO_SHAPE.OVAL, x=cx - d / 2 + r.uniform(-0.4, 0.4), y=cy - d / 2 + r.uniform(-0.3, 0.3),
                        w=d, h=d, color=c, alpha=a))
        spots = [(r.uniform(W - 1.9, W - 0.9), r.uniform(H - 1.9, H - 1.1), r.uniform(0.7, 1.1)),
                 (r.uniform(W - 3.6, W - 2.6), r.uniform(-0.35, 0.05), r.uniform(0.35, 0.55)),
                 (r.uniform(-0.6, -0.2), r.uniform(H - 1.6, H - 0.9), r.uniform(1.1, 1.5))]
        for k, (x, y, s_) in enumerate(spots):
            out.append(dict(kind=MSO_SHAPE.OVAL, x=x, y=y, w=s_, h=s_, color=c if k != 1 else acc,
                            alpha=min(0.95, a * 3.2) if k != 1 else 0.9, shadow=sh))
        ring = r.uniform(1.5, 2.2)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=cx + d * 0.25, y=cy - d * 0.55, w=ring, h=ring, color=c,
                        fill=False, line=c, line_pt=2.25))
    elif st.deco == "waves":          # pastki o'ng chetda qatlamli to'lqinlar va nuqta panjara
        w1 = r.uniform(9.0, 11.0)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=W - w1 + r.uniform(0.8, 2.0), y=H - 1.05 + r.uniform(-0.1, 0.1),
                        w=w1, h=2.6, color=c, alpha=a, rotation=r.uniform(-4, -1)))
        w2 = r.uniform(7.0, 8.5)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=W - w2 + r.uniform(1.2, 2.4), y=H - 0.62 + r.uniform(-0.06, 0.06),
                        w=w2, h=2.2, color=c, alpha=min(0.95, a * 2.2), rotation=r.uniform(-6, -2), shadow=sh))
        gx, gy = W - 0.95, r.uniform(2.0, 2.8)
        for k in range(8):
            out.append(dict(kind=MSO_SHAPE.OVAL, x=gx + (k % 2) * 0.32, y=gy + (k // 2) * 0.32, w=0.09, h=0.09,
                            color=acc, alpha=0.55))
    elif st.deco == "corner":         # pastki o'ng burchakda romblar, chap chetda urg'u chizig'i
        s1 = r.uniform(2.6, 3.2)
        out.append(dict(kind=MSO_SHAPE.DIAMOND, x=W - s1 * 0.55, y=H - s1 * 0.55, w=s1, h=s1, color=c,
                        alpha=a, shadow=sh))
        s2 = s1 * 1.55
        out.append(dict(kind=MSO_SHAPE.DIAMOND, x=W - s2 * 0.62, y=H - s2 * 0.5, w=s2, h=s2, color=c,
                        alpha=a * 0.28))
        s3 = r.uniform(1.0, 1.4)
        out.append(dict(kind=MSO_SHAPE.DIAMOND, x=W - s1 * 0.55 - s3 * 0.9, y=H - s3 * 0.85, w=s3, h=s3,
                        color=c, fill=False, line=acc if st.light else c, line_pt=2.0))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=0, y=r.uniform(0.55, 0.85), w=0.14, h=r.uniform(1.1, 1.6),
                        color=acc))
    elif st.deco == "ribbon":         # model ortidan o'tadigan qiya kamar va ingichka yo'l
        angle = r.choice((-22, -18, -26))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=cx - 1.9 + r.uniform(-0.4, 0.4), y=-3.0, w=3.8, h=H + 6, color=c,
                        alpha=a, rotation=angle))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=cx + 2.2 + r.uniform(-0.2, 0.3), y=-3.0, w=1.1, h=H + 6,
                        color=c, alpha=a * 0.6, rotation=angle))
        d = r.uniform(0.7, 1.0)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=W - d - r.uniform(0.3, 0.7), y=H - d - r.uniform(0.25, 0.5), w=d, h=d,
                        color=acc, alpha=0.9, shadow=sh))
    elif st.deco == "arc":            # model atrofida qalin halqa, ichida yumshoq doira, halqada nuqta
        d = size * 1.1 + 1.0
        x, y = cx - d / 2 + r.uniform(-0.3, 0.3), cy - d / 2 + r.uniform(-0.3, 0.3)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=x + 0.35, y=y + 0.35, w=d - 0.7, h=d - 0.7, color=c, alpha=a))
        out.append(dict(kind=MSO_SHAPE.OVAL, x=x, y=y, w=d, h=d, color=c, fill=False, line=c, line_pt=5.0))
        ang = r.uniform(-2.4, -0.6)
        dot = 0.42
        out.append(dict(kind=MSO_SHAPE.OVAL, x=x + d / 2 + d / 2 * math.cos(ang) - dot / 2,
                        y=y + d / 2 + d / 2 * math.sin(ang) - dot / 2, w=dot, h=dot, color=acc, shadow=sh))
        out.append(dict(kind=MSO_SHAPE.OVAL, x=r.uniform(-1.4, -0.9), y=r.uniform(-1.4, -0.9), w=2.6, h=2.6,
                        color=c, alpha=a * 1.4))
    elif st.deco == "card":           # model ortida oq karta (soyali), burchagida rangli doiralar
        pad = 0.3
        x0, y0 = max(0.35, left - pad), max(0.35, top - pad)
        x1, y1 = min(W - 0.35, right + pad), min(H - 0.35, bottom + pad)
        out.append(dict(kind=MSO_SHAPE.ROUNDED_RECTANGLE, x=x0, y=y0, w=max(1.0, x1 - x0), h=max(1.0, y1 - y0),
                        color="FFFFFF", alpha=0.92, round=0.08, shadow=(st.shadow, 0.20), fit="model"))
        d = r.uniform(1.1, 1.5)
        out.append(dict(kind=MSO_SHAPE.OVAL, x=x1 - d * 0.55, y=y0 - d * 0.45, w=d, h=d, color=c, alpha=a))
        out.append(dict(kind=MSO_SHAPE.OVAL, x=x1 - d * 0.1, y=y0 + d * 0.3, w=d * 0.35, h=d * 0.35, color=acc,
                        alpha=0.9))
        out.append(dict(kind=MSO_SHAPE.OVAL, x=r.uniform(-1.0, -0.6), y=H - r.uniform(1.2, 1.6), w=2.2, h=2.2,
                        color=c, alpha=a * 0.6))
    elif st.deco == "frame2":         # klassik: qo'sh ramka, yuqorida va pastda kichik romb
        inset = 0.3
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=inset, y=inset, w=W - 2 * inset, h=H - 2 * inset, color=c,
                        fill=False, line=c, line_pt=1.5))
        out.append(dict(kind=MSO_SHAPE.RECTANGLE, x=inset + 0.09, y=inset + 0.09, w=W - 2 * inset - 0.18,
                        h=H - 2 * inset - 0.18, color=c, fill=False, line=acc, line_pt=0.6))
        out.append(dict(kind=MSO_SHAPE.DIAMOND, x=W / 2 - 0.1 + r.uniform(-3.5, 3.5), y=inset - 0.1, w=0.2, h=0.2,
                        color=acc))
        out.append(dict(kind=MSO_SHAPE.DIAMOND, x=W / 2 - 0.1 + r.uniform(-3.5, 3.5), y=H - inset - 0.1, w=0.2,
                        h=0.2, color=acc))
    return out


def draw_deco(slide, specs: List[dict]) -> List:
    shapes = []
    for s in specs:
        shapes.append(shape(slide, s["name"], s["kind"], s["x"], s["y"], s["w"], s["h"], s["color"],
                            alpha=s.get("alpha", 1.0), rotation=s.get("rotation", 0.0), soft=s.get("soft", 0.0),
                            line=s.get("line"), line_pt=s.get("line_pt", 0.0), fill=s.get("fill", True),
                            round_=s.get("round"), shadow=s.get("shadow")))
        if s.get("fit"):
            shapes[-1]._element.nvSpPr.cNvPr.set("descr", "fit-" + s["fit"])
    return shapes


def _deco_strong(sp) -> bool:
    """Ko'zga tashlanadigan bezak: kontur (halqa, romb) yoki deyarli to'liq rangli kichik/o'rta shakl.
    Katta shaffof dog'lar va slayd bo'yi ramkalar matn ostida qolsa ham o'qishga xalaqit bermaydi."""
    w, h = sp.width / 914400, sp.height / 914400
    if w > 6.0 or h > 6.0:
        return False
    sppr = sp._element.spPr
    ln = sppr.find(qn("a:ln"))
    if ln is not None and ln.find(qn("a:solidFill")) is not None and sppr.find(qn("a:noFill")) is not None:
        return True
    fill = sppr.find(qn("a:solidFill"))
    if fill is None or not len(fill):
        return False
    a = fill[0].find(qn("a:alpha"))
    return (int(a.get("val")) / 100000 if a is not None else 1.0) >= 0.45


def _box_of(sp) -> Tuple[float, float, float, float]:
    x, y = sp.left / 914400, sp.top / 914400
    return x, y, x + sp.width / 914400, y + sp.height / 914400


def _model_frames(slide) -> List[List[float]]:
    out = []
    for c in slide.shapes._spTree.iter(qn("p:cNvPr")):
        if not (c.get("name") or "").startswith(("!!m_", "!!m3d_")):
            continue
        frame = c.getparent().getparent()
        off, ext = frame.find(".//" + qn("a:off")), frame.find(".//" + qn("a:ext"))
        if off is None or ext is None:
            continue
        out.append([int(off.get("x")) / 914400, int(off.get("y")) / 914400, int(ext.get("cx")) / 914400,
                    int(ext.get("cy")) / 914400])
    return out


def fit_card(slide) -> None:
    """Modelga bog'liq bezaklar slayddagi haqiqiy 3D model joyiga moslanadi (kompozitsiya bergan taxminiy joy
    emas): «karta» (oq soyali karta) — eng katta model ortiga; «nur» (rangli fonda) — hamma modellar ortiga.
    Modelsiz slaydda ular slayd tashqarisiga chiqadi (nomi qoladi — Morph buzilmaydi)."""
    marked = [(sp, sp._element.nvSpPr.cNvPr.get("descr")) for sp in slide.shapes
              if (sp.name or "").startswith("!!deco_") and sp._element.nvSpPr.cNvPr.get("descr")]
    if not marked:
        return
    frames = _model_frames(slide)
    for sp, kind in marked:
        if not frames:
            sp.left = int(Inches(W + 1.0))
            continue
        if kind == "fit-model":
            x, y, w, h = max(frames, key=lambda b: b[2] * b[3])
            x0, y0 = max(0.35, x + w * 0.10), max(0.35, y + h * 0.10)      # ramkaning ko'rinadigan qismi
            x1, y1 = min(W - 0.35, x + w * 0.90), min(H - 0.35, y + h * 0.90)
            x1, y1 = max(x1, x0 + 1.0), max(y1, y0 + 1.0)
        else:                                                              # fit-halo: hamma modellar ortida
            x0 = min(b[0] + b[2] * 0.08 for b in frames)
            y0 = min(b[1] + b[3] * 0.08 for b in frames)
            x1 = max(b[0] + b[2] * 0.92 for b in frames)
            y1 = max(b[1] + b[3] * 0.92 for b in frames)
        sp.left, sp.top = int(Inches(x0)), int(Inches(y0))
        sp.width, sp.height = int(Inches(x1 - x0)), int(Inches(y1 - y0))


def clear_text(slide, margin: float = 0.12) -> int:
    """Matn (sarlavha, matn, raqam, yozuv) ustiga tushgan ko'zga tashlanadigan bezakni eng yaqin chetga suradi —
    shakl qisman slayd tashqarisiga chiqadi. Joy topilmasa — butunlay tashqariga (nomi qoladi: Morph buzilmaydi).
    Qaytaradi: surilgan bezaklar soni."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    fit_card(slide)

    texts = []
    for sp in slide.shapes:
        name = sp.name or ""
        if name.startswith("!!deco_") or name in ("!!shadow", "!!accent") or not getattr(sp, "has_text_frame", False):
            continue
        if sp.text_frame.text.strip():
            pass
        elif sp.shape_type != MSO_SHAPE_TYPE.AUTO_SHAPE or sp.fill.type is None:  # bo'sh kartochka/panel ham to'siq
            continue
        x0, y0, x1, y1 = _box_of(sp)
        if x1 <= 0 or x0 >= W:                    # slayd tashqarisida kutib turgan panel
            continue
        texts.append((x0 - margin, y0 - margin, x1 + margin, y1 + margin))
    hit = lambda b: any(b[0] < t[2] and t[0] < b[2] and b[1] < t[3] and t[1] < b[3] for t in texts)  # noqa: E731
    moved = 0
    for sp in slide.shapes:
        if not (sp.name or "").startswith("!!deco_") or not _deco_strong(sp):
            continue
        if sp._element.nvSpPr.cNvPr.get("descr"):     # model ortidagi karta/nur — model bilan turadi
            continue
        box = _box_of(sp)
        if not texts or not hit(box):
            continue
        w, h = box[2] - box[0], box[3] - box[1]
        best = None
        for t in texts:                           # har matn qutisidan to'rt tomonga surib ko'riladi
            for dx, dy in ((t[2] - box[0], 0), (t[0] - box[2], 0), (0, t[3] - box[1]), (0, t[1] - box[3])):
                nb = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
                vis_w = min(nb[2], W) - max(nb[0], 0)
                vis_h = min(nb[3], H) - max(nb[1], 0)
                if vis_w < min(w, 0.25) or vis_h < min(h, 0.25) or hit(nb):
                    continue
                cost = abs(dx) + abs(dy)
                if best is None or cost < best[0]:
                    best = (cost, dx, dy)
        if best is None:
            sp.left = int(Inches(W + 1.0))         # ko'rinmaydi, lekin Morph uchun nomi joyida
        else:
            sp.left = int(sp.left + Inches(best[1]))
            sp.top = int(sp.top + Inches(best[2]))
        moved += 1
    return moved


def ground_shadow(slide, st: Style, model_box: Tuple[float, float, float, float]):
    """Model ostidagi yumshoq soya — model havoda osilib turmaydi. Ochiq fonli uslublarda."""
    if st.shadow_alpha <= 0:
        return None
    left, top, right, bottom = model_box
    w = max(0.8, (right - left) * 0.75)
    if bottom > H - 0.1:                       # model pastki chetdan chiqib ketgan — soya ko'rinmaydi
        return None
    h = max(0.18, min(0.5, w * 0.12))
    return shape(slide, "!!shadow", MSO_SHAPE.OVAL, (left + right) / 2 - w / 2, bottom - h * 0.35, w, h,
                 st.shadow, alpha=st.shadow_alpha, soft=h * 0.45)


# ───────────────────────────────────────────── mualliflar slaydi (CC BY talabi)

CREDITS_TITLE = {"en": "3D model credits", "ru": "Авторы 3D-моделей", "kk": "3D модельдер авторлары",
                 "uz": "3D modellar mualliflari", "tr": "3B model kaynakları", "de": "3D-Modell-Nachweise",
                 "fr": "Crédits des modèles 3D", "es": "Créditos de los modelos 3D", "uk": "Автори 3D-моделей",
                 "pl": "Autorzy modeli 3D", "it": "Crediti dei modelli 3D", "pt": "Créditos dos modelos 3D"}
CREDITS_NOTE = {
    "en": "Models were adapted for this presentation (split into parts, recoloured, repositioned).",
    "ru": "Модели адаптированы для этой презентации (разделены на части, перекрашены, расположены заново).",
    "uz": "Modellar ushbu taqdimot uchun moslashtirilgan (qismlarga ajratilgan, bo'yalgan, joylashtirilgan).",
    "kk": "Модельдер осы презентацияға бейімделген (бөліктерге бөлінген, қайта боялған, орналастырылған).",
}
LICENSE_URLS = (("CC BY-SA 4.0", "creativecommons.org/licenses/by-sa/4.0"),
                ("CC BY-NC 4.0", "creativecommons.org/licenses/by-nc/4.0"),
                ("CC BY 4.0", "creativecommons.org/licenses/by/4.0"),
                ("CC0", "creativecommons.org/publicdomain/zero/1.0"))


def license_line(source: str) -> str:
    """«BodyParts3D 4.0 (DBCLS), CC BY 4.0» → manba, litsenziya va uning havolasi (CC BY shuni talab qiladi)."""
    source = str(source or "").strip()
    for name, url in LICENSE_URLS:
        if name in source and url not in source:
            return f"{source} — {url}"
    return source


def _lang_key(language: str) -> str:
    lang = (language or "en").lower()
    return "en" if lang.startswith("x-") else lang[:2]


def credits_slide(prs, st: Style, lines: Sequence[str], language: str = "en", note: bool = True):
    """Taqdimot oxirida mualliflar slaydi: sarlavha va manbalar ro'yxati (raqamlanmaydi, 3D modelsiz).
    Ro'yxat bo'sh bo'lsa — slayd qo'shilmaydi. Qaytaradi: slayd yoki None."""
    lines = [str(x).strip() for x in lines if str(x or "").strip()]
    if not lines:
        return None
    lang = _lang_key(language)
    width = prs.slide_width / 914400
    height = prs.slide_height / 914400
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    background(slide, st)
    x, w = 0.9, width - 1.8
    shape(slide, "!!accent", MSO_SHAPE.ROUNDED_RECTANGLE, x, 0.95, 0.9, 0.07, st.accent, round_=0.5)
    textbox(slide, "!!credits", x, 1.2, w, 0.8, CREDITS_TITLE.get(lang, CREDITS_TITLE["en"]), size=30,
            smallest=20, color=st.ink, font=st.head_font, bold=True, caps=st.title_caps)
    body = "\n".join("• " + line for line in lines)
    if note:
        body += "\n\n" + CREDITS_NOTE.get(lang, CREDITS_NOTE["en"])
    textbox(slide, "!!body", x, 2.25, w, height - 2.25 - 0.7, body, size=16, smallest=8, color=st.body,
            font=st.body_font, line=1.3)
    return slide
