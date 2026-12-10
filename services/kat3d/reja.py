"""AI slaydlar rejasi: kompozitsiya, matn, raqamlar va har slaydda qaysi 3D model.

Katalog modellari mavzuni ko'rsatadi, lekin aniq sxema emas (anatomik atlas kabi emas) — shuning uchun
modelning qismlari yorliq-chiziqlar bilan nomlanmaydi; matn alohida, model — slaydning "qahramoni".
"""
import logging
import os
import re
from typing import Dict, List, Optional, Sequence

from . import ai
from .uslub import AUTO, LAYOUTS, STYLES, style_guide

log = logging.getLogger(__name__)

LIMIT_MB = float(os.getenv("KAT3D_MAX_MB") or 42)    # Telegram bot 50 MB dan kattasini yubormaydi
REVIEW_ON = os.getenv("KAT3D_REVIEW", "1") != "0"
LEVELS = {1: "school pupils (simple words)", 2: "university students", 3: "academic audience (precise terms)"}
LIMITS = dict(title=70, kicker=28, subtitle=190, point=165, value=14, label=60, name=30, text=150, notes=900,
              para=440, date=18, event=125, col=30, col_point=115, quote=200, source=60, card=34, card_text=150,
              question=120, answer=430, step=44, step_text=140, table_cell=40)
MAX_POINTS = {"chap": 5, "ong": 5, "qahramon": 3, "raqamlar": 2, "yakun": 4, "diagramma": 3, "rasm": 4}
MIX_ONLY = ("diagramma", "rasm")                        # faqat aralash taqdimotda, 3D modelsiz
BULLET_LAYOUTS = ("chap", "ong")

SYSTEM = """You write a rich, factual educational presentation in which every slide shows REAL 3D models
(museum scans and detailed models). Write ALL text in the client's language. Use only facts you are sure
about — no invented numbers, dates, names or quotes.
The 3D models illustrate the topic; they are not precise diagrams: never describe or point at exact parts
of a model.

The deck must be TEXT-RICH (students read and present from it) and VARIED: every slide has its own design
and its own kind of text. Do NOT make every slide a bullet list of the same size: mix prose paragraphs,
timelines, comparisons, cards, steps, numbers, a key idea, a question — and mix dense slides with lighter
ones. Sentences are complete and informative (facts, causes, examples, significance).

Exactly {count} slides. Slide 1 "muqova", the last slide "yakun". Every slide in between uses a DIFFERENT
layout (repeat only when there are more slides than layouts; never twice in a row). Bullet lists ("chap",
"ong") at most twice in the whole deck. Choose the layout that suits the content:
- "matn": prose, NO bullets — "paragraphs": 2 paragraphs of 2-3 sentences (200-420 chars each).
- "chap" / "ong": bullet list — "subtitle" (1-2 sentence intro, 100-180 chars) + 3-5 "points" (90-160 chars).
- "xronologiya": timeline — 3-5 "events" {{"date", "text" (1 sentence, ≤ 120 chars)}} in time order.
- "taqqoslash": comparison of two things, periods or sides — "columns": exactly 2 × {{"name", "points": 2-4
  (≤ 110 chars)}}.
- "kartalar": 3-4 "cards" {{"title", "text" (1-2 sentences, ≤ 150 chars)}} — types, features, aspects.
- "bosqichlar": a process or sequence — 3-5 "steps" {{"title", "text" (1 sentence, ≤ 135 chars)}}.
- "fikr": one key idea, or a famous, well-documented quote — "quote" (≤ 190 chars), "source" (author of the
  quote, or "" for a key idea), "text" (2-3 sentences explaining it).
- "savol": an intriguing "question" (≤ 110 chars, "Did you know...?" style) + "answer" (3-4 sentences, ≤ 420).
- "raqamlar": 2-4 "stats" {{"value" (≤ 12), "label" (≤ 55)}} (well-known values) + 1-2 "points" explaining them.
- "qahramon": the model shown very large — "subtitle" (1 sentence) + 2-3 "points".
- "jadval": a comparison table (countries, types, periods) — "table": {{"head": [3-4 column names],
  "rows": [3-5 rows of short cells, ≤ 30 chars each]}}.
- "uchlik": 3 models side by side — "items": 3 × {{"model", "name" (≤ 28), "text" (1-2 sentences, ≤ 150)}}.
- "yakun": 3-4 takeaway "points"; 2-4 models shown together.
Every slide except "uchlik" and "yakun" shows 1 model. Use each model at least once when possible, put the
most relevant model on the cover, and sometimes keep a model on 2 neighbouring slides — it flies and turns
between them. Every model must match its slide's content.
Lengths: title ≤ 65 chars, kicker (short section name) ≤ 26, cover "subtitle" ≤ 150. "notes": 4-6
sentences for the presenter (what to say, extra facts). Fill only the fields the layout uses.
{mix}Also choose one design "style" for the whole deck:
{styles}
Return ONLY JSON: {{"style": "key", "slides": [{{"layout": "...", "kicker": "...", "title": "...",
"subtitle": "...", "points": [], "paragraphs": [], "events": [], "columns": [], "cards": [], "steps": [],
"quote": "", "source": "", "text": "", "question": "", "answer": "", "stats": [], "items": [], "table": {{}},
"chart": {{}}, "photo": "",
"models": ["m0"], "notes": "..."}}]}}"""

MIX_RULES = """MIXED DECK (the client chose it) — this replaces the rule that every slide shows a model. The client
picked the 3D models listed below: put EVERY one of them on the slide where it fits best — ONE slide each
(at most two; the cover may show one). Only these few slides show a model and list it in "models"; ALL OTHER
slides (most of the deck) have "models": [] and use one of:
- "diagramma": a native chart with well-known, real data only — "chart": {{"type": "column"|"bar"|"line"|"pie",
  "title": "...", "labels": [3-7 short labels], "values": [numbers], "unit": "%"}} + "subtitle" + 2-3 "points".
- "rasm": a real photo — "photo": "short English image-search query (what the photo shows)" + "subtitle" +
  2-4 "points".
- any text layout without a model: "kartalar", "bosqichlar", "jadval", "xronologiya", "raqamlar", "matn",
  "taqqoslash", "savol", "fikr", "chap", "ong".
Use "rasm" on EXACTLY {pictures} slides (the picture is drawn by an AI image model: write a vivid, concrete
English scene description in "photo" — subject, setting, light; never text, diagrams or labels) and "diagramma"
at least once when the topic allows. "qahramon" and "uchlik" need models.
"""

CHOSEN_RULES = """THE CLIENT HAND-PICKED THE 3D MODELS (listed below) for this topic — this replaces the general model rules.
Build the deck AROUND these models, so that what the viewer sees and what the slide says are the same thing:
1. First decide a logical teaching order for the models (general → specific, cause → effect, old → new...).
2. Each model gets ITS OWN slide (or 2 neighbouring slides). That slide is ABOUT the object the model shows,
   explained in the context of the topic: its title names that object, its text explains what it is, how it
   works or why it matters for the topic. Never put a model on a slide about something else.
3. Use "qahramon", "chap"/"ong", "matn", "kartalar", "bosqichlar", "raqamlar", "savol", "fikr" for model slides.
   "uchlik" only when 3 chosen models are naturally compared; its items describe exactly those 3 models.
4. If there are more slides than models, the extra slides develop the topic with "models": [] (text only) or
   keep the previous slide's model when the text is still about that same object.
5. If there are more models than slides, group closely related models in "uchlik" and show the rest on "yakun".
6. The cover shows the model that best represents the whole topic.
"""

RESEARCH_RULES = """FRESH RESEARCH (web search with sources) is given below the models. Use it like a careful
author who has just done the research:
1. Cover EVERY section from the research, in that order — at least one slide each (the first sections are the
   client's own questions: answer each of them directly and concretely).
2. Numbers, dates and names come from the FACTS (quote them exactly, with the year). Do not add other statistics
   from memory; if a needed number is not there, explain in words. Never contradict the facts.
3. Turn the DATA SERIES into "diagramma" slides (up to {charts}): "chart": {{"type": "column"|"bar"|"line",
   "title": "...", "labels": [...], "values": [...], "unit": "%"}} with exactly the series' labels and values,
   + "subtitle" (what it shows) + 2-3 "points" (what it means). These slides have "models": [] (no 3D).
   Use "jadval" to compare countries, regions or periods from the facts, "raqamlar" for key figures,
   "taqqoslash" for year-vs-month or before/after comparisons.
4. If the facts have data for Uzbekistan, show it and compare it with the world or neighbours.
5. In every slide's "notes" name the source (organisation/site and year) of its numbers.
"""

USER = """Topic: {topic}
Audience: {level}
Language: {language_rule}
{extra}
3D MODELS (code | Uzbek name | original name | subject):
{models}
{research}"""

REVIEW_SYSTEM = """You are a fact-checker for an educational presentation. You get slides as JSON
[{"i": 0, "title": "...", "texts": ["..."], "stats": [{"value": "...", "label": "..."}]}].
Fix ONLY factual errors (wrong dates, numbers, names, misattributed quotes) in the same language; keep length,
meaning and the number and order of "texts". If a stat is doubtful and you cannot fix it reliably, set its
value to "". Return everything else unchanged.
If REFERENCE FACTS are given after the slides, they come from a fresh web search with sources and are newer than
your memory: never change numbers or dates that match them, and use them to fix anything that contradicts them.
Return ONLY JSON: {"slides": [{"i": 0, "title": "...", "texts": [...], "stats": [...]}]}"""


def _clip(value, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip().strip("•-–— ")
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:—-")
    return cut + "…"


def mix_target(count: int) -> int:
    """Aralash taqdimotda 3D'li va AI rasmli slaydlarning har birining soni — slaydlarning ~30%: 10 slaydda 3 ta,
    20 slaydda 6 ta. Qolgani diagramma va matn."""
    return max(1, int(count * 0.3 + 0.5))


def pictures_target(count: int, models: int = 0) -> int:
    """AI chizadigan rasmli slaydlar soni (`mix_target`, lekin 3D'siz slaydlarning yarmidan oshmaydi):
    10 slaydda 3 ta, 20 slaydda 6 ta. `models` — eski imzo uchun, hisobga olinmaydi."""
    return max(1, min(mix_target(count), (count - 2) // 2))


def _mix_balance(slides: List[dict], ids: Sequence[str], count: int) -> None:
    """Aralash taqdimot: AI qoidaga rioya qilmasa ham 3D ko'p slaydda takrorlanmasin va rasmli slaydlar aniq bo'lsin.

    - har model muqova va ichki slaydlar orasida faqat BIR slaydda (xulosa slaydi — modellar yig'iladigan joy, alohida);
      ortiqchasi olib tashlanadi, slayd modelsiz matnli bo'lib qoladi;
    - rasmli ("rasm") slaydlar aynan `pictures_target` ta: kam bo'lsa — modelsiz oddiy matnli slaydlar rasmliga
      aylanadi, ortiqchasi matnli bo'ladi.
    """
    seen = set()
    for s in slides[:-1]:
        keep = []
        for m in s["models"]:
            if m not in seen:
                seen.add(m)
                keep.append(m)
        s["models"] = keep
        if not keep and s["layout"] in ("qahramon", "uchlik"):
            _as_text(s, "chap")
    want = pictures_target(count, len(ids))
    have = 0
    for s in slides[1:-1]:
        if s["layout"] != "rasm":
            continue
        have += 1
        if have > want:                                 # ortiqcha rasmli slayd — oddiy matnli
            _as_text(s, "chap")
            s["photo"] = ""
            have -= 1
    for k, s in enumerate(slides[1:-1], 1):
        if have >= want:
            break
        if s["models"] or s["layout"] in ("rasm", "diagramma", "raqamlar", "fikr", "savol", "jadval"):
            continue
        if "rasm" in (slides[k - 1]["layout"], slides[k + 1]["layout"]):
            continue                                    # ketma-ket ikki rasmli slayd bo'lmasin
        _as_text(s, "chap")
        s["layout"], s["photo"] = "rasm", s.get("photo") or s["title"]
        s["points"] = s["points"][:MAX_POINTS["rasm"]] or ([s["subtitle"]] if s["subtitle"] else [])
        have += 1


def charts_limit(count: int) -> int:
    """To'liq 3D taqdimotda tadqiqotdagi grafiklar uchun 3D'siz «diagramma» slaydlari: 10 ta slaydda 2 ta, 20 da 4 ta."""
    return max(1, count // 5)


def _plan_ai(topic: str, count: int, codes: Dict[str, str], language: str, level: int, preferences: str,
             mix: bool = False, boost: float = 1.0, research: Optional[dict] = None, chosen: bool = False) -> dict:
    from services import katalog3d

    cat = katalog3d.katalog()

    def row(c: str, m: str) -> str:
        line = f"{c} | {cat[m]['nom_uz']} | {cat[m]['nom'][:70]} | {cat[m]['fan']}"
        if chosen:                                    # AI model aslida nimani ko'rsatishini aniq bilsin
            tags = ", ".join((cat[m].get("kalit") or [])[:6])
            line += f" | {cat[m].get('kategoriya', '')}" + (f" | {tags}" if tags else "")
        return line

    models = "\n".join(row(c, m) for c, m in codes.items())
    extra = f"Client's wishes: {preferences[:1500]}\n" if preferences else ""
    found = ""
    if research:
        from . import tadqiqot

        found = "\n" + tadqiqot.matn(research) + "\n"
    user = USER.format(topic=topic, level=LEVELS.get(level, LEVELS[2]), language_rule=ai.language_rule(language),
                       extra=extra, models=models, research=found)
    rules = MIX_RULES.format(pictures=pictures_target(count, len(codes))) if mix else CHOSEN_RULES if chosen else ""
    if research:
        rules += RESEARCH_RULES.format(charts=charts_limit(count) if not mix else count)
    system = SYSTEM.format(count=count, styles=style_guide(), mix=rules)
    return ai.call_json(system, user, int((1500 + 750 * count) * boost), language=language, model=ai.MODEL)


def _fit_size(ids: List[str], limit_mb: float = LIMIT_MB) -> List[str]:
    """Bir xil model bir marta yoziladi; hammasi birga `limit_mb` dan oshmasin (muhimlari birinchi)."""
    from services import katalog3d

    cat = katalog3d.katalog()
    kept, total = [], 0.0
    for mid in ids:
        size = cat[mid].get("hajm", 0) / 1e6
        if kept and total + size > limit_mb:
            continue
        kept.append(mid)
        total += size
    return kept


def _sentence(text: str) -> str:
    text = text.strip()
    return text if not text or text[-1] in ".!?…" else text + "."


def _pairs(raw, a: str, b: str, la: int, lb: int, limit: int) -> List[dict]:
    """[{a, b}] — ikkala maydoni to'la yozuvlar."""
    out = []
    for it in raw or []:
        if isinstance(it, dict) and str(it.get(a) or "").strip() and str(it.get(b) or "").strip():
            out.append({a: _clip(it[a], la), b: _clip(it[b], lb)})
    return out[:limit]


_SENT = re.compile(r"(?<=[.!?…])\s+")


def _table(raw) -> dict:
    """{"head": [...], "rows": [[...]]} — 2-4 ustun, ko'pi bilan 6 qator, kataklar qisqartiriladi."""
    if not isinstance(raw, dict):
        return {}
    head = [_clip(h, 28) for h in (raw.get("head") or [])][:4]
    rows = [[_clip(c, LIMITS["table_cell"]) for c in r][:len(head)] for r in (raw.get("rows") or [])
            if isinstance(r, list) and len(r) >= len(head) >= 2][:6]
    if len(head) < 2 or len(rows) < 2:
        return {}
    # O'zbekiston (yoki AI ko'rsatgan qator) jadvalda ramka bilan ajratiladi
    mark = next((k for k, r in enumerate(rows) if re.search(r"o.?zbek|узбек|uzbek", r[0], re.I)), -1)
    return {"head": head, "rows": rows, "mark": mark}


def _number(value) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^\d,.\-]", "", str(value or "")).replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _chart(raw) -> dict:
    """{"type", "title", "labels", "values", "unit"} — kamida 2 ta to'liq juftlik; aks holda {}."""
    if not isinstance(raw, dict):
        return {}
    kind = str(raw.get("type") or "column").strip().lower()
    kind = kind if kind in ("column", "bar", "line", "pie") else "column"
    labels = [_clip(x, 24) for x in (raw.get("labels") or []) if str(x or "").strip()][:12]   # 12 — oylar
    values = [_number(v) for v in (raw.get("values") or [])][:12]
    pairs = [(lb, v) for lb, v in zip(labels, values) if v is not None]
    if len(pairs) < 2:
        return {}
    return {"type": kind, "title": _clip(raw.get("title"), 60), "labels": [p[0] for p in pairs],
            "values": [p[1] for p in pairs], "unit": _clip(raw.get("unit"), 12)}


def _texts(s: dict) -> List[str]:
    """Slaydning hamma matni oddiy gaplar ro'yxati bo'lib — kompozitsiya almashganda matn yo'qolmasin."""
    out = list(s["points"]) + [t for p in s["paragraphs"] for t in _SENT.split(p)]
    out += [f"{e['date']} — {e['text']}" for e in s["events"]]
    out += [f"{c['name']}: {p}" for c in s["columns"] for p in c["points"]]
    out += [f"{c['title']} — {c['text']}" for c in s["cards"]]
    out += [f"{c['title']} — {c['text']}" for c in s["steps"]]
    out += [f"{i['name']} — {i['text']}" if i["text"] else i["name"] for i in s.get("items") or [] if i.get("name")]
    if s["question"] and s["answer"]:
        out += [s["question"]] + _SENT.split(s["answer"])
    if s["quote"]:
        out += [s["quote"] + (f" ({s['source']})" if s["source"] else "")]
    if s["text"]:
        out += _SENT.split(s["text"])
    out += [f"{st['value']} — {st['label']}" for st in s["stats"]]
    if s.get("chart"):
        c = s["chart"]
        out += [f"{lb}: {v:g}{c['unit']}" for lb, v in zip(c["labels"], c["values"])]
    if s.get("table"):
        head = s["table"]["head"]
        out += ["; ".join(f"{h}: {c}" for h, c in zip(head, r)) for r in s["table"]["rows"]]
    return [t for t in out if t.strip()]


def _as_text(s: dict, layout: str) -> None:
    """Kompozitsiyani oddiy matnliga almashtiradi: "matn" — paragraflar, "chap"/"ong" — punktlar."""
    texts = _texts(s)
    if s["layout"] == "uchlik" and layout != "uchlik":   # uch model yonma-yon emas — bittasi qoladi, matni punktlarga
        s["items"] = []
        s["models"] = (s.get("models") or [])[:1]
    s["layout"] = layout
    if layout == "matn":
        if not s["paragraphs"]:
            half = (len(texts) + 1) // 2
            s["paragraphs"] = [p for p in (" ".join(_sentence(t) for t in texts[:half]),
                                           " ".join(_sentence(t) for t in texts[half:])) if p]
        s["paragraphs"] = [_clip(p, LIMITS["para"]) for p in s["paragraphs"]][:2]
        if not s["paragraphs"] and s["subtitle"]:
            s["paragraphs"], s["subtitle"] = [s["subtitle"]], ""
    else:
        if not s["points"]:
            s["points"] = [_clip(t, LIMITS["point"]) for t in texts if len(t) > 2]
        s["points"] = s["points"][:MAX_POINTS.get(layout, 5)]


def _valid(s: dict) -> bool:
    lay = s["layout"]
    return {"matn": bool(s["paragraphs"]),
            "xronologiya": len(s["events"]) >= 3,
            "taqqoslash": len(s["columns"]) == 2,
            "kartalar": len(s["cards"]) >= 3,
            "bosqichlar": len(s["steps"]) >= 3,
            "fikr": bool(s["quote"]),
            "savol": bool(s["question"] and s["answer"]),
            "raqamlar": len(s["stats"]) >= 2,
            "uchlik": len(s["items"]) == 3,
            "jadval": bool(s.get("table")),
            "diagramma": bool(s.get("chart")),
            "rasm": bool(s.get("photo"))}.get(lay, True)


def normalize(data: dict, count: int, ids: Sequence[str], codes: Dict[str, str], mix: bool = False,
              charts: bool = False, strict: bool = False) -> dict:
    """AI rejasini tekshiradi va tuzatadi: kompozitsiya va uning maydonlari, xilma-xillik (ketma-ket bir xil
    dizayn yo'q, ro'yxatli slaydlar ko'pi bilan ikkita), matn uzunligi, modellar soni va hajmi.

    `mix` — aralash taqdimot: modellar faqat AI qo'ygan slaydlarda (har tanlangan model kamida bir marta),
    qolganlari 3D'siz — diagramma, rasm yoki matnli dizayn.
    `charts` — to'liq 3D taqdimotda ham tadqiqotdagi raqamlar bilan 3D'siz «diagramma» slaydlari (`charts_limit` ta).
    `strict` — modellarni mijoz tanlagan: «uchlik» ga AI yozmagan model qo'shilmaydi (matni boshqa narsa haqida bo'lardi)."""
    from services import katalog3d

    ids = _fit_size(list(ids))
    allowed = set(ids)
    raw = [s for s in (data.get("slides") or []) if isinstance(s, dict)][:count]
    if len(raw) < 3:
        raise RuntimeError("AI reja juda qisqa")
    used: Dict[str, int] = {m: 0 for m in ids}
    wants: List[List[str]] = []                         # AI har slaydga qo'ygan modellar

    def pick(n: int, prefer: Sequence[str] = ()) -> List[str]:
        out = [m for m in prefer if m in allowed][:n]
        for m in sorted(ids, key=lambda k: (used[k], ids.index(k))):
            if len(out) >= n:
                break
            if m not in out:
                out.append(m)
        return out

    slides = []
    for k, s in enumerate(raw):
        lay = str(s.get("layout") or "").strip().lower()
        if k == 0:
            lay = "muqova"
        elif k == len(raw) - 1:
            lay = "yakun"
        elif lay not in LAYOUTS or lay in ("muqova", "yakun"):
            lay = "matn" if s.get("paragraphs") else "chap"
        elif lay in MIX_ONLY and not mix and not (lay == "diagramma" and charts and s.get("chart")):
            lay = "chap"
        want = [codes.get(str(c).strip()) for c in (s.get("models") or [])]
        want = [m for m in want if m in allowed]
        wants.append(want)
        out = {"layout": lay, "kicker": _clip(s.get("kicker"), LIMITS["kicker"]),
               "title": _clip(s.get("title"), LIMITS["title"]),
               "subtitle": _clip(s.get("subtitle"), LIMITS["subtitle"]),
               "notes": _clip(s.get("notes"), LIMITS["notes"]),
               "points": [_clip(p, LIMITS["point"]) for p in (s.get("points") or []) if str(p or "").strip()][:5],
               "paragraphs": [_clip(p, LIMITS["para"]) for p in (s.get("paragraphs") or [])
                              if isinstance(p, str) and p.strip()][:2],
               "events": _pairs(s.get("events"), "date", "text", LIMITS["date"], LIMITS["event"], 5),
               "cards": _pairs(s.get("cards"), "title", "text", LIMITS["card"], LIMITS["card_text"], 4),
               "steps": _pairs(s.get("steps"), "title", "text", LIMITS["step"], LIMITS["step_text"], 5),
               "columns": [], "stats": [], "items": [], "table": _table(s.get("table")),
               "chart": _chart(s.get("chart")) if mix or charts else {},
               "photo": _clip(s.get("photo"), 90) if mix else "",
               "quote": _clip(s.get("quote"), LIMITS["quote"]), "source": _clip(s.get("source"), LIMITS["source"]),
               "text": _clip(s.get("text"), LIMITS["answer"]),
               "question": _clip(s.get("question"), LIMITS["question"]),
               "answer": _clip(s.get("answer"), LIMITS["answer"])}
        for col in (s.get("columns") or [])[:2]:
            if isinstance(col, dict):
                pts = [_clip(p, LIMITS["col_point"]) for p in (col.get("points") or []) if str(p or "").strip()][:4]
                if str(col.get("name") or "").strip() and pts:
                    out["columns"].append({"name": _clip(col["name"], LIMITS["col"]), "points": pts})
        for st in (s.get("stats") or [])[:4]:
            if isinstance(st, dict) and str(st.get("value") or "").strip() and str(st.get("label") or "").strip():
                out["stats"].append({"value": _clip(st["value"], LIMITS["value"]),
                                     "label": _clip(st["label"], LIMITS["label"])})
        if lay == "uchlik" and (not mix or len(want) >= 3):
            items = []
            for it in (s.get("items") or []):
                if not isinstance(it, dict):
                    continue
                mid = codes.get(str(it.get("model") or "").strip())
                if mid in allowed and mid not in [i["model"] for i in items]:
                    items.append({"model": mid, "name": _clip(it.get("name"), LIMITS["name"]),
                                  "text": _clip(it.get("text"), LIMITS["text"])})
            if len(items) < 3 and len(ids) >= 3 and not strict:
                for mid in pick(3, [i["model"] for i in items]):
                    if mid not in [i["model"] for i in items]:
                        items.append({"model": mid, "name": _clip(katalog3d.katalog()[mid]["nom_uz"], LIMITS["name"]),
                                      "text": ""})
            if len(items) >= 3:
                out["items"] = items[:3]
                out["models"] = [i["model"] for i in out["items"]]
            elif items:                               # to'liq uchlik emas — matni va modeli oddiy slaydga o'tadi
                out["items"], out["models"] = items, [i["model"] for i in items]
                want = [i["model"] for i in items] + [m for m in want if m not in out["models"]]
        if not _valid(out):                           # maydonlari to'lmagan kompozitsiya — oddiy matnliga
            _as_text(out, "matn" if out["paragraphs"] or len(_texts(out)) <= 2 else "chap")
        lay = out["layout"]
        if mix and lay != "uchlik":                     # aralash: model faqat AI qo'ygan joyda
            if lay == "muqova":
                out["models"] = (want or ids)[:2 if len(want) > 1 else 1]
            elif lay == "yakun":
                out["models"] = (want or ids)[:4]
            else:
                out["models"] = [] if lay in MIX_ONLY else want[:1]
            if lay == "qahramon" and not out["models"]:
                out["layout"] = "chap"
        elif lay == "diagramma":                       # to'liq 3D, tadqiqot grafigi — 3D'siz
            out["models"] = []
        elif lay in ("muqova", "yakun"):
            n = {"muqova": 2 if len(ids) > 1 and len(want) > 1 else 1,
                 "yakun": min(4, max(2, len(want))) if len(ids) > 1 else 1}[lay]
            out["models"] = pick(min(n, len(ids)), want)
        elif lay != "uchlik":                          # model faqat AI shu slaydga qo'ygan bo'lsa — tasodifiy to'ldiruvchi yo'q
            out["models"] = want[:1]
            if lay == "qahramon" and not out["models"]:
                out["layout"] = "chap"
        if lay in ("chap", "ong", "qahramon") and not out["points"] and out["subtitle"]:
            out["points"], out["subtitle"] = [out["subtitle"]], ""
        for m in out["models"]:
            used[m] += 1
        slides.append(out)
    if not mix:                                         # AI hech qayerga qo'ymagan model — yakuniy slaydda
        for mid in ids:
            if not used[mid] and len(slides[-1]["models"]) < 4:
                slides[-1]["models"].append(mid)
                used[mid] += 1
    if mix:                                             # har tanlangan model kamida bir slaydda
        for mid in ids:
            if used[mid]:
                continue
            spot = next((s for s in slides[1:-1] if not s["models"] and s["layout"] not in MIX_ONLY), None)
            if spot is not None:
                spot["models"] = [mid]
            elif len(slides[-1]["models"]) < 4:
                slides[-1]["models"].append(mid)
            used[mid] += 1
    if mix:
        _mix_balance(slides, ids, count)
    elif charts:                                        # grafiklar ko'p bo'lib 3D yo'qolib ketmasin
        for k, s in enumerate(slides):
            if s["layout"] != "diagramma" or sum(x["layout"] == "diagramma" for x in slides[:k]) < charts_limit(count):
                continue
            _as_text(s, "chap")
            s["chart"] = {}
            s["models"] = wants[k][:1]
    _vary(slides)
    for s in slides:                                    # `_vary` modelsiz slaydni «qahramon»ga aylantirgan bo'lishi mumkin
        if s["layout"] == "qahramon" and not s["models"]:
            s["layout"] = "chap"
    for s in slides:                                    # kompozitsiya sig'diradigan punktlar soni
        limit = MAX_POINTS.get(s["layout"], 5)
        if len(s["points"]) > limit:
            s["points"] = s["points"][:limit]
    style = str(data.get("style") or "").strip()
    return {"style": style if style in AUTO else "", "slides": slides}


def _vary(slides: List[dict]) -> None:
    """Har varoq boshqacha: ro'yxatli slaydlar ko'pi bilan 2 ta (ortig'i paragraflarga), ketma-ket bir xil
    kompozitsiya yo'q (chap↔ong almashadi, boshqasi oddiy matnga o'tadi)."""
    inner = slides[1:-1]
    bullets = [s for s in inner if s["layout"] in BULLET_LAYOUTS]
    allowed = max(2, len(inner) // 5)
    for s in bullets[allowed:]:
        _as_text(s, "matn")
    for k in range(2, len(slides) - 1):
        prev, cur, nxt = slides[k - 1], slides[k], slides[k + 1]
        if cur["layout"] != prev["layout"]:
            continue
        if cur["layout"] in BULLET_LAYOUTS:
            cur["layout"] = "ong" if prev["layout"] == "chap" else "chap"
        elif cur["layout"] != "matn":
            _as_text(cur, "matn")
        elif sum(s["layout"] in BULLET_LAYOUTS for s in inner) < allowed:
            _as_text(cur, "ong" if k % 2 else "chap")
        elif cur["models"] and "qahramon" not in (prev["layout"], nxt["layout"]):
            _as_text(cur, "chap")
            cur["layout"] = "qahramon"                 # katta model + qisqa kirish va punktlar kartada
            if not cur["subtitle"] and len(cur["points"]) > 1:
                cur["subtitle"] = cur["points"].pop(0)


def _slots(s: dict) -> List[tuple]:
    """Fakt tekshiruvi uchun slayddagi har matn joyi: (maydon, indeks, kalit)."""
    out = [("points", i, None) for i in range(len(s["points"]))]
    if s.get("table"):
        out += [("table", i, j) for i in range(len(s["table"]["rows"])) for j in range(len(s["table"]["head"]))]
    out += [("paragraphs", i, None) for i in range(len(s["paragraphs"]))]
    for key, sub in (("events", "date"), ("events", "text"), ("cards", "text"), ("steps", "text"),
                     ("items", "text")):
        out += [(key, i, sub) for i in range(len(s[key]))]
    out += [("columns", i, j) for i, c in enumerate(s["columns"]) for j in range(len(c["points"]))]
    out += [(key, None, None) for key in ("subtitle", "quote", "source", "text", "question", "answer") if s[key]]
    return out


def _get(s: dict, slot: tuple) -> str:
    key, i, sub = slot
    if i is None:
        return s[key]
    if key == "columns":
        return s[key][i]["points"][sub]
    if key == "table":
        return s[key]["rows"][i][sub]
    return s[key][i] if sub is None else s[key][i][sub]


def _put(s: dict, slot: tuple, value: str) -> None:
    key, i, sub = slot
    if i is None:
        s[key] = value
    elif key == "columns":
        s[key][i]["points"][sub] = value
    elif key == "table":
        s[key]["rows"][i][sub] = value
    elif sub is None:
        s[key][i] = value
    else:
        s[key][i][sub] = value


_SLOT_LIMIT = {"points": "point", "paragraphs": "para", "subtitle": "subtitle", "quote": "quote",
               "source": "source", "text": "answer", "question": "question", "answer": "answer"}
_SUB_LIMIT = {("events", "date"): "date", ("events", "text"): "event", ("cards", "text"): "card_text",
              ("steps", "text"): "step_text", ("items", "text"): "text"}


def review(plan: dict, language: str, research: Optional[dict] = None) -> int:
    """Ikkinchi o'qish: faktlardagi xatolar (sana, raqam, nom, iqtibos muallifi). Ishlamasa — reja o'zgarmaydi.
    `research` — internetdan topilgan yangi faktlar: tekshiruvchi ularni eski xotirasi bilan «tuzatib» yubormaydi."""
    import json

    slots = [_slots(s) for s in plan["slides"]]
    payload = json.dumps([{"i": i, "title": s["title"], "texts": [_get(s, t) for t in slots[i]], "stats": s["stats"]}
                          for i, s in enumerate(plan["slides"])], ensure_ascii=False)
    if research and research.get("facts"):
        payload += "\n\nREFERENCE FACTS:\n" + "\n".join(f"- {f['text']} ({f['source']})" for f in research["facts"])
    try:
        data = ai.call_json(REVIEW_SYSTEM, payload, 450 * len(plan["slides"]), language=language,
                            where="3D katalog tekshiruv", temperature=0.1)
    except Exception as exc:                          # noqa: BLE001
        log.warning("3D katalog: fakt tekshiruvi o'tmadi (%s)", exc)
        return 0
    fixed = 0
    for row in data.get("slides") or []:
        try:
            i = int(row["i"])
            s = plan["slides"][i]
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        title = _clip(row.get("title"), LIMITS["title"])
        if title and title != s["title"]:
            s["title"], fixed = title, fixed + 1
        texts = row.get("texts")
        if isinstance(texts, list) and len(texts) == len(slots[i]):
            for slot, value in zip(slots[i], texts):
                key, _, sub = slot
                limit = LIMITS["table_cell" if key == "table" else _SUB_LIMIT.get((key, sub)) or _SLOT_LIMIT.get(key)
                               or "col_point"]
                value = _clip(value, limit)
                if value and value != _get(s, slot):
                    _put(s, slot, value)
                    fixed += 1
        stats = row.get("stats")
        if isinstance(stats, list) and len(stats) == len(s["stats"]):
            new = []
            for old, st in zip(s["stats"], stats):
                value = _clip((st or {}).get("value"), LIMITS["value"]) if isinstance(st, dict) else old["value"]
                if value:
                    new.append({"value": value, "label": old["label"]})
            if new != s["stats"]:
                s["stats"], fixed = new, fixed + 1
                if s["layout"] == "raqamlar" and len(new) < 2:
                    _as_text(s, "chap")
    return fixed


MAX_ATTEMPTS = 3


def plan(topic: str, count: int, ids: Sequence[str], language: str = "uz", level: int = 2,
         preferences: str = "", style: Optional[str] = None, mix: bool = False,
         research: Optional[dict] = None, review_ok: bool = True, chosen: bool = False) -> dict:
    """`research` — `tadqiqot.tayyorla()` natijasi (bo'limlar, faktlar, grafik qatorlari, manbalar) yoki None.
    `review_ok=False` — fakt tekshiruvi o'tkaziladi (buyurtma juda cho'zilgan).
    `chosen` — modellarni mijoz o'zi tanlagan: reja shu modellar atrofida, har varaq o'z modeli haqida."""
    ids = list(dict.fromkeys(ids))
    codes = {f"m{i}": mid for i, mid in enumerate(ids)}
    # Mijoz tanlagan slaydlar soni to'liq bo'lsin: AI javobi token chegarasida kesilsa, qisman saqlangan reja
    # (3 ta slayd) jimgina yetkazilardi. Qisqa chiqsa — javob hajmi oshirilib qayta so'raladi.
    out, last = None, ""
    for attempt in range(MAX_ATTEMPTS):
        try:
            data = _plan_ai(topic, count, codes, language, level, preferences, mix, boost=1 + 0.5 * attempt,
                            research=research, chosen=chosen)
            out = normalize(data, count, ids, codes, mix, charts=bool(research and research.get("series")),
                            strict=chosen)
        except RuntimeError as exc:                 # reja juda qisqa — keyingi urinish
            out, last = None, str(exc)
            log.warning("3D katalog reja (%d-urinish): %s", attempt + 1, exc)
            continue
        if len(out["slides"]) >= count or (attempt == MAX_ATTEMPTS - 1 and len(out["slides"]) >= count - 1):
            break                                   # oxirgi urinishda bitta kam ham o'tadi (3 slaydli fayldan yaxshi)
        last = f"{len(out['slides'])} slayd, kerak {count}"
        log.warning("3D katalog reja qisqa (%d-urinish): %s", attempt + 1, last)
        out = None
    if out is None:
        raise RuntimeError(f"AI reja to'liq emas: {last}")
    if REVIEW_ON and review_ok:
        n = review(out, language, research)
        if n:
            log.info("3D katalog: fakt tekshiruvi %d joyni tuzatdi", n)
    out["style"] = style if style in STYLES else (out["style"] or _style_for(ids))
    out["topic"] = topic
    out["language"] = language
    return out


def _style_for(ids: Sequence[str]) -> str:
    """AI uslub tanlamasa — asosiy modelning fani bo'yicha."""
    from services import katalog3d

    from .uslub import BY_FAN

    fan = katalog3d.katalog()[ids[0]].get("fan", "") if ids else ""
    return BY_FAN.get(fan, "osmon")
