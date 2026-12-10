"""Har 10 ta asosiy slaydga nechta AI rasm — admin paneldan sozlanadi.

Sukut o'zgarmaydi: oddiy taqdimot — 5 ta (`slide_layouts.image_budget`, ilgarigi 0.5 ulush),
zamonaviy va infografik — 4 ta (`deck_logic.PHOTOS_PER_10`). Admin qiymat qo'ysa, u `bot_settings`
jadvalida turadi. Taqdimot yozuvchilari sinxron ishlaydi (alohida oqimda), shuning uchun qiymat
taqdimot boshlanishida `refresh()` bilan o'qilib, modulda saqlanadi.
"""
import logging
import time
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

KINDS = ("classic", "premium")
DEFAULTS: Dict[str, int] = {"classic": 5, "premium": 4}
LIMITS = (0, 10)
TTL = 60.0

_cache: Dict[str, Tuple[Optional[int], float]] = {}


def key(kind: str) -> str:
    return f"img_per10_{kind}"


def parse(value) -> Optional[int]:
    """Sozlama qiymati: 0..10 butun son; boshqasi — sozlanmagan (sukut)."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if LIMITS[0] <= number <= LIMITS[1] else None


def override(kind: str) -> Optional[int]:
    """Admin qo'ygan qiymat (oxirgi `refresh` bo'yicha) yoki None."""
    return _cache.get(kind, (None, 0.0))[0]


def per10(kind: str, default: Optional[int] = None) -> int:
    value = override(kind)
    if value is not None:
        return value
    return DEFAULTS[kind] if default is None else default


def set_local(kind: str, value: Optional[int]) -> None:
    """Shu jarayondagi qiymatni darhol yangilaydi (admin o'zgartirganda, testlarda)."""
    _cache[kind] = (value, time.monotonic() + TTL)


async def refresh(force: bool = False) -> None:
    """Bazadan o'qiydi (60 soniya kesh). Baza ishlamasa — avvalgi qiymat yoki sukut qoladi."""
    now = time.monotonic()
    try:
        from database.database import Database
    except Exception as e:  # pragma: no cover
        logger.warning(f"Image quota setting unavailable: {e}")
        return
    for kind in KINDS:
        cached = _cache.get(kind)
        if cached and cached[1] > now and not force:
            continue
        try:
            value = parse(await Database.get_bot_setting(key(kind)))
        except Exception as e:
            logger.warning(f"Image quota setting unavailable: {e}")
            continue
        _cache[kind] = (value, now + TTL)


async def save(kind: str, value: Optional[int]) -> None:
    """Admin paneldan: qiymatni yozadi (None — sukutga qaytaradi)."""
    from database.database import Database

    await Database.set_bot_setting(key(kind), "" if value is None else str(int(value)))
    set_local(kind, value)
