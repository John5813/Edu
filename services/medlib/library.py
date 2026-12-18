"""Tibbiy rasm kutubxonasi: katalog (bazada), fayllar (yopiq Telegram omborida), kichik mahalliy kesh.

Nega shunday: serverda joy kam (~2 GB). Rasmlar repoda ham, serverda ham doimiy saqlanmaydi:

1. Repoda faqat manifest — `data/medlib/*.json` (manba havolasi, nomi, o'lchami, kategoriya, litsenziya).
2. Server ishga tushganda fon vazifasi (`startup`) manifestni bazaga (`medlib_images`) yozadi va hali
   omborga yuklanmagan rasmlarni birma-bir: manbadan oladi → oq fonga qo'yadi → yopiq guruhga yuklaydi →
   `file_id` ni bazaga yozadi → mahalliy nusxani o'chiradi. Sekin (Telegram cheklovi), lekin bir marta.
3. Taqdimotga rasm kerak bo'lganda (`find`) mos rasm katalogdan tanlanadi va ombordan keshga olinadi
   (`data/medlib_cache`, hajmi cheklangan — eskisi o'chadi).

Ombor — `web_archive.chat_id()` (WEB_ARCHIVE_CHAT_ID yoki STORE_VAULT_CHAT_ID). U bo'lmasa kutubxona
o'chiq: taqdimotlar avvalgidek internet/AI rasmlari bilan chiqadi.
"""
import asyncio
import glob
import io
import json
import logging
import os
import shutil
import sqlite3
import time
import urllib.request
from typing import Dict, List, Optional

from services.medlib import match

log = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST_DIR = os.path.join(ROOT, "data", "medlib")
CACHE_DIR = os.getenv("MEDLIB_CACHE_DIR") or os.path.join(ROOT, "data", "medlib_cache")
CACHE_LIMIT = int(os.getenv("MEDLIB_CACHE_MB", "80")) * 1024 * 1024
MAX_SIDE = 1600
UA = "Mozilla/5.0 (compatible; edu-catalog/1.0)"
UPLOAD_PAUSE = float(os.getenv("MEDLIB_UPLOAD_PAUSE", "3.5"))   # guruhga ~17 xabar/daqiqa
MAX_TRIES = 3
RETRY_ROUNDS = 3          # urinishlari tugaganlar navbat oxirida yana necha marta sinaladi

_DDL = """CREATE TABLE IF NOT EXISTS medlib_images(
    key TEXT PRIMARY KEY, source TEXT, title TEXT, url TEXT, page TEXT, w INTEGER, h INTEGER,
    cats TEXT, tags TEXT, credit TEXT, license TEXT,
    file_id TEXT DEFAULT '', bytes INTEGER DEFAULT 0, status TEXT DEFAULT 'new', tries INTEGER DEFAULT 0,
    updated REAL DEFAULT 0)"""

_index: Optional[match.Index] = None
_index_at = 0.0
_import_task: Optional[asyncio.Task] = None


def db_file() -> str:
    from database.database import DATABASE_FILE
    return DATABASE_FILE


def _connect(path: str = "") -> sqlite3.Connection:
    con = sqlite3.connect(path or db_file(), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute(_DDL)
    return con


# ───────────────────────────────────────── manifest → katalog

def manifest_items(folder: str = "") -> List[Dict]:
    """Repodagi manifestlar: har fayl {source, credit, license, items:[{k,t,u,p,w,h,c,g}]}."""
    out: List[Dict] = []
    for path in sorted(glob.glob(os.path.join(folder or MANIFEST_DIR, "*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            log.warning("Tibbiy kutubxona: manifest o'qilmadi (%s): %s", path, exc)
            continue
        for it in data.get("items", []):
            if not it.get("k") or not it.get("u"):
                continue
            out.append({"key": f"{data.get('source', 'x')}:{it['k']}", "source": data.get("source", ""),
                        "title": it.get("t", ""), "url": it["u"], "page": it.get("p", ""),
                        "w": int(it.get("w") or 0), "h": int(it.get("h") or 0),
                        "cats": it.get("c") or [], "tags": it.get("g") or [],
                        # Yozuvning o'z muallifi bo'lishi mumkin (3D atlas: BodyParts3D / Z-Anatomy / o'zimiz).
                        "credit": it.get("cr") or data.get("credit", ""),
                        "license": it.get("li") if "li" in it else data.get("license", "")})
    return out


# Kutubxonadan butunlay olib tashlangan rasmlar: manifest qayta yaratilsa ham katalogga qaytmaydi.
# «Skin (whole body surface)» — yalang'och butun tana (taqdimotda o'rinsiz).
BLOCKED = {"atlas3d:teri-0", "atlas3d:teri-1", "atlas3d:teri-2", "atlas3d:teri-3", "atlas3d:teri-4",
           "atlas3d:teri-5"}


def sync_manifest(path: str = "", folder: str = "") -> int:
    """Manifestdagi yangi rasmlarni katalogga qo'shadi, mavjudlarining ma'lumotini yangilaydi (file_id saqlanadi).

    Manifestdan olib tashlangan (yoki `BLOCKED`) rasm katalogdan ham o'chiriladi — taqdimotga boshqa tushmaydi."""
    items = [it for it in manifest_items(folder) if it["key"] not in BLOCKED]
    con = _connect(path)
    try:
        if items:
            # Faqat o'qilgan manifest manbalari solishtiriladi: bitta fayl o'qilmay qolsa, uning butun manbasi
            # (va ombordagi file_id lari) o'chib ketmasin.
            keep = {it["key"] for it in items}
            sources = {it["source"] for it in items}
            gone = [key for key, source in con.execute("SELECT key, source FROM medlib_images")
                    if key in BLOCKED or (source in sources and key not in keep)]
            with con:
                con.executemany("DELETE FROM medlib_images WHERE key=?", [(k,) for k in gone])
            for key in gone:
                base = _cache_path(key)
                for cached in glob.glob(glob.escape(base) + ".*") + [base]:
                    try:
                        os.remove(cached)
                    except OSError:
                        pass
            if gone:
                log.info("Tibbiy kutubxona: %d ta rasm katalogdan olib tashlandi", len(gone))
        with con:
            for it in items:
                con.execute(
                    "INSERT INTO medlib_images(key,source,title,url,page,w,h,cats,tags,credit,license,updated) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET title=excluded.title, "
                    "page=excluded.page, w=excluded.w, h=excluded.h, cats=excluded.cats, tags=excluded.tags, "
                    "credit=excluded.credit, license=excluded.license, "
                    "url=excluded.url, status=CASE WHEN medlib_images.url<>excluded.url THEN 'new' "
                    "ELSE medlib_images.status END",
                    (it["key"], it["source"], it["title"], it["url"], it["page"], it["w"], it["h"],
                     json.dumps(it["cats"], ensure_ascii=False), json.dumps(it["tags"], ensure_ascii=False),
                     it["credit"], it["license"], time.time()))
    finally:
        con.close()
    _drop_index()
    return len(items)


def _retry_failed(path: str = ""):
    """Qayta ishga tushganda vaqtinchalik xato bilan qolgan rasmlar yana sinaladi."""
    con = _connect(path)
    try:
        with con:
            con.execute("UPDATE medlib_images SET tries=0 WHERE status='new'")
    finally:
        con.close()


def stats(path: str = "") -> Dict[str, int]:
    try:
        con = _connect(path)
    except Exception:
        return {}
    try:
        rows = con.execute("SELECT status, COUNT(*), COALESCE(SUM(bytes),0) FROM medlib_images GROUP BY status")
        out = {"jami": 0, "tayyor": 0, "kutmoqda": 0, "xato": 0, "hajm": 0}
        for status, count, size in rows:
            out["jami"] += count
            key = {"ok": "tayyor", "new": "kutmoqda", "bad": "xato"}.get(status, "kutmoqda")
            out[key] += count
            out["hajm"] += size if status == "ok" else 0
        return out
    finally:
        con.close()


# ───────────────────────────────────────── qidiruv

def _drop_index():
    global _index, _index_at
    _index, _index_at = None, 0.0


def _load_index(path: str = "") -> match.Index:
    """Faqat omborga yuklangan (`ok`) rasmlar. 10 daqiqada bir yangilanadi (import davom etayotgan bo'lsa)."""
    global _index, _index_at
    if _index is not None and time.time() - _index_at < 600 and not path:
        return _index
    con = _connect(path)
    try:
        rows = con.execute("SELECT key,title,url,w,h,cats,tags,credit,license,file_id,source "
                           "FROM medlib_images WHERE status='ok' AND file_id<>''").fetchall()
    finally:
        con.close()
    items = []
    for r in rows:
        it = dict(r)
        it["cats"] = json.loads(it["cats"] or "[]")
        it["tags"] = json.loads(it["tags"] or "[]")
        items.append(it)
    index = match.Index(items, corpus=_corpus())
    if not path:
        _index, _index_at = index, time.time()
    return index


_CORPUS: List[Dict] = []


def _corpus() -> List[Dict]:
    """Butun manifest (so'z noyobligi uchun) — bir marta o'qiladi."""
    if not _CORPUS:
        _CORPUS.extend(manifest_items())
    return _CORPUS


def is_medical_deck(topic: str, prompts: List[str]) -> bool:
    """Taqdimot tibbiy mavzudami: umumiy tibbiy so'zlar yoki a'zo/kasallik nomlari (o'zbekcha/ruscha ham)."""
    try:
        from services.together_service import is_medical
        if is_medical(topic, *prompts):
            return True
    except Exception:                                   # noqa: BLE001
        pass
    return bool(match.foreign_words(topic)) or any(
        w in _ORGAN_WORDS for w in match.words(topic))


_ORGAN_WORDS = set(match.FOREIGN.values()) | {"physiology", "pathology", "histology", "cardiology",
                                              "neurology", "hematology", "embryology", "immunology"}


async def find(topic: str, slots: List[Dict[str, str]], bot=None, path: str = "") -> List[Optional[Dict]]:
    """Har slot ({prompt, heading}) uchun {path, credit, license, title} yoki None.

    Fayl ombordan keshga olinadi; olinmasa — None (slot odatdagi yo'l bilan to'ldiriladi)."""
    empty: List[Optional[Dict]] = [None] * len(slots)
    if not slots:
        return empty
    try:
        index = await asyncio.to_thread(_load_index, path)
    except Exception as exc:
        log.warning("Tibbiy kutubxona: katalog o'qilmadi: %s", exc)
        return empty
    if not index.items:
        return empty
    picks = match.pick(index, slots, topic)
    out: List[Optional[Dict]] = []
    for chosen in picks:
        if chosen is None:
            out.append(None)
            continue
        it = index.items[chosen]
        local = await fetch(it, bot)
        out.append({"path": local, "credit": it.get("credit") or "", "license": it.get("license") or "",
                    "title": it.get("title") or "", "key": it["key"]} if local else None)
    return out


def topic_pictures(topic: str, limit: int = 20, path: str = "") -> List[Dict]:
    """Reja uchun: omborda tayyor turgan, mavzuga oid rasmlar [{key, title, about}] (ko'pi bilan `limit`).

    Reja slaydlarni shu rasmlarga qarab tuzadi va har rasmli slaydga bittasini biriktiradi — slayd matni
    rasmda ko'rinayotgan narsa haqida yoziladi (avval matn, keyin rasm qidirilganda ular mos kelmasdi)."""
    try:
        index = _load_index(path)
    except Exception as exc:
        log.warning("Tibbiy kutubxona: katalog o'qilmadi: %s", exc)
        return []
    out = []
    for i in match.topic_pictures(index, topic, limit):
        it = index.items[i]
        cats = [c for c in it.get("cats") or [] if c and not c.startswith(("Anatomy and", "Medical Spec", "3D"))]
        about = " / ".join(dict.fromkeys(cats[-2:]))
        if it.get("source") == "atlas3d" or (it.get("key") or "").startswith("atlas3d:"):
            about = (about + " / " if about else "") + "3D model"
        out.append({"key": it["key"], "title": it.get("title") or "", "about": about})
    return out


async def by_key(key: str, bot=None, path: str = "") -> Optional[Dict]:
    """Rejada slaydga biriktirilgan rasm: {path, credit, license, title, key} yoki None."""
    try:
        index = await asyncio.to_thread(_load_index, path)
    except Exception as exc:
        log.warning("Tibbiy kutubxona: katalog o'qilmadi: %s", exc)
        return None
    for it in index.items:
        if it["key"] == key:
            local = await fetch(it, bot)
            return {"path": local, "credit": it.get("credit") or "", "license": it.get("license") or "",
                    "title": it.get("title") or "", "key": key} if local else None
    return None


# ───────────────────────────────────────── kesh va ombor

def _bot(bot=None):
    if bot is not None:
        return bot
    try:
        import webapp
        return webapp.BOT
    except Exception:                                   # noqa: BLE001
        return None


def _cache_path(key: str) -> str:
    """Keshdagi fayl (kengaytmasiz asos): chizma — .png, fotosurat/3D surat — .jpg."""
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in key)
    return os.path.join(CACHE_DIR, safe)


def _ext(path: str) -> str:
    with open(path, "rb") as fh:
        head = fh.read(4)
    return ".jpg" if head[:3] == b"\xff\xd8\xff" else ".png"


def _trim_cache():
    try:
        files = [(os.path.getatime(p), os.path.getsize(p), p)
                 for pattern in ("*.png", "*.jpg") for p in glob.glob(os.path.join(CACHE_DIR, pattern))]
    except OSError:
        return
    total = sum(size for _, size, _ in files)
    for _, size, p in sorted(files):
        if total <= CACHE_LIMIT:
            break
        try:
            os.remove(p)
            total -= size
        except OSError:
            pass


async def fetch(item: Dict, bot=None) -> Optional[str]:
    """Rasmning vaqtinchalik nusxasi (chaqiruvchi o'zi o'chiradi). Kesh asl nusxasi qoladi."""
    base = _cache_path(item["key"])
    cached = next((base + e for e in (".png", ".jpg") if os.path.exists(base + e)), "")
    if not cached:
        bot = _bot(bot)
        if bot is None or not item.get("file_id"):
            return None
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = base + ".part"
        try:
            info = await bot.get_file(item["file_id"])
            await bot.download_file(info.file_path, destination=tmp)
            cached = base + _ext(tmp)
            os.replace(tmp, cached)
        except Exception as exc:
            log.warning("Tibbiy kutubxona: ombordan olinmadi (%s): %s", item["key"], exc)
            try:
                os.remove(tmp)
            except OSError:
                pass
            return None
        await asyncio.to_thread(_trim_cache)
    try:
        os.utime(cached)
    except OSError:
        pass
    # Taqdimot rasmni o'qib bo'lgach faylni o'chiradi — kesh nusxasi saqlanib qolishi uchun alohida nusxa.
    copy = os.path.join(CACHE_DIR, f"use_{os.getpid()}_{time.time_ns()}{os.path.splitext(cached)[1]}")
    try:
        shutil.copyfile(cached, copy)
    except OSError:
        return None
    return copy


def prepare(raw: bytes) -> bytes:
    """Shaffof PNG → oq fonli PNG, uzun tomoni MAX_SIDE dan oshmaydi. Yaroqsiz rasm — ValueError."""
    from PIL import Image

    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception as exc:                            # noqa: BLE001 — rasm emas yoki buzuq
        raise ValueError(f"rasm o'qilmadi: {exc}") from exc
    if min(im.size) < 64:
        raise ValueError("rasm juda kichik")
    photo = im.format in ("JPEG", "WEBP") and "A" not in im.getbands()
    im = im.convert("RGBA")
    if max(im.size) > MAX_SIDE:
        im.thumbnail((MAX_SIDE, MAX_SIDE))
    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.split()[3])
    out = io.BytesIO()
    # Chizma — PNG (chiziqlar tiniq), fotosurat va 3D surat — JPEG (PNG da 5–10 barobar katta bo'lardi).
    if photo:
        bg.save(out, "JPEG", quality=88, optimize=True)
    else:
        bg.save(out, "PNG", optimize=True)
    return out.getvalue()


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read(25 * 1024 * 1024 + 1)
    if len(data) > 25 * 1024 * 1024:
        raise ValueError("rasm juda katta")
    return data


async def import_pending(bot=None, path: str = "", limit: int = 0, download=None,
                         pause: float = UPLOAD_PAUSE) -> Dict[str, int]:
    """Omborga hali yuklanmagan rasmlarni yuklaydi. {"ok", "bad"} sonlari."""
    from aiogram.types import BufferedInputFile

    from services import web_archive

    bot, chat = _bot(bot), web_archive.chat_id()
    done = {"ok": 0, "bad": 0, "fail": 0}
    if bot is None or not chat:
        return done
    download = download or _download
    con = _connect(path)
    try:
        rows = con.execute("SELECT key,title,url,credit FROM medlib_images WHERE status='new' AND tries<? "
                           "ORDER BY key" + (" LIMIT %d" % int(limit) if limit else ""), (MAX_TRIES,)).fetchall()
    finally:
        con.close()
    for row in rows:
        key, title, url = row["key"], row["title"], row["url"]
        file_id, size, status, flood = "", 0, "new", False
        try:
            data = await asyncio.to_thread(prepare, await asyncio.to_thread(download, url))
            size = len(data)
            name = key.split(":", 1)[-1][:60] + (".jpg" if data[:3] == b"\xff\xd8\xff" else ".png")
            sent = await bot.send_document(chat, BufferedInputFile(data, filename=name),
                                           caption=f"🩺 Kutubxona · {title}"[:200], parse_mode=None,
                                           disable_notification=True)
            file_id = getattr(getattr(sent, "document", None), "file_id", "") or ""
            status = "ok" if file_id else "new"
        except ValueError as exc:
            log.info("Tibbiy kutubxona: rasm yaroqsiz (%s): %s", key, exc)
            status = "bad"
        except Exception as exc:
            log.warning("Tibbiy kutubxona: yuklanmadi (%s): %s", key, exc)
            retry = getattr(exc, "retry_after", None)
            if retry:
                # Telegram «juda tez» dedi — rasmda ayb yo'q: urinish hisoblanmaydi.
                await asyncio.sleep(float(retry) + 1)
                flood = True
        con = _connect(path)
        try:
            with con:
                con.execute("UPDATE medlib_images SET file_id=?, bytes=?, status=?, tries=tries+?, updated=? "
                            "WHERE key=?", (file_id, size, status, 0 if status == "ok" or flood else 1,
                                            time.time(), key))
        finally:
            con.close()
        if status in ("ok", "bad"):
            done[status] += 1
        else:
            done["fail"] += 1
        if pause:
            await asyncio.sleep(pause)
    if done["ok"]:
        _drop_index()
    return done


def pending_count(path: str = "") -> int:
    """Hali omborga yuklanmagan va urinishlari tugamagan rasmlar soni."""
    con = _connect(path)
    try:
        return con.execute("SELECT COUNT(*) FROM medlib_images WHERE status='new' AND tries<?",
                           (MAX_TRIES,)).fetchone()[0]
    finally:
        con.close()


def stuck_count(path: str = "") -> int:
    """Urinishlari tugagan, lekin hali yuklanmagan rasmlar."""
    con = _connect(path)
    try:
        return con.execute("SELECT COUNT(*) FROM medlib_images WHERE status='new' AND tries>=?",
                           (MAX_TRIES,)).fetchone()[0]
    finally:
        con.close()


async def startup(bot=None, delay: float = 60, retry_wait: float = 120.0):
    """Server ishga tushgach: manifest → katalog, so'ng fonda omborga import (bloklamaydi)."""
    await asyncio.sleep(delay)
    try:
        count = await asyncio.to_thread(sync_manifest)
        await asyncio.to_thread(_retry_failed)
        log.info("Tibbiy kutubxona: manifestda %d ta rasm", count)
    except Exception as exc:
        log.warning("Tibbiy kutubxona: manifest katalogga yozilmadi: %s", exc)
        return
    wait, rounds = 0.0, 0
    while True:
        try:
            done = await import_pending(bot, limit=50, pause=UPLOAD_PAUSE)
        except Exception as exc:
            log.warning("Tibbiy kutubxona: import xatosi: %s", exc)
            done = {"ok": 0, "bad": 0, "fail": 0}
        if done["ok"] or done["bad"]:
            wait = 0.0
            log.info("Tibbiy kutubxona: omborga +%d (yaroqsiz %d, xato %d)", done["ok"], done["bad"], done["fail"])
            continue
        left = await asyncio.to_thread(pending_count)
        if not left:
            # Navbat tugadi, lekin uzoq uzilishda urinishlari tugab qolgan rasmlar bo'lishi mumkin — ular
            # biroz kutib yana sinaladi (ko'pi bilan RETRY_ROUNDS marta; buzuq rasm «bad» bo'lib ketadi).
            stuck = await asyncio.to_thread(stuck_count)
            if not stuck or rounds >= RETRY_ROUNDS:
                if stuck:
                    log.warning("Tibbiy kutubxona: %d ta rasm yuklanmadi (keyingi ishga tushishda yana sinaladi)",
                                stuck)
                break
            rounds += 1
            await asyncio.sleep(max(retry_wait, 600.0) if retry_wait else 0)
            await asyncio.to_thread(_retry_failed)
            continue
        # Bo'lakdagi hammasi vaqtinchalik xato bilan o'tmadi (tarmoq, GitHub, Telegram cheklovi). Ilgari sikl shu
        # yerda butunlay to'xtardi — import 270 da qotib qolardi. Endi kutib, davom etadi.
        wait = min(max(wait * 2, retry_wait), 1800.0)
        log.warning("Tibbiy kutubxona: bo'lak o'tmadi, %d ta qoldi — %.0f s dan keyin qayta", left, wait)
        await asyncio.sleep(wait)
