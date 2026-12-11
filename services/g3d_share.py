"""3D Slides: taqdimotni havola orqali ko'rsatish (slides3d.cloud/p/<token>) uchun doimiy nusxa.

Tahrirlash nusxasi (`web_decks`, PPTX) serverda 1 soat turadi, havola esa oylab ishlashi kerak. Shuning uchun havola
yoqilganda (va har tahrirdan keyin) alohida nusxa yig'iladi: `<RESULTS_DIR>/shares/<job_id>/`

- `manifest.json` — sarlavha, slayd o'lchami va faqat haqiqiy slaydlar (Morph uchun yordamchi o'tish slaydlari
  tashlab ketiladi): sahifa surati, 3D modellar bo'lsa — modelsiz fon va modellar (ramka, burilish, PowerPoint
  kamerasi — `pptx_model_edit.slide_models` qiymatlari).
- `i/<sha>.jpg`, `g/<sha>.glb` — mazmuniga qarab nomlangan fayllar: o'zgarmaydi, brauzer va Cloudflare bir yil
  saqlaydi. Tahrirdan keyin o'zgargan sahifa yangi nom oladi, eskisi o'chiriladi.

Og'ir ish (3D chizish, Morph) brauzerda bo'ladi; server faqat fayllarni beradi.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import time
from typing import Dict, List, Optional

log = logging.getLogger(__name__)

_ID = re.compile(r"^[0-9a-f]{32}$")
_FILE = re.compile(r"^[0-9a-f]{20}\.(?:jpg|glb)$")
_locks: Dict[str, asyncio.Lock] = {}
_pending: Dict[str, asyncio.Task] = {}
REBUILD_DELAY = 8.0          # tahrirdan keyin shuncha soniya kutib yig'iladi (ketma-ket saqlashlar — bitta yig'ish)
FORMAT = 2                   # 2 — slayd tashqarisidagi Morph nusxalari ham bor (eski nusxa ochilganda qayta yig'iladi)
MODEL_KEYS = ("name", "x", "y", "w", "h", "rot", "camera", "mpu", "pre", "post", "scale")


def root() -> str:
    from services import web_jobs

    return os.path.join(web_jobs.RESULTS_DIR, "shares")


def _dir(job_id: str) -> str:
    if not _ID.match(str(job_id or "")):
        raise ValueError("noto'g'ri buyurtma raqami")
    return os.path.join(root(), job_id)


def file_path(job_id: str, kind: str, name: str) -> Optional[str]:
    """Ochiq fayl yo'li (`i/<sha>.jpg` yoki `g/<sha>.glb`) — nom tekshiriladi, bo'lmasa None."""
    if kind not in ("i", "g") or not _FILE.match(name or "") or (kind == "g") != name.endswith(".glb"):
        return None
    try:
        path = os.path.join(_dir(job_id), kind, name)
    except ValueError:
        return None
    return path if os.path.isfile(path) else None


def manifest(job_id: str) -> Optional[dict]:
    try:
        with open(os.path.join(_dir(job_id), "manifest.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def drop(job_id: str) -> None:
    try:
        shutil.rmtree(_dir(job_id), ignore_errors=True)
    except ValueError:
        pass


def _put(folder: str, kind: str, data: bytes, ext: str, keep: set) -> str:
    name = hashlib.sha1(data).hexdigest()[:20] + ext
    path = os.path.join(folder, kind, name)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    keep.add(f"{kind}/{name}")
    return f"{kind}/{name}"


def source_tag(pptx_path: str) -> str:
    """PPTX mazmuni belgisi (vaqt belgisi emas — fayl har ochilganda «tegiladi»)."""
    digest = hashlib.sha1()
    with open(pptx_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:20]


def _read(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


def _collect(job_id: str, pptx_path: str, deck: dict, infos: List[dict], title: str) -> dict:
    """Sahifa rasmlari, modelsiz fon va GLB larni nusxaga ko'chiradi, manifest yozadi (oqimda ishlaydi)."""
    from services import pptx_model_edit, web_decks

    folder = _dir(job_id)
    os.makedirs(folder, exist_ok=True)
    keep: set = set()
    kinds = list(deck.get("kinds") or [])
    glbs: Dict[str, str] = {}
    slides, number = [], 0
    for index, info in enumerate(infos, start=1):
        kind = kinds[index - 1] if index - 1 < len(kinds) else ""
        if kind == "helper":                         # Morph uchun o'tish slaydi — ko'rishda tashlab ketiladi
            continue
        shot_path = web_decks.preview_path(job_id, index)
        if not os.path.exists(shot_path):
            continue
        number += 1
        slide = {"n": number, "src": index, "kind": kind, "shot": _put(folder, "i", _read(shot_path), ".jpg", keep),
                 "models": [], "ghosts": []}
        bare_path = web_decks.bare_path(job_id, index)
        shown = [m for m in info["models"] if not m.get("out")]
        if shown and os.path.exists(bare_path):
            slide["bare"] = _put(folder, "i", _read(bare_path), ".jpg", keep)
        # Slayd tashqarisidagi nusxalar («ghosts»): Morph model shu joydan uchib kiradi yoki shu joyga uchib chiqadi.
        for model in info["models"] if slide.get("bare") or not shown else []:
            if model["glb"] not in glbs:
                glbs[model["glb"]] = _put(folder, "g", pptx_model_edit.glb_bytes(pptx_path, model["glb"]), ".glb", keep)
            item = {key: model[key] for key in MODEL_KEYS if key in model}
            item["glb"] = glbs[model["glb"]]
            slide["ghosts" if model.get("out") else "models"].append(item)
        slides.append(slide)
    first = infos[0]["slide"] if infos else {"w": 16, "h": 9}
    data = {"title": title, "format": FORMAT, "source": source_tag(pptx_path), "built": time.time(),
            "ratio": round(float(first["w"]) / float(first["h"] or 1), 5), "slides": slides}
    tmp = os.path.join(folder, "manifest.json.tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(tmp, os.path.join(folder, "manifest.json"))
    for kind in ("i", "g"):                           # eskirgan (tahrirdan oldingi) fayllar
        sub = os.path.join(folder, kind)
        for name in os.listdir(sub) if os.path.isdir(sub) else []:
            if f"{kind}/{name}" not in keep:
                try:
                    os.remove(os.path.join(sub, name))
                except OSError:
                    pass
    return data


async def build(job: dict, pptx_path: str) -> dict:
    """Nusxani joriy taqdimotdan yig'adi. Sahifa rasmlari bo'lmasa — chiziladi (LibreOffice, bir marta)."""
    from services import pptx_model_edit, web_decks

    job_id = job["id"]
    async with _locks.setdefault(job_id, asyncio.Lock()):
        async with web_decks.lock(job_id):
            deck = web_decks.load(job_id)
            if not deck or not deck.get("pptx_text"):
                count = await asyncio.to_thread(web_decks.create_view, job_id, {"topic": job.get("title") or ""},
                                                pptx_path, True)
                deck = web_decks.load(job_id) if count else None
                if not deck:
                    raise RuntimeError("sahifa rasmlari chizilmadi")
        count = int(deck.get("count") or 0)
        infos = []
        for number in range(1, count + 1):
            try:
                infos.append(await asyncio.to_thread(pptx_model_edit.slide_models, pptx_path, number, True))
            except pptx_model_edit.ModelEditError:
                infos.append({"slide": {"w": 16, "h": 9}, "models": []})
        if any(not m.get("out") for info in infos for m in info["models"]):
            deck = await web_decks.ensure_bare(job_id, pptx_path)
        async with web_decks.lock(job_id):              # tahrir bilan bir vaqtda rasm almashmasin
            return await asyncio.to_thread(_collect, job_id, pptx_path, deck, infos, job.get("title") or "")


def schedule(job_id: str, delay: float = REBUILD_DELAY) -> None:
    """Tahrirdan keyin: havola yoqilgan bo'lsa — nusxa biroz kutib qayta yig'iladi (yangi versiya ko'rinadi)."""
    old = _pending.pop(job_id, None)
    if old and not old.done():
        old.cancel()

    async def later():
        from database import global3d as store, web_store
        from services import web_jobs
        try:
            await asyncio.sleep(delay)
            share = await store.share_of(job_id)
            if not share or not share["enabled"]:
                return
            job = await web_store.get_job(job_id)
            path = (job or {}).get("result_path") or os.path.join(web_jobs.RESULTS_DIR, f"{job_id}.pptx")
            if job and os.path.exists(path):
                await build(job, path)
        except asyncio.CancelledError:
            raise
        except Exception as exc:                                   # noqa: BLE001
            log.warning("Ko'rish havolasi nusxasi yangilanmadi (%s): %s", job_id, exc)
        finally:
            if _pending.get(job_id) is task:
                _pending.pop(job_id, None)

    task = asyncio.ensure_future(later())
    _pending[job_id] = task


async def purge_orphans() -> int:
    """Buyurtmasi o'chirilgan taqdimotlarning havolasi va nusxasi o'chadi."""
    from database import global3d as store, web_store

    removed = 0
    for share in await store.shares():
        if await web_store.get_job(share["job_id"]) is None:
            await store.drop_share(share["job_id"])
            drop(share["job_id"])
            removed += 1
    base = root()
    for name in os.listdir(base) if os.path.isdir(base) else []:
        if _ID.match(name) and await store.share_of(name) is None:
            drop(name)
    return removed
