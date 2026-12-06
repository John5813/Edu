import logging
import json
import asyncio
import os
import html
import uuid as uuid_mod
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter

from bot import checkout as _pay
from bot.states import DocumentStates
import re as _re_plan
from bot.keyboards import get_slide_count_keyboard, get_page_count_keyboard, get_main_keyboard, get_template_keyboard, get_manual_input_keyboard, get_outline_review_keyboard, get_references_choice_keyboard, get_doc_language_keyboard, get_plan_slide_keyboard, get_icon_choice_keyboard, get_course_work_page_keyboard, get_diploma_work_page_keyboard, get_graduation_work_page_keyboard, get_dissertation_page_keyboard, get_payment_choice_keyboard, get_insufficient_balance_keyboard, get_back_inline_keyboard, get_article_page_keyboard, get_source_selection_keyboard, get_other_services_keyboard, get_extras_keyboard, get_gw_outline_choice_keyboard, get_plan_confirm_keyboard, get_plan_style_keyboard, get_iw_plan_prompt_keyboard, get_iw_plan_confirm_keyboard
from database.database import Database
from utils.security import sanitize_user_input, validate_topic_length
from services import course_work, document_source, uz_script
from services.ai_service import AIService, get_ai_service
from services.document_service import DocumentService, get_document_service
from services.template_service import TemplateService
from services.channel_service import ChannelService
from translations import get_text, label_variants
from config import PRESENTATION_PRICES, DOCUMENT_PRICES, COURSE_WORK_PRICES, DIPLOMA_WORK_PRICES, GRADUATION_WORK_PRICES, DISSERTATION_PRICES, ARTICLE_PRICES, EXTRAS_PRICES, som_to_stars, TEMP_DIR

def _friendly_error(e: Exception) -> str:
    msg = str(e)
    if any(k in msg for k in ("JSON", "json", "parse", "char 0", "Expecting value", "empty response", "no JSON")):
        return "AI javob bermadi yoki noto'g'ri javob qaytardi. Qayta urinib ko'ring."
    if any(k in msg for k in ("timeout", "Timeout", "Connection", "connection")):
        return "Server bilan bog'lanishda muammo. Qayta urinib ko'ring."
    if any(k in msg for k in ("429", "rate limit", "quota")):
        return "AI cheklov tufayli to'xtatildi. Bir daqiqadan so'ng urinib ko'ring."
    return msg[:120]
import webapp
import time as _rl_time

router = Router()
logger = logging.getLogger(__name__)

# ── Per-user generation rate limit ────────────────────────────────────
# Document generation is expensive (AI tokens + Together image credits).
# Block a user from kicking off a second generation while their first one
# is still running, and throttle back-to-back successful generations.
_GEN_INFLIGHT: set[int] = set()
# Oxirgi generatsiya vaqti — faqat sovish oralig'ini hisoblash uchun. Ilgari
# bu lug'atdan hech narsa o'chirilmasdi, ya'ni u har yangi foydalanuvchi
# bilan o'sib borardi. Endi eskirgan yozuvlar tashlab yuboriladi.
_GEN_LAST_AT: dict[int, float] = {}
_GEN_LAST_AT_MAX = 2000
_GEN_COOLDOWN_SEC = 8  # minimum gap between two finished generations


def _rl_messages(lang: str, kind: str) -> str:
    if kind == "inflight":
        return {
            "uz": "⏳ Avvalgi hujjat hali tayyorlanmoqda. Iltimos, kuting.",
            "ru": "⏳ Предыдущий документ ещё готовится. Пожалуйста, подождите.",
            "en": "⏳ Your previous document is still being generated. Please wait.",
        }.get(lang, "⏳ Avvalgi hujjat hali tayyorlanmoqda. Iltimos, kuting.")
    return {
        "uz": "🚦 Juda tez. Bir necha soniyadan so'ng qayta urinib ko'ring.",
        "ru": "🚦 Слишком часто. Попробуйте через несколько секунд.",
        "en": "🚦 Too fast. Try again in a few seconds.",
    }.get(lang, "🚦 Juda tez. Bir necha soniyadan so'ng qayta urinib ko'ring.")


def _rate_limit_check(user_id: int, lang: str = "uz") -> str | None:
    """Return None if the user may start a generation, or a localized error string."""
    if not user_id:
        return None
    if user_id in _GEN_INFLIGHT:
        return _rl_messages(lang, "inflight")
    last = _GEN_LAST_AT.get(user_id, 0.0)
    gap = _rl_time.time() - last
    if gap < _GEN_COOLDOWN_SEC:
        return _rl_messages(lang, "cooldown")
    return None


def _prune_rate_limit() -> None:
    """Sovish oralig'i o'tgan yozuvlarni tashlaydi — lug'at cheksiz o'smasin."""
    if len(_GEN_LAST_AT) <= _GEN_LAST_AT_MAX:
        return
    cutoff = _rl_time.time() - _GEN_COOLDOWN_SEC
    for user_id in [uid for uid, at in _GEN_LAST_AT.items() if at < cutoff]:
        _GEN_LAST_AT.pop(user_id, None)
    # Hammasi hali "yangi" bo'lsa ham chegara ushlab turilsin.
    if len(_GEN_LAST_AT) > _GEN_LAST_AT_MAX:
        for user_id in sorted(_GEN_LAST_AT, key=_GEN_LAST_AT.get)[:len(_GEN_LAST_AT) - _GEN_LAST_AT_MAX]:
            _GEN_LAST_AT.pop(user_id, None)


class _RateLimitSlot:
    """Async context manager that holds a generation slot for one user."""
    def __init__(self, user_id: int):
        self.user_id = user_id
    def __enter__(self):
        if self.user_id:
            _GEN_INFLIGHT.add(self.user_id)
        return self
    def __exit__(self, exc_type, exc, tb):
        if self.user_id:
            _GEN_INFLIGHT.discard(self.user_id)
            _GEN_LAST_AT[self.user_id] = _rl_time.time()
            _prune_rate_limit()
        return False

_BOOK_MODE_INSTRUCTIONS = {
    "uz": (
        "[KITOB ASOSIDA] Quyidagi kitob mazmuni ASOSIY MANBA hisoblanadi. "
        "MUHIM: Mavzu bir nechta tomonni qamrashi mumkin (masalan: 'O'zbekiston va Germaniya qonunchiligi taqqoslamasi'). "
        "Kitob faqat bir tomonni yoritishi mumkin. Siz BARCHA tomonlarni to'liq yozishingiz SHART:\n"
        "- Kitobda bor bo'lgan mavzular: kitob ma'lumotiga tayaning.\n"
        "- Kitobda YO'Q bo'lgan mavzular (masalan, boshqa davlat, boshqa soha): "
        "o'z bilimingizdan TO'LIQ va BATAFSIL yozing — bu bo'limlarni qoldirib bo'lmaydi.\n"
        "Kitob ma'lumotiga zid keluvchi hech narsa yozmang. "
        "AI detektorlarga ilinmaydigan, talaba o'zi yozgandek tabiiy uslubda bo'lsin. "
        "Barcha matn O'ZBEK TILIDA bo'lishi shart."
    ),
    "ru": (
        "[НА ОСНОВЕ КНИГИ] Содержание книги ниже является ОСНОВНЫМ ИСТОЧНИКОМ. "
        "ВАЖНО: Тема может охватывать несколько сторон (например: 'Сравнение законодательства Узбекистана и Германии'). "
        "Книга может освещать только одну сторону. Вы ОБЯЗАНЫ написать ВСЕ части темы полностью:\n"
        "- Темы, которые ЕСТЬ в книге: опирайтесь на содержание книги.\n"
        "- Темы, которых НЕТ в книге (например, другая страна, другая область): "
        "напишите ПОЛНЫЙ, ПОДРОБНЫЙ раздел из общих знаний — эти разделы нельзя пропускать.\n"
        "Не добавляйте ничего, что противоречит книге. "
        "Текст должен быть естественным, как будто студент сам прочитал книгу и сделал выводы. "
        "Весь текст должен быть на РУССКОМ ЯЗЫКЕ."
    ),
    "en": (
        "[BOOK-BASED] The book content below is the PRIMARY SOURCE. "
        "IMPORTANT: The topic may cover multiple subjects (e.g. 'Comparison of Uzbekistan and Germany law'). "
        "The book may only cover one of them. You MUST write ALL parts of the topic completely:\n"
        "- Subjects FOUND in the book: rely on the book content.\n"
        "- Subjects NOT in the book (e.g. a different country, a different field): "
        "write a COMPLETE, DETAILED section from your general knowledge — do NOT skip these.\n"
        "Never add anything that contradicts the book. "
        "Write in a natural student-like style. "
        "All text MUST be in ENGLISH."
    ),
}

_COMPARISON_MARKERS = (
    " va ", " и ", " vs ", " vs. ", " versus ",
    " taqqos", " solishti", " сравн", " сопостав",
    " comparison", " compare",
)

_COMPARATIVE_EXTRA = {
    "uz": (
        "\n[TAQQOSLAMA MAVZU ANIQLANADI] Ushbu mavzu ikki yoki undan ortiq tomonni taqqoslashni talab qiladi. "
        "Hujjatning HAR BIR bo'limi to'liq yozilishi SHART. "
        "Kitobda ko'rsatilmagan har qanday tomon (davlat, tashkilot, tizim va h.k.) uchun "
        "o'z bilimingizdan to'liq va batafsil yozing. Bo'sh qoldirmang, 'ma'lumot yo'q' demang."
    ),
    "ru": (
        "\n[СРАВНИТЕЛЬНАЯ ТЕМА ОБНАРУЖЕНА] Эта тема требует сравнения двух или более сторон. "
        "КАЖДЫЙ раздел документа должен быть написан полностью. "
        "Для любой стороны, отсутствующей в книге (страна, организация, система и т.д.), "
        "напишите полный подробный раздел из общих знаний. Не оставляйте пустых мест."
    ),
    "en": (
        "\n[COMPARATIVE TOPIC DETECTED] This topic requires comparing two or more sides. "
        "EVERY section of the document MUST be written in full. "
        "For any side not covered in the book (country, system, organization, etc.), "
        "write a complete detailed section from general knowledge. Do NOT leave any part empty."
    ),
}


def _is_comparative_topic(topic: str) -> bool:
    """Return True if the topic appears to compare two or more subjects."""
    lower = topic.lower()
    return any(marker in lower for marker in _COMPARISON_MARKERS)


def _build_book_topic(topic: str, book_content: str, doc_lang: str) -> str:
    instructions = _BOOK_MODE_INSTRUCTIONS.get("ru" if doc_lang == "kk" else doc_lang, _BOOK_MODE_INSTRUCTIONS["uz"])
    extra = ""
    if _is_comparative_topic(topic):
        extra = _COMPARATIVE_EXTRA.get("ru" if doc_lang == "kk" else doc_lang, _COMPARATIVE_EXTRA["uz"])
    return f"{topic}\n\n{instructions}{extra}\n\nBOOK CONTENT:\n{book_content}"

_EDIT_BTN_TEXT = {"uz": "✏️ Faylni tahrirlash", "ru": "✏️ Редактировать файл", "en": "✏️ Edit file"}


# Edit-token TTL — used ONLY by the standalone edit-file menu flow.
# Generated documents no longer carry an edit button (anonymity policy).
_EDIT_TOKEN_TTL = 1800  # 30 minutes


def _make_edit_keyboard(file_path: str, topic: str, doc_lang: str, user_lang: str, user_id: int, chat_id: int):
    """Create inline keyboard with Mini App edit button, register token. Returns (keyboard, token)."""
    import time as _time
    token = str(uuid_mod.uuid4())
    webapp.DOC_TOKENS[token] = {
        "file_path": file_path,
        "topic": topic,
        "doc_lang": doc_lang,
        "user_lang": user_lang,
        "user_id": user_id,
        "chat_id": chat_id,
        "_expires": _time.time() + _EDIT_TOKEN_TTL,
    }
    webapp.save_tokens_to_disk()
    domain = webapp.WEBAPP_DOMAIN
    url = f"https://{domain}/edit?token={token}"
    btn_text = _EDIT_BTN_TEXT.get(user_lang, _EDIT_BTN_TEXT["uz"])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=btn_text, web_app=WebAppInfo(url=url))]
    ])
    return kb, token


def _attach_and_schedule(token: str, message_id: int, delay: int = _EDIT_TOKEN_TTL):
    """Store message_id in token and schedule auto-removal of button after delay."""
    if token in webapp.DOC_TOKENS:
        webapp.DOC_TOKENS[token]["message_id"] = message_id
        webapp.save_tokens_to_disk()
    asyncio.create_task(_expire_token(token, delay=delay))


def _to_store(bot, file_path: str, topic: str, work_type: str,
              customer_name: str = "") -> None:
    """Yetkazilgan ishni do'kon katalogiga yo'naltiradi.

    `customer_name` — ishga yozilgan ism. Uni uzatish majburiy: yorliqsiz
    yoki jumla o'rtasida turgan ismni tozalagich o'zi topa olmaydi, va
    o'shanda ism ombordagi faylda qolib ketardi.

    Yetkazishdan keyin chaqiriladi va hech qachon xato ko'tarmaydi: mijoz
    faylini olib bo'ldi, do'kon esa ikkinchi darajali.
    """
    try:
        from services.store_publisher import schedule_publish

        schedule_publish(bot, file_path, topic, work_type,
                         customer_name=customer_name or "")
    except Exception as exc:
        logger.warning(f"Katalogga yo'naltirilmadi ({work_type}): {exc}")


def _safe_remove_file(file_path: str) -> None:
    """Best-effort delete of a generated file after delivery. Never raises."""
    if not file_path:
        return
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Deleted delivered file: {file_path}")
    except Exception as e:
        logger.warning(f"Failed to delete {file_path}: {e}")


async def _expire_token(token: str, delay: int = _EDIT_TOKEN_TTL):
    """Remove token after delay seconds, delete the edit button and the generated file."""
    await asyncio.sleep(delay)
    data = webapp.DOC_TOKENS.pop(token, None)
    webapp.save_tokens_to_disk()
    if data and webapp.BOT:
        try:
            chat_id = data.get("chat_id")
            message_id = data.get("message_id")
            if chat_id and message_id:
                await webapp.BOT.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=None
                )
        except Exception:
            pass
    # Delete the generated file to free disk space
    if data:
        file_path = data.get("file_path", "")
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Expired token cleanup: removed {file_path}")
            except Exception:
                pass


def _create_edited_docx(content: str, topic: str) -> str:
    """Create a new DOCX from edited plain text, return file path"""
    from docx import Document
    from docx.shared import Pt
    doc = Document()
    lines = content.split("\n")
    first_non_empty = True
    for line in lines:
        if first_non_empty and line.strip():
            p = doc.add_heading(line.strip(), level=1)
            first_non_empty = False
        else:
            para = doc.add_paragraph(line)
            para.style = doc.styles["Normal"]
    fname = f"edited_{uuid_mod.uuid4().hex[:8]}.docx"
    out_path = os.path.join(TEMP_DIR, fname)
    os.makedirs(TEMP_DIR, exist_ok=True)
    doc.save(out_path)
    return out_path


_NS_RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _create_edited_pptx(content: str, original_path: str) -> str:
    """Replace text in original PPTX template with edited content, return new file path"""
    from pptx import Presentation
    prs = Presentation(original_path)
    sld_ids = list(prs.slides._sldIdLst)

    import re
    sections = re.split(r"=== Slayd \d+ ===\s*\n?", content)
    sections = [s.strip() for s in sections if s.strip()]

    for i, sld_id in enumerate(sld_ids):
        if i >= len(sections):
            break
        rId = sld_id.get(_NS_RID)
        try:
            slide = prs.slides.part.related_slide(rId)
        except Exception:
            continue
        new_text = sections[i]
        for shape in slide.shapes:
            if not hasattr(shape, "text_frame"):
                continue
            tf = shape.text_frame
            if not tf.text.strip():
                continue
            for para in tf.paragraphs:
                for run in para.runs:
                    run.text = ""
            if tf.paragraphs:
                tf.paragraphs[0].runs[0].text = new_text if tf.paragraphs[0].runs else ""
                if not tf.paragraphs[0].runs:
                    from pptx.util import Pt
                    run = tf.paragraphs[0].add_run()
                    run.text = new_text
            break

    fname = f"edited_{uuid_mod.uuid4().hex[:8]}.pptx"
    out_path = os.path.join(TEMP_DIR, fname)
    os.makedirs(TEMP_DIR, exist_ok=True)
    prs.save(out_path)
    return out_path

# Promokod handlers moved to settings

# Document type mapping
# "🌟 Taqdimot" bu yerda yo'q: u bitta katalog bo'lib, `premium_presentation`
# handleridan boshlanadi (uslub tanlanadi). "Chiroyli orqa fonlar" tanlansa,
# oddiy oqim `start_simple_presentation` bilan shu yerdan davom etadi.
DOCUMENT_TYPES = {
    "💥 Mustaqil ish": "independent_work",
    "💥 Самостоятельная работа": "independent_work",
    "💥 Independent Work": "independent_work",
    "⚡ Referat": "referat",
    "⚡ Реферат": "referat",
    "⚡ Research Paper": "referat",
    "✨ Kurs ishi": "course_work",
    "✨ Курсовая работа": "course_work",
    "✨ Course Work": "course_work",
    "🏆 Diplom ishi": "bitiruv_ishi",
    "🏆 Дипломная работа": "bitiruv_ishi",
    "🏆 Diploma Work": "bitiruv_ishi",
    "📝 Tezis": "tezis",
    "📝 Тезис": "tezis",
    "📝 Thesis": "tezis",
    "📰 Maqola": "maqola",
    "📰 Статья": "maqola",
    "📰 Article": "maqola",
    "🔬 Mahsus ishlanma": "mahsus_ishlanma",
    "🔬 Специальная разработка": "mahsus_ishlanma",
    "🔬 Special Project": "mahsus_ishlanma",
}
# Qozoqcha tugma yozuvlari (translations_kk.py dagi bosh menyu).
for _key, _kind in (("independent_work", "independent_work"), ("referat", "referat"),
                    ("course_work", "course_work"), ("diploma_work", "bitiruv_ishi"),
                    ("tezis", "tezis"), ("maqola", "maqola"), ("mahsus_ishlanma", "mahsus_ishlanma")):
    for _label in label_variants("main_menu." + _key):
        DOCUMENT_TYPES.setdefault(_label, _kind)

_COUNT_NOTES = {
    "slides": {
        "uz": "\n\n(Muqova va reja slaydi bu songa kirmaydi; kirish va xulosa kiradi.)",
        "ru": "\n\n(Титульный слайд и план в это число не входят; введение и заключение входят.)",
        "en": "\n\n(The cover and agenda slides are not counted; the introduction and conclusion are.)",
        "kk": "\n\n(Титул және жоспар слайдтары бұл санға кірмейді; кіріспе мен қорытынды кіреді.)",
    },
    "pages": {
        "uz": "\n\n(Titul va reja varag'i bu songa kirmaydi; kirish, xulosa va adabiyotlar ro'yxati kiradi.)",
        "ru": "\n\n(Титульный лист и план в это число не входят; введение, заключение и список литературы входят.)",
        "en": "\n\n(The title and plan pages are not counted; the introduction, conclusion and references are.)",
        "kk": "\n\n(Титул және жоспар беттері бұл санға кірмейді; кіріспе, қорытынды және әдебиеттер тізімі кіреді.)",
    },
}


def _count_prompt(lang: str, kind: str) -> str:
    """Hajm so'rovi: nima hisobga kirishi mijozga aytiladi."""
    key = "select_slide_count" if kind == "slides" else "select_page_count"
    note = _COUNT_NOTES[kind].get(lang) or _COUNT_NOTES[kind]["uz"]
    return get_text(lang, key) + note



async def start_simple_presentation(message: Message, state: FSMContext, user_lang: str) -> None:
    """"Chiroyli orqa fonlar" — oddiy taqdimot oqimini boshidan boshlaydi."""
    await state.clear()
    await state.update_data(document_type="presentation", source_step_visited=True)
    await message.answer(
        get_text(user_lang, "select_source"),
        reply_markup=get_source_selection_keyboard(user_lang)
    )
    await state.set_state(DocumentStates.waiting_for_source_selection)


@router.message(F.text.in_(list(DOCUMENT_TYPES.keys())))
async def handle_document_type_selection(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle document type selection from main menu"""
    import traceback
    try:
        # IMPORTANT: Clear any active state first
        await state.clear()

        # Auto-register user if not in DB yet
        if user is None:
            await db.create_user(
                telegram_id=message.from_user.id,
                username=message.from_user.username,
                first_name=message.from_user.first_name,
                language="uz",
            )
            user = await db.get_user(message.from_user.id)

        # Check channel subscription (use Telegram user id — safe even if user is still None)
        channels = await db.get_active_channels()
        if channels:
            channel_service = ChannelService(message.bot)
            is_subscribed = await channel_service.check_user_subscription(message.from_user.id, channels)

            if not is_subscribed:
                from bot.keyboards import get_subscription_check_keyboard
                await message.answer(
                    get_text(user_lang, "subscription_required"),
                    reply_markup=get_subscription_check_keyboard(user_lang, channels)
                )
                return

        doc_type = DOCUMENT_TYPES[message.text]

        # Feature gate: check if this doc type is currently enabled
        if doc_type == "mahsus_ishlanma":
            enabled = await db.get_feature_status("mahsus_ishlanma")
            if not enabled:
                await message.answer(
                    get_text(user_lang, "media_disabled"),
                    reply_markup=get_main_keyboard(user_lang, mahsus_ishlanma_enabled=False)
                )
                return

        await state.update_data(document_type=doc_type, source_step_visited=True)

        await message.answer(
            get_text(user_lang, "select_source"),
            reply_markup=get_source_selection_keyboard(user_lang)
        )
        await state.set_state(DocumentStates.waiting_for_source_selection)

    except Exception as e:
        logger.error(f"Error in document type selection: {e}\n{traceback.format_exc()}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

@router.callback_query(F.data == "doc_source_topic", DocumentStates.waiting_for_source_selection)
async def handle_source_topic(callback: CallbackQuery, state: FSMContext, user_lang: str):
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    await state.update_data(book_content='', book_context=False, topic='')
    await callback.message.answer(
        get_text(user_lang, "select_doc_language"),
        reply_markup=get_doc_language_keyboard(user_lang, back_callback="back_to_source_selection")
    )
    await state.set_state(DocumentStates.waiting_for_doc_language)

@router.callback_query(F.data == "doc_source_book", DocumentStates.waiting_for_source_selection)
async def handle_source_book(callback: CallbackQuery, state: FSMContext, user_lang: str):
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    from services.url_book_service import INSTRUCTIONS
    instructions = INSTRUCTIONS.get(user_lang, INSTRUCTIONS["uz"])
    await callback.message.answer(
        instructions,
        parse_mode="HTML",
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_source_selection")
    )
    await state.set_state(DocumentStates.waiting_for_book_url)

@router.callback_query(F.data == "doc_source_url", DocumentStates.waiting_for_source_selection)
async def handle_source_url(callback: CallbackQuery, state: FSMContext, user_lang: str):
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    from services.url_book_service import INSTRUCTIONS
    instructions = INSTRUCTIONS.get(user_lang, INSTRUCTIONS["uz"])
    await callback.message.answer(
        instructions,
        parse_mode="HTML",
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_source_selection")
    )
    await state.set_state(DocumentStates.waiting_for_book_url)


@router.message(DocumentStates.waiting_for_book_url)
async def handle_book_url_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """URL(lar)ni tekshiradi va saqlaydi — matn mavzu kiritilgandan keyin AI orqali olinadi"""
    from services.url_book_service import extract_urls_from_text, validate_url, get_error_message

    text = (message.text or "").strip()
    if not text:
        return

    urls = extract_urls_from_text(text)

    if not urls:
        no_url_texts = {
            "uz": "❌ URL topilmadi. Manzil <code>https://</code> bilan boshlanishi kerak.\n\nQayta yuboring 👇",
            "ru": "❌ Ссылка не найдена. Адрес должен начинаться с <code>https://</code>.\n\nОтправьте ещё раз 👇",
            "en": "❌ No URL found. The address must start with <code>https://</code>.\n\nTry again 👇",
        }
        await message.answer(no_url_texts.get(user_lang, no_url_texts["uz"]), parse_mode="HTML")
        return

    invalid = []
    for url in urls:
        ok, reason = validate_url(url)
        if not ok:
            invalid.append((url, reason))

    if invalid and len(invalid) == len(urls):
        err_msg = get_error_message(invalid[0][1], user_lang)
        await message.answer(err_msg, parse_mode="HTML")
        return

    await state.update_data(
        book_urls=urls,
        book_content='',
        book_context=True,
        topic='',
    )

    n = len(urls)
    ask_topic_texts = {
        "uz": (
            f"✅ <b>{n} ta manzil qabul qilindi.</b>\n\n"
            f"Endi mavzuni kiriting — AI shu manzillardan aynan mavzuga oid ma'lumotlarni oladi:"
        ),
        "ru": (
            f"✅ <b>Принято {n} ссылки(-ок).</b>\n\n"
            f"Теперь введите тему — AI извлечёт из этих страниц только нужную информацию:"
        ),
        "en": (
            f"✅ <b>{n} link(s) accepted.</b>\n\n"
            f"Now enter the topic — AI will extract only relevant information from those pages:"
        ),
    }
    await message.answer(ask_topic_texts.get(user_lang, ask_topic_texts["uz"]), parse_mode="HTML")
    await state.set_state(DocumentStates.waiting_for_book_topic)


@router.callback_query(F.data == "back_to_source_selection")
async def back_to_source_selection_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(
        get_text(user_lang, "select_source"),
        reply_markup=get_source_selection_keyboard(user_lang)
    )
    await state.set_state(DocumentStates.waiting_for_source_selection)

@router.message(DocumentStates.waiting_for_book_file)
async def handle_book_file_upload(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    doc = message.document
    if not doc:
        await message.answer(get_text(user_lang, "book_source_not_docx"))
        return

    file_name = doc.file_name or ""
    is_pdf = file_name.lower().endswith(".pdf")
    is_docx = file_name.lower().endswith(".docx")

    if not is_pdf and not is_docx:
        await message.answer(get_text(user_lang, "book_source_not_docx"))
        return

    try:
        document_source.check_size(doc.file_size)
    except document_source.SourceTooLarge as e:
        await message.answer(
            get_text(user_lang, "source_too_large",
                     size=round(e.size_mb, 1),
                     limit=document_source.MAX_UPLOAD_BYTES // (1024 * 1024)),
            parse_mode="HTML",
        )
        return

    wait_msg = await message.answer(get_text(user_lang, "book_source_processing"))
    try:
        os.makedirs(TEMP_DIR, exist_ok=True)
        ext = ".pdf" if is_pdf else ".docx"
        local_path = os.path.join(TEMP_DIR, f"bk_src_{message.from_user.id}_{doc.file_id[-8:]}{ext}")
        tg_file = await message.bot.get_file(doc.file_id)
        await message.bot.download_file(tg_file.file_path, local_path)

        # PDF endi DOCX ga aylantirilmaydi: `pdf2docx` sahifa maketini qayta
        # quradi va katta kitobda botni yiqitardi. Matn betma-bet olinadi.
        try:
            extract = await document_source.read(local_path, file_name)
        except document_source.SourceUnreadable:
            await wait_msg.delete()
            await message.answer(get_text(user_lang, "book_source_error"))
            return
        finally:
            document_source.cleanup(local_path)

        book_content = extract.text
        word_count = extract.words
        topic_candidate = next(
            (line.strip()[:150] for line in book_content.split("\n") if len(line.strip()) > 3),
            "",
        )

        if extract.is_partial:
            await message.answer(
                get_text(user_lang, "source_partial",
                         used=extract.used_units, total=extract.total_units, unit=extract.unit),
                parse_mode="HTML",
            )

        if not topic_candidate:
            topic_candidate = os.path.splitext(file_name)[0][:100]

        await state.update_data(
            book_content=book_content,
            book_context=True,
            topic='',
        )

        await wait_msg.delete()
        await message.answer(
            get_text(user_lang, "book_source_ask_topic", word_count=word_count)
        )
        await state.set_state(DocumentStates.waiting_for_book_topic)

    except Exception as e:
        logger.error(f"Error processing book file for doc: {e}")
        try:
            await wait_msg.delete()
        except Exception:
            pass
        await message.answer(get_text(user_lang, "book_source_error"))

@router.message(DocumentStates.waiting_for_book_topic)
async def handle_book_topic_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Kitob/URL asosida mavzu kiritish — AI faqat mavzuga oid qismlarni oladi"""
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer(get_text(user_lang, "topic_too_short"))
        return

    data = await state.get_data()
    raw_book_content = data.get("book_content", "")
    book_urls = data.get("book_urls", [])

    loading_texts = {
        "uz": "⏳ AI ma'lumotlarni tahlil qilmoqda, iltimos kuting...",
        "ru": "⏳ AI анализирует данные, подождите...",
        "en": "⏳ AI is analysing the data, please wait...",
    }
    wait_msg = await message.answer(loading_texts.get(user_lang, loading_texts["uz"]))

    focused_content = raw_book_content

    # URL manbalari: avval yuklab, keyin AI orqali mavzuga oid qismlarni ajrat
    if book_urls:
        try:
            from services.url_book_service import fetch_multiple_urls, get_error_message
            multi = await fetch_multiple_urls(book_urls)
            combined_raw = multi["combined_content"]
            ok_results = [r for r in multi["results"] if r["ok"]]

            if not ok_results:
                await wait_msg.delete()
                fail_texts = {
                    "uz": "❌ Hech qaysi manzildan matn olib bo'lmadi. Boshqa manzillar bilan qayta urinib ko'ring.",
                    "ru": "❌ Не удалось загрузить ни одну страницу. Попробуйте другие ссылки.",
                    "en": "❌ Could not load any page. Try other links.",
                }
                await message.answer(fail_texts.get(user_lang, fail_texts["uz"]))
                return

            # AI orqali faqat mavzuga oid qismlarni ajrat
            from services.book_translate_service import extract_relevant_content_for_topic
            focused_content = await extract_relevant_content_for_topic(combined_raw, topic, user_lang)

        except Exception as e:
            logger.error(f"URL fetch/extract error in topic handler: {e}")
            await wait_msg.delete()
            error_texts = {
                "uz": "❌ Manzillardan ma'lumot olishda xatolik. Qayta urinib ko'ring.",
                "ru": "❌ Ошибка при получении данных. Попробуйте ещё раз.",
                "en": "❌ Error fetching data from links. Please try again.",
            }
            await message.answer(error_texts.get(user_lang, error_texts["uz"]))
            return

    # Fayl manbasi: avvalgi xatti-harakat
    elif raw_book_content:
        try:
            from services.book_translate_service import extract_relevant_content_for_topic
            focused_content = await extract_relevant_content_for_topic(raw_book_content, topic, user_lang)
        except Exception as e:
            logger.warning(f"Topic extraction failed, using full content: {e}")

    try:
        await wait_msg.delete()
    except Exception:
        pass

    await state.update_data(topic=topic, book_content=focused_content, book_urls=[])
    await message.answer(
        get_text(user_lang, "select_doc_language"),
        reply_markup=get_doc_language_keyboard(user_lang, back_callback="back_to_source_selection")
    )
    await state.set_state(DocumentStates.waiting_for_doc_language)


@router.callback_query(F.data.startswith("doc_lang_"), DocumentStates.waiting_for_doc_language)
async def handle_doc_language_selection(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Handle document language selection"""
    try:
        await callback.answer()
    except Exception:
        pass

    doc_lang, uz_new = uz_script.doc_language_choice(callback.data.split("_")[-1])
    await state.update_data(doc_language=doc_lang, uz_new=uz_new)

    try:
        await callback.message.delete()
    except Exception:
        pass

    data = await state.get_data()
    if data.get("topic") and data.get("book_context"):
        name_prompts = {
            "uz": "👤 Ism va Familiyangizni to'liq kiriting:\n\n(Masalan: Aliyev Jasur)",
            "ru": "👤 Введите ваше полное имя и фамилию:\n\n(Например: Иванов Иван)",
            "en": "👤 Enter your full name:\n\n(Example: John Smith)",
            "kk": "👤 Аты-жөніңізді толық енгізіңіз:\n\n(Мысалы: Серіков Алмас)",
        }
        await callback.message.answer(
            name_prompts.get(doc_lang, name_prompts["uz"]),
            reply_markup=get_back_inline_keyboard(user_lang, "back_to_doc_lang")
        )
        await state.set_state(DocumentStates.waiting_for_author_name)
        return

    topic_prompts = {
        "uz": "📝 Mavzuni kiriting:",
        "ru": "📝 Введите тему:",
        "en": "📝 Enter the topic:",
        "kk": "📝 Тақырыпты енгізіңіз:",
    }
    await callback.message.answer(
        topic_prompts.get(doc_lang, topic_prompts["uz"]),
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_doc_lang")
    )
    await state.set_state(DocumentStates.waiting_for_topic)

# Mavzu qaysi tilda yozilgani. Mijoz "O'zbek" ni tanlab, mavzuni ruscha
# yozsa, ish o'zbekcha yozilar, muqovada esa ruscha mavzu qolardi — mijoz
# "taqdimot rus tilidan o'zbekchaga aylanib ketdi" deb ko'rardi.
_UZ_CYRILLIC = set("ўқғҳЎҚҒҲ")
# Qozoq alifbosiga xos harflar (o'zbek va rus kirillida bunday emas).
_KK_CYRILLIC = set("әіңүұөһӘІҢҮҰӨҺ")
_UZ_LATIN = _re_plan.compile(
    r"[og][ʻ'`’‘]|\b(?:va|uchun|bo'yicha|haqida|hamda|tahlili|ahamiyati|"
    r"asoslari|xususiyatlari|rivojlanishi|tarixi|o'rni)\b", _re_plan.IGNORECASE)


def _topic_language(text: str):
    """"ru", "uz" yoki None (aniq bo'lmasa — masalan inglizcha yoki aralash)."""
    letters = [char for char in str(text or "") if char.isalpha()]
    if len(letters) < 6:
        return None
    cyrillic = sum(1 for char in letters if "\u0400" <= char <= "\u04ff")
    latin = sum(1 for char in letters if char.isascii())
    if cyrillic / len(letters) > 0.6:
        if any(char in _KK_CYRILLIC for char in text):
            return "kk"
        return "uz" if any(char in _UZ_CYRILLIC for char in text) else "ru"
    if latin / len(letters) > 0.6 and _UZ_LATIN.search(text):
        return "uz"
    return None


_LANG_NAMES = {
    "uz": {"uz": "o'zbek", "ru": "rus", "en": "ingliz", "kk": "qozoq"},
    "ru": {"uz": "узбекском", "ru": "русском", "en": "английском", "kk": "казахском"},
    "en": {"uz": "Uzbek", "ru": "Russian", "en": "English", "kk": "Kazakh"},
}
_LANG_FLAGS = {"uz": "🇺🇿", "ru": "🇷🇺", "en": "🇬🇧", "kk": "🇰🇿"}


@router.message(DocumentStates.waiting_for_topic)
async def handle_topic_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle topic input from user"""
    try:
        # Sanitize user input to prevent injection attacks
        topic = sanitize_user_input(message.text, max_length=200)

        if not validate_topic_length(topic, min_length=3, max_length=200):
            await message.answer(get_text(user_lang, "topic_too_short"))
            return

        data = await state.get_data()
        doc_lang = data.get('doc_language', user_lang)
        written = _topic_language(topic)

        if written and written != doc_lang:
            names = _LANG_NAMES.get(user_lang, _LANG_NAMES["uz"])
            question = {
                "uz": (f"❓ Mavzu {names[written]} tilida yozilgan, ish tili esa "
                       f"{names[doc_lang]} tanlangan. Ish qaysi tilda yozilsin?"),
                "ru": (f"❓ Тема написана на {names[written]} языке, а выбран "
                       f"{names[doc_lang]}. На каком языке писать работу?"),
                "en": (f"❓ The topic is written in {names[written]}, but "
                       f"{names[doc_lang]} was chosen. Which language should the work be in?"),
            }
            label = {"uz": "tilida", "ru": "", "en": ""}.get(user_lang, "tilida")
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text=f"{_LANG_FLAGS.get(code, '')} {names[code].capitalize()} {label}".strip(),
                    callback_data=f"topic_lang:{code}")]
                for code in (written, doc_lang)
            ])
            await state.update_data(pending_topic=topic)
            await state.set_state(DocumentStates.waiting_for_topic_language)
            await message.answer(question.get(user_lang, question["uz"]),
                                 reply_markup=keyboard)
            return

        await _accept_topic(message, state, user_lang, topic, doc_lang, written)

    except Exception as e:
        logger.error(f"Error handling topic input: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")


@router.callback_query(F.data.startswith("topic_lang:"), DocumentStates.waiting_for_topic_language)
async def handle_topic_language(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Mijoz mavzu tili bilan ish tili mos kelmaganda tilni tanladi."""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    doc_lang = callback.data.split(":", 1)[1]
    if doc_lang not in ("uz", "ru", "en", "kk"):
        doc_lang = "uz"
    data = await state.get_data()
    topic = data.get("pending_topic", "")
    await state.update_data(doc_language=doc_lang, pending_topic=None)
    await _accept_topic(callback.message, state, user_lang, topic, doc_lang,
                        _topic_language(topic))


async def _accept_topic(message: Message, state: FSMContext, user_lang: str,
                        topic: str, doc_lang: str, written) -> None:
    """Mavzuni ish tiliga moslab saqlaydi va ism-familiyani so'raydi."""
    # Mavzu ish tilida yozilmagan bo'lsa tarjima qilinadi. Tili aniq
    # bo'lmasa — eski qoida: ish tili bot tilidan farq qilsa.
    translate = (written != doc_lang) if written else (doc_lang != user_lang)
    if translate:
        translating_msgs = {
            "uz": "🔄 Mavzu tarjima qilinmoqda...",
            "ru": "🔄 Тема переводится...",
            "en": "🔄 Translating topic..."
        }
        wait_msg = await message.answer(translating_msgs.get(user_lang, translating_msgs["uz"]))
        try:
            topic = await get_ai_service().translate_topic(topic, doc_lang)
        except Exception:
            pass
        finally:
            try:
                await wait_msg.delete()
            except Exception:
                pass

    await state.update_data(topic=topic)

    # Ask for author name in document language
    name_prompts = {
        "uz": "👤 Ism va Familiyangizni to'liq kiriting:\n\n(Masalan: Aliyev Jasur)",
        "ru": "👤 Введите ваше полное имя и фамилию:\n\n(Например: Иванов Иван)",
        "en": "👤 Enter your full name:\n\n(Example: John Smith)",
            "kk": "👤 Аты-жөніңізді толық енгізіңіз:\n\n(Мысалы: Серіков Алмас)",
    }
    await message.answer(
        name_prompts.get(doc_lang, name_prompts["uz"]),
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_topic")
    )
    await state.set_state(DocumentStates.waiting_for_author_name)

@router.message(DocumentStates.waiting_for_author_name)
async def handle_author_name_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle author name input from user"""
    try:
        # Sanitize author name
        author_name = sanitize_user_input(message.text, max_length=100)

        if len(author_name.strip()) < 3:
            # ... (existing error logic)
            return

        await state.update_data(author_name=author_name.strip())

        # Get document type from state
        data = await state.get_data()
        doc_type = data.get('document_type')
        doc_lang = data.get('doc_language', user_lang)

        # If thesis, ask for university
        if doc_type == "tezis":
            await message.answer(
                get_text(doc_lang, "enter_university"),
                reply_markup=get_back_inline_keyboard(user_lang, "back_to_author_name")
            )
            await state.set_state(DocumentStates.waiting_for_university)
            return

        # Ask for slide/page count based on document type
        if doc_type == "presentation":
            await message.answer(
                _count_prompt(doc_lang, "slides"),
                reply_markup=get_slide_count_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_slide_count)
        elif doc_type == "course_work":
            await message.answer(
                get_text(doc_lang, "select_page_count"),
                reply_markup=get_course_work_page_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_course_work_pages)
        elif doc_type == "diploma_work":
            await message.answer(
                get_text(doc_lang, "select_page_count"),
                reply_markup=get_diploma_work_page_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_diploma_work_pages)
        elif doc_type == "bitiruv_ishi":
            await message.answer(
                get_text(doc_lang, "select_page_count"),
                reply_markup=get_graduation_work_page_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_graduation_work_pages)
        elif doc_type == "dissertatsiya":
            await message.answer(
                get_text(doc_lang, "select_page_count"),
                reply_markup=get_dissertation_page_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_dissertation_pages)
        elif doc_type == "maqola":
            maqola_page_prompts = {
                "uz": "📄 Maqola hajmini tanlang:",
                "ru": "📄 Выберите объём статьи:",
                "en": "📄 Select article size:",
                "kk": "📄 Мақала көлемін таңдаңыз:",
            }
            await message.answer(
                maqola_page_prompts.get(doc_lang, maqola_page_prompts["uz"]),
                reply_markup=get_article_page_keyboard(doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_page_count)
        else:  # referat or independent_work
            await message.answer(
                _count_prompt(doc_lang, "pages"),
                reply_markup=get_page_count_keyboard(doc_type, doc_lang)
            )
            await state.set_state(DocumentStates.waiting_for_page_count)

    except Exception as e:
        logger.error(f"Error handling author name input: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

@router.message(DocumentStates.waiting_for_university)
async def handle_university_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle university name input for thesis"""
    try:
        university = sanitize_user_input(message.text, max_length=200)
        if len(university.strip()) < 5:
            await message.answer("❌ Universitet nomi juda qisqa.")
            return

        await state.update_data(university=university.strip())
        data = await state.get_data()
        doc_lang = data.get('doc_language', user_lang)
        await message.answer(
            get_text(doc_lang, "enter_faculty"),
            reply_markup=get_back_inline_keyboard(user_lang, "back_to_university")
        )
        await state.set_state(DocumentStates.waiting_for_faculty)

    except Exception as e:
        logger.error(f"Error in university input: {e}")
        await message.answer("❌ Xatolik yuz berdi.")

@router.message(DocumentStates.waiting_for_faculty)
async def handle_faculty_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle faculty name input for thesis"""
    try:
        faculty = sanitize_user_input(message.text, max_length=200)
        if len(faculty.strip()) < 3:
            await message.answer("❌ Fakultet nomi juda qisqa.")
            return

        await state.update_data(faculty=faculty.strip())
        data = await state.get_data()
        doc_lang = data.get('doc_language', user_lang)
        await message.answer(
            get_text(doc_lang, "enter_group"),
            reply_markup=get_back_inline_keyboard(user_lang, "back_to_faculty")
        )
        await state.set_state(DocumentStates.waiting_for_group)

    except Exception as e:
        logger.error(f"Error in faculty input: {e}")
        await message.answer("❌ Xatolik yuz berdi.")

@router.message(DocumentStates.waiting_for_group)
async def handle_group_input(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Handle group name input for thesis"""
    try:
        group = sanitize_user_input(message.text, max_length=100)
        if len(group.strip()) < 2:
            await message.answer("❌ Guruh raqami juda qisqa.")
            return

        await state.update_data(group=group.strip())

        from config import DOCUMENT_PRICES
        price = DOCUMENT_PRICES.get("tezis", 3000)
        stars = som_to_stars(price)
        balance = user.balance if user else 0
        await state.update_data(price=price, doc_next_step="tezis_gen")
        await state.set_state(DocumentStates.waiting_for_payment)
        await message.answer(
            get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
            reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
        )

    except Exception as e:
        logger.error(f"Error in group input: {e}")
        await message.answer("❌ Xatolik yuz berdi.")

async def generate_thesis(message: Message, state: FSMContext, db: Database, user_lang: str, user):
    """Generate thesis document"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        author_name = data['author_name']
        university = data['university']
        faculty = data.get('faculty', '')
        group = data.get('group', '')
        doc_lang = data.get('doc_language', user_lang)
        price = data['price']

        order_id = await db.create_document_order(user_id=user.id, document_type="tezis", topic=topic, specifications=json.dumps({"university": university, "faculty": faculty, "group": group}))

        ai_service = get_ai_service()
        content = await ai_service.generate_thesis_content(ai_topic, doc_lang)

        doc_service = get_document_service()
        file_path = await doc_service.create_thesis(topic, content, author_name, university, doc_lang, faculty=faculty, group=group)

        document = FSInputFile(file_path)
        await message.answer_document(document=document, caption=f"📝 {topic}")
        _to_store(message.bot, file_path, topic, "tezis", author_name)

        await db.update_document_order(order_id, "completed", file_path)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)
        await message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))
        await message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error generating thesis: {e}")
        await message.answer("❌ Xatolik yuz berdi.")
        if 'order_id' in locals(): await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))
    finally:
        await state.clear()

# Dynamic pricing helper function
def get_document_price(document_type: str, count_data: dict) -> int:
    """Get price based on document type and count"""
    if document_type == "presentation":
        slide_count = count_data.get('slide_count', 10)
        return PRESENTATION_PRICES.get(slide_count, 5000)
    elif document_type == "course_work":
        min_pages = count_data.get('min_pages', 15)
        max_pages = count_data.get('max_pages', 20)
        chapters = count_data.get('chapters', 3)
        page_key = f"{min_pages}_{max_pages}_{chapters}"
        return COURSE_WORK_PRICES.get(page_key, 15000)
    elif document_type == "diploma_work":
        min_pages = count_data.get('min_pages', 15)
        max_pages = count_data.get('max_pages', 20)
        chapters = count_data.get('chapters', 2)
        page_key = f"{min_pages}_{max_pages}_{chapters}"
        return DIPLOMA_WORK_PRICES.get(page_key, 15000)
    elif document_type == "bitiruv_ishi":
        min_pages = count_data.get('min_pages', 40)
        max_pages = count_data.get('max_pages', 50)
        chapters = count_data.get('chapters', 3)
        page_key = f"{min_pages}_{max_pages}_{chapters}"
        return GRADUATION_WORK_PRICES.get(page_key, 50000)
    elif document_type == "dissertatsiya":
        min_pages = count_data.get('min_pages', 70)
        max_pages = count_data.get('max_pages', 80)
        chapters = count_data.get('chapters', 3)
        page_key = f"{min_pages}_{max_pages}_{chapters}"
        return DISSERTATION_PRICES.get(page_key, 110000)
    elif document_type == "maqola":
        min_pages = count_data.get('min_pages', 4)
        max_pages = count_data.get('max_pages', 5)
        page_key = f"{min_pages}_{max_pages}"
        return ARTICLE_PRICES.get(page_key, 1500)
    else:  # independent_work or referat
        min_pages = count_data.get('min_pages', 10)
        max_pages = count_data.get('max_pages', 15)
        page_key = f"{min_pages}_{max_pages}"
        return DOCUMENT_PRICES.get(page_key, 5000)

# Subscription check helper function
async def check_user_subscription_required(message: Message, user, db: Database, user_lang: str) -> bool:
    """Check if user is subscribed to required channels"""
    channels = await db.get_active_channels()

    if not channels:
        return True  # No channels required

    channel_service = ChannelService(message.bot)
    is_subscribed = await channel_service.check_user_subscription(user.telegram_id, channels)

    if not is_subscribed:
        # Show subscription requirement
        from bot.keyboards import get_subscription_check_keyboard

        if user_lang == "uz":
            text = "❌ Hujjat yaratish uchun avval kanallarga a'zo bo'lishingiz shart!\n\n👇 Kanalga o'tish uchun tugmani bosing:"
        elif user_lang == "ru":
            text = "❌ Для создания документа сначала подпишитесь на каналы!\n\n👇 Нажмите кнопку для перехода в канал:"
        else:  # en
            text = "❌ To create document, you must subscribe to channels first!\n\n👇 Click the button to go to the channel:"

        await message.answer(
            text,
            reply_markup=get_subscription_check_keyboard(user_lang, channels)
        )
        return False

    return True

async def show_template_selection(message: Message, state: FSMContext, user_lang: str, group: int = 1, edit_message: bool = False):
    """Show all 20 templates in one overview image with numbered buttons"""
    try:
        from aiogram.types import FSInputFile

        # Send the overview image showing all 20 templates
        overview_image_path = "attached_assets/shablonlar_raqamli.png"

        photo_msg = None
        if os.path.exists(overview_image_path):
            # Use translated text - only title, no description
            title_text = get_text(user_lang, "template_selection_title")

            photo_msg = await message.answer_photo(
                photo=FSInputFile(overview_image_path),
                caption=title_text,
                parse_mode="Markdown"
            )
        else:
            # Fallback if overview image not found - use translated fallback text
            text = get_text(user_lang, "template_selection_fallback")
            photo_msg = await message.answer(text, parse_mode="Markdown")

        # Send compact numbered keyboard with all 20 options
        from bot.keyboards import get_all_templates_keyboard
        keyboard = get_all_templates_keyboard(user_lang)
        keyboard_msg = await message.answer(
            get_text(user_lang, "template_select_number"), 
            reply_markup=keyboard,
            parse_mode="Markdown"
        )

        # Save message IDs to state for later deletion
        await state.update_data(
            template_photo_msg_id=photo_msg.message_id if photo_msg else None,
            template_keyboard_msg_id=keyboard_msg.message_id
        )

    except Exception as e:
        logger.error(f"Error in show_template_selection: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

@router.callback_query(F.data.startswith("template_group_"))
async def handle_template_group_navigation(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Handle template group navigation"""
    try:
        group = int(callback.data.split('_')[-1])
        await callback.answer()
        # Send new template selection as fresh message instead of editing
        await show_template_selection(callback.message, state, user_lang, group, edit_message=False)
    except Exception as e:
        logger.error(f"Error in template group navigation: {e}")
        await callback.answer("❌ Xatolik yuz berdi")

@router.callback_query(F.data.regexp(r"^template_\d+$"))
async def handle_template_selection(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle template selection and ask about plan slide"""
    try:
        # Extract template number from callback data (template_X)
        template_num = callback.data.split("_")[-1]
        template_id = f"template_{template_num}"
        await callback.answer()

        # Save selected template
        await state.update_data(selected_template=template_id)

        # Delete template selection messages (photo and keyboard)
        data = await state.get_data()
        photo_msg_id = data.get('template_photo_msg_id')
        keyboard_msg_id = data.get('template_keyboard_msg_id')
        doc_lang = data.get('doc_language', user_lang)

        try:
            if photo_msg_id:
                await callback.message.bot.delete_message(
                    chat_id=callback.message.chat.id,
                    message_id=photo_msg_id
                )
            if keyboard_msg_id:
                await callback.message.bot.delete_message(
                    chat_id=callback.message.chat.id,
                    message_id=keyboard_msg_id
                )
        except Exception as del_err:
            logger.warning(f"Could not delete template messages: {del_err}")

        # Reja slaydi avtomatik qo'yiladi. Adabiyotlar ro'yxati oddiy
        # taqdimotda umuman bo'lmaydi.
        await state.update_data(add_plan_slide=True, add_references=False)

        await callback.message.answer(
            get_text(doc_lang, "add_icons_question"),
            reply_markup=get_icon_choice_keyboard(doc_lang)
        )
        await state.set_state(DocumentStates.waiting_for_icon_choice)

    except Exception as e:
        logger.error(f"Error in template selection: {e}")
        await callback.message.answer("❌ Xatolik yuz berdi")

@router.callback_query(F.data == "icon_yes", DocumentStates.waiting_for_icon_choice)
async def handle_icon_yes(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing to add icons"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    await state.update_data(add_icons=True)
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

@router.callback_query(F.data == "icon_no", DocumentStates.waiting_for_icon_choice)
async def handle_icon_no(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing not to add icons"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass
    await state.update_data(add_icons=False)
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

@router.callback_query(F.data == "plan_slide_yes", DocumentStates.waiting_for_plan_slide_choice)
async def handle_plan_slide_yes(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing to add plan slide"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass

    await state.update_data(add_plan_slide=True)

    # Adabiyotlar ro'yxati so'ralmaydi — oddiy taqdimotda u bo'lmaydi.
    await state.update_data(add_references=False)
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

@router.callback_query(F.data == "plan_slide_no", DocumentStates.waiting_for_plan_slide_choice)
async def handle_plan_slide_no(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing not to add plan slide"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass

    await state.update_data(add_plan_slide=False)

    # Adabiyotlar ro'yxati so'ralmaydi — oddiy taqdimotda u bo'lmaydi.
    await state.update_data(add_references=False)
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

@router.callback_query(F.data == "add_references_yes", DocumentStates.waiting_for_references_choice)
async def handle_add_references_yes(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing to add references"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass

    # Save choice
    await state.update_data(add_references=True)

    # Start generation
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

@router.callback_query(F.data == "add_references_no", DocumentStates.waiting_for_references_choice)
async def handle_add_references_no(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle user choosing not to add references"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        await callback.message.delete()
    except Exception:
        pass

    # Save choice
    await state.update_data(add_references=False)

    # Start generation
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_presentation_with_template(callback, state, db, user_lang, user)

async def generate_presentation_with_template(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate presentation with selected template"""
    # Per-user rate limit guard: prevents one user from spamming concurrent
    # generations (which would burn AI tokens and Together image credits).
    _rl_uid = user.telegram_id if user else 0
    _rl_err = _rate_limit_check(_rl_uid, user_lang)
    if _rl_err:
        try:
            await callback.answer(_rl_err, show_alert=True)
        except Exception:
            await callback.message.answer(_rl_err)
        return
    if _rl_uid:
        _GEN_INFLIGHT.add(_rl_uid)
    _script_token = None
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        slide_count = data['slide_count']
        template_id = data.get('selected_template', 'template_20')
        price = data.get('price', 0)
        manual_outline = data.get('manual_outline', [])
        # Oddiy taqdimotda adabiyotlar ro'yxati bo'lmaydi.
        add_references = False
        add_plan_slide = data.get('add_plan_slide', False)
        add_icons = data.get('add_icons', True)
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        # O'zbekcha taqdimotda yozuv (lotin/kirill): modelga ham, tayyor faylga ham
        # qo'llanadi — ikki yozuv aralashib ketmasin.
        script = None
        if doc_lang == "uz":
            script = data.get("uz_script") or (
                uz_script.LATIN_NEW if data.get("uz_new")
                else uz_script.CYRILLIC if uz_script.has_cyrillic(topic) else uz_script.LATIN)
            _script_token = uz_script.use(script)
            if script == uz_script.LATIN:
                topic = uz_script.to_latin(topic)
                ai_topic = uz_script.to_latin(ai_topic)
            elif script == uz_script.LATIN_NEW:
                # Model eski lotinda yozadi; tayyor fayl yangi alifboga o'giriladi.
                topic = uz_script.to_latin_old(topic)
                ai_topic = uz_script.to_latin_old(ai_topic)

        # Create order record
        specifications = json.dumps({
            "slide_count": slide_count,
            "template": template_id,
            "manual_outline": len(manual_outline) > 0,
            "add_plan_slide": add_plan_slide
        })
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="presentation",
            topic=topic,
            specifications=specifications
        )

        # Generate content with NEW AI BATCH SYSTEM using document language
        ai_service = get_ai_service()

        # If manual outline provided, use it
        if manual_outline:
            content = await ai_service.generate_presentation_with_manual_titles(
                ai_topic, manual_outline, doc_lang
            )
        else:
            content = await ai_service.generate_presentation_in_batches(ai_topic, slide_count, doc_lang)

        # Generate references if requested
        references = []
        if add_references:
            references = await ai_service.generate_references(ai_topic, doc_lang)

        # Generate plan items if requested
        plan_items = []
        if add_plan_slide:
            plan_items = await ai_service.generate_plan_items(ai_topic, doc_lang)

        # Javob yaroqsiz bo'lsa bir marta qayta so'raladi. Ilgari bu yerda
        # ikki slaydlik "zaxira" taqdimot yasalib, mijozga TO'LIQ narxda
        # yuborilardi — o'n slaydga to'lagan odam ikkita bo'sh varaq
        # olardi. Endi ikkinchi urinish ham chiqmasa xato ko'tariladi:
        # fayl ham ketmaydi, pul ham yechilmaydi.
        if not content or 'slides' not in content:
            logger.error(f"Invalid AI response from batch generation: {content}")
            content = await ai_service.generate_presentation_in_batches(
                ai_topic, slide_count, doc_lang)
        if not content or not content.get('slides'):
            raise Exception("AI taqdimot mazmunini qaytarmadi")
        content['slides'] = [slide for slide in content['slides']
                             if slide.get('layout') != 'references']

        # Create presentation with selected template background
        doc_service = get_document_service()
        doc_service.use_icons = add_icons
        template_service = TemplateService()

        # Apply template to presentation with author name and plan slide
        file_path = await doc_service.create_presentation_with_template_background(
            topic, content, author_name, template_id, template_service, doc_lang, references, plan_items
        )

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Presentation file not created or not found: {file_path}")
            raise Exception(f"File not created: {file_path}")

        if script:
            await asyncio.to_thread(uz_script.normalize_pptx, file_path, script)

        # Get template name for caption
        template_name = template_service.get_template_name(template_id, user_lang)

        # Sarlavhada haqiqatda chizilgan varaq soni yoziladi.
        made_count = len(content.get('slides') or []) or slide_count

        # Send file FIRST - only proceed if successful
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=get_text(user_lang, "document_ready_caption", 
                topic=topic,
                slide_count=made_count,
                template=template_name
            ),
        )
        _to_store(callback.bot, file_path, topic, "taqdimot", author_name)

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))

        # Ikonka hisoboti faqat jurnalga yoziladi: u tuzatuvchi uchun
        # kerak, mijozga esa "Icons: idea, chart, growth" degan ichki
        # ro'yxat ko'rinishi kerak emas.
        if add_icons:
            used_icons = getattr(doc_service, '_last_used_icons', set())
            logger.info("[Icon summary] user=%s icons=%s", user.telegram_id,
                        ", ".join(sorted(used_icons)) or "yo'q")

        # Send gentle reminder about content review
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Presentation successfully generated and sent: {file_path} for user {user.telegram_id}")
        await state.clear()

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating presentation with template: {e}\n{error_details}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        try:
            if 'order_id' in locals():
                await db.update_document_order(order_id, "failed")
        except:
            pass
        _safe_remove_file(locals().get("file_path"))
        await state.clear()
    finally:
        if _script_token is not None:
            uz_script.reset(_script_token)
        if _rl_uid:
            _GEN_INFLIGHT.discard(_rl_uid)
            _GEN_LAST_AT[_rl_uid] = _rl_time.time()

async def prompt_simple_payment(message: Message, state: FSMContext, user_lang: str, user,
                                slide_count: int) -> None:
    """Oddiy taqdimot: hajm tanlangach narx va to'lov usuli so'raladi.

    Shu yerdan oddiy oqim o'zgarishsiz davom etadi: to'lovdan keyin 20 ta
    fon shabloni, ikonka tanlovi va yaratish. "Taqdimot" katalogidagi
    "Chiroyli orqa fonlar" uslubi ham shu yerga keladi.
    """
    await state.update_data(slide_count=slide_count)
    price = get_document_price("presentation", {"slide_count": slide_count})

    # Always show payment choice — balance shown inline
    stars = som_to_stars(price)
    balance = user.balance if user else 0
    await state.update_data(price=price, doc_next_step="presentation_template")
    await state.set_state(DocumentStates.waiting_for_payment)
    await message.answer(
        get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
        reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
    )


@router.callback_query(F.data.startswith("slides_"), DocumentStates.waiting_for_slide_count)
async def handle_slide_count(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle slide count selection"""
    try:
        await callback.answer()
    except Exception:
        pass

    try:
        # Check if user exists
        if not user:
            await callback.message.answer(
                "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
                reply_markup=get_main_keyboard(user_lang)
            )
            await state.clear()
            return

        slide_count = int(callback.data.split("_")[1])
        try:
            await callback.message.delete()
        except Exception:
            pass
        await prompt_simple_payment(callback.message, state, user_lang, user, slide_count)
    except Exception as e:
        logger.error(f"handle_slide_count error: {e}", exc_info=True)

async def generate_article(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate an academic article (IMRAD structure) as a DOCX file"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        price = data.get('price', 0)

        specifications = json.dumps({"min_pages": min_pages, "max_pages": max_pages})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="maqola",
            topic=topic,
            specifications=specifications
        )

        ai_service = get_ai_service()
        content = await ai_service.generate_article_content(ai_topic, min_pages, max_pages, doc_lang)

        doc_service = get_document_service()
        file_path = await doc_service.create_article(topic, content, author_name, doc_lang)

        if not file_path or not os.path.exists(file_path):
            raise Exception(f"Article file not created: {file_path}")

        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"📰 {topic}\n📄 {min_pages}-{max_pages} varoq | IMRAD tuzilma",
        )
        _to_store(callback.bot, file_path, topic, "maqola", author_name)

        await db.update_document_order(order_id, "completed", file_path)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Article generated: {file_path} for user {user.telegram_id}")

    except Exception as e:
        import traceback
        logger.error(f"Error generating article: {e}\n{traceback.format_exc()}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))
    finally:
        await state.clear()


_STALE_ORDER = {
    "uz": "⌛ Bu buyurtma ma'lumotlari eskirgan. Iltimos, hujjat turini qaytadan tanlab boshlang.",
    "ru": "⌛ Данные этого заказа устарели. Пожалуйста, выберите тип документа заново.",
    "en": "⌛ This order has expired. Please choose the document type again.",
    "kk": "⌛ Бұл тапсырыс деректері ескірген. Құжат түрін қайта таңдаңыз.",
}


@router.callback_query(F.data.startswith("pages_"), DocumentStates.waiting_for_page_count)
async def handle_page_count(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle page count selection"""
    # Check if user exists
    if not user:
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
            reply_markup=get_main_keyboard(user_lang)
        )
        await state.clear()
        return

    data = await state.get_data()
    document_type = data.get('document_type')
    if not document_type:
        # Jarayon ma'lumoti yo'qolgan (eski xabardagi tugma yoki bot qayta ishga tushgan): boshidan boshlash.
        await callback.answer()
        await state.clear()
        await callback.message.answer(_STALE_ORDER.get(user_lang, _STALE_ORDER["uz"]),
                                      reply_markup=get_main_keyboard(user_lang))
        return

    page_range = callback.data.split("_")[1:]
    min_pages = int(page_range[0])
    max_pages = int(page_range[1])

    await state.update_data(min_pages=min_pages, max_pages=max_pages)

    # Calculate price based on page count
    price = get_document_price(document_type, {"min_pages": min_pages, "max_pages": max_pages})

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    # Show extras panel for supported document types
    if document_type in ("independent_work", "referat", "mahsus_ishlanma"):
        # Mustaqil ishda qo'shimchalarni tanlash BEPUL (referat va mahsus
        # ishlanmada pullik).
        free = _extras_are_free(document_type)
        await state.update_data(base_price=price, doc_next_step="outline_choice",
                                extras_free=free, selected_extras=[])
        await state.set_state(DocumentStates.waiting_for_extras_choice)
        panel_title = get_text(user_lang, "extras_panel_title")
        await callback.message.answer(
            panel_title,
            reply_markup=get_extras_keyboard(user_lang, [], price, free=free)
        )
    else:
        # Non-extras types: go straight to payment
        stars = som_to_stars(price)
        balance = user.balance if user else 0
        await state.update_data(price=price, doc_next_step="outline_choice")
        await state.set_state(DocumentStates.waiting_for_payment)
        await callback.message.answer(
            get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
            reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
        )

@router.callback_query(F.data.startswith("art_pages_"), DocumentStates.waiting_for_page_count)
async def handle_article_pages(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle article page count selection"""
    if not user:
        await callback.message.answer("❌ Xatolik yuz berdi.", reply_markup=get_main_keyboard(user_lang))
        await state.clear()
        return

    parts = callback.data.split("_")[2:]
    min_pages = int(parts[0])
    max_pages = int(parts[1])
    await state.update_data(min_pages=min_pages, max_pages=max_pages)

    price = get_document_price("maqola", {"min_pages": min_pages, "max_pages": max_pages})
    stars = som_to_stars(price)
    balance = user.balance if user else 0
    await state.update_data(price=price, doc_next_step="maqola_gen")
    await state.set_state(DocumentStates.waiting_for_payment)
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
        reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
    )


@router.callback_query(F.data.startswith("cw_pages_"), DocumentStates.waiting_for_course_work_pages)
async def handle_course_work_pages(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle course work page/chapter selection"""
    if not user:
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
            reply_markup=get_main_keyboard(user_lang)
        )
        await state.clear()
        return

    # Parse callback data: cw_pages_15_20_2 -> min=15, max=20, chapters=2
    parts = callback.data.split("_")[2:]  # ['15', '20', '2']
    min_pages = int(parts[0])
    max_pages = int(parts[1])
    chapters = int(parts[2])

    await state.update_data(min_pages=min_pages, max_pages=max_pages, chapters=chapters)

    # Calculate price
    price = get_document_price("course_work", {"min_pages": min_pages, "max_pages": max_pages, "chapters": chapters})

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    await state.update_data(base_price=price, doc_next_step="course_work_gen")

    # Avval usul tanlanadi: oddiy reja savollardan, murakkab reja
    # boblardan iborat bo'ladi.
    await state.set_state(DocumentStates.waiting_for_plan_style)
    style_prompt = {
        "uz": ("📋 Kurs ishi rejasi qanday bo'lsin?\n\n"
               "<b>Oddiy reja</b> — mustaqil ishdagidek: kirish, raqamlangan "
               "savollar, xulosa.\n"
               "<b>Murakkab reja</b> — boblar va ularning ichida mavzular."),
        "ru": ("📋 Каким будет план курсовой работы?\n\n"
               "<b>Простой план</b> — введение, пронумерованные вопросы, "
               "заключение.\n"
               "<b>Сложный план</b> — главы и подразделы внутри них."),
        "en": ("📋 What should the course work plan look like?\n\n"
               "<b>Simple plan</b> — introduction, numbered questions, "
               "conclusion.\n"
               "<b>Detailed plan</b> — chapters with subsections."),
    }
    await callback.message.answer(
        style_prompt.get(user_lang, style_prompt["uz"]), parse_mode="HTML",
        reply_markup=get_plan_style_keyboard(user_lang),
    )


@router.callback_query(F.data.startswith("cw_style:"), DocumentStates.waiting_for_plan_style)
async def handle_course_work_style(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Usul tanlandi — endi reja avtomatik yoki qo'lda tuziladi."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    style = callback.data.split(":", 1)[1]
    await state.update_data(plan_style=style)

    await state.set_state(DocumentStates.waiting_for_gw_outline_choice)
    outline_prompt = {
        "uz": "📋 Rejani kim tuzadi?",
        "ru": "📋 Кто составит план?",
        "en": "📋 Who should create the plan?",
    }
    await callback.message.answer(
        outline_prompt.get(user_lang, outline_prompt["uz"]),
        reply_markup=get_gw_outline_choice_keyboard(user_lang),
    )

@router.callback_query(F.data.startswith("dw_pages_"), DocumentStates.waiting_for_diploma_work_pages)
async def handle_diploma_work_pages(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle diploma work page/chapter selection"""
    if not user:
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
            reply_markup=get_main_keyboard(user_lang)
        )
        await state.clear()
        return

    # Parse callback data: dw_pages_15_20_2 -> min=15, max=20, chapters=2
    parts = callback.data.split("_")[2:]  # ['15', '20', '2']
    min_pages = int(parts[0])
    max_pages = int(parts[1])
    chapters = int(parts[2])

    await state.update_data(min_pages=min_pages, max_pages=max_pages, chapters=chapters)

    # Calculate price
    price = get_document_price("diploma_work", {"min_pages": min_pages, "max_pages": max_pages, "chapters": chapters})

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    await state.update_data(base_price=price, doc_next_step="diploma_work_gen")
    await state.set_state(DocumentStates.waiting_for_extras_choice)
    await callback.message.answer(
        get_text(user_lang, "extras_panel_title"),
        reply_markup=get_extras_keyboard(user_lang, [], price)
    )


@router.callback_query(F.data.startswith("ds_pages_"), DocumentStates.waiting_for_dissertation_pages)
async def handle_dissertation_pages(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle master's dissertation page/chapter selection"""
    if not user:
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
            reply_markup=get_main_keyboard(user_lang)
        )
        await state.clear()
        return

    parts = callback.data.split("_")[2:]
    min_pages = int(parts[0])
    max_pages = int(parts[1])
    chapters = int(parts[2])

    await state.update_data(min_pages=min_pages, max_pages=max_pages, chapters=chapters)

    price = get_document_price("dissertatsiya", {"min_pages": min_pages, "max_pages": max_pages, "chapters": chapters})

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    await state.update_data(base_price=price, doc_next_step="dissertation_gen")
    await state.set_state(DocumentStates.waiting_for_extras_choice)
    await callback.message.answer(
        get_text(user_lang, "extras_panel_title"),
        reply_markup=get_extras_keyboard(user_lang, [], price)
    )


@router.callback_query(F.data.startswith("gw_pages_"), DocumentStates.waiting_for_graduation_work_pages)
async def handle_graduation_work_pages(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle graduation (bitiruv) work page/chapter selection"""
    if not user:
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring.",
            reply_markup=get_main_keyboard(user_lang)
        )
        await state.clear()
        return

    parts = callback.data.split("_")[2:]
    min_pages = int(parts[0])
    max_pages = int(parts[1])
    chapters = int(parts[2])

    await state.update_data(min_pages=min_pages, max_pages=max_pages, chapters=chapters)

    price = get_document_price("bitiruv_ishi", {"min_pages": min_pages, "max_pages": max_pages, "chapters": chapters})

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    await state.update_data(base_price=price, doc_next_step="graduation_work_gen")

    # Show outline choice: Auto (AI) vs Manual (user enters full plan at once)
    await state.set_state(DocumentStates.waiting_for_gw_outline_choice)
    outline_prompt = {
        "uz": "📋 BMI uchun mundarijani qanday tuzamiz?",
        "ru": "📋 Как составим оглавление для ВКР?",
        "en": "📋 How should we create the table of contents for the thesis?",
    }
    await callback.message.answer(
        outline_prompt.get(user_lang, outline_prompt["uz"]),
        reply_markup=get_gw_outline_choice_keyboard(user_lang),
    )


@router.callback_query(F.data == "gw_outline_auto", DocumentStates.waiting_for_gw_outline_choice)
async def handle_gw_outline_auto(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """User chose AI-generated outline — proceed to extras."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    data = await state.get_data()
    price = data.get("base_price", 0)
    await state.update_data(gw_manual_plan=None)
    await state.set_state(DocumentStates.waiting_for_extras_choice)
    await callback.message.answer(
        get_text(user_lang, "extras_panel_title"),
        reply_markup=get_extras_keyboard(user_lang, [], price),
    )


# ─── ODDIY REJA (savollar) ────────────────────────────────────────────────
# Oddiy rejada bob yo'q: mustaqil ishdagidek raqamlangan savollar bo'ladi.
# Savollar soni mijozning ixtiyorida — ikkitadan o'ntagacha. Matn hajmi
# savollar soniga bo'linadi, shuning uchun buyurtma qilingan varaq soni
# har qanday sonda ham chiqadi.

_MIN_MANUAL_QUESTIONS = 2
_MAX_MANUAL_QUESTIONS = 10

# "1. Savol", "1) Savol", "- Savol" — mijoz qanday yozsa ham tushunilsin.
_QUESTION_LINE = _re_plan.compile(r'^\W*(\d{1,2})\s*[.):\-]\s*(.+)$')


def _simple_plan_prompt(language: str) -> str:
    """Oddiy reja uchun namuna — bobsiz, savollar ko'rinishida."""
    if language == "ru":
        note = (
            "✏️ Отправьте <b>весь план</b> одним сообщением в формате ниже.\n"
            "Сколько вопросов написать — два, пять или десять — решаете вы.\n"
            "Объём текста подстроится, заказанное количество страниц будет "
            "выдержано в любом случае.\n\n"
            "📌 <b>Образец:</b>"
        )
        sample = ["[Первый вопрос]", "[Второй вопрос]", "[Третий вопрос]"]
        hint = ("\n\n⚠️ Каждый вопрос с новой строки, с номером. Введение, "
                "заключение и список литературы писать не нужно — они "
                "добавляются сами.")
    elif language == "en":
        note = (
            "✏️ Send the <b>whole plan</b> in one message using the format below.\n"
            "How many questions to write — two, five or ten — is up to you.\n"
            "The text length adapts, so the ordered page count is reached "
            "either way.\n\n"
            "📌 <b>Sample:</b>"
        )
        sample = ["[First question]", "[Second question]", "[Third question]"]
        hint = ("\n\n⚠️ One question per line, numbered. There is no need to "
                "write the introduction, conclusion or references — they are "
                "added automatically.")
    else:
        note = (
            "✏️ Quyidagi formatda <b>butun rejani</b> bitta xabarda yuboring.\n"
            "Nechta savol yozasiz — ikkitami, beshtami, o'ntami — o'zingiz "
            "bilasiz.\n"
            "Matn hajmi shunga qarab moslashadi, buyurtma qilingan varaq soni "
            "baribir chiqadi.\n\n"
            "📌 <b>Namuna:</b>"
        )
        sample = ["[Birinchi savol sarlavhasi]", "[Ikkinchi savol sarlavhasi]",
                  "[Uchinchi savol sarlavhasi]"]
        hint = ("\n\n⚠️ Har bir savolni yangi qatordan, raqami bilan yozing. "
                "Kirish, xulosa va adabiyotlar ro'yxatini yozish shart emas — "
                "ular o'zi qo'shiladi.")

    lines = [note, "<pre>"]
    lines.extend(f"{index}. {text}" for index, text in enumerate(sample, 1))
    lines.append("</pre>")
    lines.append(hint)
    return "\n".join(lines)


def _parse_manual_questions(text: str, limit: int = _MAX_MANUAL_QUESTIONS) -> list:
    """Qo'lda yozilgan oddiy rejani savollar ro'yxatiga aylantiradi.

    Bobli rejadagidek, raqam bilan boshlanmagan qator oldingisining
    davomi hisoblanadi: uzun savol ikki qatorga bo'linib yozilsa,
    ikkita savolga bo'linib ketmasin.
    """
    questions = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue

        match = _QUESTION_LINE.match(line) or _BULLET_LINE.match(line)
        if match:
            item = match.group(match.lastindex).strip(" .:-—–")
            if item:
                questions.append(item)
            continue

        tail = line.strip(" .:-—–")
        if not tail:
            continue
        if questions:
            questions[-1] += " " + tail
        else:
            # Mijoz raqamsiz yozgan bo'lsa — har qator alohida savol.
            questions.append(tail)

    questions = [q for q in questions if q]
    return questions[:limit] if limit else questions


def _format_questions(questions: list, language: str) -> str:
    """Tekshirilgan oddiy rejani mijozga ko'rsatish uchun matn."""
    heading = {
        "uz": "📋 <b>Reja tekshirildi.</b> Quyidagicha bo'ladi:",
        "ru": "📋 <b>План проверен.</b> Получилось так:",
        "en": "📋 <b>The plan has been checked.</b> Here it is:",
    }.get(language, "📋 <b>Reja tekshirildi.</b> Quyidagicha bo'ladi:")
    footer = {
        "uz": "Savollar soni siz yozganicha qoldi — faqat imlo va uslub "
              "tuzatildi. Matn hajmi shu savollarga bo'linadi.",
        "ru": "Количество вопросов осталось вашим — исправлены только "
              "орфография и стиль. Объём текста делится между ними.",
        "en": "The number of questions is yours — only spelling and wording "
              "were corrected. The text length is split between them.",
    }.get(language, "")

    lines = [heading, ""]
    for index, question in enumerate(questions, 1):
        lines.append(f"<b>{index}.</b> {html.escape(str(question), quote=False)}")
    lines.append("")
    lines.append(f"<i>{footer}</i>")
    return "\n".join(lines)


@router.callback_query(F.data == "gw_outline_manual", DocumentStates.waiting_for_gw_outline_choice)
async def handle_gw_outline_manual(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """User chose manual outline entry — show sample format and ask for full plan."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    data = await state.get_data()
    chapters = data.get("chapters", 3)

    # Oddiy rejada bob bo'lmaydi — savollar bo'ladi. Ilgari bu yerda
    # ikkala usulga ham bitta bobli namuna ko'rsatilardi va oddiy reja
    # tanlagan mijoz bobli reja yozib yuborardi.
    if course_work.normalize(data.get("plan_style")) == course_work.SIMPLE:
        await state.set_state(DocumentStates.waiting_for_gw_plan_text)
        await callback.message.answer(_simple_plan_prompt(user_lang),
                                      parse_mode="HTML")
        return

    if user_lang == "ru":
        chap_word = "ГЛАВА"
        sub_example = ["Понятие и классификация", "Методы оценки", "Зарубежный опыт"]
        intro_note = (
            "✏️ Введите <b>полное оглавление</b> одним сообщением в формате ниже.\n"
            "Под каждой главой — сколько подразделов хотите: два, три или больше.\n"
            "Объём текста подстроится, заказанное количество страниц будет "
            "выдержано в любом случае.\n\n"
            "📌 <b>Образец:</b>"
        )
        hint = "\n\n⚠️ Соблюдайте формат. Каждую главу введите с <b>I BOB / II BOB</b> и т.д."
    elif user_lang == "en":
        chap_word = "CHAPTER"
        sub_example = ["Definition and classification", "Assessment methods", "International experience"]
        intro_note = (
            "✏️ Enter the <b>full table of contents</b> in one message using the format below.\n"
            "Put as many subsections under each chapter as you like — two, three or more.\n"
            "The text length adapts, so the ordered page count is reached either way.\n\n"
            "📌 <b>Sample:</b>"
        )
        hint = "\n\n⚠️ Follow the format. Each chapter starts with <b>I BOB / II BOB</b>, etc."
    else:
        chap_word = "BOB"
        sub_example = ["Tushunchasi va tasnifi", "Baholash usullari", "Xorijiy tajriba"]
        intro_note = (
            "✏️ Quyidagi formatda <b>butun rejani</b> bitta xabarda yuboring.\n"
            "Har bir bob ostiga nechta mavzu yozsangiz — ikkita, uchta yoki "
            "ko'proq — o'zingiz bilasiz.\n"
            "Matn hajmi shunga qarab moslashadi, buyurtma qilingan varaq soni "
            "baribir chiqadi.\n\n"
            "📌 <b>Namuna:</b>"
        )
        hint = "\n\n⚠️ Formatga rioya qiling. Har bir bob <b>I BOB / II BOB</b> ko'rinishida boshlansin."

    roman_nums = ["I", "II", "III", "IV", "V"]
    # Odatda har bobda ikkita mavzu bo'ladi; namunada bittasi uchta —
    # mijoz ularni bir xil qilishi shart emasligi shundan ko'rinadi.
    sample_counts = [2, 2, 3, 2, 2]
    lines = [intro_note]
    lines.append("<pre>")
    for i in range(1, chapters + 1):
        lines.append(f"{roman_nums[i-1]} {chap_word}. [Bob {i} sarlavhasi]")
        for j in range(1, sample_counts[(i - 1) % len(sample_counts)] + 1):
            lines.append(f"  {i}.{j}. [{sub_example[(j-1) % len(sub_example)]}]")
        if i < chapters:
            lines.append("")
    lines.append("</pre>")
    lines.append(hint)

    await state.set_state(DocumentStates.waiting_for_gw_plan_text)
    await callback.message.answer("\n".join(lines), parse_mode="HTML")


# Bob qatori: "I BOB. Mustaqillik", "ll bob qadriyat", "BOB 2 — Tahlil",
# "2-bob: Natijalar", "ГЛАВА I. ..." — mijoz qanday yozsa ham tushunilsin.
# Ilgari faqat "RIM_RAQAMI BOB. Sarlavha" ko'rinishi qabul qilinardi va
# ozgina boshqacha yozilgan reja "format xato" bo'lib qaytarilardi.
_CHAPTER_LINE = _re_plan.compile(
    r'^\W*(?:[IVXLCDMivxlcdm\d]{1,6}\s*[-.):]?\s*)?'
    r'(?:bob|глава|chapter|боб)\b[\s.:)—–-]*(.*)$',
    _re_plan.IGNORECASE,
)
# "ГЛАВА I. Nomi" yoki "CHAPTER 2 — Nomi" da raqam so'zdan keyin keladi —
# u sarlavhaga qo'shilib ketmasin.
# Faqat alohida turgan raqam olib tashlanadi: undan keyin ajratuvchi belgi
# yoki qator oxiri bo'lishi shart. Aks holda "MILLIY BOYLIK" sarlavhasining
# boshidagi "MILLI" rim raqami deb o'qilib, "Y BOYLIK" qolib ketardi.
_LEADING_NUMBER = _re_plan.compile(
    r'^(?:[IVXLCDM]{1,5}|\d{1,2})(?=[\s.:)\u2014\u2013-]|$)[\s.:)\u2014\u2013-]*'
)
# Kichik bo'lim: "1.1. Erkinlik", "1.1 Erkinlik", "- Erkinlik" yoki oddiy qator.
_SUB_LINE = _re_plan.compile(r'^\W*(?:\d+[.\-]\d+)[.):]?\s*(.*)$')
_BULLET_LINE = _re_plan.compile(r'^\s*[-•*–—]\s*(.+)$')


# Mijoz rejasi shu chegaralarda qabul qilinadi. Mijoz to'rt bobga
# uchtadan yozsa ham shundayligicha qoladi; chegara faqat tasodifiy
# yoki juda katta kiritishdan himoya qiladi.
_MAX_MANUAL_CHAPTERS = 6
_MAX_MANUAL_SUBSECTIONS = 6

_ROMAN = ("I", "II", "III", "IV", "V", "VI")


def _format_plan(plan: list, language: str) -> str:
    """Tahrirlangan rejani mijozga ko'rsatish uchun matn.

    Mijoz o'zi yozgani bilan solishtira olishi kerak, shuning uchun
    hujjatdagi ko'rinishda — bob raqami rim raqamida, mavzular esa
    "1.1" tartibida yoziladi.
    """
    chapter_word = {"ru": "ГЛАВА", "en": "CHAPTER"}.get(language, "BOB")
    heading = {
        "uz": "📋 <b>Reja tekshirildi.</b> Quyidagicha bo'ladi:",
        "ru": "📋 <b>Оглавление проверено.</b> Получилось так:",
        "en": "📋 <b>The plan has been checked.</b> Here it is:",
    }.get(language, "📋 <b>Reja tekshirildi.</b> Quyidagicha bo'ladi:")
    footer = {
        "uz": "Bob va mavzular soni siz yozganicha qoldi — faqat imlo va "
              "uslub tuzatildi.",
        "ru": "Количество глав и подразделов осталось вашим — исправлены "
              "только орфография и стиль.",
        "en": "The number of chapters and subsections is yours — only "
              "spelling and wording were corrected.",
    }.get(language, "")

    lines = [heading, ""]
    for index, chapter in enumerate(plan, 1):
        roman = _ROMAN[(index - 1) % len(_ROMAN)]
        # Avval katta harfga, keyin ekranlash: teskarisida "&#x27;" ham
        # kattalashib, Telegram uni tanimay qolardi. Qo'shtirnoq
        # ekranlanmaydi — o'zbekcha apostrof matnda ko'p uchraydi.
        title = html.escape(str(chapter.get("title", "")).upper(), quote=False)
        lines.append(f"<b>{roman} {chapter_word}. {title}</b>")
        for number, sub in enumerate(chapter.get("subsections") or [], 1):
            lines.append(f"   {index}.{number}. {html.escape(str(sub), quote=False)}")
        lines.append("")
    lines.append(f"<i>{footer}</i>")
    return "\n".join(lines)


def _parse_manual_plan(text: str) -> list:
    """Mijoz qo'lda yozgan rejani boblar ro'yxatiga aylantiradi.

    Qaysi bobga nechta mavzu yozilgani o'zgartirilmaydi — mijoz biriga
    ikkita, boshqasiga uchta yozishi mumkin.

    Uzun sarlavha ikki qatorga bo'linib yoziladi:

        I BOB. AHOLI BANDLIGINI TA'MINLASH VA IJTIMOIY HIMOYANING
        NAZARIY ASOSLARI
         1.1. Aholi bandligi va ijtimoiy himoya tushunchasi, mazmuni va
              asosiy tamoyillari

    Ilgari har qator alohida mavzu deb olinardi va ikkita mavzu yozgan
    mijozning bobi beshta mavzuga bo'linib ketardi. Endi raqam (1.1) yoki
    tire bilan boshlanmagan qator oldingisining davomi hisoblanadi.
    """
    plan = []
    current = None

    def close():
        # Mavzusiz bob ham saqlanadi: raqamsiz yozilgan rejada mavzular
        # bob nomiga qo'shilib ketgan bo'lishi mumkin, ular `_split_unnumbered`
        # da ajratiladi.
        if current:
            plan.append(current)

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue

        chapter = _CHAPTER_LINE.match(line)
        if chapter:
            close()
            title = chapter.group(1).strip(" .:-—–")
            stripped = _LEADING_NUMBER.sub("", title).strip(" .:-—–")
            # Sarlavha faqat raqamdan iborat bo'lsa (masalan "II"), uni
            # olib tashlab bo'sh qator qolmasin.
            title = stripped or title or line.strip(" .:-—–")
            current = {"title": title, "subsections": [], "wrapped": []}
            continue

        if current is None:
            continue

        sub = _SUB_LINE.match(line) or _BULLET_LINE.match(line)
        if sub:
            name = sub.group(1).strip(" .:-—–")
            if name:
                current["subsections"].append(name)
            continue

        # Davomi: oxirgi mavzuga, mavzu hali yo'q bo'lsa bob nomiga.
        tail = line.strip(" .:-—–")
        if not tail:
            continue
        if current["subsections"]:
            current["subsections"][-1] += " " + tail
        else:
            current["title"] += " " + tail
            current["wrapped"].append(tail)

    close()
    chapters = [_split_unnumbered(chapter) for chapter in plan]
    return [chapter for chapter in chapters if chapter["subsections"]]


def _split_unnumbered(chapter: dict) -> dict:
    """Raqamsiz yozilgan rejani ajratadi.

    Mijoz raqam ham, tire ham qo'ymasdan yozsa:

        bob mustaqillik
        erkinlik
        tinchlik

    qatorlar bob nomiga qo'shilib ketgan bo'ladi. Bobda birorta mavzu
    qolmagani shundan dalolat beradi — o'shanda qo'shilganlari qaytarib
    mavzuga aylantiriladi.
    """
    wrapped = chapter.pop("wrapped", [])
    if chapter["subsections"] or not wrapped:
        return chapter
    for tail in wrapped:
        chapter["title"] = chapter["title"][: -(len(tail) + 1)]
    chapter["subsections"] = wrapped
    return chapter


@router.message(DocumentStates.waiting_for_gw_plan_text)
async def handle_gw_plan_text(message: Message, state: FSMContext, db: Database, user_lang: str, user):
    """Parse the user-submitted full plan and proceed to extras."""
    text = (message.text or "").strip()
    if len(text) < 20:
        err = {
            "uz": "❌ Reja juda qisqa. Iltimos, yuqoridagi namuna formatida butun mundarijani yuboring.",
            "ru": "❌ Оглавление слишком короткое. Пожалуйста, отправьте полное оглавление по образцу.",
            "en": "❌ The plan is too short. Please send the full table of contents following the sample format.",
        }
        await message.answer(err.get(user_lang, err["uz"]))
        return

    data = await state.get_data()
    chapters = data.get("chapters", 3)
    doc_lang = data.get("doc_language", user_lang)

    # Oddiy reja alohida o'qiladi: unda bob yo'q, savollar bor.
    if course_work.normalize(data.get("plan_style")) == course_work.SIMPLE:
        await _handle_simple_plan_text(message, state, text, user_lang, doc_lang)
        return

    plan = _parse_manual_plan(text)

    if len(plan) < 1:
        err = {
            "uz": "❌ Reja to'g'ri formatda kiritilmadi. Har bir bob uchun:\n<b>I BOB. Sarlavha</b>\n  1.1. Kichik bo'lim\n  1.2. ...\n\nQaytadan yuboring.",
            "ru": "❌ Неверный формат. Для каждой главы:\n<b>I ГЛАВА. Название</b>\n  1.1. Подраздел\n  1.2. ...\n\nОтправьте заново.",
            "en": "❌ Incorrect format. For each chapter:\n<b>I CHAPTER. Title</b>\n  1.1. Subsection\n  1.2. ...\n\nPlease try again.",
        }
        await message.answer(err.get(user_lang, err["uz"]), parse_mode="HTML")
        return

    # Reja mijoz yozganicha qoladi: nechta bob, qaysi bobga nechta
    # mavzu yozgan bo'lsa — shundayligicha. Ilgari uchta bobga
    # qisqartirilib, har bobi uchtaga tenglashtirilardi, ya'ni to'rt
    # bobga uchtadan yozgan mijozning rejasi buzilardi. Matn hajmi
    # haqiqiy mavzular soniga qarab hisoblanadi, shuning uchun
    # buyurtma qilingan varaq soni baribir chiqadi.
    plan = plan[:_MAX_MANUAL_CHAPTERS]
    for ch in plan:
        ch["subsections"] = ch["subsections"][:_MAX_MANUAL_SUBSECTIONS]

    thinking = {
        "uz": "🔍 Reja tekshirilmoqda...",
        "ru": "🔍 Проверяем оглавление...",
        "en": "🔍 Checking the plan...",
    }
    notice = await message.answer(thinking.get(user_lang, thinking["uz"]))

    # AI imlo va uslubni tuzatadi, tuzilishga tegmaydi.
    try:
        plan = await get_ai_service().review_manual_plan(
            plan, data.get("topic", ""), doc_lang
        )
    except Exception as exc:
        logger.warning(f"Reja tahriri o'tmadi, mijoznikida qoldi: {exc}")

    try:
        await notice.delete()
    except Exception:
        pass

    await state.update_data(gw_manual_plan=plan)
    await state.set_state(DocumentStates.waiting_for_plan_confirm)
    await message.answer(
        _format_plan(plan, user_lang),
        parse_mode="HTML",
        reply_markup=get_plan_confirm_keyboard(user_lang),
    )


async def _handle_simple_plan_text(message: Message, state: FSMContext, text: str,
                                   user_lang: str, doc_lang: str) -> None:
    """Oddiy rejani o'qiydi, AI ga tekshirtiradi va mijozga ko'rsatadi."""
    questions = _parse_manual_questions(text)

    if len(questions) < _MIN_MANUAL_QUESTIONS:
        err = {
            "uz": ("❌ Reja to'g'ri kiritilmadi. Har bir savolni yangi "
                   "qatordan, raqami bilan yozing:\n"
                   "<b>1. Birinchi savol</b>\n<b>2. Ikkinchi savol</b>\n\n"
                   "Kamida ikkita savol bo'lsin. Qaytadan yuboring."),
            "ru": ("❌ Неверный формат. Каждый вопрос с новой строки, с "
                   "номером:\n<b>1. Первый вопрос</b>\n<b>2. Второй вопрос</b>"
                   "\n\nНужно минимум два вопроса. Отправьте заново."),
            "en": ("❌ Incorrect format. One question per line, numbered:\n"
                   "<b>1. First question</b>\n<b>2. Second question</b>\n\n"
                   "At least two questions are needed. Please try again."),
        }
        await message.answer(err.get(user_lang, err["uz"]), parse_mode="HTML")
        return

    thinking = {
        "uz": "🔍 Reja tekshirilmoqda...",
        "ru": "🔍 Проверяем план...",
        "en": "🔍 Checking the plan...",
    }
    notice = await message.answer(thinking.get(user_lang, thinking["uz"]))

    data = await state.get_data()
    try:
        questions = await get_ai_service().review_manual_questions(
            questions, data.get("topic", ""), doc_lang
        )
    except Exception as exc:
        logger.warning(f"Savollar tahriri o'tmadi, mijoznikida qoldi: {exc}")

    try:
        await notice.delete()
    except Exception:
        pass

    # Keyingi bosqichlar rejani bitta ko'rinishda kutadi, shuning uchun
    # har savol mavzusiz "bob" bo'lib saqlanadi — `_simple_course_work`
    # undan savol sarlavhalarini oladi.
    await state.update_data(
        gw_manual_plan=[{"title": q, "subsections": []} for q in questions]
    )
    await state.set_state(DocumentStates.waiting_for_plan_confirm)
    await message.answer(
        _format_questions(questions, user_lang),
        parse_mode="HTML",
        reply_markup=get_plan_confirm_keyboard(user_lang),
    )


@router.callback_query(F.data == "plan_confirm", DocumentStates.waiting_for_plan_confirm)
async def handle_plan_confirm(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Mijoz tahrirlangan rejani tasdiqladi — qo'shimchalarga o'tamiz."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    data = await state.get_data()
    plan = data.get("gw_manual_plan") or []
    price = data.get("base_price", 0)

    await state.set_state(DocumentStates.waiting_for_extras_choice)
    subs = sum(len(ch.get("subsections") or []) for ch in plan)
    if course_work.normalize(data.get("plan_style")) == course_work.SIMPLE:
        ok = {
            "uz": f"✅ Reja qabul qilindi: {len(plan)} ta savol.\n\nEndi qo'shimcha xizmatlarni tanlang:",
            "ru": f"✅ План принят: {len(plan)} вопросов.\n\nВыберите дополнительные услуги:",
            "en": f"✅ Plan accepted: {len(plan)} questions.\n\nChoose additional services:",
        }
    else:
        ok = {
            "uz": f"✅ Reja qabul qilindi: {len(plan)} ta bob, {subs} ta mavzu.\n\nEndi qo'shimcha xizmatlarni tanlang:",
            "ru": f"✅ Оглавление принято: {len(plan)} гл., {subs} подразделов.\n\nВыберите дополнительные услуги:",
            "en": f"✅ Plan accepted: {len(plan)} chapters, {subs} subsections.\n\nChoose additional services:",
        }
    await callback.message.answer(
        ok.get(user_lang, ok["uz"]),
        reply_markup=get_extras_keyboard(user_lang, [], price),
    )


@router.callback_query(F.data == "plan_redo", DocumentStates.waiting_for_plan_confirm)
async def handle_plan_redo(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Mijoz rejani qaytadan yozmoqchi."""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await state.update_data(gw_manual_plan=None)
    await state.set_state(DocumentStates.waiting_for_gw_plan_text)
    again = {
        "uz": "✏️ Rejani qaytadan yuboring:",
        "ru": "✏️ Отправьте оглавление заново:",
        "en": "✏️ Send the plan again:",
    }
    await callback.message.answer(again.get(user_lang, again["uz"]))


def _extras_are_free(document_type: str) -> bool:
    """Qo'shimchalar (jadval, rasm, sxema, formula...) narxga qo'shilmaydigan hujjat turi."""
    return document_type == "independent_work"


@router.callback_query(F.data.startswith("extras_toggle_"), DocumentStates.waiting_for_extras_choice)
async def handle_extras_toggle(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Toggle an extra on/off in the extras multi-select panel."""
    key = callback.data.split("extras_toggle_", 1)[1]
    data = await state.get_data()
    selected: list = list(data.get("selected_extras", []))
    base_price: int = data.get("base_price", 0)
    if key in selected:
        selected.remove(key)
    else:
        selected.append(key)
    await state.update_data(selected_extras=selected)
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(
            reply_markup=get_extras_keyboard(user_lang, selected, base_price,
                                             free=bool(data.get("extras_free")))
        )
    except Exception:
        pass


@router.callback_query(F.data == "extras_confirm", DocumentStates.waiting_for_extras_choice)
async def handle_extras_confirm(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """User confirmed their extras selection; compute final price and proceed to payment."""
    if not user:
        await callback.message.answer("❌ Xatolik yuz berdi.", reply_markup=get_main_keyboard(user_lang))
        await state.clear()
        return

    data = await state.get_data()
    selected: list = list(data.get("selected_extras", []))
    base_price: int = data.get("base_price", 0)
    extras_total = 0 if data.get("extras_free") else sum(EXTRAS_PRICES.get(k, 0) for k in selected)
    final_price = base_price + extras_total

    await state.update_data(doc_extras=selected, price=final_price)

    stars = som_to_stars(final_price)
    balance = user.balance if user else 0
    await state.set_state(DocumentStates.waiting_for_payment)
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        get_text(user_lang, "payment_choose", price=final_price, stars=stars, balance=balance),
        reply_markup=get_payment_choice_keyboard(user_lang, final_price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
    )


# ─── HEAVY DOCUMENT QUEUE ──────────────────────────────────────────────────
# Heavy documents (kurs ishi, diplom ishi, dissertatsiya, bitiruv ishi) are
# routed through bot.queue_service so only ONE big generation runs at a time.
# This prevents OOM spikes on the production server (1vCPU/2GB).
from bot.queue_service import (
    HeavyDocTask,
    get_doc_queue,
    run_animated_status,
    build_initial_status_text,
)

# Per-user lock so a single user can't queue multiple heavy docs at once
# (would otherwise charge them twice). The asyncio.Lock makes the
# check-and-add atomic across concurrent callbacks from the same user.
_HEAVY_USERS: set[int] = set()
_HEAVY_USERS_LOCK = asyncio.Lock()

_HEAVY_BUSY_MSG = {
    "uz": "⏳ Sizning oldingi katta hujjatingiz hali tayyorlanmoqda. Iltimos, u tugagunicha kuting.",
    "ru": "⏳ Ваш предыдущий большой документ ещё готовится. Пожалуйста, дождитесь его завершения.",
    "en": "⏳ Your previous large document is still being prepared. Please wait for it to finish.",
}

# Configuration per heavy doc type: AI method, doc method, caption emoji
# `store_type` — do'kondagi narx kaliti (config.STORE_PRICES).
_HEAVY_DOC_CFG = {
    "course_work": {
        "ai_method": "generate_course_work_content",
        "doc_method": "create_course_work",
        "emoji": "📚",
        "label": "bob",
        "store_type": "kurs_ishi",
        # Mijoz rejani qo'lda yozishi mumkin.
        "manual_plan": True,
    },
    "diploma_work": {
        "ai_method": "generate_diploma_work_content",
        "doc_method": "create_diploma_work",
        "emoji": "🎓",
        "label": "bo'lim",
        "store_type": "diplom_ishi",
    },
    "dissertatsiya": {
        "ai_method": "generate_dissertation_content",
        "doc_method": "create_dissertation",
        "emoji": "📕",
        "label": "bob",
        "store_type": "dissertatsiya",
    },
    "bitiruv_ishi": {
        "ai_method": "generate_graduation_work_content",
        "doc_method": "create_graduation_work",
        "emoji": "🎓",
        "label": "bob",
        "store_type": "bitiruv_ishi",
        "manual_plan": True,
    },
}


async def _execute_heavy_generation(
    bot,
    chat_id: int,
    status_msg_id: int,
    user_telegram_id: int,
    user_lang: str,
    doc_type: str,
    topic: str,
    ai_topic: str,
    min_pages: int,
    max_pages: int,
    chapters: int,
    author_name: str,
    doc_lang: str,
    price: int,
    doc_extras: list,
    order_id: int,
    db: Database,
    gw_manual_plan: list = None,
    plan_style: str = "",
):
    """Runs INSIDE the queue worker. Does AI generation, builds the .docx
    file, sends it to the user, updates DB, and reports errors."""
    cfg = _HEAVY_DOC_CFG[doc_type]
    try:
        ai_service = get_ai_service()
        ai_method = getattr(ai_service, cfg["ai_method"])

        if doc_type == "course_work":
            content = await ai_method(
                ai_topic, chapters, doc_lang,
                min_pages=min_pages, max_pages=max_pages,
                manual_plan=gw_manual_plan, plan_style=plan_style,
            )
        elif cfg.get("manual_plan"):
            content = await ai_method(
                ai_topic, chapters, doc_lang,
                min_pages=min_pages, max_pages=max_pages,
                manual_plan=gw_manual_plan,
            )
        else:
            content = await ai_method(
                ai_topic, chapters, doc_lang,
                min_pages=min_pages, max_pages=max_pages,
            )

        doc_service = get_document_service()
        doc_method = getattr(doc_service, cfg["doc_method"])
        file_path = await doc_method(
            topic, content, author_name, doc_lang,
            extras=doc_extras or None,
        )

        if not file_path or not os.path.exists(file_path):
            raise Exception(f"File not created: {file_path}")

        # Delete the animated status message
        try:
            await bot.delete_message(chat_id=chat_id, message_id=status_msg_id)
        except Exception:
            pass

        # ── Charge BEFORE sending document, with refund on failure. ─────────
        # If we sent first and the deduction failed, the user would receive
        # the document for free. So we deduct first; if the file send fails
        # (network issue, Telegram error), we refund the same amount.
        balance_deducted = False
        if price and price > 0:
            try:
                await db.update_user_balance(user_telegram_id, -price)
                balance_deducted = True
            except Exception as charge_err:
                logger.error(f"Queue: failed to charge user {user_telegram_id}: {charge_err}")
                raise

        try:
            # Send the actual document
            caption = f"{cfg['emoji']} {topic}\n📄 {min_pages}-{max_pages} varoq | {chapters} {cfg['label']}"
            document = FSInputFile(file_path)
            await bot.send_document(
                chat_id=chat_id,
                document=document,
                caption=caption,
            )
            _to_store(bot, file_path, topic, cfg["store_type"], author_name)
        except Exception as send_err:
            # Refund the user — they were charged but never received the file.
            if balance_deducted:
                try:
                    await db.update_user_balance(user_telegram_id, price)
                    logger.warning(
                        f"Queue: refunded {price} to user {user_telegram_id} after send failure"
                    )
                except Exception as refund_err:
                    logger.error(
                        f"Queue: REFUND FAILED for user {user_telegram_id}, amount={price}: {refund_err}"
                    )
            raise send_err

        # Mark order completed only after the file was successfully delivered.
        await db.update_document_order(order_id, "completed", file_path)
        _safe_remove_file(file_path)

        # Final messages
        await bot.send_message(
            chat_id=chat_id,
            text=get_text(user_lang, "document_ready"),
        )
        await bot.send_message(
            chat_id=chat_id,
            text=get_text(user_lang, "document_reminder"),
            parse_mode="Markdown",
        )

        logger.info(f"Queue: {doc_type} done for user {user_telegram_id}, file: {file_path}")

    except Exception as e:
        import traceback
        logger.error(
            f"Queue: {doc_type} FAILED for user {user_telegram_id}: {e}\n{traceback.format_exc()}"
        )
        try:
            await bot.delete_message(chat_id=chat_id, message_id=status_msg_id)
        except Exception:
            pass
        try:
            await bot.send_message(
                chat_id=chat_id,
                text="❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: "
                     + _friendly_error(e),
            )
        except Exception:
            pass
        try:
            await db.update_document_order(order_id, "failed")
        except Exception:
            pass
        # Best-effort cleanup of any partial/undelivered file on disk.
        _safe_remove_file(locals().get("file_path"))
    finally:
        _HEAVY_USERS.discard(user_telegram_id)


async def _enqueue_heavy_doc(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    user_lang: str,
    user,
    doc_type: str,
):
    """Common entry point for the 4 heavy generation types.
    Extracts state data, creates the order record, sends the initial status
    message, starts the animated status loop, and submits the actual
    generation coroutine to the document queue."""
    cfg = _HEAVY_DOC_CFG[doc_type]
    bot = callback.bot
    chat_id = callback.message.chat.id
    user_telegram_id = user.telegram_id

    # Atomic per-user duplicate-submission guard: check + add inside the
    # single lock so two near-simultaneous callbacks can't both pass.
    async with _HEAVY_USERS_LOCK:
        if user_telegram_id in _HEAVY_USERS:
            await callback.message.answer(
                _HEAVY_BUSY_MSG.get(user_lang, _HEAVY_BUSY_MSG["uz"]),
                reply_markup=get_main_keyboard(user_lang),
            )
            await state.clear()
            return
        _HEAVY_USERS.add(user_telegram_id)

    order_id = None
    status_msg = None
    anim_task = None
    done_event = None
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        chapters = data['chapters']
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        price = data.get('price', 0)
        doc_extras = data.get('doc_extras') or []

        # Create order record up front
        specifications = json.dumps({
            "min_pages": min_pages,
            "max_pages": max_pages,
            "chapters": chapters,
        })
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type=doc_type,
            topic=topic,
            specifications=specifications,
        )

        queue = get_doc_queue()
        # Position before enqueue = currently pending + 1
        initial_position = queue.pending_count() + 1

        # Send the initial status message
        initial_text = build_initial_status_text(user_lang, doc_type, topic, initial_position)
        status_msg = await bot.send_message(
            chat_id=chat_id,
            text=initial_text,
            parse_mode="HTML",
        )

        task_id = uuid_mod.uuid4().hex
        done_event = asyncio.Event()

        # Start animated status loop in background
        anim_task = asyncio.create_task(run_animated_status(
            bot=bot,
            chat_id=chat_id,
            msg_id=status_msg.message_id,
            task_id=task_id,
            lang=user_lang,
            doc_type=doc_type,
            topic=topic,
            queue=queue,
            done_event=done_event,
        ))

        # (User was already marked busy under _HEAVY_USERS_LOCK above.)

        # Wrapped coroutine that runs in the queue worker
        async def _wrapped():
            try:
                await _execute_heavy_generation(
                    bot=bot,
                    chat_id=chat_id,
                    status_msg_id=status_msg.message_id,
                    user_telegram_id=user_telegram_id,
                    user_lang=user_lang,
                    doc_type=doc_type,
                    topic=topic,
                    ai_topic=ai_topic,
                    min_pages=min_pages,
                    max_pages=max_pages,
                    chapters=chapters,
                    author_name=author_name,
                    doc_lang=doc_lang,
                    price=price,
                    doc_extras=doc_extras,
                    order_id=order_id,
                    db=db,
                    gw_manual_plan=data.get('gw_manual_plan'),
                    plan_style=data.get('plan_style', ''),
                )
            finally:
                done_event.set()
                # Give the animation loop a moment to notice the event
                await asyncio.sleep(0.3)
                if not anim_task.done():
                    anim_task.cancel()

        task = HeavyDocTask(
            task_id=task_id,
            coro_factory=_wrapped,
            user_telegram_id=user_telegram_id,
            chat_id=chat_id,
            lang=user_lang,
            doc_type=doc_type,
            topic=topic,
            bot=bot,
            done_event=done_event,
        )
        await queue.enqueue(task)
        logger.info(f"Queue: enqueued {doc_type} for user {user_telegram_id} (position={initial_position})")

    except Exception as e:
        import traceback
        logger.error(f"Error enqueueing {doc_type}: {e}\n{traceback.format_exc()}")

        # ── Mandatory cleanup if anything went wrong during enqueue ──────────
        # Without this, the user could be left looking at an animated status
        # message that never updates (because no worker will ever set the
        # done_event), and would also be permanently stuck in _HEAVY_USERS.
        if done_event is not None and not done_event.is_set():
            done_event.set()
        if anim_task is not None and not anim_task.done():
            anim_task.cancel()
        if status_msg is not None:
            try:
                await bot.delete_message(
                    chat_id=chat_id,
                    message_id=status_msg.message_id,
                )
            except Exception:
                pass
        _HEAVY_USERS.discard(user_telegram_id)

        try:
            await callback.message.answer(
                "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: "
                + _friendly_error(e),
                reply_markup=get_main_keyboard(user_lang),
            )
        except Exception:
            pass
        if order_id is not None:
            try:
                await db.update_document_order(order_id, "failed")
            except Exception:
                pass
    finally:
        # State is cleared immediately so user can interact with the bot
        # while their heavy document is processing in the background queue.
        await state.clear()


async def generate_course_work(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Submit course work generation to the heavy-document queue."""
    await _enqueue_heavy_doc(callback, state, db, user_lang, user, "course_work")


async def generate_diploma_work(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Submit diploma work generation to the heavy-document queue."""
    await _enqueue_heavy_doc(callback, state, db, user_lang, user, "diploma_work")


async def generate_dissertation(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Submit dissertation generation to the heavy-document queue."""
    await _enqueue_heavy_doc(callback, state, db, user_lang, user, "dissertatsiya")


async def generate_graduation_work(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Submit graduation work generation to the heavy-document queue."""
    await _enqueue_heavy_doc(callback, state, db, user_lang, user, "bitiruv_ishi")


async def generate_presentation(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate presentation document"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        slide_count = data['slide_count']
        price = data.get('price', 0)

        # Create order record
        specifications = json.dumps({"slide_count": slide_count})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="presentation",
            topic=topic,
            specifications=specifications
        )

        doc_lang = data.get('doc_language', user_lang)
        ai_service = get_ai_service()
        content = await ai_service.generate_presentation_in_batches(ai_topic, slide_count, doc_lang)

        # Validate AI response
        if not content or 'slides' not in content:
            logger.error(f"Invalid AI response from batch generation: {content}")
            # Create fallback content with new layout system
            content = {
                'slides': [
                    {'title': topic, 'content': f"Bu taqdimot {topic} mavzusida tayyorlangan.", 'layout_type': 'bullet_points', 'slide_number': 1},
                    {'title': 'Kirish', 'content': f"{topic} haqida batafsil ma'lumot va asosiy nuqtalar.", 'layout_type': 'bullet_points', 'slide_number': 2},
                    {'title': 'Asosiy qism', 'content': f"{topic}ning asosiy jihatlari va muhim ma'lumotlar.", 'layout_type': 'text_with_image', 'slide_number': 3}
                ]
            }

        # Create presentation file with NEW SYSTEM (DALL-E + 3 layouts)
        doc_service = get_document_service()
        file_path = await doc_service.create_new_presentation_system(topic, content, (data.get('author_name') or ""), user_lang)

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Presentation file (legacy) not created: {file_path}")
            raise Exception(f"File not created: {file_path}")

        # Send file FIRST - only proceed if successful
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"📊 {topic}",
        )
        # Bu oqimda muallif sifatida foydalanuvchining ismi yoziladi.
        _to_store(callback.bot, file_path, topic, "taqdimot", (data.get('author_name') or ""))

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))

        # Send gentle reminder about content review
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Presentation (legacy) generated and sent: {file_path} for user {user.telegram_id}")

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating presentation: {e}\n{error_details}")
        await callback.message.edit_text("❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + str(e)[:100])
        await callback.message.answer("Asosiy menyu:", reply_markup=get_main_keyboard(user_lang))
        # Update order status
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))

    finally:
        await state.clear()

async def generate_independent_work_manual(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate independent work with manual outline"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        manual_outline = data.get('manual_outline', [])
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        doc_extras = data.get('doc_extras') or []

        # Create order record
        specifications = json.dumps({"min_pages": min_pages, "max_pages": max_pages, "manual_outline": True})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="independent_work",
            topic=topic,
            specifications=specifications
        )

        # Mijoz rejasidagi savollar: kirish va xulosa alohida yoziladi,
        # hajm esa buyurtma qilingan varaqdan savollarga bo'linadi.
        content = await get_ai_service().generate_independent_work_from_plan(
            ai_topic, manual_outline, doc_lang, min_pages, max_pages)
        content["title"] = topic
        content["language"] = doc_lang
        content["author_name"] = author_name

        # Create document file
        doc_service = get_document_service()
        file_path = await doc_service.create_independent_work(topic, content, extras=doc_extras or None)

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Manual independent work file not created: {file_path}")
            raise Exception(f"File not created: {file_path}")

        # Send file FIRST - only proceed if successful
        from aiogram.types import FSInputFile
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"🎓 {topic}",
        )
        _to_store(callback.bot, file_path, topic, "mustaqil_ish", author_name)

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        price = data.get('price', 0)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Manual independent work generated and sent: {file_path} for user {user.telegram_id}")
        await state.clear()

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating manual independent work: {e}\n{error_details}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))
        await state.clear()

async def generate_referat_manual(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate referat with manual outline"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        manual_outline = data.get('manual_outline', [])
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        doc_extras = data.get('doc_extras') or []

        # Create order record
        specifications = json.dumps({"min_pages": min_pages, "max_pages": max_pages, "manual_outline": True})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="referat",
            topic=topic,
            specifications=specifications
        )

        # Use manual outline instead of AI-generated - use doc_lang
        ai_service = get_ai_service()

        # Generate content for each manually entered section
        from services.ai_service import document_word_plan
        word_plan = document_word_plan(min_pages, max_pages, max(len(manual_outline) - 2, 1))
        sections = []
        for i, section_title in enumerate(manual_outline):
            section_content = await ai_service._generate_section_content(
                ai_topic, section_title, i + 1, len(manual_outline), "referat", doc_lang,
                word_plan=word_plan
            )
            sections.append({
                "title": section_title,
                "content": section_content
            })

        # Generate references
        references = await ai_service._generate_references(ai_topic, doc_lang)

        content = {
            "title": topic,
            "sections": sections,
            "references": references,
            "language": doc_lang,
            "author_name": author_name
        }

        # Create document file
        doc_service = get_document_service()
        file_path = await doc_service.create_referat(topic, content, extras=doc_extras or None)

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Manual referat file not created: {file_path}")
            raise Exception(f"File not created: {file_path}")

        # Send file FIRST - only proceed if successful
        from aiogram.types import FSInputFile
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"📄 {topic}",
        )
        _to_store(callback.bot, file_path, topic, "referat", author_name)

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        price = data.get('price', 0)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Manual referat generated and sent: {file_path} for user {user.telegram_id}")
        await state.clear()

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating manual referat: {e}\n{error_details}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))
        await state.clear()

async def generate_presentation_duplicate(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate presentation document (DUPLICATE - REDIRECTS TO MAIN)"""
    await generate_presentation(callback, state, db, user_lang, user)

async def generate_independent_work(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate independent work document"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        doc_extras = data.get('doc_extras') or []

        # Create order record
        specifications = json.dumps({"min_pages": min_pages, "max_pages": max_pages})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="independent_work",
            topic=topic,
            specifications=specifications
        )

        # Determine section count based on page range
        if max_pages <= 15:
            section_count = 6
        elif max_pages <= 20:
            section_count = 9
        elif max_pages <= 25:
            section_count = 12
        else:
            section_count = 15

        # Generate content with AI using old professional service - use doc_lang
        ai_service = get_ai_service()
        content = await ai_service.generate_document_content(
            ai_topic, section_count, "independent_work", doc_lang,
            min_pages=min_pages, max_pages=max_pages
        )

        # Add language and author info to content for template
        content['language'] = doc_lang
        content['author_name'] = author_name

        # Create document file using old professional service
        doc_service = get_document_service()
        file_path = await doc_service.create_independent_work(topic, content, extras=doc_extras or None)

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Independent work file not created: {file_path}")
            raise Exception(f"File not created: {file_path}")

        # Send file FIRST - only proceed if successful
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"🎓 {topic}",
        )
        _to_store(callback.bot, file_path, topic, "mustaqil_ish", author_name)

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        price = data.get('price', 0)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))

        # Send gentle reminder about content review
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Independent work generated and sent: {file_path} for user {user.telegram_id}")

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating independent work: {e}\n{error_details}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))

    finally:
        await state.clear()

async def generate_referat(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate referat document"""
    try:
        data = await state.get_data()
        topic = data['topic']
        ai_topic = topic
        book_content = data.get('book_content', '')
        if book_content:
            ai_topic = _build_book_topic(topic, book_content, data.get('doc_language', user_lang))
        elif data.get('book_context'):
            ai_topic = f"{topic}\n\n{data['book_context']}"
        min_pages = data['min_pages']
        max_pages = data['max_pages']
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        doc_extras = data.get('doc_extras') or []

        # Create order record
        specifications = json.dumps({"min_pages": min_pages, "max_pages": max_pages})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="referat",
            topic=topic,
            specifications=specifications
        )

        # Determine section count based on new page ranges
        if max_pages <= 15:
            section_count = 6
        elif max_pages <= 20:
            section_count = 9
        elif max_pages <= 25:
            section_count = 12
        else:
            section_count = 15

        # Generate content with AI using old professional service - use doc_lang
        ai_service = get_ai_service()
        content = await ai_service.generate_document_content(
            ai_topic, section_count, "referat", doc_lang,
            min_pages=min_pages, max_pages=max_pages
        )

        # Add language and author info to content for template
        content['language'] = doc_lang
        content['author_name'] = author_name

        # Create document file using old professional service  
        doc_service = get_document_service()
        file_path = await doc_service.create_referat(topic, content, extras=doc_extras or None)

        # Verify file was created
        if not file_path or not os.path.exists(file_path):
            logger.error(f"Referat file not created: {file_path}")
            raise Exception(f"File not created: {file_path}")

        # Send file FIRST - only proceed if successful
        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"📄 {topic}",
        )
        _to_store(callback.bot, file_path, topic, "referat", author_name)

        # File sent successfully - NOW update database and balance
        await db.update_document_order(order_id, "completed", file_path)
        price = data.get('price', 0)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        # Send success message AFTER file is delivered
        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))

        # Send gentle reminder about content review
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Referat generated and sent: {file_path} for user {user.telegram_id}")

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"Error generating referat: {e}\n{error_details}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")
        _safe_remove_file(locals().get("file_path"))

    finally:
        await state.clear()



@router.callback_query(F.data == "outline_auto", DocumentStates.waiting_for_outline_choice)
async def handle_outline_auto(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle automatic outline generation"""
    await callback.answer()

    # Delete outline choice message
    await callback.message.delete()

    data = await state.get_data()
    document_type = data.get('document_type')

    if document_type == "presentation":
        # For presentation, show template selection directly (no manual option)
        await show_template_selection(callback.message, state, user_lang, group=1, edit_message=False)
        await state.set_state(DocumentStates.waiting_for_template)
    else:
        # For documents, start generation
        generation_msg = await callback.message.answer("⏳ " + get_text(user_lang, "generating"))

        if document_type == "independent_work":
            await generate_independent_work(callback, state, db, user_lang, user)
        elif document_type == "mahsus_ishlanma":
            await generate_mahsus_ishlanma(callback, state, db, user_lang, user)
        else:  # referat
            await generate_referat(callback, state, db, user_lang, user)

@router.callback_query(F.data == "cancel_document")
async def handle_cancel_document(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Handle document creation cancellation"""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    cancel_texts = {
        "uz": "❌ Hujjat yaratish bekor qilindi.",
        "ru": "❌ Создание документа отменено.",
        "en": "❌ Document creation cancelled."
    }

    await callback.message.answer(
        cancel_texts.get(user_lang, cancel_texts["uz"]),
        reply_markup=get_main_keyboard(user_lang)
    )
    await state.clear()

# ─── BACK NAVIGATION HANDLERS ────────────────────────────────────────────────

@router.callback_query(F.data == "back_to_main")
async def back_to_main_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to main menu"""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await state.clear()
    _texts = {"uz": "🏠 Asosiy menyu", "ru": "🏠 Главное меню", "en": "🏠 Main menu"}
    await callback.message.answer(
        _texts.get(user_lang, _texts["uz"]),
        reply_markup=get_main_keyboard(user_lang)
    )

@router.callback_query(F.data == "back_to_doc_lang")
async def back_to_doc_lang_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to document language selection"""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    data = await state.get_data()
    back_cb = "back_to_source_selection" if data.get("source_step_visited") else "back_to_main"
    await state.set_state(DocumentStates.waiting_for_doc_language)
    await callback.message.answer(
        get_text(user_lang, "select_doc_language"),
        reply_markup=get_doc_language_keyboard(user_lang, back_callback=back_cb)
    )

@router.callback_query(F.data == "back_to_topic")
async def back_to_topic_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to topic input"""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    data = await state.get_data()
    doc_lang = data.get('doc_language', user_lang)
    topic_prompts = {
        "uz": "📝 Mavzuni kiriting:",
        "ru": "📝 Введите тему:",
        "en": "📝 Enter the topic:",
        "kk": "📝 Тақырыпты енгізіңіз:",
    }
    await state.set_state(DocumentStates.waiting_for_topic)
    await callback.message.answer(
        topic_prompts.get(doc_lang, topic_prompts["uz"]),
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_doc_lang")
    )

@router.callback_query(F.data == "back_to_author_name")
async def back_to_author_name_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to author name input"""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    data = await state.get_data()
    doc_lang = data.get('doc_language', user_lang)
    name_prompts = {
        "uz": "👤 Ism va Familiyangizni to'liq kiriting:\n\n(Masalan: Aliyev Jasur)",
        "ru": "👤 Введите ваше полное имя и фамилию:\n\n(Например: Иванов Иван)",
        "en": "👤 Enter your full name:\n\n(Example: John Smith)",
            "kk": "👤 Аты-жөніңізді толық енгізіңіз:\n\n(Мысалы: Серіков Алмас)",
    }
    back_cb = "back_to_doc_lang" if data.get("book_content") or data.get("book_context") else "back_to_topic"
    await state.set_state(DocumentStates.waiting_for_author_name)
    await callback.message.answer(
        name_prompts.get(doc_lang, name_prompts["uz"]),
        reply_markup=get_back_inline_keyboard(user_lang, back_cb)
    )

@router.callback_query(F.data == "back_to_university")
async def back_to_university_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to university input (thesis only)"""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    data = await state.get_data()
    doc_lang = data.get('doc_language', user_lang)
    await state.set_state(DocumentStates.waiting_for_university)
    await callback.message.answer(
        get_text(doc_lang, "enter_university"),
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_author_name")
    )

@router.callback_query(F.data == "back_to_faculty")
async def back_to_faculty_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back to faculty input (thesis only)"""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass
    data = await state.get_data()
    doc_lang = data.get('doc_language', user_lang)
    await state.set_state(DocumentStates.waiting_for_faculty)
    await callback.message.answer(
        get_text(doc_lang, "enter_faculty"),
        reply_markup=get_back_inline_keyboard(user_lang, "back_to_university")
    )

@router.callback_query(F.data == "back_from_doc_payment")
async def back_from_doc_payment_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Back from payment screen to count/page keyboard"""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    doc_next_step = data.get('doc_next_step', '')
    doc_type = data.get('document_type', '')
    doc_lang = data.get('doc_language', user_lang)

    if doc_next_step == "presentation_template":
        await state.set_state(DocumentStates.waiting_for_slide_count)
        await callback.message.answer(
            _count_prompt(doc_lang, "slides"),
            reply_markup=get_slide_count_keyboard(doc_lang)
        )
    elif doc_next_step == "outline_choice":
        await state.set_state(DocumentStates.waiting_for_page_count)
        await callback.message.answer(
            _count_prompt(doc_lang, "pages"),
            reply_markup=get_page_count_keyboard(doc_type, doc_lang)
        )
    elif doc_next_step == "course_work_gen":
        await state.set_state(DocumentStates.waiting_for_course_work_pages)
        await callback.message.answer(
            get_text(doc_lang, "select_page_count"),
            reply_markup=get_course_work_page_keyboard(doc_lang)
        )
    elif doc_next_step == "diploma_work_gen":
        await state.set_state(DocumentStates.waiting_for_diploma_work_pages)
        await callback.message.answer(
            get_text(doc_lang, "select_page_count"),
            reply_markup=get_diploma_work_page_keyboard(doc_lang)
        )
    elif doc_next_step == "graduation_work_gen":
        await state.set_state(DocumentStates.waiting_for_graduation_work_pages)
        await callback.message.answer(
            get_text(doc_lang, "select_page_count"),
            reply_markup=get_graduation_work_page_keyboard(doc_lang)
        )
    elif doc_next_step == "dissertation_gen":
        await state.set_state(DocumentStates.waiting_for_dissertation_pages)
        await callback.message.answer(
            get_text(doc_lang, "select_page_count"),
            reply_markup=get_dissertation_page_keyboard(doc_lang)
        )
    elif doc_next_step == "tezis_gen":
        await state.set_state(DocumentStates.waiting_for_group)
        await callback.message.answer(
            get_text(doc_lang, "enter_group"),
            reply_markup=get_back_inline_keyboard(user_lang, "back_to_faculty")
        )

@router.callback_query(F.data == "back_from_outline")
async def back_from_outline_handler(callback: CallbackQuery, state: FSMContext, user_lang: str, db: Database, user):
    """Back from outline choice to payment screen"""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    price = data.get('price', 0)
    stars = som_to_stars(price)
    balance = user.balance if user else 0
    await state.set_state(DocumentStates.waiting_for_payment)
    await callback.message.answer(
        get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
        reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
    )

@router.callback_query(F.data == "back_from_template")
async def back_from_template_handler(callback: CallbackQuery, state: FSMContext, user_lang: str, db: Database, user):
    """Back from template selection to payment screen"""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    price = data.get('price', 0)
    stars = som_to_stars(price)
    balance = user.balance if user else 0
    await state.set_state(DocumentStates.waiting_for_payment)
    await callback.message.answer(
        get_text(user_lang, "payment_choose", price=price, stars=stars, balance=balance),
        reply_markup=get_payment_choice_keyboard(user_lang, price, stars, balance, "pay_balance_doc", back_callback="back_from_doc_payment")
    )

# ─── END BACK NAVIGATION ──────────────────────────────────────────────────────

# ─── MUSTAQIL ISH: reja bitta xabarda ─────────────────────────────────────
# Ilgari reja sarlavhalari bittalab so'ralardi va soni varaqqa qarab qat'iy
# edi (6/9/12/15). Endi mijoz butun rejani bitta xabarda yozadi — savollar
# soni uning ixtiyorida, faqat varaq hajmiga qarab yuqori chegara bor. AI
# imloni tuzatib qaytaradi, mijoz tasdiqlaydi yoki tahrirlaydi. Rejani AI
# ham tuzib berishi mumkin. Savol nechta bo'lmasin, hujjat tanlangan
# hajmda chiqadi: matn hajmi varaqdan hisoblanib savollarga bo'linadi.

_IW_MIN_QUESTIONS = 3


def _iw_question_limit(max_pages: int) -> int:
    """Varaq hajmiga qarab rejadagi savollarning eng ko'p soni."""
    if max_pages <= 15:
        return 5
    if max_pages <= 20:
        return 8
    if max_pages <= 25:
        return 10
    return 12


def _iw_ai_question_count(max_pages: int) -> int:
    """AI tuzadigan rejadagi savollar soni."""
    return {5: 4, 8: 6, 10: 8, 12: 10}[_iw_question_limit(max_pages)]


def _iw_plan_prompt(language: str, min_pages: int, max_pages: int) -> str:
    limit = _iw_question_limit(max_pages)
    if language == "ru":
        return (
            f"✏️ Напишите <b>весь план одним сообщением</b> — от "
            f"<b>{_IW_MIN_QUESTIONS} до {limit}</b> вопросов (для "
            f"{min_pages}-{max_pages} страниц).\n"
            "Каждый вопрос с новой строки, с номером. Введение, заключение и "
            "список литературы добавятся сами.\n"
            f"Сколько бы вопросов ни было, работа будет объёмом "
            f"{min_pages}-{max_pages} страниц.\n\n"
            "📌 <b>Образец:</b>\n<pre>1. [Первый вопрос]\n2. [Второй вопрос]\n"
            "3. [Третий вопрос]</pre>\n"
            "Или нажмите кнопку ниже — план составит ИИ."
        )
    if language == "en":
        return (
            f"✏️ Write <b>the whole plan in one message</b> — "
            f"<b>{_IW_MIN_QUESTIONS} to {limit}</b> questions (for "
            f"{min_pages}-{max_pages} pages).\n"
            "One question per line, numbered. The introduction, conclusion and "
            "references are added automatically.\n"
            f"However many questions you write, the work will be "
            f"{min_pages}-{max_pages} pages long.\n\n"
            "📌 <b>Sample:</b>\n<pre>1. [First question]\n2. [Second question]\n"
            "3. [Third question]</pre>\n"
            "Or press the button below and AI will write the plan."
        )
    return (
        f"✏️ <b>Butun rejani bitta xabarda</b> yozing — <b>{_IW_MIN_QUESTIONS} "
        f"tadan {limit} tagacha</b> savol ({min_pages}-{max_pages} varoq uchun).\n"
        "Har bir savolni yangi qatordan, raqami bilan yozing. Kirish, xulosa "
        "va adabiyotlar ro'yxati o'zi qo'shiladi.\n"
        f"Savollar nechta bo'lmasin, ish {min_pages}-{max_pages} varoq "
        "hajmida chiqadi.\n\n"
        "📌 <b>Namuna:</b>\n<pre>1. [Birinchi savol]\n2. [Ikkinchi savol]\n"
        "3. [Uchinchi savol]</pre>\n"
        "Yoki pastdagi tugmani bosing — rejani AI tuzib beradi."
    )


def _format_iw_plan(questions: list, language: str, by_ai: bool) -> str:
    if by_ai:
        heading = {"uz": "🤖 <b>AI tuzgan reja:</b>",
                   "ru": "🤖 <b>План, составленный ИИ:</b>",
                   "en": "🤖 <b>The plan written by AI:</b>"}
    else:
        heading = {"uz": "📋 <b>Reja tekshirildi</b> — imlo va uslub tuzatildi:",
                   "ru": "📋 <b>План проверен</b> — исправлены орфография и стиль:",
                   "en": "📋 <b>The plan has been checked</b> — spelling and wording fixed:"}
    footer = {
        "uz": "Tasdiqlang, tahrirlang yoki AI yangi reja tuzsin.",
        "ru": "Подтвердите, отредактируйте или пусть ИИ составит новый план.",
        "en": "Confirm, edit, or let AI write a new plan.",
    }
    lines = [heading.get(language, heading["uz"]), ""]
    for index, question in enumerate(questions, 1):
        lines.append(f"<b>{index}.</b> {html.escape(str(question), quote=False)}")
    lines += ["", f"<i>{footer.get(language, footer['uz'])}</i>"]
    return "\n".join(lines)


async def _ask_iw_plan(message: Message, state: FSMContext, user_lang: str) -> None:
    data = await state.get_data()
    await state.set_state(DocumentStates.waiting_for_iw_plan_text)
    await message.answer(
        _iw_plan_prompt(user_lang, data.get("min_pages", 10), data.get("max_pages", 15)),
        parse_mode="HTML",
        reply_markup=get_iw_plan_prompt_keyboard(user_lang),
    )


async def _show_iw_plan(message: Message, state: FSMContext, user_lang: str,
                        questions: list, by_ai: bool) -> None:
    await state.update_data(iw_plan=questions)
    await state.set_state(DocumentStates.waiting_for_iw_plan_confirm)
    await message.answer(
        _format_iw_plan(questions, user_lang, by_ai),
        parse_mode="HTML",
        reply_markup=get_iw_plan_confirm_keyboard(user_lang),
    )


@router.message(DocumentStates.waiting_for_iw_plan_text)
async def handle_iw_plan_text(message: Message, state: FSMContext, user_lang: str):
    data = await state.get_data()
    limit = _iw_question_limit(data.get("max_pages", 15))
    questions = _parse_manual_questions(message.text or "", limit=None)

    if not _IW_MIN_QUESTIONS <= len(questions) <= limit:
        err = {
            "uz": (f"❌ Rejada {_IW_MIN_QUESTIONS} tadan {limit} tagacha savol "
                   f"bo'lishi kerak (sizda {len(questions)} ta). Har bir savolni "
                   "yangi qatordan, raqami bilan yozib, qaytadan yuboring."),
            "ru": (f"❌ В плане должно быть от {_IW_MIN_QUESTIONS} до {limit} "
                   f"вопросов (у вас {len(questions)}). Каждый вопрос с новой "
                   "строки, с номером — отправьте заново."),
            "en": (f"❌ The plan needs {_IW_MIN_QUESTIONS} to {limit} questions "
                   f"(you have {len(questions)}). One question per line, "
                   "numbered — please send it again."),
        }
        await message.answer(err.get(user_lang, err["uz"]),
                             reply_markup=get_iw_plan_prompt_keyboard(user_lang))
        return

    thinking = {"uz": "🔍 Reja tekshirilmoqda...", "ru": "🔍 Проверяем план...",
                "en": "🔍 Checking the plan..."}
    notice = await message.answer(thinking.get(user_lang, thinking["uz"]))
    try:
        questions = await get_ai_service().review_manual_questions(
            questions, data.get("topic", ""), data.get("doc_language", user_lang))
    except Exception as exc:
        logger.warning(f"Mustaqil ish rejasi tahriri o'tmadi, mijoznikida qoldi: {exc}")
    try:
        await notice.delete()
    except Exception:
        pass
    await _show_iw_plan(message, state, user_lang, questions, by_ai=False)


@router.callback_query(F.data == "iw_plan_ai",
                       StateFilter(DocumentStates.waiting_for_iw_plan_text,
                                   DocumentStates.waiting_for_iw_plan_confirm))
async def handle_iw_plan_ai(callback: CallbackQuery, state: FSMContext, user_lang: str):
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    topic = data.get("topic", "")
    thinking = {"uz": "🤖 AI reja tuzmoqda...", "ru": "🤖 ИИ составляет план...",
                "en": "🤖 AI is writing the plan..."}
    notice = await callback.message.answer(thinking.get(user_lang, thinking["uz"]))
    questions = []
    try:
        questions = await get_ai_service().plan_independent_work(
            topic, _iw_ai_question_count(data.get("max_pages", 15)),
            data.get("doc_language", user_lang))
    except Exception as exc:
        logger.warning(f"Mustaqil ish rejasini AI tuza olmadi: {exc}")
    try:
        await notice.delete()
    except Exception:
        pass

    # Xato bo'lsa AI mavzuning o'zini yagona savol qilib qaytaradi.
    if len(questions) < _IW_MIN_QUESTIONS:
        fail = {
            "uz": "⚠️ AI hozir reja tuza olmadi. Qayta urinib ko'ring yoki rejani o'zingiz yozing.",
            "ru": "⚠️ ИИ сейчас не смог составить план. Попробуйте ещё раз или напишите план сами.",
            "en": "⚠️ AI could not write the plan right now. Try again or write it yourself.",
        }
        await state.set_state(DocumentStates.waiting_for_iw_plan_text)
        await callback.message.answer(fail.get(user_lang, fail["uz"]),
                                      reply_markup=get_iw_plan_prompt_keyboard(user_lang))
        return
    await _show_iw_plan(callback.message, state, user_lang, questions, by_ai=True)


@router.callback_query(F.data == "iw_plan_edit", DocumentStates.waiting_for_iw_plan_confirm)
async def handle_iw_plan_edit(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Rejani nusxa olinadigan ko'rinishda qaytaradi — mijoz tuzatib yuboradi."""
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    plan = "\n".join(f"{index}. {question}"
                     for index, question in enumerate(data.get("iw_plan") or [], 1))
    note = {
        "uz": "✏️ Rejani nusxalab, tuzatib, bitta xabarda qaytadan yuboring:",
        "ru": "✏️ Скопируйте план, исправьте и отправьте одним сообщением:",
        "en": "✏️ Copy the plan, edit it and send it back in one message:",
    }
    await state.set_state(DocumentStates.waiting_for_iw_plan_text)
    await callback.message.answer(
        f"{note.get(user_lang, note['uz'])}\n\n<pre>{html.escape(plan, quote=False)}</pre>",
        parse_mode="HTML",
        reply_markup=get_iw_plan_prompt_keyboard(user_lang),
    )


@router.callback_query(F.data == "iw_plan_back", DocumentStates.waiting_for_iw_plan_text)
async def handle_iw_plan_back(callback: CallbackQuery, state: FSMContext, user_lang: str):
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    from bot.keyboards import get_outline_choice_keyboard
    await state.set_state(DocumentStates.waiting_for_outline_choice)
    await callback.message.answer(get_text(user_lang, "outline_choice"),
                                  reply_markup=get_outline_choice_keyboard(user_lang))


@router.callback_query(F.data == "iw_plan_confirm", DocumentStates.waiting_for_iw_plan_confirm)
async def handle_iw_plan_confirm(callback: CallbackQuery, state: FSMContext, db: Database,
                                 user_lang: str, user):
    await callback.answer()
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    await state.update_data(manual_outline=list(data.get("iw_plan") or []))
    await callback.message.answer(get_text(user_lang, "outline_complete"),
                                  reply_markup=get_main_keyboard(user_lang))
    await callback.message.answer("⏳ " + get_text(user_lang, "generating"))
    await generate_independent_work_manual(callback, state, db, user_lang, user)


@router.callback_query(F.data == "outline_manual", DocumentStates.waiting_for_outline_choice)
async def handle_outline_manual(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Handle manual outline entry"""
    await callback.answer()

    # Delete outline choice message
    await callback.message.delete()

    data = await state.get_data()
    document_type = data.get('document_type')

    if document_type == "independent_work":
        await _ask_iw_plan(callback.message, state, user_lang)
        return

    # Calculate how many sections/slides needed
    if document_type == "presentation":
        # Muqova va reja hisobdan tashqari; kirish va xulosa avtomatik. Mijoz
        # sarlavhasini yozadigan asosiy slaydlar soni:
        slide_count = max(data.get('slide_count', 10) - 2, 1)
        await state.update_data(manual_outline=[], current_section=1, total_sections=slide_count)

        # Show instruction with total count
        await callback.message.answer(
            get_text(user_lang, "manual_outline_instruction_presentation", total_slides=slide_count)
        )
        await callback.message.answer(
            get_text(user_lang, "enter_slide_title", slide_num=1, total_slides=slide_count),
            reply_markup=get_manual_input_keyboard(user_lang)
        )
    else:
        # For documents, determine section count based on pages
        max_pages = data.get('max_pages', 15)
        if max_pages <= 15:
            section_count = 6
        elif max_pages <= 20:
            section_count = 9
        elif max_pages <= 25:
            section_count = 12
        else:
            section_count = 15

        await state.update_data(manual_outline=[], current_section=1, total_sections=section_count)

        # Show instruction with total count
        await callback.message.answer(
            get_text(user_lang, "manual_outline_instruction_document", total_sections=section_count)
        )
        await callback.message.answer(
            get_text(user_lang, "enter_section_title", section_num=1, total_sections=section_count),
            reply_markup=get_manual_input_keyboard(user_lang)
        )

    await state.set_state(DocumentStates.waiting_for_manual_outline)

@router.message(DocumentStates.waiting_for_manual_outline)
async def handle_manual_outline_input(message: Message, state: FSMContext, db: Database, user_lang: str, user):
    """Handle manual outline section/slide title input"""

    # Check if user wants to go back
    back_texts = ["🔙 Ortga qaytish", "🔙 Назад", "🔙 Back"]
    if message.text in back_texts:
        # Go back to outline choice
        from bot.keyboards import get_outline_choice_keyboard
        await message.answer(
            get_text(user_lang, "outline_choice"),
            reply_markup=get_outline_choice_keyboard(user_lang)
        )
        await state.set_state(DocumentStates.waiting_for_outline_choice)
        return

    data = await state.get_data()
    manual_outline = data.get('manual_outline', [])
    current_section = data.get('current_section', 1)
    total_sections = data.get('total_sections', 1)
    document_type = data.get('document_type')

    # Sanitize and validate outline input
    outline_text = sanitize_user_input(message.text, max_length=150)

    if not validate_topic_length(outline_text, min_length=2, max_length=150):
        await message.answer("❌ Mavzu juda qisqa yoki uzun. 2-150 belgi oralig'ida kiriting.")
        return

    # Add current title to outline
    manual_outline.append(outline_text)
    current_section += 1

    if current_section <= total_sections:
        # Ask for next section/slide
        await state.update_data(manual_outline=manual_outline, current_section=current_section)

        if document_type == "presentation":
            await message.answer(
                get_text(user_lang, "enter_slide_title", slide_num=current_section, total_slides=total_sections),
                reply_markup=get_manual_input_keyboard(user_lang)
            )
        else:
            await message.answer(
                get_text(user_lang, "enter_section_title", section_num=current_section, total_sections=total_sections),
                reply_markup=get_manual_input_keyboard(user_lang)
            )
    else:
        # All sections/slides collected - show review
        await state.update_data(manual_outline=manual_outline)

        # Format outline for display
        outline_text = ""
        for i, item in enumerate(manual_outline, 1):
            outline_text += f"{i}. {item}\n"

        # Show review with confirm/edit buttons
        await message.answer(
            get_text(user_lang, "outline_review", outline_list=outline_text),
            reply_markup=get_outline_review_keyboard(user_lang),
            parse_mode="Markdown"
        )
        await state.set_state(DocumentStates.waiting_for_outline_confirmation)

@router.callback_query(F.data == "confirm_outline", DocumentStates.waiting_for_outline_confirmation)
async def handle_confirm_outline(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle outline confirmation"""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    data = await state.get_data()
    document_type = data.get('document_type')

    await callback.message.answer(get_text(user_lang, "outline_complete"), reply_markup=get_main_keyboard(user_lang))

    if document_type == "presentation":
        # Show template selection for presentation
        await show_template_selection(callback.message, state, user_lang, group=1, edit_message=False)
        await state.set_state(DocumentStates.waiting_for_template)
    else:
        # Start document generation
        await callback.message.answer("⏳ " + get_text(user_lang, "generating"))

        if document_type == "independent_work":
            await generate_independent_work_manual(callback, state, db, user_lang, user)
        elif document_type == "mahsus_ishlanma":
            await generate_mahsus_ishlanma(callback, state, db, user_lang, user)
        else:  # referat
            await generate_referat_manual(callback, state, db, user_lang, user)

@router.callback_query(F.data == "edit_outline", DocumentStates.waiting_for_outline_confirmation)
async def handle_edit_outline(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Handle outline editing - restart from beginning"""
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)

    data = await state.get_data()
    document_type = data.get('document_type')

    # Reset outline and start over
    if document_type == "presentation":
        slide_count = max(data.get('slide_count', 10) - 2, 1)
        total_sections = slide_count
        await state.update_data(manual_outline=[], current_section=1, total_sections=total_sections)

        await callback.message.answer(
            get_text(user_lang, "manual_outline_instruction_presentation", total_slides=slide_count)
        )
        await callback.message.answer(
            get_text(user_lang, "enter_slide_title", slide_num=1, total_slides=slide_count),
            reply_markup=get_manual_input_keyboard(user_lang)
        )
    else:
        max_pages = data.get('max_pages', 15)
        if max_pages <= 15:
            section_count = 6
        elif max_pages <= 20:
            section_count = 9
        elif max_pages <= 25:
            section_count = 12
        else:
            section_count = 15

        await state.update_data(manual_outline=[], current_section=1, total_sections=section_count)

        await callback.message.answer(
            get_text(user_lang, "manual_outline_instruction_document", total_sections=section_count)
        )
        await callback.message.answer(
            get_text(user_lang, "enter_section_title", section_num=1, total_sections=section_count),
            reply_markup=get_manual_input_keyboard(user_lang)
        )

    await state.set_state(DocumentStates.waiting_for_manual_outline)

# Yordam tugmasining matni. Ro'yxat tarjimalardan yig'iladi, shuning uchun
# tugma yozuvi o'zgarganda bu yer bilan ajralib qolmaydi — ilgari ikkisi
# qo'lda takrorlanar va bittasini o'zgartirish tugmani o'lik qilardi.
# Eski 💬 variantlari ham qoldirilgan: Telegram klaviaturani foydalanuvchida
# saqlab qoladi va u /start bosmaguncha eski tugmani yuborishda davom etadi.
HELP_BUTTON_TEXTS = list(label_variants("main_menu.help")) + ["💬 Yordam", "💬 Помощь", "💬 Help"]

# Hujjat xizmatlari ham umumiy to'lov oqimidan foydalanadi: mablag'
# yetmasa buyurtma saqlanib qoladi va balans to'lgach o'zi eslatiladi.
DOC_CHECKOUT = _pay.Checkout(service="doc", back_callback="back_from_doc_payment")

_DOC_NAMES = {
    "referat":          {"uz": "Referat", "ru": "Реферат", "en": "Referat"},
    "independent_work": {"uz": "Mustaqil ish", "ru": "Самостоятельная работа", "en": "Independent work"},
    "presentation":     {"uz": "Taqdimot", "ru": "Презентация", "en": "Presentation"},
    "tezis":            {"uz": "Tezis", "ru": "Тезис", "en": "Thesis"},
    "maqola":           {"uz": "Maqola", "ru": "Статья", "en": "Article"},
    "mahsus_ishlanma":  {"uz": "Mahsus ishlanma", "ru": "Спец. разработка", "en": "Special work"},
    "course_work":      {"uz": "Kurs ishi", "ru": "Курсовая работа", "en": "Course work"},
    "diploma_work":     {"uz": "Diplom ishi", "ru": "Дипломная работа", "en": "Diploma work"},
    "bitiruv_ishi":     {"uz": "Bitiruv ishi", "ru": "Выпускная работа", "en": "Graduation work"},
    "dissertatsiya":    {"uz": "Dissertatsiya", "ru": "Диссертация", "en": "Dissertation"},
}
# `document_type` har oqimda yozilavermaydi — o'shanda keyingi qadam aytadi.
_STEP_TYPES = {
    "course_work_gen": "course_work",
    "diploma_work_gen": "diploma_work",
    "graduation_work_gen": "bitiruv_ishi",
    "dissertation_gen": "dissertatsiya",
    "tezis_gen": "tezis",
    "maqola_gen": "maqola",
    "presentation_template": "presentation",
}


@_pay.describes(DOC_CHECKOUT.service)
def _doc_order_summary(data: dict, language: str) -> str:
    """Balans to'lgach mijozga ko'rsatiladigan buyurtma tafsiloti."""
    import html as _html

    def clean(value, limit=200):
        # quote=False: matn element ichida turadi, apostrof qochirilmasin.
        return _html.escape(str(value or "").strip(), quote=False)[:limit]

    key = data.get("document_type") or _STEP_TYPES.get(data.get("doc_next_step", ""), "")
    names = _DOC_NAMES.get(key, {})
    title = names.get(language) or names.get("uz") or "Hujjat"

    lines = [f"📄 <b>{title}</b>"]
    topic = clean(data.get("topic"))
    if topic:
        lines.append(f"📝 Mavzu: <b>{topic}</b>")
    author = clean(data.get("author_name"), 120)
    if author:
        lines.append(f"👤 Muallif: {author}")
    pages = data.get("page_count") or data.get("slide_count")
    if pages:
        lines.append(f"📑 Hajm: {clean(pages, 40)}")
    lines.append(f"🌐 Til: {clean(data.get('doc_language', language), 10).upper()}"
                 + (" (yangi alifbo)" if data.get("uz_new") else ""))
    return "\n".join(lines)


@router.callback_query(DocumentStates.waiting_for_payment, F.data == "pay_balance_doc")
async def pay_balance_doc_handler(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Handle 'pay from balance' when user confirms payment for document service"""
    if not user:
        await callback.answer("Xatolik!", show_alert=True)
        return

    data = await state.get_data()
    price = data.get("price", 0)

    if user.balance < price:
        # Ilgari bu yerda tugma jimgina ishlamas edi. Endi buyurtma
        # saqlanadi: to'ldirish oqimi FSM ni tozalaydi, shuning uchun u
        # undan tashqarida turadi va balans to'lgach o'zi eslatiladi.
        await callback.answer()
        _pay.remember(callback.from_user.id, DOC_CHECKOUT.service, data)
        await _pay.send_shortfall(callback.message, DOC_CHECKOUT, user_lang,
                                  price, user.balance)
        return

    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await _run_doc_step(callback, state, db, user_lang, user, data)


@router.callback_query(F.data == DOC_CHECKOUT.pay_stars)
async def doc_pay_stars_handler(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Stars — buyurtma narxicha balans to'ldiriladi, keyin bot o'zi eslatadi.

    Ilgari bu tugmaning handleri yo'q edi va u hech narsa qilmasdi.
    """
    await callback.answer()
    data = await state.get_data()
    price = data.get("price") or (_pay.recall(callback.from_user.id, DOC_CHECKOUT.service)
                                  .get("price", 0))
    if not price:
        await callback.message.answer(get_text(user_lang, "order_expired"),
                                      reply_markup=get_main_keyboard(user_lang))
        return
    await _pay.send_topup_invoice(callback.message, user_lang, price)


# Holat filtri yo'q: balansni to'ldirish FSM ni tozalaydi va tugma
# shundan keyin bosiladi.
@router.callback_query(F.data == DOC_CHECKOUT.recheck)
async def doc_recheck_handler(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Balans to'ldirilgach hujjat buyurtmasi o'sha joyidan davom etadi."""
    data = await state.get_data()
    if not data.get("doc_next_step"):
        saved = _pay.recall(callback.from_user.id, DOC_CHECKOUT.service)
        if saved:
            await state.set_data(saved)
            await state.set_state(DocumentStates.waiting_for_payment)
            data = saved

    if not data.get("doc_next_step"):
        await callback.answer()
        await state.clear()
        await callback.message.answer(get_text(user_lang, "order_expired"),
                                      reply_markup=get_main_keyboard(user_lang))
        return

    price = data.get("price", 0)
    balance = user.balance if user else 0
    if balance < price:
        await callback.answer(
            get_text(user_lang, "pay_still_short", balance=balance, price=price),
            show_alert=True)
        return

    await callback.answer()
    _pay.forget(callback.from_user.id)
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await _run_doc_step(callback, state, db, user_lang, user, data)


async def _run_doc_step(callback: CallbackQuery, state: FSMContext, db: Database,
                        user_lang: str, user, data: dict):
    """To'lovdan keyingi qadam — qaysi hujjat yaratilishini `doc_next_step` aytadi."""
    doc_next_step = data.get("doc_next_step", "")

    if doc_next_step == "presentation_template":
        await state.set_state(DocumentStates.waiting_for_template)
        await show_template_selection(callback.message, state, user_lang, group=1, edit_message=False)

    elif doc_next_step == "outline_choice":
        from bot.keyboards import get_outline_choice_keyboard
        await state.set_state(DocumentStates.waiting_for_outline_choice)
        await callback.message.answer(
            get_text(user_lang, "outline_choice"),
            reply_markup=get_outline_choice_keyboard(user_lang)
        )

    elif doc_next_step == "course_work_gen":
        # Heavy docs handle their own animated status — no pre-message here.
        await generate_course_work(callback, state, db, user_lang, user)

    elif doc_next_step == "diploma_work_gen":
        await generate_diploma_work(callback, state, db, user_lang, user)

    elif doc_next_step == "graduation_work_gen":
        await generate_graduation_work(callback, state, db, user_lang, user)

    elif doc_next_step == "dissertation_gen":
        await generate_dissertation(callback, state, db, user_lang, user)

    elif doc_next_step == "tezis_gen":
        doc_lang = data.get("doc_language", user_lang)
        await callback.message.answer("⏳ " + get_text(doc_lang, "generating"))
        await generate_thesis(callback.message, state, db, user_lang, user)

    elif doc_next_step == "maqola_gen":
        doc_lang = data.get("doc_language", user_lang)
        await callback.message.answer("⏳ " + get_text(doc_lang, "generating"))
        await generate_article(callback, state, db, user_lang, user)


@router.message(F.web_app_data)
async def handle_web_app_data(message: Message, user_lang: str, db: Database, user):
    """Handle data sent from Mini App editor"""
    _WAIT_TEXT = {"uz": "⏳ Tahrirlangan hujjat tayyorlanmoqda...", "ru": "⏳ Готовим отредактированный документ...", "en": "⏳ Preparing edited document..."}
    _DONE_TEXT = {"uz": "✅ Tahrirlangan fayl tayyor!", "ru": "✅ Отредактированный файл готов!", "en": "✅ Edited file is ready!"}
    _TOKEN_ERR = {"uz": "❌ Token muddati o'tgan. Yangi fayl oling.", "ru": "❌ Токен истёк. Получите новый файл.", "en": "❌ Token expired. Please generate a new file."}
    _GEN_ERR = {"uz": "❌ Fayl yaratishda xatolik yuz berdi.", "ru": "❌ Ошибка при создании файла.", "en": "❌ Error creating file."}

    try:
        data = json.loads(message.web_app_data.data)
        token = data.get("token", "")
        content = data.get("content", "")
        file_type = data.get("file_type", "docx")

        info = webapp.DOC_TOKENS.get(token)
        if not info:
            await message.answer(_TOKEN_ERR.get(user_lang, _TOKEN_ERR["uz"]))
            return

        topic = info.get("topic", "")
        doc_lang = info.get("doc_lang", user_lang)
        original_path = info.get("file_path", "")

        wait_msg = await message.answer(_WAIT_TEXT.get(user_lang, _WAIT_TEXT["uz"]))

        if file_type == "pptx":
            new_path = await asyncio.get_event_loop().run_in_executor(
                None, _create_edited_pptx, content, original_path
            )
        else:
            new_path = await asyncio.get_event_loop().run_in_executor(
                None, _create_edited_docx, content, topic
            )
        # Fayl yangi o'zbek alifbosida bo'lsa, tahrirda eski yozuvda qo'shilgan so'zlar ham shu alifboga o'tadi.
        if info.get("script") and new_path:
            await asyncio.to_thread(uz_script.normalize_file, new_path, info["script"])

        await wait_msg.delete()
        await message.answer_document(
            document=FSInputFile(new_path),
            caption=f"✏️ {topic}",
            reply_markup=get_main_keyboard(user_lang)
        )
        await message.answer(_DONE_TEXT.get(user_lang, _DONE_TEXT["uz"]))

        # Wipe both the user-uploaded source AND the regenerated edited file
        # immediately, plus pop+persist the token so temp/doc_tokens.json is
        # cleaned without waiting for the scheduled expiry.
        webapp.DOC_TOKENS.pop(token, None)
        webapp.save_tokens_to_disk()
        _safe_remove_file(new_path)
        _safe_remove_file(original_path)

    except json.JSONDecodeError:
        await message.answer(_GEN_ERR.get(user_lang, _GEN_ERR["uz"]))
    except Exception as e:
        logger.error(f"web_app_data handler error: {e}")
        await message.answer(_GEN_ERR.get(user_lang, _GEN_ERR["uz"]))


@router.message(F.text.in_(HELP_BUTTON_TEXTS))
async def help_handler(message: Message, state: FSMContext, user_lang: str):
    """Handles the 'Help' button click."""
    await state.clear()

    from bot.keyboards import get_help_keyboard
    from bot.handlers import sub_bots as _sub_bots_ui
    own = _sub_bots_ui.help_text(user_lang)       # qo'shimcha bot: o'z nomi va o'z xizmatlari bilan
    if own is not None:
        return await message.answer(own, reply_markup=get_help_keyboard(user_lang), parse_mode="HTML",
                                    disable_web_page_preview=True)

    help_text = get_text(user_lang, "help_text")
    await message.answer(
        help_text,
        reply_markup=get_help_keyboard(user_lang),
        parse_mode="Markdown"
    )


OTHER_SERVICES_BUTTON_TEXTS = [
    "🟩 Boshqa professional xizmatlar",
    "🟩 Другие профессиональные услуги",
    "🟩 Other Professional Services",
] + [text for text in label_variants("main_menu.other_services")
     if text not in ("🟩 Boshqa professional xizmatlar", "🟩 Другие профессиональные услуги",
                     "🟩 Other Professional Services")]


@router.message(F.text.in_(OTHER_SERVICES_BUTTON_TEXTS))
async def other_services_handler(message: Message, state: FSMContext, user_lang: str, db: Database):
    await state.clear()
    media_enabled = await db.get_feature_status("media")
    book_translate_enabled = await db.get_feature_status("book_translate")
    from services.thanks_anim import picker
    thanks_url = picker.add_service_url(user_lang) if await picker.offered(db) else ""
    await message.answer(
        get_text(user_lang, "other_services_title"),
        reply_markup=get_other_services_keyboard(
            user_lang,
            media_enabled=media_enabled,
            book_translate_enabled=book_translate_enabled,
            thanks_url=thanks_url,
        )
    )


OS_DOC_TYPES = {
    "diploma_work": "diploma_work",
    "tezis": "tezis",
    "maqola": "maqola",
    "bitiruv_ishi": "bitiruv_ishi",
    "dissertatsiya": "dissertatsiya",
}


@router.callback_query(F.data.startswith("os:"))
async def other_services_callback_handler(callback: CallbackQuery, state: FSMContext, user_lang: str, db: Database, user):
    action = callback.data.split(":", 1)[1]
    await callback.answer()

    if action == "back":
        media_enabled = await db.get_feature_status("media")
        book_translate_enabled = await db.get_feature_status("book_translate")
        await callback.message.delete()
        await callback.message.answer(
            get_text(user_lang, "language_selected"),
            reply_markup=get_main_keyboard(user_lang, media_enabled=media_enabled, book_translate_enabled=book_translate_enabled)
        )
        return

    if action in OS_DOC_TYPES:
        await state.clear()
        doc_type = OS_DOC_TYPES[action]

        channels = await db.get_active_channels()
        if channels:
            channel_service = ChannelService(callback.message.bot)
            is_subscribed = await channel_service.check_user_subscription(user.telegram_id, channels)
            if not is_subscribed:
                from bot.keyboards import get_subscription_check_keyboard
                await callback.message.answer(
                    get_text(user_lang, "subscription_required"),
                    reply_markup=get_subscription_check_keyboard(user_lang, channels)
                )
                return

        await state.update_data(document_type=doc_type, source_step_visited=True)
        await callback.message.answer(
            get_text(user_lang, "select_source"),
            reply_markup=get_source_selection_keyboard(user_lang)
        )
        await state.set_state(DocumentStates.waiting_for_source_selection)
        return

    if action == "pdf_convert":
        await state.clear()
        await state.set_state(None)
        from bot.handlers.converter import handle_pdf_convert_menu
        await handle_pdf_convert_menu(callback.message, state, user_lang, db, user)
        return

    if action == "pptx_to_pdf":
        await state.clear()
        from bot.handlers.pptx_converter import handle_pptx_to_pdf_menu
        await handle_pptx_to_pdf_menu(callback.message, state, user_lang)
        return

    if action == "book_translate":
        await state.clear()
        from bot.handlers.book_translate import handle_book_translate_start
        await handle_book_translate_start(callback.message, state, user_lang, db, user)
        return

    if action == "edit_file":
        await state.clear()
        await state.set_state(DocumentStates.waiting_for_edit_file)
        await callback.message.answer(get_text(user_lang, "edit_file_send_file"))
        return


@router.message(DocumentStates.waiting_for_edit_file, F.document)
async def handle_edit_file_upload(message: Message, state: FSMContext, user_lang: str, db: Database, user):
    """Receive DOCX or PPTX file and open Mini App editor."""
    doc = message.document
    fname = (doc.file_name or "").lower()

    if not (fname.endswith(".docx") or fname.endswith(".pptx")):
        await message.answer(get_text(user_lang, "edit_file_not_supported"))
        return

    try:
        os.makedirs(TEMP_DIR, exist_ok=True)
        ext = ".pptx" if fname.endswith(".pptx") else ".docx"
        local_path = os.path.join(TEMP_DIR, f"edit_upload_{doc.file_id[-12:]}{ext}")
        await message.bot.download(doc, destination=local_path)
    except Exception as e:
        logger.error(f"edit_file download error: {e}")
        await message.answer(get_text(user_lang, "edit_file_error"))
        return

    topic = doc.file_name or "Fayl"
    chat_id = message.chat.id

    kb, token = _make_edit_keyboard(
        file_path=local_path,
        topic=topic,
        doc_lang=user_lang,
        user_lang=user_lang,
        user_id=message.from_user.id,
        chat_id=chat_id,
    )
    try:
        text = await asyncio.to_thread(uz_script.file_text, local_path)
        if uz_script.detect_new_alphabet(text):
            webapp.DOC_TOKENS[token]["script"] = uz_script.LATIN_NEW
            webapp.save_tokens_to_disk()
    except Exception as e:
        logger.warning(f"edit_file: yozuv aniqlanmadi: {e}")

    sent = await message.answer(
        get_text(user_lang, "edit_file_ready"),
        reply_markup=kb,
    )
    _attach_and_schedule(token, sent.message_id)
    await state.clear()


async def generate_mahsus_ishlanma(callback: CallbackQuery, state: FSMContext, db: Database, user_lang: str, user):
    """Generate mahsus ishlanma document"""
    try:
        data = await state.get_data()
        topic = data['topic']
        max_pages = data.get('max_pages', 15)
        author_name = (data.get('author_name') or "")
        doc_lang = data.get('doc_language', user_lang)
        doc_extras = data.get('doc_extras') or []

        specifications = json.dumps({"min_pages": data.get('min_pages', 10), "max_pages": max_pages})
        order_id = await db.create_document_order(
            user_id=user.id,
            document_type="mahsus_ishlanma",
            topic=topic,
            specifications=specifications
        )

        # Number of practical steps based on page range
        if max_pages <= 12:
            step_count = 3
        elif max_pages <= 18:
            step_count = 4
        elif max_pages <= 24:
            step_count = 5
        else:
            step_count = 6

        ai_service = get_ai_service()
        content = await ai_service.generate_mahsus_ishlanma_content(topic, step_count, doc_lang)

        content['language'] = doc_lang
        content['author_name'] = author_name

        doc_service = get_document_service()
        file_path = await doc_service.create_mahsus_ishlanma(topic, content, extras=doc_extras or None)

        if not file_path or not os.path.exists(file_path):
            raise Exception(f"File not created: {file_path}")

        document = FSInputFile(file_path)
        await callback.message.answer_document(
            document=document,
            caption=f"🔬 {topic}",
        )
        _to_store(callback.bot, file_path, topic, "mahsus_ishlanma", author_name)

        await db.update_document_order(order_id, "completed", file_path)
        price = data.get('price', 0)
        await db.update_user_balance(user.telegram_id, -price)
        _safe_remove_file(file_path)

        await callback.message.answer(get_text(user_lang, "document_ready"), reply_markup=get_main_keyboard(user_lang))
        await callback.message.answer(get_text(user_lang, "document_reminder"), parse_mode="Markdown")

        logger.info(f"Mahsus ishlanma generated: {file_path} for user {user.telegram_id}")

    except Exception as e:
        import traceback
        logger.error(f"Error generating mahsus_ishlanma: {e}\n{traceback.format_exc()}")
        await callback.message.answer(
            "❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.\n\nSabab: " + _friendly_error(e),
            reply_markup=get_main_keyboard(user_lang)
        )
        _safe_remove_file(locals().get("file_path"))
        if 'order_id' in locals():
            await db.update_document_order(order_id, "failed")