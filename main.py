import asyncio
import glob
import io
import logging
import os
import signal
import time
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher
from aiogram.types import ErrorEvent, BufferedInputFile

# Load environment variables from .env file
load_dotenv()
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.handlers import start, documents, payments, admin, settings, samples, media
from bot.handlers import prices as prices_handler
from bot.handlers import converter
from bot.handlers import pptx_converter
from bot.handlers import abs_converter
from bot.handlers import book_translate
from bot.handlers import test as test_handler
from bot.handlers import premium_presentation as premium_presentation_handler
from bot.handlers import project_work
from bot.handlers import store
from bot.handlers import stray_files as stray_files_handler
from bot.handlers import reengage as reengage_handler
from bot.middlewares import LanguageMiddleware, DatabaseMiddleware
from database.database import init_db
from config import ADMIN_IDS, BOT_TOKEN, DOCUMENTS_DIR, TEMP_DIR
import webapp
from webapp.server import start_web_server

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# temp/ ichida qoladigan yagona fayl — u ish vaqtidagi holat, axlat emas.
_TEMP_KEEP = {"doc_tokens.json"}
# Bir soat: eng uzun generatsiya ham bundan qisqa, shuning uchun faol ishni
# buzmaydi, lekin tashlandiq fayl uzoq yotib qolmaydi.
_TEMP_MAX_AGE = 3600
# Bo'yalgan ikonka keshi foydali (qayta bo'yash shart bo'lmaydi), lekin
# cheksiz emas: mavzu ranglari har taqdimotda boshqacha bo'lgani uchun
# kombinatsiyalar soni chegaralanmasa fayl soni o'sib ketadi.
_ICON_CACHE_MAX = 400


def _remove(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def _prune_temp(now: float) -> int:
    """temp/ dagi eskirgan fayllarni va bo'shab qolgan kataloglarni o'chiradi.

    Eski versiya faqat `temp/*.png` kabi yuza shablonlarni ko'rardi, shuning
    uchun kichik kataloglar (qa_*, code_run_*) va .pptx/.docx fayllari
    umuman tozalanmasdan yig'ilib borardi.
    """
    temp_dir = TEMP_DIR
    icon_dir = os.path.join(temp_dir, "icons")
    removed = 0
    # To'lovni kutayotgan buyurtmaning fayli (kitob, PDF) o'chirilmaydi.
    try:
        from bot import checkout
        protected = checkout.protected_paths()
    except Exception:
        protected = set()

    for root, dirs, files in os.walk(temp_dir, topdown=False):
        if os.path.abspath(root) == os.path.abspath(icon_dir):
            continue  # kesh alohida qoidalar bilan boshqariladi
        if os.path.abspath(root).startswith(os.path.abspath(os.path.join(temp_dir, "book_jobs"))):
            continue  # kitob tarjimasi soatlab davom etishi mumkin — o'zi tozalaydi
        if os.path.abspath(root).startswith(os.path.abspath(os.path.join(temp_dir, "web_jobs"))):
            continue  # saytdagi tayyor fayllar (eski joy) — bir soatda o'chib ketmasin; ular o'z muddati bilan tozalanadi
        for name in files:
            if name in _TEMP_KEEP:
                continue
            path = os.path.join(root, name)
            if os.path.abspath(path) in protected:
                continue
            try:
                if now - os.path.getmtime(path) < _TEMP_MAX_AGE:
                    continue
            except OSError:
                continue
            removed += _remove(path)

        if os.path.abspath(root) == os.path.abspath(temp_dir):
            continue
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError:
            pass

    return removed


def _prune_icon_cache() -> int:
    """Ikonka keshini eng yaqinda ishlatilgan fayllar bilan cheklaydi."""
    icon_dir = os.path.join(TEMP_DIR, "icons")
    try:
        entries = [os.path.join(icon_dir, n) for n in os.listdir(icon_dir)]
    except OSError:
        return 0
    if len(entries) <= _ICON_CACHE_MAX:
        return 0

    try:
        entries.sort(key=os.path.getmtime, reverse=True)
    except OSError:
        return 0
    return sum(_remove(path) for path in entries[_ICON_CACHE_MAX:])


def cleanup_temp_files() -> int:
    """Eskirgan vaqtinchalik fayllar va tashlandiq hujjatlarni o'chiradi.

    - temp/ : bir soatdan eski hamma narsa, kataloglar ichi bilan birga
    - temp/icons/ : kesh, eng yangi _ICON_CACHE_MAX tasi qoladi
    - hujjatlar : 25 soatdan eski yetimlar (token 24 soatda tugaydi)
    """
    removed = 0
    now = time.time()

    removed += _prune_temp(now)
    removed += _prune_icon_cache()

    # Katalog nomi konfigdan olinadi. Ilgari bu yerda "documents/" yozilgan
    # edi, holbuki fayllar "generated_documents/" ga yoziladi — shu sababli
    # yetim hujjatlar hech qachon o'chirilmagan.
    doc_cutoff = now - 90000  # 25 soat
    for extension in ("docx", "pptx", "pdf", "xlsx"):
        for path in glob.glob(os.path.join(DOCUMENTS_DIR, f"*.{extension}")):
            try:
                if os.path.getmtime(path) < doc_cutoff:
                    removed += _remove(path)
            except OSError:
                pass

    if removed:
        logger.info(f"Temp cleanup: removed {removed} old file(s)")
    return removed


async def generate_daily_excel(date_str: str) -> bytes:
    """Kunlik hisobot Excel (date_str — YYYY-MM-DD, O'zbekiston vaqti bilan).

    1-varaq: shu kuni ro'yxatdan o'tganlar — balansi va alohida ustunlarda qancha to'lov qilgani.
    2-varaq: shu kungi barcha tasdiqlangan to'lovlar — mijoz yangi (shu kuni /start bosgan) yoki eski.
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from services import daily_stats

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="2E86C1")
    even_fill = PatternFill("solid", fgColor="EBF5FB")
    paid_fill = PatternFill("solid", fgColor="D5F5E3")
    bold = Font(bold=True)

    def table(ws, headers, widths, rows, highlight=None):
        for col_idx, (header, width) in enumerate(zip(headers, widths), 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[cell.column_letter].width = width
        ws.row_dimensions[1].height = 30
        ws.freeze_panes = "A2"
        for row_idx, values in enumerate(rows, 2):
            for col_idx, val in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=val)
                cell.alignment = Alignment(horizontal="left", vertical="center")
                if highlight and highlight(values):
                    cell.fill = paid_fill
                elif row_idx % 2 == 0:
                    cell.fill = even_fill
        return len(rows) + 3          # jamlanma qatori shu yerdan boshlanadi

    def total(ws, row, label, value):
        ws.cell(row=row, column=1, value=label).font = bold
        ws.cell(row=row, column=3, value=value).font = bold

    wb = openpyxl.Workbook()

    # 1) Yangi foydalanuvchilar va ularning to'lovlari
    ws = wb.active
    ws.title = "Yangi foydalanuvchilar"
    users = await daily_stats.new_users(date_str)
    rows = [[i, u["telegram_id"], u["first_name"] or "—", f"@{u['username']}" if u["username"] else "—",
             (u["language"] or "uz").upper(), u["balance"] or 0, u["paid_count"], u["paid_sum"],
             (u["joined"] or "")[:19]] for i, u in enumerate(users, 1)]
    at = table(ws, ["№", "Telegram ID", "Ism", "Username", "Til", "Balans (so'm)", "To'lovlar soni",
                    "To'lagan (so'm)", "Ro'yxatdan o'tgan vaqt"],
               [5, 15, 20, 20, 6, 14, 12, 15, 22], rows, highlight=lambda v: v[7] > 0)
    paid = [u for u in users if u["paid_count"]]
    total(ws, at, "Jami ro'yxatdan o'tganlar:", len(users))
    total(ws, at + 1, "Shulardan to'lov qilganlar:", len(paid))
    total(ws, at + 2, "Ular to'lagan summa (so'm):", sum(u["paid_sum"] for u in paid))

    # 2) Kunning barcha to'lovlari: yangi va eski mijozlar
    ws = wb.create_sheet("Bugungi to'lovlar")
    payments = await daily_stats.payments_of_day(date_str)
    rows = [[i, p["telegram_id"], p["first_name"] or "—", f"@{p['username']}" if p["username"] else "—",
             p["amount"], "Yangi" if p["is_new"] else "Eski", "Sayt" if p["source"] == "web" else "Bot",
             (p["paid_at"] or "")[:19]] for i, p in enumerate(payments, 1)]
    at = table(ws, ["№", "Telegram ID", "Ism", "Username", "Summa (so'm)", "Mijoz", "Qayerdan", "To'lov vaqti"],
               [5, 15, 20, 20, 14, 10, 10, 22], rows, highlight=lambda v: v[5] == "Yangi")
    stats = await daily_stats.payment_breakdown(date_str)
    total(ws, at, "Jami to'lovlar:", f"{stats['payments']} ta — {stats['revenue']:,} so'm")
    total(ws, at + 1, "Yangi mijozlardan:", f"{stats['new_payments']} ta — {stats['new_sum']:,} so'm")
    total(ws, at + 2, "Eski mijozlardan:", f"{stats['old_payments']} ta — {stats['old_sum']:,} so'm")

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


async def daily_user_report(bot: Bot):
    """Every day at 23:55 Uzbekistan time (18:55 UTC) send new-user Excel to admins."""
    UZT_OFFSET = timedelta(hours=5)
    REPORT_HOUR = 23
    REPORT_MINUTE = 55

    while True:
        # Current time in Uzbekistan (UTC+5)
        now_uzt = datetime.now(timezone.utc).replace(tzinfo=None) + UZT_OFFSET
        target = now_uzt.replace(hour=REPORT_HOUR, minute=REPORT_MINUTE, second=0, microsecond=0)
        if now_uzt >= target:
            # Already past today's target — schedule for tomorrow
            target += timedelta(days=1)
        wait_seconds = (target - now_uzt).total_seconds()
        logger.info(f"Daily report scheduled in {wait_seconds/3600:.1f}h (at {target.strftime('%H:%M')} UZT)")
        await asyncio.sleep(wait_seconds)

        # Generate report for today
        now_uzt = datetime.now(timezone.utc).replace(tzinfo=None) + UZT_OFFSET
        report_date = now_uzt.strftime("%Y-%m-%d")
        display_date = now_uzt.strftime("%d.%m.%Y")
        try:
            excel_bytes = await generate_daily_excel(report_date)
        except Exception as exc:
            logger.error(f"Daily Excel generation failed: {exc}", exc_info=True)
            await asyncio.sleep(60)
            continue

        filename = f"yangi_foydalanuvchilar_{report_date}.xlsx"
        try:
            from services import daily_stats
            summary = daily_stats.summary_text(await daily_stats.payment_breakdown(report_date))
            summary += "\n" + daily_stats.methods_text(await daily_stats.by_method(report_date))
        except Exception as exc:
            logger.warning(f"Kunlik to'lov statistikasi olinmadi: {exc}")
            summary = ""
        caption = (
            f"📊 <b>Kunlik hisobot — {display_date}</b>\n\n"
            f"{summary}\n"
            f"Faylda: yangi foydalanuvchilar (har birining to'lovi alohida ustunda) va bugungi to'lovlar."
        )
        from config import ADMIN_IDS
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_document(
                    chat_id=admin_id,
                    document=BufferedInputFile(excel_bytes, filename=filename),
                    caption=caption,
                    parse_mode="HTML",
                )
            except Exception as send_exc:
                logger.warning(f"Could not send daily report to admin {admin_id}: {send_exc}")

        # Wait a bit to avoid double-send if sleep wakes slightly early
        await asyncio.sleep(120)


async def periodic_cleanup(interval_seconds: int = 1800, storage=None):
    """Run cleanup every interval_seconds (default 30 min).

    Note: The FSM storage is NOT periodically wiped anymore. The previous
    behaviour cleared every active user's state every 4 hours, which abruptly
    interrupted users mid-conversation. /start already calls state.clear(),
    which is enough to recover any stuck user.
    """
    _ = storage  # kept for signature compatibility
    while True:
        await asyncio.sleep(interval_seconds)
        cleanup_temp_files()
        # Bir soatdan oshgan to'lanmagan buyurtmalar bot xotirasida qolmasin.
        try:
            from bot import checkout
            dropped = checkout.purge_expired()
            if dropped:
                logger.info("Eskirgan %s ta to'lanmagan buyurtma o'chirildi", dropped)
        except Exception:
            pass
        # Release matplotlib global figure registry
        try:
            import matplotlib.pyplot as plt
            plt.close("all")
        except Exception:
            pass
        # Force Python GC
        try:
            import gc
            gc.collect()
        except Exception:
            pass
        # Return freed memory pages back to OS (Linux glibc only)
        try:
            import ctypes
            ctypes.cdll.LoadLibrary("libc.so.6").malloc_trim(0)
        except Exception:
            pass
        logger.info("Periodic memory cleanup done (plt.close('all') + gc.collect())")


# Pullik oqimlar og'ir modullarni faqat buyurtma kelganda import qiladi —
# bu botni tez ishga tushirish uchun qilingan. Salbiy tomoni: kutubxona
# yetishmasa, buni birinchi bo'lib TO'LOV QILGAN mijoz biladi. Premium
# taqdimot aynan shu sababdan "No module named 'requests'" bilan to'xtadi.
# Shuning uchun import zanjiri ishga tushishda bir marta tekshiriladi.
_LAZY_MODULES = (
    "services.premium_presentation.html_slides",
    "services.premium_presentation.html_render",
    "services.project_work.builder",
    "services.document_service",
    "services.together_service",
)


def check_lazy_imports() -> list[str]:
    """Buyurtma paytida kerak bo'ladigan modullarni oldindan tekshiradi."""
    import importlib

    broken = []
    for name in _LAZY_MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:
            broken.append(f"{name}: {type(exc).__name__}: {exc}")
    return broken


async def _load_premium_ai_model() -> None:
    """Admin tanlagan premium modelni ishga tushishda o'rnatadi.

    Ilgari u faqat taqdimot buyurtmasi boshlanganda o'rnatilardi: undan oldin ishlagan xizmatlar
    (3D anatomiya, slayd tahriri) zaxira zanjirining birinchi modelidan boshlardi.
    """
    from config import AI_MODELS
    from database.database import Database
    from services.premium_presentation import llm_client

    try:
        key = await Database.get_premium_ai_model()
        if key in AI_MODELS:
            llm_client.set_text_model(AI_MODELS[key]["id"])
        llm_client.set_reasoning(await Database().get_feature_status("ai_reasoning"))
    except Exception as e:
        logger.error("Premium AI modelni o'qib bo'lmadi: %s", e)


def _prepare_browser() -> None:
    """Premium taqdimot uchun brauzerni oldindan tayyorlaydi.

    Brauzer slaydning joylashuvini hisoblaydi (CSS ni hisoblaydigan
    boshqa vosita yo'q). U yo'q bo'lsa, kod uni o'zi yuklab oladi —
    lekin buni buyurtma paytida qilish mijozni kuttiradi, shuning uchun
    ish botning ishga tushishi bilan alohida oqimda boshlanadi.
    """
    import threading

    def run():
        try:
            from services.premium_presentation import html_render

            failure = html_render.prepare()
            if failure:
                logger.error(
                    "Premium taqdimot uchun brauzer tayyor emas: %s", failure)
            else:
                logger.info("Premium taqdimot uchun brauzer tayyor")
        except Exception as exc:
            logger.error("Brauzerni tayyorlashda xato: %s", exc)

    threading.Thread(target=run, name="browser-prepare", daemon=True).start()


def _prepare_katalog3d() -> None:
    """3D taqdimot: katalog modellari serverga o'zi yuklanadi (3D Anatomiya atlasi kabi). Bu yerda faqat
    konvertor paketlari tayyorlanadi (birinchi ishga tushishda `npm install`), alohida oqimda."""
    try:
        from services.kat3d import yukla

        yukla.start_background()
    except Exception as exc:
        logger.error("3D katalog yuklashini tayyorlab bo'lmadi: %s", exc)


def _bot_session_kwargs() -> dict:
    """Mahalliy Bot API server sozlangan bo'lsa — unga ulanadi.

    Oddiy Bot API 20 MB dan katta faylni yuklab bermaydi; mahalliy server
    2000 MB gacha beradi. Sozlanmagan bo'lsa bot avvalgidek ishlaydi.
    """
    from config import (TELEGRAM_API_FILES_LOCAL_DIR, TELEGRAM_API_FILES_SERVER_DIR,
                        TELEGRAM_API_SERVER)

    if not TELEGRAM_API_SERVER:
        return {}
    from pathlib import Path

    from aiogram.client.session.aiohttp import AiohttpSession
    from aiogram.client.telegram import SimpleFilesPathWrapper, TelegramAPIServer

    extra = {}
    if TELEGRAM_API_FILES_SERVER_DIR and TELEGRAM_API_FILES_LOCAL_DIR:
        extra["wrap_local_file"] = SimpleFilesPathWrapper(
            Path(TELEGRAM_API_FILES_SERVER_DIR), Path(TELEGRAM_API_FILES_LOCAL_DIR))
    api = TelegramAPIServer.from_base(TELEGRAM_API_SERVER, is_local=True, **extra)
    logger.info("Mahalliy Telegram Bot API server: %s", TELEGRAM_API_SERVER)
    # Katta fayl yuborish sekin — standart 60 soniya yetmaydi.
    return {"session": AiohttpSession(api=api, timeout=600)}


async def main():
    """Main function to start the bot"""
    # Og'ir ishlar (brauzer, LibreOffice, 3D) endi xotira bo'shashini oqimlarda kutadi (services/heavy_gate.py).
    # Standart pul 1 yadroli serverda atigi 5 oqim — kutayotganlar uni egallab, chek o'qish kabi yengil ishlarni
    # to'sib qo'ymasin. Kutayotgan oqim xotira va CPU yemaydi.
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_running_loop().set_default_executor(
        ThreadPoolExecutor(max_workers=int(os.getenv("BOT_THREADS") or 32), thread_name_prefix="bot"))
    broken = check_lazy_imports()
    if broken:
        logger.error(
            "DIQQAT: quyidagi modullar yuklanmadi — ularga bog'liq xizmatlar "
            "buyurtma paytida xato beradi. Kutubxonalarni o'rnating: "
            "venv/bin/pip install -r requirements.txt"
        )
        for line in broken:
            logger.error("   %s", line)

    _prepare_browser()
    _prepare_katalog3d()

    # Initialize database
    await init_db()
    from database.database import Database as _SiteModeDb
    from services import site_mode as _site_mode
    if await _site_mode.load(_SiteModeDb()):
        logger.info("Sayt rejimi yoqilgan: xizmat tugmalari saytda ochiladi")

    await _load_premium_ai_model()

    # Saytda ishning faqat boshlanishi ko'rsatiladi, shuning uchun eski
    # nashrlarning ortiqcha ko'rgazma rasmlari hostda qolib ketmasin.
    try:
        from services.store_publisher import trim_stored_previews

        await trim_stored_previews()
    except Exception as exc:
        logger.warning("Ko'rgazma rasmlarini qisqartirib bo'lmadi: %s", exc)

    # Set Mini App domain from environment
    # Domen Mini App havolasiga ham, do'kondagi ish manziliga ham kerak.
    # `REPLIT_DEV_DOMAIN` faqat Replit'da to'ldiriladi — o'z serverida
    # `WEBAPP_DOMAIN` qo'yiladi, aks holda havolalar "localhost" ga ketardi.
    webapp.WEBAPP_DOMAIN = (
        os.environ.get("WEBAPP_DOMAIN")
        or os.environ.get("REPLIT_DEV_DOMAIN")
        or "localhost:5000"
    )
    if webapp.WEBAPP_DOMAIN.startswith("localhost"):
        logger.warning(
            "WEBAPP_DOMAIN sozlanmagan — Mini App va do'kon havolalari "
            "localhost'ga ishora qiladi va tashqaridan ochilmaydi."
        )

    # Restore tokens saved before last restart
    webapp.load_tokens_from_disk()

    # Initialize bot and dispatcher
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        **_bot_session_kwargs(),
    )

    dp = Dispatcher(storage=MemoryStorage())
    webapp.DISPATCHER = dp
    # Bot liniyasi (admin «🤖 Botlar»): qo'shimcha botdan kelgan yangilanish o'sha bot kontekstida ishlaydi —
    # o'z bazasi, adminlari, imkoniyatlari va kalitlari bilan (services/sub_bots.py).
    from services import sub_bots as _sub_bots
    dp.update.outer_middleware(_sub_bots.context_middleware)
    # Alohida admin-bot (ixtiyoriy, ADMIN_BOT_TOKEN): sayt rejimida to'lov/chek xabarlari adminlarga shu bot orqali.
    from services import admin_bot as _admin_bot
    admin_bot = _admin_bot.make(**_bot_session_kwargs())
    if admin_bot is not None:
        dp.update.outer_middleware(_admin_bot.gate)

    # ── Global error handler ───────────────────────────────────────────────────
    # Catches TelegramBadRequest (expired/invalid callback query IDs) and other
    # Telegram API errors BEFORE they bubble up through the dispatcher and create
    # a tight CPU-burning retry loop.  Without this, every stale inline-button
    # click causes an unhandled exception that aiogram keeps re-propagating,
    # pegging the CPU at ~100%.
    @dp.errors()
    async def global_error_handler(event: ErrorEvent) -> bool:
        exception = event.exception
        exc_name = type(exception).__name__
        exc_msg = str(exception)

        # Silently drop expired / invalid callback query errors.
        # These happen when a user clicks an inline button that is older than
        # Telegram's 48-hour callback-query lifetime.
        stale_callback_phrases = (
            "query is too old",
            "query ID is invalid",
            "MESSAGE_ID_INVALID",
            "message to edit not found",
            "message is not modified",
            "message can't be edited",
        )
        if any(phrase in exc_msg for phrase in stale_callback_phrases):
            logger.debug(f"Ignored stale callback error [{exc_name}]: {exc_msg[:120]}")
            # Try to silently answer the callback so Telegram stops showing
            # the loading spinner on the user's device.
            update = event.update
            if update and update.callback_query:
                try:
                    await update.callback_query.answer()
                except Exception:
                    pass
            return True  # mark as handled — do NOT re-raise

        # Drop "bot was blocked / kicked" errors silently (common with broadcasts)
        blocked_phrases = (
            "bot was blocked by the user",
            "user is deactivated",
            "chat not found",
            "bot was kicked",
            "Forbidden",
        )
        if any(phrase in exc_msg for phrase in blocked_phrases):
            logger.debug(f"Ignored blocked-user error [{exc_name}]: {exc_msg[:120]}")
            return True

        # Drop network / flood-control errors that resolve on their own
        transient_phrases = (
            "Too Many Requests",
            "retry_after",
            "FLOOD_WAIT",
            "Connection",
            "TimeoutError",
            "ServerDisconnectedError",
        )
        if any(phrase in exc_msg for phrase in transient_phrases):
            logger.warning(f"Transient Telegram error [{exc_name}]: {exc_msg[:120]}")
            return True

        # All other errors: log them with full traceback but do NOT crash the bot
        logger.error(
            f"Unhandled error in update handler [{exc_name}]: {exc_msg[:300]}",
            exc_info=exception,
        )
        return True  # returning True prevents aiogram from re-raising

    # Register middlewares
    dp.message.middleware(DatabaseMiddleware())
    dp.callback_query.middleware(DatabaseMiddleware())
    dp.pre_checkout_query.middleware(DatabaseMiddleware())
    dp.message.middleware(LanguageMiddleware())
    dp.callback_query.middleware(LanguageMiddleware())
    dp.pre_checkout_query.middleware(LanguageMiddleware())
    
    # Buyruq tugallanmagan suhbat holatini bekor qiladi (/admin, /start, /book...).
    from bot.middlewares import CommandResetMiddleware
    dp.message.outer_middleware(CommandResetMiddleware())

    # Block check middleware - must be last to check after database is injected
    from bot.middlewares import BlockedUserMiddleware
    dp.message.middleware(BlockedUserMiddleware())
    dp.callback_query.middleware(BlockedUserMiddleware())

    # Yangi o'zbek lotin alifbosi tanlangan hujjatlar (uz_script.py).
    from bot.middlewares import UzScriptMiddleware
    dp.message.middleware(UzScriptMiddleware())
    dp.callback_query.middleware(UzScriptMiddleware())
    # Qo'shimcha botda tanlanmagan imkoniyatlar va markaziy admin bo'limlari yopiq.
    from bot.handlers import sub_bots as sub_bots_handler
    dp.message.outer_middleware(sub_bots_handler.SubBotGate())
    dp.callback_query.outer_middleware(sub_bots_handler.SubBotGate())
    
    # Register handlers - important order: specific handlers first, catch-all last!
    dp.include_router(sub_bots_handler.router)  # «🤖 Botlar» — faqat markaziy botda
    from bot.handlers import global3d_admin
    dp.include_router(global3d_admin.router)  # /admin2 — «3D Slides» (chet elliklar oynasi) paneli
    dp.include_router(admin.router)  # Admin commands first
    # «Sayt rejimi» (admin tugmasi): yoqilsa xizmat tugmalari saytda ochiladi; o'chiq bo'lsa hech narsani ushlamaydi.
    from bot.handlers import site_mode as site_mode_handler
    dp.include_router(site_mode_handler.router)
    dp.include_router(reengage_handler.router)  # Qayta jalb xabarlari tugmalari va sovg'a (bepul taqdimot)
    dp.include_router(settings.router)  # Handle settings buttons
    dp.include_router(converter.router)  # Handle PDF → DOCX conversion (before payments to keep state-specific callbacks)
    dp.include_router(pptx_converter.router)  # Handle PPTX → PDF conversion
    from bot.handlers import thanks_service
    dp.include_router(thanks_service.router)  # «🎬 Personaj qo'shish» (bepul): /start thxadd_… va .pptx fayl
    dp.include_router(abs_converter.router)  # Yashirin /abs — PPTX lotin ↔ kirill
    # Premium presentation must precede the generic successful_payment handler,
    # otherwise Stars payments are credited as balance instead of starting the deck.
    dp.include_router(premium_presentation_handler.router)  # Premium taqdimot — Ustalar tizimi
    # Xizmat uchun qilingan Stars to'lovi payments.py dagi umumiy handlerga
    # tushib, balansga yozilib ketmasligi uchun bu undan oldin turadi.
    dp.include_router(project_work.router)  # Loyiha ishi — client picks field and source
    # Do'kon ham Stars bilan to'lanadi, shuning uchun u payments.router dagi
    # umumiy successful_payment handleridan oldin turadi; /start buy_... ni
    # ushlash uchun esa start.router dan oldin.
    dp.include_router(store.router)  # Saytdagi tayyor ishni sotib olish
    # Jarayondan tashqari tashlangan rasm/fayl: «to'lov cheki bo'lsa — sayt orqali yuboring» (eski stiker xizmati o'rnida)
    dp.include_router(stray_files_handler.router)
    dp.include_router(payments.router)  # Handle payment buttons
    dp.include_router(samples.router)  # Handle samples view and admin management
    dp.include_router(prices_handler.router)  # «💵 Narxlar»: hamma xizmatlar narxi va dizayn uslublari
    dp.include_router(media.router)   # Legacy media router (empty)
    dp.include_router(book_translate.router)  # Handle book translation service
    dp.include_router(test_handler.router)  # Handle test generation service
    dp.include_router(documents.router)  # Handles document creation and topic input - MUST BE BEFORE start.router
    dp.include_router(start.router)  # LAST - has catch-all handler for unknown messages
    
    # Share bot instance with web server for sending files
    webapp.BOT = bot

    # Saytdagi tayyor fayllar endi doimiy papkada (data/web_jobs): eski joydagilar temp tozalanishidan OLDIN ko'chiriladi.
    try:
        from services import web_jobs as _web_jobs
        _web_jobs.migrate_legacy()
        await _web_jobs.fix_legacy_paths()
    except Exception as exc:
        logger.warning("Sayt fayllari ko'chirilmadi: %s", exc)

    # Clean up old temp files left from previous runs
    cleanup_temp_files()

    # Delete any existing webhook before starting polling
    # drop_pending_updates=True ensures stale callback queries accumulated
    # while the bot was offline do NOT flood the handler on startup.
    await bot.delete_webhook(drop_pending_updates=True)

    # Start the heavy-document generation queue (single worker).
    # Heavy docs (kurs ishi, diplom ishi, dissertatsiya, bitiruv ishi) are
    # serialised here so only ONE big generation runs at a time, preventing
    # OOM spikes on the production server.
    from bot.queue_service import get_doc_queue
    get_doc_queue().start()

    # Start both bot and web server concurrently
    logger.info("Bot started")
    logger.info(f"Mini App domain: {webapp.WEBAPP_DOMAIN}")

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _signal_handler():
        logger.info("Shutdown signal received, stopping bot...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            pass

    from services import admin_alerts
    admin_alerts.set_bot(bot)
    bot_info = await bot.get_me()
    webapp.BOT_USERNAME = bot_info.username or ""
    # Bot qayta ishga tushganda to'xtab qolgan kitob tarjimalari davom etadi.
    from services import book_jobs
    asyncio.create_task(book_jobs.resume_all(bot))
    # Do'kondagi eski ishlarning rejasi (sahifa matni) fonda to'ldiriladi, keyin Yandex/Bing'ga e'lon qilinadi.
    from services import store_seo
    asyncio.create_task(store_seo.startup(bot))

    # Bot yangilanganda tayyorlanayotgan sovg'a taqdimotlari uzilgan bo'ladi — mijozlarga sovg'a qaytariladi.
    try:
        from database import free_trial
        restored = await free_trial.release_unfinished_bot()
        from database import gift_links
        restored += await gift_links.release_unfinished_bot()
        if restored:
            logger.info("Uzilib qolgan %d ta sovg'a taqdimoti mijozlarga qaytarildi", restored)
    except Exception as exc:
        logger.warning("Uzilgan sovg'alar qaytarilmadi: %s", exc)
    # Bot o'chib qolganda tayyorlanayotgan buyurtmalar: pul qaytariladi, mijozga uzr aytiladi.
    try:
        from database import bot_orders
        await bot_orders.recover(bot)
    except Exception as exc:
        logger.error("Uzilgan buyurtmalarni tiklab bo'lmadi: %s", exc)
    polling_task = asyncio.create_task(dp.start_polling(bot, *([admin_bot] if admin_bot is not None else [])))
    web_task     = asyncio.create_task(start_web_server(port=5000))
    from services import web_jobs
    web_jobs_task = asyncio.create_task(web_jobs.housekeeping())
    cleanup_task = asyncio.create_task(periodic_cleanup(storage=dp.storage))
    report_task  = asyncio.create_task(daily_user_report(bot))
    # Faol bo'lmagan mijozlarga qayta jalb xabarlari (har 10 daqiqada; admin «Funksiyalar boshqaruvi»da o'chiradi).
    from services import reengage
    reengage_task = asyncio.create_task(reengage.run(bot))
    # Xotira/disk tugashidan OLDIN adminga xabar; brauzer va node jarayonlari Linux uchun "birinchi qurbon".
    from services import memory_watch
    memory_task = asyncio.create_task(memory_watch.run())
    # Markaziy botga ulangan botlar (admin «🤖 Botlar»): har biri o'z kaliti bilan shu dispatcher'da.
    try:
        started = await _sub_bots.start_all(dp, _bot_session_kwargs)
        if started:
            logger.info("Qo'shimcha botlar ishga tushdi: %d ta", started)
    except Exception as exc:
        logger.error("Qo'shimcha botlar ishga tushmadi: %s", exc)

    try:
        await stop_event.wait()
    finally:
        logger.info("Cancelling tasks...")
        await _sub_bots.stop_all()
        for task in (polling_task, web_task, cleanup_task, report_task, web_jobs_task, reengage_task, memory_task):
            task.cancel()
        await asyncio.gather(polling_task, web_task, cleanup_task, report_task, web_jobs_task, reengage_task,
                             memory_task, return_exceptions=True)

        await bot.session.close()
        from services.ai_service import close_ai_service
        from services.together_service import close_together_service
        await close_ai_service()
        await close_together_service()
        logger.info("Bot stopped cleanly")

if __name__ == "__main__":
    asyncio.run(main())
