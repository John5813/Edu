"""3D Slides: taqdimotni havola orqali ko'rsatish (slides3d.cloud/p/<token>) uchun doimiy nusxa.

Tahrirlash nusxasi (`web_decks`, PPTX) serverda 1 soat turadi, havola esa oylab ishlashi kerak. Shuning uchun havola
yoqilganda (va har tahrirdan keyin) alohida nusxa yig'iladi: `<RESULTS_DIR>/shares/<job_id>/`

- `manifest.json` — sarlavha, slayd o'lchami va faqat haqiqiy slaydlar (Morph uchun yordamchi o'tish slaydlari
  tashlab ketiladi): sahifa surati, 3D modellar bo'lsa — modelsiz fon va modellar (ramka, burilish, PowerPoint
  kamerasi — `pptx_model_edit.slide_models` qiymatlari).
- `i/<sha>.jpg`, `g/<sha>.glb` — mazmuniga qarab nomlangan fayllar: o'zgarmaydi, brauzer va Cloudflare bir yil
  saqlaydi. Tahrirdan keyin o'zgargan sahifa yangi nom oladi, eskisi o'chiriladi.

Og'ir ish (3D chizish, Morph) brauzerda bo'ladi; server faqat fayllarni beradi.

Serverda nusxa faqat vaqtincha turadi (disk kichik). Nusxa yig'ilgach u bitta «ko'rish paketi» (zip) bo'lib yopiq
Telegram guruhiga (ombor, `web_archive`) yuklanadi; bazada faqat bo'laklar `file_id` lari qoladi. Havola ochilganda
nusxa serverda bo'lmasa — ombordan olib ochiladi (bir necha soniya). `CACHE_IDLE_HOURS` ko'rilmagan yoki hammasi
`CACHE_LIMIT_MB` dan oshgan nusxalar (eng eskisidan) o'chadi — ombordagi paketi borlari. Paketi yo'q nusxa (ombor
o'chiq yoki yuklanmagan) o'chirilmaydi: havola baribir ishlashi kerak. Bot 20 MB dan katta faylni qaytara olmaydi —
paket kerak bo'lsa bo'laklarga bo'linadi.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import time
import zipfile
from typing import Dict, List, Optional

log = logging.getLogger(__name__)

_ID = re.compile(r"^[0-9a-f]{32}$")
_FILE = re.compile(r"^[0-9a-f]{20}\.(?:jpg|glb)$")
_locks: Dict[str, asyncio.Lock] = {}
_pending: Dict[str, asyncio.Task] = {}
REBUILD_DELAY = 8.0          # tahrirdan keyin shuncha soniya kutib yig'iladi (ketma-ket saqlashlar — bitta yig'ish)
FORMAT = 2                   # 2 — slayd tashqarisidagi Morph nusxalari ham bor (eski nusxa ochilganda qayta yig'iladi)
MODEL_KEYS = ("name", "x", "y", "w", "h", "rot", "camera", "mpu", "pre", "post", "scale")
CACHE_IDLE_HOURS = 2.0       # shuncha ko'rilmagan nusxa serverdan o'chadi (ombordan qayta olinadi)
CACHE_LIMIT_MB = 300         # serverdagi hamma nusxalar chegarasi: oshsa — eng uzoq ko'rilmaganidan o'chadi
CACHE_KEEP_SECONDS = 600     # hozir ko'rilayotgan (10 daqiqa ichida) nusxa chegara uchun ham o'chirilmaydi
TOUCH_GAP = 300              # «ko'rildi» belgisi shuncha soniyada bir yangilanadi
BACKFILL_PER_RUN = 3         # soatlik tozalashda paketi yo'q nusxalardan shunchasi omborga yuklanadi
_SEEN = ".seen"
_touched: Dict[str, float] = {}
_backups: Dict[str, asyncio.Task] = {}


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
                backup_soon(job_id)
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


# ───────────────────────────────────────── ombor (yopiq guruh) va vaqtinchalik kesh

def tag(data: Optional[dict]) -> str:
    """Nusxa belgisi: format va taqdimot mazmuni. Paket shu belgi bilan saqlanadi — tahrirdan keyin eskiradi."""
    return f"{data.get('format')}:{data.get('source')}" if data else ""


def backed(share: Optional[dict], data: Optional[dict]) -> bool:
    """Shu nusxaning paketi omborda bormi (bo'lsa — serverdagi nusxani o'chirsa bo'ladi)."""
    return bool(share and share.get("pkg") and data and share.get("pkg_source") == tag(data))


def touch(job_id: str) -> None:
    """Nusxa ko'rildi (sahifa yoki fayl so'raldi): kesh uni hozircha o'chirmaydi."""
    now = time.time()
    if now - _touched.get(job_id, 0) < TOUCH_GAP:
        return
    _touched[job_id] = now
    try:
        path = os.path.join(_dir(job_id), _SEEN)
        if os.path.isdir(os.path.dirname(path)):
            with open(path, "a"):
                pass
            os.utime(path, (now, now))
    except (OSError, ValueError):
        pass


def last_seen(job_id: str) -> float:
    folder = _dir(job_id)
    for name in (_SEEN, "manifest.json"):
        try:
            return os.path.getmtime(os.path.join(folder, name))
        except OSError:
            continue
    return 0.0


def _size(folder: str) -> int:
    total = 0
    for base, _, files in os.walk(folder):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    return total


def _part_limit() -> int:
    from services import web_archive
    return max(1024 * 1024, int(web_archive.FETCH_LIMIT) - 1024 * 1024)


def _pack(job_id: str, dest: str) -> int:
    """Nusxa → zip (rasmlar va GLB allaqachon siqilgan — qayta siqilmaydi). Qaytaradi: hajm."""
    folder = _dir(job_id)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED) as archive:
        archive.write(os.path.join(folder, "manifest.json"), "manifest.json", compress_type=zipfile.ZIP_DEFLATED)
        for kind in ("i", "g"):
            sub = os.path.join(folder, kind)
            for name in sorted(os.listdir(sub)) if os.path.isdir(sub) else []:
                if _FILE.match(name):
                    archive.write(os.path.join(sub, name), f"{kind}/{name}")
    return os.path.getsize(dest)


def _unpack(job_id: str, source: str) -> bool:
    """Ombordan kelgan zip → nusxa papkasi. Faqat kutilgan nomlar (manifest, i/<sha>.jpg, g/<sha>.glb) ochiladi."""
    target = _dir(job_id)
    work = tempfile.mkdtemp(prefix=".restore-", dir=root())
    try:
        with zipfile.ZipFile(source) as archive:
            names = archive.namelist()
            if "manifest.json" not in names:
                return False
            for name in names:
                kind, _, base = name.partition("/")
                if name != "manifest.json" and not (kind in ("i", "g") and _FILE.match(base)):
                    return False
            for name in names:
                path = os.path.join(work, *name.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with archive.open(name) as src, open(path, "wb") as out:
                    shutil.copyfileobj(src, out)
        with open(os.path.join(work, "manifest.json"), encoding="utf-8") as handle:
            json.load(handle)
        shutil.rmtree(target, ignore_errors=True)
        os.replace(work, target)
        work = ""
        return True
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        log.warning("Ko'rish paketi ochilmadi (%s): %s", job_id, exc)
        return False
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)


async def upload(job_id: str) -> bool:
    """Nusxani omborga yuklaydi (paketi dolzarb bo'lsa — hech narsa qilmaydi). Ombor o'chiq / xato — False."""
    from aiogram.types import BufferedInputFile

    from database import global3d as store
    from services import web_archive

    bot, chat = web_archive._bot(), web_archive.chat_id()
    share = await store.share_of(job_id)
    if bot is None or not chat or not share:
        return False
    async with _locks.setdefault(job_id, asyncio.Lock()):
        data = manifest(job_id)
        if data is None:
            return False
        if backed(share, data):
            return True
        os.makedirs(root(), exist_ok=True)
        fd, packed = tempfile.mkstemp(prefix=".pack-", suffix=".zip", dir=root())
        os.close(fd)
        try:
            size = await asyncio.to_thread(_pack, job_id, packed)
            ids, limit = [], _part_limit()
            with open(packed, "rb") as handle:
                number = 0
                while True:
                    chunk = handle.read(limit)
                    if not chunk:
                        break
                    number += 1
                    sent = await bot.send_document(
                        chat, BufferedInputFile(chunk, filename=f"view_{job_id[:12]}_{number}.zip"),
                        caption=f"👁 Ko'rish paketi · {job_id[:8]} · {number}", parse_mode=None,
                        disable_notification=True)
                    file_id = getattr(getattr(sent, "document", None), "file_id", "") or ""
                    if not file_id:
                        return False
                    ids.append(file_id)
                    if number > 1:
                        await asyncio.sleep(1.0)          # Telegram chegarasiga urilmasin
        except Exception as exc:                          # noqa: BLE001
            log.warning("Ko'rish paketi omborga yuklanmadi (%s): %s", job_id, exc)
            return False
        finally:
            try:
                os.remove(packed)
            except OSError:
                pass
        await store.set_package(job_id, ids, tag(data), size)
        return True


def backup_soon(job_id: str) -> None:
    """Fonda omborga yuklash (bir taqdimotga bir vaqtda bittasi). Xato bo'lsa — soatlik tozalash qayta uradi."""
    old = _backups.get(job_id)
    if old and not old.done():
        return

    async def run():
        try:
            await upload(job_id)
        except Exception as exc:                          # noqa: BLE001
            log.warning("Ko'rish paketi yuklanmadi (%s): %s", job_id, exc)
        finally:
            _backups.pop(job_id, None)

    _backups[job_id] = asyncio.ensure_future(run())


async def restore(job_id: str) -> bool:
    """Serverda nusxa yo'q: ombordagi paketdan tiklaydi. Paket yo'q yoki olinmadi — False."""
    from database import global3d as store
    from services import web_archive

    share = await store.share_of(job_id)
    try:
        ids = json.loads(share["pkg"]) if share and share.get("pkg") else []
    except ValueError:
        ids = []
    bot = web_archive._bot()
    if not ids or bot is None:
        return False
    async with _locks.setdefault(job_id, asyncio.Lock()):
        if manifest(job_id) is not None:          # kutib turganda boshqa so'rov tiklab bo'ldi
            return True
        os.makedirs(root(), exist_ok=True)
        fd, packed = tempfile.mkstemp(prefix=".get-", suffix=".zip", dir=root())
        os.close(fd)
        try:
            with open(packed, "wb") as out:
                for file_id in ids:
                    info = await bot.get_file(file_id)
                    part = packed + ".part"
                    await bot.download_file(info.file_path, destination=part)
                    with open(part, "rb") as src:
                        shutil.copyfileobj(src, out)
                    os.remove(part)
            ok = await asyncio.to_thread(_unpack, job_id, packed)
        except Exception as exc:                          # noqa: BLE001
            log.warning("Ko'rish paketi ombordan olinmadi (%s): %s", job_id, exc)
            ok = False
        finally:
            for path in (packed, packed + ".part"):
                try:
                    os.remove(path)
                except OSError:
                    pass
    if ok:
        _touched.pop(job_id, None)
        touch(job_id)
        await purge_cache(keep=job_id)
    return ok


async def purge_cache(now: Optional[float] = None, keep: str = "") -> int:
    """Kesh: uzoq ko'rilmagan va chegaradan oshgan nusxalar o'chadi (faqat omborda paketi borlari).

    Paketi yo'q, lekin havolasi yoqilgan nusxalardan bir nechtasi shu yerda omborga yuklanadi (ombor keyin yoqilgan
    yoki yuklash xato bergan bo'lsa)."""
    from database import global3d as store

    now = now or time.time()
    base = root()
    if not os.path.isdir(base):
        return 0
    rows = {row["job_id"]: row for row in await store.shares()}
    removed, total, candidates, lost = 0, 0, [], []
    for name in os.listdir(base):
        if name.startswith((".restore-", ".pack-", ".get-")):      # to'xtab qolgan yuklash/ochish qoldig'i
            path = os.path.join(base, name)
            try:
                if now - os.path.getmtime(path) > 3600:
                    shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except OSError:
                pass
            continue
        if not _ID.match(name):
            continue
        folder = os.path.join(base, name)
        size = _size(folder)
        share, data = rows.get(name), manifest(name)
        if not backed(share, data):
            total += size
            if share and share.get("enabled") and data:
                lost.append(name)
            continue
        seen = last_seen(name)
        if name != keep and now - seen > CACHE_IDLE_HOURS * 3600:
            drop(name)
            removed += 1
            continue
        total += size
        candidates.append((seen, size, name))
    limit = CACHE_LIMIT_MB * 1024 * 1024
    for seen, size, name in sorted(candidates):
        if total <= limit:
            break
        if name == keep or now - seen < CACHE_KEEP_SECONDS:
            continue
        drop(name)
        total -= size
        removed += 1
    for name in lost[:BACKFILL_PER_RUN]:
        backup_soon(name)
    return removed
