import functools
import json
import logging
import os
import re
from openai import AsyncOpenAI
from typing import Dict, List
import asyncio
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception

from utils.ai_text import token_budget, trim_to_last_sentence
from utils.heading_guard import heading_rule, strip_echoed_heading, strip_leading_numbering

from services import timeframe
from services import uz_script
from services import kazakh_doc
from services import slide_layouts
from services import uzbekistan
from services import course_work

logger = logging.getLogger(__name__)

# Diagramma turlari chizuvchi modulda e'lon qilinadi: prompt va chizuvchi
# turli ro'yxatlarga tayansa, model chiza olmaydigan turni so'rab qolardi.
try:
    from services.doc_charts import CHART_TYPES as DOC_CHART_TYPES
except Exception:  # pragma: no cover - matplotlib yo'q muhit
    DOC_CHART_TYPES = ("line", "bar", "column", "pie", "scatter", "area")

# Formula bo'laklari (`$...$`, `$$...$$`, `\(...\)`, `\[...\]`) tozalashdan oldin chetga olinadi: ilgari
# `\`, `|`, `_` va juft `*` o'chirilib, "1*5*9" → "159", "|A|" → "A", matritsa esa "a b c d" bo'lib qolardi.
_MATH_SPAN = re.compile(r"\$\$.+?\$\$|\$[^$\n]+\$|\\\(.+?\\\)|\\\[.+?\\\]", re.DOTALL)
# Markdown jadval qatori ("| a | b |") va ajratuvchi ("|---|---|") — boshqa joydagi `|` (|A|, |x|) qoladi.
_TABLE_ROW = re.compile(r"^[ \t]*\|(.*)\|[ \t]*$", re.MULTILINE)
_TABLE_RULE = re.compile(r"^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$", re.MULTILINE)


def clean_text(text: str, keep_paragraphs: bool = False) -> str:
    """Clean text from special characters, formatting issues, and technical JSON snippets.

    `keep_paragraphs=True` — abzatslar orasidagi bo'sh qator ("\\n\\n") saqlanadi; aks holda butun matn
    bitta qator bo'ladi. Formula bo'laklari tegilmaydi.
    """
    if not text:
        return ""

    formulas = []

    def park(match):
        formulas.append(re.sub(r"\s+", " ", match.group(0)))
        return f"\x00{len(formulas) - 1}\x00"

    text = _MATH_SPAN.sub(park, text)

    # Remove AI conversation artifacts that leak from model training data
    # Truncate at the first occurrence of role labels like "Human:", "Assistant:", "User:"
    text = re.sub(r'\s*(Human|Assistant|User|System)\s*:\s*.*', '', text, flags=re.IGNORECASE | re.DOTALL)

    # Remove any JSON-like structures that might leak into the content
    # Remove lines that start with JSON keys
    text = re.sub(r'^\s*["\']?(?:title|content|column_content|keyword|slides|columns|plan_items|references)["\']?\s*[:\-]\s*.*$', '', text, flags=re.MULTILINE | re.IGNORECASE)
    
    # Remove JSON object/array markers only if they're standalone lines
    text = re.sub(r'^\s*[\{\[\}\]]\s*$', '', text, flags=re.MULTILINE)
    
    # Remove common JSON delimiters if they leak at start/end
    text = re.sub(r'^\s*["\']|["\']\s*$', '', text)
    text = re.sub(r'["\']?\s*[,\]\}]\s*$', '', text)
    
    # Remove JSON-like patterns only if they contain specific JSON keys (more conservative)
    # Only remove braces/brackets that look like JSON structures with quotes and colons
    text = re.sub(r'\{[^}]*"[^"]*"[^}]*:[^}]*\}', '', text)  # JSON objects with key:value pairs
    text = re.sub(r'\[[^\]]*"[^"]*"[^]]*\]', '', text)  # JSON arrays with quoted strings
    
    # Standard cleaning for other characters - but preserve brackets/braces for legitimate content
    text = _TABLE_RULE.sub('', text)
    text = _TABLE_ROW.sub(lambda m: m.group(1).replace('|', ' '), text)
    text = re.sub(r'[#@&<>\\~`]', '', text)  # Removed *{}[]| from here to preserve brackets
    # Faqat so'zni o'rab turgan markdown ajratish olib tashlanadi: "*so'z*", "**so'z**". Ko'paytma
    # ("2*5", "2 * 5") va indeks ("a_11", "a_{ij}") tegilmaydi.
    text = re.sub(r'(?<![\w*])\*\*(?=\S)([^*\n]+?)(?<=\S)\*\*(?![\w*])', r'\1', text)
    text = re.sub(r'(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])', r'\1', text)
    text = re.sub(r'(?<!\w)__(?=\S)([^_\n]+?)(?<=\S)__(?!\w)', r'\1', text)
    text = re.sub(r'(?<!\w)_(?=\S)([^_\n]+?)(?<=\S)_(?!\w)', r'\1', text)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE)
    if keep_paragraphs:
        paragraphs = [re.sub(r'\s+', ' ', part).strip() for part in re.split(r'\n[ \t]*\n', text)]
        text = '\n\n'.join(part for part in paragraphs if part)
    else:
        text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\x00(\d+)\x00', lambda m: formulas[int(m.group(1))], text)
    return text.strip()

_MATH_RULES = {
    "uz": ("\n- ISTISNO (aniq fan mavzusi): formula, tenglama va hisob-kitobni LaTeX bilan `$...$` ichida "
           "yozing, masalan $\\det(A) = a_{11}a_{22} - a_{12}a_{21}$. Ko'paytmani `\\cdot` bilan yozing. "
           "Matritsa va determinantni alohida qatorda `$$...$$` ichida `\\begin{pmatrix}` yoki "
           "`\\begin{vmatrix}` bilan yozing (ustunlar `&`, qatorlar `\\\\` bilan ajratiladi). Bu belgilar "
           "faqat `$` ichida ishlatiladi; oddiy matnda maxsus belgi bo'lmasin."),
    "ru": ("\n- ИСКЛЮЧЕНИЕ (точная наука): формулы, уравнения и вычисления пишите в LaTeX внутри `$...$`, "
           "например $\\det(A) = a_{11}a_{22} - a_{12}a_{21}$. Умножение — `\\cdot`. Матрицы и определители "
           "пишите отдельной строкой внутри `$$...$$` через `\\begin{pmatrix}` или `\\begin{vmatrix}` (столбцы "
           "разделяются `&`, строки `\\\\`). Эти символы только внутри `$`; в обычном тексте спецсимволов нет."),
    "en": ("\n- EXCEPTION (exact science topic): write formulas, equations and calculations in LaTeX inside "
           "`$...$`, e.g. $\\det(A) = a_{11}a_{22} - a_{12}a_{21}$. Write multiplication as `\\cdot`. Put "
           "matrices and determinants on their own line inside `$$...$$` using `\\begin{pmatrix}` or "
           "`\\begin{vmatrix}` (columns separated by `&`, rows by `\\\\`). These symbols only inside `$`; "
           "plain prose has no special characters."),
}


def math_rule(topic: str, language: str) -> str:
    """Aniq fan mavzusida formulani LaTeX bilan yozish ko'rsatmasi (boshqa mavzuda — bo'sh).

    Ilgari "maxsus belgi ishlatmang" qoidasi tufayli model determinantni "A = a b c d" deb yozardi:
    hujjat yozuvchisi `$...$` ni belgilarga, matritsani esa jadvalga aylantiradi (`services.doc_math`).
    """
    try:
        from services.premium_presentation import deck_shape

        if not deck_shape.exact_topic(topic):
            return ""
    except Exception as exc:
        logger.warning("Mavzu turi aniqlanmadi: %s", exc)
        return ""
    return _MATH_RULES.get(language, _MATH_RULES["en"])


def _subsection_word_target(total_subsections: int, min_pages: int, max_pages: int,
                            fixed_pages: int = 9) -> str:
    """How long each subsection should be for the page range the client bought.

    The old version floored the body at 10 pages, so a 15-page order was given
    the same body as a 25-page one and came back at roughly double the length.
    It aims at the middle of the range, and the overhead below is what these
    documents actually spend outside the body: title page, plan, introduction
    with its six points, conclusion, references, per-chapter tables and the
    part-page lost to each chapter's page break. `fixed_pages` varies by
    document type — a dissertation carries far more front and back matter.
    """
    WORDS_PER_PAGE = 280

    target_pages = (min_pages + max_pages) / 2
    body_pages = max(target_pages - fixed_pages, 4)
    words_per_sub = int(body_pages * WORDS_PER_PAGE / max(total_subsections, 1))

    low = max(int(words_per_sub * 0.9) // 10 * 10, 180)
    high = max(int(words_per_sub * 1.1) // 10 * 10, low + 60)
    return f"{low}-{high}"


# Mustaqil ish va referatda tanlangan hajm — titul va reja varag'idan KEYINGI
# varaqlar soni: kirish, asosiy bo'limlar, xulosa va adabiyotlar shu hajmga
# kiradi. Ilgari titul, reja va boshqa "qat'iy" varaqlar hajmdan ayirilardi,
# shuning uchun 10 varaq buyurtma qilgan mijoz asosiy matnga bir necha varaq
# olardi. 14 pt, 1,5 oraliq, A4 hujjatda o'lchangan: bir varaqqa ~245 so'z
# sig'adi; xulosa va adabiyotlar yangi varaqdan boshlanadi, bo'lim sarlavhalari
# ham joy oladi — bular ~1,9 varaq (asosiy matn varaqlariga qo'shimcha).
_DOC_WORDS_PER_PAGE = 245
_DOC_OVERHEAD_PAGES = 1.9


def document_word_plan(min_pages: int, max_pages: int, bodies: int) -> dict:
    """Tanlangan hajm uchun bo'limlar matn uzunligi ("180-230" ko'rinishida).

    `bodies` — kirish va xulosadan tashqari asosiy bo'limlar soni.
    """
    target_pages = (min_pages + max_pages) / 2
    total = max(target_pages - _DOC_OVERHEAD_PAGES, 3) * _DOC_WORDS_PER_PAGE
    intro = min(max(total * 0.07, 150), 300)
    conclusion = min(max(total * 0.08, 180), 350)
    body = max((total - intro - conclusion) / max(bodies, 1), 150)

    def span(value: float, spread: float = 0.1) -> str:
        low = int(value * (1 - spread)) // 10 * 10
        high = int(value * (1 + spread)) // 10 * 10
        return f"{low}-{max(high, low + 20)}"

    return {"intro": span(intro), "body": span(body), "conclusion": span(conclusion)}


# Bitta so'rovda yoziladigan matnning amaliy chegarasi. Model javobi
# 8000 tokendan oshmaydi, o'zbekcha matnda bu ~1900 so'z; shunga yaqin
# so'ralsa javob chala kelib, oxirgi gapigacha qirqilardi.
# Oddiy rejada nechta savol bo'ladi. Ustoz tekshirgan ishda to'rtta edi —
# AI o'zi tuzganda shuncha bo'ladi. Mijoz qo'lda yozsa esa ikkitadan
# o'ntagacha yozishi mumkin: matn hajmi savollar soniga qarab bo'linadi,
# shuning uchun buyurtma qilingan varaq soni baribir chiqadi.
_SIMPLE_QUESTIONS = 4
_SIMPLE_MAX_QUESTIONS = 10

_MAX_WORDS_PER_SUBSECTION = 2600

# Bitta so'rovda ishonchli yoziladigan hajm. Bundan ortig'i so'ralsa javob
# token chegarasiga urilib, matn oxirgi tugagan gapigacha qirqilardi.
_WORDS_PER_REQUEST = 1200

# Bitta bo'lim nechta bo'lakda yozilishi mumkin. Oddiy rejada ikkita
# savol yozilgan ellik varaqli ishda bitta savolga olti-yetti ming so'z
# to'g'ri keladi — bu bitta so'rovga sig'maydi, shuning uchun chegara
# keng. So'rovlarning umumiy soni esa undan ikkitagina ko'p bo'ladi:
# model qisqa javob berishda davom etsa, ish bir joyda qotib qolmasin.
_MAX_SUBSECTION_PARTS = 8
_MAX_SUBSECTION_REQUESTS = 10


def _target_bounds(word_target: str) -> tuple:
    """"380-440" kabi ko'rsatkichdan quyi va yuqori chegarani ajratadi."""
    parts = [p.strip() for p in str(word_target or "").split("-") if p.strip()]
    try:
        numbers = [int(re.sub(r"[^\d]", "", p)) for p in parts if re.sub(r"[^\d]", "", p)]
    except ValueError:
        numbers = []
    if not numbers:
        return 380, 440
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return min(numbers), max(numbers)


def _shortfall_floor(goal: int) -> int:
    """Shundan kam yetishmasa davomi so'ralmaydi (bitta qisqa so'rov matnga deyarli hech narsa qo'shmaydi)."""
    return max(40, int(goal * 0.08))


def _word_count(text: str) -> int:
    return len(str(text or "").split())


def _point_text(value) -> str:
    """Kirish bandining matni — ro'yxat kelsa qatorma-qator qilinadi.

    Vazifalar har biri alohida qatorda so'raladi va model ularni
    ko'pincha JSON ro'yxati qilib qaytaradi. Ilgari javob shunchaki
    `str()` qilinar va varaqda Python ro'yxatining o'zi — qavsi,
    qo'shtirnog'i bilan, bitta qatorda — chiqib qolardi.
    """
    if isinstance(value, (list, tuple)):
        parts = [clean_text(str(item).strip()) for item in value]
        return "\n".join(part for part in parts if part)
    return clean_text(str(value or "").strip())


def _visual_quota(sections: int) -> dict:
    """Nechta diagramma, jadval va formula so'ralsin.

    Bo'limlar soniga bog'liq: har bo'limga bittadan ortiq element
    qo'yilmaydi, shuning uchun ikkita savolli ishda ikkitadan ortig'ini
    so'rashning ma'nosi yo'q. Diagramma jadvaldan ko'proq bo'ladi —
    kurs ishida ko'rgazmali qism shunday ko'rinadi.
    """
    sections = max(1, int(sections or 1))
    charts = max(1, min(round(sections * 0.45), 4))
    tables = max(1, min(round(sections * 0.3), 3))
    formulas = min(max(sections - charts - tables, 0), 2)
    return {"charts": charts, "tables": tables, "formulas": formulas}


def _plan_flow(plan: list, chapter_index: int, sub_index: int,
               previous_text: str) -> dict:
    """Murakkab rejadagi bo'lim uchun mantiqiy bog'liqlik ma'lumoti.

    Butun reja tekis ro'yxatga yoyiladi va shu bo'limning ro'yxatdagi
    o'rni topiladi: oldingi va keyingi sarlavha shundan olinadi.
    """
    flat = []
    position = 0
    for c_index, chapter in enumerate(plan):
        for s_index, sub in enumerate(chapter.get("subsections") or []):
            if c_index == chapter_index and s_index == sub_index:
                position = len(flat)
            flat.append(str(sub).strip())
    if not flat:
        return {}
    return {
        "plan": flat,
        "before": flat[position - 1] if position else "",
        "after": flat[position + 1] if position + 1 < len(flat) else "",
        "tail": previous_text,
    }


def _subsections_per_chapter(min_pages: int, max_pages: int,
                             chapters: int = 3) -> int:
    """Bitta bobga nechta kichik bo'lim to'g'ri kelishi.

    O'zbek kurs ishlarida har bobda ikkita mavzu bo'ladi va har biri
    bir necha varaqni egallaydi — shuning uchun javob deyarli hamma
    hajmda ikki. Katta hajmda ham bob ham, mavzu ham qo'shilmaydi:
    uzun matn bir necha so'rovga bo'lib yoziladi (`_WORDS_PER_REQUEST`).
    Uchinchi mavzu faqat matn bo'laklarga bo'linganda ham sig'may
    qolsa qo'shiladi — bu kurs ishi hajmlarida uchramaydi.
    """
    body_pages = max((min_pages + max_pages) / 2 - 9, 4)
    body_words = body_pages * 280
    for per_chapter in (2, 3, 4, 5):
        if body_words / (max(chapters, 1) * per_chapter) <= _MAX_WORDS_PER_SUBSECTION:
            return per_chapter
    return 5


def is_rate_limit_error(exception: BaseException) -> bool:
    """Check if the exception is a rate limit or quota violation error."""
    error_msg = str(exception)
    return (
        "429" in error_msg
        or "RATELIMIT_EXCEEDED" in error_msg
        or "quota" in error_msg.lower()
        or "rate limit" in error_msg.lower()
        or (hasattr(exception, "status_code") and exception.status_code == 429)
    )

_PLACEHOLDER_CELL = re.compile(
    r"^(?:\.{2,}|…|-+|—|n/?a|tbd|x+|[a-d]|"
    r"(?:ustun|col(?:umn)?|столбец|qator|row|строка|ma'lumot|value)\s*\d*)$",
    re.IGNORECASE,
)


def _strip_fence(text: str) -> str:
    """```json ... ``` o'ramini olib tashlaydi."""
    content = (text or "").strip()
    for prefix in ("```json", "```"):
        if content.startswith(prefix):
            content = content[len(prefix):]
    if content.endswith("```"):
        content = content[:-3]
    return content.strip()


def _clean_table(result, max_cols: int = 4, max_rows: int = 6, min_rows: int = 3):
    """AI jadvalini tekshiradi. Yaroqsiz bo'lsa None.

    Rad etiladi: sarlavhasi 2 tadan kam yoki "Ustun 1" kabi shablon;
    kataklari "..." yoki bo'sh; mazmunli qatorlari `min_rows` dan kam.
    """
    if not isinstance(result, dict):
        return None
    headers = [str(h).strip() for h in (result.get("headers") or []) if str(h).strip()]
    headers = headers[:max_cols]
    if len(headers) < 2 or any(_PLACEHOLDER_CELL.match(h) for h in headers):
        return None
    rows = []
    for raw in result.get("rows") or []:
        if not isinstance(raw, (list, tuple)):
            continue
        cells = [str(c).strip() for c in raw][:len(headers)]
        cells += [""] * (len(headers) - len(cells))
        real = [c for c in cells if c and not _PLACEHOLDER_CELL.match(c)]
        if len(real) < max(2, len(headers) - 1):
            continue
        rows.append(cells)
        if len(rows) >= max_rows:
            break
    if len(rows) < min_rows:
        return None
    table = {"headers": headers, "rows": rows}
    for key in ("description", "title"):
        value = str(result.get(key) or "").strip()
        if value:
            table[key] = value
    return table


_INVENTED_CHART = re.compile(
    r"taxminiy|nisbiy|shartli|illustrativ|namunaviy|daraja(si)?\b|\bball|reyting|rating|"
    r"approximate|illustrative|relative|score|level\b|приблизит|условн|относительн|уровен|балл",
    re.IGNORECASE)


def _chart_is_grounded(item: dict) -> bool:
    """Diagramma real ma'lumotga tayanadimi.

    Model `basis` (manba)ni bermasa yoki sarlavha/qator/manbada "taxminiy",
    "nisbiy daraja", "ball" kabi o'ylab topilganini bildiradigan so'z bo'lsa,
    diagramma qo'yilmaydi: adabiyot kabi mavzuda "qadimgi davrda 75%" degan
    soxta raqamlar ilmiy ishni buzadi.
    """
    basis = str(item.get("basis") or "").strip()
    if len(basis) < 6 or _INVENTED_CHART.search(basis):
        return False
    names = [str(item.get("title") or ""), str(item.get("y_label") or ""), str(item.get("x_label") or "")]
    names += [str(sr.get("name") or "") for sr in (item.get("series") or []) if isinstance(sr, dict)]
    return not any(_INVENTED_CHART.search(n) for n in names)



# JSON escape bilan bir xil boshlanadigan LaTeX buyruqlari (\\f, \\b, \\n, \\r, \\t, \\u): model ularni bitta
# teskari chiziq bilan yozsa, JSON xato bermaydi, lekin `\\forall` "form feed + orall"ga aylanib qoladi.
_LATEX_ESCAPE_LIKE = {
    "frac", "forall", "flat", "beta", "bar", "bot", "boldsymbol", "big", "bigg", "binom", "bullet", "bmod",
    "neg", "nabla", "ne", "neq", "nu", "not", "notin", "nexists", "nequiv", "nmid", "newline",
    "rho", "right", "rightarrow", "rangle", "rceil", "rfloor", "rm",
    "times", "theta", "tau", "to", "text", "textbf", "tan", "tanh", "top", "therefore", "tilde", "tfrac",
    "uparrow", "upsilon", "underline",
}
_LATEX_CMD_RE = re.compile(r'(?<!\\)\\([A-Za-z]+)')


def _escape_latex_in_json(text: str) -> str:
    """Model JSON ichida LaTeX'ni bitta teskari chiziq bilan yozsa (`"\\exists x"`), uni to'g'ri ekranlaydi.

    `\\exists` JSON'da noto'g'ri escape ("Invalid \\escape" xatosi), `\\forall` esa jimgina buziladi.
    Oddiy `\\n` (yangi qator) va to'g'ri yozilgan `\\\\frac` tegilmaydi.
    """
    def fix(m):
        word = m.group(1)
        if word[0] not in "bfnrtu" or word in _LATEX_ESCAPE_LIKE:
            return "\\\\" + word
        return m.group(0)
    return _LATEX_CMD_RE.sub(fix, text)


class AIService:
    """AI Service using OpenRouter with dynamic model selection"""
    
    _cached_model = None
    _cache_time = None
    # Oxirgi so'rovni haqiqatda bajargan model. Zaxiraga o'tilgan bo'lsa,
    # admin panelda tanlangan model bilan bir xil bo'lmaydi — aynan shu
    # farqni ko'rsatish kerak, aks holda "modelni almashtirdim, lekin
    # hech narsa o'zgarmadi" degan holat tushunarsiz qolardi.
    _last_served_model = None
    
    def __init__(self):
        api_key = (
            os.environ.get("AI_INTEGRATIONS_OPENROUTER_API_KEY")
            or os.environ.get("OPENROUTER_API_KEY")
            or "dummy-key"
        )
        base_url = (
            os.environ.get("AI_INTEGRATIONS_OPENROUTER_BASE_URL")
            or os.environ.get("OPENROUTER_BASE_URL")
            or "https://openrouter.ai/api/v1"
        )
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url
        )

    @property
    def client(self):
        """OpenRouter mijozi; qo'shimcha bot o'z kaliti bilan yaratilgan bo'lsa — o'sha kalit bilan."""
        from services import sub_bots
        own = sub_bots.key("openrouter")
        return self._client.with_options(api_key=own) if own else self._client

    @client.setter
    def client(self, value):
        self._client = value
    
    @classmethod
    def clear_model_cache(cls):
        """Clear the model cache to force refresh on next request"""
        cls._cached_model = None
        cls._cache_time = None
        logger.info("AI model cache cleared")
    
    async def _get_current_model_id(self) -> str:
        """Get current AI model ID from database with caching"""
        import time
        from config import AI_MODELS, DEFAULT_AI_MODEL
        from database.database import Database
        
        cache_duration = 30
        
        if AIService._cached_model and AIService._cache_time:
            if time.time() - AIService._cache_time < cache_duration:
                return AIService._cached_model
        
        try:
            model_key = await Database.get_current_ai_model()
            model_info = AI_MODELS.get(model_key, AI_MODELS[DEFAULT_AI_MODEL])
            AIService._cached_model = model_info["id"]
            AIService._cache_time = time.time()
            return AIService._cached_model
        except Exception as e:
            logger.error(f"Error getting current model: {e}")
            return AI_MODELS[DEFAULT_AI_MODEL]["id"]

    def _parse_json_safely(self, json_str: str) -> Dict:
        """Parse JSON with automatic repair for common AI output issues"""
        import re
        
        if not json_str or not json_str.strip():
            raise ValueError("AI returned empty response")
        
        json_str = json_str.strip()
        first_brace = json_str.find('{')
        if first_brace == -1:
            raise ValueError(f"AI response contains no JSON object (no '{{' found). Response: {json_str[:200]!r}")
        if first_brace > 0:
            logger.warning(f"JSON does not start with '{{', stripping {first_brace} leading chars")
            json_str = json_str[first_brace:]
        
        last_brace = json_str.rfind('}')
        if last_brace >= 0 and last_brace < len(json_str) - 1:
            trailing = json_str[last_brace+1:].strip()
            if trailing and not trailing.startswith(','):
                logger.warning(f"Stripping trailing content after last '}}'")
                json_str = json_str[:last_brace+1]
        
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse error, attempting repair: {e}")
            
            repaired = json_str
            
            repaired = re.sub(r',\s*}', '}', repaired)
            repaired = re.sub(r',\s*]', ']', repaired)
            
            quote_count = repaired.count('"') - repaired.count('\\"')
            if quote_count % 2 != 0:
                last_complete_slide = repaired.rfind('},')
                if last_complete_slide > 0:
                    repaired = repaired[:last_complete_slide+1]
                else:
                    last_quote = repaired.rfind('"')
                    if last_quote > 0:
                        repaired = repaired[:last_quote] + '"'
            
            open_braces = repaired.count('{')
            close_braces = repaired.count('}')
            open_brackets = repaired.count('[')
            close_brackets = repaired.count(']')
            
            if open_brackets > close_brackets:
                repaired += ']' * (open_brackets - close_brackets)
            if open_braces > close_braces:
                repaired += '}' * (open_braces - close_braces)
            
            try:
                return json.loads(repaired)
            except json.JSONDecodeError:
                pass
            
            slides_match = re.search(r'"slides"\s*:\s*\[', json_str)
            if slides_match:
                slides_start = slides_match.end() - 1
                
                slide_objects = re.findall(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', json_str[slides_start:])
                valid_slides = []
                for slide_obj in slide_objects:
                    try:
                        parsed = json.loads(slide_obj)
                        if 'title' in parsed:
                            valid_slides.append(parsed)
                    except:
                        continue
                
                if valid_slides:
                    logger.info(f"Recovered {len(valid_slides)} slides from truncated JSON")
                    return {"slides": valid_slides}
            
            logger.error(f"Could not repair JSON: {json_str[:500]}...")
            raise ValueError(f"Failed to parse AI response as JSON: {str(e)}")

    _BOOK_MODE_MARKERS = ("[KITOB ASOSIDA]", "[НА ОСНОВЕ КНИГИ]", "[BOOK-BASED]")
    _BOOK_MODE_SYSTEM = (
        "You are generating academic content using a provided book excerpt as the PRIMARY SOURCE. "
        "Rules:\n"
        "1) CRITICAL — The topic may cover multiple subjects (e.g. 'Comparison of Uzbekistan and Germany law'). "
        "   The book may only cover ONE of those subjects. You MUST write ALL parts of the topic completely:\n"
        "   - For subjects FOUND in the book: use the book content as the basis.\n"
        "   - For subjects NOT found in the book (e.g. a different country, a different field): "
        "     write a COMPLETE, DETAILED section from your general knowledge. "
        "     Do NOT skip, abbreviate, or omit these sections — they are equally required.\n"
        "2) Never contradict information given in the book.\n"
        "3) Write in a natural student style — not an AI template style.\n"
        "4) Respect the requested output language.\n"
        "5) Do NOT mention that you are an AI or that you used a book."
    )

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=60),
        retry=retry_if_exception(is_rate_limit_error),
        reraise=True
    )
    async def _make_request(self, messages: List[Dict], max_tokens: int = 4000, temperature: float = 0.5, response_format: Dict = None, model_id: str = None, fallback: bool = True) -> str:
        """Make API request with retry logic using Replit AI Integrations for OpenRouter"""
        current_model = model_id or await self._get_current_model_id()
        logger.info(f"Using AI model: {current_model}")

        # O'zbekcha taqdimotda mijoz tanlagan yozuv (lotin/kirill) har so'rovga qo'shiladi.
        messages = uz_script.with_rule(messages)
        # Qozoqcha hujjat: matn qozoq tilida yozilsin (kazakh_doc.py).
        messages = kazakh_doc.with_rule(messages)

        has_book = any(
            any(marker in msg.get("content", "") for marker in self._BOOK_MODE_MARKERS)
            for msg in messages if msg.get("role") == "user"
        )
        if has_book:
            messages = [{"role": "system", "content": self._BOOK_MODE_SYSTEM}] + list(messages)

        async def _do_request(model: str) -> str:
            params = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            if response_format:
                params["response_format"] = response_format
            # O'ylash ulushi (admin paneldagi "🧠 AI o'ylashi"): premium taqdimot bilan bir xil sozlama.
            from services.premium_presentation import llm_client as _premium_llm
            reasoning, budgeted = _premium_llm.reasoning_for(max_tokens, model)
            if reasoning is not None:
                params["extra_body"] = {"reasoning": reasoning}
                if max_tokens:
                    params["max_tokens"] = budgeted
            resp = await self.client.chat.completions.create(**params)
            choice = resp.choices[0]
            answer = (choice.message.content or "").strip()
            if not answer and getattr(choice, "finish_reason", "") == "length":
                # Fikrlovchi modellar tokenni "o'ylashga" sarflab, matn yozishga
                # yetkazmaydi: bir marta kattaroq limit va kamroq o'ylash bilan qayta so'raymiz.
                params["max_tokens"] = min(int(params["max_tokens"] or 4000) * 2 + 1500, 16000)
                params["extra_body"] = {"reasoning": _premium_llm.LEAN_REASONING}
                resp = await self.client.chat.completions.create(**params)
                answer = (resp.choices[0].message.content or "").strip()
            if not answer:
                # Bo'sh javob muvaffaqiyat emas: keyingi modelga o'tiladi.
                # Ilgari u jimgina qabul qilinib, hujjatda bo'lim matni
                # bo'sh qolardi (sarlavha va to'g'ridan-to'g'ri rasm).
                raise ValueError(f"{model}: bo'sh javob qaytardi")
            return answer

        # Tanlangan model ishlamasa zaxira ro'yxati bo'yicha keyingisiga
        # o'tiladi. Ilgari bitta zaxira bor edi va u faqat 502/503/504 da
        # ishlardi — model nomi noto'g'ri bo'lsa (404 yoki "no endpoints")
        # xizmat butunlay to'xtardi.
        from config import AI_MODEL_FALLBACKS

        # `fallback=False` — aynan shu model tekshirilmoqda (admin paneldagi
        # sinov). Zaxiraga o'tilsa, ishlamaydigan model "ishladi" bo'lib
        # ko'rinardi va saqlanib qolardi.
        chain = [current_model]
        if fallback:
            chain += [m for m in AI_MODEL_FALLBACKS if m != current_model]
        last_error = None
        for index, model in enumerate(chain):
            try:
                answer = await _do_request(model)
                AIService._last_served_model = model
                try:
                    from services import ai_usage

                    ai_usage.record("text", model, service=ai_usage.current() or "Hujjatlar (boshqa)")  # AI nazorati
                except Exception:
                    pass
                if model != current_model:
                    logger.warning(f"Zaxira model ishlatildi: {model}")
                return answer
            except Exception as e:
                last_error = e
                if index + 1 >= len(chain):
                    break
                logger.warning(
                    f"Model ishlamadi ({model}): {str(e)[:150]} — "
                    f"{chain[index + 1]} ga o'tilmoqda"
                )
        logger.error(f"Ro'yxatdagi hamma model ishlamadi: {str(last_error)[:200]}")
        raise last_error

    async def generate_presentation_content(self, topic: str, slide_count: int, language: str) -> Dict:
        """Generate presentation content with AI - new structured format"""
        try:
            if language == "uz":
                prompt = self._get_presentation_prompt_uz(topic, slide_count)
            elif language == "ru":
                prompt = self._get_presentation_prompt_ru(topic, slide_count)
            else:
                prompt = self._get_presentation_prompt_en(topic, slide_count)

            # Kirill matn lotinga qaraganda ancha ko'p token oladi: javob
            # o'rtada uzilib, slaydlar bo'sh qolmasin.
            token_limit = 16000 if uz_script.current() == uz_script.CYRILLIC else 12000
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=token_limit,
                temperature=0.7
            )

            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            content_str = content_str.strip()
            if not content_str:
                logger.warning("Empty AI response for presentation, retrying once...")
                response = await self._make_request(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=token_limit,
                    temperature=0.7
                )
                content_str = response.strip()
                if content_str.startswith("```json"):
                    content_str = content_str[7:]
                if content_str.startswith("```"):
                    content_str = content_str[3:]
                if content_str.endswith("```"):
                    content_str = content_str[:-3]
                content_str = content_str.strip()
                if not content_str:
                    raise ValueError("AI returned empty response after retry")
            
            content = self._parse_json_safely(content_str)
            
            if 'slides' not in content:
                logger.error("No 'slides' key in content")
                raise ValueError("Content must contain 'slides' key")
            
            for idx, slide in enumerate(content['slides']):
                if 'title' not in slide:
                    slide['title'] = f"Slayd {idx + 1}"
                slide_layouts.ensure_content(slide)
                if 'content' not in slide:
                    slide['content'] = ""
                    
            logger.info(f"Generated presentation with {len(content['slides'])} slides")

            # Model kelishilgan sondan kam slayd qaytargan bo'lsa (ko'pincha
            # javob token chegarasida uzilib qolganda) yetishmagani alohida
            # so'raladi: mijoz to'lagan varaq soni to'liq bo'lishi kerak.
            content = await self._top_up_main_slides(content, topic, slide_count, language)

            content = self._normalize_slide_structure(content, slide_count, language)

            # Kirish, xulosa yoki reja bo'sh kelsa (javob uzilganda shunday
            # bo'ladi) mijozga bo'sh varaq ketmasin.
            content = await self._fill_empty_fixed_slides(content, topic, language)
            content = await self._fill_empty_main_slides(content, topic, language)

            for slide in content.get('slides', []):
                if slide.get('layout') == 'table' and not slide.get('table_data', {}).get('rows'):
                    try:
                        table_data = await self.generate_table_data(topic, 1, language)
                        slide['table_data'] = table_data
                    except Exception as te:
                        logger.error(f"Error pre-generating table data: {te}")

            return content

        except Exception as e:
            logger.error(f"Error generating presentation content: {e}")
            raise

    # Tuzilmadagi qat'iy slaydlar: muqova, reja, kirish, xulosa, rahmat.
    # Qolgani — asosiy slaydlar. Adabiyotlar ro'yxati oddiy taqdimotga
    # qo'yilmaydi — uning o'rni asosiy slaydga beriladi.
    _FIXED_LAYOUTS = {'cover', 'plan', 'intro', 'conclusion', 'references',
                      'thanks', 'table'}

    @staticmethod
    def main_slide_count(slide_count: int) -> int:
        """Asosiy slaydlar soni.

        Mijoz tanlagan son — muqova va rejadan KEYINGI slaydlar: kirish, asosiy
        slaydlar va xulosa shu songa kiradi (rahmat slaydi ham qo'shimcha).
        Ilgari muqova, reja, kirish, xulosa va rahmat ham hisobga kirardi va
        10 slaydlik taqdimotda asosiy mavzuga atigi 6 ta slayd qolardi.
        """
        return max(int(slide_count) - 2, 1)

    @staticmethod
    def _first_sentence(text: str, limit: int = 220) -> str:
        text = re.sub(r"\s+", " ", str(text or "")).strip()
        match = re.match(r"(.+?[.!?…])(\s|$)", text)
        sentence = (match.group(1) if match else text)[:limit].strip()
        return sentence

    def _fallback_fixed_text(self, kind: str, topic: str, mains: list, language: str) -> str:
        """AI ishlamaganda taqdimotning o'z slaydlaridan yig'ilgan matn."""
        titles = [str(m.get('title') or '').strip() for m in mains if m.get('title')]
        if kind == 'conclusion':
            parts = [self._first_sentence(m.get('content')) for m in mains[-4:]]
            parts = [x for x in parts if x]
            if parts:
                return " ".join(parts)
        lead = {
            'uz': f"Ushbu taqdimotda \"{topic}\" mavzusi ko'rib chiqiladi.",
            'ru': f"В этой презентации рассматривается тема «{topic}».",
            'en': f"This presentation covers the topic \"{topic}\".",
        }.get(language, "")
        listed = ", ".join(titles[:4])
        tail = {
            'uz': f" Asosiy masalalar: {listed}." if listed else "",
            'ru': f" Основные вопросы: {listed}." if listed else "",
            'en': f" Key questions: {listed}." if listed else "",
        }.get(language, "")
        return (lead + tail).strip()

    async def _fill_empty_main_slides(self, content: Dict, topic: str, language: str) -> Dict:
        """Matnsiz qolgan asosiy slaydlar uchun matn qayta so'raladi.

        Model ba'zan slayd matnini kutilmagan maydonga yozadi yoki javob uzilib, sarlavhadan keyin
        matn qolmaydi. Ilgari bunday slayd rasm (yoki raqam) bilan, lekin matnsiz chiqardi — mijoz
        PowerPoint'da "Double-tap to add text" degan bo'sh qutini ko'rardi.
        """
        slides = content.get('slides', [])
        for slide in slides:
            slide_layouts.ensure_content(slide)
        empty = [s for s in slides if s.get('layout') not in self._FIXED_LAYOUTS
                 and not str(s.get('content') or '').strip() and str(s.get('title') or '').strip()]
        if not empty:
            return content
        logger.warning("Matnsiz %d ta asosiy slayd — matn qayta so'ralmoqda", len(empty))
        texts = await asyncio.gather(*(self._generate_slide_content(topic, s.get('title', ''), language,
                                                                    s.get('layout') or 'right_image')
                                       for s in empty), return_exceptions=True)
        for slide, text in zip(empty, texts):
            if isinstance(text, str) and text.strip():
                slide['content'] = clean_text(text).strip()
        return content

    async def _fill_empty_fixed_slides(self, content: Dict, topic: str, language: str) -> Dict:
        """Bo'sh kirish, xulosa va reja bandlarini to'ldiradi.

        Xulosa slaydi matnsiz ketgan hollar bo'lgan: model JSON'i uzilganda
        `_normalize_slide_structure` uni bo'sh joy bilan to'ldirardi va hech
        kim keyin qaytib yozmasdi.
        """
        slides = content.get('slides', [])

        def empty(slide) -> bool:
            return not str(slide.get('content') or '').strip()

        intro = [s for s in slides if s.get('layout') == 'intro' and empty(s)]
        conclusion = [s for s in slides if s.get('layout') == 'conclusion' and empty(s)]
        plans = [s for s in slides if s.get('layout') == 'plan'
                 and not [i for i in (s.get('plan_items') or []) if str(i).strip()]]
        if not (intro or conclusion or plans):
            return content

        mains = [s for s in slides if s.get('layout') not in self._FIXED_LAYOUTS]
        logger.warning("Taqdimotda bo'sh slaydlar: kirish=%d xulosa=%d reja=%d — to'ldirilmoqda",
                       len(intro), len(conclusion), len(plans))

        for slide in plans:
            items = [self._shorten_plan_item(str(m.get('title') or '')) for m in mains]
            slide['plan_items'] = [i for i in items if i][:4]

        wanted = []
        if intro:
            wanted.append('"intro"')
        if conclusion:
            wanted.append('"conclusion"')
        written = {}
        if wanted and mains:
            digest = "\n".join(f"- {m.get('title', '')}: {self._first_sentence(m.get('content'))}"
                               for m in mains[:12])
            prompts = {
                'uz': (f'"{topic}" mavzusidagi taqdimotning slaydlari:\n{digest}\n\n'
                       f'Shu slaydlar asosida quyidagilarni yozing: {", ".join(wanted)}. '
                       f'Har biri 3-4 ta to\'liq gap (taxminan 50 so\'z), slaydlardagi '
                       f'fikrlardan foydalaning, yangi raqam yoki fakt qo\'shmang.\n'
                       f'Faqat JSON: {{"intro": "...", "conclusion": "..."}}'),
                'ru': (f'Слайды презентации по теме "{topic}":\n{digest}\n\n'
                       f'На их основе напишите: {", ".join(wanted)}. Каждый по 3-4 полных '
                       f'предложения (около 50 слов), опирайтесь на мысли слайдов, не '
                       f'добавляйте новых цифр и фактов.\n'
                       f'Только JSON: {{"intro": "...", "conclusion": "..."}}'),
                'en': (f'Slides of a presentation on "{topic}":\n{digest}\n\n'
                       f'Based on them write: {", ".join(wanted)}. Each 3-4 full sentences '
                       f'(about 50 words), use the ideas on the slides, add no new numbers '
                       f'or facts.\nJSON only: {{"intro": "...", "conclusion": "..."}}'),
            }
            try:
                response = await self._make_request(
                    messages=[{"role": "user", "content": prompts.get(language, prompts['uz'])}],
                    max_tokens=1500, temperature=0.5,
                )
                written = self._parse_json_safely(response.strip().strip('`').lstrip('json'))
            except Exception as e:
                logger.error(f"Bo'sh slaydlar matni olinmadi: {e}")

        for kind, group in (('intro', intro), ('conclusion', conclusion)):
            for slide in group:
                text = str(written.get(kind) or "").strip() if isinstance(written, dict) else ""
                slide['content'] = text or self._fallback_fixed_text(kind, topic, mains, language)
        return content

    async def _top_up_main_slides(self, content: Dict, topic: str,
                                  slide_count: int, language: str) -> Dict:
        """Yetishmagan asosiy slaydlarni modeldan qo'shimcha so'rab oladi."""
        slides = content.get('slides', [])
        main = [s for s in slides if s.get('layout') not in self._FIXED_LAYOUTS]
        target = self.main_slide_count(slide_count)
        missing = target - len(main)
        if missing <= 0:
            return content

        titles = [s.get('title', '') for s in main if s.get('title')]
        known_uz = "; ".join(titles) or "yo'q"
        known_ru = "; ".join(titles) or "нет"
        known_en = "; ".join(titles) or "none"
        catalog = {lang: slide_layouts.describe(lang) for lang in ('uz', 'ru', 'en')}
        prompts = {
            'uz': (f'"{topic}" mavzusidagi taqdimot uchun YANA {missing} ta asosiy '
                   f'slayd yozing. Quyidagilar allaqachon bor, ularni takrorlamang: '
                   f'{known_uz}.\n'
                   f'Har slaydda: "title", "layout" (quyidagilardan mazmunga mosini tanlang, '
                   f'slaydlar bir-biridan farq qilsin), "items" — har biri '
                   f'{{"head": 1-4 so\'zli sarlavha, "text": bitta to\'liq gap, 15-25 so\'z}} '
                   f'(soni shablonga qarab).\n{catalog["uz"]}\n'
                   f'Faqat JSON: {{"slides": [...]}}'),
            'ru': (f'Напишите ЕЩЁ {missing} основных слайдов для презентации на тему '
                   f'"{topic}". Уже есть, не повторяйте: {known_ru}.\n'
                   f'В каждом слайде: "title", "layout" (выберите подходящий по смыслу из списка, '
                   f'слайды должны отличаться), "items" — каждый '
                   f'{{"head": заголовок из 1-4 слов, "text": одно полное предложение, 15-25 слов}} '
                   f'(количество зависит от шаблона).\n{catalog["ru"]}\n'
                   f'Только JSON: {{"slides": [...]}}'),
            'en': (f'Write {missing} MORE main slides for a presentation on "{topic}". '
                   f'Already present, do not repeat: {known_en}.\n'
                   f'Each slide: "title", "layout" (pick what fits the content from the list, '
                   f'slides must differ), "items" — each '
                   f'{{"head": 1-4 word heading, "text": one full sentence of 15-25 words}} '
                   f'(count depends on the layout).\n{catalog["en"]}\n'
                   f'JSON only: {{"slides": [...]}}'),
        }
        logger.warning("Taqdimotda %s ta asosiy slayd yetishmadi — qo'shimcha so'raldi",
                       missing)
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompts.get(language, prompts['uz'])}],
                max_tokens=4096, temperature=0.7,
            )
            extra = self._parse_json_safely(response.strip().strip('`').lstrip('json'))
        except Exception as e:
            logger.error(f"Qo'shimcha slaydlar olinmadi: {e}")
            return content

        added = []
        for slide in (extra.get('slides') or []):
            if not isinstance(slide, dict):
                continue
            if slide.get('layout') in self._FIXED_LAYOUTS:
                continue
            slide_layouts.ensure_content(slide)
            if not (slide.get('title') or '').strip() and not (slide.get('content') or '').strip():
                continue
            slide.setdefault('content', '')
            added.append(slide)
            if len(added) >= missing:
                break

        if not added:
            return content

        # Qo'shimchalar xulosadan OLDIN, oxirgi asosiy slayddan keyin turadi.
        tail_layouts = {'conclusion', 'references', 'thanks'}
        head = [s for s in slides if s.get('layout') not in tail_layouts]
        tail = [s for s in slides if s.get('layout') in tail_layouts]
        content['slides'] = head + added + tail
        logger.info("Qo'shimcha %s ta slayd qo'shildi", len(added))
        return content

    def _shorten_plan_item(self, item: str) -> str:
        """Shorten a plan item to a concise single phrase (max 6 words)."""
        if not item:
            return item
        item = re.sub(r'^\d+[\.\)\-\s]+', '', item).strip()
        for sep in [',', ';', '.', ' - ', ' – ', ' — ', ':']:
            if sep in item:
                item = item.split(sep)[0].strip()
                break
        words = item.split()
        if len(words) > 6:
            item = ' '.join(words[:6])
        return item

    def _normalize_slide_structure(self, content: Dict, slide_count: int, language: str) -> Dict:
        """Ensure slides follow the mandatory structure and enforce the ordered count.
        Structure: cover + plan + (intro + N main + conclusion = slide_count) + thanks.
        Adabiyotlar ro'yxati qo'yilmaydi — model yozgan bo'lsa ham tashlanadi.
        Jadval slaydi qo'shilmaydi: zich "tahlil jadvali" auditoriyada o'qilmaydi."""
        slides = content.get('slides', [])

        cover_slide = None
        plan_slide = None
        intro_slide = None
        main_slides = []
        conclusion_slide = None
        references_slide = None
        thanks_slide = None

        for slide in slides:
            layout = slide.get('layout', '')
            if layout == 'cover' and not cover_slide:
                cover_slide = slide
            elif layout == 'plan' and not plan_slide:
                plan_slide = slide
            elif layout == 'intro' and not intro_slide:
                intro_slide = slide
            elif layout == 'conclusion' and not conclusion_slide:
                conclusion_slide = slide
            elif layout == 'references' and not references_slide:
                references_slide = slide
            elif layout == 'thanks' and not thanks_slide:
                thanks_slide = slide
            elif layout == 'table':
                pass
            else:
                main_slides.append(slide)

        title_labels = {
            'uz': {'cover': '', 'plan': 'Reja', 'intro': 'Kirish', 'conclusion': 'Xulosa', 'references': 'Foydalangan adabiyotlar', 'thanks': ''},
            'ru': {'cover': '', 'plan': 'План', 'intro': 'Введение', 'conclusion': 'Заключение', 'references': 'Литература', 'thanks': ''},
            'en': {'cover': '', 'plan': 'Agenda', 'intro': 'Introduction', 'conclusion': 'Conclusion', 'references': 'References', 'thanks': ''}
        }
        labels = title_labels.get(language, title_labels['uz'])

        target_main = self.main_slide_count(slide_count)

        # Yetishmagan slaydlar BO'SH kataklar bilan to'ldirilmaydi. Ilgari
        # shunday qilinardi: model kelishilgan sondan kam slayd qaytarsa
        # (JSON token chegarasida uzilib qolsa ham shunday bo'ladi),
        # mijozga faqat fon ko'rinib turgan bo'sh varaqlar ketardi.
        # Yetishmovchilikni `generate_presentation_content` modeldan
        # qo'shimcha so'rab to'ldiradi; qolgani esa bo'lgani bo'yicha
        # yetkaziladi — bo'sh varaqdan ko'ra kamroq varaq yaxshiroq.
        if len(main_slides) < target_main:
            logger.warning(
                "Model %s ta asosiy slayd qaytardi (kerak: %s) — bo'sh varaq "
                "qo'shilmaydi", len(main_slides), target_main
            )

        main_slides = main_slides[:target_main]

        normalized = []

        if not cover_slide:
            cover_slide = {'title': '', 'content': '', 'layout': 'cover'}
        normalized.append(cover_slide)

        if not plan_slide:
            plan_slide = {'title': labels['plan'], 'content': '', 'layout': 'plan', 'plan_items': []}
        normalized.append(plan_slide)

        if not intro_slide:
            intro_slide = {'title': labels['intro'], 'content': '', 'layout': 'intro'}
        normalized.append(intro_slide)

        slide_counter = 0
        for i, slide in enumerate(main_slides):
            # Shablonni `slide_layouts.assign` tanlaydi (mazmun va mavzuga qarab);
            # noma'lum nom bo'lsa taklif sifatida qaralmaydi.
            if slide.get('layout') not in slide_layouts.CATALOG:
                slide['layout'] = ''
            if slide.get('title'):
                slide['title'] = self._strip_leading_numbering(slide['title'])
            normalized.append(slide)
            slide_counter += 1

        if not conclusion_slide:
            conclusion_slide = {'title': labels['conclusion'], 'content': '', 'layout': 'conclusion'}
        normalized.append(conclusion_slide)

        if not thanks_slide:
            thanks_slide = {'title': labels['thanks'], 'content': '', 'layout': 'thanks'}
        normalized.append(thanks_slide)

        return {'slides': normalized}

    # Misol: turli shablonlar ketma-ketligi. Model ketma-ketlikni ko'chirmasin
    # deb matnlar shartli; tartibni baribir `slide_layouts.assign` o'zi aralashtiradi.
    _EXAMPLE_LAYOUTS = ('four_cards', 'timeline', 'image_left_bullets', 'pillars', 'stats_row',
                        'quote_focus', 'comparison', 'glossary_rows', 'hub_spoke', 'numbered_list')

    def _build_example_slides_json(self, topic: str, main_count: int, lang: str) -> str:
        """Build dynamic example JSON with exactly main_count main slides"""
        samples = {
            'uz': ("Sarlavha", ["Birinchi jihat", "Ikkinchi jihat", "Uchinchi jihat", "To'rtinchi jihat", "Beshinchi jihat"],
                   "{head} haqida bitta to'liq, aniq va tugallangan gap yoziladi."),
            'ru': ("Заголовок", ["Первый аспект", "Второй аспект", "Третий аспект", "Четвёртый аспект", "Пятый аспект"],
                   "О разделе «{head}» пишется одно полное, точное и законченное предложение."),
            'en': ("Title", ["First aspect", "Second aspect", "Third aspect", "Fourth aspect", "Fifth aspect"],
                   "One complete, precise and finished sentence about {head} is written here."),
        }
        title, heads, template = samples.get(lang, samples['uz'])
        examples = []
        for i in range(main_count):
            name = self._EXAMPLE_LAYOUTS[i % len(self._EXAMPLE_LAYOUTS)]
            lo, hi = slide_layouts.CATALOG[name].slots or (4, 4)
            items = []
            for k in range(lo):
                item = {"head": heads[k], "text": template.format(head=heads[k])}
                if name == 'stats_row':
                    item["value"] = ["85%", "3,2", "47"][k % 3]
                items.append(item)
            slide = {"title": title, "layout": name, "items": items}
            examples.append(json.dumps(slide, ensure_ascii=False))

        headers = {
            'uz': [
                f'{{"title": "{topic}", "content": "", "layout": "cover"}}',
                '{"title": "Reja", "content": "", "layout": "plan", "plan_items": ["1. Mavzu haqida", "2. Asosiy tushunchalar", "3. Amaliy qollanilishi", "4. Xulosa"]}',
                '{"title": "Kirish", "content": "Mavzuning ahamiyati va dolzarbligi haqida kirish matni.", "layout": "intro"}'
            ],
            'ru': [
                f'{{"title": "{topic}", "content": "", "layout": "cover"}}',
                '{"title": "План", "content": "", "layout": "plan", "plan_items": ["1. О теме", "2. Основные понятия", "3. Применение", "4. Выводы"]}',
                '{"title": "Введение", "content": "Введение о важности и актуальности темы.", "layout": "intro"}'
            ],
            'en': [
                f'{{"title": "{topic}", "content": "", "layout": "cover"}}',
                '{"title": "Agenda", "content": "", "layout": "plan", "plan_items": ["1. About the topic", "2. Key concepts", "3. Applications", "4. Conclusions"]}',
                '{"title": "Introduction", "content": "Introduction about the importance and relevance of the topic.", "layout": "intro"}'
            ]
        }

        footers = {
            'uz': [
                '{"title": "Xulosa", "content": "Mavzuning asosiy fikrlarini jamlang.", "layout": "conclusion"}',
                '{"title": "", "content": "", "layout": "thanks"}'
            ],
            'ru': [
                '{"title": "Заключение", "content": "Обобщите основные идеи темы.", "layout": "conclusion"}',
                '{"title": "", "content": "", "layout": "thanks"}'
            ],
            'en': [
                '{"title": "Conclusion", "content": "Summarize the main ideas of the topic.", "layout": "conclusion"}',
                '{"title": "", "content": "", "layout": "thanks"}'
            ]
        }

        slides = list(headers.get(lang, headers['uz']))
        slides.extend(examples)
        slides.extend(footers.get(lang, footers['uz']))

        entries = ',\n        '.join(slides)
        example = '{\n    "slides": [\n        ' + entries + '\n    ]\n}'
        return example

    def _get_presentation_prompt_uz(self, topic: str, slide_count: int) -> str:
        """Get Uzbek prompt for presentation generation"""
        main_count = self.main_slide_count(slide_count)
        total_slides = main_count + 5
        example_json = self._build_example_slides_json(topic, main_count, 'uz')
        catalog = slide_layouts.describe('uz')
        kinds = min(main_count, 8)
        return f"""O'zbek tilida "{topic}" mavzusida professional taqdimot yarating.

STRUKTURA (jami {total_slides} slayd; muqova va reja hisobdan tashqari {slide_count} ta):
1. Muqova slayd (mavzu nomi va muallif uchun joy)
2. Reja slayd (4 ta reja punkti — har biri 2-4 so'zlik QISQA IBORA, jumlasiz, nuqtasiz)
3. Kirish slayd (~50 so'z, mavzuga umumiy kirish)
4-{3 + main_count}. Asosiy slaidlar ({main_count} ta) - har biri mavzuning turli jihatlarini yoritadi
{total_slides - 1}. Xulosa slayd (~50 so'z)
{total_slides}. Rahmat slayd ("E'tiboringiz uchun rahmat!")

ASOSIY SLAYDLAR: har biri uchun mazmuniga eng mos SHABLON ("layout") tanlang. Mavjud 25 ta shablon (qavs ichida "items" soni):
{catalog}

SHABLON TANLASH QOIDALARI:
- Slaydlar bir-biriga o'xshamasin: kamida {kinds} xil shablon ishlating, ketma-ket ikki slaydda bir xil shablon bo'lmasin, bitta shablon ko'pi bilan 2 marta.
- Mazmunga qarang: jarayon, bosqich yoki tarix — timeline, staircase, chevron_process; ikki narsani taqqoslash — comparison; raqamli ma'lumotlar — stats_row (har elementda "value") yoki stat_hero (slaydda "stat"); tushuncha va atamalar — glossary_rows, quote_focus; tur va guruhlar — pillars, four_cards, icon_row; tarkib va omillar — hub_spoke.
- Rasmli shablonlar (right_image, left_image, horizontal_image, image_top_columns, image_left_bullets, image_right_cards, image_overlay) asosiy slaydlarning taxminan uchdan biridan ko'pida bo'lmasin.

HAR ASOSIY SLAYD UCHUN:
- "title": slayd sarlavhasi
- "layout": yuqoridagi nomlardan biri
- "items": shablondagi sondagi elementlar; har element {{"head": 1-4 so'zli qisqa sarlavha (MAJBURIY), "text": BITTA to'liq gap, 15-25 so'z}}
- ixtiyoriy: elementda "value" (raqam, masalan "85%"); slaydda "stat": {{"value": "85%", "label": "qisqa izoh"}}
- Har elementning matni MUSTAQIL bo'lsin: bir element gapi boshqasida davom etmasin.
- Placeholder ([...]) YOZMANG — HAQIQIY, mavzuga oid matn yozing!

{timeframe.year_rule('uz')}

MUHIM: Faqat JSON formatda javob bering! Jami {total_slides} ta slayd bo'lishi SHART (asosiy slaidlar soni: {main_count} ta)!
{example_json}"""

    def _get_presentation_prompt_ru(self, topic: str, slide_count: int) -> str:
        """Get Russian prompt for presentation generation"""
        main_count = self.main_slide_count(slide_count)
        total_slides = main_count + 5
        example_json = self._build_example_slides_json(topic, main_count, 'ru')
        catalog = slide_layouts.describe('ru')
        kinds = min(main_count, 8)
        return f"""Создайте профессиональную презентацию на тему "{topic}" на русском языке.

СТРУКТУРА (всего {total_slides} слайдов; титульный и план не входят в {slide_count}):
1. Титульный слайд (название темы и место для автора)
2. Слайд с планом (4 пункта — каждый КРАТКАЯ ФРАЗА из 2-4 слов, без запятых и точек)
3. Введение (~50 слов, общее введение в тему)
4-{3 + main_count}. Основные слайды ({main_count} шт) - каждый освещает разные аспекты темы
{total_slides - 1}. Заключение (~50 слов)
{total_slides}. Слайд благодарности ("Спасибо за внимание!")

ОСНОВНЫЕ СЛАЙДЫ: для каждого выберите ШАБЛОН ("layout"), лучше всего подходящий по смыслу. Доступно 25 шаблонов (в скобках — число "items"):
{catalog}

ПРАВИЛА ВЫБОРА ШАБЛОНА:
- Слайды не должны быть похожи друг на друга: используйте не менее {kinds} разных шаблонов, два слайда подряд не должны иметь один шаблон, один шаблон — не более 2 раз.
- Смотрите на смысл: процесс, этапы или история — timeline, staircase, chevron_process; сравнение двух вещей — comparison; числовые данные — stats_row (в каждом элементе "value") или stat_hero ("stat" в слайде); понятия и термины — glossary_rows, quote_focus; виды и группы — pillars, four_cards, icon_row; состав и факторы — hub_spoke.
- Шаблоны с изображением (right_image, left_image, horizontal_image, image_top_columns, image_left_bullets, image_right_cards, image_overlay) — не более трети основных слайдов.

ДЛЯ КАЖДОГО ОСНОВНОГО СЛАЙДА:
- "title": заголовок слайда
- "layout": одно из названий выше
- "items": столько элементов, сколько указано для шаблона; каждый {{"head": короткий заголовок из 1-4 слов (ОБЯЗАТЕЛЬНО), "text": ОДНО полное предложение, 15-25 слов}}
- по желанию: в элементе "value" (число, например "85%"); в слайде "stat": {{"value": "85%", "label": "краткое пояснение"}}
- Текст каждого элемента НЕЗАВИСИМ: предложение из одного элемента не продолжается в другом.
- НЕ пишите placeholder в скобках — пишите НАСТОЯЩИЙ текст по теме!

{timeframe.year_rule('ru')}

ВАЖНО: Отвечайте ТОЛЬКО в формате JSON! Всего {total_slides} слайдов ОБЯЗАТЕЛЬНО (основных слайдов: {main_count})!
{example_json}"""

    def _get_presentation_prompt_en(self, topic: str, slide_count: int) -> str:
        """Get English prompt for presentation generation"""
        main_count = self.main_slide_count(slide_count)
        total_slides = main_count + 5
        example_json = self._build_example_slides_json(topic, main_count, 'en')
        catalog = slide_layouts.describe('en')
        kinds = min(main_count, 8)
        return f"""Create a professional presentation on "{topic}" in English.

STRUCTURE (total {total_slides} slides; the cover and agenda are not counted in the {slide_count} ordered):
1. Cover slide (topic name and author placeholder)
2. Agenda slide (4 points — each a SHORT PHRASE of 2-4 words, no full sentences, no punctuation)
3. Introduction (~50 words, general intro to topic)
4-{3 + main_count}. Main slides ({main_count} total) - each covers different aspects
{total_slides - 1}. Conclusion (~50 words)
{total_slides}. Thank you slide ("Thank you for your attention!")

MAIN SLIDES: for each one choose the LAYOUT ("layout") that best fits its content. 25 layouts are available (number of "items" in brackets):
{catalog}

LAYOUT CHOICE RULES:
- Slides must not look alike: use at least {kinds} different layouts, never the same layout on two slides in a row, each layout at most 2 times.
- Look at the content: process, stages or history — timeline, staircase, chevron_process; comparing two things — comparison; numeric data — stats_row (a "value" in every item) or stat_hero (a "stat" on the slide); concepts and terms — glossary_rows, quote_focus; types and groups — pillars, four_cards, icon_row; composition and factors — hub_spoke.
- Image layouts (right_image, left_image, horizontal_image, image_top_columns, image_left_bullets, image_right_cards, image_overlay) on no more than about a third of the main slides.

FOR EACH MAIN SLIDE:
- "title": slide title
- "layout": one of the names above
- "items": as many items as the layout lists; each {{"head": short heading of 1-4 words (REQUIRED), "text": ONE full sentence of 15-25 words}}
- optional: "value" in an item (a number such as "85%"); "stat" on the slide: {{"value": "85%", "label": "short note"}}
- Each item's text must be INDEPENDENT: a sentence in one item must not continue in another.
- Do NOT write placeholder text in brackets — write REAL content about the topic!

{timeframe.year_rule('en')}

IMPORTANT: Respond ONLY in JSON format! Total {total_slides} slides REQUIRED (main slides: {main_count})!
{example_json}"""

    async def generate_document_content(self, topic: str, section_count: int, document_type: str, language: str,
                                        min_pages: int = None, max_pages: int = None) -> Dict:
        """Generate document content with AI - each section separately.

        `min_pages`/`max_pages` berilsa, bo'lim uzunligi tanlangan hajmdan (titul va
        rejadan keyingi varaqlar) hisoblanadi.
        """
        try:
            outline = await self._generate_document_outline(topic, section_count, document_type, language)

            word_plan = None
            if min_pages and max_pages:
                word_plan = document_word_plan(min_pages, max_pages, max(len(outline['sections']) - 2, 1))
                logger.info("%s: %s-%s varaq, bo'lim uzunligi %s", document_type, min_pages, max_pages, word_plan)

            sections = []
            titles = list(outline['sections'])
            previous = ""
            for i, section_title in enumerate(titles):
                if word_plan and 0 < i < len(titles) - 1:
                    # Asosiy bo'lim — mijoz rejasidagi kabi: hajm to'lmasa davomi so'raladi.
                    # Ilgari model so'ralganining 60-70 foizini yozsa ham qabul qilinar edi:
                    # 25-30 varoq tanlagan mijoz 19 varoqlik mustaqil ish olardi.
                    section_content = await self._generate_subsection_content(
                        topic, topic, section_title, language, word_plan["body"],
                        flow={"plan": titles[1:-1],
                              "before": titles[i - 1] if i > 1 else "",
                              "after": titles[i + 1] if i + 1 < len(titles) - 1 else "",
                              "tail": previous},
                    )
                else:
                    section_content = await self._generate_section_content(
                        topic, section_title, i + 1, len(titles), document_type, language,
                        word_plan=word_plan
                    )
                sections.append({
                    "title": section_title,
                    "content": section_content
                })
                previous = section_content

            references = await self._generate_references(topic, language)
            
            # Jadval, rasm va sxema faqat mijoz "qo'shimchalar"da tanlaganda
            # qo'shiladi (document_service._add_section_extras): qo'shimchasiz
            # mustaqil ish oddiy matn. Ilgari bu yerda har safar katta jadval
            # ham yaratilardi va ikkinchi varaqqa o'tib ketardi.
            result = {
                "title": topic,
                "sections": sections,
                "references": references
            }

            await self.add_uzbek_opening(result, topic, language)

            return result

        except Exception as e:
            logger.error(f"Error generating document content: {e}")
            raise

    @staticmethod
    def _strip_leading_numbering(title: str) -> str:
        """Remove numbering the builder adds itself ('1.', 'III.I', '1-BOB.')."""
        return strip_leading_numbering(title)

    # The plan has to fit on one page. Models like to append a colon subtitle
    # ("Klassik maktablar: XV asrdan XIX asrgacha"), which doubles every entry
    # and pushes the plan onto a second page, so the tail is dropped here —
    # the prompt rule alone does not hold reliably.
    _TITLE_RULE = {
        "uz": "Sarlavha QISQA bo'lsin — ko'pi bilan 7 so'z. Ikki nuqta (:) qo'yib qo'shimcha izoh yozmang.",
        "ru": "Название КОРОТКОЕ — максимум 7 слов. Не добавляйте подзаголовок через двоеточие (:).",
        "en": "Keep the title SHORT — at most 7 words. Do not add a subtitle after a colon (:).",
    }

    @classmethod
    def _title_rule(cls, language: str) -> str:
        return cls._TITLE_RULE.get(language, cls._TITLE_RULE["uz"])

    # Reja mavzuning o'zidan kelib chiqishi kerak. Ilgari promptda faqat
    # "har bo'lim turli jihatlarni qamrab olsin" degan gap bor edi va model
    # har qanday mavzuga bitta shablonni yopishtirardi: tarixi →
    # nazariy asoslari → hozirgi holati → muammolar va istiqbollar. Shu
    # sababli har bir kurs ishi asrlar tarixidan boshlanib ketardi.
    _PLAN_RULE = {
        "uz": """REJA MAVZUNING O'ZIDAN KELIB CHIQSIN:
- Avval mavzu qaysi sohaga tegishli ekanini aniqlang (texnika, iqtisod, huquq,
  tibbiyot, pedagogika, adabiyot, tabiiy fan va h.k.) va shu soha mutaxassisi
  bu mavzu bo'yicha qanday savollarga javob berishini o'ylang. Bo'limlar AYNAN
  shu savollarga javob bersin.
- Har bo'lim nomida mavzuning o'z tushunchalari bo'lsin — nomga qarab qaysi
  mavzu ekani bilinsin.
- Mavzu tarixiy bo'lmasa, birinchi bo'limni "tarixi", "rivojlanish
  bosqichlari", "shakllanishi" deb boshlamang va asrlarni tilga olmang.
- "Nazariy asoslari — tahlil — muammolar va istiqbollar" kabi har qanday
  mavzuga yopishtiriladigan shablondan foydalanmang.
- Bo'limlar bir-birini takrorlamasin: har biri boshqa savolga javob bersin.""",
        "ru": """ПЛАН ДОЛЖЕН ВЫТЕКАТЬ ИЗ САМОЙ ТЕМЫ:
- Сначала определите, к какой области относится тема (техника, экономика,
  право, медицина, педагогика, литература, естественные науки и т.д.) и на
  какие вопросы по ней отвечал бы специалист. Главы отвечают ИМЕННО на эти
  вопросы.
- В названии каждой главы должны быть собственные понятия темы — по названию
  должно быть понятно, о какой теме идёт речь.
- Если тема не историческая, не начинайте первую главу с "истории", "этапов
  развития", "становления" и не упоминайте века.
- Не используйте шаблон "теоретические основы — анализ — проблемы и
  перспективы", который подходит к любой теме.
- Главы не должны повторять друг друга: каждая отвечает на свой вопрос.""",
        "en": """THE PLAN MUST COME FROM THE TOPIC ITSELF:
- First work out which field the topic belongs to (engineering, economics, law,
  medicine, education, literature, natural science and so on) and what
  questions a specialist in that field would answer. The chapters answer
  EXACTLY those questions.
- Every chapter title must carry the topic's own concepts — the title alone
  should say which topic this is.
- If the topic is not historical, do not open with "history", "stages of
  development" or "formation", and do not mention centuries.
- Do not use the one-size-fits-all template "theoretical foundations —
  analysis — problems and prospects".
- Chapters must not repeat one another: each answers a different question.""",
    }

    _SUBPLAN_RULE = {
        "uz": """- Kichik bo'limlar shu bo'limning ichini ochsin, mavzuni qaytadan
  boshlamasin.
- Nomlarda mavzuning aniq tushunchalari bo'lsin; "mohiyati", "ahamiyati",
  "muammolari" kabi umumiy so'zlar bilan cheklanmang.
- Mavzu tarixiy bo'lmasa, tarixga oid kichik bo'lim qo'shmang.""",
        "ru": """- Подразделы раскрывают содержание ИМЕННО этой главы, а не начинают
  тему заново.
- В названиях должны быть конкретные понятия темы; не ограничивайтесь общими
  словами "сущность", "значение", "проблемы".
- Если тема не историческая, не добавляйте подраздел об истории.""",
        "en": """- Subsections open up THIS chapter, they do not start the topic again.
- Titles must carry the topic's concrete concepts; do not settle for generic
  words such as "essence", "importance", "problems".
- If the topic is not historical, do not add a subsection about history.""",
    }

    # Asrlar QOIDASI — faqat yozilish shakli haqida. Ilgari ikkita variant
    # bor edi va sukut bo'yicha "asrlarni ALBATTA Rim raqamida yozing"
    # ishlatilardi; model buni "asrlarni qo'sh" deb tushunib, har rejaga
    # XX asrni kiritardi.
    _CENTURY_RULE = {
        "uz": ("Agar mavzuda asrlar tilga olinsa, ularni Rim raqamida yozing "
               "(masalan, XX asr). Mavzu tarix bilan bog'liq bo'lmasa, "
               "asrlarni O'ZINGIZDAN QO'SHMANG."),
        "ru": ("Если тема связана с историческими периодами — пишите века "
               "римскими цифрами (например, XX век). Если тема не "
               "историческая — НЕ добавляйте их."),
        "en": ("If the topic involves historical periods, write centuries in "
               "Roman numerals (e.g., XX century). If the topic is not "
               "historical — do NOT add century references."),
    }

    @classmethod
    def _plan_rule(cls, language: str, topic: str = "") -> str:
        """Reja qoidasi.

        O'zbekistonga oid mavzularda boblar ketma-ketligi qat'iy
        belgilangan (konseptual — bugungi holat — istiqbollar), shuning
        uchun "shablondan foydalanmang" degan band olib tashlanadi: aks
        holda ikki qoida bir-biriga zid bo'lib qolardi.
        """
        rule = cls._PLAN_RULE.get(language, cls._PLAN_RULE["uz"])
        if topic and uzbekistan.is_uzbek_topic(topic):
            rule = "\n".join(
                line for line in rule.splitlines()
                if "shablondan" not in line
                and "шаблон" not in line
                and "one-size-fits-all" not in line
                and "analysis — problems" not in line
                and "перспективы" not in line
                and "istiqbollar" not in line
            )
        return rule

    @classmethod
    def _subplan_rule(cls, language: str) -> str:
        return cls._SUBPLAN_RULE.get(language, cls._SUBPLAN_RULE["uz"])

    @classmethod
    def _century_rule(cls, language: str) -> str:
        return cls._CENTURY_RULE.get(language, cls._CENTURY_RULE["uz"])

    @classmethod
    def _tidy_title(cls, title: str) -> str:
        cleaned = cls._strip_leading_numbering(str(title or ""))
        head, separator, _ = cleaned.partition(":")
        if separator and len(head.split()) >= 2:
            cleaned = head
        return cleaned.strip(" .;—–-") or str(title or "").strip()

    async def _generate_document_outline(self, topic: str, section_count: int, document_type: str, language: str) -> Dict:
        """Generate document outline with section titles"""
        try:
            if language == "uz":
                if document_type == "independent_work":
                    prompt = f"""O'zbek tilida "{topic}" mavzusida mustaqil ish uchun {section_count} ta bo'lim sarlavhalarini yarating.

Bo'limlar:
1. Kirish
2-{section_count-1}. Asosiy bo'limlar
{section_count}. Xulosa

{self._plan_rule("uz", topic)}

MUHIM: Sarlavhalarga raqam qo'shmang (masalan "1.", "1.1", "2.3" kabi boshlamang).

JSON formatda javob bering:
{{"sections": ["Bo'lim 1 sarlavhasi", "Bo'lim 2 sarlavhasi", ...]}}"""
                else:
                    prompt = f"""O'zbek tilida "{topic}" mavzusida referat uchun {section_count} ta bo'lim sarlavhalarini yarating.

Bo'limlar:
1. Kirish
2-{section_count-1}. Asosiy bo'limlar  
{section_count}. Xulosa

{self._plan_rule("uz", topic)}

MUHIM: Sarlavhalarga raqam qo'shmang (masalan "1.", "1.1", "2.3" kabi boshlamang).

JSON formatda javob bering:
{{"sections": ["Bo'lim 1 sarlavhasi", "Bo'lim 2 sarlavhasi", ...]}}"""
            elif language == "ru":
                doc_type_ru = "самостоятельной работы" if document_type == "independent_work" else "реферата"
                prompt = f"""Создайте {section_count} заголовков разделов для {doc_type_ru} на тему "{topic}" на русском языке.

Разделы:
1. Введение
2-{section_count-1}. Основные разделы
{section_count}. Заключение

{self._plan_rule("ru", topic)}

ВАЖНО: Не добавляйте номера к заголовкам (не начинайте с "1.", "1.1", "2.3" и т.д.).

Ответьте в формате JSON:
{{"sections": ["Заголовок раздела 1", "Заголовок раздела 2", ...]}}"""
            else:
                doc_type_en = "independent work" if document_type == "independent_work" else "research paper"
                prompt = f"""Create {section_count} section titles for {doc_type_en} on "{topic}" in English.

Sections:
1. Introduction
2-{section_count-1}. Main sections
{section_count}. Conclusion

{self._plan_rule("en", topic)}

IMPORTANT: Do not include numbers in the titles (do not start with "1.", "1.1", "2.3", etc.).

Respond in JSON format:
{{"sections": ["Section 1 title", "Section 2 title", ...]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000,
                temperature=0.7
            )

            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            content_str = content_str.strip()

            # Robust JSON extraction — AI sometimes returns trailing prose,
            # truncated/unterminated strings, or no closing brace at all.
            outline = None
            try:
                outline = json.loads(content_str)
            except json.JSONDecodeError:
                # Try a balanced {...} block first
                m = re.search(r'\{.*\}', content_str, re.DOTALL)
                if m:
                    try:
                        outline = json.loads(m.group(0))
                    except json.JSONDecodeError:
                        outline = None

            if outline is None:
                # Final fallback: pull section titles directly out of any
                # quoted strings that look like real titles (handles both
                # unterminated strings AND completely missing closing brace).
                titles = re.findall(r'"([^"\n]{5,200})"', content_str)
                # Drop the literal "sections" key if it was matched
                titles = [t for t in titles if t.lower() != "sections"]
                if titles and len(titles) >= 2:
                    outline = {"sections": titles[:section_count]}
                    logger.warning(
                        f"Outline JSON malformed, extracted {len(outline['sections'])} titles via fallback"
                    )
                else:
                    raise json.JSONDecodeError(
                        "Could not extract outline from AI response",
                        content_str, 0,
                    )

            outline['sections'] = [
                self._tidy_title(s) for s in outline.get('sections', [])
            ]
            return outline

        except Exception as e:
            logger.error(f"Error generating document outline: {e}")
            raise

    async def _generate_section_content(self, topic: str, section_title: str, section_num: int, total_sections: int, document_type: str, language: str, word_plan: dict = None) -> str:
        """Generate content for a specific section.

        `word_plan` — tanlangan varaq soniga qarab hisoblangan so'z chegaralari
        (`document_word_plan`); berilmasa bo'limlar soniga qarab taxmin qilinadi.
        """
        try:
            # Determine word targets based on section count (proxy for page target)
            if word_plan:
                intro_words = word_plan["intro"]
                body_words = word_plan["body"]
                conclusion_words = word_plan["conclusion"]
            elif total_sections <= 6:  # 10-15 pages
                intro_words = "150-200"
                body_words = "280-350"
                conclusion_words = "200-250"
            elif total_sections <= 9:  # 15-20 pages
                intro_words = "200-250"
                body_words = "380-450"
                conclusion_words = "280-330"
            else:  # 20+ pages
                intro_words = "250-300"
                body_words = "500-600"
                conclusion_words = "350-450"

            common_rules = f"""
QOIDALAR:
{heading_rule("uz")}
- Faqat oddiy matn yozing, hech qanday maxsus belgi ishlatmang (#, @, &, *, {{, }}, [, ], va h.k.)
- Matnda takrorlanish bo'lmasin - har bir gap yangi ma'lumot bersin
- Markdown formatlash ishlatmang (**, *, _, __ va h.k.)
- Professional akademik til ishlating
- Faqat sof matn, ro'yxatlar yoki raqamli punktlar bo'lmasin
{timeframe.prose_year_rule("uz")}"""

            common_rules_ru = f"""
ПРАВИЛА:
{heading_rule("ru")}
- Пишите только простой текст без специальных символов (#, @, &, *, {{, }}, [, ] и т.д.)
- Избегайте повторений - каждое предложение должно содержать новую информацию
- Не используйте форматирование Markdown (**, *, _, __ и т.д.)
- Используйте профессиональный академический язык
- Только чистый текст без списков и нумерации
{timeframe.prose_year_rule("ru")}"""

            common_rules_en = f"""
RULES:
{heading_rule("en")}
- Write only plain text without special characters (#, @, &, *, {{, }}, [, ], etc.)
- Avoid repetition - each sentence should provide new information
- Do not use Markdown formatting (**, *, _, __, etc.)
- Use professional academic language
- Only plain text without lists or numbered points
{timeframe.prose_year_rule("en")}"""

            if language == "uz":
                if section_num == 1:
                    prompt = f"""O'zbek tilida "{topic}" mavzusidagi "{section_title}" bo'limi uchun professional akademik kirish yozing.

ANIQ {intro_words} so'z yozing — ko'proq yozmang. Mavzuning dolzarbligi, maqsadi va ahamiyatini yoritib bering.
{common_rules}"""
                elif section_num == total_sections:
                    prompt = f"""O'zbek tilida "{topic}" mavzusidagi "{section_title}" bo'limi uchun xulosa yozing.

ANIQ {conclusion_words} so'z yozing — ko'proq yozmang. Asosiy xulosalar, natijalar va tavsiyalarni yozing.
{common_rules}"""
                else:
                    prompt = f"""O'zbek tilida "{topic}" mavzusidagi "{section_title}" bo'limi uchun chuqur akademik mazmun yarating.

ANIQ {body_words} so'z yozing — ko'proq yozmang. Mavzuni to'liq yoritib, misollar va dalillar keltiring.
{common_rules}"""

            elif language == "ru":
                if section_num == 1:
                    prompt = f"""Напишите профессиональное академическое введение для раздела "{section_title}" по теме "{topic}" на русском языке.

СТРОГО {intro_words} слов — не больше. Опишите актуальность темы, цели и значимость.
{common_rules_ru}"""
                elif section_num == total_sections:
                    prompt = f"""Напишите заключение для раздела "{section_title}" по теме "{topic}" на русском языке.

СТРОГО {conclusion_words} слов — не больше. Изложите основные выводы, результаты и рекомендации.
{common_rules_ru}"""
                else:
                    prompt = f"""Напишите глубокое академическое содержание для раздела "{section_title}" по теме "{topic}" на русском языке.

СТРОГО {body_words} слов — не больше. Полностью раскройте тему с примерами и аргументами.
{common_rules_ru}"""
            else:
                if section_num == 1:
                    prompt = f"""Write professional academic introduction for "{section_title}" on "{topic}" in English.

EXACTLY {intro_words} words — no more. Describe the relevance, objectives and significance of the topic.
{common_rules_en}"""
                elif section_num == total_sections:
                    prompt = f"""Write conclusion for "{section_title}" on "{topic}" in English.

EXACTLY {conclusion_words} words — no more. Present main conclusions, results and recommendations.
{common_rules_en}"""
                else:
                    prompt = f"""Write deep academic content for "{section_title}" on "{topic}" in English.

EXACTLY {body_words} words — no more. Fully cover the topic with examples and arguments.
{common_rules_en}"""

            target = (body_words if 1 < section_num < total_sections
                      else (intro_words if section_num == 1 else conclusion_words))
            minimum_words = max(40, int(int(target.split("-")[0]) * 0.5))
            budget = token_budget(target, language)
            result = ""
            best = ""
            # Bo'lim matni bo'sh yoki juda qisqa chiqsa — qayta so'raladi (2 marta).
            # Ilgari bunday bo'lim bo'sh qolib, hujjatda sarlavhadan keyin darhol
            # rasm turardi; endi hujjat xato bilan to'xtaydi va to'lov olinmaydi.
            for attempt in range(3):
                response = await self._make_request(
                    messages=[
                        {"role": "system", "content": "You are an academic writer. The section heading is already printed in the document above your text; you produce only the body text that goes underneath it. Write clear, well-structured content as plain text only. Never use special characters, markdown, or formatting."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=int(budget * (1 + 0.5 * attempt)),
                    temperature=0.8 if attempt == 0 else 0.6
                )

                matn = strip_echoed_heading(response, [section_title, topic])
                matn = matn.replace('\n\n', ' ')
                matn = matn.replace('\n', ' ')
                matn = clean_text(matn)
                result = trim_to_last_sentence(matn)
                if len(result.split()) >= minimum_words:
                    if word_plan:
                        result = await self._top_up_section(topic, section_title, language, target, result)
                    return result
                if len(result.split()) > len(best.split()):
                    best = result
                logger.warning(
                    "Bo'lim matni qisqa (%d so'z, kamida %d): %s — qayta so'raladi (%d/3)",
                    len(result.split()), minimum_words, section_title[:50], attempt + 1)
            # Uch urinishda ham me'yorga yetmadi, lekin eng uzuni me'yorga yaqin (kamida 60%) — shu qabul qilinadi.
            # Ilgari 245 o'rniga 213 so'z kelsa ham butun referat xato bilan to'xtardi.
            if len(best.split()) >= max(40, int(minimum_words * 0.6)):
                logger.warning("Bo'lim me'yordan qisqaroq qabul qilindi (%d so'z, me'yor %d): %s",
                               len(best.split()), minimum_words, section_title[:50])
                if word_plan:
                    best = await self._top_up_section(topic, section_title, language, target, best)
                return best
            raise ValueError(f"«{section_title[:60]}» bo'limi matni yozilmadi (model bo'sh yoki juda qisqa javob qaytardi)")

        except Exception as e:
            logger.error(f"Error generating section content: {e}")
            raise

    async def _top_up_section(self, topic: str, section_title: str, language: str,
                              word_target: str, text: str, max_requests: int = 2) -> str:
        """Kirish/xulosa so'ralganidan ancha qisqa chiqsa — davomini so'rab qo'shadi.

        Tanlangan varaq soni so'zlar soniga bog'liq: model har bo'limda bir oz kam
        yozsa, hujjat bir necha varaq qisqa chiqadi.
        """
        low, upper = _target_bounds(word_target)
        goal = (low + upper) // 2
        for _ in range(max_requests):
            shortfall = goal - _word_count(text)
            if shortfall < _shortfall_floor(goal):
                break
            ask = min(shortfall + 40, _WORDS_PER_REQUEST)
            logger.info("Bo'lim hajmi to'lmadi (%s), davomi so'ralmoqda: %d so'z", section_title[:40], ask)
            more = await self._write_subsection_part(
                topic, topic, section_title, language, f"{int(ask * 0.9)}-{ask}",
                part=(2, 2), written=text)
            more = clean_text(str(more or "").replace("\n", " ")).strip()
            if not more:
                break
            text = f"{text} {more}"
        return text

    @staticmethod
    def _expand_city_abbrevs(text: str) -> str:
        """Replace common single-letter city abbreviations with full names.

        AI models often output "T:", "M:", "B:" etc. even when instructed not to.
        This is a hard post-processing safety net applied to every reference string.
        """
        import re
        replacements = {
            # Uzbek/CIS cities — must match ". T:" / ". T." / " T:" patterns
            r'\.\s+T\s*:': '. Toshkent:',
            r'\.\s+M\s*:': '. Moskva:',
            r'\.\s+B\s*:': '. Bishkek:',
            r'\.\s+A\s*:': '. Almaty:',
            r'\.\s+K\s*:': '. Kiev:',
            r'\.\s+SPb\s*:': '. Sankt-Peterburg:',
            r'\.\s+Sp\s*:': '. Sankt-Peterburg:',
            r'\.\s+L\s*:': '. London:',
            r'\.\s+N\s*:': '. New York:',
            # Same but with period after abbreviation: "T.", "M." inside city slot
            r'\.\s+T\.\s*:': '. Toshkent:',
            r'\.\s+M\.\s*:': '. Moskva:',
            r'\.\s+B\.\s*:': '. Bishkek:',
        }
        for pattern, replacement in replacements.items():
            text = re.sub(pattern, replacement, text)
        return text

    def _opening_note(self, topic: str, language: str) -> str:
        """Kirish promptiga qo'shiladigan eslatma.

        O'zbekiston mavzularida birinchi abzats alohida so'raladi
        (`presidential_opening`) va hujjat boshiga qo'yiladi — kirishning
        qolgan qismi o'sha gaplarni takrorlamasligi kerak.
        """
        if not uzbekistan.is_uzbek_topic(topic):
            return ""
        if language == "ru":
            return ("\nПервый абзац о словах Президента пишется отдельно и "
                    "добавляется автоматически — не повторяйте его здесь.")
        if language == "en":
            return ("\nThe opening paragraph about the President's words is "
                    "written separately and added automatically — do not "
                    "repeat it here.")
        return ("\nPrezident so'zlari haqidagi birinchi abzats alohida "
                "yoziladi va avtomatik qo'shiladi — uni bu yerda "
                "takrorlamang.")

    async def add_uzbek_opening(self, content: Dict, topic: str, language: str) -> Dict:
        """O'zbekiston mavzusi bo'lsa, kirish abzatsini va tartibni qo'shadi.

        Kirishning birinchi abzatsi Prezident so'zlaridan boshlanadi,
        adabiyotlar ro'yxatida esa o'sha manba birinchi, Konstitutsiya
        ikkinchi bo'lib turadi, qolganlari yangi yildan eskisiga qarab
        saralanadi. Mavzu O'zbekistonga tegishli bo'lmasa, hech narsa
        o'zgarmaydi.
        """
        if not uzbekistan.is_uzbek_topic(topic):
            return content

        opening = await self.presidential_opening(topic, language)
        if opening:
            content["presidential_opening"] = opening
        content["references"] = uzbekistan.order_references(
            content.get("references") or [], language, opening.get("source", "")
        )
        return content

    async def review_manual_plan(self, plan: list, topic: str, language: str) -> list:
        """Mijoz qo'lda yozgan rejani tahrirlaydi — tuzilishiga tegmasdan.

        Mijoz rejani shoshib yozadi: kichik harf bilan boshlaydi, imlo
        xatosi qoladi, sarlavha yarim qoladi. AI shularni tuzatadi va
        akademik ko'rinishga keltiradi.

        Bob va mavzular SONI o'zgarmaydi: mijoz to'rt bobga uchtadan
        yozgan bo'lsa, javob ham aynan shunday bo'ladi. Javob boshqacha
        kelsa, mijozning o'z rejasi qaytariladi — tuzatishdan ko'ra
        mijoz yozganini saqlash muhimroq.
        """
        shape = [len(chapter.get("subsections") or []) for chapter in plan]
        if not plan or not any(shape):
            return plan

        outline = "\n".join(
            f"{index}. BOB: {chapter['title']}\n" + "\n".join(
                f"   {index}.{number}. {sub}"
                for number, sub in enumerate(chapter.get("subsections") or [], 1)
            )
            for index, chapter in enumerate(plan, 1)
        )

        target = {"ru": "русском", "en": "English"}.get(language, "o'zbek")
        prompt = (
            f'Mavzu: "{topic}"\n\n'
            f"Mijoz qo'lda yozgan reja:\n{outline}\n\n"
            "Shu rejani tahrirlang:\n"
            "- imlo va tinish belgilaridagi xatolarni tuzating;\n"
            "- sarlavhalarni akademik uslubga keltiring, bosh harf bilan "
            "boshlang;\n"
            "- yarim qolgan yoki tushunarsiz sarlavhani mazmunidan kelib "
            "chiqib to'ldiring;\n"
            f"- hammasi {target} tilida bo'lsin.\n\n"
            "QAT'IY SHART: boblar soni va har bobdagi mavzular soni "
            f"o'zgarmasin. Boblar soni {len(plan)} ta, mavzular soni "
            f"mos ravishda {', '.join(str(n) for n in shape)} ta. "
            "Yangi bob yoki mavzu QO'SHMANG, borini olib TASHLAMANG, "
            "ularning tartibini o'zgartirmang.\n\n"
            'Faqat JSON: {"chapters": [{"title": "...", '
            '"subsections": ["...", "..."]}]}'
        )

        try:
            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic editor. Respond with valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=400 + 120 * sum(shape),
                temperature=0.3,
            )
            raw = response.strip()
            if raw.startswith("```json"):
                raw = raw[7:]
            if raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            data = json.loads(raw.strip())
            edited = data.get("chapters") or []

            if len(edited) != len(plan):
                logger.warning("Reja tahriri boblar sonini o'zgartirdi: %d -> %d",
                               len(plan), len(edited))
                return plan

            result = []
            for original, fixed in zip(plan, edited):
                subs = [str(x).strip() for x in (fixed.get("subsections") or []) if str(x).strip()]
                title = str(fixed.get("title", "")).strip()
                if len(subs) != len(original.get("subsections") or []) or not title:
                    logger.warning("Reja tahriri mavzular sonini o'zgartirdi — mijoznikida qoldi")
                    return plan
                result.append({"title": self._tidy_title(title), "subsections": subs})
            return result

        except Exception as e:
            logger.error(f"Error reviewing manual plan: {e}")
            return plan

    async def review_manual_questions(self, questions: list, topic: str,
                                      language: str) -> list:
        """Oddiy rejadagi savollarni tahrirlaydi — sonini o'zgartirmasdan.

        Murakkab rejadagidek: imlo va uslub tuzatiladi, savollar soni va
        tartibi esa mijoz yozganicha qoladi. Javob boshqacha kelsa,
        mijozning o'z ro'yxati qaytariladi.
        """
        items = [str(q).strip() for q in (questions or []) if str(q).strip()]
        if not items:
            return items

        outline = "\n".join(f"{index}. {item}"
                             for index, item in enumerate(items, 1))
        target = {"ru": "русском", "en": "English"}.get(language, "o'zbek")
        prompt = (
            f'Mavzu: "{topic}"\n\n'
            f"Mijoz qo'lda yozgan reja (savollar):\n{outline}\n\n"
            "Shu savollarni tahrirlang:\n"
            "- imlo va tinish belgilaridagi xatolarni tuzating;\n"
            "- sarlavhalarni akademik uslubga keltiring, bosh harf bilan "
            "boshlang;\n"
            "- yarim qolgan yoki tushunarsiz sarlavhani mazmunidan kelib "
            "chiqib to'ldiring;\n"
            f"- hammasi {target} tilida bo'lsin.\n\n"
            f"QAT'IY SHART: savollar soni {len(items)} ta bo'lib qolsin. "
            "Yangi savol QO'SHMANG, borini olib TASHLAMANG, tartibini "
            "o'zgartirmang. Sarlavha boshiga raqam qo'ymang.\n\n"
            'Faqat JSON: {"questions": ["...", "..."]}'
        )

        try:
            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic editor. Respond with valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=300 + 120 * len(items),
                temperature=0.3,
            )
            raw = response.strip()
            if raw.startswith("```json"):
                raw = raw[7:]
            if raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            edited = json.loads(raw.strip()).get("questions") or []
            edited = [self._tidy_title(str(q).strip())
                      for q in edited if str(q).strip()]
            if len(edited) != len(items):
                logger.warning("Savollar tahriri sonini o'zgartirdi: %d -> %d",
                               len(items), len(edited))
                return items
            return edited
        except Exception as e:
            logger.error(f"Error reviewing manual questions: {e}")
            return items

    async def presidential_opening(self, topic: str, language: str) -> Dict[str, str]:
        """O'zbekiston mavzulari uchun kirishning birinchi abzatsini yozadi.

        Bunday ishlarda kirish Prezidentning shu sohadagi so'zlaridan
        boshlanadi va o'sha so'zlarga snoska qo'yiladi. Matn bilan birga
        manba ham so'raladi: snoska va adabiyotlar ro'yxatining birinchi
        yozuvi o'sha manbadan olinadi.

        Mavzu O'zbekistonga tegishli bo'lmasa — bo'sh lug'at.
        """
        if not uzbekistan.is_uzbek_topic(topic):
            return {}

        target = {"ru": "русском", "en": "English"}.get(language, "o'zbek")
        prompt = (
            f"{uzbekistan.opening_rule(topic, language)}\n\n"
            f"Matn {target} tilida bo'lsin. Faqat abzatsning o'zi — "
            "sarlavhasiz, markdownsiz, qavs ichida izohsiz.\n"
            "\"source\" — o'sha so'zlar olingan manba. "
            f"{course_work.footnote_rule(language)}\n\n"
            'Faqat JSON: {"text": "...", "source": "..."}'
        )

        try:
            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. Respond with valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=900,
                temperature=0.6,
            )
            raw = response.strip()
            if raw.startswith("```json"):
                raw = raw[7:]
            if raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            data = json.loads(raw.strip())
            text = clean_text(str(data.get("text", "")).strip())
            if not text:
                return {}
            source = str(data.get("source", "")).strip()
            return {
                "text": text,
                # Snoska to'liq bo'lishi kerak: ustoz qisqa yozilganini
                # to'g'rilab, palata, sana va sayt manzilini talab qilgan.
                "source": course_work.president_footnote(source, language),
            }
        except Exception as e:
            logger.error(f"Error generating presidential opening: {e}")
            return {}

    @staticmethod
    def _sort_references_alphabetically(refs: List[str]) -> List[str]:
        """Adabiyotlar muallif familiyasi bo'yicha alifbo tartibida (OAK talabi).

        Lotin yozuvidagilar avval, kirill yozuvidagilar keyin. Raqam va nuqtani
        olib tashlab solishtiriladi; o'zbekcha tutuq belgilari farq qilmaydi.
        """
        def key(ref: str):
            plain = re.sub(r"^\s*\d+[.)]\s*", "", ref)
            plain = re.sub(r"[\u02bb\u02bc\u2018\u2019'`]", "", plain).casefold()
            return (bool(re.match(r"[\u0400-\u04FF]", plain)), plain)

        return sorted(dict.fromkeys(refs), key=key)

    async def _generate_references(self, topic: str, language: str) -> List[str]:
        """Generate academic references for course work"""
        try:
            target_lang_name = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            labels = {
                "uz": ("№3", "B. 45-52"),
                "ru": ("№3", "С. 45-52"),
            }.get(language, ("No. 3", "pp. 45-52"))
            prompt = f"""Create a list of 6-8 academic references for a student paper on the topic: "{topic}".
THE ENTIRE LIST MUST BE IN {target_lang_name.upper()} LANGUAGE.

RELEVANCE AND TRUTH (most important):
- Every source must be DIRECTLY about this topic or its subject area. A paper on world/Western literature needs the real primary
  works and authoritative studies about that literature (e.g. Aristotle's Poetics, Horace, Boileau, Lessing, Belinsky, Auerbach,
  Wellek and similar), NOT general works about another literature.
- Include ONLY sources you are confident really exist (classic works, well-known textbooks and monographs). If you are not sure
  that a source exists, leave it out: a shorter honest list is better than an invented one. Never invent authors, titles or pages.
- Include a law, decree or other legal document ONLY when the topic itself is about law, state policy or a specific country's
  regulation. Otherwise include none.

FORMAT:
- BOOKS (at least 4): Author(s). Title. City: Publisher, Year.
- JOURNAL ARTICLES (0-2, only real ones): Author(s). Article title // Journal name. Year. {labels[0]}. {labels[1]}.
  Write the "{labels[0]}" and the pages label in {target_lang_name} exactly as in this example (do not use English words in a non-English list).
- Years: use the real year of the edition you know; do not force recent years.
- NO duplicate authors or titles; no category headers, numbering or bullet points.
- Write city names IN FULL ("Toshkent", "Moskva", "London") — never abbreviate them ("T.", "M." ...).

Return as a JSON list:
{{"references": ["Reference 1", "Reference 2", ...]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1000,
                temperature=0.7
            )
            
            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            data = json.loads(content_str.strip())
            refs = [self._expand_city_abbrevs(str(r).strip()) for r in data.get('references', []) if str(r).strip()]
            return self._sort_references_alphabetically(refs)
            
        except Exception as e:
            logger.error(f"Error generating references: {e}")
            return []

    async def generate_slide_titles(self, topic: str, slide_count: int, language: str) -> List[str]:
        """Generate individual slide titles for the presentation"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusi uchun {slide_count} ta slayd sarlavhasini yarating.

MUHIM: Sarlavhalarga raqam qo'shmang (masalan "1.", "1.1", "2.3" kabi boshlamang).

JSON formatda:
{{"titles": ["Sarlavha 1", "Sarlavha 2", ...]}}"""
            elif language == "ru":
                prompt = f"""Создайте {slide_count} заголовков слайдов для темы "{topic}".

ВАЖНО: Не добавляйте номера к заголовкам (не начинайте с "1.", "1.1", "2.3" и т.д.).

В формате JSON:
{{"titles": ["Заголовок 1", "Заголовок 2", ...]}}"""
            else:
                prompt = f"""Create {slide_count} slide titles for the topic "{topic}".

IMPORTANT: Do not include numbers in the titles (do not start with "1.", "1.1", "2.3", etc.).

In JSON format:
{{"titles": ["Title 1", "Title 2", ...]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1000,
                temperature=0.7
            )

            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            data = json.loads(content_str.strip())
            titles = data.get('titles', [])
            return [self._strip_leading_numbering(t) for t in titles]

        except Exception as e:
            logger.error(f"Error generating slide titles: {e}")
            return []

    async def generate_image_prompt(self, topic: str, slide_title: str, language: str) -> str:
        """Generate detailed English prompt for image generation"""
        try:
            prompt = f"""Create a detailed, professional image generation prompt in English for:
Topic: {topic}
Slide: {slide_title}

The prompt should describe:
- Visual style (modern, professional, high-quality)
- Key visual elements related to the topic
- Color scheme
- Composition
- NO text, words, letters, numbers, labels, or watermarks in the image

Output only the image prompt, nothing else. Make it detailed and specific for best results."""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.8
            )

            return response.strip()

        except Exception as e:
            logger.error(f"Error generating image prompt: {e}")
            return f"Professional presentation image about {topic} - {slide_title}, modern corporate style, high quality, 4K"

    async def generate_presentation_in_batches(self, topic: str, slide_count: int, language: str) -> Dict:
        """Generate presentation content in batches - wrapper for generate_presentation_content"""
        return await self.generate_presentation_content(topic, slide_count, language)

    async def generate_presentation_with_manual_titles(self, topic: str, manual_titles: List[str], language: str) -> Dict:
        """Generate presentation content with manually provided titles"""
        try:
            slides = []
            
            slides.append({
                'title': topic,
                'content': '',
                'layout': 'cover'
            })
            
            slides.append({
                'title': 'Reja' if language == 'uz' else ('План' if language == 'ru' else 'Agenda'),
                'content': '',
                'layout': 'plan',
                'plan_items': manual_titles[:4]
            })
            
            slides.append({
                'title': 'Kirish' if language == 'uz' else ('Введение' if language == 'ru' else 'Introduction'),
                'content': await self._generate_intro_content(topic, language),
                'layout': 'intro'
            })
            
            for i, title in enumerate(manual_titles):
                # ~75 so'zli matn; shablonni hujjat yig'ilayotganda
                # `slide_layouts.assign` mazmun va mavzuga qarab tanlaydi.
                content = await self._generate_slide_content(topic, title, language, 'right_image')
                slides.append({
                    'title': title,
                    'content': content,
                    'layout': ''
                })
            
            slides.append({
                'title': 'Xulosa' if language == 'uz' else ('Заключение' if language == 'ru' else 'Conclusion'),
                'content': await self._generate_conclusion_content(topic, language),
                'layout': 'conclusion'
            })
            
            slides.append({
                'title': '',
                'content': '',
                'layout': 'thanks'
            })

            content = await self._fill_empty_main_slides({'slides': slides}, topic, language)
            return await self._fill_empty_fixed_slides(content, topic, language)
            
        except Exception as e:
            logger.error(f"Error generating presentation with manual titles: {e}")
            raise

    async def generate_references(self, topic: str, language: str) -> List[str]:
        """Public method to generate references"""
        return await self._generate_references(topic, language)

    async def generate_plan_items(self, topic: str, language: str) -> List[str]:
        """Generate 4 plan items for presentation"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusi uchun 4 ta reja punktini yarating.

MUHIM: Har bir punkt 3-5 so'zdan iborat, mavzuni qisqacha tariflovchi ibora bo'lsin. Jumlasiz, nuqtasiz.
To'g'ri misol: ["Mavzuga kirish va dolzarbligi", "Asosiy tushunchalar tahlili", "Amaliy qo'llanish usullari", "Xulosalar va tavsiyalar"]
Noto'g'ri misol: ["Kirish", "Tushunchalar", "Qo'llanish", "Xulosa"]

JSON formatda:
{{"items": ["Ibora 1", "Ibora 2", "Ibora 3", "Ibora 4"]}}"""
            elif language == "ru":
                prompt = f"""Создайте 4 пункта плана для темы "{topic}".

ВАЖНО: Каждый пункт — фраза из 3-5 слов, кратко описывающая раздел. Без полных предложений, без точек.
Правильно: ["Введение и актуальность темы", "Анализ основных понятий", "Методы практического применения", "Выводы и рекомендации"]
Неправильно: ["Введение", "Понятия", "Применение", "Выводы"]

В формате JSON:
{{"items": ["Фраза 1", "Фраза 2", "Фраза 3", "Фраза 4"]}}"""
            else:
                prompt = f"""Create 4 agenda items for "{topic}".

IMPORTANT: Each item must be a descriptive phrase of 3-5 words. No full sentences, no punctuation.
Correct: ["Introduction and topic relevance", "Analysis of key concepts", "Practical application methods", "Conclusions and recommendations"]
Incorrect: ["Introduction", "Concepts", "Application", "Conclusion"]

In JSON format:
{{"items": ["Phrase 1", "Phrase 2", "Phrase 3", "Phrase 4"]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.7
            )

            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            data = json.loads(content_str.strip())
            return data.get('items', [])

        except Exception as e:
            logger.error(f"Error generating plan items: {e}")
            return []

    async def _generate_intro_content(self, topic: str, language: str) -> str:
        """Generate introduction content (~50 words)"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusiga kirish yozing. 50 so'z atrofida."""
            elif language == "ru":
                prompt = f"""Напишите введение к теме "{topic}". Около 50 слов."""
            else:
                prompt = f"""Write an introduction to "{topic}". Around 50 words."""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.7
            )
            return response.strip()
        except Exception as e:
            logger.error(f"Error generating intro: {e}")
            return ""

    async def _generate_conclusion_content(self, topic: str, language: str) -> str:
        """Generate conclusion content (~50 words)"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusiga xulosa yozing. 50 so'z atrofida."""
            elif language == "ru":
                prompt = f"""Напишите заключение к теме "{topic}". Около 50 слов."""
            else:
                prompt = f"""Write a conclusion for "{topic}". Around 50 words."""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.7
            )
            return response.strip()
        except Exception as e:
            logger.error(f"Error generating conclusion: {e}")
            return ""

    async def _generate_slide_content(self, topic: str, title: str, language: str, layout: str) -> str:
        """Generate content for a specific slide based on layout"""
        try:
            word_counts = {
                'two_column': 60,
                'right_image': 75,
                'left_image': 75,
                'three_column': 18,
                'horizontal_image': 50,
                'text_with_numbers': 45
            }
            word_count = word_counts.get(layout, 50)
            
            if language == "uz":
                prompt = f""""{topic}" mavzusi, "{title}" slayd uchun mazmun yozing. {word_count} so'z atrofida."""
            elif language == "ru":
                prompt = f"""Напишите содержание для слайда "{title}" по теме "{topic}". Около {word_count} слов."""
            else:
                prompt = f"""Write content for slide "{title}" on topic "{topic}". Around {word_count} words."""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=300,
                temperature=0.7
            )
            return response.strip()
        except Exception as e:
            logger.error(f"Error generating slide content: {e}")
            return ""

    async def _simple_course_work(self, content: Dict, topic: str, language: str,
                                  min_pages: int, max_pages: int,
                                  manual_plan: list = None) -> Dict:
        """Oddiy reja: boblar emas, raqamlangan savollar.

        Ustoz tekshirgan ishdagi ko'rinish: Kirish, 4 ta savol, Xulosa va
        takliflar, Foydalanilgan adabiyotlar. Mustaqil ishga o'xshaydi,
        lekin kurs ishi titul varag'i va kirish bandlari bilan.
        """
        if manual_plan:
            titles = []
            for chapter in manual_plan:
                title = str(chapter.get("title", "")).strip()
                if title:
                    titles.append(title)
                titles.extend(str(sub).strip()
                              for sub in (chapter.get("subsections") or [])
                              if str(sub).strip())
            titles = titles[:_SIMPLE_MAX_QUESTIONS]
        else:
            titles = await self._generate_question_titles(
                topic, _SIMPLE_QUESTIONS, language)

        titles = titles or [topic]
        # Hajm savollar soniga bo'linadi: ikkita savol bo'lsa har biri
        # uzun, o'nta bo'lsa qisqa yoziladi. Uzun bo'lim bir necha
        # so'rovda yozilib, hajm to'lguncha davom etadi.
        word_target = _subsection_word_target(len(titles), min_pages, max_pages)
        logger.info("Kurs ishi (oddiy reja): %d savol, har biriga %s so'z",
                    len(titles), word_target)

        content["introduction"] = await self._generate_course_intro(topic, language)
        content["intro_points"] = await self._generate_intro_points(
            topic, language, course_work.SIMPLE)

        previous = ""
        for index, title in enumerate(titles):
            body = await self._generate_subsection_content(
                topic, topic, title, language, word_target,
                flow={
                    "plan": titles,
                    "before": titles[index - 1] if index else "",
                    "after": titles[index + 1] if index + 1 < len(titles) else "",
                    "tail": previous,
                },
            )
            content["sections"].append({"title": title, "content": body})
            previous = body

        # Diagramma va jadvallarni AI o'zi taqsimlaydi — qaysi savolda
        # raqam ko'rsatish, qaysinisida qiyoslash jadvali mantiqiy ekanini
        # mavzuning o'ziga qarab tanlaydi. Savollar soniga qarab nechta
        # element berilishi ham o'zgaradi: ikkita savolli ishga beshta
        # diagramma sig'maydi.
        outline = [(str(index), section["title"])
                   for index, section in enumerate(content["sections"], 1)]
        content["visuals"] = await self.plan_document_visuals(
            topic, outline, language,
            **_visual_quota(len(outline)))

        content["conclusion"] = await self._generate_course_conclusion(topic, language)
        content["references"] = await self._generate_references(topic, language)
        await self.add_uzbek_opening(content, topic, language)
        return content

    async def plan_independent_work(self, topic: str, count: int,
                                    language: str) -> List[str]:
        """Mustaqil ish uchun AI tuzadigan reja — mijoz ko'rib tasdiqlaydi."""
        return await self._generate_question_titles(
            topic, count, language, work="Mustaqil ish")

    async def generate_independent_work_from_plan(self, topic: str,
                                                  questions: list,
                                                  language: str,
                                                  min_pages: int,
                                                  max_pages: int) -> Dict:
        """Mijoz tasdiqlagan savollar bo'yicha mustaqil ish.

        Kirish va xulosa savollarga qo'shilmaydi — alohida yoziladi.
        Ilgari mijozning birinchi sarlavhasi "Kirish", oxirgisi "Xulosa"
        bo'lib ketardi, ya'ni ikki savoli yo'qolardi. Hajm esa sarlavhalar
        soniga qarab tanlanardi: 25-30 varoqqa uchta savol yozgan mijoz
        o'n varoqlik ish olardi. Endi hajm buyurtma qilingan varaqdan
        hisoblanib savollarga bo'linadi — savol nechta bo'lmasin, hujjat
        tanlangan hajmda chiqadi.
        """
        titles = [self._tidy_title(str(q)) for q in (questions or [])]
        titles = [t for t in titles if t] or [topic]
        # Hajm — titul va rejadan keyingi varaqlar (kirish, xulosa va adabiyotlar
        # shu hajmga kiradi).
        word_plan = document_word_plan(min_pages, max_pages, len(titles))
        word_target = word_plan["body"]
        logger.info("Mustaqil ish (mijoz rejasi): %d savol, har biriga %s so'z",
                    len(titles), word_target)

        labels = {"ru": ("Введение", "Заключение"),
                  "en": ("Introduction", "Conclusion")}.get(
                      language, ("Kirish", "Xulosa"))
        sections = [{
            "title": labels[0],
            "content": await self._generate_section_content(
                topic, labels[0], 1, len(titles) + 2, "independent_work", language,
                word_plan=word_plan),
        }]
        previous = ""
        for index, title in enumerate(titles):
            body = await self._generate_subsection_content(
                topic, topic, title, language, word_target,
                flow={
                    "plan": titles,
                    "before": titles[index - 1] if index else "",
                    "after": titles[index + 1] if index + 1 < len(titles) else "",
                    "tail": previous,
                },
            )
            sections.append({"title": title, "content": body})
            previous = body
        sections.append({
            "title": labels[1],
            "content": await self._generate_section_content(
                topic, labels[1], len(titles) + 2, len(titles) + 2, "independent_work", language,
                word_plan=word_plan),
        })

        result = {
            "title": topic,
            "sections": sections,
            "references": await self._generate_references(topic, language),
        }
        await self.add_uzbek_opening(result, topic, language)
        return result

    async def _generate_question_titles(self, topic: str, count: int,
                                        language: str,
                                        work: str = "Kurs ishi") -> List[str]:
        """Oddiy reja uchun savol sarlavhalari."""
        target = {"ru": "русском", "en": "English"}.get(language, "o'zbek")
        prompt = (
            f'Mavzu: "{topic}"\n\n'
            f"{work} rejasi uchun {count} ta savol sarlavhasini yozing. "
            "Ular bob emas, mustaqil savollar: har biri mavzuning bir "
            "tomonini ochadi va bir-birini takrorlamaydi.\n"
            f"{self._plan_rule(language, topic)}\n"
            f"{self._chapter_arc(topic, language)}\n"
            "Sarlavha boshiga raqam qo'shmang.\n"
            f"Matn {target} tilida.\n"
            'Faqat JSON: {"questions": ["...", "..."]}'
        )
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=120 + 90 * count, temperature=0.7)
            raw = response.strip()
            for fence in ("```json", "```"):
                if raw.startswith(fence):
                    raw = raw[len(fence):]
            if raw.endswith("```"):
                raw = raw[:-3]
            titles = [self._tidy_title(t)
                      for t in (json.loads(raw.strip()).get("questions") or [])]
            titles = [t for t in titles if t]
            return titles[:count] or [topic]
        except Exception as e:
            logger.error(f"Error generating question titles: {e}")
            return [topic]

    async def generate_course_work_content(self, topic: str, chapters: int, language: str,
                                           min_pages: int = 20, max_pages: int = 25,
                                           manual_plan: list = None,
                                           plan_style: str = "") -> Dict:
        """Generate course work content with chapter structure and footnotes

        Structure:
        - Kirish (Introduction) - 2 pages
        - Boblar (Chapters) with their subsections
        - Xulosa (Conclusion)
        - Adabiyotlar (References)

        `manual_plan` — mijoz qo'lda yozgan reja:
        [{"title": ..., "subsections": [...]}]. Unda qaysi bobga nechta
        kichik bo'lim yozilgani mijozning ixtiyorida: biriga ikkita,
        boshqasiga uchta bo'lishi mumkin.
        """
        try:
            style = course_work.normalize(plan_style)
            content = {
                "title": topic,
                "chapters": [],
                "sections": [],
                "plan_style": style,
                "introduction": "",
                "intro_points": {},
                "conclusion": "",
                "references": []
            }

            if style == course_work.SIMPLE:
                return await self._simple_course_work(
                    content, topic, language, min_pages, max_pages, manual_plan)

            # Reja avval to'liq aniqlanadi: matn hajmi kichik bo'limlar
            # sonidan hisoblanadi. Ilgari u "bob × 3" deb olinardi, ya'ni
            # mijoz qo'lda ikkita mavzu yozsa ish buyurtma qilingan
            # varaqqa yetmay qolardi.
            if manual_plan:
                plan = [
                    {
                        "title": str(chapter.get("title", "")).strip(),
                        "subsections": [
                            str(sub).strip()
                            for sub in (chapter.get("subsections") or [])
                            if str(sub).strip()
                        ],
                    }
                    for chapter in manual_plan
                    if str(chapter.get("title", "")).strip()
                ]
                plan = [chapter for chapter in plan if chapter["subsections"]]
            else:
                per_chapter = _subsections_per_chapter(min_pages, max_pages)
                chapter_titles = await self._generate_chapter_titles(topic, chapters, language)
                plan = []
                for chapter_title in chapter_titles:
                    subsection_titles = await self._generate_subsection_titles(
                        topic, chapter_title, language, per_chapter
                    )
                    plan.append({"title": chapter_title, "subsections": subsection_titles})

            total_subsections = sum(len(chapter["subsections"]) for chapter in plan)
            sub_word_target = _subsection_word_target(
                total_subsections, min_pages, max_pages
            )
            logger.info(
                "Kurs ishi rejasi: %d bob, %d kichik bo'lim, har biriga %s so'z",
                len(plan), total_subsections, sub_word_target,
            )

            # Generate introduction (2 pages worth ~600 words)
            content["introduction"] = await self._generate_course_intro(topic, language)
            
            # Generate specific intro points (Subject, Object, Goal, etc.)
            content["intro_points"] = await self._generate_intro_points(
                topic, language, style)

            # Bo'limlar bir-biriga ulanib ketsin: har bo'limga oldingisining
            # oxiri ko'rsatiladi, shunda fikr davom etadi va takrorlanmaydi.
            previous_text = ""
            for i, planned in enumerate(plan, 1):
                chapter_title = planned["title"]
                chapter = {
                    "number": i,
                    "title": chapter_title,
                    "subsections": []
                }

                for j, sub_title in enumerate(planned["subsections"], 1):
                    sub_content = await self._generate_subsection_content(
                        topic, chapter_title, sub_title, language, sub_word_target,
                        flow=_plan_flow(plan, i - 1, j - 1, previous_text),
                    )
                    previous_text = sub_content
                    
                    chapter["subsections"].append({
                        "number": f"{i}.{j}",
                        "title": sub_title,
                        "content": sub_content
                    })
                
                content["chapters"].append(chapter)
            
            # Diagramma, jadval va formulalarni AI o'zi taqsimlaydi: qaysi
            # bo'limda raqam ko'rsatish, qaysinisida qiyoslash jadvali
            # mantiqiy ekanini u matnni yozgandan keyin yaxshiroq biladi.
            # Bitta so'rov — butun hujjat uchun. (Ilgari har bobga alohida
            # jadval so'ralar, lekin hujjatga tushmay qolardi.)
            outline = [
                (sub["number"], sub["title"])
                for chapter in content["chapters"]
                for sub in chapter["subsections"]
            ]
            content["visuals"] = await self.plan_document_visuals(
                topic, outline, language, **_visual_quota(len(outline)))

            # Generate conclusion
            content["conclusion"] = await self._generate_course_conclusion(topic, language)
            
            # Generate references
            content["references"] = await self._generate_references(topic, language)

            await self.add_uzbek_opening(content, topic, language)

            return content
            
        except Exception as e:
            logger.error(f"Error generating course work content: {e}")
            raise

    @staticmethod
    def _chapter_arc(topic: str, language: str) -> str:
        """O'zbekiston mavzularida boblar ketma-ketligi qat'iy."""
        if not uzbekistan.is_uzbek_topic(topic):
            return ""
        return "\n" + uzbekistan.chapter_arc(topic, language)

    async def _generate_chapter_titles(self, topic: str, chapters: int, language: str) -> List[str]:
        """Generate chapter titles for course work"""
        try:
            # First, ensure we have the topic in the target language
            translated_topic = topic
            if language != "uz":
                translation_prompt = f"Translate this topic into {'Russian' if language == 'ru' else 'English'}: {topic}. Provide only the translated text."
                translated_topic = await self._make_request(
                    messages=[{"role": "user", "content": translation_prompt}],
                    max_tokens=100
                )
                translated_topic = translated_topic.strip()

            century_ru = self._century_rule("uz")
            century_ru_lang = self._century_rule("ru")
            century_en = self._century_rule("en")

            if language == "ru":
                prompt = f"""Для темы "{translated_topic}" создайте {chapters} названий глав для курсовой работы.
ВСЕ ДОЛЖНО БЫТЬ НА РУССКОМ ЯЗЫКЕ.

{self._plan_rule("ru", topic)}
{self._chapter_arc(topic, "ru")}

{century_ru_lang}
Не добавляйте номер главы (1., 2.) в начало названия.
{self._title_rule("ru")}

Ответьте в формате JSON:
{{"chapters": ["Название главы 1", "Название главы 2", ...]}}"""
            elif language == "en":
                prompt = f"""For topic "{translated_topic}", create {chapters} chapter titles for course work.
EVERYTHING MUST BE IN ENGLISH.

{self._plan_rule("en", topic)}
{self._chapter_arc(topic, "en")}

{century_en}
Do not add a chapter number (1., 2.) at the beginning of the title.
{self._title_rule("en")}

Respond in JSON format:
{{"chapters": ["Chapter 1 title", "Chapter 2 title", ...]}}"""
            else: # uz
                prompt = f""""{topic}" mavzusi uchun {chapters} ta bob sarlavhasini yarating.
HAMMASI O'ZBEK TILIDA BO'LSIN.

{self._plan_rule("uz", topic)}
{self._chapter_arc(topic, "uz")}

{century_ru}
Sarlavha boshiga raqam (1., 2.) qo'shmang.
{self._title_rule("uz")}

JSON formatda javob bering:
{{"chapters": ["Birinchi bob sarlavhasi", "Ikkinchi bob sarlavhasi", ...]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.7
            )
            
            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            data = json.loads(content_str.strip())
            titles = data.get('chapters') or [f"Bo'lim {i}" for i in range(1, chapters + 1)]
            return [self._tidy_title(t) for t in titles]
            
        except Exception as e:
            logger.error(f"Error generating chapter titles: {e}")
            return [f"Bo'lim {i}" for i in range(1, chapters + 1)]

    @staticmethod
    def _title_slots(count: int, word: str) -> str:
        """Promptdagi JSON namunasi uchun shuncha o'rin."""
        return ", ".join(f'"{word} {i}"' for i in range(1, count + 1))

    @staticmethod
    def _pad_subsections(titles: list, count: int, chapter_title: str,
                         language: str) -> list:
        """Kichik bo'limlar sonini kerakligiga keltiradi.

        AI so'ralgandan kam sarlavha qaytarsa, hujjat bo'sh bob bilan
        chiqib ketmasin: yetmagani bob nomidan yasaladi.
        """
        titles = [t for t in titles if str(t).strip()][:count]
        fillers = {
            "ru": ("Теоретические основы", "Современное состояние", "Анализ и оценка",
                   "Проблемы и решения", "Перспективы развития", "Выводы по главе"),
            "en": ("Theoretical foundations", "Current state", "Analysis and assessment",
                   "Problems and solutions", "Development prospects", "Chapter findings"),
            "uz": ("Nazariy asoslari", "Hozirgi holati", "Tahlili va baholanishi",
                   "Muammolari va yechimlari", "Rivojlanish istiqbollari",
                   "Bob bo'yicha xulosalar"),
        }
        words = fillers.get(language, fillers["uz"])
        index = 0
        while len(titles) < count:
            titles.append(f"{chapter_title} {words[index % len(words)].lower()}")
            index += 1
        return titles

    async def _generate_subsection_titles(self, topic: str, chapter_title: str,
                                          language: str, count: int = 3) -> List[str]:
        """Generate subsection titles for a chapter.

        Nechta bo'lishi hujjat hajmiga bog'liq: bob soni o'zgarmaydi,
        shuning uchun katta ishda bobga ko'proq kichik bo'lim tushadi.
        """
        count = max(2, min(int(count or 3), 6))
        try:
            # Use chapter_title directly as it should already be in the target language
            century_uz = self._century_rule("uz")
            century_ru_lang = self._century_rule("ru")
            century_en = self._century_rule("en")

            if language == "ru":
                prompt = f"""Создайте {count} названия подразделов для главы "{chapter_title}" по теме "{topic}". ВСЕ НА РУССКОМ ЯЗЫКЕ.

{self._subplan_rule("ru")}
{self._chapter_arc(topic, "ru")}

{century_ru_lang} Не добавляйте номер (1.1, 1.2) в начало названия.
{self._title_rule("ru")}

В формате JSON:
{{"subsections": [{self._title_slots(count, "Подраздел")}]}}"""
            elif language == "en":
                prompt = f"""Create {count} subsection titles for chapter "{chapter_title}" of the topic "{topic}". EVERYTHING IN ENGLISH.

{self._subplan_rule("en")}
{self._chapter_arc(topic, "en")}

{century_en} Do not add numbering (1.1, 1.2) at the start.
{self._title_rule("en")}

In JSON format:
{{"subsections": [{self._title_slots(count, "Subsection")}]}}"""
            else: # uz
                prompt = f""""{topic}" mavzusidagi "{chapter_title}" bobi uchun {count} ta kichik bo'lim sarlavhasini yarating. HAMMASI O'ZBEK TILIDA BO'LSIN.

{self._subplan_rule("uz")}
{self._chapter_arc(topic, "uz")}

{century_uz} Sarlavha boshiga raqam (1.1, 1.2) qo'shmang.
{self._title_rule("uz")}

JSON formatda:
{{"subsections": [{self._title_slots(count, "sarlavha")}]}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=150 + 80 * count,
                temperature=0.7
            )
            
            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            
            data = json.loads(content_str.strip())
            titles = [self._tidy_title(t) for t in (data.get('subsections') or [])]
            return self._pad_subsections(titles, count, chapter_title, language)
            
        except Exception as e:
            logger.error(f"Error generating subsection titles: {e}")
            return self._pad_subsections([], count, chapter_title, language)

    async def _generate_subsection_content(self, topic: str, chapter_title: str,
                                           subsection_title: str, language: str,
                                           word_target: str = "380-440",
                                           flow: dict = None) -> str:
        """Kichik bo'lim matni — hajm to'lguncha, kerak bo'lsa bo'laklab.

        Bitta so'rovda model ming ikki yuz so'zdan ortig'ini ishonchli
        yozmaydi: javob token chegarasiga urilib, oxirgi tugagan gapgacha
        qirqiladi va bo'lim buyurtma qilingan hajmdan qisqa chiqadi.
        Shuning uchun katta hajm bo'laklarga bo'linib so'raladi.

        Bo'laklar yozilgandan keyin ham hajm to'lmasa — model qisqa
        javob bergan bo'lsa — davomi so'raladi. Aynan shu narsa rejada
        ikkitami, o'ntami savol borligidan qat'i nazar buyurtma qilingan
        varaq sonini ta'minlaydi: ikkita savol bo'lsa har biri uzunroq
        yoziladi, o'nta bo'lsa qisqaroq.

        `flow` — bo'limlar orasidagi mantiqiy bog'liqlik uchun: butun
        reja, qo'shni sarlavhalar va oldingi bo'limning oxiri.
        """
        low, upper = _target_bounds(word_target)

        parts = max(1, min((upper + _WORDS_PER_REQUEST - 1) // _WORDS_PER_REQUEST,
                           _MAX_SUBSECTION_PARTS))
        written = []

        if parts == 1:
            text = await self._write_subsection_part(
                topic, chapter_title, subsection_title, language, word_target,
                flow=flow,
            )
            if text:
                written.append(text)
        else:
            per_part = upper // parts
            chunk_target = f"{int(per_part * 0.9)}-{per_part}"
            for number in range(1, parts + 1):
                text = await self._write_subsection_part(
                    topic, chapter_title, subsection_title, language, chunk_target,
                    part=(number, parts), written=" ".join(written), flow=flow,
                )
                if text:
                    written.append(text)

        # Hajm to'lmadimi — davomini so'raymiz. Chegaradan sal pastini
        # qabul qilamiz: har safar aniq songa yetkazishga urinish
        # so'rovlarni ko'paytiradi, matnga esa deyarli hech narsa
        # qo'shmaydi.
        attempts = parts
        limit = min(parts + 2, _MAX_SUBSECTION_REQUESTS)
        # Maqsad — oraliqning o'rtasi (hajm rejasi shunga hisoblangan). Ilgari quyi
        # chegaradan 80 so'z kam bo'lsa ham qabul qilinardi: o'n beshta bo'limda bu
        # 4-5 varaq yetishmovchilik edi.
        goal = (low + upper) // 2
        while attempts < limit:
            shortfall = goal - _word_count(" ".join(written))
            if shortfall < _shortfall_floor(goal):
                break
            ask = min(shortfall + 60, _WORDS_PER_REQUEST)
            attempts += 1
            logger.info("Bo'lim hajmi to'lmadi (%s), davomi so'ralmoqda: %d so'z",
                        subsection_title[:40], ask)
            text = await self._write_subsection_part(
                topic, chapter_title, subsection_title, language,
                f"{int(ask * 0.9)}-{ask}", part=(attempts, attempts),
                written=" ".join(written), flow=flow,
            )
            if not text:
                break
            written.append(text)

        # Bo'laklar alohida abzats bo'lib qoladi (hujjatda har biri o'z abzatsi).
        return "\n\n".join(written)

    def _flow_rule(self, flow: dict, language: str) -> str:
        """Bo'limlar bir-biriga ulanishi uchun beriladigan ko'rsatma.

        Ilgari har bo'lim alohida so'ralar, model esa oldingilarini
        ko'rmasdi: natijada bitta fikr ikki joyda takrorlanar, bo'limlar
        orasida esa bog'liqlik sezilmasdi. Endi modelga butun reja,
        qo'shni sarlavhalar va oldingi bo'limning oxirgi gaplari
        beriladi.
        """
        if not flow:
            return ""

        plan = [str(item).strip() for item in (flow.get("plan") or []) if str(item).strip()]
        before = str(flow.get("before") or "").strip()
        after = str(flow.get("after") or "").strip()
        tail = str(flow.get("tail") or "").strip()[-500:]

        lines = []
        if language == "ru":
            if plan:
                lines.append("- Весь план работы: " + "; ".join(plan)
                             + ". Пишите ТОЛЬКО о своём разделе, не "
                               "залезайте в чужие.")
            if before:
                lines.append(f"- Предыдущий раздел: «{before}» — опирайтесь "
                             "на него, но не пересказывайте.")
            if after:
                lines.append(f"- Следующий раздел: «{after}» — подведите "
                             "мысль к нему.")
            if tail:
                lines.append(f"- Предыдущий раздел закончился так: ...{tail}")
        elif language == "en":
            if plan:
                lines.append("- The whole plan: " + "; ".join(plan)
                             + ". Write ONLY about your own section, do not "
                               "cover the others.")
            if before:
                lines.append(f"- Previous section: \"{before}\" — build on "
                             "it, do not retell it.")
            if after:
                lines.append(f"- Next section: \"{after}\" — lead the "
                             "argument towards it.")
            if tail:
                lines.append(f"- The previous section ended like this: ...{tail}")
        else:
            if plan:
                lines.append("- Ishning butun rejasi: " + "; ".join(plan)
                             + ". FAQAT o'z bo'limingiz haqida yozing, "
                               "boshqalarining mavzusiga kirmang.")
            if before:
                lines.append(f"- Oldingi bo'lim: \"{before}\" — unga "
                             "tayaning, lekin qaytarmang.")
            if after:
                lines.append(f"- Keyingi bo'lim: \"{after}\" — fikrni "
                             "shunga olib boring.")
            if tail:
                lines.append(f"- Oldingi bo'lim shunday tugagan: ...{tail}")

        return ("\n" + "\n".join(lines)) if lines else ""

    def _part_rule(self, part: tuple, written: str, language: str) -> str:
        """Bo'lakka bo'lib yozishda modelga beriladigan ko'rsatma."""
        if not part:
            return ""
        number, total = part
        tail = written[-600:].strip()
        if language == "ru":
            rule = (f"\n- Это часть {number} из {total} одного подраздела. "
                    "Пишите сплошным текстом, без заголовков и без слов "
                    "«продолжение», «часть».")
            if tail:
                rule += (f"\n- Уже написано (НЕ повторяйте, продолжайте "
                         f"мысль дальше): ...{tail}")
            elif total > 1:
                rule += "\n- Не подводите итог: подраздел продолжится."
            return rule
        if language == "en":
            rule = (f"\n- This is part {number} of {total} of ONE subsection. "
                    "Write continuous prose, no headings, never write "
                    '"continued" or "part".')
            if tail:
                rule += (f"\n- Already written (do NOT repeat it, carry the "
                         f"thought forward): ...{tail}")
            elif total > 1:
                rule += "\n- Do not conclude yet: the subsection continues."
            return rule
        rule = (f"\n- Bu bitta kichik bo'limning {number}-bo'lagi ({total} "
                "tadan). Yaxlit matn yozing, sarlavha qo'ymang, \"davomi\", "
                "\"qism\" kabi so'zlarni yozmang.")
        if tail:
            rule += (f"\n- Allaqachon yozilgani (TAKRORLAMANG, fikrni davom "
                     f"ettiring): ...{tail}")
        elif total > 1:
            rule += "\n- Hali xulosa qilmang: bo'lim davom etadi."
        return rule

    async def _write_subsection_part(self, topic: str, chapter_title: str,
                                     subsection_title: str, language: str,
                                     word_target: str = "380-440",
                                     part: tuple = None, written: str = "",
                                     flow: dict = None) -> str:
        """Generate content for a subsection"""
        try:
            century_uz_rule = f"- {self._century_rule('uz')}"
            century_ru_rule = f"- {self._century_rule('ru')}"
            century_en_rule = f"- {self._century_rule('en')}"

            common_rules = f"""
QOIDALAR:
- Faqat oddiy matn yozing, hech qanday maxsus belgi ishlatmang
- Hech qanday markdown formatidan foydalanmang
- Har bir gap to'liq va mustaqil bo'lishi kerak
- Professional akademik uslubda yozing
{century_uz_rule}
{timeframe.year_rule("uz")}
{heading_rule("uz")}
- Matn ichiga "Foydalanilgan adabiyotlar:", "[1]", "[2]", "[3]" kabi ro'yxat yoki manba belgilarini KIRITMANG — manbalar avtomatik ravishda qo'shiladi{self._part_rule(part, written, "uz")}{self._flow_rule(flow, "uz")}{math_rule(topic, "uz")}"""

            common_rules_ru = f"""
ПРАВИЛА:
- Пишите только простой текст без специальных символов
- Не используйте markdown форматирование
- Каждое предложение должно быть полным и самостоятельным
- Пишите в профессиональном академическом стиле
{century_ru_rule}
{timeframe.year_rule("ru")}
{heading_rule("ru")}
- НЕ ВКЛЮЧАЙТЕ в текст списки источников вида "Список литературы:", "[1]", "[2]", "[3]" — ссылки добавляются автоматически{self._part_rule(part, written, "ru")}{self._flow_rule(flow, "ru")}{math_rule(topic, "ru")}"""

            common_rules_en = f"""
RULES:
- Write only plain text without special characters
- Do not use markdown formatting
- Each sentence must be complete and independent
- Write in professional academic style
{century_en_rule}
{timeframe.year_rule("en")}
{heading_rule("en")}
- DO NOT include reference lists like "References:", "[1]", "[2]", "[3]" inside the text — citations are added automatically{self._part_rule(part, written, "en")}{self._flow_rule(flow, "en")}{math_rule(topic, "en")}"""

            if language == "uz":
                prompt = f"""Quyidagi kichik bo'lim uchun akademik mazmun yozing: "{subsection_title}" (umumiy mavzu: "{topic}", bob: "{chapter_title}").

{word_target} so'z yozing — bu hajmdan OSHIRMANG va kam ham yozmang. Shu hajm ichida mavzuni chuqur yoriting: aniq misollar, raqam va statistik dalillar, mutaxassislar fikri, qiyosiy tahlil, sabab-oqibat aloqalari, amaliy ahamiyat. Tarixiy ma'lumot faqat mavzuning o'zi shuni talab qilganda keltiriladi — har bo'limni tarixdan boshlamang. Matnni tugallangan gap bilan yakunlang.
Matnni mazmun bilan boshlang, sarlavhalarni takrorlamang.
{common_rules}"""
            elif language == "ru":
                prompt = f"""Напишите академическое содержание для подраздела: "{subsection_title}" (общая тема: "{topic}", глава: "{chapter_title}").

{word_target} слов — НЕ ПРЕВЫШАЙТЕ этот объём и не пишите короче. В этом объёме раскройте тему глубоко: конкретные примеры, цифры и статистические аргументы, мнения специалистов, сравнительный анализ, причинно-следственные связи, практическое значение. Исторические данные приводите ТОЛЬКО если этого требует сама тема — не начинайте каждый раздел с истории. Завершите текст законченным предложением.
Начинайте с содержания, не повторяйте названия.
{common_rules_ru}"""
            else:
                prompt = f"""Write academic content for the subsection: "{subsection_title}" (overall topic: "{topic}", chapter: "{chapter_title}").

{word_target} words — do NOT exceed this length and do not write less. Within it, cover the topic in depth: concrete examples, figures and statistical evidence, expert opinions, comparative analysis, cause and effect, practical significance. Bring in historical material ONLY where the topic itself calls for it — do not open every section with history. End on a complete sentence.
Begin with content directly, do not repeat titles.
{common_rules_en}"""

            dynamic_max_tokens = token_budget(word_target, language)

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. The subsection heading is already printed in the document above your text; you produce only the body text that goes underneath it. Write clear, well-structured content as plain text only."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=dynamic_max_tokens,
                temperature=0.8
            )
            
            # Runs before clean_text: clean_text collapses newlines, and a heading
            # sitting on its own line is the clearest evidence of an echo.
            matn = strip_echoed_heading(response, [subsection_title, chapter_title, topic])
            matn = clean_text(matn, keep_paragraphs=True)
            # Javob token chegarasiga urilgan bo'lsa, chala gap hujjatga tushmasin.
            matn = trim_to_last_sentence(matn)

            import re as _re_local

            # Hard fallback: strip inline reference list patterns the AI may
            # still produce despite the prompt rule. Real footnotes are added
            # by the document_service via Word footnote XML, NOT inline markers.
            # Patterns removed:
            #   "Foydalanilgan adabiyotlar: [1] ... [2] ... [3] ..."
            #   "Список литературы: [1] ... [2] ..."
            #   "References: [1] ... [2] ..."
            #   Standalone "[1]", "[2]", "[3]" markers in body text.
            ref_label_pattern = _re_local.compile(
                r"(?:Foydalanilgan\s+adabiyotlar|Adabiyotlar\s+ro['ʻ`’]?yxati|"
                r"Manbalar|Список\s+(?:использованной\s+)?литературы|"
                r"Список\s+источников|References|Bibliography)\s*[:：]\s*",
                _re_local.IGNORECASE,
            )
            # Drop the label and any following inline citation tail until the
            # paragraph end (newline) or end of string.
            matn = _re_local.sub(
                ref_label_pattern.pattern + r"[^\n]*",
                "",
                matn,
                flags=_re_local.IGNORECASE,
            )
            # Strip leftover standalone bracket markers like [1], [12], [1,2]
            matn = _re_local.sub(r"\s*\[\d+(?:\s*[,;]\s*\d+)*\]\s*", " ", matn)
            # Tidy: collapse extra spaces and stray empty lines created above.
            matn = _re_local.sub(r"[ \t]{2,}", " ", matn)
            matn = _re_local.sub(r"\n{3,}", "\n\n", matn).strip()

            return matn
            
        except Exception as e:
            logger.error(f"Error generating subsection content: {e}")
            return ""

    async def _generate_intro_points(self, topic: str, language: str,
                                     plan_style: str = "") -> Dict[str, str]:
        """Kirishning maqsad, vazifa va predmet bandlarini yozadi.

        Bandlar raqamlanmaydi va "mavzuning o'rganilganlik darajasi"
        umuman so'ralmaydi — ustoz tekshirgan ishda u chizib tashlangan.
        Tarkib bandi ham so'ralmaydi: rejadagi haqiqiy son kod tomonidan
        qo'yiladi, aks holda matnda "uchta bo'lim" deb chiqib, hujjatda
        to'rtta bo'lardi.
        """
        keys = [k for k in course_work.point_keys(plan_style) if k != "structure"]
        target = {"ru": "русском", "en": "English"}.get(language, "o'zbek")

        prompt = (
            f'Mavzu: "{topic}"\n\n'
            "Kurs ishi kirishining bandlarini yozing.\n\n"
            f"{course_work.points_rule(language, plan_style)}\n\n"
            f"{course_work.intro_rule(language, plan_style)}\n\n"
            f"Matn {target} tilida. Har band 30-45 so'z, vazifalar esa "
            "har biri bitta qator.\n"
            "Faqat JSON: {"
            + ", ".join(f'"{key}": ["...", "..."]' if key == "tasks"
                        else f'"{key}": "..."' for key in keys)
            + "}"
        )

        try:
            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. Respond with valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=900,
                temperature=0.6,
            )
            raw = response.strip()
            for fence in ("```json", "```"):
                if raw.startswith(fence):
                    raw = raw[len(fence):]
            if raw.endswith("```"):
                raw = raw[:-3]
            data = json.loads(raw.strip())
            return {key: _point_text(data.get(key, "")) for key in keys}
        except Exception as e:
            logger.error(f"Error generating intro points: {e}")
            return {key: "" for key in keys}

    async def _generate_course_intro(self, topic: str, language: str) -> str:
        """Generate course work introduction (~300 words, concise)"""
        try:
            target_lang_name = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi kurs ishi uchun qisqa va lo'nda ilmiy kirish qismini yozing.
DIQQAT: Umumiy gaplardan voz keching. Kirish qismi aynan "{topic}" mavzusining mohiyatini ochib bersin.

250-300 so'z yozing. Mavzu nega dolzarb ekanini yoriting: hozirgi
holat, amaliy ahamiyati va qanday masalalar ko'tarilayotgani.

{course_work.intro_rule("uz", "")}

Professional akademik uslubda yozing. Faqat oddiy matn, markdown ishlatmang.{self._opening_note(topic, language)}"""
            elif language == "ru":
                prompt = f"""Напишите краткое научное введение для курсовой работы по теме: "{topic}".
ВНИМАНИЕ: Избегайте общих фраз. Введение должно раскрывать суть темы "{topic}".

250-300 слов. Раскройте, почему тема актуальна: нынешнее положение,
практическое значение и какие вопросы поднимаются.

{course_work.intro_rule("ru", "")}

Профессиональный академический стиль. Только обычный текст, без markdown.{self._opening_note(topic, language)}"""
            else:
                prompt = f"""Write a concise scientific introduction for a course work on: "{topic}".
THE ENTIRE TEXT MUST BE IN {target_lang_name.upper()} LANGUAGE.
Avoid general phrases. Focus on the essence of "{topic}".

250-300 words. Explain why the topic matters: the present state, its
practical significance and the questions being raised.

{course_work.intro_rule("en", "")}

Professional academic style. Plain text only, no markdown.{self._opening_note(topic, language)}"""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. Write concise, focused introductions. No filler."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1200,
                temperature=0.7
            )
            return clean_text(response.strip())

        except Exception as e:
            logger.error(f"Error generating course intro: {e}")
            return ""

    async def _generate_diploma_intro(self, topic: str, language: str) -> str:
        """Generate diploma work introduction (~300 words, concise)"""
        try:
            target_lang_name = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi diplom ishi uchun qisqa va lo'nda ilmiy kirish qismini yozing.
DIQQAT: Umumiy gaplardan voz keching. Kirish qismi aynan "{topic}" mavzusining mohiyatini ochib bersin.

250-300 so'z yozing. Quyidagilarni qisqacha yozing:
- Mavzuning dolzarbligi
- Tadqiqotning ilmiy va amaliy ahamiyati
- Mavzuning qisqacha nazariy asosi

Professional akademik uslubda yozing. Faqat oddiy matn, markdown ishlatmang."""
            elif language == "ru":
                prompt = f"""Напишите краткое научное введение для дипломной работы по теме: "{topic}".
ВНИМАНИЕ: Избегайте общих фраз. Введение должно раскрывать суть темы "{topic}".

250-300 слов. Кратко раскройте:
- Актуальность темы
- Научная и практическая значимость
- Краткая теоретическая основа

Профессиональный академический стиль. Только обычный текст, без markdown."""
            else:
                prompt = f"""Write a concise scientific introduction for a diploma work on: "{topic}".
THE ENTIRE TEXT MUST BE IN {target_lang_name.upper()} LANGUAGE.
Avoid general phrases. Focus on the essence of "{topic}".

250-300 words. Briefly cover:
- Relevance of the topic
- Scientific and practical significance
- Brief theoretical basis

Professional academic style. Plain text only, no markdown."""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. Write concise, focused introductions. No filler."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1200,
                temperature=0.7
            )
            return clean_text(response.strip())
        except Exception as e:
            logger.error(f"Error generating diploma intro: {e}")
            return ""

    async def _generate_diploma_intro_points(self, topic: str, language: str) -> Dict[str, str]:
        """Generate introduction points for diploma work (Subject, Object, Goal, Tasks, etc.)"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi diplom ishi uchun quyidagi 6 ta punktga juda batafsil va aynan mavzuga asoslangan akademik tarif bering. 
DIQQAT: Umumiy gaplardan qoching, har bir punkt aynan "{topic}" mavzusining ichki jihatlarini, uning ilmiy va amaliy ahamiyatini yoritib berishi shart. 

Punktlar (har biri 35-45 so'z — bu hajmdan oshirmang):
1. Diplom ishining predmeti (Mavzuning qaysi jihatlari o'rganiladi?).
2. Diplom ishining obyekti (Mavzu qaysi soha yoki tushunchaga tegishli?).
3. Mavzuning o'rganilganlik darajasi (Hozirgi kunda bu mavzu qanchalik o'rganilgan?).
4. Diplom ishining maqsadi (Tadqiqotdan ko'zlangan asosiy natija nima?).
5. Diplom ishining vazifalari (Maqsadga erishish uchun bajarilishi kerak bo'lgan bosqichlarni punktma-punkt yozing).
6. Diplom ishining tarkibiy tuzilishi (Kirish, bo'limlar va xulosaning qisqacha tavsifi).

JSON formatda javob bering:
{{
  "point_1": "konkret mavzu predmeti haqida chuqur tahlil...",
  "point_2": "mavzu obyekti haqida batafsil ma'lumot...",
  "point_3": "ilmiy daraja tahlili...",
  "point_4": "aniq maqsad tarifi...",
  "point_5": "1. ...\\n2. ...\\n3. ...",
  "point_6": "tuzilish bayoni..."
}}"""
            elif language == "ru":
                prompt = f"""Дайте подробное академическое описание следующих 6 пунктов для дипломной работы по теме "{topic}". 
ВНИМАНИЕ: Избегайте общих фраз. Каждый пункт должен быть глубоко связан именно с темой "{topic}".

Пункты (по 35-45 слов каждый — не превышайте этот объём):
1. Предмет дипломной работы (какие именно стороны темы изучаются?).
2. Объект дипломной работы (к какой области или понятию относится тема?).
3. Степень изученности темы (насколько глубоко эта тема изучена на данный момент?).
4. Цель дипломной работы (основной ожидаемый результат исследования?).
5. Задачи дипломной работы (напишите по пунктам шаги для достижения цели).
6. Структура дипломной работы (краткое описание введения, глав и заключения).

Ответьте в формате JSON:
{{
  "point_1": "глубокий анализ предмета темы...",
  "point_2": "подробное описание объекта темы...",
  "point_3": "анализ научной степени изученности...",
  "point_4": "описание конкретной цели...",
  "point_5": "1. ...\\n2. ...\\n3. ...",
  "point_6": "описание структуры..."
}}"""
            else:
                prompt = f"""Provide detailed academic descriptions for the following 6 points for a diploma work on "{topic}".
ATTENTION: Avoid general phrases. Each point must be deeply connected specifically to the topic "{topic}".

Points (35-45 words each — do not exceed this):
1. Subject of the diploma work (what specific aspects of the topic are studied?).
2. Object of the diploma work (what area or concept does the topic belong to?).
3. Degree of study of the topic (how well is this topic studied currently?).
4. Goal of the diploma work (what is the main expected result of the study?).
5. Tasks of the diploma work (write point by point steps to achieve the goal).
6. Structure of the diploma work (brief description of introduction, chapters, and conclusion).

Respond in JSON format:
{{
  "point_1": "deep analysis of the topic subject...",
  "point_2": "detailed description of the topic object...",
  "point_3": "scientific study degree analysis...",
  "point_4": "specific goal description...",
  "point_5": "1. ...\\n2. ...\\n3. ...",
  "point_6": "structure description..."
}}"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000,
                temperature=0.7
            )
            import re as _re_json
            content_str = response.strip()
            m = _re_json.search(r'\{.*\}', content_str, _re_json.DOTALL)
            if m:
                content_str = m.group()
            return json.loads(content_str)
        except Exception as e:
            logger.error(f"Error generating diploma intro points: {e}")
            return {f"point_{i}": "" for i in range(1, 7)}

    async def generate_diploma_work_content(self, topic: str, chapters: int, language: str, min_pages: int = 20, max_pages: int = 25) -> Dict:
        """Generate diploma work content — same structure as course work but with diploma-specific prompts
        and per-chapter table generation."""
        try:
            content = {
                "title": topic,
                "chapters": [],
                "introduction": "",
                "intro_points": {},
                "conclusion": "",
                "references": []
            }

            dw_word_target = _subsection_word_target(chapters * 3, min_pages, max_pages)

            chapter_titles = await self._generate_chapter_titles(topic, chapters, language)

            content["introduction"] = await self._generate_diploma_intro(topic, language)
            content["intro_points"] = await self._generate_diploma_intro_points(topic, language)

            for i, chapter_title in enumerate(chapter_titles, 1):
                chapter = {
                    "number": i,
                    "title": chapter_title,
                    "subsections": []
                }
                subsection_titles = await self._generate_subsection_titles(topic, chapter_title, language)
                for j, sub_title in enumerate(subsection_titles[:3], 1):
                    sub_content = await self._generate_subsection_content(topic, chapter_title, sub_title, language, dw_word_target)
                    chapter["subsections"].append({
                        "number": f"{i}.{j}",
                        "title": sub_title,
                        "content": sub_content
                    })
                content["chapters"].append(chapter)

            # Generate table per chapter using chapter-specific title
            for i, chapter in enumerate(content["chapters"], 1):
                chapter_topic = f"{topic} — {chapter['title']}"
                content[f"table_data_{i}"] = await self.generate_table_data(chapter_topic, i, language)

            content["conclusion"] = await self._generate_course_conclusion(topic, language)
            content["references"] = await self._generate_references(topic, language)

            await self.add_uzbek_opening(content, topic, language)

            return content

        except Exception as e:
            logger.error(f"Error generating diploma work content: {e}")
            raise

    async def generate_dissertation_content(self, topic: str, chapters: int, language: str, min_pages: int = 60, max_pages: int = 70) -> Dict:
        """Generate master's dissertation content.
        Structure: bilingual annotation, intro (10 points), chapters (>=3), conclusion,
        references (categorized), glossary, appendices.
        Word target per subsection is calculated from target page range.
        """
        try:
            content = {
                "title": topic,
                "chapters": [],
                "introduction": "",
                "intro_points": {},
                "conclusion": "",
                "conclusion_points": [],
                "references": [],
                "glossary_terms": [],
                "appendices": [],
            }

            # Fixed sections (title, TOC, intro+points, conclusion+points, refs,
            # glossary, appendices) use ~15 pages. Annotation was removed.
            # Remaining pages are filled by chapter subsections.
            # ~250 words per page (14pt Times New Roman, 1.5 spacing).
            word_target = _subsection_word_target(
                chapters * 3, min_pages, max_pages, fixed_pages=15
            )

            chapter_titles = await self._generate_chapter_titles(topic, chapters, language)
            content["introduction"] = await self._generate_graduation_intro(topic, language)
            content["intro_points"] = await self._generate_dissertation_intro_points(topic, language)

            for i, chapter_title in enumerate(chapter_titles, 1):
                chapter = {"number": i, "title": chapter_title, "subsections": []}
                subsection_titles = await self._generate_subsection_titles(topic, chapter_title, language)
                for j, sub_title in enumerate(subsection_titles[:3], 1):
                    sub_content = await self._generate_subsection_content(topic, chapter_title, sub_title, language, word_target)
                    chapter["subsections"].append({
                        "number": f"{i}.{j}",
                        "title": sub_title,
                        "content": sub_content
                    })
                content["chapters"].append(chapter)

            for i, chapter in enumerate(content["chapters"], 1):
                chapter_topic = f"{topic} — {chapter['title']}"
                content[f"table_data_{i}"] = await self.generate_table_data(chapter_topic, i, language)

            content["conclusion"] = await self._generate_course_conclusion(topic, language)
            content["conclusion_points"] = await self._generate_graduation_conclusion_points(topic, language)
            content["references"] = await self._generate_graduation_references(topic, language)
            content["glossary_terms"] = await self._generate_glossary_terms(topic, language)
            content["appendices"] = await self._generate_appendices(topic, language)

            await self.add_uzbek_opening(content, topic, language)

            return content

        except Exception as e:
            logger.error(f"Error generating dissertation content: {e}")
            raise

    async def _generate_dissertation_annotation(self, topic: str, language: str) -> tuple:
        """Generate bilingual annotation (study language + English) for dissertation."""
        try:
            native_label = {"uz": "Uzbek", "ru": "Russian", "en": "English"}.get(language, "Uzbek")
            if language == "uz":
                native_prompt = f""""{topic}" mavzusidagi magistrlik dissertatsiyasi uchun ANNOTATSIYA yozing.
150-200 so'z. Quyidagilarni qisqa ifodalang: tadqiqot maqsadi, asosiy vazifalar, qo'llanilgan metodlar, asosiy natijalar, ilmiy va amaliy ahamiyat.
Faqat oddiy matn, akademik uslub."""
            elif language == "ru":
                native_prompt = f"""Напишите АННОТАЦИЮ для магистерской диссертации по теме: "{topic}".
150-200 слов. Кратко: цель исследования, задачи, методы, основные результаты, научная и практическая значимость.
Только обычный текст, академический стиль."""
            else:
                native_prompt = f"""Write an ANNOTATION for a master's dissertation on: "{topic}".
150-200 words. Cover: research goal, tasks, methods used, main results, scientific and practical significance.
Plain academic text only."""

            english_prompt = f"""Write an ENGLISH ANNOTATION (abstract) for a master's dissertation titled: "{topic}".
150-200 words. Cover: research aim, objectives, methodology, key findings, theoretical and practical significance.
Plain academic English text only. Output ONLY the abstract text."""

            native_resp = await self._make_request(
                messages=[{"role": "system", "content": f"You write academic annotations in {native_label}."}, {"role": "user", "content": native_prompt}],
                max_tokens=900, temperature=0.7
            )
            english_resp = await self._make_request(
                messages=[{"role": "system", "content": "You write academic abstracts in English."}, {"role": "user", "content": english_prompt}],
                max_tokens=900, temperature=0.7
            )
            return clean_text(native_resp.strip()), clean_text(english_resp.strip())
        except Exception as e:
            logger.error(f"Error generating dissertation annotation: {e}")
            return "", ""

    async def _generate_dissertation_intro_points(self, topic: str, language: str) -> Dict[str, str]:
        """Generate 10 detailed introduction points for master's dissertation."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi magistrlik dissertatsiyasi uchun quyidagi 10 ta punktga batafsil akademik tarif bering.
Har bir punkt kamida 50-70 so'zdan iborat:
1. Mavzuning asoslanishi va dolzarbligi
2. Tadqiqot obyekti
3. Tadqiqot predmeti
4. Tadqiqotning maqsadi va vazifalari
5. Ilmiy yangiligi
6. Tadqiqotning asosiy masalalari va farazlari
7. Tadqiqot mavzusi bo'yicha adabiyotlar sharhi
8. Qo'llanilgan metodikaning tavsifi
9. Tadqiqot natijalarining nazariy va amaliy ahamiyati
10. Ish tuzilmasining tavsifi

JSON formatda javob bering:
{{"point_1": "...", "point_2": "...", "point_3": "...", "point_4": "...", "point_5": "...", "point_6": "...", "point_7": "...", "point_8": "...", "point_9": "...", "point_10": "..."}}"""
            elif language == "ru":
                prompt = f"""Для магистерской диссертации по теме "{topic}" дайте подробное описание 10 пунктов.
Каждый пункт минимум 50-70 слов:
1. Обоснование темы и актуальность
2. Объект исследования
3. Предмет исследования
4. Цель и задачи исследования
5. Научная новизна
6. Основные вопросы и гипотезы исследования
7. Обзор литературы по теме
8. Описание применённой методики
9. Теоретическая и практическая значимость результатов
10. Описание структуры работы

JSON: {{"point_1": "...", ..., "point_10": "..."}}"""
            else:
                prompt = f"""For a master's dissertation on "{topic}", provide detailed descriptions for 10 points.
Each at least 50-70 words:
1. Justification and relevance of the topic
2. Object of research
3. Subject of research
4. Goals and tasks of research
5. Scientific novelty
6. Main research questions and hypotheses
7. Literature review on the topic
8. Description of methodology used
9. Theoretical and practical significance of results
10. Description of work structure

JSON: {{"point_1": "...", ..., "point_10": "..."}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2800, temperature=0.7
            )
            import re as _re_json
            content_str = response.strip()
            m = _re_json.search(r'\{.*\}', content_str, _re_json.DOTALL)
            if m:
                content_str = m.group()
            return json.loads(content_str)
        except Exception as e:
            logger.error(f"Error generating dissertation intro points: {e}")
            return {f"point_{i}": "" for i in range(1, 11)}

    @staticmethod
    def _int_to_roman(n: int) -> str:
        """Convert integer to Roman numeral string."""
        vals = [(1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),
                (50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')]
        result = ''
        for val, sym in vals:
            while n >= val:
                result += sym
                n -= val
        return result

    async def generate_graduation_work_content(self, topic: str, chapters: int, language: str, min_pages: int = 40, max_pages: int = 50, manual_plan: list = None) -> Dict:
        """Generate graduation qualifying work (bitiruv malakaviy ishi) content.
        Structure: intro, intro_points, chapters (with subsections), conclusion_points,
        references (categorized), glossary_terms, appendices.
        manual_plan: optional list of dicts [{"title": ..., "subsections": [...]}] from user input.
        """
        try:
            content = {
                "title": topic,
                "chapters": [],
                "introduction": "",
                "intro_points": {},
                "conclusion": "",
                "conclusion_points": [],
                "references": [],
                "glossary_terms": [],
                "appendices": [],
            }

            # ── Step 1: Get chapter + subsection titles (manual or AI) ───────────
            # Reja avval tuziladi, hajm keyin hisoblanadi: qo'lda yozilgan
            # rejada bobga ikkita ham, uchta ham mavzu bo'lishi mumkin, matn
            # hajmi esa buyurtma qilingan varaqqa yetishi kerak.
            if manual_plan:
                chapter_titles = []
                all_subsection_titles = []
                for chapter in manual_plan:
                    title = str(chapter.get("title", "")).strip()
                    subs = [
                        str(sub).strip()
                        for sub in (chapter.get("subsections") or [])
                        if str(sub).strip()
                    ]
                    if not title or not subs:
                        continue
                    chapter_titles.append(title)
                    all_subsection_titles.append(subs)
            else:
                per_chapter = _subsections_per_chapter(min_pages, max_pages)
                chapter_titles = await self._generate_chapter_titles(topic, chapters, language)
                all_subsection_titles = []
                for chapter_title in chapter_titles:
                    sub_titles = await self._generate_subsection_titles(
                        topic, chapter_title, language, per_chapter
                    )
                    all_subsection_titles.append(sub_titles)

            total_subsections = sum(len(subs) for subs in all_subsection_titles)
            word_target = _subsection_word_target(
                total_subsections, min_pages, max_pages, fixed_pages=15
            )
            logger.info(
                "Bitiruv ishi rejasi: %d bob, %d kichik bo'lim, har biriga %s so'z",
                len(chapter_titles), total_subsections, word_target,
            )

            # ── Step 2: Generate introduction ────────────────────────────────────
            content["introduction"] = await self._generate_graduation_intro(topic, language)
            content["intro_points"] = await self._generate_graduation_intro_points(topic, language)

            # ── Step 3: Generate subsection content ──────────────────────────────
            for i, (chapter_title, sub_titles) in enumerate(zip(chapter_titles, all_subsection_titles), 1):
                chapter = {"number": i, "title": chapter_title, "subsections": []}
                for j, sub_title in enumerate(sub_titles, 1):
                    sub_content = await self._generate_subsection_content(
                        topic, chapter_title, sub_title, language, word_target
                    )
                    chapter["subsections"].append({
                        "number": f"{i}.{j}",
                        "title": sub_title,
                        "content": sub_content
                    })
                content["chapters"].append(chapter)

            for i, chapter in enumerate(content["chapters"], 1):
                chapter_topic = f"{topic} — {chapter['title']}"
                content[f"table_data_{i}"] = await self.generate_table_data(chapter_topic, i, language)

            content["conclusion"] = await self._generate_course_conclusion(topic, language)
            content["conclusion_points"] = await self._generate_graduation_conclusion_points(topic, language)
            content["references"] = await self._generate_graduation_references(topic, language)
            content["glossary_terms"] = await self._generate_glossary_terms(topic, language)
            content["appendices"] = await self._generate_appendices(topic, language)

            await self.add_uzbek_opening(content, topic, language)

            return content

        except Exception as e:
            logger.error(f"Error generating graduation work content: {e}")
            raise

    async def _generate_graduation_intro(self, topic: str, language: str) -> str:
        """Generate graduation work introduction covering relevance, goals, structure."""
        try:
            target_lang = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishi uchun ilmiy kirish qismini yozing.
300-400 so'z. Quyidagilarni qamrab oling:
- Mavzuning dolzarbligi va zamonaviy ahamiyati
- Tadqiqotning ilmiy va amaliy ahamiyati
- Mavzuning nazariy asoslari
Professional akademik uslub. Faqat oddiy matn."""
            elif language == "ru":
                prompt = f"""Напишите введение для выпускной квалификационной работы по теме: "{topic}".
300-400 слов. Охватите:
- Актуальность и современное значение темы
- Научная и практическая значимость
- Теоретические основы
Профессиональный академический стиль. Только обычный текст."""
            else:
                prompt = f"""Write an introduction for a graduation qualifying work on: "{topic}".
THE ENTIRE TEXT MUST BE IN {target_lang.upper()} LANGUAGE.
300-400 words. Cover: relevance, scientific significance, theoretical basis.
Professional academic style. Plain text only."""
            response = await self._make_request(
                messages=[{"role": "system", "content": "You are an academic writer. Write focused scientific introductions."}, {"role": "user", "content": prompt}],
                max_tokens=1500, temperature=0.7
            )
            return clean_text(response.strip())
        except Exception as e:
            logger.error(f"Error generating graduation intro: {e}")
            return ""

    async def _generate_graduation_intro_points(self, topic: str, language: str) -> Dict[str, str]:
        """Generate 8 detailed introduction points for graduation work."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishi uchun quyidagi 8 ta punktga batafsil akademik tarif bering.
Har bir punkt 35-45 so'zdan iborat bo'lsin, oshirmang:
1. Tadqiqotning dolzarbligi
2. Tadqiqot obyekti
3. Tadqiqot predmeti
4. Tadqiqotning maqsadi
5. Tadqiqot vazifalari (bandlarda yozing)
6. Tadqiqot metodlari
7. Ishning ilmiy yangiligi
8. Ishning tarkibiy tuzilishi

JSON formatda javob bering:
{{"point_1": "...", "point_2": "...", "point_3": "...", "point_4": "...", "point_5": "1. ...\\n2. ...", "point_6": "...", "point_7": "...", "point_8": "..."}}"""
            elif language == "ru":
                prompt = f"""Для выпускной квалификационной работы по теме "{topic}" дайте подробное описание 8 пунктов.
Каждый пункт 35-45 слов, не превышайте:
1. Актуальность исследования
2. Объект исследования
3. Предмет исследования
4. Цель исследования
5. Задачи исследования (по пунктам)
6. Методы исследования
7. Научная новизна работы
8. Структура работы

JSON формат:
{{"point_1": "...", "point_2": "...", "point_3": "...", "point_4": "...", "point_5": "1. ...\\n2. ...", "point_6": "...", "point_7": "...", "point_8": "..."}}"""
            else:
                prompt = f"""For a graduation qualifying work on "{topic}", provide detailed descriptions for 8 points.
Each point 35-45 words, do not exceed:
1. Relevance of research
2. Object of research
3. Subject of research
4. Goal of research
5. Tasks of research (in numbered points)
6. Research methods
7. Scientific novelty
8. Structure of work

JSON format:
{{"point_1": "...", "point_2": "...", "point_3": "...", "point_4": "...", "point_5": "1. ...\\n2. ...", "point_6": "...", "point_7": "...", "point_8": "..."}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000, temperature=0.7
            )
            import re as _re_json
            content_str = response.strip()
            m = _re_json.search(r'\{.*\}', content_str, _re_json.DOTALL)
            if m:
                content_str = m.group()
            return json.loads(content_str)
        except Exception as e:
            logger.error(f"Error generating graduation intro points: {e}")
            return {f"point_{i}": "" for i in range(1, 9)}

    async def _generate_graduation_conclusion_points(self, topic: str, language: str) -> list:
        """Generate numbered conclusion + recommendations for graduation work."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishi uchun xulosa va takliflar yozing.
8-10 ta raqamlangan xulosa bandi (har biri 2-3 gap). Keyin 4-5 ta tavsiya (taklif).
JSON formatda: {{"conclusions": ["1. ...", "2. ...", ...], "recommendations": ["1. ...", "2. ...", ...]}}"""
            elif language == "ru":
                prompt = f"""Для ВКР по теме "{topic}" напишите выводы и рекомендации.
8-10 пронумерованных выводов (каждый 2-3 предложения). Затем 4-5 рекомендаций.
JSON: {{"conclusions": ["1. ...", "2. ...", ...], "recommendations": ["1. ...", "2. ...", ...]}}"""
            else:
                prompt = f"""For graduation work on "{topic}", write conclusions and recommendations.
8-10 numbered conclusions (each 2-3 sentences). Then 4-5 recommendations.
JSON: {{"conclusions": ["1. ...", "2. ...", ...], "recommendations": ["1. ...", "2. ...", ...]}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500, temperature=0.7
            )
            cs = response.strip()
            for p in ["```json", "```"]:
                if cs.startswith(p): cs = cs[len(p):]
            if cs.endswith("```"): cs = cs[:-3]
            data = json.loads(cs.strip())
            result = data.get("conclusions", []) + [""] + data.get("recommendations", [])
            return result
        except Exception as e:
            logger.error(f"Error generating graduation conclusion points: {e}")
            return []

    async def _generate_graduation_references(self, topic: str, language: str) -> list:
        """Generate categorized references list for graduation work."""
        try:
            city_rule_uz = "Shahar nomini TO'LIQ yozing — hech qachon qisqartma ishlatmang. \"T:\", \"T.\", \"B:\", \"B.\" emas, balki \"Toshkent:\", \"Bishkek:\", \"Moskva:\" deb yozing."
            city_rule_ru = "Название города пишите ПОЛНОСТЬЮ — никаких сокращений. Не \"М.:\", \"М.\", \"Т.:\", а полностью: \"Москва:\", \"Ташкент:\", \"Бишкек:\"."
            city_rule_en = "Write city names IN FULL — never abbreviate. Not \"M.\", \"T.\", \"L.\" but \"Moscow\", \"Tashkent\", \"London\"."

            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishi uchun foydalanilgan adabiyotlar ro'yxatini tuzib bering.
Quyidagi toifalar bo'yicha taqsimlang (har toifada kamida 3-5 manba):
1. Me'yoriy-huquqiy hujjatlar
2. Darsliklar va o'quv qo'llanmalar
3. Ilmiy maqolalar va dissertatsiyalar
4. Internet manbalar

MUHIM: {city_rule_uz}

JSON formatda: {{"legal": ["..."], "textbooks": ["..."], "articles": ["..."], "internet": ["..."]}}"""
            elif language == "ru":
                prompt = f"""Составьте список литературы для ВКР по теме "{topic}".
Категории (минимум 3-5 источников в каждой):
1. Нормативно-правовые акты
2. Учебники и учебные пособия
3. Научные статьи и диссертации
4. Интернет-источники

ВАЖНО: {city_rule_ru}

JSON: {{"legal": ["..."], "textbooks": ["..."], "articles": ["..."], "internet": ["..."]}}"""
            else:
                prompt = f"""Create a categorized reference list for graduation work on "{topic}".
Categories (minimum 3-5 sources each):
1. Legal documents and regulations
2. Textbooks and manuals
3. Research articles and dissertations
4. Internet sources

IMPORTANT: {city_rule_en}

JSON: {{"legal": ["..."], "textbooks": ["..."], "articles": ["..."], "internet": ["..."]}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500, temperature=0.7
            )
            cs = response.strip()
            for p in ["```json", "```"]:
                if cs.startswith(p): cs = cs[len(p):]
            if cs.endswith("```"): cs = cs[:-3]
            data = json.loads(cs.strip())
            refs = []
            labels = {
                "uz": {"legal": "Me'yoriy-huquqiy hujjatlar", "textbooks": "Darsliklar va o'quv qo'llanmalar", "articles": "Ilmiy maqolalar", "internet": "Internet manbalar"},
                "ru": {"legal": "Нормативно-правовые акты", "textbooks": "Учебники и пособия", "articles": "Научные статьи", "internet": "Интернет-источники"},
                "en": {"legal": "Legal documents", "textbooks": "Textbooks", "articles": "Research articles", "internet": "Internet sources"},
            }.get(language, {})
            # Put textbooks and articles FIRST so footnote cycling starts with
            # academic sources, not legal/regulatory documents.
            # Legal docs and internet sources go last (they appear in bibliography
            # but are rarely the best footnote for a content section).
            for key in ["textbooks", "articles", "internet", "legal"]:
                items = data.get(key, [])
                if items:
                    refs.append(f"__CATEGORY__{labels.get(key, key)}")
                    refs.extend(self._expand_city_abbrevs(i) for i in items)
            return refs
        except Exception as e:
            logger.error(f"Error generating graduation references: {e}")
            return await self._generate_references(topic, language)

    async def _generate_glossary_terms(self, topic: str, language: str) -> list:
        """Generate glossary terms for graduation work."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishida ishlatiladigan 12-15 ta asosiy ilmiy va texnik atamalarning izohli lug'atini tuzing.
JSON: {{"terms": [{{"term": "...", "definition": "..."}}]}}"""
            elif language == "ru":
                prompt = f"""Составьте глоссарий из 12-15 основных терминов для ВКР по теме "{topic}".
JSON: {{"terms": [{{"term": "...", "definition": "..."}}]}}"""
            else:
                prompt = f"""Create a glossary of 12-15 key terms for a graduation work on "{topic}".
JSON: {{"terms": [{{"term": "...", "definition": "..."}}]}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500, temperature=0.7
            )
            cs = response.strip()
            for p in ["```json", "```"]:
                if cs.startswith(p): cs = cs[len(p):]
            if cs.endswith("```"): cs = cs[:-3]
            data = json.loads(cs.strip())
            return data.get("terms", [])
        except Exception as e:
            logger.error(f"Error generating glossary terms: {e}")
            return []

    async def _generate_appendices(self, topic: str, language: str) -> list:
        """Generate appendix descriptions for graduation work."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi bitiruv malakaviy ishi uchun 3-4 ta ilova (appendix) tavsifini yozing.
Har bir ilova uchun sarlavha va qisqacha tavsif bering.
JSON: {{"appendices": [{{"title": "A-ilova. ...", "description": "..."}}]}}"""
            elif language == "ru":
                prompt = f"""Для ВКР по теме "{topic}" опишите 3-4 приложения.
Для каждого приложения — заголовок и краткое описание.
JSON: {{"appendices": [{{"title": "Приложение А. ...", "description": "..."}}]}}"""
            else:
                prompt = f"""For a graduation work on "{topic}", describe 3-4 appendices.
For each — title and brief description.
JSON: {{"appendices": [{{"title": "Appendix A. ...", "description": "..."}}]}}"""
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800, temperature=0.7
            )
            cs = response.strip()
            for p in ["```json", "```"]:
                if cs.startswith(p): cs = cs[len(p):]
            if cs.endswith("```"): cs = cs[:-3]
            data = json.loads(cs.strip())
            return data.get("appendices", [])
        except Exception as e:
            logger.error(f"Error generating appendices: {e}")
            return []

    async def _generate_course_conclusion(self, topic: str, language: str) -> str:
        """Generate course work conclusion (~400 words)"""
        try:
            target_lang_name = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi kurs ishi uchun xulosa yozing.

400-500 so'z. Quyidagilarni qamrab oling:
- Asosiy topilmalar va natijalar
- Tadqiqot xulosalari
- Amaliy tavsiyalar
- Kelajakda tadqiq qilish yo'nalishlari

Professional akademik uslubda yozing."""
            else:
                prompt = f"""Write a scientific conclusion for a course work on the topic: "{topic}".
THE ENTIRE TEXT MUST BE IN {target_lang_name.upper()} LANGUAGE. 

400-500 words. Cover:
- Main findings and results
- Research conclusions
- Practical recommendations
- Directions for future research

Professional academic style."""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer specializing in course work conclusions."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1500,
                temperature=0.7
            )
            
            return clean_text(response.strip())
            
        except Exception as e:
            logger.error(f"Error generating course conclusion: {e}")
            return ""

    async def _generate_footnote(self, topic: str, context: str, language: str) -> str:
        """Generate a footnote reference for a subsection"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusi, "{context}" konteksti uchun bitta akademik snoska (footnote) yarating.

Masalan:
Karimov I.A. "Yuksak ma'naviyat – yengilmas kuch". Toshkent: Ma'naviyat, 2008. 45-bet.

Faqat bitta manba yarating. Real ko'rinishda bo'lsin."""
            elif language == "ru":
                prompt = f"""Создайте одну академическую сноску для темы "{topic}", контекст "{context}".

Пример:
Иванов А.Б. "Современные технологии". Москва: Наука, {timeframe.current_year() - 6}. С. 45.

Создайте только одну ссылку. Должна выглядеть реалистично."""
            else:
                prompt = f"""Create one academic footnote for topic "{topic}", context "{context}".

Example:
Smith, J. "Modern Technologies". New York: Academic Press, {timeframe.current_year() - 6}. p. 45.

Create only one reference. Should look realistic."""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.8
            )
            
            return clean_text(response.strip())
            
        except Exception as e:
            logger.error(f"Error generating footnote: {e}")
            return ""

    async def generate_table_data(self, topic: str, section_num: int, language: str) -> dict:
        """Generate a table for the topic using JSON format for reliable parsing."""
        try:
            # Kitob rejimida topic ichida kitob mazmuni ham bo'ladi — ajratib olamiz
            clean_topic = topic
            book_excerpt = ""
            for marker in self._BOOK_MODE_MARKERS:
                if marker in topic:
                    # Mavzuni (birinchi qator) ajrat
                    clean_topic = topic.split("\n")[0].strip()
                    # Kitob mazmunini ajrat
                    bc_idx = topic.find("BOOK CONTENT:")
                    if bc_idx != -1:
                        book_excerpt = topic[bc_idx + len("BOOK CONTENT:"):].strip()[:8000]
                    break

            json_template = '{{"headers": ["Ustun 1", "Ustun 2", "Ustun 3", "Ustun 4"], "rows": [["...","...","...","..."],["...","...","...","..."],["...","...","...","..."],["...","...","...","..."],["...","...","...","..."],["...","...","...","..."]], "description": "Jadval tavsifi"}}'

            if book_excerpt:
                # Kitob mazmunidan jadval yasash
                if language == "uz":
                    prompt = (
                        f"Quyidagi kitob mazmunidan '{clean_topic}' mavzusiga oid jadval yaratib ber. "
                        f"4 ta ustun, 6 ta qator (sarlavha qatori hisoblanmaydi). "
                        f"Ustun sarlavhalarini mavzuga mos ravishda o'zing tanla. "
                        f"Kitob ASOSIY MANBA. Har bir katakda mazmunli ma'lumot yoz. "
                        f"Faqat JSON formatda javob ber:\n{json_template}\n\nKITOB MAZMUNI:\n{book_excerpt}"
                    )
                elif language == "ru":
                    prompt = (
                        f"На основе книги создай таблицу по теме '{clean_topic}'. "
                        f"4 столбца, 6 строк (без учёта заголовка). "
                        f"Заголовки столбцов выбери сам. В каждой ячейке содержательная информация. "
                        f"Только в JSON формате:\n{json_template}\n\nСОДЕРЖАНИЕ КНИГИ:\n{book_excerpt}"
                    )
                else:
                    prompt = (
                        f"Based on the book content, create a table about '{clean_topic}'. "
                        f"4 columns, 6 rows (excluding header). "
                        f"Choose column headers based on the topic. Each cell: meaningful content. "
                        f"Respond only in JSON:\n{json_template}\n\nBOOK CONTENT:\n{book_excerpt}"
                    )
            else:
                # Oddiy rejim — mavzu bo'yicha jadval
                if language == "uz":
                    prompt = (
                        f'"{clean_topic}" mavzusi bo\'yicha jadval yaratib ber. '
                        f"4 ta ustun, 6 ta qator (sarlavha qatori hisoblanmaydi). "
                        f"Ustun sarlavhalarini mavzuga mos ravishda o'zing tanla. "
                        f"Har bir katakda mazmunli ma'lumot yoz. "
                        f"{timeframe.year_rule('uz')}\n"
                        f"Faqat JSON formatda javob ber:\n{json_template}"
                    )
                elif language == "ru":
                    prompt = (
                        f'Создай таблицу по теме "{clean_topic}". '
                        f"4 столбца, 6 строк (без учёта заголовка). "
                        f"Заголовки столбцов выбери сам. В каждой ячейке содержательная информация. "
                        f"{timeframe.year_rule('ru')}\n"
                        f"Только в JSON формате:\n{json_template}"
                    )
                else:
                    prompt = (
                        f'Create a table about "{clean_topic}". '
                        f"4 columns, 6 rows (excluding header). "
                        f"Choose column headers based on the topic. Each cell: meaningful content. "
                        f"{timeframe.year_rule('en')}\n"
                        f"Respond only in JSON:\n{json_template}"
                    )

            # Gemini 2.5 Flash javobdan oldin "o'ylaydi" va bu limitning bir
            # qismini yeydi: 1200 token bilan JSON o'rtasida kesilib qolardi va
            # hujjatga "Asosiy omil / Muhim xususiyat" kabi soxta jadval tushardi.
            # Endi joy yetarli, bitta qayta urinish bor, yaroqsiz javob esa
            # jadvalsiz qoldiriladi — soxta ma'lumot mijozga bormaydi.
            for attempt in range(2):
                try:
                    response = await self._make_request(
                        messages=[
                            {"role": "system", "content": "Respond with valid JSON only. No markdown, no extra text. Fill every cell with real, specific content — never placeholders."},
                            {"role": "user", "content": prompt}
                        ],
                        max_tokens=3000,
                        temperature=0.5 if attempt == 0 else 0.3,
                    )
                    table = _clean_table(self._parse_json_safely(_strip_fence(response)),
                                         max_cols=4, max_rows=6, min_rows=3)
                except Exception as e:
                    logger.warning(f"Table attempt {attempt + 1} failed: {e}")
                    table = None
                if table:
                    if not table.get("description"):
                        table["description"] = (
                            f"Ushbu jadvalda {clean_topic} mavzusiga oid asosiy ko'rsatkichlar keltirilgan.")
                    logger.info(f"Table generated: {len(table['headers'])} headers, "
                                f"{len(table['rows'])} rows")
                    return table
            logger.error("Table not generated after 2 attempts — document goes without it")
            return {}

        except Exception as e:
            logger.error(f"Error generating table data: {e}")
            return {}

    async def _web_search(self, query: str, max_results: int = 5) -> str:
        """Search the web and return results as text."""
        try:
            import asyncio
            from duckduckgo_search import DDGS
            results = await asyncio.to_thread(DDGS().text, query, max_results=max_results)
            if not results:
                return ""
            search_text = ""
            for r in results:
                title = r.get('title', '')
                body = r.get('body', '')
                search_text += f"{title}: {body}\n"
            logger.info(f"Web search for '{query}': found {len(results)} results")
            return search_text
        except Exception as e:
            logger.error(f"Web search error: {e}")
            return ""

    async def generate_stats_table(self, topic: str, language: str) -> dict:
        """Generate a statistics table using real-time web search data."""
        try:
            from datetime import datetime
            current_year = datetime.now().year
            prev_year = current_year - 1

            search_query = f"{topic} latest statistics data numbers {current_year}"
            search_results = await self._web_search(search_query, max_results=8)
            
            if not search_results:
                search_query2 = f"{topic} statistics facts figures {prev_year} {current_year}"
                search_results = await self._web_search(search_query2, max_results=5)
            
            if not search_results:
                search_query3 = f"{topic} статистика данные цифры {current_year}"
                search_results = await self._web_search(search_query3, max_results=5)

            web_context = ""
            if search_results:
                web_context = f"\n\nBUGUN {current_year}-YIL. INTERNETDAN TOPILGAN ENG SO'NGI MA'LUMOTLAR:\n{search_results}\n\nMUHIM: Yuqoridagi internet ma'lumotlaridan foydalanib haqiqiy raqamlarni jadvalga kiritgin. Yillarni ham internetdagi eng so'nggi yillarga mos qil. Eski yillarni ({current_year - 4}, {current_year - 3}) emas, eng yangi topilgan yillarni ishlat!"
            else:
                web_context = f"\n\nBugun {current_year}-yil. Eng so'nggi mavjud statistik ma'lumotlarni ishlat."

            if language == "uz":
                prompt = f""""{topic}" mavzusi bo'yicha faqat raqamlar, statistika va formulalardan iborat mavzuga ENG MOS jadvalni yarat.
{web_context}

MUHIM QOIDALAR:
- Ustun soni va qator sonini o'zing belgilagin — mavzuga qancha mos bo'lsa shuncha
- Har bir katakda faqat raqam, foiz, formula yoki qisqa statistik ma'lumot bo'lsin
- Uzun gaplar yozma
- Internetdan topilgan HAQIQIY raqamlarni ishlat
- Ustun sarlavhalarida yillarni internetdagi eng so'nggi ma'lumotlarga mos qil (masalan {prev_year} va {current_year})

Faqat JSON formatda javob ber:
{{"headers": ["Ko'rsatkich", "Yil/davr", "O'zgarish"], "rows": [["ma'lumot","ma'lumot","ma'lumot"], ["ma'lumot","ma'lumot","ma'lumot"]], "description": "Jadval haqida tushuntirish"}}"""

            elif language == "ru":
                prompt = f"""Создай НАИБОЛЕЕ ПОДХОДЯЩУЮ таблицу по теме "{topic}" только с числами, статистикой и формулами.
{web_context}

ВАЖНЫЕ ПРАВИЛА:
- Количество строк и столбцов выбираешь сам — сколько нужно для темы
- Каждая ячейка должна содержать только число, процент, формулу
- Без длинных предложений
- Используй РЕАЛЬНЫЕ цифры из интернет-данных
- В заголовках столбцов используй самые свежие годы из найденных данных (например {prev_year} и {current_year})

Ответ только в JSON формате:
{{"headers": ["Показатель", "Год/период", "Изменение"], "rows": [["данные","данные","данные"], ["данные","данные","данные"]], "description": "Пояснение"}}"""

            else:
                prompt = f"""Create the MOST APPROPRIATE table about "{topic}" containing only numbers, statistics and formulas.
{web_context}

IMPORTANT RULES:
- You freely choose the number of columns and rows — whatever fits the topic best
- Each cell must contain only a number, percentage, or formula
- No long sentences
- Use REAL figures from the internet data provided
- Use the most recent years found in the data for column headers (e.g. {prev_year} and {current_year})

Respond only in JSON format:
{{"headers": ["Indicator", "Year/period", "Change"], "rows": [["data","data","data"], ["data","data","data"]], "description": "Explanation"}}"""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": f"Today is {current_year}. You must respond with valid JSON only. Use ONLY real numbers and statistics from the provided web search data. Column headers for years must reflect the most recent data available - do NOT default to old years like {current_year - 4}-{current_year - 3}. Use actual current data."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=2000,
                temperature=0.3
            )
            
            content = response.strip()
            if content.startswith("```json"): content = content[7:]
            if content.startswith("```"): content = content[3:]
            if content.endswith("```"): content = content[:-3]
            content = content.strip()
            
            result = self._parse_json_safely(content)
            
            headers = result.get('headers', [])
            rows = result.get('rows', [])
            description = result.get('description', '')
            
            if not headers or len(headers) < 2:
                headers = ["Ko'rsatkich", str(prev_year), str(current_year), "O'zgarish"]
            if not rows:
                rows = [["—"] * len(headers)]
            if not description:
                description = f"Ushbu jadvalda {topic} mavzusiga oid statistik ko'rsatkichlar keltirilgan."
            
            logger.info(f"Stats table generated with web data: {len(headers)} headers, {len(rows)} rows, search_found={bool(search_results)}")
            return {"headers": headers, "rows": rows, "description": description}
            
        except Exception as e:
            logger.error(f"Error generating stats table: {e}")
            from datetime import datetime
            cy = datetime.now().year
            py = cy - 1
            return {
                "headers": ["Ko'rsatkich", str(py), str(cy), "O'zgarish"],
                "rows": [
                    ["Umumiy hajm", "1250", "1480", "+18.4%"],
                    ["Samaradorlik", "72%", "85%", "+13%"],
                    ["O'sish sur'ati", "3.2%", "4.7%", "+1.5%"],
                    ["Xarajat", "450 mln", "520 mln", "+15.6%"],
                    ["Foyda", "180 mln", "230 mln", "+27.8%"]
                ],
                "description": f"Ushbu jadvalda {topic} mavzusiga oid statistik ko'rsatkichlar keltirilgan."
            }

    async def generate_presentation_table_data(self, topic: str, language: str) -> dict:
        """Generate 6-row (1 header + 5 data) x 4-column table for presentation slides.
        Uses simple pipe-delimited format for reliable AI parsing."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusi bo'yicha 5 qatorli, 4 ustunli jadval tuz.

Jadval mavzuga to'liq mos bo'lsin. Har bir katak qisqa va mazmunli bo'lsin (1-5 so'z).

{timeframe.year_rule("uz")}

Faqat quyidagi formatda javob ber:
USTUNLAR: Ustun1 | Ustun2 | Ustun3 | Ustun4
QATOR1: matn | matn | matn | matn
QATOR2: matn | matn | matn | matn
QATOR3: matn | matn | matn | matn
QATOR4: matn | matn | matn | matn
QATOR5: matn | matn | matn | matn"""

            elif language == "ru":
                prompt = f"""Составь таблицу из 5 строк и 4 столбцов по теме "{topic}".

Таблица должна полностью соответствовать теме. Каждая ячейка — краткий содержательный текст (1-5 слов).

{timeframe.year_rule("ru")}

Ответ только в формате:
СТОЛБЦЫ: Столбец1 | Столбец2 | Столбец3 | Столбец4
СТРОКА1: текст | текст | текст | текст
СТРОКА2: текст | текст | текст | текст
СТРОКА3: текст | текст | текст | текст
СТРОКА4: текст | текст | текст | текст
СТРОКА5: текст | текст | текст | текст"""

            else:
                prompt = f"""Create a 5-row, 4-column table for the topic "{topic}".

Table must be fully relevant to the topic. Each cell should be brief and informative (1-5 words).

{timeframe.year_rule("en")}

Respond only in this format:
COLUMNS: Column1 | Column2 | Column3 | Column4
ROW1: text | text | text | text
ROW2: text | text | text | text
ROW3: text | text | text | text
ROW4: text | text | text | text
ROW5: text | text | text | text"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.7
            )

            lines = response.strip().split('\n')
            headers = []
            rows = []

            for line in lines:
                line = line.strip()
                if not line:
                    continue
                if line.upper().startswith('USTUNLAR:') or line.upper().startswith('СТОЛБЦЫ:') or line.upper().startswith('COLUMNS:'):
                    parts = line.split(':', 1)[1].strip()
                    headers = [h.strip() for h in parts.split('|')]
                elif ':' in line:
                    parts = line.split(':', 1)[1].strip()
                    row = [c.strip() for c in parts.split('|')]
                    if len(row) >= 2:
                        rows.append(row[:4])

            if not headers or len(headers) < 2:
                if language == "ru":
                    headers = ["Показатель", "Значение", "Результат", "Примечание"]
                elif language == "en":
                    headers = ["Indicator", "Value", "Result", "Note"]
                else:
                    headers = ["Ko'rsatkich", "Qiymat", "Natija", "Izoh"]

            while len(rows) < 5:
                rows.append(["—", "—", "—", "—"])

            return {"headers": headers[:4], "rows": rows[:5]}

        except Exception as e:
            logger.error(f"Error generating presentation table data: {e}")
            if language == "ru":
                return {
                    "headers": timeframe.year_headers("ru"),
                    "rows": [["—"] * 4] * 5
                }
            elif language == "en":
                return {
                    "headers": timeframe.year_headers("en"),
                    "rows": [["—"] * 4] * 5
                }
            else:
                return {
                    "headers": timeframe.year_headers("uz"),
                    "rows": [["—"] * 4] * 5
                }

    async def generate_thesis_content(self, topic: str, language: str) -> Dict:
        """Konferensiya tezisi: ixcham (taxminan 3 bet), qoidaga mos tuzilma.

        Qoida (O'zbekiston konferensiyalari talablari): sarlavha, muallif,
        3-5 qatorli annotatsiya va 3-6 ta kalit so'z (ko'p konferensiyada
        uch tilda), so'ng dolzarblik, maqsad, asosiy qism va xulosa — uzluksiz
        matn; jadval bo'lsa raqamlangan va nomlangan; adabiyotlar oxirida,
        alifbo tartibida. Matnda havola [1] ko'rinishida, snoska emas.
        """
        try:
            target_lang = "Russian" if language == "ru" else "English" if language == "en" else "Uzbek"
            year = timeframe.current_year()

            prompt = f"""Write a conference THESIS (tezis, a short abstract paper) on the topic: "{topic}".

A thesis is SHORT: the whole text is about 3 pages (about 650-800 words in total). It states the problem,
the aim, the main argument with key facts, and the conclusion. Do not pad it.

LANGUAGE:
- title, introduction, main_part, conclusion, table texts and references: {target_lang} ONLY.
- annotation + keywords: THREE languages (Uzbek, Russian, English), each in its own language.

CONTENT RULES:
- title: precise, not longer than 15 words, no quotes, no trailing dot.
- annotation_xx: 35-55 words (3-5 lines): the problem, the aim, the method and the main result. One paragraph.
- keywords_xx: exactly 5 keywords per language.
- introduction (90-110 words): why the topic matters (relevance), the problem and the AIM of the work. Cite [1] once.
- main_part (360-440 words): 3 paragraphs of continuous academic prose (NOT lists, NOT headings): (1) what the sources say and
  the research approach, (2) the main analysis with concrete, well-known facts, (3) the meaning of the table below.
  Cite sources in the text as [1], [2], [3] (numbers match the references list). In the 3rd paragraph refer to the table as
  "Table 1" ("1-jadval" in Uzbek, "Таблица 1" in Russian).
- table: ONE small table (3-4 columns, 3-4 data rows) that supports the analysis. Every cell must be filled with real,
  meaningful content. Do not put a table into the text with "|" characters.
- conclusion (80-100 words): the findings and one practical recommendation. No new facts.
- references: 4-5 sources that REALLY exist (real authors, titles, publishers, years not later than {year - 1}). If you are not
  sure that a source exists, write fewer sources — never invent. Order them ALPHABETICALLY by the author's surname,
  and number the in-text citations according to this same order.
- Never invent statistics, quotations, survey results or the number of examples "found". If you do not know a figure, describe
  the idea without a number.
- Plain text only: no markdown, no bullet points, no footnote marks.
- YOU MUST RETURN ONLY VALID JSON.

Respond in this EXACT JSON format:
{{
    "title": "Thesis title in {target_lang}",
    "annotation_uz": "...", "keywords_uz": ["", "", "", "", ""],
    "annotation_ru": "...", "keywords_ru": ["", "", "", "", ""],
    "annotation_en": "...", "keywords_en": ["", "", "", "", ""],
    "introduction": "...",
    "main_part": "paragraph 1\\n\\nparagraph 2\\n\\nparagraph 3",
    "table": {{"caption": "Table title in {target_lang} without the word Table and the number",
               "headers": ["...", "...", "..."],
               "rows": [["...", "...", "..."], ["...", "...", "..."], ["...", "...", "..."]]}},
    "conclusion": "...",
    "references": ["Surname I.O. Title. City: Publisher, Year. - 000 p.", "..."]
}}"""

            messages = [
                {"role": "system", "content": "You are an academic researcher writing a conference thesis. Output a valid JSON object only, following the structure strictly. No thought process."},
                {"role": "user", "content": prompt}
            ]
            content_str = await self._make_request(
                messages=messages,
                max_tokens=4500,
                temperature=0.4,
                response_format={"type": "json_object"}
            )

            if content_str.startswith("```json"): content_str = content_str[7:]
            if content_str.startswith("```"): content_str = content_str[3:]
            if content_str.endswith("```"): content_str = content_str[:-3]

            result = self._parse_json_safely(content_str.strip())
            logger.info("Thesis content: %d words main part, %d refs",
                        len(str(result.get('main_part', '')).split()), len(result.get('references', []) or []))
            return result
        except Exception as e:
            logger.error(f"Error generating thesis content: {e}")
            raise

    async def _generate_table_analysis(self, topic: str, table_data: dict, language: str) -> str:
        """Generate analysis text by looking at actual table data."""
        try:
            headers = table_data.get('headers', [])
            rows = table_data.get('rows', [])
            
            table_text = " | ".join(headers) + "\n"
            for row in rows:
                table_text += " | ".join(str(c) for c in row) + "\n"
            
            if language == "uz":
                prompt = f""""{topic}" mavzusidagi quyidagi jadvalni ko'rib chiq va 150-200 so'zli to'liq tahlil yoz.

Jadval:
{table_text}

Jadvalda nimalar ko'rsatilgan, qanday tendentsiyalar bor, qaysi ko'rsatkichlar muhim - bularni batafsil tahlil qil.

Faqat JSON formatda javob ber:
{{"analysis": "150-200 so'zli jadval tahlili..."}}"""
            elif language == "ru":
                prompt = f"""Проанализируй следующую таблицу по теме "{topic}" и напиши полный анализ на 150-200 слов.

Таблица:
{table_text}

Объясни что показывает таблица, какие тенденции видны, какие показатели важны.

Ответ только в JSON формате:
{{"analysis": "150-200 слов анализа таблицы..."}}"""
            else:
                prompt = f"""Analyze the following table about "{topic}" and write a comprehensive 150-200 word analysis.

Table:
{table_text}

Explain what the table shows, what trends are visible, which indicators are important.

Respond only in JSON format:
{{"analysis": "150-200 word table analysis..."}}"""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You must respond with valid JSON only."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=1000,
                temperature=0.5
            )
            
            content = response.strip()
            if content.startswith("```json"): content = content[7:]
            if content.startswith("```"): content = content[3:]
            if content.endswith("```"): content = content[:-3]
            
            result = self._parse_json_safely(content.strip())
            return result.get('analysis', '')
            
        except Exception as e:
            logger.error(f"Error generating table analysis: {e}")
            return f"Ushbu jadvalda {topic} mavzusiga oid asosiy ko'rsatkichlar va ularning tahlili keltirilgan."

    async def generate_presentation_table_data_old(self, topic: str, language: str) -> dict:
        """Generate 5-row 4-column table for presentation slides (no description)"""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusi bo'yicha 5 qatorli, 4 ustunli jadval tuz.

Jadval mavzuga to'liq mos bo'lsin. Har bir katak qisqa va mazmunli matn bilan to'ldirilsin (1-3 so'z).

Javobni quyidagi formatda ber:
USTUNLAR: Ustun1 | Ustun2 | Ustun3 | Ustun4
QATOR1: matn | matn | matn | matn
QATOR2: matn | matn | matn | matn
QATOR3: matn | matn | matn | matn
QATOR4: matn | matn | matn | matn
QATOR5: matn | matn | matn | matn"""
            elif language == "ru":
                prompt = f"""Составь таблицу из 5 строк и 4 столбцов по теме "{topic}".

Таблица должна соответствовать теме. Каждая ячейка заполнена кратким текстом (1-3 слова).

Ответ в формате:
СТОЛБЦЫ: Столбец1 | Столбец2 | Столбец3 | Столбец4
СТРОКА1: текст | текст | текст | текст
СТРОКА2: текст | текст | текст | текст
СТРОКА3: текст | текст | текст | текст
СТРОКА4: текст | текст | текст | текст
СТРОКА5: текст | текст | текст | текст"""

            else:
                prompt = f"""Create a 5-row, 4-column table for topic "{topic}".

Table must be relevant to the topic. Each cell filled with brief text (1-3 words).

Format:
COLUMNS: Column1 | Column2 | Column3 | Column4
ROW1: text | text | text | text
ROW2: text | text | text | text
ROW3: text | text | text | text
ROW4: text | text | text | text
ROW5: text | text | text | text"""

            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800,
                temperature=0.7
            )
            
            lines = response.strip().split('\n')
            headers = []
            rows = []
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                    
                if line.startswith('USTUNLAR:') or line.startswith('СТОЛБЦЫ:') or line.startswith('COLUMNS:'):
                    parts = line.split(':', 1)[1].strip()
                    headers = [h.strip() for h in parts.split('|')]
                elif line.startswith('QATOR') or line.startswith('СТРОКА') or line.startswith('ROW'):
                    parts = line.split(':', 1)[1].strip() if ':' in line else line
                    row = [c.strip() for c in parts.split('|')]
                    if len(row) >= 4:
                        rows.append(row[:4])
            
            if not headers or len(headers) < 4:
                headers = timeframe.year_headers(language)
            
            while len(rows) < 5:
                rows.append(["—", "—", "—", "—"])
            
            return {"headers": headers[:4], "rows": rows[:5]}
            
        except Exception as e:
            logger.error(f"Error generating presentation table data: {e}")
            return {
                "headers": timeframe.year_headers("uz"),
                "rows": [
                    ["Birinchi", "100", "120", "+20%"],
                    ["Ikkinchi", "50", "65", "+30%"],
                    ["Uchinchi", "200", "180", "-10%"],
                    ["To'rtinchi", "75", "90", "+20%"],
                    ["Beshinchi", "150", "175", "+17%"]
                ]
            }

    async def translate_topic(self, topic: str, target_language: str) -> str:
        """Translate topic to the target language using AI"""
        try:
            lang_names = {"uz": "Uzbek", "ru": "Russian", "en": "English"}
            target_name = lang_names.get(target_language, "Uzbek")
            response = await self._make_request(
                messages=[
                    {"role": "system", "content": f"You are a translator. Translate the given academic topic to {target_name}. Return only the translated text, nothing else."},
                    {"role": "user", "content": topic}
                ],
                max_tokens=200,
                temperature=0.3
            )
            translated = response.strip()
            if translated:
                logger.info(f"Topic translated to {target_language}: {translated}")
                return translated
            return topic
        except Exception as e:
            logger.error(f"Error translating topic: {e}")
            return topic

    @staticmethod
    def _scale_article_prompt(prompt: str, min_pages: int, max_pages: int):
        """Maqola bo'limlari so'z chegaralarini varoq soniga qarab o'zgartiradi.

        Qaytaradi: (yangi prompt, max_tokens). Annotatsiya (abstract) hajmi
        o'zgarmaydi — u har doim qisqa.
        """
        base_words = 1500   # promptdagi bo'limlar o'rtachasining yig'indisi
        pages = (float(min_pages) + float(max_pages)) / 2
        target = max(900.0, (pages - 0.5) * 330)
        factor = target / base_words

        pattern = re.compile(r"\((\d+)-(\d+) (so'z|слов|words)\)")

        def scale_line(line: str) -> str:
            if '"abstract"' in line:
                return line

            def swap(match):
                low = max(50, int(round(int(match.group(1)) * factor / 10.0)) * 10)
                high = max(low + 20, int(round(int(match.group(2)) * factor / 10.0)) * 10)
                return f"({low}-{high} {match.group(3)})"

            return pattern.sub(swap, line)

        scaled = "\n".join(scale_line(line) for line in prompt.split("\n"))
        tokens = int(min(16000, max(6000, target * 3.2 + 1800)))
        return scaled, tokens

    async def generate_article_content(self, topic: str, min_pages: int, max_pages: int, language: str) -> dict:
        """Generate a full IMRAD-structured academic article as JSON"""
        try:
            if language == "uz":
                prompt = f"""Sen tajribali akademik yozuvchisan. "{topic}" mavzusida {min_pages}-{max_pages} varoqlik ilmiy maqola yoz.

JADVAL BO'YICHA QOIDA: "table" maydonida mavzuga ENG MOS va ENG FOYDALI jadvalni o'zing belgilagancha yaratgin. Ustun soni, qator soni va sarlavhalar — hammasi erkin. Barcha kataklar haqiqiy, mazmunli ma'lumotlar bilan to'ldirilsin. Bo'sh yoki "..." qoldirma.

MUHIM: jadvalni matn ichiga "|" belgilari bilan yozma — u faqat "table" maydonida bo'lsin. Statistik raqam, iqtibos, so'rovnoma natijasi va "topilgan misollar soni"ni o'ylab topma; aniq bilmasang raqamsiz, umumiy yoz. Manbalar haqiqatan mavjud bo'lsin.

IMRAD tuzilmasiga qat'iy rioya qil. Faqat JSON formatda javob ber:

{{
  "title": "Maqola sarlavhasi",
  "abstract": "Annotatsiya (150-200 so'z): muammo, maqsad, metod, asosiy natija va xulosa.",
  "keywords": ["kalit so'z 1", "kalit so'z 2", "kalit so'z 3", "kalit so'z 4", "kalit so'z 5"],
  "introduction": "Kirish (200-300 so'z): mavzuning dolzarbligi, muammo ifodasi, tadqiqot maqsadi va vazifalari, tadqiqot ob'ekti va predmeti.",
  "literature_review": "Adabiyotlar sharhi (200-300 so'z): sohaga oid avvalgi tadqiqotlar tahlili, kamchiliklar va bo'shliqlar.",
  "methodology": "Metodologiya (150-200 so'z): tadqiqot usullari, ma'lumot to'plash usullari, tahlil metodlari.",
  "results_and_discussion": "Natijalar va muhokama (300-400 so'z): olingan natijalar, jadval tahlili, statistik ko'rsatkichlar va ularning izohlanishi.",
  "table": {{
    "headers": ["Ustun 1", "Ustun 2", "Ustun 3"],
    "rows": [
      ["Qator 1 ma'lumot", "ma'lumot", "ma'lumot"],
      ["Qator 2 ma'lumot", "ma'lumot", "ma'lumot"]
    ],
    "caption": "Jadval 1. {topic} bo'yicha tahlil"
  }},
  "conclusion": "Xulosa (150-200 so'z): tadqiqot natijalari xulosasi, ilmiy yangilik, muhim topilmalar.",
  "recommendations": "Amaliy takliflar (100-150 so'z): sohaga, davlat siyosatiga yoki keyingi tadqiqotlarga takliflar.",
  "references": [
    "1. Muallif A.B. Kitob nomi. — Toshkent: Nashriyot, {timeframe.current_year() - 4}. — 250 b.",
    "2. Muallif C.D. Maqola nomi // Jurnal nomi. — {timeframe.current_year() - 3}. — №2. — B. 45-62.",
    "3. Muallif E.F. Kitob. — M.: Nauka, {timeframe.current_year() - 5}. — 180 s.",
    "4. Author G.H. Article title // Journal. — {timeframe.current_year() - 3}. — Vol.5. — P. 12-28.",
    "5. Author I.J. Book title. — New York: Publisher, {timeframe.current_year() - 4}. — 320 p.",
    "6. Muallif K.L. Maqola // Jurnal. — {timeframe.current_year() - 2}. — №1. — B. 10-25.",
    "7. Author M.N. Research paper // Conference. — {timeframe.current_year() - 3}. — P. 5-15."
  ]
}}

Faqat JSON qaytargin, boshqa hech narsa yozma."""
            elif language == "ru":
                prompt = f"""Ты опытный академический писатель. Напиши научную статью по теме "{topic}" объёмом {min_pages}-{max_pages} страниц.

ПРАВИЛО ДЛЯ ТАБЛИЦЫ: В поле "table" создай НАИБОЛЕЕ ПОДХОДЯЩУЮ и ПОЛЕЗНУЮ таблицу для данной темы. Количество строк, столбцов и их заголовки выбираешь сам — никаких ограничений. Все ячейки должны быть заполнены реальными, содержательными данными. Не оставляй пустых или "..." значений.

ВАЖНО: не пиши таблицу в тексте через "|" — она только в поле "table". Не выдумывай статистику, цитаты, результаты опросов и «количество найденных примеров»; если не знаешь точно — пиши без цифр. Источники должны реально существовать.

Строго придерживайся структуры IMRAD. Отвечай только в формате JSON:

{{
  "title": "Заголовок статьи",
  "abstract": "Аннотация (150-200 слов): проблема, цель, метод, основные результаты и вывод.",
  "keywords": ["ключевое слово 1", "ключевое слово 2", "ключевое слово 3", "ключевое слово 4", "ключевое слово 5"],
  "introduction": "Введение (200-300 слов): актуальность темы, постановка проблемы, цель и задачи исследования, объект и предмет.",
  "literature_review": "Обзор литературы (200-300 слов): анализ предыдущих исследований, выявленные пробелы.",
  "methodology": "Методология (150-200 слов): методы исследования, сбор данных, методы анализа.",
  "results_and_discussion": "Результаты и обсуждение (300-400 слов): полученные результаты, анализ таблицы, статистические показатели.",
  "table": {{
    "headers": ["Столбец 1", "Столбец 2", "Столбец 3"],
    "rows": [
      ["Данные строки 1", "данные", "данные"],
      ["Данные строки 2", "данные", "данные"]
    ],
    "caption": "Таблица 1. Анализ по теме {topic}"
  }},
  "conclusion": "Заключение (150-200 слов): выводы, научная новизна, ключевые результаты.",
  "recommendations": "Практические рекомендации (100-150 слов): предложения для отрасли, государственной политики или будущих исследований.",
  "references": [
    "1. Автор А.Б. Название книги. — М.: Издательство, {timeframe.current_year() - 4}. — 250 с.",
    "2. Автор В.Г. Название статьи // Журнал. — {timeframe.current_year() - 3}. — №2. — С. 45-62.",
    "3. Author C.D. Book title. — New York: Publisher, {timeframe.current_year() - 5}. — 180 p.",
    "4. Автор Д.Е. Монография. — Ташкент: Наука, {timeframe.current_year() - 3}. — 300 с.",
    "5. Author E.F. Article // Journal. — {timeframe.current_year() - 3}. — Vol.5. — P. 12-28.",
    "6. Автор Ж.З. Статья // Сборник. — {timeframe.current_year() - 2}. — С. 10-25.",
    "7. Author G.H. Research. — London: Press, {timeframe.current_year() - 4}. — P. 5-15."
  ]
}}

Верни только JSON, ничего больше."""
            else:
                prompt = f"""You are an experienced academic writer. Write a scientific article on the topic "{topic}" of {min_pages}-{max_pages} pages.

TABLE RULE: In the "table" field, create the MOST APPROPRIATE and INFORMATIVE table for this topic. You freely choose the number of columns, rows, and headers — no constraints. Fill every cell with real, meaningful data. Do not leave empty or "..." values.

IMPORTANT: never write a table inside the text with "|" characters — it belongs only in the "table" field. Do not invent statistics, quotations, survey results or a "number of examples found"; if you do not know a figure, write without numbers. Sources must really exist.

Strictly follow the IMRAD structure. Respond only in JSON format:

{{
  "title": "Article title",
  "abstract": "Abstract (150-200 words): problem, objective, method, main results, and conclusion.",
  "keywords": ["keyword 1", "keyword 2", "keyword 3", "keyword 4", "keyword 5"],
  "introduction": "Introduction (200-300 words): topic relevance, problem statement, research objectives, object and subject of study.",
  "literature_review": "Literature Review (200-300 words): analysis of prior research, identified gaps.",
  "methodology": "Methodology (150-200 words): research methods, data collection, analysis methods.",
  "results_and_discussion": "Results and Discussion (300-400 words): findings, table analysis, statistical indicators and their interpretation.",
  "table": {{
    "headers": ["Column 1", "Column 2", "Column 3"],
    "rows": [
      ["Row 1 data", "data", "data"],
      ["Row 2 data", "data", "data"]
    ],
    "caption": "Table 1. Analysis of {topic}"
  }},
  "conclusion": "Conclusion (150-200 words): summary of findings, scientific novelty, key results.",
  "recommendations": "Practical Recommendations (100-150 words): suggestions for industry, policy, or future research.",
  "references": [
    "1. Author A.B. Book title. — New York: Publisher, {timeframe.current_year() - 4}. — 250 p.",
    "2. Author C.D. Article title // Journal. — {timeframe.current_year() - 3}. — Vol.3, №2. — P. 45-62.",
    "3. Author E.F. Monograph. — London: Press, {timeframe.current_year() - 5}. — 180 p.",
    "4. Author G.H. Research paper // Conference. — {timeframe.current_year() - 3}. — P. 5-15.",
    "5. Author I.J. Book. — Chicago: Publisher, {timeframe.current_year() - 4}. — 320 p.",
    "6. Author K.L. Article // Journal. — {timeframe.current_year() - 2}. — Vol.6. — P. 10-25.",
    "7. Author M.N. Study. — Boston: Academic, {timeframe.current_year() - 3}. — P. 33-48."
  ]
}}

Return only JSON, nothing else."""

            # Bo'lim hajmlari (so'z) buyurtma qilingan varoqqa moslanadi. Ilgari
            # ular qat'iy edi (jami ~1500 so'z): 7-10 varoq so'ralsa ham ~4 bet
            # chiqardi. Bir bet ~330 so'z (TNR 14, 1,5 interval); sarlavha,
            # annotatsiya, jadval va adabiyotlar ~0,5 bet oladi.
            prompt, token_budget = self._scale_article_prompt(prompt, min_pages, max_pages)

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "You are an academic writer. Respond with valid JSON only. No markdown, no extra text."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=token_budget,
                temperature=0.7
            )

            content = response.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

            result = self._parse_json_safely(content)

            required = ["title", "abstract", "keywords", "introduction", "literature_review",
                        "methodology", "results_and_discussion", "table", "conclusion", "references"]
            for key in required:
                if key not in result:
                    result[key] = "" if key != "keywords" else []
                    if key == "table":
                        result[key] = {"headers": [], "rows": [], "caption": ""}
                    if key == "references":
                        result[key] = []

            logger.info(f"Article content generated for topic: {topic}")
            return result

        except Exception as e:
            logger.error(f"Error generating article content: {e}")

    async def generate_mahsus_ishlanma_content(self, topic: str, step_count: int, language: str) -> dict:
        """Generate content for mahsus ishlanma (special project) document."""
        try:
            if language == "uz":
                prompt = f""""{topic}" mavzusida mahsus ishlanma uchun mazmun yarat.

Quyidagi bo'limlar uchun matn yoz:
1. maqsad: Ishdan maqsad (2-3 jumlada)
2. tushunchalar: Mavzu bo'yicha qisqacha tushunchalar (3-5 jumlada)
3. amaliy_qadamlar: {step_count} ta amaliy qadam (har biri title va tavsif bilan, tavsif 3-5 jumlada)
4. xulosa: Xulosa (2-3 jumlada)
5. adabiyotlar: 5 ta foydalanilgan adabiyot ro'yxati

JSON formatida:
{{
  "maqsad": "...",
  "tushunchalar": "...",
  "amaliy_qadamlar": [
    {{"qadam_nomi": "Qadam 1 nomi", "qadam_tavsifi": "Qadam tavsifi..."}},
    ...
  ],
  "xulosa": "...",
  "adabiyotlar": ["1. ...", "2. ...", ...]
}}"""
            elif language == "ru":
                prompt = f"""Создай содержание для специальной разработки на тему "{topic}".

Напиши текст для следующих разделов:
1. maqsad: Цель работы (2-3 предложения)
2. tushunchalar: Краткие понятия по теме (3-5 предложений)
3. amaliy_qadamlar: {step_count} практических шагов (каждый с названием и описанием, 3-5 предложений)
4. xulosa: Заключение (2-3 предложения)
5. adabiyotlar: 5 использованных источников

В JSON формате:
{{
  "maqsad": "...",
  "tushunchalar": "...",
  "amaliy_qadamlar": [
    {{"qadam_nomi": "Шаг 1", "qadam_tavsifi": "Описание..."}},
    ...
  ],
  "xulosa": "...",
  "adabiyotlar": ["1. ...", "2. ...", ...]
}}"""
            else:
                prompt = f"""Create content for a special project on the topic "{topic}".

Write text for the following sections:
1. maqsad: Purpose of the work (2-3 sentences)
2. tushunchalar: Brief concepts on the topic (3-5 sentences)
3. amaliy_qadamlar: {step_count} practical steps (each with title and description, 3-5 sentences)
4. xulosa: Conclusion (2-3 sentences)
5. adabiyotlar: 5 references used

In JSON format:
{{
  "maqsad": "...",
  "tushunchalar": "...",
  "amaliy_qadamlar": [
    {{"qadam_nomi": "Step 1", "qadam_tavsifi": "Description..."}},
    ...
  ],
  "xulosa": "...",
  "adabiyotlar": ["1. ...", "2. ...", ...]
}}"""

            response = await self._make_request(
                messages=[
                    {"role": "system", "content": "Respond with valid JSON only. No markdown, no extra text."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=4000,
                temperature=0.7
            )

            content_str = response.strip()
            if content_str.startswith("```json"):
                content_str = content_str[7:]
            if content_str.startswith("```"):
                content_str = content_str[3:]
            if content_str.endswith("```"):
                content_str = content_str[:-3]

            data = json.loads(content_str.strip())
            return data

        except Exception as e:
            logger.error(f"Error generating mahsus ishlanma content: {e}")
            raise

    async def generate_section_formulas(self, section_title: str, topic: str, lang: str) -> dict:
        """Generate formulas, explanations and a practical example for a document section."""
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")
        prompt = (
            f"You are an academic assistant. Generate mathematical/scientific formulas SPECIFICALLY for the section "
            f'"{section_title}" of a document about "{topic}".\n'
            f"IMPORTANT: These formulas must be UNIQUE and SPECIFIC to THIS section only. "
            f"Do NOT use generic or universal formulas that could appear in any section. "
            f"Each formula must directly relate to '{section_title}' — not to the general topic.\n"
            f"Respond ONLY in {lang_name} language.\n"
            f"Return a JSON object with this exact structure:\n"
            f'{{"formulas": [{{"name": "Formula nomi", "formula": "F = ma", "latex": "F = ma", "explanation": "Qisqa izoh"}}], '
            f'"example": {{"task": "Masala matni (berilganlar va topilsin)", '
            f'"steps": [{{"text": "Berilganlar: ..."}}, {{"latex": "\\\\omega = \\\\frac{{2\\\\pi n}}{{60}}"}}, {{"text": "Natija: ..."}}]}}}}\n'
            f"Provide 1-3 relevant formulas. Keep explanations short (1-2 sentences each).\n"
            f"The 'latex' field in formulas AND in example steps must be valid LaTeX math (without $ delimiters).\n"
            f"Example: '\\\\frac{{8\\\\pi G}}{{c^4}}' for fractions, 'x^{{2}}' for superscripts, '\\\\sqrt{{x}}' for roots.\n"
            f"CRITICAL RULES for example steps:\n"
            f"- Use {{\"text\": \"...\"}} ONLY for plain language sentences (e.g. 'Berilganlar: n=50', 'Natija: 0.75').\n"
            f"- Use {{\"latex\": \"...\"}} for ALL lines containing math symbols (=, \\\\frac, \\\\sqrt, ^, _, \\\\times, etc.).\n"
            f"- NEVER put backslashes or LaTeX commands inside a 'text' field.\n"
            f"- In 'latex' fields do NOT use \\\\text{{...}} with non-Latin characters; use variable names only."
        )
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1200,
                temperature=0.7,
            )
            content_str = response.strip()
            for prefix in ("```json", "```"):
                if content_str.startswith(prefix):
                    content_str = content_str[len(prefix):]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            return json.loads(_escape_latex_in_json(content_str.strip()))
        except Exception as e:
            logger.error(f"Error generating formulas for '{section_title}': {e}")
            return {"formulas": [], "example": {"task": "", "solution": ""}}

    async def plan_document_visuals(self, topic: str, outline: list, language: str,
                                    charts: int = 3, formulas: int = 2,
                                    tables: int = 2) -> list:
        """Qaysi bo'limga diagramma, jadval yoki formula kerakligini AI hal qiladi.

        Ilgari diagramma qat'iy sikl bo'yicha qo'yilardi va mavzuga aloqasi
        bo'lmasligi mumkin edi. Bu yerda model butun rejani ko'rib, o'zi
        tanlaydi: qaysi bo'limda raqam ko'rsatish mantiqiy, qaysinisida
        jadval, qaysinisida hisob formulasi joyida.

        `outline` — [(raqam, sarlavha), ...]. Qaytadigan har bir yozuvda
        `subsection`, `kind` ("chart"/"table"/"formula") va izoh matni bor;
        izohsiz yozuv rad etiladi, chunki tushuntirilmagan diagramma
        himoyada savol tug'diradi.
        """
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(language, "o'zbek")
        listing = "\n".join(f"{number} {title}" for number, title in outline)
        types = ", ".join(DOC_CHART_TYPES)
        # Namunadagi yillar ham bugungi sanadan olinadi, aks holda model
        # ularni ko'chirib, eskirgan jadval yasaydi.
        first_column = "Ko'rsatkich"
        table_headers = json.dumps(
            [first_column] + [str(year) for year in timeframe.history_years(2)],
            ensure_ascii=False)

        prompt = (
            f'Ish mavzusi: "{topic}"\n\n'
            f"Bo'limlar:\n{listing}\n\n"
            f"Shu ro'yxatdan {charts} ta bo'limga diagramma, {tables} ta "
            f"bo'limga jadval va {formulas} ta bo'limga hisob formulasi "
            f"tanlang. Faqat raqam yoki qiyoslash bilan ko'rsatish MANTIQIY "
            f"bo'lgan bo'limni tanlang — sof nazariy bo'limga diagramma "
            f"qo'ymang. Bitta bo'limga bittadan ortiq element bermang.\n\n"
            f"MUHIM — HAQIQIY MA'LUMOT: diagramma va jadvaldagi har bir son "
            f"HAQIQIY, tekshirib bo'ladigan ma'lumot bo'lishi shart (rasmiy "
            f"statistika, sanab bo'ladigan miqdor: yillar, nashr soni, hajm...). "
            f"Adabiyot, falsafa, tarix, til, huquq kabi nazariy yoki gumanitar "
            f"mavzuda o'lchab bo'lmaydigan narsani raqamlashtirish MAN ETILADI: "
            f"\"rivojlanish darajasi\", \"ahamiyat balli\", \"nisbiy o'zgarish "
            f"(taxminiy)\", foiz bilan \"ta'sir kuchi\" kabilar o'ylab topilgan "
            f"bo'ladi. Bunday mavzuda DIAGRAMMA TANLAMANG — jadval tanlang: "
            f"matnli qiyoslash (davr / vakil / asosiy g'oya / asar). "
            f"Diagramma tanlasangiz, 'basis' maydoniga ma'lumot qaysi real "
            f"manbaga tayanishini yozing; ishonchingiz komil bo'lmasa diagramma "
            f"o'rniga jadval bering. Hech narsa mos kelmasa, kamroq element "
            f"qaytaring yoki bo'sh ro'yxat bering — majburan to'ldirmang.\n"
            f"Diagramma turlari: {types}. Kamida 3 ta kategoriya bering.\n"
            f"Jadvalda 3-4 ta ustun va 4-6 ta qator bo'lsin; ustun "
            f"sarlavhalari mavzudan kelib chiqsin. Nazariy mavzuda jadval "
            f"kataklari raqam emas, qisqa matn bo'lsin.\n"
            f"Formulada latex dollarsiz yoziladi.\n"
            f"Har bir elementda 'explanation' — diagramma, jadval yoki "
            f"formula ostiga tushadigan IZOH. U 3-5 ta to'liq gapdan iborat "
            f"bo'lsin va quyidagilarni o'z ichiga olsin: nima ko'rsatilgan, "
            f"raqamlar qanday o'zgargan yoki qatorlar nimani qiyoslaydi, "
            f"buning sababi nimada va undan qanday xulosa kelib chiqadi. "
            f"Bir gapli quruq izoh YOZMANG.\n"
            f"Barcha matnlar {lang_name} tilida.\n\n"
            f"Faqat JSON qaytaring:\n"
            f'{{"visuals": [\n'
            f'  {{"subsection": "1.2", "kind": "chart", "chart_type": "line", '
            f'"title": "Diagramma nomi", "x_label": "Yil", "y_label": "%", '
            f'"categories": {json.dumps([str(y) for y in timeframe.history_years(3)], ensure_ascii=False)}, '
            f'"series": [{{"name": "Ko\'rsatkich", "values": [9.1, 8.7, 8.2]}}], '
            f'"basis": "Real manba nomi", '
            f'"explanation": "Izoh"}},\n'
            f'  {{"subsection": "1.3", "kind": "table", "title": "Jadval nomi", '
            f'"headers": {table_headers}, '
            f'"rows": [["Band aholi, ming kishi", "13 900", "14 260"]], '
            f'"explanation": "Uch-besh gaplik izoh"}},\n'
            f'  {{"subsection": "2.1", "kind": "formula", "name": "Formula nomi", '
            f'"latex": "E = \\\\frac{{P}}{{Z}} \\\\times 100", '
            f'"given": ["P — sof foyda"], "result": "E = 24,5%", '
            f'"explanation": "Izoh"}}\n'
            f"]}}"
        )

        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=3600,
                temperature=0.5,
            )
            content_str = response.strip()
            for prefix in ("```json", "```"):
                if content_str.startswith(prefix):
                    content_str = content_str[len(prefix):]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            data = json.loads(content_str.strip())
        except Exception as e:
            logger.error(f"Vizual reja olinmadi: {e}")
            return []

        wanted = {str(number) for number, _title in outline}
        seen = set()
        plan = []
        for item in (data.get("visuals") or []):
            if not isinstance(item, dict):
                continue
            number = str(item.get("subsection") or "").strip()
            kind = str(item.get("kind") or "").strip().lower()
            # Izohsiz diagramma mijozga hech narsa tushuntirmaydi.
            if (number not in wanted or number in seen
                    or kind not in ("chart", "table", "formula")
                    or not str(item.get("explanation") or "").strip()):
                continue
            if kind == "formula" and not str(item.get("latex") or "").strip():
                continue
            if kind == "table" and not (item.get("headers") and item.get("rows")):
                continue
            if kind == "chart" and not _chart_is_grounded(item):
                logger.info("Diagramma rad etildi (manbasiz yoki o'ylab topilgan): %s", item.get("title"))
                continue
            seen.add(number)
            plan.append(item)
        return plan

    async def generate_structure_scheme(self, section_title: str, topic: str, lang: str) -> dict:
        """Bo'lim uchun tuzilma sxemasining bloklar ierarxiyasini so'raydi.

        Sxemaning o'zi kod bilan chiziladi (charts.structure_scheme), shuning
        uchun bu yerdan faqat qisqa yozuvlar kerak: rasm ichidagi matn
        uzun bo'lsa, kataklarga sig'maydi.
        """
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")
        prompt = (
            f"Describe the structure of \"{section_title}\" (part of a document about "
            f"\"{topic}\") as blocks for a diagram.\n\n"
            f'First decide what SHAPE this subject really has and put it in "kind":\n'
            f"  hierarchy  — a whole that divides into parts and sub-parts\n"
            f"  components — parts that make up one thing, no ordering between them\n"
            f"  process    — stages that follow one another from start to finish\n"
            f"  cycle      — stages that repeat, the last one leading back to the first\n"
            f"  levels     — layers built on top of one another, base to top\n"
            f"Choose by the subject itself, not by habit: a method has stages, a "
            f"system has components, a management model has levels.\n\n"
            f'"root" is the whole system, process or model. "branches" are its 3-5 '
            f"main parts — for a process or cycle they are the stages IN ORDER, for "
            f"levels they go from the top layer down. Each branch has 2-3 concrete "
            f"components under it.\n"
            f"Every label must be 1-3 words — they are drawn inside small boxes.\n"
            f"The parts must be specific to this subject, not generic headings.\n"
            f"Write all labels in {lang_name}.\n"
            f"Return JSON only:\n"
            f'{{"kind": "process", "root": "Tizim nomi", '
            f'"branches": [{{"name": "Qism", "items": ["Element", "Element"]}}]}}'
        )
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.5,
            )
            content_str = response.strip()
            for prefix in ("```json", "```"):
                if content_str.startswith(prefix):
                    content_str = content_str[len(prefix):]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            data = json.loads(content_str.strip())
            return data if isinstance(data, dict) else {}
        except Exception as e:
            logger.error(f"Error generating structure scheme for '{section_title}': {e}")
            return {}

    async def generate_section_statistics(self, section_title: str, topic: str, lang: str) -> str:
        """Generate 2-3 statistics/facts for a document section."""
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")
        prompt = (
            f'Write 2-3 specific statistical facts or research findings about "{section_title}" '
            f'in the context of "{topic}". '
            f"Respond ONLY in {lang_name} language. "
            f"Output ONLY the bullet points — no introduction, no title, no preamble. "
            f"Each fact on its own line starting with '• '. "
            f"Each bullet must be SHORT — max 15 words. Include numbers or percentages. Max 3 bullets total."
        )
        try:
            return await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.4,
            )
        except Exception as e:
            logger.error(f"Error generating statistics for '{section_title}': {e}")
            return ""

    async def generate_comparison_table(self, section_title: str, topic: str, lang: str) -> dict:
        """Generate a 4-column comparison table for a document section."""
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")
        prompt = (
            f"Create a 4-column comparison/summary table for the section \"{section_title}\" "
            f'about "{topic}". Respond in {lang_name}.\n'
            f"The table must fit on half an A4 page. "
            f"Headers: 1-3 words each. Cell values: 1-2 short sentences max (10-20 words). "
            f"No lengthy paragraphs — keep each cell concise and informative.\n"
            f"Return ONLY JSON: "
            f'{{"headers": ["Col1","Col2","Col3","Col4"], "rows": [["a","b","c","d"], ...]}}\n'
            f"Provide exactly 4 header columns and exactly 3 data rows."
        )
        # Limit kichik bo'lsa (800) "o'ylaydigan" modellarda JSON kesilardi.
        for attempt in range(2):
            try:
                response = await self._make_request(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=2500,
                    temperature=0.3,
                )
                table = _clean_table(self._parse_json_safely(_strip_fence(response)),
                                     max_cols=4, max_rows=3, min_rows=2)
                if table:
                    return table
            except Exception as e:
                logger.warning(f"Comparison table attempt {attempt + 1} failed "
                               f"for '{section_title}': {e}")
        logger.error(f"Comparison table not generated for '{section_title}'")
        return {}

    async def generate_glossary(self, topic: str, lang: str) -> list:
        """Generate a glossary of 8-12 key terms for a document topic."""
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")
        prompt = (
            f'Generate a glossary of 8-10 key academic terms for the topic "{topic}". '
            f"Respond in {lang_name}.\n"
            f'Return ONLY JSON array: [{{"term": "Atama", "definition": "Ta\'rif"}}]'
        )
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=700,
                temperature=0.3,
            )
            content_str = response.strip()
            for prefix in ("```json", "```"):
                if content_str.startswith(prefix):
                    content_str = content_str[len(prefix):]
            if content_str.endswith("```"):
                content_str = content_str[:-3]
            return json.loads(content_str.strip())
        except Exception as e:
            logger.error(f"Error generating glossary for '{topic}': {e}")
            return []


    async def describe_image_file(self, image_path: str, section_title: str, topic: str,
                                  lang: str) -> str:
        """Rasm ostidagi izohni rasmning O'ZIGA qarab yozadi (vision modeli).

        Ilgari izoh rasmni ko'rmasdan, faqat sarlavhadan yozilardi va unda rasmda
        yo'q narsalar ("monastirda kitob ko'chirayotgan olimlar") tasvirlanardi.
        Vision ishlamasa bo'sh qaytadi: chaqiruvchi oddiy izohga o'tadi.
        """
        try:
            import base64

            with open(image_path, "rb") as handle:
                encoded = base64.b64encode(handle.read()).decode("utf-8")
            mime = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"
            task = {
                "ru": (f'Раздел: "{section_title}" (тема работы: "{topic}"). Посмотрите на изображение и напишите '
                       "3-5 полных предложений на русском: сначала ТОЧНО что на нём видно (предметы, обстановка), "
                       "затем осторожно свяжите это с темой раздела. Не упоминайте то, чего на изображении нет. "
                       "Только сплошной текст, без списков и markdown."),
                "en": (f'Section: "{section_title}" (work topic: "{topic}"). Look at the image and write 3-5 '
                       "complete English sentences: first EXACTLY what is visible (objects, setting), then carefully "
                       "connect it to the section's subject. Do not mention anything that is not in the image. "
                       "Continuous prose only, no lists or markdown."),
            }.get(lang, (f'Bo\'lim: "{section_title}" (ish mavzusi: "{topic}"). Rasmga qarab o\'zbek tilida 3-5 ta to\'liq '
                         "gap yozing: avval rasmda ANIQ nima ko'ringani (buyumlar, muhit), so'ng buni bo'lim mavzusi bilan "
                         "ehtiyotkorlik bilan bog'lang. Rasmda yo'q narsani tilga olmang. Faqat yaxlit matn, ro'yxatsiz va markdownsiz."))
            response = await self.client.chat.completions.create(
                model="openai/gpt-4o-mini",
                messages=[{"role": "user", "content": [
                    {"type": "text", "text": task},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                ]}],
                max_tokens=450, temperature=0.4)
            text = clean_text(((response.choices[0].message.content) or "").strip())
            return text if len(text.split()) >= 15 else ""
        except Exception as exc:
            logger.warning(f"Rasm izohi rasmga qarab olinmadi: {exc}")
            return ""

    async def describe_visual(self, kind: str, section_title: str, topic: str,
                              lang: str) -> str:
        """Rasm, jadval yoki sxema ostiga tushadigan 3-5 gaplik izoh.

        Ilgari ular oldidan bitta ulovchi gap turar, ostida esa hech
        narsa bo'lmasdi: o'quvchi rasmga qarab, nega u shu yerda
        turganini bilmay qolardi.
        """
        subject = {
            "image": {
                "uz": "bo'lim mavzusiga oid rasm",
                "ru": "изображение по теме раздела",
                "en": "an image related to the section",
            },
            "scheme": {
                "uz": "mavzuning tuzilma sxemasi",
                "ru": "структурная схема темы",
                "en": "a structure diagram of the topic",
            },
            "table": {
                "uz": "bo'limdagi ma'lumotlarni qiyoslovchi jadval",
                "ru": "таблица, сравнивающая данные раздела",
                "en": "a table comparing the section's data",
            },
        }.get(kind, {}).get(lang if lang in ("uz", "ru", "en") else "uz", "")

        if lang == "ru":
            prompt = (
                f'Раздел: "{section_title}" (тема работы: "{topic}").\n'
                f"Под ним помещено: {subject}.\n\n"
                "Напишите пояснение из 3-5 полных предложений: что именно "
                "показано, на что следует обратить внимание, чем это "
                "объясняется и какой вывод из этого следует. Только сплошной "
                "текст, без заголовков, списков и markdown."
            )
        elif lang == "en":
            prompt = (
                f'Section: "{section_title}" (work topic: "{topic}").\n'
                f"Placed underneath it: {subject}.\n\n"
                "Write an explanation of 3-5 complete sentences: what exactly "
                "is shown, what the reader should notice, what explains it and "
                "what conclusion follows. Continuous prose only, no headings, "
                "no lists, no markdown."
            )
        else:
            prompt = (
                f'Bo\'lim: "{section_title}" (ish mavzusi: "{topic}").\n'
                f"Uning ostida: {subject}.\n\n"
                "Shunga 3-5 ta to'liq gapdan iborat izoh yozing: aynan nima "
                "ko'rsatilgan, nimaga e'tibor berish kerak, buning sababi "
                "nimada va undan qanday xulosa kelib chiqadi. Faqat yaxlit "
                "matn — sarlavhasiz, ro'yxatsiz, markdownsiz."
            )

        if kind == "image":
            prompt += {
                "ru": "\n\nВы САМО изображение не видите: не описывайте конкретные предметы, людей или сцены на нём. "
                      "Напишите, чему оно служит иллюстрацией и почему уместно в этом разделе.",
                "en": "\n\nYou cannot see the image itself: do not describe specific objects, people or scenes in it. "
                      "Write what it illustrates and why it fits this section.",
            }.get(lang, "\n\nRasmning O'ZINI ko'rmayapsiz: undagi aniq narsalarni (odam, bino, kitob, sahna) tasvirlamang. "
                        "Faqat u nimaning tasviri ekanini va nega shu bo'limda turganini yozing.")
        try:
            response = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=400, temperature=0.7)
            return clean_text(response.strip())
        except Exception as exc:
            logger.warning(f"Vizual izohi olinmadi ({kind}): {exc}")
            return ""

    async def generate_bridge_sentence(
        self,
        block_type: str,
        section_title: str,
        topic: str,
        lang: str,
    ) -> str:
        """Generate a single varied transitional sentence connecting document blocks.

        block_type values: before_image1, before_image2, before_scheme,
                           before_formulas, before_table, before_statistics
        """
        lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
        lang_name = lang_map.get(lang, "o'zbek")

        block_desc = {
            "before_image1": (
                "a realistic documentary photograph of the real equipment, materials or "
                "workplace connected with the section"
            ),
            "before_scheme": (
                "a structure diagram showing the main parts of the subject and how they "
                "connect to each other"
            ),
            "before_image2": (
                "a realistic scene image showing people working with or applying the concepts "
                "of the section (scientists, economists, engineers, etc.)"
            ),
            "before_formulas": (
                "mathematical or scientific formulas relevant to the section"
            ),
            "before_table": (
                "a comparison table summarizing key indicators of the section"
            ),
            "before_statistics": (
                "statistical facts and research data related to the section"
            ),
        }.get(block_type, "the following content")

        prompt = (
            f"You are an academic writer. Write ONE short transitional sentence in {lang_name} "
            f"that naturally leads from the body text of the section \"{section_title}\" "
            f"(topic: \"{topic}\") to {block_desc}.\n"
            f"Requirements:\n"
            f"- Exactly 1 sentence, max 20 words\n"
            f"- Must vary in wording — do not use cliché openings like 'Quyida keltirilgan' or 'Следующее'\n"
            f"- Must feel like a natural continuation of academic text\n"
            f"- End with a colon (:)\n"
            f"Output ONLY the sentence. No quotes, no explanation."
        )
        try:
            result = await self._make_request(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=60,
                temperature=0.9,
            )
            sentence = result.strip().strip('"').strip("'")
            if not sentence.endswith(":"):
                sentence = sentence.rstrip(".") + ":"
            return sentence
        except Exception as e:
            logger.error(f"Error generating bridge sentence ({block_type}): {e}")
            fallbacks = {
                "uz": {
                    "before_image1": f"\"{section_title}\" bo'limiga oid amaliy ko'rinish:",
                    "before_scheme": f"\"{section_title}\" ning tuzilishi quyidagi sxemada ko'rsatilgan:",
                    "before_image2": f"Ushbu tushunchalar amaliyotda quyidagicha namoyon bo'ladi:",
                    "before_formulas": f"\"{section_title}\" bo'limiga xos asosiy formulalar:",
                    "before_table": f"Asosiy ko'rsatkichlarni quyidagi jadval orqali taqqoslash mumkin:",
                    "before_statistics": f"Mavzuning dolzarbligini quyidagi raqamlar tasdiqlaydi:",
                },
                "ru": {
                    "before_image1": f"Практический вид раздела «{section_title}»:",
                    "before_scheme": f"Структура раздела «{section_title}» показана на схеме ниже:",
                    "before_image2": "Практическое применение данных концепций выглядит следующим образом:",
                    "before_formulas": f"Ключевые формулы, характерные для раздела «{section_title}»:",
                    "before_table": "Сравнение основных показателей представлено в таблице ниже:",
                    "before_statistics": "Актуальность темы подтверждается следующими данными:",
                },
                "en": {
                    "before_image1": f"A practical view of \"{section_title}\" is shown below:",
                    "before_scheme": f"The structure of \"{section_title}\" is shown in the scheme below:",
                    "before_image2": "The practical application of these concepts is illustrated here:",
                    "before_formulas": f"The key formulas specific to \"{section_title}\" are presented below:",
                    "before_table": "The following table compares the main indicators:",
                    "before_statistics": "The following data confirms the relevance of this topic:",
                },
            }
            return fallbacks.get(lang, fallbacks["uz"]).get(block_type, ":")


# Qozoq tili ("kk"): metodlar ichkarida ruscha yo'l bilan ishlaydi (kazakh_doc.py).
kazakh_doc.wrap_class(AIService, skip=("_make_request", "_get_current_model_id"))


# AI nazorati: qaysi xizmat qaysi modelda ishlagani. Kirish metodi chaqirilganda xizmat nomi
# o'rnatiladi; ichki chaqiruvlar (jadval, formula, sxema) va ular ochgan vazifalar shu nomni oladi.
_SERVICE_OF = {
    "generate_presentation_content": "Oddiy taqdimot",
    "generate_presentation_in_batches": "Oddiy taqdimot",
    "generate_presentation_with_manual_titles": "Oddiy taqdimot",
    "generate_slide_titles": "Oddiy taqdimot",
    "plan_independent_work": "Mustaqil ish",
    "generate_independent_work_from_plan": "Mustaqil ish",
    "generate_course_work_content": "Kurs ishi",
    "generate_diploma_work_content": "Diplom ishi",
    "generate_dissertation_content": "Dissertatsiya",
    "generate_graduation_work_content": "Bitiruv ishi",
    "generate_thesis_content": "Tezis",
    "generate_article_content": "Maqola",
    "generate_mahsus_ishlanma_content": "Maxsus ishlanma",
    "translate_topic": "Mavzu tarjimasi",
}
_DOCUMENT_SERVICE = {"referat": "Referat", "independent_work": "Mustaqil ish"}


def _track_service(func, service):
    @functools.wraps(func)
    async def wrapper(self, *args, **kwargs):
        from services import ai_usage

        name = service
        if name is None:            # generate_document_content: hujjat turi 3-argument
            kind = kwargs.get("document_type", args[2] if len(args) > 2 else "")
            name = _DOCUMENT_SERVICE.get(kind) or str(kind or "Hujjat").replace("_", " ").capitalize()
        with ai_usage.where(name):
            return await func(self, *args, **kwargs)
    return wrapper


for _name, _service in {**_SERVICE_OF, "generate_document_content": None}.items():
    setattr(AIService, _name, _track_service(getattr(AIService, _name), _service))


_ai_service_instance: "AIService | None" = None


def get_ai_service() -> "AIService":
    """Return the shared AIService singleton (creates once, reuses forever)."""
    global _ai_service_instance
    if _ai_service_instance is None:
        _ai_service_instance = AIService()
        logger.info("AIService singleton created")
    return _ai_service_instance


async def generate_test_questions(topic: str, count: int, language: str) -> list:
    """Generate multiple-choice test questions via AI.

    Returns a list of dicts:
      {"question": str, "options": [A, B, C, D], "correct_index": int, "explanation": str}
    """
    service = get_ai_service()
    lang_map = {"uz": "o'zbek", "ru": "русский", "en": "English"}
    lang_name = lang_map.get(language, "o'zbek")
    prompt = (
        f"You are an expert teacher. Generate {count} multiple-choice test questions about \"{topic}\".\n"
        f"Respond ONLY in {lang_name} language.\n"
        f"Each question must have exactly 4 options and one correct answer.\n"
        f"Return ONLY a valid JSON array (no markdown, no explanation):\n"
        f'[{{"question":"Savol matni?","options":["A variant","B variant","C variant","D variant"],'
        f'"correct_index":0,"explanation":"Qisqa izoh"}}]\n'
        f"correct_index is 0-based (0=A, 1=B, 2=C, 3=D).\n"
        f"Make questions diverse and cover different aspects of the topic."
    )
    try:
        response = await service._make_request(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=min(200 * count, 4000),
            temperature=0.7,
        )
        content = response.strip()
        for prefix in ("```json", "```"):
            if content.startswith(prefix):
                content = content[len(prefix):]
        if content.endswith("```"):
            content = content[:-3]
        questions = json.loads(content.strip())
        if isinstance(questions, list):
            return questions[:count]
        return []
    except Exception as e:
        logger.error(f"Error generating test questions for '{topic}': {e}")
        return []


async def generate_test_questions_from_source(source_text: str, count: int, language: str) -> list:
    """Turn a selected range of existing tests into Telegram quiz questions."""
    service = get_ai_service()
    lang_name = {"uz": "o'zbek", "ru": "русский", "en": "English"}.get(language, "o'zbek")
    prompt = (
        f"You are an expert teacher. Convert the following {count} existing test questions into quiz questions.\n"
        f"Respond ONLY in {lang_name} language. Preserve the meaning and facts from the source; do not invent "
        "answers that are not supported by it. Each question must have exactly 4 options and one correct answer.\n"
        "Return ONLY a valid JSON array (no markdown, no explanation) with exactly this structure:\n"
        '[{"question":"Savol matni?","options":["A variant","B variant","C variant","D variant"],'
        '"correct_index":0,"explanation":"Qisqa izoh"}]\n'
        "correct_index is 0-based (0=A, 1=B, 2=C, 3=D).\n\n"
        "SOURCE TESTS:\n"
        f"{source_text[:180000]}"
    )
    try:
        response = await service._make_request(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=8192,
            temperature=0.25,
            model_id="google/gemini-2.5-flash-lite",
        )
        content = response.strip()
        for prefix in ("```json", "```"):
            if content.startswith(prefix):
                content = content[len(prefix):]
        if content.endswith("```"):
            content = content[:-3]
        questions = json.loads(content.strip())
        if isinstance(questions, list):
            valid = []
            for question in questions:
                if not isinstance(question, dict):
                    continue
                options = question.get("options", [])
                correct_index = question.get("correct_index", -1)
                if question.get("question") and len(options) == 4 and isinstance(correct_index, int) and 0 <= correct_index < 4:
                    valid.append(question)
            return valid[:count]
        return []
    except Exception as e:
        logger.error(f"Error converting uploaded tests: {e}")
        return []


# Qozoq tili: test savollari ham qozoqcha yoziladi (kazakh_doc.py).
generate_test_questions = kazakh_doc.aware(generate_test_questions)
generate_test_questions_from_source = kazakh_doc.aware(generate_test_questions_from_source)


async def close_ai_service() -> None:
    """Close the singleton's HTTP client on bot shutdown."""
    global _ai_service_instance
    if _ai_service_instance is not None:
        try:
            await _ai_service_instance.client.close()
        except Exception:
            pass
        _ai_service_instance = None
        logger.info("AIService singleton closed")
