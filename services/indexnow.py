"""IndexNow: sayt sahifalari haqida Yandex va Bing'ga xabar berish (Google sayt xaritasini o'zi o'qiydi)."""
import asyncio
import hashlib
import logging
import re
from typing import List, Optional

logger = logging.getLogger(__name__)

INDEXNOW_ENDPOINT = "https://yandex.com/indexnow"
INDEXNOW_EXTRA = ("https://api.indexnow.org/indexnow",)


def indexnow_key() -> str:
    from config import BOT_TOKEN

    return hashlib.sha256(("edu-indexnow|" + (BOT_TOKEN or "")).encode()).hexdigest()[:32]


def _public_host() -> Optional[str]:
    """Haqiqiy domen (IP, localhost va Replit sinov domeni emas) — aks holda xabar berilmaydi."""
    import webapp

    url = webapp.public_url("")
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0]
    if not url.startswith("https://") or not host or re.fullmatch(r"[\d.]+", host):
        return None
    if host.startswith("localhost") or host.endswith((".replit.dev", ".repl.co")):
        return None
    return host


async def ping(paths: List[str]) -> bool:
    """Yangi/yangilangan sahifalarni IndexNow orqali bildiradi. Hech qachon xato ko'tarmaydi."""
    import aiohttp

    host = _public_host()
    if not host or not paths:
        return False
    key = indexnow_key()
    body = {"host": host, "key": key, "keyLocation": f"https://{host}/{key}.txt",
            "urlList": [f"https://{host}{path}" for path in paths][:10000]}
    ok = False
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            for endpoint in (INDEXNOW_ENDPOINT,) + INDEXNOW_EXTRA:
                try:
                    async with session.post(endpoint, json=body) as response:
                        ok = ok or response.status in (200, 202)
                        if response.status not in (200, 202):
                            logger.info("IndexNow %s: %s", endpoint, response.status)
                except Exception as exc:
                    logger.info("IndexNow %s: %s", endpoint, exc)
    except Exception as exc:
        logger.info("IndexNow bajarilmadi: %s", exc)
    return ok


async def announce_all() -> None:
    """Saytdagi hamma ochiq sahifani bir marta bildiradi (ro'yxat o'zgarganda yana)."""
    from database.database import Database
    from webapp.site_pages import public_paths

    if not _public_host():
        return
    paths = public_paths()
    stamp = hashlib.sha1("\n".join(paths).encode()).hexdigest()[:16]
    if await Database.get_bot_setting("indexnow_stamp") == stamp:
        return
    if await ping(paths):
        await Database.set_bot_setting("indexnow_stamp", stamp)


async def startup() -> None:
    """Bot ishga tushgach fonda (30 soniyadan keyin) sahifalarni e'lon qiladi."""
    await asyncio.sleep(30)
    try:
        await announce_all()
    except Exception as exc:
        logger.info("IndexNow e'loni bajarilmadi: %s", exc)
