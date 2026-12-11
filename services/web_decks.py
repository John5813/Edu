"""Saytda yaratilgan zamonaviy taqdimotning saqlangan nusxasi: sahifalar, suratlar, tarix.

Mijoz taqdimotni yuklab olmasdan avval brauzerda varaqlab ko'radi va istalgan sahifani AI ga qayta
yozdiradi. Buning uchun taqdimotning yakuniy HTML sahifalari (PPTX bilan bir xil) va har sahifaning
surati diskda saqlanadi. Hammasi buyurtma fayli bilan birga `JOB_TTL_HOURS` dan keyin o'chadi.

Papka: `<RESULTS_DIR>/decks/<job_id>/` — `deck.json` (sahifalar, reja, tarix) va `p01.jpg` ... suratlar.
"""
import asyncio
import io
import json
import logging
import os
import re
import shutil
import tempfile
import time
from typing import Dict, List, Optional

log = logging.getLogger(__name__)

PREVIEW_W = 1280          # brauzerga beriladigan surat kengligi (16:9)
PREVIEW_H = 720
_locks: Dict[str, asyncio.Lock] = {}
_ID = re.compile(r"^[0-9a-f]{32}$")


def root() -> str:
    from services import web_jobs

    return os.path.join(web_jobs.RESULTS_DIR, "decks")


def _dir(job_id: str) -> str:
    if not _ID.match(str(job_id or "")):
        raise ValueError("noto'g'ri buyurtma raqami")
    return os.path.join(root(), job_id)


def lock(job_id: str) -> asyncio.Lock:
    """Bitta taqdimotni bir vaqtda bitta ish o'zgartiradi."""
    return _locks.setdefault(job_id, asyncio.Lock())


def exists(job_id: str) -> bool:
    try:
        return os.path.isfile(os.path.join(_dir(job_id), "deck.json"))
    except ValueError:
        return False


def load(job_id: str) -> Optional[dict]:
    try:
        with open(os.path.join(_dir(job_id), "deck.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def save(job_id: str, deck: dict) -> None:
    folder = _dir(job_id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "deck.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(deck, handle, ensure_ascii=False)
    os.replace(tmp, path)


def preview_path(job_id: str, number: int) -> str:
    return os.path.join(_dir(job_id), f"p{int(number):02d}.jpg")


def _jpeg(png_path: str, out_path: str) -> None:
    from PIL import Image

    image = Image.open(png_path).convert("RGB")
    image = image.resize((PREVIEW_W, PREVIEW_H), Image.LANCZOS)
    tmp = out_path + ".tmp"
    image.save(tmp, "JPEG", quality=82, optimize=True)
    os.replace(tmp, out_path)


def store_shots(job_id: str, shots: Dict[int, str]) -> int:
    """`{sahifa indeksi (0 dan): png yo'li}` → `pNN.jpg`. Saqlangan suratlar soni."""
    os.makedirs(_dir(job_id), exist_ok=True)
    done = 0
    for index, path in shots.items():
        try:
            _jpeg(path, preview_path(job_id, index + 1))
            done += 1
        except Exception as exc:
            log.warning("%s: %d-sahifa surati saqlanmadi: %s", job_id, index + 1, exc)
            continue
        if index == 0:
            save_thumb(job_id, path)
    return done


def thumb_path(job_id: str) -> str:
    """Muqova (1-sahifa) kichik surati: sahifa suratlari 1 soatdan keyin o'chsa ham «Fayllarim»da qoladi."""
    if not _ID.match(str(job_id or "")):
        raise ValueError("noto'g'ri buyurtma raqami")
    return os.path.join(_thumbs_dir(), f"{job_id}.jpg")


def _thumbs_dir() -> str:
    from services import web_jobs

    return os.path.join(web_jobs.RESULTS_DIR, "thumbs")


def save_thumb(job_id: str, image_path: str) -> None:
    from PIL import Image

    try:
        out = thumb_path(job_id)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with Image.open(image_path) as im:
            im = im.convert("RGB")
            im.thumbnail((480, 480))
            im.save(out + ".part", "JPEG", quality=82, optimize=True)
        os.replace(out + ".part", out)
    except Exception as exc:                                      # noqa: BLE001
        log.warning("%s: muqova surati saqlanmadi: %s", job_id, exc)


def titles_of(pages: List[str]) -> List[str]:
    from services.premium_presentation import deck_logic, html_slides

    return [deck_logic.title_of(html_slides.source_of(page) or page) for page in pages]


def _script_now() -> str:
    from services import uz_script

    return uz_script.LATIN_NEW if uz_script.current() == uz_script.LATIN_NEW else ""


def create(job_id: str, params: dict, data: dict) -> None:
    """Yangi yaratilgan taqdimotni saqlaydi (`data` — `pipeline.build_deck(deck_out=...)` natijasi)."""
    pages = list(data.get("pages") or [])
    if not pages:
        return
    shots = {}
    folder = data.get("shots_dir") or ""
    for index in range(len(pages)):
        path = os.path.join(folder, f"shot_{index + 1:02d}.png")
        if folder and os.path.exists(path):
            shots[index] = path
    deck = {
        "topic": params.get("topic", ""), "language": params.get("language", "uz"), "style": params.get("style", ""),
        "volume": params.get("volume", "kop"), "theme_key": data.get("theme_key", ""), "author": params.get("author", ""),
        "preferences": params.get("preferences", ""), "source_text": (params.get("source_text") or "")[:4000],
        "level": 2, "family": data.get("family", ""), "outline": data.get("outline") or [],
        "pages": pages, "titles": titles_of(pages), "version": 1, "history": [], "created": time.time(),
        "design_seed": data.get("design_seed"),
        # Yig'ilgandan keyingi qo'shimchalar: tahrirdan keyin PPTX qayta yig'ilganda ham qo'shilsin (avval yo'qolardi).
        "touches": {"thanks": params.get("thanks") or "", "text_anim": bool(params.get("text_anim")),
                    "theme": params.get("theme") or ""},
        # Yangi o'zbek alifbosi: keyingi tahrirlar (AI va qo'lda) ham shu yozuvda bo'ladi.
        "script": _script_now()}
    store_shots(job_id, shots)
    save(job_id, deck)
    if folder:
        shutil.rmtree(folder, ignore_errors=True)


def count(deck: dict) -> int:
    return int(deck.get("count") or len(deck.get("pages") or []))


def public(job_id: str, deck: dict) -> dict:
    """Brauzerga beriladigan qisqa ko'rinish (sahifalar HTML isiz)."""
    count_ = count(deck)
    titles = list(deck.get("titles") or [])
    kinds = list(deck.get("kinds") or [])
    shown = [os.path.exists(preview_path(job_id, n + 1)) for n in range(count_)]
    editable = not deck.get("view_only")
    charts = [0] * count_
    if editable:
        from services.premium_presentation import manual_edit
        charts = [manual_edit.count_charts(deck, n) for n in range(count_)]
    plan = editable and bool(deck.get("has_plan", count_ > 3))
    return {"count": count_, "version": int(deck.get("version") or 1), "editable": editable, "has_plan": plan,
            "text_edit": bool(deck.get("pptx_text")), "three_d": bool(deck.get("three_d")),
            "language": deck.get("language") or "uz",
            "slides": [{"n": n + 1, "title": titles[n] if n < len(titles) else "", "image": shown[n],
                        "charts": charts[n], "kind": kinds[n] if n < len(kinds) else ""} for n in range(count_)],
            "history": [h for h in list(deck.get("history") or []) if not h.get("manual")][-30:]}


# ─────────────────────────────────────────── qo'lda tahrirlash (bepul): matn, diagramma, tartib

_pptx_gen: Dict[str, int] = {}


async def manual(job_id: str, target: str, op: str, version: int, **kw) -> dict:
    """Qo'lda o'zgarishni qo'llab saqlaydi; PPTX biroz keyin fonda qayta yig'iladi. Yangi `deck` ni qaytaradi."""
    from services.premium_presentation import manual_edit

    async with lock(job_id):
        deck = load(job_id)
        if not deck:
            raise manual_edit.ManualEditError("Taqdimot topilmadi.")
        if deck.get("view_only"):
            raise manual_edit.ManualEditError("Bu taqdimotni tahrirlab bo'lmaydi.")
        if int(version or 0) != int(deck.get("version") or 1):
            raise manual_edit.ManualEditError("Taqdimot boshqa joyda o'zgargan. Sahifani yangilab, qaytadan urinib ko'ring.")
        deck.setdefault("has_plan", len(deck["pages"]) > 3)
        if op == "text":
            result = await asyncio.to_thread(manual_edit.apply_text, deck, kw["index"], kw["edits"], kw["count"])
        elif op == "chart":
            result = await asyncio.to_thread(manual_edit.apply_chart, deck, kw["index"], kw["k"], kw["spec"])
        elif op == "order":
            result = await asyncio.to_thread(manual_edit.apply_order, deck, kw["order"])
        else:
            raise manual_edit.ManualEditError("Noma'lum amal.")
        try:
            if op == "order":
                _reorder(job_id, deck, result)
            else:
                pages = list(deck["pages"])
                for index, page in result["pages"].items():
                    pages[index] = page
                deck["pages"] = pages
                await asyncio.to_thread(store_shots, job_id, result["shots"])
                if result.get("title_changed"):
                    outline = list(deck.get("outline") or [])
                    if kw["index"] < len(outline) and isinstance(outline[kw["index"]], dict):
                        outline[kw["index"]] = {**outline[kw["index"]], "title": result["title"]}
                        deck["outline"] = outline
            deck.update(titles=titles_of(deck["pages"]), version=int(deck.get("version") or 1) + 1, pptx_stale=True)
            deck.setdefault("history", []).append({"index": (kw.get("index") or 0) + 1, "instruction": op,
                                                   "manual": True, "at": time.time()})
            save(job_id, deck)
        finally:
            if result.get("work"):
                shutil.rmtree(result["work"], ignore_errors=True)
    schedule_pptx(job_id, target)
    return deck


def _reorder(job_id: str, deck: dict, result: dict) -> None:
    """Sahifalar yangi tartibda: suratlar ham shu tartibga ko'chiriladi, reja (bo'lsa) yangisi."""
    mapping = result["mapping"]
    old = {}
    for index in set(i for i in mapping if i is not None):
        try:
            with open(preview_path(job_id, index + 1), "rb") as handle:
                old[index] = handle.read()
        except OSError:
            pass
    outline = list(deck.get("outline") or [])
    for position, index in enumerate(mapping):
        path = preview_path(job_id, position + 1)
        if index is not None and index in old:
            with open(path + ".tmp", "wb") as handle:
                handle.write(old[index])
            os.replace(path + ".tmp", path)
    store_shots(job_id, result["shots"])
    for extra in range(len(mapping), len(deck["pages"])):
        try:
            os.remove(preview_path(job_id, extra + 1))
        except OSError:
            pass
    blank = {"title": "", "brief": "", "category": ""}
    deck["outline"] = [dict(outline[i]) if i is not None and i < len(outline) else
                       dict(outline[1]) if i is None and len(outline) > 1 else dict(blank) for i in mapping]
    deck["pages"] = result["pages"]


def schedule_pptx(job_id: str, target: str, delay: float = 5.0) -> None:
    """Ketma-ket tahrirlarda PPTX bir marta, oxirgi o'zgarishdan keyin yig'iladi."""
    _pptx_gen[job_id] = _pptx_gen.get(job_id, 0) + 1
    gen = _pptx_gen[job_id]

    async def later():
        await asyncio.sleep(delay)
        if _pptx_gen.get(job_id) == gen:
            try:
                await ensure_pptx(job_id, target)
            except Exception as exc:
                log.warning("%s: PPTX qayta yig'ilmadi: %s", job_id, exc)

    asyncio.get_running_loop().create_task(later())


async def finish_touches(path: str, deck: dict) -> None:
    """Qayta yig'ilgan PPTX ga buyurtmadagi «Rahmat» personaji va yozuvlar animatsiyasini qaytaradi."""
    touches = deck.get("touches") or {}
    if not touches.get("thanks") and not touches.get("text_anim"):
        return
    from services.web_kinds import _finish_touches
    await _finish_touches(path, {"thanks": touches.get("thanks") or "", "text_anim": bool(touches.get("text_anim")),
                                 "theme": touches.get("theme") or "", "topic": deck.get("topic", ""),
                                 "style": deck.get("style", ""), "volume": deck.get("volume") or "kop",
                                 "language": deck.get("language", "uz"), "author": deck.get("author", "")})


async def ensure_pptx(job_id: str, target: str) -> None:
    """Qo'lda tahrirdan keyin PPTX hali yig'ilmagan bo'lsa — hozir yig'adi (yuklab olishdan oldin ham)."""
    from services.premium_presentation import slide_edit

    async with lock(job_id):
        deck = load(job_id)
        if not deck or not deck.get("pptx_stale") or not target:
            return
        work = tempfile.mkdtemp(prefix="manualpptx_")
        try:
            path = await asyncio.to_thread(slide_edit.build_pptx, deck["pages"], work, deck)
            await finish_touches(path, deck)
            tmp = target + ".new"
            shutil.copyfile(path, tmp)
            os.replace(tmp, target)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        deck["pptx_stale"] = False
        save(job_id, deck)


def _pptx_titles(pptx_path: str) -> List[str]:
    from pptx import Presentation

    titles = []
    for slide in Presentation(pptx_path).slides:
        text = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            text = slide.shapes.title.text_frame.text
        if not text.strip():
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text.strip():
                    text = shape.text_frame.text
                    break
        titles.append(re.sub(r"\s+", " ", text).strip()[:80])
    return titles


_P_NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def pptx_kinds(pptx_path: str) -> List[str]:
    """Har slayd turi: "helper" — o'zi o'tadigan matnsiz o'tish slaydi (3D modelni yangi joyga olib o'tadi,
    raqamlanmaydi), "credits" — mualliflar slaydi, "" — oddiy slayd. Tahrirlash oynasida belgilanadi."""
    from pptx import Presentation

    kinds = []
    for slide in Presentation(pptx_path).slides:
        names = {shape.name for shape in slide.shapes}
        auto = any(node.get("advClick") == "0" for node in slide._element.iter(_P_NS + "transition"))
        # Keyingi slaydning yorliqlari (lbl_…) slayd tashqarisida kutib turadi — ular matn hisoblanmaydi.
        has_text = any(shape.has_text_frame and shape.text_frame.text.strip() and not shape.name.startswith("lbl_")
                       for shape in slide.shapes)
        kinds.append("credits" if "!!credits" in names else "helper" if auto and not has_text else "")
    return kinds


def pptx_previews(pptx_path: str, out_dir: str) -> List[str]:
    """PPTX → PDF (LibreOffice) → har sahifa PNG. Qaytaradi: PNG yo'llari (tartib bilan)."""
    return pptx_previews_many([pptx_path], out_dir)[0]


def pptx_previews_many(pptx_paths: List[str], out_dir: str) -> List[List[str]]:
    """Bir nechta PPTX — bitta LibreOffice chaqiruvida (ishga tushishi bir marta: tahrirlash oynasi tezroq ochiladi).
    Fayl nomlari har xil bo'lishi kerak. Qaytaradi: har fayl uchun PNG yo'llari."""
    import subprocess

    import pymupdf

    from services import heavy_gate

    os.makedirs(out_dir, exist_ok=True)
    with heavy_gate.slot("LibreOffice (sahifalar)", heavy_gate.OFFICE_MB):
        subprocess.run(["soffice", f"-env:UserInstallation=file://{out_dir}/profile", "--headless", "--convert-to",
                        "pdf", "--outdir", out_dir, *pptx_paths], check=True, capture_output=True,
                       timeout=240 * len(pptx_paths))
    result = []
    for k, pptx_path in enumerate(pptx_paths):
        stem = os.path.splitext(os.path.basename(pptx_path))[0]
        pdf = os.path.join(out_dir, stem + ".pdf")
        paths = []
        with pymupdf.open(pdf) as doc:
            for number, page in enumerate(doc, 1):
                zoom = PREVIEW_W / max(page.rect.width, 1)
                path = os.path.join(out_dir, f"v{k}_{number:02d}.png" if k else f"v{number:02d}.png")
                page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(path)
                paths.append(path)
        result.append(paths)
    return result


def create_view(job_id: str, params: dict, pptx_path: str, three_d: bool = False) -> int:
    """Oddiy (orqa fonli) taqdimot: faqat ko'rish. Sahifalarni LibreOffice chizadi; qayta yozish yo'q.

    `three_d` — 3D taqdimot: 3D model o'rnida uning zaxira rasmi chiziladi (LibreOffice 3D ni ko'rsatmaydi), sayt
    ko'rinish yonida sariq ogohlantirish chiqaradi. Matnni tahrirlash 3D da ham bor (`pptx_text_edit`): matn PPTX ning
    o'zida almashadi, 3D modellar, Morph o'tishlari va zaxira rasmlariga tegilmaydi. 3D da modelsiz fon (tahrirlash
    oynasida jonli model ostida) ham shu LibreOffice chaqiruvida chiziladi — oyna ochilganda kutish yo'q."""
    count, bare_ok = _render_views(job_id, pptx_path, three_d)
    if not count:
        return 0
    titles, kinds = [], []
    try:
        titles = _pptx_titles(pptx_path)
        kinds = pptx_kinds(pptx_path)
    except Exception as exc:
        log.debug("Slayd sarlavhalari olinmadi: %s", exc)
    # pptx_text: matnni PPTX ning o'zida tahrirlash mumkin (3D va Klassik — services/pptx_text_edit.py).
    save(job_id, {"view_only": True, "pptx_text": True, "three_d": bool(three_d),
                  "topic": params.get("topic", ""), "count": count, "pages": [],
                  "titles": (titles + [""] * count)[:count],
                  "kinds": (kinds + [""] * count)[:count], "version": 1, "history": [],
                  "bare_version": 1 if bare_ok else 0, "created": time.time()})
    return count


async def pptx_text(job_id: str, pptx_path: str, number: int, version: int, edits: list) -> dict:
    """3D / Klassik taqdimot: sahifa matnini PPTX ning o'zida almashtiradi va sahifa rasmlarini qayta chizadi."""
    from services import pptx_text_edit

    async with lock(job_id):
        deck = load(job_id)
        if not deck or not deck.get("pptx_text"):
            raise pptx_text_edit.TextEditError("Bu taqdimotni tahrirlab bo'lmaydi.")
        if int(version or 0) != int(deck.get("version") or 1):
            raise pptx_text_edit.TextEditError("Taqdimot boshqa joyda o'zgargan. Sahifani yangilab, qaytadan urinib ko'ring.")
        changed, title = await asyncio.to_thread(pptx_text_edit.apply, pptx_path, number, edits)
        if not changed:
            return deck
        # Matn o'zgardi — modelsiz fon ham eskirdi: 3D taqdimotda ikkalasi bitta LibreOffice chaqiruvida chiziladi
        # (aks holda 3D model surilganda fon alohida ~4 s chizilardi).
        _, bare_too = await asyncio.to_thread(_render_views, job_id, pptx_path, bool(deck.get("three_d")))
        titles = list(deck.get("titles") or [])
        if title is not None and 0 < number <= len(titles):
            titles[number - 1] = title.strip()
        deck.update(titles=titles, version=int(deck.get("version") or 1) + 1)
        if bare_too:
            deck["bare_version"] = deck["version"]
        deck.setdefault("history", []).append({"index": number, "instruction": "text", "manual": True, "at": time.time()})
        save(job_id, deck)
        return deck


def _render_views(job_id: str, pptx_path: str, bare_too: bool) -> tuple:
    """Sahifa suratlari (va kerak bo'lsa modelsiz fon) — bitta LibreOffice chaqiruvida.
    Qaytaradi: (saqlangan sahifalar soni, modelsiz fon chizildimi)."""
    work = tempfile.mkdtemp(prefix="deckview_")
    try:
        bare_paths: List[str] = []
        if bare_too:
            from services import pptx_model_edit

            source = os.path.join(work, "deck.pptx")
            shutil.copy(pptx_path, source)
            bare = os.path.join(work, "bare.pptx")
            try:
                pptx_model_edit.strip_models(source, bare)
                paths, bare_paths = pptx_previews_many([source, bare], work)
            except Exception as exc:                        # noqa: BLE001
                log.warning("Modelsiz fon chizilmadi (%s): %s", job_id, exc)
                paths, bare_paths = pptx_previews(source, work), []
        else:
            paths = pptx_previews(pptx_path, work)
        done = store_shots(job_id, {index: path for index, path in enumerate(paths)}) if paths else 0
        for index, path in enumerate(bare_paths):
            _jpeg(path, bare_path(job_id, index + 1))
        return done, bool(paths) and len(bare_paths) == len(paths)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def bare_path(job_id: str, number: int) -> str:
    """3D modellarsiz sahifa surati (tahrirlash oynasida fon; model ustida brauzerda jonli chiziladi)."""
    return os.path.join(_dir(job_id), f"b{int(number):02d}.jpg")


async def ensure_bare(job_id: str, pptx_path: str) -> dict:
    """Modelsiz sahifa suratlari joriy taqdimot versiyasiga mos bo'lmasa — qayta chiziladi (LibreOffice, bir marta)."""
    from services import pptx_model_edit

    async with lock(job_id):
        deck = load(job_id)
        if not deck:
            raise ValueError("deck yo'q")
        version = int(deck.get("version") or 1)
        if int(deck.get("bare_version") or 0) == version and os.path.exists(bare_path(job_id, 1)):
            return deck
        work = tempfile.mkdtemp(prefix="deckbare_")
        try:
            bare = os.path.join(work, "bare.pptx")
            await asyncio.to_thread(pptx_model_edit.strip_models, pptx_path, bare)
            paths = await asyncio.to_thread(pptx_previews, bare, work)
            for index, path in enumerate(paths):
                await asyncio.to_thread(_jpeg, path, bare_path(job_id, index + 1))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        deck["bare_version"] = version
        save(job_id, deck)
        return deck


async def pptx_models(job_id: str, pptx_path: str, number: int, version: int, changes: list,
                      pictures: Dict[int, bytes], hide_labels: bool = False) -> dict:
    """3D modelning joyi, o'lchami va burilishini PPTX da almashtiradi, sahifa suratlarini qayta chizadi."""
    from services import pptx_model_edit

    async with lock(job_id):
        deck = load(job_id)
        if not deck or not deck.get("pptx_text"):
            raise pptx_model_edit.ModelEditError("Bu taqdimotni tahrirlab bo'lmaydi.")
        if int(version or 0) != int(deck.get("version") or 1):
            raise pptx_model_edit.ModelEditError("Taqdimot boshqa joyda o'zgargan. Sahifani yangilab, qaytadan urinib ko'ring.")
        done = await asyncio.to_thread(pptx_model_edit.apply, pptx_path, number, changes, pictures, hide_labels)
        if not done:
            return deck
        work = tempfile.mkdtemp(prefix="deckview_")
        try:
            paths = await asyncio.to_thread(pptx_previews, pptx_path, work)
            await asyncio.to_thread(store_shots, job_id, {index: path for index, path in enumerate(paths)})
        finally:
            shutil.rmtree(work, ignore_errors=True)
        bare_ok = int(deck.get("bare_version") or 0) == int(deck.get("version") or 1) and not hide_labels
        deck["version"] = int(deck.get("version") or 1) + 1
        if bare_ok:                       # modelsiz fon o'zgarmadi (yozuvlar olib tashlanmagan bo'lsa)
            deck["bare_version"] = deck["version"]
        deck.setdefault("history", []).append({"index": number, "instruction": "model", "manual": True, "at": time.time()})
        save(job_id, deck)
        return deck


async def pptx_swap(job_id: str, pptx_path: str, number: int, version: int, frame_id: int, new_key: str) -> dict:
    """3D modelni katalogdagi boshqasiga almashtiradi (shu model turgan hamma slaydlarda), sahifa suratlarini qayta
    chizadi. Faqat katalog modellari (anatomiya modellarining qismlari va yozuvlari bor — ular almashtirilmaydi)."""
    from services import katalog3d, pptx_model_edit
    from services.kat3d.deck import caption_text, credit_text, model_assets
    from services.med3d import design

    katalog = katalog3d.katalog()
    if new_key not in katalog or new_key not in katalog3d.mavjud():
        raise pptx_model_edit.ModelEditError("Bu model hozir mavjud emas.")
    async with lock(job_id):
        deck = load(job_id)
        if not deck or not deck.get("pptx_text"):
            raise pptx_model_edit.ModelEditError("Bu taqdimotni tahrirlab bo'lmaydi.")
        if int(version or 0) != int(deck.get("version") or 1):
            raise pptx_model_edit.ModelEditError("Taqdimot boshqa joyda o'zgargan. Sahifani yangilab, qaytadan urinib ko'ring.")
        info = await asyncio.to_thread(pptx_model_edit.slide_models, pptx_path, number)
        current = next((m for m in info["models"] if int(m["id"]) == int(frame_id)), None)
        if current is None:
            raise pptx_model_edit.ModelEditError("Model topilmadi. Sahifani yangilab, qaytadan urinib ko'ring.")
        old_key = pptx_model_edit.model_key(current["name"])
        if not old_key:
            raise pptx_model_edit.ModelEditError("Bu modelni almashtirib bo'lmaydi.")
        if old_key == new_key:
            return deck
        data, png = await asyncio.to_thread(model_assets, new_key)
        # Mualliflar slaydidagi qator (o'zimiz yasagan modelda — faqat begona manba yoki hech narsa).
        old_line = credit_text(katalog[old_key].get("attribution_full") or "")
        new_line = credit_text(katalog[new_key].get("attribution_full") or "")
        credits = [(design.license_line(old_line), design.license_line(new_line) if new_line else ""),
                   (old_line, new_line)] if old_line else []
        add = design.license_line(new_line) if new_line and not old_line else ""     # eskisi o'zimizniki edi
        # Slayd ostidagi kichik yozuv (CC BY talab qiladi): eski muallif o'rniga yangisi.
        old_short = str(katalog[old_key].get("attribution") or "")
        captions = (tuple(x for x in dict.fromkeys((caption_text(old_short), old_short)) if x),
                    caption_text(str(katalog[new_key].get("attribution") or "")))
        done = await asyncio.to_thread(pptx_model_edit.swap, pptx_path, number, frame_id, data, png, new_key, credits,
                                       captions, add)
        if not done:
            return deck
        work = tempfile.mkdtemp(prefix="deckview_")
        try:
            paths = await asyncio.to_thread(pptx_previews, pptx_path, work)
            await asyncio.to_thread(store_shots, job_id, {index: path for index, path in enumerate(paths)})
        finally:
            shutil.rmtree(work, ignore_errors=True)
        deck["version"] = int(deck.get("version") or 1) + 1      # yozuvlar olib tashlangan bo'lishi mumkin — fon qayta
        deck.setdefault("history", []).append({"index": number, "instruction": f"swap {old_key}→{new_key}",
                                               "manual": True, "at": time.time()})
        save(job_id, deck)
        return deck


def drop(job_id: str) -> None:
    try:
        shutil.rmtree(_dir(job_id), ignore_errors=True)
    except ValueError:
        pass
    _locks.pop(job_id, None)


async def purge_orphans() -> int:
    """Buyurtmasi o'chirilgan (muddati o'tgan) taqdimot papkalarini o'chiradi."""
    from database import web_store

    thumbs = _thumbs_dir()
    if os.path.isdir(thumbs):
        for name in os.listdir(thumbs):
            job_id = name[:-4] if name.endswith(".jpg") else ""
            if _ID.match(job_id) and await web_store.get_job(job_id) is None:
                try:
                    os.remove(os.path.join(thumbs, name))
                except OSError:
                    pass
    base = root()
    if not os.path.isdir(base):
        return 0
    removed = 0
    for name in os.listdir(base):
        if not _ID.match(name):
            continue
        if await web_store.get_job(name) is None:
            drop(name)
            removed += 1
    return removed
