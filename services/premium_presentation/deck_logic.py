"""Taqdimot mantig'ini tekshirish: takror, reja, jadval, diagramma.

Model slaydlarni 3 tadan bo'laklab yozadi va har bo'lak oldingilarning
matnini ko'rmaydi. Natijada:

  * reja slaydi (2-slayd) taqdimotda yo'q bo'limlarni sanardi;
  * bir xil mavzu ikki marta yozilardi (masalan 3- va 9-slaydda bir xil
    voqealar zanjiri);
  * o'rtada yana "Taqdimot rejasi" jadvali chiqib qolardi;
  * zich "tahlil jadvali" butun varaqni egallardi.

Bu modul hech narsani modeldan so'ramaydi — faqat yozilgan slaydlarni
o'qib, nimani qayta yozish kerakligini aytadi va rejani HAQIQIY slayd
sarlavhalaridan yig'adi.
"""

import difflib
import html
import re
from typing import Dict, List, Optional, Tuple

_TAG = re.compile(r"<[^>]+>")
_TITLE = re.compile(
    r'<h[12]\b[^>]*\bclass\s*=\s*["\'][^"\']*\btitle\b[^"\']*["\'][^>]*>(.*?)</h[12]>',
    re.IGNORECASE | re.DOTALL)
_WORD = re.compile(r"[^\W\d_]{4,}", re.UNICODE)

# "Taqdimot rejasi", "Reja", "Mundarija", "План", "Agenda"... — faqat 2-slayd.
_PLAN_TITLE = re.compile(
    r"^(?:taqdimot\s+|ish\s+)?(?:reja\w*|mundarija\w*|mazmun\w*|"
    r"(?:тақдимот\s+)?(?:режа\w*|мундарижа\w*)|"
    r"(?:презентация\s+)?(?:жоспар\w*|мазмұн\w*)|"
    r"(?:план\w*|содержани\w*|оглавлени\w*)(?:\s+презентации)?|"
    r"agenda|outline|contents|table\s+of\s+contents|presentation\s+(?:plan|outline))$",
    re.IGNORECASE)

PLAN_LABEL = {
    "uz": "Taqdimot rejasi",
    "uz-cyrl": "Тақдимот режаси",
    "kk": "Жоспар",
    "ru": "План презентации",
    "en": "Presentation outline",
}


def plain(body: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", body or ""))).strip()


def title_of(body: str) -> str:
    match = _TITLE.search(body or "")
    return plain(match.group(1)) if match else ""


def _norm(text: str) -> str:
    text = re.sub(r"[‘’ʻʼ′'`´]", "", (text or "").lower())
    return re.sub(r"[^\w]+", " ", text, flags=re.UNICODE).strip()


def is_plan_title(title: str) -> bool:
    return bool(_PLAN_TITLE.match(_norm(title)))


def similar_titles(first: str, second: str) -> bool:
    """Ikki sarlavha bir narsani aytadimi ("... e'lon qilinishi" ikki marta)."""
    a, b = _norm(first), _norm(second)
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = set(a.split()), set(b.split())
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    # Biri ikkinchisining davomi: "Davlat ramzlari" / "Davlat ramzlari qabul qilinishi"
    if len(short) >= 2 and short <= long and len(long) <= len(short) + 2:
        return True
    if len(short) >= 3 and short <= long:
        return True
    union = ta | tb
    if union and len(ta & tb) / len(union) >= 0.65:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.84


def _words(body: str) -> set:
    return {w.lower() for w in _WORD.findall(plain(body))}


def same_content(first: str, second: str) -> bool:
    """Ikki slaydning matni asosan bir xilmi (so'zlar ustma-ust tushishi)."""
    a, b = _words(first), _words(second)
    if len(a) < 12 or len(b) < 12:
        return False
    return len(a & b) / len(a | b) >= 0.5


_TASK = re.compile(r'<[^>]*class="[^"]*\bmisol-task\b[^"]*"[^>]*>(.*?)</(?:div|p)>', re.IGNORECASE | re.DOTALL)
# Masala shartidagi tenglama/ifoda: "x² - 7x + 10 = 0" — bo'shliqsiz, kichik harfda.
_MATH_TOKEN = re.compile(r"^[0-9a-zA-Z²³⁰-⁹₀-₉().,+\-−*/·=:]{1,14}$")


def _equations(text: str) -> List[str]:
    out, run = [], []
    for token in text.split() + [""]:
        if token and _MATH_TOKEN.match(token) and not re.search(r"[a-zA-Z]{3,}", token):
            run.append(token)
            continue
        expr = "".join(run).rstrip(".,:").lower().replace("−", "-")
        if "=" in expr and any(c.isdigit() for c in expr) and len(expr) >= 5:
            out.append(expr)
        run = []
    return out


def _task_key(body: str) -> str:
    found = _TASK.search(body or "")
    if not found:
        return ""
    text = plain(found.group(1))
    exprs = _equations(text)
    return max(exprs, key=len) if exprs else _norm(text)


def same_task(first: str, second: str) -> bool:
    """Ikki slaydda bir xil masala yechilganmi (bir xil tenglama yoki shart).

    Arzon model ikki "misol" slaydida bitta x² - 7x + 10 = 0 ni yechardi; atrofdagi matn biroz farq
    qilgani uchun so'zlar o'xshashligi buni ushlamasdi.
    """
    a, b = _task_key(first), _task_key(second)
    if not a or not b:
        return False
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


def duplicates(bodies: List[str], skip: Tuple[int, ...] = ()) -> Dict[int, int]:
    """{keyingi_takror_indeksi: avvalgisi}. Muqova (0), reja (1) va yakun tekshirilmaydi."""
    last = len(bodies) - 1
    found: Dict[int, int] = {}
    for later in range(2, last):
        if later in skip:
            continue
        for earlier in range(2, later):
            if same_task(bodies[earlier], bodies[later]):
                found[later] = earlier
                break
            if earlier in found:
                continue
            # Ikkalasi ham masala: takror faqat masalaning o'zi bir xil bo'lsa ("Amaliy masala 1" va
            # "Amaliy masala 2" sarlavhasi o'xshash, lekin masalalari boshqa).
            if _TASK.search(bodies[earlier]) and _TASK.search(bodies[later]):
                continue
            # Nazariya slaydi va undan keyingi shu mavzudagi masala ("Viet teoremasi" → "Misol: Viet
            # teoremasi") — takror emas, aniq fandagi to'g'ri zanjir.
            if bool(_TASK.search(bodies[earlier])) != bool(_TASK.search(bodies[later])) \
                    and not same_content(bodies[earlier], bodies[later]):
                continue
            if similar_titles(title_of(bodies[earlier]), title_of(bodies[later])) \
                    or same_content(bodies[earlier], bodies[later]):
                found[later] = earlier
                break
    return found


def stray_plans(bodies: List[str]) -> List[int]:
    """2-slayddan boshqa joydagi "reja" slaydlari (o'rtada yoki oxirda takrorlangan)."""
    return [i for i, body in enumerate(bodies)
            if i != 1 and i != 0 and is_plan_title(title_of(body))]


# ───────────────────────────────────────────────────────────── jadval

_ROW = re.compile(r"<tr\b.*?</tr>", re.IGNORECASE | re.DOTALL)
_CELL = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", re.IGNORECASE | re.DOTALL)


def table_stats(body: str) -> Optional[Tuple[int, int, int]]:
    """(qatorlar, ustunlar, eng uzun katak so'zlari) — jadval yo'q bo'lsa None."""
    if "<table" not in (body or "").lower():
        return None
    rows = _ROW.findall(body)
    cells = [[plain(c) for c in _CELL.findall(row)] for row in rows]
    cells = [row for row in cells if row]
    if not cells:
        return None
    longest = max(len(c.split()) for row in cells for c in row)
    return len(cells), max(len(row) for row in cells), longest


def oversized_table(body: str) -> bool:
    """Qisqa jadval emas: 5 qatordan uzun, 3 ustundan keng yoki kataklari uzun."""
    stats = table_stats(body)
    if not stats:
        return False
    rows, cols, longest = stats
    return rows > 5 or cols > 3 or longest > 8


# ───────────────────────────────────────────────────────────────── rasm

_PHOTO = re.compile(r'<div\b[^>]*\bclass\s*=\s*["\'][^"\']*(?<![-\w])rasm(?![-\w])[^"\']*["\'][^>]*\bdata-prompt'
                    r'|<div\b[^>]*\bdata-prompt[^>]*\bclass\s*=\s*["\'][^"\']*(?<![-\w])rasm(?![-\w])'
                    r'|<img\b[^>]*\bdata-prompt', re.IGNORECASE)


def has_photo(body: str) -> bool:
    """Slaydda rasm bloki (data-prompt bilan) bormi."""
    return bool(_PHOTO.search(body or ""))


# Har 10 ta asosiy slaydga nechta rasmli slayd: ikkala turda 4 ta. Kam matnli (infografik) taqdimotda
# ilgari 6 ta edi: 10 slaydli taqdimotning 9 ta o'rta slaydidan 6 tasi oddiy "rasm + matn" bo'lib,
# raqam, bosqich, qiyos va diagramma kabi infografikaga 3 ta joy qolardi.
PHOTOS_PER_10 = {"kop": 4, "kam": 4}


# Tibbiy taqdimotda rasmlar o'z kutubxonamizdan (bepul, aniq chizmalar): har 10 slaydga kamida shuncha.
MEDICAL_PHOTOS_PER_10 = 6


def photos_per_10(volume: str = "kop", medical: bool = False) -> int:
    """Har 10 slaydga rasm: admin paneldan qo'yilgan bo'lsa shu (`image_quota`, "premium"), aks holda sukut."""
    from services import image_quota

    per = image_quota.per10("premium", PHOTOS_PER_10.get(volume, PHOTOS_PER_10["kop"]))
    return max(per, MEDICAL_PHOTOS_PER_10) if medical else per


def photo_quota(total: int, volume: str = "kop", medical: bool = False) -> int:
    """Nechta slaydda rasm bo'lishi mo'ljallanadi: har 10 ta asosiy slaydga `PHOTOS_PER_10` (yuqoriga
    yaxlitlanadi). Bu mo'ljal: reja uni rasmga mos slaydlar (`html_slides.ensure_photos`) hisobidan to'ldiradi,
    tuzilmali slaydlar (jarayon, qiyos, raqam) rasm uchun buzilmaydi.

    `total` — muqova va reja bilan birga slaydlar soni; muqova va reja hisobga kirmaydi
    (muqovaga rasm alohida qo'yiladi).
    """
    main = max(int(total or 0) - 2, 0)
    per = photos_per_10(volume, medical)
    return -(-main * per // 10)


# ─────────────────────────────────────────────────────────── diagramma

_CHART = re.compile(r'class\s*=\s*["\'][^"\']*\b(?:chart|calc)\b', re.IGNORECASE)


def has_chart(body: str) -> bool:
    return bool(_CHART.search(body or ""))


def chart_count(bodies: List[str]) -> int:
    return sum(1 for b in bodies if has_chart(b))


# Voqealar va g'oyalar rivoji haqidagi mavzular (deck_shape oilalari): ularda ko'pi bilan bitta diagramma.
# Ilgari "Mustaqillik g'oyalarining tarixiy asoslari" taqdimotiga kvota uchun YaIM va aholi diagrammalari
# qo'yilib, sovet davri va mustaqillik davri orasiga tushib qolgan — xronologiya uzilgan edi. Keyin chegara
# 0 qilindi, lekin bu ham xato bo'ldi: tarixda ham davrlar bo'yicha miqdor (aholi, ishlab chiqarish) bor,
# oila yo'riqnomasi esa diagrammani "o'rinli" deydi. Endi bitta diagramma mumkin, reja promptida esa u
# xronologiyada o'z o'rnida turishi aytiladi (`PLAN["narrative"]`).
NARRATIVE = ("tarix", "gumanitar")


def chart_limit(total: int, family: str = "") -> int:
    """Taqdimotda KO'PI BILAN nechta diagramma bo'lishi mumkin (talab emas, yuqori chegara).

    Ilgari bu son "kamida" edi: reja diagramma bermasa, kod mos slaydlarni o'zi diagrammali qilib
    belgilardi va ma'lumot topilmasa namunaviy raqam to'qilardi. Natijada «Buyuk Ipak yo'li va
    turizm» kabi mavzularga bir xil sayyohlar soni ikki diagrammada (dinamika va «prognoz») tiqilgan.
    Endi diagramma faqat mavzuning o'zida haqiqiy statistika bo'lsa qo'yiladi.
    """
    if total < 6:
        return 0
    if total < 12:
        limit = 1
    elif total < 20:
        limit = 2
    else:
        limit = 3
    return min(limit, 1) if family in NARRATIVE else limit


def repeat_limit(total: int) -> int:
    """Bitta kategoriya (shakl) butun taqdimotda necha martagacha takrorlanishi mumkin.

    Ilgari har qanday uzunlikda 2 edi: 20-30 slaydli taqdimotda model mazmunga mos kelmaydigan shakllarga
    (tarixda formula, ro'yxat o'rniga sun'iy qiyos) itarilardi. Endi o'rta slaydlar soniga qarab o'sadi:
    10 slaydda 2, 20 da 3, 30 da 4.
    """
    return max(2, int((int(total or 0) - 3) / 7 + 0.5))


_SHARE = re.compile(r"ulush|foiz|tarkib|tuzilma|tasnif|turlari|guruh|tuzilish|состав|доля|структур|вид[ыа]|"
                    r"share|types|composition|structure|ҳисса|таркиб", re.IGNORECASE)
_TREND = re.compile(r"yil|davr|dinamika|rivoj|o'sish|osish|bosqich|tarix|tendensiya|taraqqiyot|"
                    r"динамик|рост|развит|этап|истори|тенденц|growth|trend|history|stage|development",
                    re.IGNORECASE)

KIND_TEXT = {
    "halqa": "halqa (donut): butunning ulushlari, `data-kind=\"donut\"`",
    "chiziqli": "chiziqli: vaqt bo'yicha o'zgarish, X o'qi yil/davr, `data-kind=\"line\"`",
    "ustunli": "ustunli: bir necha qiymatni solishtirish, `data-kind=\"bar\"`",
}


def chart_kind_for(text: str, order: int = 0) -> str:
    """Slayd mazmuniga mos diagramma turi: ulush → halqa, vaqt → chiziqli, qolgani — ustunli."""
    share, trend = bool(_SHARE.search(text or "")), bool(_TREND.search(text or ""))
    if share and not trend:
        return "halqa"
    if trend and not share:
        return "chiziqli"
    return ("halqa", "chiziqli", "ustunli")[order % 3]


# ───────────────────────────────────────────────────────────── reja slaydi

# Bog'lovchi va ko'makchilar: qisqartirilgan matn shular bilan tugasa, gap chala qoladi.
_CONNECTORS = {
    "va", "hamda", "bilan", "yoki", "uchun", "ham", "esa", "ning", "kabi", "orqali",
    "и", "или", "в", "во", "на", "с", "со", "для", "по", "к", "от", "из", "о", "об", "а",
    "мен", "пен", "бен", "және", "немесе", "үшін", "men", "and", "or", "of", "the", "for", "to", "in", "with", "a",
}
# Gapni faqat vergulda bo'lamiz: "va" oldidan kesish "mis va tosh qurollar" kabi juftlikni uzib qo'yardi.
_PHRASE_BREAK = re.compile(r",\s+")
# Gap oxiri: nuqta/undov/so'roq va undan keyin bosh harf. "Mil. avv.", "6." kabi qisqartmalar gap oxiri emas.
_SENTENCE_END = re.compile(r"[.!?…](?=\s+[«\"'(]?[A-ZА-ЯЁЎҚҒҲІҢӘӨҰҮҺ0-9])")


def _drop_tail_connectors(words: List[str]) -> List[str]:
    while len(words) > 1 and words[-1].strip(",.;:").lower() in _CONNECTORS:
        words.pop()
    return words


def short_title(text: str, limit: int = 7) -> str:
    """Reja bandi uchun qisqa sarlavha: ikki nuqtadan keyingi izoh va ortiqcha so'zlar tushadi."""
    text = plain(text)
    head = re.split(r"\s*[:—–]\s+|\s+-\s+", text, maxsplit=1)[0]
    if len(head.split()) >= 2:
        text = head
    words = text.split()
    if len(words) > limit:
        text = " ".join(_drop_tail_connectors(words[:limit]))
    return text.rstrip(" .,;:—–-")


def _first_sentence(text: str) -> str:
    for match in _SENTENCE_END.finditer(text):
        before = text[:match.start()].split()
        last = before[-1].strip("(«\"'") if before else ""
        if match.group() == "." and (len(last) <= 4 or last[-1:].isdigit()):
            continue                      # qisqartma yoki raqam: "Mil.", "avv.", "XX asr." emas
        return text[:match.start() + 1]
    return text


def short_note(brief: str, limit: int = 90, whole: bool = False) -> str:
    """Reja kartochkasi izohi: birinchi gap (yoki uning tugal bo'lagi).

    Ilgari izoh harf soni bo'yicha qirqilardi va "…qadimgi davrlardagi" kabi chala gap, qisqartmadagi
    nuqtada esa "Mil" bo'lib qolardi. Endi: gap `limit` dan 1,5 baravargacha uzun bo'lsa ham to'liq
    (8 kartochkada 84 belgi — uch qator, hamma uslubda sig'adi, varaq o'zi zichlanadi); undan uzun
    bo'lsa — vergul oldidagi tugal bo'lagi; tugal bo'lak chiqmasa — izoh qo'yilmaydi (chala gapdan ko'ra yaxshi).
    `whole` — vergulda kesilmaydi (sanoq o'rtasida «madaniy, ziyorat» bo'lib qolmasin): gap sig'masa "".
    """
    brief = plain(brief)
    brief = re.sub(r"^\s*(?:\[[^\]]*\]|\([^)]*\))\s*", "", brief)
    clause = _first_sentence(brief)
    clause = re.split(r"\s[—–-]\s|;\s", clause, maxsplit=1)[0].strip()
    clause = clause.rstrip(" .,;:—–-")
    if len(clause) <= limit * 1.5:
        return clause
    if whole:
        return ""
    cut = ""
    for match in _PHRASE_BREAK.finditer(clause):
        if match.start() > limit * 1.5:
            break
        head = " ".join(_drop_tail_connectors(clause[:match.start()].split()))
        if len(head.split()) >= 3:
            cut = head
    return cut.rstrip(" .,;:—–-")


def pick_even(items: List, count: int) -> List:
    """`count` tagacha elementni tartibini saqlab, teng oraliqda tanlaydi."""
    if count <= 0:
        return []
    if len(items) <= count:
        return list(items)
    if count == 1:
        return [items[len(items) // 2]]
    step = (len(items) - 1) / (count - 1)
    indices = sorted({round(i * step) for i in range(count)})
    return [items[i] for i in indices]


def plan_slide(items: List[Tuple[str, str]], language: str = "uz") -> str:
    """HAQIQIY slayd sarlavhalaridan reja slaydi. items = [(sarlavha, izoh), ...]."""
    # Kartochka qancha ko'p bo'lsa, izoh shuncha qisqa: telefondagi shrift kengroq bo'lib,
    # ortiqcha qator kartochka chetidan chiqib ketmasin.
    total = len([1 for t, _ in items if short_title(t)])
    limit = 90 if total <= 4 else 70 if total <= 6 else 56
    items = pick_even([(short_title(t), short_note(n, limit, whole=True)) for t, n in items if short_title(t)], 8)
    # Izoh hammasida bo'lsa qo'yiladi, aks holda hech birida: ilgari bir kartochkada izoh bor, qo'shnisida
    # yo'q, uchinchisida vergulda uzilgan chala izoh chiqib, reja notekis va pala-partish ko'rinardi.
    if not all(note and note.lower() != title.lower() for title, note in items):
        items = [(title, "") for title, _ in items]
    count = len(items)
    columns = 2 if count == 4 else 4 if count >= 7 else 3
    cards = []
    for number, (title, note) in enumerate(items, 1):
        part = f'<div class="card line"><div class="card-num">{number:02d}</div>' \
               f'<div class="card-title">{html.escape(title, quote=False)}</div>'
        if note and note.lower() != title.lower():
            part += f'<div class="card-note">{html.escape(note, quote=False)}</div>'
        cards.append(part + "</div>")
    label = PLAN_LABEL.get(language, PLAN_LABEL["uz"])
    return (f'<section class="slide reja"><div class="head"><h2 class="title">{html.escape(label)}</h2>'
            f'<div class="rule"></div></div><div class="body"><div class="cols cols-{columns}">'
            + "".join(cards) + "</div></div></section>")


_CARD_NUM = re.compile(r'<div\b[^>]*\bclass\s*=\s*["\'][^"\']*\bcard-num\b[^"\']*["\'][^>]*>.*?</div>',
                       re.IGNORECASE | re.DOTALL)


def strip_numbering(body: str) -> str:
    """Kartochkalardagi 01/02/03 raqamlarini olib tashlaydi (reja slaydidan tashqari)."""
    if re.search(r'<section\b[^>]*class\s*=\s*["\'][^"\']*\breja\b', body or "", re.IGNORECASE):
        return body
    return _CARD_NUM.sub("", body)


# ──────────────────────────────────────── sarlavha harflari va ustunlar soni

# Davlat, qit'a va shahar nomlari: bosh harf bilan qoladi.
_PROPER_ROOTS = (
    "қазақстан", "өзбекстан", "ўзбекистан", "ресей", "қытай", "еуропа", "азия", "америка",
    "африка", "астана", "алматы", "ташкент", "ақш", "бнұ", "ұлыбритания",
    "o'zbekiston", "oʻzbekiston", "qozog'iston", "qozogʻiston", "rossiya", "xitoy",
    "yevropa", "osiyo", "amerika", "afrika", "toshkent", "samarqand", "buxoro",
    "россия", "казахстан", "узбекистан", "китай", "европа", "америка", "африка", "ташкент",
    "москва", "сша", "оон", "украина", "германия", "франция", "япония",
    "kazakhstan", "uzbekistan", "russia", "china", "europe", "asia", "america", "africa",
)
_TITLE_ELEMENT = re.compile(
    r'(<(h1|h2|h3|div|p|span)\b[^>]*\bclass\s*=\s*["\'][^"\']*(?<![-\w])(?:title|card-title|step-title)'
    r'(?![-\w])[^"\']*["\'][^>]*>)([^<]+)(</\2>)', re.IGNORECASE)
_WORD_TOKEN = re.compile(r"[^\W\d_][^\s]*", re.UNICODE)


def _is_proper(word: str, body_text: str) -> bool:
    core = word.strip(".,;:!?()«»\"'—–-").lower()
    if any(core.startswith(root) for root in _PROPER_ROOTS):
        return True
    # Matn ichida gap o'rtasida bosh harf bilan uchrasa — atoqli ot.
    for match in re.finditer(r"(?<![.!?]\s)(?<!^)(?<=\s)" + re.escape(word.strip(".,;:!?()«»\"'")), body_text or ""):
        return True
    return False


def sentence_case(title: str, body_text: str = "") -> str:
    """"Негізгі Макроэкономикалық Көрсеткіштер" → "Негізгі макроэкономикалық көрсеткіштер".

    Sarlavhaning deyarli har so'zi bosh harfda (inglizcha "Title Case") bo'lsa — qozoq, rus va
    o'zbek imlosida bunday yozilmaydi: faqat birinchi so'z va atoqli otlar bosh harf bilan. Qisqartma
    (ЖІӨ, ООН), raqamli va atoqli so'zlar o'zgarmaydi; oddiy sarlavhaga tegilmaydi.
    """
    text = (title or "").strip()
    words = text.split()
    if len(words) < 2:
        return title
    tail = [w for w in words[1:] if _WORD_TOKEN.match(w)]
    capitalised = [w for w in tail if w[:1].isupper() and not w.isupper() and not any(c.isdigit() for c in w)
                   and any(c.islower() for c in w[1:])]
    needed = 1 if len(words) == 2 else 2
    if len(capitalised) < needed or len(capitalised) < 0.6 * len(tail):
        return title
    out = [words[0]]
    for word in words[1:]:
        if word in capitalised and not _is_proper(word, body_text):
            word = word[:1].lower() + word[1:]
        out.append(word)
    return " ".join(out)


def fix_title_case(body: str) -> str:
    """Slayd sarlavhalari va kartochka sarlavhalarini adabiy yozuvga (birinchi so'z bosh harf) keltiradi."""
    if not body:
        return body
    # Atoqli otni aniqlash uchun sarlavhalarning o'zi hisobga olinmaydi (ular hammasi bosh harfda).
    text = plain(_TITLE_ELEMENT.sub(" ", body))

    def swap(match):
        original = match.group(3)
        fixed = sentence_case(html.unescape(original), text)
        if fixed == html.unescape(original):
            return match.group(0)
        return match.group(1) + html.escape(fixed, quote=False) + match.group(4)

    return _TITLE_ELEMENT.sub(swap, body)


_COLS_OPEN = re.compile(r'<div\b[^>]*\bclass\s*=\s*"([^"]*)"[^>]*>', re.IGNORECASE)
_DIV_TAG = re.compile(r"<div\b[^>]*>|</div\s*>", re.IGNORECASE)
_CARD_CHILD = re.compile(r'<div\b[^>]*\bclass\s*=\s*"[^"]*(?<![-\w])card(?![-\w])', re.IGNORECASE)


def _card_count(body: str, start: int) -> int:
    """`start` dagi `.cols` blokining bevosita `.card` bolalari soni."""
    depth, count = 0, 0
    for tag in _DIV_TAG.finditer(body, start):
        if tag.group(0).startswith("</"):
            depth -= 1
            if depth <= 0:
                break
        else:
            depth += 1
            if depth == 2 and _CARD_CHILD.match(tag.group(0)):
                count += 1
    return count


def balanced_columns(count: int, current: int) -> int:
    """`count` ta kartochka uchun ustun soni: oxirgi qatorda yolg'iz kartochka qolmasin."""
    if count <= 1:
        return max(current, 1)
    options = [n for n in (2, 3, 4) if count <= n or count % n != 1]
    if count <= 4:
        options = [n for n in options if n <= max(count, 2)] or options
    if current in options and (current <= count or count <= 2):
        return current
    return min(options, key=lambda n: (abs(n - current), n)) if options else current


def fix_columns(body: str) -> str:
    """`cols-3` da 4 ta kartochka (3+1) kabi yolg'iz qolgan kartochkani ustun sonini o'zgartirib tuzatadi."""
    result, pos = [], 0
    for match in _COLS_OPEN.finditer(body or ""):
        classes = match.group(1)
        if "cols" not in classes.split():
            continue
        number = re.search(r"(?<![-\w])cols-(\d)(?![-\w])", classes)
        if not number:
            continue
        current = int(number.group(1))
        count = _card_count(body, match.start())
        if count < 2:
            continue
        wanted = balanced_columns(count, current)
        if wanted == current:
            continue
        opening = match.group(0)
        fixed = re.sub(r"(?<![-\w])cols-\d(?![-\w])", f"cols-{wanted}", opening, count=1)
        result.append(body[pos:match.start()])
        result.append(fixed)
        pos = match.end()
    result.append(body[pos:])
    return "".join(result)


# ──────────────────────────────────────── rasmli slayd: yaxlit abzats

_SPLIT_OPEN = re.compile(r'<div\b[^>]*\bclass\s*=\s*"([^"]*)"[^>]*>', re.IGNORECASE)
_KEEP_INLINE = re.compile(r"<(?!/?(?:sub|sup|i|em)\b)[^>]+>", re.IGNORECASE)
_BOLD_HEAD = re.compile(r"^\s*<b>(.*?)</b>\s*(.*)$", re.IGNORECASE | re.DOTALL)
_PIECE = re.compile(r"(?<![-\w])(?:item-text|card)(?![-\w])")
_END_MARK = ".!?…:;»\")"


def _children(body: str, start: int, stop: int) -> List[Tuple[int, int, str]]:
    """`body[start:stop]` ichidagi bevosita `<div>` bolalari: (boshi, oxiri, sinflari)."""
    out, depth, begin, classes = [], 0, 0, ""
    for tag in _DIV_TAG.finditer(body, start, stop):
        if tag.group(0).startswith("</"):
            depth -= 1
            if depth == 0:
                out.append((begin, tag.end(), classes))
        else:
            if depth == 0:
                begin = tag.start()
                found = _SPLIT_OPEN.match(tag.group(0))
                classes = found.group(1) if found else ""
            depth += 1
    return out


def _inner(fragment: str) -> str:
    """`<div ...>ICHKI</div>` ning ichki qismi."""
    opening = _DIV_TAG.match(fragment)
    return fragment[opening.end():fragment.rfind("</")] if opening else fragment


def _piece_texts(fragment: str) -> List[str]:
    """Ro'yxat bandlari va kartochkalardagi matnlar (hujjat tartibida, ichma-ich emas)."""
    texts, pos = [], 0
    inside = _inner(fragment)
    for start, end, classes in _children_deep(inside):
        block = inside[start:end]
        if _PIECE.search(classes):
            texts.append(_piece_text(block, classes))
    return [t for t in texts if t]


def _children_deep(inside: str) -> List[Tuple[int, int, str]]:
    """Eng yuqori darajadagi `item-text` / `card` bloklari (qaysi chuqurlikda bo'lmasin)."""
    out, depth, stack = [], 0, []
    for tag in _DIV_TAG.finditer(inside):
        if tag.group(0).startswith("</"):
            depth -= 1
            if stack and stack[-1][0] == depth:
                begin, classes = stack.pop()[1:]
                if not stack:                       # eng tashqi bo'lak yopildi
                    out.append((begin, tag.end(), classes))
        else:
            found = _SPLIT_OPEN.match(tag.group(0))
            classes = found.group(1) if found else ""
            if not stack and _PIECE.search(classes):
                stack.append((depth, tag.start(), classes))
            depth += 1
    return out


def _clean_text(fragment: str) -> str:
    text = _KEEP_INLINE.sub(" ", fragment)
    return re.sub(r"\s+", " ", text).strip()


def _join(head: str, rest: str) -> str:
    head, rest = _clean_text(head), _clean_text(rest)
    if not head:
        return rest
    if not rest:
        return head
    if head[-1] in _END_MARK:
        return f"{head} {rest}"
    return f"{head}. {rest}" if rest[:1].isupper() else f"{head} — {rest}"


def _piece_text(block: str, classes: str) -> str:
    if re.search(r"(?<![-\w])card(?![-\w])", classes):
        def one(name):
            found = re.search(r'<div\b[^>]*\bclass\s*=\s*"[^"]*(?<![-\w])' + name +
                              r'(?![-\w])[^"]*"[^>]*>(.*?)</div>', block, re.IGNORECASE | re.DOTALL)
            return found.group(1) if found else ""
        title, note = one("card-title"), one("card-note")
        return _join(title, note) if (title or note) else _clean_text(_inner(block))
    inner = _inner(block)
    bold = _BOLD_HEAD.match(inner)
    return _join(bold.group(1), bold.group(2)) if bold else _clean_text(inner)


def _paragraphs(texts: List[str], limit: int = 3) -> List[str]:
    """Bandlar sonini `limit` ta yaxlit abzatsgacha birlashtiradi (ketma-ket bo'laklar)."""
    fixed = [t if t[-1:] in _END_MARK else t + "." for t in texts if t]
    if len(fixed) <= limit:
        return fixed
    size, extra = divmod(len(fixed), limit)
    out, at = [], 0
    for index in range(limit):
        take = size + (1 if index < extra else 0)
        out.append(" ".join(fixed[at:at + take]))
        at += take
    return out


def flow_photo_text(body: str) -> str:
    """Rasmli slayddagi matn tomonini yaxlit abzatslarga aylantiradi.

    Rasm yonidagi ro'yxat bandlari, ikonkali qatorlar va kartochkalar fikrni mayda
    bo'laklarga bo'ladi. Ular 2-3 ta yaxlit abzatsga (`par-col`) birlashtiriladi;
    sarlavha, bosh gap, rasm va allaqachon abzats bo'lgan matn o'zgarmaydi.
    """
    if not body or not has_photo(body) or "cover-img" in body or "cover-photo" in body:
        return body
    result, pos = body, 0
    for opening in list(_SPLIT_OPEN.finditer(body)):
        if "split" not in opening.group(1).split():
            continue
        close = _split_close(body, opening)
        if close < 0:
            continue
        kids = _children(body, opening.end(), close)
        if not any("rasm" in k[2].split() for k in kids):
            continue
        for start, end, classes in kids:
            names = classes.split()
            if "rasm" in names or "par-col" in names:
                continue
            texts = _piece_texts(body[start:end])
            if len(texts) < 2 and "list" not in names and "ikon-row" not in names:
                continue
            paragraphs = _paragraphs(texts)
            if not paragraphs:
                continue
            html_text = '<div class="par-col">' + "".join(
                f'<p class="par">{p}</p>' for p in paragraphs) + "</div>"
            result = result.replace(body[start:end], html_text, 1)
    return result


def place_photo(body: str, side: str) -> str:
    """Rasm blokini `split` ichida chapga (birinchi) yoki o'ngga (oxirgi) qo'yadi — rasmli slayd dizayni."""
    if side not in ("chap", "ong") or not has_photo(body):
        return body
    for opening in _SPLIT_OPEN.finditer(body):
        if "split" not in opening.group(1).split():
            continue
        close = _split_close(body, opening)
        if close < 0:
            continue
        kids = _children(body, opening.end(), close)
        photos = [k for k in kids if "rasm" in k[2].split()]
        gaps = "".join(body[a[1]:b[0]] for a, b in zip(kids, kids[1:]))
        if len(kids) < 2 or len(photos) != 1 or gaps.strip():
            continue
        photo = photos[0]
        others = [body[k[0]:k[1]] for k in kids if k is not photo]
        block = body[photo[0]:photo[1]]
        pieces = [block] + others if side == "chap" else others + [block]
        return body[:kids[0][0]] + "".join(pieces) + body[kids[-1][1]:]
    return body


def _split_close(body: str, opening) -> int:
    """`split` ochuvchi tegining yopuvchi `</div>` boshlanishi (-1 — yo'q)."""
    depth = 1
    for tag in _DIV_TAG.finditer(body, opening.end()):
        depth += -1 if tag.group(0).startswith("</") else 1
        if depth == 0:
            return tag.start()
    return -1


# ───────────────────────────────────────────────────── umumlashtiruvchi gap

_HAS_LEAD = re.compile(r'class\s*=\s*["\'][^"\']*\blead\b', re.IGNORECASE)
_BODY_OPEN = re.compile(r'(<div\b[^>]*\bclass\s*=\s*["\'][^"\']*\bbody\b[^"\']*["\'][^>]*>)', re.IGNORECASE)
_SKIP_LEAD = re.compile(r'class\s*=\s*["\'][^"\']*\b(?:misol|quote|quote-mark|formula)\b', re.IGNORECASE)


def needs_lead(body: str) -> bool:
    if not body or _HAS_LEAD.search(body) or _SKIP_LEAD.search(body):
        return False
    if re.search(r'<section\b[^>]*class\s*=\s*["\'][^"\']*\b(?:reja|dark)\b', body, re.IGNORECASE):
        return False
    return bool(_BODY_OPEN.search(body))


def insert_lead(body: str, lead: str) -> str:
    lead = re.sub(r"\s+", " ", plain(lead)).strip()
    if not lead or not _BODY_OPEN.search(body):
        return body
    return _BODY_OPEN.sub(lambda m: m.group(1) + f'<p class="lead">{html.escape(lead, quote=False)}</p>',
                          body, count=1)
