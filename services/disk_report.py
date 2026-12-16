"""Admin panel «💾 Xotira hisoboti»: serverda nima qancha joy egallayotgani.

Faqat o'qiydi, hech narsani o'chirmaydi. Server diski kichik (~2 GB), shuning uchun nima tozalanishi
kerakligini taxmin bilan emas, shu hisobotdagi raqamlar bilan hal qilamiz.
"""

import asyncio
import html
import os
import shutil
import sqlite3
from typing import Dict, List, Tuple

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _size(path: str) -> int:
    """Papka (yoki fayl) hajmi baytda; ramziy havolalar kuzatilmaydi."""
    if os.path.isfile(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    total = 0
    for base, dirs, files in os.walk(path, followlinks=False):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                pass
    return total


def _count(path: str) -> int:
    try:
        return sum(1 for name in os.listdir(path) if not name.startswith("."))
    except OSError:
        return 0


def mb(value: int) -> str:
    value = value / (1024 * 1024)
    return f"{value:.0f} MB" if value >= 10 else f"{value:.1f} MB"


def _top_level() -> List[Tuple[str, int]]:
    """Loyiha ildizidagi har bir papka va fayl hajmi (eng kattasi birinchi)."""
    rows = []
    try:
        names = os.listdir(_ROOT)
    except OSError:
        return rows
    for name in names:
        rows.append((name, _size(os.path.join(_ROOT, name))))
    rows.sort(key=lambda row: row[1], reverse=True)
    return rows


def _db_file() -> str:
    from database.database import DATABASE_FILE
    return DATABASE_FILE if os.path.isabs(DATABASE_FILE) else os.path.join(_ROOT, DATABASE_FILE)


def _db_tables(path: str) -> List[Tuple[str, int, int]]:
    """(jadval, qatorlar, taxminiy hajm baytda) — `dbstat` bo'lmasa hajm 0."""
    rows = []
    if not os.path.isfile(path):
        return rows
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        sizes: Dict[str, int] = {}
        try:
            for name, size in conn.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
                sizes[name] = int(size or 0)
        except sqlite3.Error:
            pass
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            try:
                count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            except sqlite3.Error:
                count = -1
            rows.append((table, int(count), sizes.get(table, 0)))
    finally:
        conn.close()
    rows.sort(key=lambda row: (row[2], row[1]), reverse=True)
    return rows


def _store_stats(path: str) -> Dict:
    """Eski do'kon (tozalanmagan bo'lsa): ishlar, sotuvlar va oxirgi sotuv sanasi."""
    stats = {"items": 0, "active": 0, "orders": 0, "paid_sum": 0, "last_sale": ""}
    if not os.path.isfile(path):
        return stats
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        try:
            stats["items"], stats["active"] = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(is_active), 0) FROM store_items").fetchone()
        except sqlite3.Error:
            pass
        try:
            row = conn.execute("SELECT COUNT(*), COALESCE(SUM(price), 0), MAX(COALESCE(paid_at, created_at)) "
                               "FROM store_orders WHERE status = 'paid'").fetchone()
            stats["orders"], stats["paid_sum"], stats["last_sale"] = row[0], row[1], (row[2] or "")[:10]
        except sqlite3.Error:
            pass
    finally:
        conn.close()
    return stats


def collect() -> Dict:
    from config import TEMP_DIR
    from services import store_cleanup, web_jobs

    disk = shutil.disk_usage(_ROOT)
    previews = store_cleanup.preview_dir()
    temp = TEMP_DIR if os.path.isabs(TEMP_DIR) else os.path.join(_ROOT, TEMP_DIR)
    results = web_jobs.RESULTS_DIR
    shares = os.path.join(results, "shares")
    db_file = _db_file()
    return {
        "disk": {"total": disk.total, "used": disk.used, "free": disk.free},
        "top": _top_level(),
        "parts": [
            ("Saytdagi ishlar (data/web_jobs)", _size(results), _count(results)),
            ("  shundan 3D ko'rish nusxalari", _size(shares), _count(shares)),
            *([("Eski do'kon rasmlari (store_previews)", _size(previews), _count(previews))]
              if os.path.isdir(previews) else []),
            ("Vaqtinchalik (temp)", _size(temp), _count(temp)),
            ("Tibbiy rasmlar keshi (data/medlib_cache)", _size(_medlib_cache()), _count(_medlib_cache())),
            ("Baza (bot.db)", _size(db_file), 0),
            ("Git tarixi (.git)", _size(os.path.join(_ROOT, ".git")), 0),
        ],
        "tables": _db_tables(db_file),
        "store": _store_stats(db_file),
        "medlib": _medlib_stats(db_file),
    }


def _medlib_cache() -> str:
    from services.medlib import library
    return library.CACHE_DIR


def _medlib_stats(db_file: str) -> Dict:
    """Tibbiy rasm kutubxonasi: omborga yuklanganlari (jadval hali bo'lmasa — bo'sh)."""
    try:
        conn = sqlite3.connect(db_file)
        try:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='medlib_images'").fetchone():
                return {}
        finally:
            conn.close()
        from services.medlib import library
        return library.stats(db_file)
    except Exception:                                   # noqa: BLE001
        return {}


def render(data: Dict) -> str:
    disk = data["disk"]
    used = disk["used"] / disk["total"] * 100 if disk["total"] else 0
    lines = ["💾 <b>Xotira hisoboti</b>\n",
             f"Disk: {mb(disk['used'])} band / {mb(disk['total'])} ({used:.0f}%), bo'sh: <b>{mb(disk['free'])}</b>\n",
             "<b>Asosiy qismlar</b>"]
    for label, size, count in data["parts"]:
        extra = f" · {count} ta" if count else ""
        lines.append(f"• {html.escape(label)}: <b>{mb(size)}</b>{extra}")
    lines.append("\n<b>Loyiha papkasi (eng kattalari)</b>")
    for name, size in data["top"][:10]:
        lines.append(f"• {html.escape(name)}: {mb(size)}")
    lines.append("\n<b>Baza jadvallari (eng kattalari)</b>")
    for table, count, size in data["tables"][:10]:
        part = f"{mb(size)}, " if size else ""
        lines.append(f"• {html.escape(table)}: {part}{count} qator")
    med = data.get("medlib") or {}
    if med.get("jami"):
        lines.append("\n<b>Tibbiy rasm kutubxonasi</b> (yopiq omborda, serverda emas)")
        lines.append(f"• Tayyor: {med['tayyor']} / {med['jami']} ta ({mb(med['hajm'])})"
                     + (f", navbatda {med['kutmoqda']}" if med.get("kutmoqda") else "")
                     + (f", yaroqsiz {med['xato']}" if med.get("xato") else ""))
    store = data["store"]
    if not (store["items"] or store["orders"]):
        return "\n".join(lines)
    lines.append("\n<b>Eski do'kon</b>")
    lines.append(f"• Ishlar: {store['items']} ta (faol {store['active']})")
    sale = f", oxirgisi {store['last_sale']}" if store["last_sale"] else ""
    total = f"{store['paid_sum']:,}".replace(",", " ")
    lines.append(f"• Sotuvlar: {store['orders']} ta, {total} so'm{sale}")
    return "\n".join(lines)


async def report() -> str:
    return render(await asyncio.to_thread(collect))
