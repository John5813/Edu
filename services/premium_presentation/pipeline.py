"""Zamonaviy (premium) taqdimotni yaratishning yagona yo'li — bot ham, sayt ham shuni chaqiradi.

Ilgari bu ketma-ketlik faqat bot handleri ichida edi. Sayt qo'shilgach nusxa ko'chirish o'rniga
shu modulga ajratildi: slaydlarni yozish → rasmlar → muqova → PPTX.
"""
import asyncio
import contextlib
import contextvars
import logging
from typing import Callable, Optional, Tuple

from services import heavy_gate

log = logging.getLogger(__name__)

MIN_SLIDES = 5
MAX_SLIDES = 30
MIN_PRICE = 3000

# Matn hajmi: "kop" — ko'p matnli (fikr batafsil, har 10 slaydda 4 ta rasm), "kam" — kam matnli
# (qisqa aniq fikrlar, kompozitsiyalar, rasm ko'proq). Rang mijozdan so'ralmaydi — mavzuga qarab.
VOLUMES = ("kop", "kam")

# Og'ir bosqichlar chegaralangan vaqt ichida bajariladi.
STEP_TIMEOUTS = {"brief": 15 * 60, "render": 8 * 60}


def price_for(slide_count: int) -> int:
    """Varaq soniga qarab narx (so'm) — oddiy taqdimot narxlari bilan mos.

    10 varaq — 5 000, 15 — 7 000, 20 — 10 000 (config.PRESENTATION_PRICES). Oraliq sonlar
    shu nuqtalar orasida chiziqli hisoblanib 500 so'mgacha yaxlitlanadi.
    """
    from config import PRESENTATION_PRICES

    try:
        count = int(slide_count or 0)
    except (TypeError, ValueError):
        count = MIN_SLIDES
    count = max(MIN_SLIDES, min(count, MAX_SLIDES))
    if count in PRESENTATION_PRICES:
        return int(PRESENTATION_PRICES[count])
    points = sorted((int(k), int(v)) for k, v in PRESENTATION_PRICES.items())
    if count < points[0][0]:
        value = points[0][1] / points[0][0] * count
    elif count > points[-1][0]:
        (x1, y1), (x2, y2) = points[-2], points[-1]
        value = y2 + (y2 - y1) / (x2 - x1) * (count - x2)
    else:
        (x1, y1), (x2, y2) = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= count <= b[0])
        value = y1 + (y2 - y1) / (x2 - x1) * (count - x1)
    return max(MIN_PRICE, int(value / 500 + 0.5) * 500)


async def run_step(loop, func, *, step: str, label: str):
    """Og'ir bosqichni chegaralangan vaqt ichida bajaradi."""
    timeout = STEP_TIMEOUTS[step]
    # Brauzer bosqichi: avval og'ir ishlar darvozasidan ruxsat (server xotirasi bo'shashini kutish vaqt
    # chegarasiga kirmaydi — navbatdagi buyurtma "tugamadi" deb bekor bo'lmasin). Ruxsat kontekst orqali
    # oqimga o'tadi, ichidagi `html_render.render` qayta kutmaydi.
    gate = (heavy_gate.aslot("brauzer (taqdimot)", heavy_gate.BROWSER_MB) if step == "render"
            else contextlib.nullcontext())
    async with gate:
        # Oqimga joriy kontekst (masalan, bepul sinovning matn modeli) ham o'tadi — `run_in_executor` uni o'zi
        # o'tkazmaydi.
        context = contextvars.copy_context()
        try:
            return await asyncio.wait_for(loop.run_in_executor(None, context.run, func), timeout)
        except (asyncio.TimeoutError, TimeoutError):
            raise RuntimeError(f"{label} {int(timeout // 60)} daqiqada tugamadi — "
                               f"tashqi xizmat javob bermadi") from None


async def build_deck(topic: str, slide_count: int, *, language: str = "uz", level: int = 2,
                     preferences: str = "", source_text: str = "", author: str = "",
                     theme_key: str = "", style: str = "", volume: str = "kop", photos: bool = True,
                     photo_source: str = "mix",
                     progress_cb: Optional[Callable[[int, int], None]] = None,
                     stage_cb: Optional[Callable[[str, dict], None]] = None,
                     deck_out: Optional[dict] = None) -> Tuple[str, int, int]:
    """Taqdimotni yaratadi va PPTX yo'lini qaytaradi: (yo'l, slaydlar soni, rasmlar soni).

    `progress_cb(tayyor_bo'lak, jami)` — kontent yozilayotganda (boshqa oqimdan chaqirilishi mumkin);
    `stage_cb(nom, ma'lumot)` — bosqich almashganda: "writing", "plan" (reja tayyor: `outline`),
    "images", "render".
    Xatoda istisno ko'tariladi; pulni qaytarish chaqiruvchining ishi.

    `deck_out` berilsa (sayt): unga taqdimotning yakuniy sahifalari (`pages`), rang kaliti, reja va
    sahifa suratlari papkasi (`shots_dir`, agar berilgan bo'lsa) yoziladi — taqdimotni saytda
    varaqlash va bitta sahifani qayta yozish uchun.

    `photo_source` — rasm manbasi (mijoz tanlovi): "web" (faqat internet), "ai" (faqat AI), "mix" (sukut).
    `photos=False`: rasm qo'yilmaydi — rasm o'rnida qo'shimcha matn qoladi, muqova rasmsiz.
    `volume` — matn hajmi (`VOLUMES`); `theme_key` faqat saqlangan taqdimotni qayta yig'ish uchun (bo'sh —
    rang mavzuga qarab).
    """
    from services.premium_presentation import deck_memory, prompts

    # Hamma so'rovlardagi umumiy qoidalar (bugungi sana va h.k.) ham taqdimot tilida — oqimlarga ham o'tadi.
    # Taqdimot xotirasi (AI oldin yozgan slaydlar) taqdimot tayyor bo'lguncha turadi, keyin o'chadi.
    from services import photo_search
    # deck(): shu taqdimotning slaydlari va muqovasi bir-birining rasmini takrorlamaydi (boshqa taqdimotga ta'sir qilmaydi).
    from services.premium_presentation import fresh_facts
    with prompts.use(language), deck_memory.session(), photo_search.deck(), fresh_facts.scope():
        return await _build_deck(topic, slide_count, language=language, level=level, preferences=preferences,
                                 source_text=source_text, author=author, theme_key=theme_key, style=style,
                                 volume=volume if volume in VOLUMES else "kop", photos=photos, photo_source=photo_source,
                                 progress_cb=progress_cb, stage_cb=stage_cb, deck_out=deck_out)


async def _build_deck(topic, slide_count, *, language, level, preferences, source_text, author, theme_key,
                      style, volume, photos, progress_cb, stage_cb, deck_out,
                      photo_source="mix") -> Tuple[str, int, int]:
    from services.premium_presentation import html_images, html_render, html_slides, themes, topic_language

    loop = asyncio.get_running_loop()
    # Mavzu taqdimot tilida bo'lsin: o'zbekcha mavzu + «English» tanlansa reja sarlavhalari (slaydlar ularni
    # aynan ishlatadi) va muqova o'zbekcha chiqardi.
    topic = await asyncio.to_thread(topic_language.localize, topic, language)

    def stage(name: str, **info) -> None:
        if stage_cb:
            try:
                stage_cb(name, info)
            except Exception:  # holat yangilanmasa ham yaratish to'xtamasin
                log.debug("stage_cb xatosi", exc_info=True)

    theme = themes.for_deck(topic, style, volume, theme_key)

    # Statistika, iqtisod, siyosat: avval internetdan yangi faktlar (yili va manbasi bilan) — model yangi yillarga
    # raqam to'qimasin. Topilmasa — avvalgidek.
    from services.premium_presentation import fresh_facts
    fresh = await fresh_facts.gather(topic, preferences, language)
    # Faktlar mijoz materialidan alohida turadi (reja, har slayd, diagramma va raqamlar so'rovlari ko'radi).
    # Qattiq rejim — statistika/shaxs/tarix mavzusi yoki mijoz materiali: diagramma va «yirik raqamlar»
    # faqat material yoki faktlardagi raqamlar bilan.
    fresh_facts.remember(fresh, language)
    fresh_facts.set_material(source_text, strict=bool(source_text) or fresh_facts.needs(topic, preferences))

    stage("writing")
    # Har 10 slaydga rasm soni admin paneldan (sinxron yozuvchi oqimdan oldin o'qiladi).
    from services import image_quota
    await image_quota.refresh()
    outline_out: dict = {}
    pages = await run_step(
        loop,
        lambda: html_slides.write_slides(
            topic, slide_count, theme, language=language, level=level, preferences=preferences,
            source_text=source_text, author=author, progress_cb=progress_cb, outline_out=outline_out,
            plan_cb=lambda outline: stage("plan", outline=outline)),
        step="brief", label="Slaydlarni yozish")

    stage("images", slides=len(pages))
    placed = 0
    if photos:
        try:
            pages, placed = await html_images.fill_photos(pages, limit=html_images.photo_limit(slide_count, volume),
                                                            topic=topic, source=photo_source,
                                                            formulas=outline_out.get("family") in ("aniq", "hisob"))
        except Exception as exc:
            log.warning("Rasmlar qo'yilmadi: %s", exc)
        try:
            pages, cover_done = await html_images.fill_cover(pages, topic, source=photo_source)
            placed += 1 if cover_done else 0
        except Exception as exc:
            log.warning("Muqova rasmi qo'yilmadi: %s", exc)
        if volume != "kam":    # infografikada fon rasmini dizayner o'zi qo'yadi
            pages = html_images.add_backdrops(pages)

    stage("render", slides=len(pages), photos=placed)
    final: list = []
    shots = (deck_out or {}).get("shots_dir")
    # Kam matnli taqdimot: sahifalar vektor uslublar bilan (eski kompozitsiyalar bilan aralash) chiziladi.
    designer = None
    if volume == "kam":
        from services.premium_presentation.designer import Designer

        designer = Designer(theme, topic, family=outline_out.get("family", ""), pages=pages)
    path = await run_step(
        loop,
        lambda: html_render.render(
            pages,
            repair=lambda page, problems: html_slides.fix_slide(page, problems, theme, language),
            # Kam matnli kompozitsiyalarda bo'sh joy ataylab qoldirilgan — u matn bilan to'ldirilmaydi.
            explain=None if volume == "kam" else (lambda page, area: html_slides.fill_gap(page, area, theme, language)),
            collect=final if deck_out is not None else None, shots_dir=shots,
            native=designer.draw if designer else None),
        step="render", label="Slaydlarni suratga olish")
    if designer:
        designer.close()
    if deck_out is not None:
        deck_out.update(pages=final if len(final) == len(pages) else pages, theme_key=theme.key, volume=volume,
                        family=outline_out.get("family", ""), outline=outline_out.get("outline", []),
                        design_seed=designer.seed if designer else None)
    return path, len(pages), placed
