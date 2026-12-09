"""AI: taqdimot nimaga bag'ishlangan, qaysi slaydga qaysi 3D model va qaysi qismlariga ko'rsatkich.

Ikki so'rov:
  1. `understand` — slaydlar matnidan mavzu, til va har slaydda nimani ko'rsatish mumkinligi (inglizcha
     buyum nomlari va kalit so'zlar — katalog qidiruvi uchun);
  2. `assign` — katalogdan topilgan nomzodlardan har slaydga eng mosi (+ 2 ta muqobil) va slayd matni gapirgan
     qismlar nomi (ko'rsatkich yozuvlari, taqdimot tilida).
AI ishlamasa — nom bo'yicha oddiy moslik (`fallback`).
"""
import logging
import re
from typing import Dict, List, Sequence

from services.kat3d import ai

log = logging.getLogger(__name__)

MAX_LABELS = 4
LANGS = ("en", "ru", "kk", "uz", "tr", "de", "fr", "es", "it", "pt", "pl", "uk", "ar", "hi", "id", "az", "ky", "tg")

UNDERSTAND_SYSTEM = """You prepare a student's finished slide deck for adding real 3D models (from a museum/3D
catalog) to its slides. You get the text of every slide. Do NOT rewrite anything.
Return ONLY JSON:
{"topic": "the deck's topic in English, 3-10 words",
 "language": "ISO 639-1 code of the deck's language",
 "slides": [{"n": 1,
             "role": "cover|content|agenda|section|end|references|qa",
             "show": "the single physical object (English, 1-4 words) that would best illustrate THIS slide in 3D,
                      or \\"\\" if nothing concrete fits",
             "keywords": ["3-8 English catalog keywords: the object, synonyms, its field"]}]}
Rules: a 3D model must be a concrete visible thing (organ, animal, building, machine, artefact, planet, molecule,
instrument, food...). For abstract slides choose a meaningful symbolic object (economy: globe or coins; law: scales).
Thank-you, questions, references, table-of-contents slides get show "". Keep the same object for consecutive slides
that talk about the same thing."""

ASSIGN_SYSTEM = """You assign real 3D models to the slides of a student's deck.
Each candidate line is "code | name | original name | category". Use ONLY these codes.
For each slide choose the candidate that best shows what the slide talks about. When no candidate shows the
exact thing, choose a meaningful symbolic one (health: a rose, pills or an anatomy model; healthy eating: fruit;
sleep: a bed; school: a school bag) — the cover uses the deck's main object. Use null only for thank-you,
questions, references and table-of-contents slides, or when every candidate would look absurd on that slide.
Never choose an object tied to a different country, culture or era than the deck (no Soviet coin in a deck
about Spain, no Chinese vessel in a deck about Mexico). Prefer variety: use one model on at most 3 slides —
give each slide its own fitting object, and always give 2 different alternatives.
Give up to 2 alternative codes.
Prefer the same model on consecutive slides about the same object (it will smoothly move between slides).
Among fitting candidates always pick the most visually attractive one: colourful, detailed, recognizable,
complete objects (a painted statue, a ship, a full building, an animal, an organ). Avoid plain grey rocks,
broken fragments, dull stone slabs and shapeless lumps unless the slide is specifically about that exact item.
"labels": 0-4 names of visible parts OF THE CHOSEN MODEL that this slide's text mentions (e.g. for a heart:
"Left ventricle", "Aorta"), written in the deck's language ({language}), 1-3 words each, copied from the slide's
wording when possible. Empty when the slide does not discuss parts or the model has no distinct parts.
Return ONLY JSON: {{"slides": [{{"n": 1, "model": "c3" or null, "alt": ["c5"], "labels": ["..."]}}]}}"""


def _deck_lines(slides: Sequence[dict], limit: int = 420) -> str:
    out = []
    for s in slides:
        body = re.sub(r"\s+", " ", s.get("text") or "")[:limit]
        out.append(f"Slide {s['n']}: TITLE: {s.get('title') or '-'} | TEXT: {body or '-'}")
    return "\n".join(out)


def understand(slides: Sequence[dict]) -> Dict:
    data = ai.call_json(UNDERSTAND_SYSTEM, _deck_lines(slides), 300 + 90 * len(slides), language="en",
                        model=ai.SELECT_MODEL, where="Global 3D: tahlil", temperature=0.1)
    language = str(data.get("language") or "en").strip().lower()[:2]
    if language not in LANGS:
        language = "en"
    by_n = {}
    for item in data.get("slides") or []:
        try:
            n = int(item.get("n"))
        except (TypeError, ValueError, AttributeError):
            continue
        by_n[n] = {"role": str(item.get("role") or "content")[:20],
                   "show": str(item.get("show") or "").strip()[:60],
                   "keywords": [str(k).strip()[:40] for k in (item.get("keywords") or []) if str(k).strip()][:10]}
    return {"topic": str(data.get("topic") or "").strip()[:120], "language": language, "slides": by_n}


def assign(slides: Sequence[dict], understood: Dict, candidates: Sequence[str]) -> Dict[int, Dict]:
    """{n: {"model": id|None, "alt": [id], "labels": [str]}}"""
    from services import katalog3d

    cat = katalog3d.katalog()
    codes = {f"c{i}": mid for i, mid in enumerate(candidates)}
    lines = "\n".join(f"{c} | {cat[m]['nom_uz']} | {cat[m]['nom'][:70]} | {cat[m].get('kategoriya') or cat[m]['fan']}"
                      for c, m in codes.items())
    info = understood.get("slides", {})
    deck = []
    for s in slides:
        u = info.get(s["n"], {})
        deck.append(f"Slide {s['n']} [{u.get('role', 'content')}; best object: {u.get('show') or '-'}]: "
                    f"{s.get('title') or '-'} | {re.sub(r'[ ]+', ' ', s.get('text') or '')[:300]}")
    language = understood.get("language") or "en"
    data = ai.call_json(ASSIGN_SYSTEM.format(language=language),
                        f"Deck topic: {understood.get('topic')}\n\nSlides:\n" + "\n".join(deck)
                        + f"\n\nCandidates:\n{lines}\n", 200 + 70 * len(slides), language="en",
                        model=ai.SELECT_MODEL, where="Global 3D: tanlov", temperature=0.1)
    out: Dict[int, Dict] = {}
    for item in data.get("slides") or []:
        try:
            n = int(item.get("n"))
        except (TypeError, ValueError, AttributeError):
            continue
        model = codes.get(str(item.get("model") or "").strip())
        alt = [codes[c] for c in (str(a).strip() for a in item.get("alt") or []) if c in codes and codes[c] != model]
        labels = []
        for label in item.get("labels") or []:
            label = re.sub(r"\s+", " ", str(label)).strip()[:32]
            if label and label.lower() not in {x.lower() for x in labels}:
                labels.append(label)
        out[n] = {"model": model, "alt": alt[:2], "labels": labels[:MAX_LABELS] if model else []}
    return out


def fallback(slides: Sequence[dict], candidates: Sequence[str]) -> Dict[int, Dict]:
    """AIsiz: slayd matnida model nomining so'zi bo'lsa — o'sha model (ko'rsatkichsiz)."""
    from services import katalog3d
    from services.kat3d.qidiruv import _match, _tokens

    cat = katalog3d.katalog()
    out: Dict[int, Dict] = {}
    for s in slides:
        words = _tokens(f"{s.get('title', '')} {s.get('text', '')}")
        best, best_score = None, 0
        for mid in candidates:
            name = _tokens(cat[mid].get("nom", "") + " " + cat[mid].get("nom_uz", ""))
            score = sum(1 for t in name for w in words if _match(w, t))
            if score > best_score:
                best, best_score = mid, score
        out[s["n"]] = {"model": best, "alt": [], "labels": []}
    return out


def candidates(understood: Dict, slides: Sequence[dict], limit: int = 40) -> List[str]:
    """Katalogdan nomzodlar: butun mavzu bo'yicha AI tanlovi + har slayd kalit so'zlari bo'yicha ball."""
    from services.kat3d import qidiruv

    topic = understood.get("topic") or " ".join((s.get("title") or "") for s in slides[:3])
    pool: List[str] = []
    try:
        top = qidiruv.top(topic, "en")
        pool.extend(top.get("ids") or [])
        pool.extend(top.get("choices") or [])
    except Exception as exc:                                # noqa: BLE001
        log.warning("Global 3D: mavzu bo'yicha qidiruv bo'lmadi: %s", exc)
    for n, item in sorted((understood.get("slides") or {}).items()):
        if not item.get("show"):
            continue
        for _, mid in qidiruv.score(item["show"], item.get("keywords") or [], limit=5):
            pool.append(mid)
    seen, out = set(), []
    for mid in pool:
        if mid not in seen:
            seen.add(mid)
            out.append(mid)
    return out[:limit]


def spread(picks: Dict[int, Dict], limit: int = 3) -> Dict[int, Dict]:
    """Bir model ko'pi bilan `limit` slaydda: ortiqchasiga muqobil model, muqobili ham band bo'lsa — o'sha slaydga
    3D qo'yilmaydi (bir xil model har slaydda takrorlansa taqdimot zerikarli ko'rinadi)."""
    used: Dict[str, int] = {}
    for n in sorted(picks):
        item = picks[n]
        mid = item.get("model")
        if not mid:
            continue
        if used.get(mid, 0) >= limit:
            spare = next((a for a in item.get("alt") or [] if used.get(a, 0) < limit), None)
            if spare:
                item["alt"] = [mid] + [a for a in item["alt"] if a != spare]
                item["model"], item["labels"] = spare, []
                mid = spare
            else:
                item["model"], item["labels"] = None, []
                continue
        used[mid] = used.get(mid, 0) + 1
    return picks
