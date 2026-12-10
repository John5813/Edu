"""«Global 3D»: chet ellik mijoz tayyor taqdimotini (Canva, PowerPoint, Google Slides → PPTX) yuklaydi, biz har
slaydga mavzuga mos haqiqiy 3D model, kerak bo'lsa qismlariga ko'rsatkich va Morph o'tishini qo'shamiz.

Mijozning matni o'zgarmaydi — faqat joylashuvi (joy yetmasa mazmun bir tomonga proporsional yig'iladi).

Oqim (sayt, `/3d` — alohida havola, o'zbek saytiga ta'sir qilmaydi):
  1. `save_upload` — fayl tekshiriladi va saqlanadi;
  2. `analyze` (fonda): sahifalar chiziladi (LibreOffice), har slaydda bo'sh joy topiladi, AI mavzu va modellarni
     tanlaydi, bitta namuna slayd haqiqatan yig'ilib chiziladi — mijoz to'lovdan OLDIN natijani ko'radi;
  3. mijoz modelni almashtiradi yoki slayddan olib tashlaydi, to'laydi (kartaga, chek bilan — admin tasdiqlaydi);
  4. `build` — to'liq taqdimot (web_jobs orqali, `web_kinds_global3d`).

Fayllar (24 soat, keyin o'chadi): `data/global3d/<id>/` — original.bin → source.pptx (intake), pages/, meta.json, before/NN.jpg, sample.jpg, after/NN.jpg.
"""
import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from typing import Callable, Dict, List, Optional, Sequence

log = logging.getLogger(__name__)

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STORE = os.getenv("GLOBAL3D_DIR") or os.path.join(_ROOT, "data", "global3d")
MAX_BYTES = 60 * 1024 * 1024
MAX_SLIDES = 60
KEEP_HOURS = 24             # ish papkasi (yuklangan fayl, sahifa rasmlari) serverda shuncha turadi — fayllar saqlanmaydi
THUMB_W = 960
_ID = re.compile(r"^[0-9a-f]{32}$")
_locks: Dict[str, threading.Lock] = {}
_running: Dict[str, asyncio.Task] = {}

# Narx dollarda (mijoz shu summani ko'radi), ichkarida so'mga o'giriladi (balans so'mda). Admin `/global narx`,
# `/global yangi`, `/global min` bilan o'zgartiradi:
#   - tayyor taqdimotga 3D qo'shish — har qanday hajm uchun bir xil narx (standart $1);
#   - yangi 3D taqdimot yaratish — bir xil narx (standart $2);
#   - kartaga o'tkazmada hisob kamida shuncha to'ldiriladi (standart $3): xorijiy o'tkazma komissiyasi $1-3 bo'ladi,
#     har $1 uchun alohida chek tekshirish ham og'ir — ortgani balansda qoladi va keyingi taqdimotlarga ishlatiladi.
DEFAULT_PRICE_USD = 1.0
DEFAULT_NEW_PRICE_USD = 2.0
DEFAULT_MIN_TOPUP_USD = 3.0
DEFAULT_USD_RATE = 12800
# Mijozga taxminiy summa o'z valyutasida (rus va qozoq talabalari rubl/tengeda hisoblaydi). `/global rubl`, `tenge`.
DEFAULT_RUB = 80
DEFAULT_KZT = 510
# Visa kartalar (hamma davlatlardan Visa Direct / Paysend). `/global visa` bilan almashtiriladi.
DEFAULT_VISA = ("4278320029400438", "4231200008700782")


class UploadError(ValueError):
    def __init__(self, message: str, code: str = "bad_file"):
        super().__init__(message)
        self.code = code


def _float_setting(key: str, env: str, default: float, low: float, high: float) -> float:
    try:
        value = float(os.getenv(env) or _setting(key) or default)
    except ValueError:
        return default
    return min(high, max(low, value))


def money(usd: float) -> str:
    """1.0 → "1", 1.5 → "1.50"."""
    return str(int(usd)) if float(usd).is_integer() else f"{usd:.2f}"


def price_usd(slides: int = 0) -> float:
    """Tayyor taqdimotga 3D qo'shish narxi (slaydlar soniga bog'liq emas)."""
    return _float_setting("g3d_price", "GLOBAL3D_PRICE_USD", DEFAULT_PRICE_USD, 0.5, 100)


def new_price_usd() -> float:
    """Yangi 3D taqdimot yaratish narxi."""
    return _float_setting("g3d_new_price", "GLOBAL3D_NEW_PRICE_USD", DEFAULT_NEW_PRICE_USD, 0.5, 100)


def min_topup_usd() -> float:
    return _float_setting("g3d_min", "GLOBAL3D_MIN_TOPUP_USD", DEFAULT_MIN_TOPUP_USD, 0, 100)


def usd_rate() -> int:
    try:
        return max(1000, int(os.getenv("GLOBAL3D_USD_RATE") or _setting("g3d_rate") or DEFAULT_USD_RATE))
    except ValueError:
        return DEFAULT_USD_RATE


def to_uzs(usd: float) -> int:
    return int(round(usd * usd_rate() / 100.0)) * 100


def price_uzs(slides: int = 0) -> int:
    return to_uzs(price_usd(slides))


def new_price_uzs() -> int:
    return to_uzs(new_price_usd())


def portal_domain() -> str:
    """3D Slides ning alohida domeni (sayt ildizida ochiladi). `GLOBAL3D_DOMAIN=` — bo'sh qilsa, o'chadi."""
    value = os.getenv("GLOBAL3D_DOMAIN")
    return (value if value is not None else "slides3d.cloud").strip().lower().rstrip("/")


def move_on() -> bool:
    """edufayl.org/3d (va eski reklama havolalari) yangi domenga yo'naltiriladimi. Standart — yo'q: domen (DNS va
    SSL) ishga tushgach `/admin2` → «🌐 Yangi domen» bilan yoqiladi."""
    value = (os.getenv("GLOBAL3D_MOVE") or _setting("g3d_move") or "0").strip().lower()
    return bool(portal_domain()) and value not in ("0", "off", "no", "false")


def upgrade_on() -> bool:
    """«Tayyor taqdimotga 3D qo'shish» saytda ko'rinadimi. Standart — yashirin (kod va API ishlaydi, faqat oynada
    yo'q): sifati hali yetarli emas. `/admin2` → «⬆️ Tayyor taqdimotga 3D» yoki `/global tayyor on`."""
    value = (os.getenv("GLOBAL3D_UPGRADE") or _setting("g3d_upgrade") or "0").strip().lower()
    return value not in ("0", "off", "no", "false")


def free_first() -> bool:
    """Har akkauntning birinchi «3D qo'shish» buyurtmasi bepulmi (reklama sinovi uchun; `/global tekin off`)."""
    value = (os.getenv("GLOBAL3D_FREE_FIRST") or _setting("g3d_free") or "1").strip().lower()
    return value not in ("0", "off", "no", "false")


def local_rates() -> Dict[str, float]:
    return {"rub": _float_setting("g3d_rub", "GLOBAL3D_RUB", DEFAULT_RUB, 1, 10000),
            "kzt": _float_setting("g3d_kzt", "GLOBAL3D_KZT", DEFAULT_KZT, 1, 100000)}


_settings: Dict[str, str] = {}
SETTING_KEYS = ("g3d_visa", "g3d_humo", "g3d_owner", "g3d_rate", "g3d_price", "g3d_new_price", "g3d_min",
                "g3d_rub", "g3d_kzt", "g3d_free", "g3d_upgrade", "g3d_move")


def _setting(key: str) -> str:
    return _settings.get(key, "")


async def load_settings() -> Dict[str, str]:
    """Admin `/global` buyrug'i bilan o'zgartiradigan sozlamalar (karta raqamlari, kurs) — bazadan xotiraga."""
    from database.database import Database

    for key in SETTING_KEYS:
        try:
            _settings[key] = (await Database.get_bot_setting(key)) or ""
        except Exception:                                   # noqa: BLE001
            pass
    return dict(_settings)


def cards() -> List[Dict[str, str]]:
    """Chet ellik mijozga ko'rsatiladigan kartalar: Visa (hamma davlatlar) va Humo/Uzcard (Rossiya, MDH)."""
    import config
    from services.receipts.web import card_view

    visa = _setting("g3d_visa") or os.getenv("GLOBAL3D_VISA_CARD", "") or ",".join(DEFAULT_VISA)
    humo = _setting("g3d_humo") or os.getenv("GLOBAL3D_HUMO_CARD", "") or config.PAYMENT_CARD
    out = []
    for number in re.split(r"[,;\s]*[,;][,;\s]*", visa):     # bir nechta Visa — vergul bilan
        digits = re.sub(r"\D", "", number)
        if digits:
            out.append({"kind": "visa", "number": card_view(digits)})
    if humo:
        out.append({"kind": "humo", "number": card_view(humo)})
    return out


def owner() -> str:
    import config
    return _setting("g3d_owner") or os.getenv("GLOBAL3D_CARD_OWNER", "") or config.PAYMENT_CARD_OWNER


# ─────────────────────────────────────────────────────────────────── saqlash

def folder(upload_id: str) -> str:
    if not _ID.match(upload_id or ""):
        raise UploadError("Unknown file", "not_found")
    return os.path.join(STORE, upload_id)


def _lock(upload_id: str) -> threading.Lock:
    return _locks.setdefault(upload_id, threading.Lock())


def load(upload_id: str) -> Optional[Dict]:
    try:
        with open(os.path.join(folder(upload_id), "meta.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, UploadError):
        return None


def save(upload_id: str, meta: Dict) -> None:
    path = os.path.join(folder(upload_id), "meta.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False)
    os.replace(tmp, path)


def update(upload_id: str, **changes) -> Dict:
    with _lock(upload_id):
        meta = load(upload_id) or {}
        meta.update(changes)
        save(upload_id, meta)
        return meta


def owned(upload_id: str, telegram_id: int) -> Optional[Dict]:
    meta = load(upload_id) if _ID.match(upload_id or "") else None
    if not meta or int(meta.get("owner", 0)) != int(telegram_id):
        return None
    return meta


NEW_SIZES = (5, 8, 10, 12, 15)


def create_project(telegram_id: int, topic: str, language: str, slides: int, preferences: str = "", author: str = "",
                   models: Sequence[str] = (), group: str = "", university: str = "", style: str = "",
                   volume: str = "") -> str:
    """Yangi 3D taqdimot buyurtmasi uchun loyiha (yuklama bilan bir xil ro'yxatda, to'lov va holat bir xil)."""
    upload_id = uuid.uuid4().hex
    os.makedirs(folder(upload_id), exist_ok=True)
    save(upload_id, {"id": upload_id, "owner": int(telegram_id), "type": "new", "name": topic[:120], "topic": topic,
                     "language": language, "slides": int(slides), "preferences": preferences, "author": author,
                     "group": group, "university": university, "style": style, "volume": volume,
                     "models": list(models)[:12], "status": "ready", "created": time.time()})
    return upload_id


def clean_name(name: str) -> str:
    base = os.path.splitext(os.path.basename(name or ""))[0]
    base = re.sub(r"[^\w\- ]+", "", base, flags=re.UNICODE).strip()
    return (base or "Presentation")[:60]


ACCEPTED = (".pptx", ".pptm", ".ppsx", ".potx", ".ppt", ".odp", ".key", ".pdf", ".zip", ".html", ".htm",
            ".png", ".jpg", ".jpeg", ".webp")


def save_upload(telegram_id: int, data: bytes, filename: str) -> str:
    """Faylni qabul qiladi (turi baytlardan aniqlanadi) va ish papkasiga qo'yadi. Har xil turdagi faylni .pptx ga
    keltirish (`intake`) og'ir — u fonda, tahlilning birinchi bosqichida bajariladi. `UploadError` — tushunarli sabab."""
    from . import intake

    if not data:
        raise UploadError("The file is empty.", "empty")
    if len(data) > MAX_BYTES:
        raise UploadError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.", "too_big")
    kind = intake.sniff(data, filename)
    if kind == "unknown":
        raise UploadError("We can't read this file type. Upload a presentation: .pptx, .ppt, .odp, .key, PDF, "
                          "slide images or HTML.", "format")
    upload_id = uuid.uuid4().hex
    path = folder(upload_id)
    os.makedirs(path, exist_ok=True)
    with open(os.path.join(path, "original.bin"), "wb") as fh:
        fh.write(data)
    save(upload_id, {"id": upload_id, "owner": int(telegram_id), "name": clean_name(filename), "slides": 0,
                     "file": os.path.basename(filename or "")[:120], "kind": kind,
                     "created": time.time(), "status": "queued", "stage": "queued", "progress": 2, "error": ""})
    return upload_id


def prepare_sync(upload_id: str) -> Dict:
    """Asl fayl → source.pptx (bir marta). Qaytaradi: {"mode", "kind", "pages"}. `intake.IntakeError` — sabab."""
    from . import intake

    meta = load(upload_id) or {}
    base = folder(upload_id)
    src = os.path.join(base, "source.pptx")
    if os.path.exists(src):
        return {"mode": meta.get("mode", "pptx"), "kind": meta.get("kind", "pptx"), "pages": []}
    with open(os.path.join(base, "original.bin"), "rb") as fh:
        data = fh.read()
    work = intake.workdir()
    try:
        got = intake.normalize(data, meta.get("file") or "presentation.pptx", work, MAX_SLIDES)
        count = intake.opens(got.pptx)
        if not count:
            raise intake.IntakeError("We could not open this presentation. Please export it again as .pptx or PDF.")
        if count > MAX_SLIDES:
            raise intake.IntakeError(f"Up to {MAX_SLIDES} slides per presentation, please.", "too_many")
        with open(src, "wb") as fh:
            fh.write(got.pptx)
        pages = []
        if got.pages:                                       # rasm rejimi: sahifa rasmlari AI ko'zi uchun saqlanadi
            keep = os.path.join(base, "pages")
            os.makedirs(keep, exist_ok=True)
            for k, page in enumerate(got.pages, 1):
                dst = os.path.join(keep, f"{k:03d}.png")
                shutil.copyfile(page, dst)
                pages.append(dst)
        update(upload_id, slides=count, mode=got.mode, kind=got.kind)
        try:
            os.remove(os.path.join(base, "original.bin"))   # asl nusxa kerak emas — serverda saqlanmaydi
        except OSError:
            pass
        return {"mode": got.mode, "kind": got.kind, "pages": pages}
    finally:
        intake.cleanup(work)


def io_bytes(data: bytes):
    import io
    return io.BytesIO(data)


# ───────────────────────────────────────────────────────────────── tahlil

STAGES = {"queued": "In the queue", "reading": "Reading your slides", "thinking": "Understanding your topic",
          "matching": "Choosing 3D models", "design": "Redesigning slides", "sample": "Building a sample slide", "ready": "Ready", "failed": "Failed"}


def _thumb(png: str, out: str) -> None:
    from PIL import Image

    with Image.open(png) as im:
        im = im.convert("RGB")
        h = int(im.height * THUMB_W / max(1, im.width))
        im.resize((THUMB_W, h), Image.LANCZOS).save(out, "JPEG", quality=82, optimize=True)


def render_pages(pptx: str, work: str) -> List[str]:
    from services import web_decks
    return web_decks.pptx_previews(pptx, work)


def _darkness(png: str, spot_frac: Dict[str, float]) -> bool:
    from PIL import Image
    import numpy as np

    with Image.open(png) as im:
        gray = np.asarray(im.convert("L").resize((160, 90)), dtype=np.float32)
    if spot_frac and spot_frac.get("w"):
        x0, y0 = int(spot_frac["x"] * 160), int(spot_frac["y"] * 90)
        x1, y1 = max(x0 + 1, int((spot_frac["x"] + spot_frac["w"]) * 160)), max(y0 + 1, int((spot_frac["y"] + spot_frac["h"]) * 90))
        region = gray[max(0, y0):min(90, y1), max(0, x0):min(160, x1)]
        if region.size:
            return float(np.median(region)) < 110
    return float(np.median(gray)) < 110


def _spot_dict(spot, W: float, H: float) -> Dict:
    return {"mode": spot.mode, "x": spot.x, "y": spot.y, "w": spot.w, "h": spot.h, "scale": spot.scale,
            "side": spot.side, "content": list(spot.content), "reason": spot.reason, "frac": spot.frac(W, H),
            "content_frac": [spot.content[0] / W, spot.content[1] / H, spot.content[2] / W, spot.content[3] / H]
            if spot.mode == "side" else None}


def spot_of(d: Dict):
    from .slides import Spot

    return Spot(d["mode"], d["x"], d["y"], d["w"], d["h"], d.get("scale", 1.0), d.get("side", "left"),
                tuple(d.get("content") or (0, 0, 0, 0)), d.get("reason", ""))


def analyze_sync(upload_id: str, progress: Callable[[str, int], None]) -> Dict:
    from pptx import Presentation

    from . import intake, planner, redesign, slides as sl

    progress("reading", 6)
    try:
        prepared = prepare_sync(upload_id)
    except intake.IntakeError as exc:
        return {"ok": False, "error": str(exc), "code": exc.code}
    meta = load(upload_id) or {}
    src = os.path.join(folder(upload_id), "source.pptx")
    progress("reading", 12)
    prs = Presentation(src)
    W, H, infos = sl.read(prs)
    if prepared.get("mode") == "image":
        # Rasm rejimi: slayd matni rasmda — AI ko'zi bilan o'qiladi; slayd rasmi «mazmun» hisoblanadi (fon emas),
        # bo'sh joy bo'lmasa u bir chetga yig'iladi va yoniga 3D model qo'yiladi.
        pages = prepared.get("pages") or sorted(
            os.path.join(folder(upload_id), "pages", f) for f in os.listdir(os.path.join(folder(upload_id), "pages")))
        progress("reading", 18)
        texts = intake.read_slides(pages)
        for info, got in zip(infos, texts):
            info.title = got.get("title") or info.title
            info.text = "\n".join(x for x in (got.get("title"), got.get("text")) if x)[:1500]
            info.has_text = bool(info.text)
            for block in info.blocks:
                block.background = False
                if block.kind == "picture" and not block.text:
                    block.text = info.text[:600]
    work = tempfile.mkdtemp(prefix="g3d_")
    try:
        pages = render_pages(src, work)
        before = os.path.join(folder(upload_id), "before")
        os.makedirs(before, exist_ok=True)
        for k, png in enumerate(pages, 1):
            _thumb(png, os.path.join(before, f"{k:02d}.jpg"))
        progress("reading", 30)
        slide_rows = []
        for info, slide in zip(infos, prs.slides):
            png = pages[info.index] if info.index < len(pages) else None
            busy = sl.busy_from_image(png) if png else None
            spot = sl.find_spot(info, W, H, busy, sl.smallest_font(slide))
            frac = spot.frac(W, H)
            slide_rows.append({"n": info.index + 1, "title": info.title, "text": info.text[:1200],
                               "spot": _spot_dict(spot, W, H), "dark": _darkness(png, frac) if png else False,
                               "flat": not info.has_text})
        progress("thinking", 40)
        brief = [{"n": r["n"], "title": r["title"], "text": r["text"]} for r in slide_rows]
        try:
            understood = planner.understand(brief)
        except Exception as exc:                            # noqa: BLE001
            log.warning("Global 3D: AI tahlili bo'lmadi: %s", exc)
            understood = {"topic": " ".join(r["title"] for r in slide_rows[:2])[:120], "language": "en", "slides": {}}
        progress("matching", 55)
        pool = planner.candidates(understood, brief)
        picks: Dict[int, Dict] = {}
        if pool:
            try:
                picks = planner.assign(brief, understood, pool)
            except Exception as exc:                        # noqa: BLE001
                log.warning("Global 3D: AI tanlovi bo'lmadi: %s", exc)
                picks = planner.fallback(brief, pool)
        picks = planner.spread(picks)
        smart = redesign_on() and prepared.get("mode") != "image"
        for row in slide_rows:
            role = (understood.get("slides", {}).get(row["n"]) or {}).get("role", "content")
            pick = picks.get(row["n"]) or {}
            row["role"] = role
            # AI dizayner joyni o'zi ochadi — «joy yo'q» slayd ham model oladi (reja `keep` bo'lsa keyin olinadi)
            row["model"] = pick.get("model") if smart or row["spot"]["mode"] != "skip" else None
            row["alt"] = [m for m in [pick.get("model")] + list(pick.get("alt") or []) if m]
            row["labels"] = list(pick.get("labels") or [])
            if role in ("end", "references", "qa", "agenda") and not pick.get("model"):
                row["model"] = None
        design: Dict[str, Dict] = {}
        if smart and any(r["model"] for r in slide_rows):
            progress("design", 62)
            try:
                plans = redesign.plan_deck(prs, pages, slide_rows, understood.get("topic", ""))
                design = {str(n): plan for n, plan in plans.items()}
            except Exception as exc:                        # noqa: BLE001
                log.warning("Global 3D: AI dizayner ishlamadi: %s", exc, exc_info=True)
            for row in slide_rows:
                plan = design.get(str(row["n"])) or {}
                if row["spot"]["mode"] == "skip" and plan.get("layout") not in ("split", "photo_split"):
                    row["model"] = None
        meta.update(W=W, H=H, topic=understood.get("topic", ""), language=understood.get("language", "en"),
                    rows=slide_rows, pool=pool[:30], dark=sum(r["dark"] for r in slide_rows) > len(slide_rows) / 2,
                    design=design)
        save(upload_id, meta)
        chosen = [r for r in slide_rows if r["model"]]
        if not chosen:
            return {"ok": False, "error": "We could not find fitting 3D models for this presentation's topic yet. "
                                          "You have not been charged.", "code": "no_3d"}
        progress("sample", 70)
        sample_n = _sample_slide(slide_rows, design)
        try:
            sample_png = build_sync(upload_id, {r["n"]: r["model"] for r in slide_rows}, True,
                                    only={sample_n}, render=True, work=work)
            if sample_png:
                _thumb(sample_png, os.path.join(folder(upload_id), "sample.jpg"))
                update(upload_id, sample=sample_n)
        except Exception as exc:                            # noqa: BLE001
            log.warning("Global 3D: namuna slayd yig'ilmadi (%s): %s", upload_id, exc, exc_info=True)
        return {"ok": True}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def redesign_on() -> bool:
    """AI dizayner yoqilganmi (`GLOBAL3D_REDESIGN=0` — o'chiq; standart — yoqiq)."""
    value = (_setting("global3d_redesign") or os.getenv("GLOBAL3D_REDESIGN") or "1").strip().lower()
    return value not in ("0", "off", "no", "false")


def _sample_slide(rows: Sequence[Dict], design: Optional[Dict] = None) -> int:
    design = design or {}

    def score(r):
        smart = (design.get(str(r["n"])) or {}).get("layout") in ("split", "photo_split")
        return ((3 if smart else 0) + (2 if r["labels"] else 0) + (1 if r["spot"]["mode"] == "free" else 0) + (1 if r.get("role") == "content" else 0),
                -r["n"])
    return max((r for r in rows if r["model"]), key=score)["n"]


async def analyze(upload_id: str) -> None:
    """Fonda tahlil (bir vaqtda bitta yuklama — og'ir ish botdagi umumiy navbatga xalaqit bermasin)."""
    loop = asyncio.get_running_loop()

    def progress(stage: str, value: int) -> None:
        update(upload_id, status="running", stage=stage, progress=value)

    try:
        async with _analysis_slot():
            update(upload_id, status="running", stage="reading", progress=5)
            result = await loop.run_in_executor(None, analyze_sync, upload_id, progress)
        if result.get("ok"):
            update(upload_id, status="ready", stage="ready", progress=100)
        else:
            update(upload_id, status="failed", stage="failed", error=result.get("error", ""), code=result.get("code", ""))
    except Exception as exc:                                # noqa: BLE001
        log.exception("Global 3D: tahlil bajarilmadi (%s): %s", upload_id, exc)
        update(upload_id, status="failed", stage="failed",
               error="We could not process this presentation. Please try another export (.pptx).", code="error")


_slot: Optional[asyncio.Semaphore] = None


def _analysis_slot() -> asyncio.Semaphore:
    global _slot
    if _slot is None:
        _slot = asyncio.Semaphore(max(1, int(os.getenv("GLOBAL3D_ANALYSIS") or 1)))
    return _slot


def start_analysis(upload_id: str) -> None:
    task = asyncio.get_running_loop().create_task(analyze(upload_id))
    _running[upload_id] = task
    task.add_done_callback(lambda _t: _running.pop(upload_id, None))


# ───────────────────────────────────────────────────────────────── yig'ish

def _drop_slides(prs, keep: set) -> None:
    """Faqat `keep` (0 dan) slaydlari qoladi — namuna sahifani tez chizish uchun."""
    sld_ids = prs.slides._sldIdLst
    for index, sld in reversed(list(enumerate(list(sld_ids)))):
        if index not in keep:
            rid = sld.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            prs.part.drop_rel(rid)
            sld_ids.remove(sld)


def build_sync(upload_id: str, picks: Dict[int, Optional[str]], labels: bool, *, only: Optional[set] = None,
               render: bool = False, work: Optional[str] = None, out_path: Optional[str] = None) -> Optional[str]:
    """Taqdimotni yig'adi. `only` — faqat shu slaydlar (raqamlar 1 dan); `render` — namunaning sahifa rasmi (PNG yo'li).
    Aks holda — tayyor PPTX yo'li."""
    from pptx import Presentation

    from . import place, redesign, slides as sl
    from services.kat3d import yukla

    meta = load(upload_id) or {}
    rows = {r["n"]: r for r in meta.get("rows") or []}
    wanted = {n: mid for n, mid in picks.items() if mid and n in rows and (only is None or n in only)}
    if wanted:
        ready = set(yukla.ensure(list(dict.fromkeys(wanted.values())), timeout=900))
        wanted = {n: mid for n, mid in wanted.items() if mid in ready}
    prs = Presentation(os.path.join(folder(upload_id), "source.pptx"))
    W, H, infos = sl.read(prs)
    ctx = place.Ctx(prs, meta.get("language") or "en")
    cache = meta.get("anchors") or {}
    ctx.anchor_cache = {tuple(tuple(x) if isinstance(x, list) else x for x in json.loads(k)): [tuple(p) for p in v]
                        for k, v in cache.items()}
    designs = meta.get("design") or {}
    moved: Dict[int, List[int]] = {}
    for info, slide in zip(infos, list(prs.slides)):
        n = info.index + 1
        mid = wanted.get(n)
        row = rows.get(n)
        if not mid or not row:
            continue
        spot = spot_of(row["spot"])
        plan = designs.get(str(n)) or designs.get(n)
        snap = sl.snapshot(slide)
        done = None
        if plan and plan.get("layout") in ("split", "photo_split"):
            # AI dizayner: slayd qaytadan joylashtiriladi (so'zlar o'zgarmaydi); sig'masa — eski usul
            try:
                done = redesign.apply(slide, redesign.Plan.of(plan), W, H)
            except Exception as exc:                        # noqa: BLE001
                log.warning("Global 3D: %d-slayd qayta joylanmadi (%s): %s", n, upload_id, exc, exc_info=True)
                slide.part._element = snap
                done = None
            if done:
                moved[n] = done.moved
                spot = sl.Spot("free", *done.zone, reason="redesign")
        if spot.mode == "skip":
            continue
        try:
            if spot.mode == "side":
                sl.make_room(slide, spot, info)
            texts = list(row.get("labels") or []) if labels and mid == (row.get("alt") or [None])[0] else []
            count = ctx.seen.get(mid, 0)
            ctx.seen[mid] = count + 1
            rot = place.BASE_ROT if texts else (place.BASE_ROT[0], place.BASE_ROT[1] + place.SWING[count % len(place.SWING)],
                                                 place.BASE_ROT[2])
            picture, alpha = place.framed_pictures(ctx, mid, rot)
            obj = place.object_box(alpha)
            col = max((place._label_w(x, 2.1) for x in texts), default=0) + 0.3
            frame, use_labels = _frame(spot, bool(texts), W, H, obj, col)
            model_sid = place.place_model(ctx, slide, mid, *frame, rot, picture)
            if done and done.accent:
                redesign.backdrop(slide, frame, obj, done.accent, model_sid)
            groups = []
            if use_labels:
                anchors = place.locate(ctx, mid, rot, picture, alpha, texts)
                groups = place.draw_labels(slide, texts, anchors, frame, (spot.x, spot.y, spot.w, spot.h),
                                           bool(row.get("dark")), obj)
            if done:
                redesign.text_on_top(slide, done.moved)
            place.add_morph(slide)
            place.animate(slide, groups)
        except Exception as exc:                            # noqa: BLE001
            log.warning("Global 3D: %d-slayd o'zgartirilmadi (%s): %s", n, upload_id, exc, exc_info=True)
            slide.part._element = snap
    if ctx.anchor_cache:
        update(upload_id, anchors={json.dumps(list(k)): v for k, v in ctx.anchor_cache.items()})
    if render and only:
        _drop_slides(prs, {n - 1 for n in only})
        own = work is None
        work = work or tempfile.mkdtemp(prefix="g3d_")
        path = os.path.join(work, "sample.pptx")
        prs.save(path)
        sub = os.path.join(work, "sample_pages")
        pages = render_pages(path, sub)
        result = pages[0] if pages else None
        if own and result:
            keep = os.path.join(folder(upload_id), "sample.png")
            shutil.copy(result, keep)
            shutil.rmtree(work, ignore_errors=True)
            return keep
        return result
    place.credits_slide(ctx, bool(meta.get("dark")))
    out_path = out_path or os.path.join(folder(upload_id), "result.pptx")
    prs.save(out_path)
    if moved:
        try:
            redesign.polish(out_path, moved)
        except Exception as exc:                            # noqa: BLE001
            log.warning("Global 3D: kontrast tekshiruvi bo'lmadi (%s): %s", upload_id, exc, exc_info=True)
    return out_path


def _frame(spot, labels: bool, W: float, H: float, obj=(0.2, 0.2, 0.8, 0.8), col: float = 1.6):
    """Model ramkasi (x, y, size): ko'rinadigan obyekt (`obj` — ramkadagi ulushi) hududga to'la sig'adi; yozuvlar
    bo'lsa — obyektning ikki (yoki bir) yonida ustun qoladi. Ramkaning bo'sh cheti hududdan chiqishi mumkin."""
    from .slides import MIN_MODEL

    rx, ry, rw, rh = spot.x, spot.y, spot.w, spot.h
    ox0, oy0, ox1, oy1 = obj
    ow, oh = max(0.05, ox1 - ox0), max(0.05, oy1 - oy0)
    ocx, ocy = (ox0 + ox1) / 2, (oy0 + oy1) / 2

    def fit(width: float, centre_x: float):
        size = min(width / ow, rh * 0.96 / oh, H * 1.05)
        x = centre_x - ocx * size
        y = ry + rh / 2 - ocy * size
        return x, y, size

    if labels:
        col = min(2.4, max(1.2, col))
        both = rw - 2 * col
        if both * oh / ow >= MIN_MODEL * H * 0.62:
            return fit(both, rx + rw / 2), True
        one = rw - col
        if one * oh / ow >= MIN_MODEL * H * 0.62:
            centre = rx + col + one / 2 if spot.side != "right" else rx + one / 2
            return fit(one, centre), True
    return fit(rw * 0.96, rx + rw / 2), False


def render_after(upload_id: str, pptx: str, job_id: str) -> int:
    """Tayyor taqdimot sahifalari (saytda ko'rish uchun): after/<job>/NN.jpg"""
    out = os.path.join(folder(upload_id), "after", job_id)
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="g3d_after_")
    try:
        pages = render_pages(pptx, work)
        for k, png in enumerate(pages, 1):
            _thumb(png, os.path.join(out, f"{k:02d}.jpg"))
        return len(pages)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def purge_old(keep: Sequence[str] = ()) -> int:
    """KEEP_HOURS dan eski ish papkalari o'chiriladi: serverda mijoz fayli saqlanmaydi (tayyor fayl — faqat yopiq
    Telegram guruhida). `keep` — to'lovi tekshirilayotgan buyurtmalar papkasi (tasdiqlangach shundan yig'iladi)."""
    if not os.path.isdir(STORE):
        return 0
    limit = time.time() - KEEP_HOURS * 3600
    keep = set(keep or ())
    gone = 0
    for name in os.listdir(STORE):
        path = os.path.join(STORE, name)
        try:
            if _ID.match(name) and name not in keep and os.path.getmtime(path) < limit:
                shutil.rmtree(path, ignore_errors=True)
                gone += 1
        except OSError:
            pass
    cut = os.path.join(STORE, "_cut")                       # model rasmlari keshi (mijozniki emas) — 7 kun
    if os.path.isdir(cut):
        for name in os.listdir(cut):
            try:
                if os.path.getmtime(os.path.join(cut, name)) < time.time() - 7 * 86400:
                    os.remove(os.path.join(cut, name))
            except OSError:
                pass
    return gone
