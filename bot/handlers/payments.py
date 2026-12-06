import logging
from database import web_accounts as _web_accounts
import os
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, ContentType, LabeledPrice, PreCheckoutQuery
from aiogram.fsm.context import FSMContext
from aiogram.filters import StateFilter
from aiogram.exceptions import TelegramBadRequest

from bot.states import PaymentStates
from bot.keyboards import get_payment_amount_keyboard, get_main_keyboard
from bot import checkout
from database.database import Database
from translations import get_text, label_variants
from config import PAYMENT_CARD, PAYMENT_CARD_2, PAYMENT_CARD_OWNER, ADMIN_IDS, STARS_RATE, som_to_stars

router = Router()
logger = logging.getLogger(__name__)


def _started_at() -> str:
    """To'lov summasi tanlangan payt (Toshkent vaqti): chek shundan oldin o'tkazilgan bo'lmasligi kerak."""
    from services.receipts.rules import now_tashkent
    return now_tashkent().isoformat()

_METHOD_TEXT = {
    "uz": ("💳 <b>{amount} so'm</b> — to'lov usulini tanlang:\n", {
        "click": ("⚡ <b>Click</b> — summa to'lov o'tishi bilan hisobingizga avtomatik tushadi.", "⚡ Click orqali"),
        "payme": ("💠 <b>Payme</b> — summa to'lov o'tishi bilan hisobingizga avtomatik tushadi.", "💠 Payme orqali"),
        "uzum": ("🟣 <b>Uzum Bank</b> — ilova ochiladi, summa to'lov o'tishi bilan hisobingizga avtomatik tushadi.",
                 "🟣 Uzum Bank orqali"),
        "card": ("🏦 <b>Karta orqali</b> — kartaga o'tkazib, chekni yuborasiz.", "🏦 Karta orqali")}),
    "ru": ("💳 <b>{amount} сум</b> — выберите способ оплаты:\n", {
        "click": ("⚡ <b>Click</b> — сумма зачислится автоматически сразу после оплаты.", "⚡ Через Click"),
        "payme": ("💠 <b>Payme</b> — сумма зачислится автоматически сразу после оплаты.", "💠 Через Payme"),
        "uzum": ("🟣 <b>Uzum Bank</b> — откроется приложение, сумма зачислится сразу после оплаты.", "🟣 Через Uzum Bank"),
        "card": ("🏦 <b>Картой</b> — переведите на карту и отправьте чек.", "🏦 Картой")}),
    "en": ("💳 <b>{amount} som</b> — choose a payment method:\n", {
        "click": ("⚡ <b>Click</b> — credited automatically right after payment.", "⚡ Pay with Click"),
        "payme": ("💠 <b>Payme</b> — credited automatically right after payment.", "💠 Pay with Payme"),
        "uzum": ("🟣 <b>Uzum Bank</b> — opens the app, credited automatically right after payment.", "🟣 Pay with Uzum Bank"),
        "card": ("🏦 <b>Card transfer</b> — transfer to a card and send the receipt.", "🏦 Card transfer")}),
}


async def _pay_urls(telegram_id: int, amount: int, user_lang: str) -> dict:
    """Ulangan to'lov tizimlari havolalari: {"click": url, "payme": url, "uzum": url}. Bo'sh — darhol karta yo'li."""
    from services import click_pay, payme_pay, uzum_pay

    urls = {}
    for key, service, extra in (("click", click_pay, {}), ("payme", payme_pay, {"lang": user_lang}),
                                ("uzum", uzum_pay, {})):
        if not await service.available():
            continue
        try:
            urls[key] = await service.new_payment(telegram_id, amount, "bot", **extra)
        except Exception as exc:
            logger.warning("%s havolasi yaratilmadi (%s): %s", key, telegram_id, exc)
    return urls


def _method_text(urls: dict, amount: int, user_lang: str) -> str:
    header, lines = _METHOD_TEXT.get(user_lang, _METHOD_TEXT["uz"])
    return "\n".join([header.format(amount=f"{amount:,}")] + [lines[k][0] for k in (*urls, "card")])


def _method_keyboard(urls: dict, amount: int, user_lang: str, icon: bool = True):
    """«Click / Payme / Karta» tugmalari. `CLICK_EMOJI_ID` bo'lsa Click tugmasida ⚡ o'rniga Click ikonkasi."""
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    import config

    lines = _METHOD_TEXT.get(user_lang, _METHOD_TEXT["uz"])[1]
    rows = []
    for key, url in urls.items():
        label = lines[key][1]
        emoji = config.CLICK_EMOJI_ID if icon and key == "click" else ""
        rows.append([InlineKeyboardButton(text=label.replace("⚡", "").strip(), url=url, icon_custom_emoji_id=emoji)
                     if emoji else InlineKeyboardButton(text=label, url=url)])
    rows.append([InlineKeyboardButton(text=lines["card"][1], callback_data=f"pay_by_card:{amount}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _choose_method(message: Message, telegram_id: int, amount: int, state: FSMContext,
                         user_lang: str, edit: bool = False) -> None:
    """Summa tanlangach: Click, Payme va karta tugmalari. Ikkalasi o'chiq bo'lsa darhol karta ko'rsatmasi."""
    urls = await _pay_urls(telegram_id, amount, user_lang)
    if not urls:
        await _show_card(message, state, amount, user_lang, edit=edit)
        return
    await state.clear()
    text = _method_text(urls, amount, user_lang)
    if edit:
        try:
            await message.edit_text(text, parse_mode="HTML", reply_markup=_method_keyboard(urls, amount, user_lang))
            return
        except Exception:
            pass
    try:
        await message.answer(text, parse_mode="HTML", reply_markup=_method_keyboard(urls, amount, user_lang))
    except TelegramBadRequest as exc:
        # Telegram ikonkani rad etdi (bot egasida Premium yo'q yoki ID noto'g'ri) — tugma ikonkasiz.
        logger.warning("Click ikonkasi rad etildi: %s", exc)
        await message.answer(text, parse_mode="HTML", reply_markup=_method_keyboard(urls, amount, user_lang, icon=False))


def _card_text(amount: int, user_lang: str):
    """Karta orqali to'lov ko'rsatmasi: (matn, «chek yuborish», «orqaga»)."""
    # Kartalar shu botniki: qo'shimcha bot o'z kartasi bilan yaratilgan bo'lsa — o'sha karta (config.payment_cards).
    import config as _config
    groups = _config.payment_card_groups()
    _, PAYMENT_CARD_OWNER = _config.payment_cards()
    # Kartalar har xil egalarniki bo'lsa (asosiy + yangi admin) — ega har kartaning ostida, umumiy qator yo'q.
    split = len(groups) > 1
    owner_word = {"uz": "Karta egasi", "ru": "Владелец карты"}.get(user_lang, "Card owner")

    def _cards(word: str) -> str:
        out, n = "", 0
        for group, owner in groups:
            for c in group:
                n += 1
                out += f"🏦 {word} {n}:\n<code>{c[:4]} {c[4:8]} {c[8:12]} {c[12:]}</code>\n"
                out += f"👤 {owner_word}: <b>{owner}</b>\n\n" if split else "\n"
        return out

    if user_lang == "uz":
        return (
            f"💳 <b>To'lov qilish uchun:</b>\n\n"
            f"1️⃣ Quyidagi kartalardan <b>biriga</b> pul o'tkazing:\n\n"
            f"{_cards('Karta')}"
            f"{'' if split else f'👤 Karta egasi: <b>{PAYMENT_CARD_OWNER}</b>{chr(10) * 2}'}"
            f"2️⃣ <b>{amount:,} so'm</b> o'tkazing\n\n"
            f"3️⃣ «📤 To'lov chekini yuborish» tugmasini bosib chekni yuboring\n\n"
            f"⚠️ <b>DIQQAT:</b> Chekni faqat haqiqiy to'lovdan keyin yuboring. "
            f"Soxta chek yuborish taqiqlanadi!"
        ), "📤 To'lov chekini yuborish", "🔙 Orqaga qaytish"
    if user_lang == "ru":
        return (
            f"💳 <b>Для оплаты:</b>\n\n"
            f"1️⃣ Переведите деньги на <b>любую</b> из карт:\n\n"
            f"{_cards('Карта')}"
            f"{'' if split else f'👤 Владелец карты: <b>{PAYMENT_CARD_OWNER}</b>{chr(10) * 2}'}"
            f"2️⃣ Переведите <b>{amount:,} сум</b>\n\n"
            f"3️⃣ Нажмите «📤 Отправить чек» и отправьте чек\n\n"
            f"⚠️ <b>ВНИМАНИЕ:</b> Отправляйте чек только после реального платежа. "
            f"Поддельные чеки запрещены!"
        ), "📤 Отправить чек", "🔙 Назад"
    return (
        f"💳 <b>To pay:</b>\n\n"
        f"1️⃣ Transfer money to <b>any</b> of the cards:\n\n"
        f"{_cards('Card')}"
        f"{'' if split else f'👤 Card owner: <b>{PAYMENT_CARD_OWNER}</b>{chr(10) * 2}'}"
        f"2️⃣ Transfer <b>{amount:,} som</b>\n\n"
        f"3️⃣ Click «📤 Upload receipt» and send the receipt\n\n"
        f"⚠️ <b>WARNING:</b> Send receipt only after real payment. "
        f"Fake receipts are prohibited!"
    ), "📤 Upload receipt", "🔙 Back"


async def _show_card(message: Message, state: FSMContext, amount: int, user_lang: str, edit: bool = False) -> None:
    """Karta rekvizitlari va chek kutish holati (vaqt shu paytdan: chek undan oldin bo'lmasin)."""
    from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

    instructions, upload_button_text, back_button_text = _card_text(amount, user_lang)
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=upload_button_text)],
            [KeyboardButton(text=back_button_text)]
        ],
        resize_keyboard=True
    )
    await state.update_data(payment_amount=amount, payment_started_at=_started_at())
    if edit:
        try:
            await message.edit_text(instructions, parse_mode="HTML")
        except Exception:
            await message.answer(instructions, parse_mode="HTML")
        await message.answer("👇 Quyidagi tugmalardan birini tanlang:", reply_markup=keyboard)
    else:
        await message.answer(instructions, parse_mode="HTML", reply_markup=keyboard)
    await state.set_state(PaymentStates.waiting_for_screenshot)


# Payment menu items in different languages
def _with_variants(texts, key):
    """Qo'lda yozilgan yozuvlarga barcha tillardagi (qozoqcha ham) tugma yozuvini qo'shadi."""
    return list(texts) + [text for text in label_variants(key) if text not in texts]


PAYMENT_TEXTS = _with_variants(["💳 To'lov qilish", "💳 Оплата", "💳 Payment"], "main_menu.payment")
ACCOUNT_TEXTS = _with_variants(["💎 Mening hisobim", "💎 Мой счет", "💎 My Account"], "main_menu.my_account")
REFERRAL_TEXTS = _with_variants(["💰 Pul ishlab topish", "👥 Реферальная программа", "👥 Referral Program"],
                                "main_menu.referral")

@router.message(F.text.in_(PAYMENT_TEXTS))
async def handle_payment_request(message: Message, state: FSMContext, user_lang: str):
    """Handle payment request"""
    await state.clear()  # Clear any active state

    if user_lang == "uz":
        explanation_text = "💳 Sizga kerakli to'lov miqdorini belgilang:"
    elif user_lang == "ru":
        explanation_text = "💳 Укажите необходимую сумму платежа:"
    else:  # en
        explanation_text = "💳 Specify the required payment amount:"

    await message.answer(
        explanation_text,
        reply_markup=get_payment_amount_keyboard(user_lang),
        parse_mode="Markdown"
    )

@router.message(F.text.in_(ACCOUNT_TEXTS))
async def handle_account_info(message: Message, state: FSMContext, db: Database, user_lang: str, user):
    """Show account information"""
    await state.clear()  # Clear any active state
    if not user:
        await message.answer("❌ Сначала выполните команду /start")
        return

    if user_lang == "uz":
        account_text = f"💰 Sizning hisobingiz:\n\n💵 Balans: {user.balance:,} so'm"
    elif user_lang == "ru":
        account_text = f"💰 Ваш счет:\n\n💵 Баланс: {user.balance:,} сум"
    else:  # en
        account_text = f"💰 Your Account:\n\n💵 Balance: {user.balance:,} som"

    await message.answer(
        account_text,
        reply_markup=get_main_keyboard(user_lang)
    )

@router.callback_query(F.data.regexp(r"^pay_\d+$"))
async def handle_payment_amount_selection(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Summa tanlandi: to'lov usuli (Click / Payme / karta)."""
    try:
        await callback.answer()
    except Exception:
        pass

    try:
        amount = int(callback.data.split("_")[1])
        await _choose_method(callback.message, callback.from_user.id, amount, state, user_lang, edit=True)
    except Exception as e:
        logger.error(f"handle_payment_amount_selection error: {e}", exc_info=True)


@router.callback_query(F.data.regexp(r"^pay_by_card:\d+$"))
async def handle_pay_by_card(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """«Karta orqali» tanlandi: rekvizitlar va chek kutish."""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        amount = int(callback.data.split(":")[1])
        await _show_card(callback.message, state, amount, user_lang, edit=True)
    except Exception as e:
        logger.error(f"handle_pay_by_card error: {e}", exc_info=True)


@router.callback_query(F.data == "pay_custom")
async def handle_custom_amount_request(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Ask user to type any custom payment amount"""
    try:
        await callback.answer()
    except Exception:
        pass

    try:
        if user_lang == "uz":
            text = (
                "✏️ Istalgan to'lov summasini yozing:\n\n"
                "Masalan: <code>35000</code>\n\n"
                "⚠️ Faqat raqam kiriting (so'm)."
            )
            cancel_text = "🔙 Bekor qilish"
        elif user_lang == "ru":
            text = (
                "✏️ Введите любую сумму платежа:\n\n"
                "Например: <code>35000</code>\n\n"
                "⚠️ Введите только число (в сумах)."
            )
            cancel_text = "🔙 Отмена"
        else:
            text = (
                "✏️ Enter any payment amount:\n\n"
                "For example: <code>35000</code>\n\n"
                "⚠️ Numbers only (in som)."
            )
            cancel_text = "🔙 Cancel"

        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=cancel_text, callback_data="pay_custom_cancel")]
        ])

        try:
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
        except Exception:
            await callback.message.answer(text, parse_mode="HTML", reply_markup=kb)

        await state.set_state(PaymentStates.waiting_for_custom_amount)

    except Exception as e:
        logger.error(f"handle_custom_amount_request error: {e}", exc_info=True)


@router.callback_query(F.data == "pay_custom_cancel")
async def handle_custom_amount_cancel(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Cancel custom amount and go back to amount selection"""
    try:
        await callback.answer()
    except Exception:
        pass

    try:
        await state.clear()
        if user_lang == "uz":
            text = "💳 Sizga kerakli to'lov miqdorini belgilang:"
        elif user_lang == "ru":
            text = "💳 Укажите необходимую сумму платежа:"
        else:
            text = "💳 Specify the required payment amount:"
        try:
            await callback.message.edit_text(text, reply_markup=get_payment_amount_keyboard(user_lang))
        except Exception:
            await callback.message.answer(text, reply_markup=get_payment_amount_keyboard(user_lang))
    except Exception as e:
        logger.error(f"handle_custom_amount_cancel error: {e}", exc_info=True)


@router.message(PaymentStates.waiting_for_custom_amount, F.text)
async def handle_custom_amount_input(callback_message: Message, state: FSMContext, user_lang: str):
    """Validate custom amount and proceed to payment method choice"""
    raw = (callback_message.text or "").strip().replace(" ", "").replace(",", "").replace(".", "")
    if not raw.isdigit():
        if user_lang == "uz":
            await callback_message.answer("❌ Iltimos, faqat raqam kiriting. Masalan: <code>35000</code>", parse_mode="HTML")
        elif user_lang == "ru":
            await callback_message.answer("❌ Пожалуйста, введите только число. Например: <code>35000</code>", parse_mode="HTML")
        else:
            await callback_message.answer("❌ Please enter numbers only. Example: <code>35000</code>", parse_mode="HTML")
        return

    amount = int(raw)
    if amount < 1000:
        if user_lang == "uz":
            await callback_message.answer("❌ Minimal to'lov miqdori 1,000 so'm.")
        elif user_lang == "ru":
            await callback_message.answer("❌ Минимальная сумма платежа — 1 000 сум.")
        else:
            await callback_message.answer("❌ Minimum payment amount is 1,000 som.")
        return

    await _choose_method(callback_message, callback_message.from_user.id, amount, state, user_lang)


@router.callback_query(F.data.regexp(r"^rcpt_resend:\d+:\d+$"))
async def handle_receipt_resend(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """«Chekni qayta yuborish» tugmasi: chek kutish holatiga qaytaradi (summa va vaqt tugmadan tiklanadi)."""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        from datetime import datetime
        from services.receipts import texts as receipt_texts
        from services.receipts.rules import TASHKENT
        _, amount, epoch = callback.data.split(":")
        started = datetime.fromtimestamp(int(epoch), TASHKENT).replace(tzinfo=None)
        await state.set_state(PaymentStates.waiting_for_screenshot)
        await state.update_data(payment_amount=int(amount), payment_started_at=started.isoformat())
        await callback.message.answer(receipt_texts.user_text(user_lang, "resend_prompt"))
    except Exception as e:
        logger.error(f"handle_receipt_resend error: {e}", exc_info=True)


_UPLOAD_BUTTONS = {"📤 To'lov chekini yuborish", "📤 Отправить чек", "📤 Upload receipt"}
_BACK_BUTTONS = {"🔙 Orqaga qaytish", "🔙 Назад", "🔙 Back"}


@router.message(PaymentStates.waiting_for_screenshot, F.text.in_(_UPLOAD_BUTTONS))
async def handle_upload_button(message: Message, state: FSMContext, user_lang: str):
    """«To'lov chekini yuborish» tugmasi: bot o'zi chiqargan tugmani tanimay qolmasin — chek so'raladi."""
    from services.receipts import texts as receipt_texts
    await message.answer(receipt_texts.user_text(user_lang, "resend_prompt"))


@router.message(PaymentStates.waiting_for_screenshot, F.text.in_(_BACK_BUTTONS))
async def handle_back_button(message: Message, state: FSMContext, user_lang: str):
    """«Orqaga» tugmasi: to'lov bekor qilinadi, asosiy menyu va summa tanlash qaytadi."""
    await state.clear()
    await message.answer("↩️", reply_markup=get_main_keyboard(user_lang))
    if user_lang == "uz":
        text = "💳 To'lov miqdorini tanlang:"
    elif user_lang == "ru":
        text = "💳 Выберите сумму платежа:"
    else:
        text = "💳 Select payment amount:"
    await message.answer(text, reply_markup=get_payment_amount_keyboard(user_lang))


_ALBUMS: dict = {}


def _first_of_album(group_id: str) -> bool:
    """Albomning birinchi rasmimi (mijozga bir marta javob beriladi, qolgan rasmlar jim o'tkaziladi)."""
    import time
    now = time.time()
    for key in [k for k, t in _ALBUMS.items() if now - t > 600]:
        _ALBUMS.pop(key, None)
    if group_id in _ALBUMS:
        return False
    _ALBUMS[group_id] = now
    return True


@router.message(PaymentStates.waiting_for_screenshot, F.content_type.in_([ContentType.PHOTO, ContentType.DOCUMENT]))
async def handle_payment_screenshot(message: Message, state: FSMContext, db: Database, user_lang: str, user=None):
    """Handle payment screenshot"""
    skip_state_clear = False
    try:
        # Get user from database if not provided by middleware
        if not user:
            user = await db.get_user(message.from_user.id)
            if not user:
                if user_lang == "uz":
                    error_text = "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring."
                elif user_lang == "ru":
                    error_text = "❌ Произошла ошибка. Пожалуйста, выполните команду /start."
                else:
                    error_text = "❌ Error occurred. Please execute /start command."

                await message.answer(error_text, reply_markup=get_main_keyboard(user_lang))
                await state.clear()
                return

        # Get payment amount and source from state
        data = await state.get_data()
        amount = data.get('payment_amount')
        source = data.get('payment_source', "")  # Get source if from help section

        if not amount:
            if user_lang == "uz":
                error_text = "❌ To'lov miqdori topilmadi. Iltimos, qaytadan boshlang."
            elif user_lang == "ru":
                error_text = "❌ Сумма платежа не найдена. Пожалуйста, начните заново."
            else:
                error_text = "❌ Payment amount not found. Please start again."

            await message.answer(error_text, reply_markup=get_main_keyboard(user_lang))
            await state.clear()
            return

        # Faqat BITTA rasm yoki PDF, 5 MB gacha: albom (bir nechta rasm), PPTX, APK, og'ir fayl qabul qilinmaydi.
        # Mijoz shu holatda qoladi — to'g'ri chekni darhol qayta yuborishi mumkin.
        from services.receipts import accept as receipt_accept, texts as receipt_texts
        from services.receipts.flow import _lang as receipt_lang
        album = getattr(message, "media_group_id", None)
        if album:
            skip_state_clear = True
            if _first_of_album(album):
                await message.answer(receipt_texts.user_text(receipt_lang(user_lang), "album"))
            return
        if message.photo:
            file_id = message.photo[-1].file_id
            name, mime, size = "photo.jpg", "image/jpeg", getattr(message.photo[-1], "file_size", None)
        else:
            file_id = message.document.file_id
            doc = message.document
            name, mime, size = (getattr(doc, "file_name", "") or "", getattr(doc, "mime_type", "") or "",
                                getattr(doc, "file_size", None))
        problem = receipt_accept.problem(name, mime, size)
        if problem:
            skip_state_clear = True
            await message.answer(receipt_texts.user_text(receipt_lang(user_lang), problem, limit=receipt_accept.MAX_MB,
                                                         size=round((size or 0) / 1048576, 1)))
            return

        # Bir chek — bir marta (AI'siz, faqat faylning o'zi bo'yicha, shu mijozning o'z cheklari orasida): adminga
        # yetib borgan chekni qayta yuborsa, adminga bormaydi — mijozga «tasdiqlanishini kuting» deyiladi.
        from services.receipts import flow as receipt_flow, once as receipt_once, texts as receipt_texts
        file_bytes, file_uid = b"", receipt_flow._uid_of(message)
        try:
            file_bytes = await receipt_flow._download(message.bot, file_id)
            seen = await receipt_once.find(user.telegram_id, file_bytes, file_uid)
        except Exception as exc:
            logger.warning("Chek takrorini tekshirib bo'lmadi (%s): %s", user.telegram_id, exc)
            seen = None
        if seen:
            await message.answer(receipt_texts.user_text(receipt_flow._lang(user_lang),
                                                         receipt_once.reply_key(seen["status"])),
                                 reply_markup=get_main_keyboard(user_lang))
            logger.info("Takror chek adminga yuborilmadi: mijoz %s, to'lov %s (%s)", user.telegram_id,
                        seen["payment_id"], seen["status"])
            return

        # Click/Payme/Uzum orqali shu summa yaqinda avtomatik qabul qilingan bo'lsa — bu o'sha to'lovning cheki:
        # adminga bormaydi (pul ikki marta qo'shilmasin). Mijoz holatda qoladi: alohida karta o'tkazmasi bo'lsa,
        # chekni yana yuboradi va u ogohlantirish bilan adminga boradi.
        from services.receipts import auto_paid
        paid = await auto_paid.match(user.telegram_id, amount)
        if paid:
            skip_state_clear = True
            await message.answer(auto_paid.user_reply(receipt_flow._lang(user_lang), paid))
            logger.info("Chek adminga yuborilmadi: mijoz %s, summa %s %s orqali avtomatik qabul qilingan (to'lov %s)",
                        user.telegram_id, amount, paid["source"], paid["payment_id"])
            return

        # AI chekni o'qiydi va tekshiradi: ishonchli cheklar avtomatik tasdiqlanadi, qolganlari
        # (eski, takroriy, shubhali) o'qilgan ma'lumoti bilan adminga boradi. AI ishlamasa —
        # quyidagi avvalgi qo'lda tekshiruvga o'tiladi.
        outcome = await receipt_flow.process(message, data, db, user, user_lang, source,
                                             keyboard=get_main_keyboard(user_lang))
        if outcome is not None:
            if file_bytes and outcome.payment_id:
                await receipt_once.remember(user.telegram_id, file_bytes, file_uid, outcome.payment_id)
            if not outcome.clear_state:
                skip_state_clear = True
            return

        # Create payment record with source
        payment_id = await db.create_payment(user.id, amount, file_id, source)
        if payment_id and file_bytes:
            await receipt_once.remember(user.telegram_id, file_bytes, file_uid, payment_id)

        if not payment_id:
            if user_lang == "uz":
                error_text = "❌ To'lovni saqlashda xatolik. Iltimos, qayta urinib ko'ring."
            elif user_lang == "ru":
                error_text = "❌ Ошибка при сохранении платежа. Пожалуйста, попробуйте снова."
            else:
                error_text = "❌ Error saving payment. Please try again."

            await message.answer(error_text, reply_markup=get_main_keyboard(user_lang))
            await state.clear()
            return

        # Check time and add reminder
        from datetime import datetime
        now = datetime.now()
        current_hour = now.hour
        is_daytime = 7 <= current_hour < 22

        # Notify user
        success_msg = get_text(user_lang, "payment_sent_to_admin")
        if is_daytime:
            success_msg += f"\n\n{get_text(user_lang, 'payment_reminder_daytime')}"
        else:
            success_msg += f"\n\n{get_text(user_lang, 'payment_reminder_nighttime')}"

        await message.answer(
            success_msg,
            reply_markup=get_main_keyboard(user_lang),
            parse_mode="Markdown"
        )

        # Notify admins with source info
        await notify_admins_about_payment(message.bot, user, amount, message.message_id, payment_id, source)

        logger.info(f"Payment {payment_id} created successfully for user {user.telegram_id}, amount {amount}, source: {source}")

    except Exception as e:
        logger.error(f"Error processing payment screenshot for user {message.from_user.id}: {e}", exc_info=True)

        if user_lang == "uz":
            error_text = "❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini bajaring va qayta urinib ko'ring."
        elif user_lang == "ru":
            error_text = "❌ Произошла ошибка. Пожалуйста, выполните /start и попробуйте снова."
        else:
            error_text = "❌ Error occurred. Please execute /start and try again."

        await message.answer(error_text, reply_markup=get_main_keyboard(user_lang))

    finally:
        if not skip_state_clear:
            await state.clear()

@router.message(PaymentStates.waiting_for_screenshot, ~F.text)
async def payment_wrong_content(message: Message, user_lang: str):
    """Chek kutilmoqda, lekin video, ovozli xabar, stiker, GIF va h.k. keldi — qabul qilinmaydi, holat saqlanadi."""
    from services.receipts import accept as receipt_accept, texts as receipt_texts
    from services.receipts.flow import _lang as receipt_lang
    if message.media_group_id and not _first_of_album(message.media_group_id):
        return
    await message.answer(receipt_texts.user_text(receipt_lang(user_lang), "bad_file", limit=receipt_accept.MAX_MB))


async def notify_admins_about_payment(bot, user, amount, message_id, payment_id, source=""):
    """Notify admins about new payment"""
    from bot.keyboards import get_payment_review_keyboard

    user_link = await _web_accounts.admin_label(user)

    # Add source info if present
    source_text = ""
    if source == "help":
        source_text = "\n📍 Manba: 📞 Yordam bo'limi orqali"

    for admin_id in ADMIN_IDS:
        try:
            # First, forward the screenshot
            await bot.copy_message(
                chat_id=admin_id,
                from_chat_id=user.telegram_id,
                message_id=message_id
            )

            # Then send payment info with buttons below the image
            text = (
                f"🧾 Yangi to'lov:\n"
                f"👤 Foydalanuvchi: {user_link}\n"
                f"💵 Summasi: {amount:,} so'm\n"
                f"📅 To'lov ID: {payment_id}{source_text}\n\n"
                f"⬆️ Yuqoridagi chekni tekshiring va to'lovni tasdiqlang:"
            )

            sent = await bot.send_message(
                admin_id,
                text,
                reply_markup=get_payment_review_keyboard(payment_id)
            )
            # Qaror chiqqach tugmalar HAMMA admindan olinishi uchun bu
            # xabarning manzili eslab qolinadi.
            from database.database import Database

            await Database.add_payment_admin_message(
                payment_id, sent.chat.id, sent.message_id, text=text)

        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")

@router.callback_query(F.data == "show_referral")
async def handle_referral_callback(callback: CallbackQuery, db: Database, user_lang: str, user):
    """Show referral information from payment menu"""
    if not user:
        await callback.answer("❌ Avval /start buyrug'ini bajaring", show_alert=True)
        return

    try:
        # Ensure user has referral code
        if not user.referral_code:
            logger.error(f"User {user.telegram_id} has no referral code after get_user")
            await callback.answer("❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini qayta bajaring.", show_alert=True)
            return

        # Get bot username for referral link
        bot_info = await callback.bot.get_me()
        bot_username = bot_info.username

        # Create referral link
        referral_link = f"https://t.me/{bot_username}?start=ref_{user.referral_code}"

        # Edit message with referral info (no statistics)
        await callback.message.edit_text(
            get_text(user_lang, "referral_info", referral_link=referral_link),
            parse_mode="Markdown"
        )
        await callback.answer()

    except Exception as e:
        logger.error(f"Error showing referral info: {e}")
        await callback.answer("❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.", show_alert=True)

@router.message(StateFilter(None), F.text.in_(REFERRAL_TEXTS))
async def handle_referral_request(message: Message, db: Database, user_lang: str, user):
    """Show referral information from main menu"""
    if not user:
        await message.answer("❌ Avval /start buyrug'ini bajaring")
        return

    try:
        # Ensure user has referral code
        if not user.referral_code:
            logger.error(f"User {user.telegram_id} has no referral code after get_user")
            await message.answer("❌ Xatolik yuz berdi. Iltimos, /start buyrug'ini qayta bajaring.", reply_markup=get_main_keyboard(user_lang))
            return

        # Get bot username for referral link
        bot_info = await message.bot.get_me()
        bot_username = bot_info.username

        # Create referral link
        referral_link = f"https://t.me/{bot_username}?start=ref_{user.referral_code}"

        # Send message with referral info (no statistics)
        await message.answer(
            get_text(user_lang, "referral_info", referral_link=referral_link),
            reply_markup=get_main_keyboard(user_lang),
            parse_mode="Markdown"
        )

    except Exception as e:
        logger.error(f"Error showing referral info: {e}")
        await message.answer("❌ Xatolik yuz berdi. Iltimos, qayta urinib ko'ring.", reply_markup=get_main_keyboard(user_lang))


# ─── Telegram Stars payment handlers ───────────────────────────────────────────

@router.callback_query(F.data == "pay_card_start")
async def handle_card_payment_start(callback: CallbackQuery, state: FSMContext, user_lang: str):
    """Redirect to card payment flow"""
    try:
        await callback.answer()
    except Exception:
        pass
    try:
        data = await state.get_data()
        temp_path = data.get("local_path")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
    except Exception:
        pass
    try:
        await state.clear()
        if user_lang == "uz":
            text = "💳 To'lov miqdorini tanlang:"
        elif user_lang == "ru":
            text = "💳 Выберите сумму платежа:"
        else:
            text = "💳 Select payment amount:"
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.message.answer(text, reply_markup=get_payment_amount_keyboard(user_lang))
    except Exception as e:
        logger.error(f"handle_card_payment_start error: {e}", exc_info=True)


@router.callback_query(F.data.startswith("pay_stars_"))
async def handle_stars_invoice(callback: CallbackQuery, user_lang: str):
    """Send a Telegram Stars invoice to the user"""
    try:
        parts = callback.data.split("_")
        price_stars = int(parts[2])
        price_som = int(parts[3])

        title = get_text(user_lang, "stars_invoice_title")
        description = get_text(user_lang, "stars_invoice_description", stars=price_stars, som=price_som)

        await callback.message.answer_invoice(
            title=title,
            description=description,
            payload=f"topup_{price_stars}_{price_som}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=title, amount=price_stars)],
        )
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer()
    except Exception as e:
        logger.error(f"Stars invoice error: {e}")
        await callback.answer("❌ Xatolik yuz berdi", show_alert=True)


@router.pre_checkout_query()
async def pre_checkout_handler(query: PreCheckoutQuery):
    """Answer pre-checkout query — must be answered within 10 seconds"""
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, db: Database, user_lang: str):
    """Handle successful Stars payment — credit balance"""
    try:
        payment = message.successful_payment
        # Xizmat uchun qilingan to'lovni o'z handleri qabul qiladi; bu yerda
        # balansga yozib yuborilsa, mijoz to'lagan xizmatni olmay qolardi.
        if checkout.is_service_payload(payment.invoice_payload):
            # Xizmat ishlovchisi to'lovni olmadi (ilgari shu yerda jim qaytilib, Stars yo'qolardi) — balansga.
            await checkout.stars_to_balance(message, db, user_lang)
            return
        stars = payment.total_amount
        som_amount = stars * STARS_RATE

        await db.update_user_balance(message.from_user.id, som_amount)

        await message.answer(
            get_text(user_lang, "stars_payment_success", stars=stars, amount=som_amount),
            reply_markup=get_main_keyboard(user_lang),
        )
        logger.info(f"Stars payment: user={message.from_user.id}, stars={stars}, som={som_amount}")

        # Balansni to'ldirish kutayotgan buyurtma uchun bo'lgan bo'lishi
        # mumkin — mijoz tugma qidirib o'tirmasin.
        try:
            fresh = await db.get_user(message.from_user.id)
            await checkout.offer_continue(
                message.bot, message.from_user.id,
                (fresh.balance if fresh else 0) or 0, user_lang)
        except Exception as nudge_err:
            logger.warning(f"Buyurtma eslatmasi yuborilmadi: {nudge_err}")
    except Exception as e:
        logger.error(f"successful_payment handler error: {e}")