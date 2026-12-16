"""Eski «Tayyor mavzular» do'konini serverdan bir marta tozalash.

Do'kon kodi olib tashlandi. Bot yangi kod bilan birinchi marta ishga tushganda (`init_db` oxirida):
  1) `store_orders` va `store_items` jadvallari o'chiriladi (sotuvlar tarixi ham — admin qarori);
  2) ko'rgazma rasmlari papkasi (`store_previews`) o'chiriladi;
  3) baza ixchamlanadi (VACUUM) — o'chirilgan qatorlar egallagan joy diskka qaytadi.

Telegram ombordagi fayllarga tegilmaydi: ombor kanali sayt fayllari va 3D ko'rish paketlari uchun ishlatilmoqda.
Qayta ishga tushganda hech narsa qilmaydi: jadval ham, papka ham yo'q bo'lsa — darhol qaytadi.
"""
import asyncio
import logging
import os
import shutil
from typing import Dict

import aiosqlite

logger = logging.getLogger(__name__)

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = ("store_orders", "store_items")          # avval sotuvlar (item_id → store_items ga bog'langan)


def preview_dir() -> str:
    path = os.getenv("STORE_PREVIEW_DIR", "store_previews")
    return path if os.path.isabs(path) else os.path.join(_ROOT, path)


def _dir_size(path: str) -> int:
    total = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                pass
    return total


async def run(db_file: str) -> Dict:
    """Tozalaydi va nima qilinganini qaytaradi: {"tables": [...], "rows": n, "preview_bytes": n, "freed": n}."""
    report = {"tables": [], "rows": 0, "preview_bytes": 0, "freed": 0}
    folder = preview_dir()
    if os.path.isdir(folder):
        report["preview_bytes"] = await asyncio.to_thread(_dir_size, folder)
        await asyncio.to_thread(shutil.rmtree, folder, True)
        if os.path.isdir(folder):
            logger.warning("Eski do'kon rasmlari papkasi to'liq o'chmadi: %s", folder)

    report["freed"] = report["preview_bytes"]
    if not os.path.isfile(db_file):
        return report
    async with aiosqlite.connect(db_file) as db:
        async with db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN (%s)" % ",".join("?" * len(TABLES)),
                TABLES) as cursor:
            present = {row[0] for row in await cursor.fetchall()}
        if not present:
            return report
        before = os.path.getsize(db_file)
        for table in TABLES:
            if table not in present:
                continue
            async with db.execute(f'SELECT COUNT(*) FROM "{table}"') as cursor:
                report["rows"] += (await cursor.fetchone())[0]
            await db.execute(f'DROP TABLE IF EXISTS "{table}"')
            report["tables"].append(table)
        await db.commit()
        try:
            await db.execute("VACUUM")             # bo'sh sahifalar diskka qaytadi (disk juda to'la bo'lsa — o'tkazib yuboriladi)
        except Exception as exc:
            logger.warning("Baza ixchamlanmadi (VACUUM): %s — jadvallar baribir o'chirildi", exc)
    report["freed"] = max(0, before - os.path.getsize(db_file)) + report["preview_bytes"]
    logger.info("Eski do'kon tozalandi: jadvallar %s (%s qator), rasmlar %.1f MB, jami bo'shadi %.1f MB",
                ", ".join(report["tables"]), report["rows"], report["preview_bytes"] / 1048576,
                report["freed"] / 1048576)
    return report
