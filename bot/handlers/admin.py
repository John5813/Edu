import asyncio
from database import web_accounts as _web_accounts
import html as _html
import logging
import re
from datetime import datetime, timedelta
from typing import Optional
from aiogram import Router, F, Dispatcher
from aiogram.types import Message, CallbackQuery, Update
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command, StateFilter
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

from bot.states import AdminStates
from bot import ad_buttons
from services import reengage
from bot.keyboards import (
    get_admin_keyboard,
    get_admin_statistics_keyboard,
    get_payment_review_keyboard,
    get_channel_management_keyboard,
    get_channels_list_keyboard,
    get_promocode_keyboard,
    get_broadcast_target_keyboard,
    get_broadcast_buttons_keyboard,
    get_broadcast_button_type_keyboard,
    get_broadcast_sections_keyboard,
    get_main_keyboard,
    get_feature_management_keyboard,
    get_client_action_keyboard,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from database.database import Database
from services.channel_service import ChannelService
from translations import get_text, kazakh_scope
from config import ADMIN_IDS
import string
import random

router = Router()
logger = logging.getLogger(__name__)


async def _nudge_pending_order(bot, db, telegram_id: int) -> None:
    """Balans to'lgach kutayotgan buyurtmani mijozga eslatadi.

    Mijoz balansni to'ldirgach «Qayta tekshirish» tugmasini qidirib
    o'tirmasligi kerak. To'lovni tasdiqlash oqimini buzmasligi uchun bu
    yerda hech qanday xato ko'tarilmaydi.
    """
    try:
        from bot import checkout as pay

        fresh = await db.get_user(telegram_id)
        if not fresh:
            return
        await pay.offer_continue(bot, telegram_id, fresh.balance or 0,
                                 fresh.language or "uz")
    except Exception as exc:
        logger.warning(f"Buyurtma eslatmasi yuborilmadi ({telegram_id}): {exc}")

def _site_quiet() -> bool:
    """Sayt rejimi: mijozga botda to'lov, summa va bonus haqida yozilmaydi (natija saytda ko'rinadi)."""
    from services import site_mode
    return site_mode.active()


def _user_bot(bot):
    """Mijozga yoziladigan bot: tugma alohida admin-botdan bosilgan bo'lsa ham — asosiy bot."""
    from services import admin_bot
    return admin_bot.user_bot(bot)


def is_admin(user_id: int) -> bool:
    """Check if user is admin"""
    return user_id in ADMIN_IDS

def _custom_emoji_ids(message) -> list:
    """Xabardagi maxsus emoji ID lari (tartib bilan, takrorsiz)."""
    if message is None:
        return []
    ids = []
    for entity in (message.entities or []) + (message.caption_entities or []):
        if entity.type == "custom_emoji" and entity.custom_emoji_id and entity.custom_emoji_id not in ids:
            ids.append(entity.custom_emoji_id)
    return ids


@router.message(Command("emojiid"))
async def handle_emoji_id(message: Message):
    """Maxsus emoji ID si: «/emojiid <emoji>» yoki emojili xabarga javob. Click tugmasi ikonkasi uchun."""
    if not is_admin(message.from_user.id):
        return
    ids = _custom_emoji_ids(message) or _custom_emoji_ids(message.reply_to_message)
    if not ids:
        await message.answer(
            "Maxsus (premium) emoji topilmadi.\n\n"
            "Yuboring: <code>/emojiid</code> va yoniga Click emojisini qo'ying "
            "(yoki emojili xabarga javob qilib <code>/emojiid</code> yozing).", parse_mode="HTML")
        return
    lines = [f"<code>{emoji_id}</code>" for emoji_id in ids]
    await message.answer(
        "Emoji ID:\n" + "\n".join(lines) + "\n\nServerda .env ga:\n"
        f"<code>echo 'CLICK_EMOJI_ID={ids[0]}' &gt;&gt; .env</code>", parse_mode="HTML")


@router.message(Command("global"))
async def handle_global3d(message: Message):
    """Chet elliklar oynasi (/3d) sozlamalari buyruq bilan: «/global narx 1», «/global visa 4278…, 4231…» va h.k.
    Tugmali panel — /admin2 (bot/handlers/global3d_admin.py)."""
    if not is_admin(message.from_user.id):
        return
    import services.global3d as g3d
    from bot.handlers import global3d_admin as panel

    parts = (message.text or "").split(maxsplit=2)
    if len(parts) >= 3 and parts[1].lower() in panel.KEYS:
        error = await panel.apply(parts[1], parts[2])
        if error:
            await message.answer(f"❌ {error}")
            return
    await g3d.load_settings()
    await message.answer(panel.status_text() + "\n\nTugmali panel: /admin2", parse_mode="HTML",
                         disable_web_page_preview=True)


async def notify_admins_about_payment(bot, user, amount, message_id, payment_id, source=""):
    """Notify admins about new payment"""
    from bot.keyboards import get_payment_review_keyboard

    user_link = await _web_accounts.admin_label(user)

    # Add source indicator if payment is from help section
    source_label = "📞 Yordam bo'limi orqali" if source == "help" else ""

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
                f"📅 To'lov ID: {payment_id}\n"
            )

            if source_label:
                text += f"📍 Manba: {source_label}\n"

            text += "\n⬆️ Yuqoridagi chekni tekshiring va to'lovni tasdiqlang:"

            sent = await bot.send_message(
                admin_id,
                text,
                reply_markup=get_payment_review_keyboard(payment_id)
            )
            await Database.add_payment_admin_message(
                payment_id, sent.chat.id, sent.message_id, text=text)

        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")

def payment_verdict_line(approved: bool, admin_name: str, amount: int,
                         adjusted: bool = False) -> str:
    """Kartochka ostiga yoziladigan qaror satri."""
    name = str(admin_name or "").strip()
    # Username bo'lsa "@" bilan, ism-familiya bo'lsa o'z holicha yoziladi.
    if not name:
        who = "Admin"
    elif name.startswith("@") or " " in name:
        who = name
    else:
        who = f"@{name}"
    if approved:
        line = f"✅ {who} tasdiqladi — {amount:,} so'm"
        if adjusted:
            line += " (summa o'zgartirildi)"
    else:
        line = f"❌ {who} rad etdi"
    return f"{line}\n⏰ {datetime.now().strftime('%d.%m.%Y %H:%M')}"


async def close_payment_buttons(bot, payment_id: int, verdict: str = "",
                                keep: tuple = ()) -> set:
    """To'lov kartochkasini HAMMA adminda yopadi va qarorni yozib qo'yadi.

    Ilgari faqat qaror qilgan adminning xabari tahrirlanardi: qolgan
    adminlarda "Tasdiqlash / Rad etish" tugmalari osilib qolar, ular
    faqat pastdan kelgan alohida xabardan bilib olardi. Tugmani bosgan
    ikkinchi admin esa "bu to'lov allaqachon approved holatida" degan
    javob olardi.

    Endi har kartochkaning tugmalari olinadi va ostiga kim qaror
    qilgani yoziladi. Telegram xabarni "qo'shib qo'yish" imkonini
    bermaydi, shuning uchun xabar matni yuborilganda saqlab qo'yiladi va
    shu matnga qaror satri qo'shilib, butunicha qaytadan yoziladi.

    `keep` — tegilmaydigan xabar (qaror qilgan adminniki: uning matni
    chaqiruvchida allaqachon to'liq almashtirilgan).

    Qaytaradi: kartochkasi yangilangan adminlarning chat raqamlari.
    """
    try:
        entries = await Database.get_payment_admin_messages(payment_id)
    except Exception as e:
        logger.error(f"To'lov xabarlari ro'yxati o'qilmadi ({payment_id}): {e}")
        return set()

    updated = set()
    for entry in entries:
        chat_id, message_id = entry["chat"], entry["msg"]
        if keep and (chat_id, message_id) == tuple(keep):
            updated.add(chat_id)     # bu adminga qo'shimcha xabar kerak emas
            continue
        body = (entry.get("text") or "").strip()
        try:
            if body and verdict:
                text = f"{body}\n\n{verdict}"
                if entry.get("caption"):
                    await bot.edit_message_caption(
                        chat_id=chat_id, message_id=message_id,
                        caption=text, reply_markup=None)
                else:
                    await bot.edit_message_text(
                        chat_id=chat_id, message_id=message_id,
                        text=text, reply_markup=None, parse_mode=None)
            else:
                # Eski yozuv: matni saqlanmagan, faqat tugmalar olinadi.
                await bot.edit_message_reply_markup(
                    chat_id=chat_id, message_id=message_id, reply_markup=None)
            updated.add(chat_id)
        except Exception as e:
            # Xabar o'chirilgan yoki allaqachon tahrirlangan bo'lishi
            # mumkin — bu oddiy hol, qaror qabul qilishni to'xtatmaydi.
            logger.debug(f"To'lov kartochkasi yangilanmadi ({chat_id}/{message_id}): {e}")
    return updated


async def notify_other_admins_about_payment_action(bot, payment_id, action,
                                                   admin_name, amount,
                                                   skip: set = ()):
    """Qaror haqida adminlarga xabar beradi.

    `skip` — kartochkasi allaqachon yangilangan adminlar. Ularga alohida
    xabar yuborilmaydi: qaror o'sha to'lov kartochkasining o'zida
    yozilgan, ikkinchi bor eslatish faqat chatni to'ldiradi.
    """
    notification_text = (
        f"⚠️ To'lov harakati:\n"
        f"🆔 To'lov #{payment_id} {action}\n"
        f"💵 Summa: {amount:,} so'm\n"
        f"👤 Admin: {admin_name}\n"
        f"⏰ {datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )

    for admin_id in ADMIN_IDS:
        if admin_id in (skip or ()):
            continue
        try:
            await bot.send_message(admin_id, notification_text)
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id} about payment action: {e}")

@router.message(F.text == "📁 Namunalar boshqaruvi")
async def handle_samples_management_admin(message: Message):
    """Handle samples management button for admin"""
    if not is_admin(message.from_user.id):
        return
    
    from bot.keyboards import get_sample_management_keyboard
    await message.answer(
        "📁 Namunalar boshqaruvi\n\nTanlang:",
        reply_markup=get_sample_management_keyboard()
    )

@router.callback_query(F.data == "add_sample")
async def add_sample_start(callback: CallbackQuery, state: FSMContext):
    """Start adding sample process"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "📎 Namuna faylini yuboring (hujjat, rasm yoki video):",
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_sample_file)

@router.message(AdminStates.waiting_for_sample_file, F.document | F.photo | F.video)
async def handle_sample_file(message: Message, state: FSMContext):
    """Handle sample file upload"""
    try:
        if message.document:
            file_id = message.document.file_id
            file_type = 'document'
        elif message.photo:
            file_id = message.photo[-1].file_id
            file_type = 'photo'
        elif message.video:
            file_id = message.video.file_id
            file_type = 'video'
        else:
            await message.answer("❌ Noto'g'ri fayl turi.")
            return

        await state.update_data(file_id=file_id, file_type=file_type)
        await message.answer("📝 Namuna nomini kiriting:")
        await state.set_state(AdminStates.waiting_for_sample_title)

    except Exception as e:
        logger.error(f"Error handling sample file: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")
        await state.clear()

@router.message(F.text == "💳 To'lovlar")
async def handle_orders_request(message: Message, db: Database):
    """Handle orders/payments request"""
    if not is_admin(message.from_user.id):
        return

    pending_payments = await db.get_pending_payments()

    if not pending_payments:
        await message.answer("📋 Kutilayotgan to'lovlar yo'q.")
        return

    await message.answer(f"📋 {len(pending_payments)} ta kutilayotgan to'lov mavjud.")

    for payment in pending_payments[:5]:  # Show first 5 payments
        user = await db.get_user_by_id(payment.user_id)
        user_link = await _web_accounts.admin_label(user)

        # Handle both datetime and string formats
        if isinstance(payment.created_at, str):
            date_str = payment.created_at[:16].replace('T', ' ') if 'T' in payment.created_at else payment.created_at[:16]
        else:
            date_str = payment.created_at.strftime('%d.%m.%Y %H:%M')

        text = (
            f"🧾 To'lov #{payment.id}\n"
            f"👤 Foydalanuvchi: {user_link}\n"
            f"💵 Summasi: {payment.amount:,} so'm\n"
            f"📅 Sana: {date_str}"
        )

        # Send screenshot first if available
        sent = None
        if payment.screenshot_file_id:
            try:
                sent = await message.answer_photo(
                    photo=payment.screenshot_file_id,
                    caption=text,
                    reply_markup=get_payment_review_keyboard(payment.id)
                )
            except Exception as e:
                logger.error(f"Error sending payment screenshot: {e}")
                sent = await message.answer(
                    text,
                    reply_markup=get_payment_review_keyboard(payment.id)
                )
        else:
            sent = await message.answer(
                text,
                reply_markup=get_payment_review_keyboard(payment.id)
            )
        # Ro'yxatdan ochilgan kartochkada ham tugma bor — qaror chiqqach
        # u ham yopilishi kerak. Rasm bo'lsa matn izoh (caption) bo'ladi.
        if sent is not None:
            await db.add_payment_admin_message(
                payment.id, sent.chat.id, sent.message_id, text=text,
                caption=bool(getattr(sent, "photo", None)))

@router.callback_query(F.data.startswith("adjust_amount_"))
async def adjust_payment_amount(callback: CallbackQuery, state: FSMContext, db: Database):
    """Ask admin to type the new amount manually"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[2])

    try:
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await callback.answer("❌ To'lov topilmadi.")
            return

        if payment.status != "pending":
            await callback.answer(f"❌ Bu to'lov allaqachon {payment.status} holatida.")
            return

        # Remove buttons from original payment message
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass

        cancel_kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"cancel_amount_input_{payment_id}")
        ]])
        sent = await callback.message.answer(
            f"💵 Yangi summani kiriting (so'mda):\n\n"
            f"Hozirgi summa: {payment.amount:,} so'm\n\n"
            f"Faqat raqam yuboring. Masalan: 25000",
            reply_markup=cancel_kb,
        )
        await state.update_data(
            adj_payment_id=payment_id,
            adj_message_id=sent.message_id,
            adj_chat_id=sent.chat.id,
            adj_orig_msg_id=callback.message.message_id,
            adj_orig_chat_id=callback.message.chat.id,
        )
        await state.set_state(AdminStates.waiting_for_payment_amount)
        await callback.answer()

    except Exception as e:
        logger.error(f"Error starting amount adjustment: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")


def _fmt_date(created_at) -> str:
    """Format created_at regardless of whether it's datetime or str."""
    if hasattr(created_at, "strftime"):
        return created_at.strftime("%d.%m.%Y %H:%M")
    return str(created_at)[:16]


@router.message(AdminStates.waiting_for_payment_amount)
async def payment_amount_entered(message: Message, state: FSMContext, db: Database):
    """Handle manually typed payment amount → immediately approve & add to balance"""
    if not is_admin(message.from_user.id):
        return

    data = await state.get_data()
    payment_id = data.get("adj_payment_id")
    prompt_msg_id = data.get("adj_message_id")
    prompt_chat_id = data.get("adj_chat_id")
    orig_msg_id = data.get("adj_orig_msg_id")
    orig_chat_id = data.get("adj_orig_chat_id")

    raw = (message.text or "").strip().replace(" ", "").replace(",", "").replace(".", "")
    try:
        new_amount = int(raw)
        if new_amount < 1000:
            await message.answer("❌ Summa kamida 1,000 so'm bo'lishi kerak.")
            return
    except ValueError:
        await message.answer("❌ Faqat raqam kiriting. Masalan: 25000")
        return

    await state.clear()

    # Delete admin's typed message and the prompt message
    try:
        await message.delete()
    except Exception:
        pass
    try:
        await message.bot.delete_message(chat_id=prompt_chat_id, message_id=prompt_msg_id)
    except Exception:
        pass

    try:
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await message.answer("❌ To'lov topilmadi.")
            return
        if payment.status != "pending":
            await message.answer(f"❌ Bu to'lov allaqachon {payment.status} holatida.")
            return

        # 1. Update amount then approve
        await db.update_payment_amount(payment_id, new_amount)
        await db.update_payment_status(payment_id, "approved")

        # 2. Add balance
        user = await db.get_user_by_id(payment.user_id)
        await db.update_user_balance(user.telegram_id, new_amount)
        await reengage.on_payment_approved(_user_bot(message.bot), db, user, new_amount)
        # Bu MATN ishlovchisi — bu yerda `callback` yo'q. Ilgari shu satrda
        # `callback.bot` turardi: summani o'zgartirib tasdiqlagan admin
        # har safar "❌ Xatolik yuz berdi" xabarini olardi. Balans allaqachon
        # qo'shilgani uchun jarayon to'g'ri ko'rinar, lekin undan keyingi
        # qadamlar — referal bonusi, mijozga xabar, tugmalarni olib tashlash
        # va adminlarga bildirish — umuman bajarilmasdi.
        await _nudge_pending_order(_user_bot(message.bot), db, user.telegram_id)

        # 3. Referral bonus (same logic as approve_payment)
        PAYMENT_BONUS = 1000
        if user.referred_by:
            try:
                referral = await db.get_referral(user.referred_by, user.telegram_id)
                if referral and not referral.payment_bonus_given:
                    from database.database import DATABASE_FILE
                    import aiosqlite
                    async with aiosqlite.connect(DATABASE_FILE) as db_conn:
                        async with db_conn.execute(
                            "SELECT COUNT(*) FROM payments WHERE user_id = ? AND status = 'approved'",
                            (user.id,)
                        ) as cursor:
                            approved_count = (await cursor.fetchone())[0]
                    if approved_count == 1:
                        await db.update_user_balance(user.referred_by, PAYMENT_BONUS)
                        await db.update_referral_earnings(user.referred_by, user.telegram_id, PAYMENT_BONUS)
                        await db.update_payment_bonus(user.referred_by, user.telegram_id, True)
                        referrer = await db.get_user(user.referred_by)
                        if referrer:
                            bonus_text = {
                                'uz': f"💰 Sizning tavsiyangiz bo'yicha foydalanuvchi birinchi to'lovni amalga oshirdi!\n💵 +{PAYMENT_BONUS:,} so'm hisobingizga qo'shildi.",
                                'ru': f"💰 Пользователь по вашей рекомендации совершил первый платеж!\n💵 +{PAYMENT_BONUS:,} сум добавлено на ваш счет.",
                                'en': f"💰 Your referral made their first payment!\n💵 +{PAYMENT_BONUS:,} som added to your balance.",
                            }
                            try:
                                if not _site_quiet(): await _user_bot(message.bot).send_message(
                                    user.referred_by,
                                    bonus_text.get(referrer.language, bonus_text['uz'])
                                )
                            except Exception:
                                pass
            except Exception as e:
                logger.error(f"Error processing referral bonus in amount adjustment: {e}")

        # 4. Notify user
        try:
            await _user_bot(message.bot).send_message(
                user.telegram_id,
                f"✅ To'lovingiz tasdiqlandi! {new_amount:,} so'm hisobingizga qo'shildi."
            )
        except Exception:
            pass

        # 5. Kartochkalar hamma adminda yopiladi va qaror yoziladi.
        admin_name = message.from_user.username or message.from_user.full_name
        updated = await close_payment_buttons(
            message.bot, payment_id,
            verdict=payment_verdict_line(True, admin_name, new_amount,
                                         adjusted=True))
        if orig_chat_id and orig_msg_id:
            try:
                await message.bot.edit_message_reply_markup(
                    chat_id=orig_chat_id,
                    message_id=orig_msg_id,
                    reply_markup=None,
                )
            except Exception:
                pass

        # 6. Confirm to admin
        user_link = f"@{user.username}" if user.username else f"ID: {user.telegram_id}"
        await message.answer(
            f"✅ To'lov #{payment_id} tasdiqlandi.\n"
            f"👤 {user_link}\n"
            f"💵 {new_amount:,} so'm hisobga qo'shildi."
        )

        # 7. Kartochkasi yangilanmaganlarga alohida xabar
        await notify_other_admins_about_payment_action(
            message.bot, payment_id, "tasdiqlandi", admin_name, new_amount,
            skip=updated
        )

    except Exception as e:
        logger.error(f"Error in payment_amount_entered approval: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qaytadan urinib ko'ring.")


@router.callback_query(F.data.startswith("cancel_amount_input_"))
async def cancel_amount_input(callback: CallbackQuery, state: FSMContext, db: Database):
    """Cancel manual amount input — delete prompt, restore original message buttons"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[3])
    data = await state.get_data()
    orig_msg_id = data.get("adj_orig_msg_id")
    orig_chat_id = data.get("adj_orig_chat_id")
    await state.clear()

    # Delete the prompt message
    try:
        await callback.message.delete()
    except Exception:
        pass

    # Restore buttons on original payment message
    if orig_msg_id and orig_chat_id:
        try:
            await callback.bot.edit_message_reply_markup(
                chat_id=orig_chat_id,
                message_id=orig_msg_id,
                reply_markup=get_payment_review_keyboard(payment_id),
            )
        except Exception:
            pass

    await callback.answer("Bekor qilindi.")

@router.callback_query(F.data.startswith("cancel_adjustment_"))
async def cancel_adjustment(callback: CallbackQuery, db: Database):
    """Cancel amount adjustment"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[2])

    try:
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await callback.answer("❌ To'lov topilmadi.")
            return

        user = await db.get_user_by_id(payment.user_id)
        user_link = await _web_accounts.admin_label(user)

        text = (
            f"🧾 To'lov #{payment.id}\n"
            f"👤 Foydalanuvchi: {user_link}\n"
            f"💵 Summasi: {payment.amount:,} so'm\n"
            f"📅 Sana: {_fmt_date(payment.created_at)}"
        )

        await callback.message.edit_text(
            text,
            reply_markup=get_payment_review_keyboard(payment_id),
            parse_mode=None
        )

    except Exception as e:
        logger.error(f"Error canceling adjustment: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.callback_query(F.data.startswith("confirm_adjusted_"))
async def confirm_adjusted_payment(callback: CallbackQuery, db: Database):
    """Confirm payment with adjusted amount"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[2])

    try:
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await callback.answer("❌ To'lov topilmadi.")
            return

        if payment.status != "pending":
            await callback.answer(f"❌ Bu to'lov allaqachon {payment.status} holatida.")
            return

        # Update payment status
        await db.update_payment_status(payment_id, "approved")

        # Add balance to user with the adjusted amount
        user = await db.get_user_by_id(payment.user_id)
        await db.update_user_balance(user.telegram_id, payment.amount)
        await reengage.on_payment_approved(_user_bot(callback.bot), db, user, payment.amount)
        await _nudge_pending_order(_user_bot(callback.bot), db, user.telegram_id)

        # Check referral bonus (same as original approve logic)
        PAYMENT_BONUS = 1000
        if user.referred_by:
            try:
                referral = await db.get_referral(user.referred_by, user.telegram_id)
                if referral and not referral.payment_bonus_given:
                    from database.database import DATABASE_FILE
                    import aiosqlite
                    async with aiosqlite.connect(DATABASE_FILE) as db_conn:
                        async with db_conn.execute(
                            "SELECT COUNT(*) FROM payments WHERE user_id = ? AND status = 'approved'",
                            (user.id,)
                        ) as cursor:
                            approved_count = (await cursor.fetchone())[0]

                    if approved_count == 1:
                        await db.update_user_balance(user.referred_by, PAYMENT_BONUS)
                        await db.update_referral_earnings(user.referred_by, user.telegram_id, PAYMENT_BONUS)
                        await db.update_payment_bonus(user.referred_by, user.telegram_id, True)

                        referrer = await db.get_user(user.referred_by)
                        if referrer:
                            bonus_text = {
                                'uz': f"💰 Sizning tavsiyangiz bo'yicha foydalanuvchi birinchi to'lovni amalga oshirdi!\n💵 +{PAYMENT_BONUS:,} so'm hisobingizga qo'shildi.",
                                'ru': f"💰 Пользователь по вашей рекомендации совершил первый платеж!\n💵 +{PAYMENT_BONUS:,} сум добавлено на ваш счет.",
                                'en': f"💰 Your referral made their first payment!\n💵 +{PAYMENT_BONUS:,} som added to your balance."
                            }
                            try:
                                if not _site_quiet(): await _user_bot(callback.bot).send_message(
                                    user.referred_by,
                                    bonus_text.get(referrer.language, bonus_text['uz'])
                                )
                            except Exception as e:
                                logger.error(f"Failed to notify referrer {user.referred_by}: {e}")
                        
                        logger.info(f"✅ Payment bonus given (adjusted): referrer={user.referred_by}, referred={user.telegram_id}, amount={PAYMENT_BONUS}")
            except Exception as e:
                logger.error(f"Error processing payment referral bonus: {e}")

        # Notify user
        try:
            await _user_bot(callback.bot).send_message(
                user.telegram_id,
                f"✅ To'lovingiz tasdiqlandi! {payment.amount:,} so'm hisobingizga qo'shildi."
            )
        except Exception as notify_error:
            logger.error(f"Failed to notify user {user.telegram_id} about payment approval: {notify_error}")

        # Keep the message with payment info
        user_link = await _web_accounts.admin_label(user)
        admin_name = callback.from_user.username or callback.from_user.full_name
        await callback.message.edit_text(
            await decided_card_text(
                payment_id, callback.message, payment_verdict_line(True, admin_name, payment.amount),
                f"✅ To'lov #{payment_id} tasdiqlandi.\n"
                f"👤 Foydalanuvchi: {user_link}\n"
                f"💵 {payment.amount:,} so'm foydalanuvchi hisobiga qo'shildi.\n"
                f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}"),
            parse_mode=None
        )

        # Qolgan adminlarning kartochkasi ham yopiladi va qaror yoziladi.
        updated = await close_payment_buttons(
            callback.bot, payment_id,
            verdict=payment_verdict_line(True, admin_name, payment.amount,
                                         adjusted=True),
            keep=(callback.message.chat.id, callback.message.message_id))

        await notify_other_admins_about_payment_action(
            callback.bot, payment_id, "tasdiqlandi", admin_name,
            payment.amount, skip=updated)

    except Exception as e:
        logger.error(f"Error confirming adjusted payment: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

async def decided_card_text(payment_id: int, message, verdict_line: str, fallback: str) -> str:
    """Qaror chiqqan kartochkaning matni.

    AI tekshirgan chekda o'qilgan ma'lumot (summa, ID, sabablar) kartochkada QOLADI va ostiga qaror
    yoziladi; oddiy to'lovda esa avvalgi qisqa matn ishlatiladi.
    """
    try:
        from services.receipts import store as receipt_store
        if not await receipt_store.by_payment(payment_id):
            return fallback
        for entry in await Database.get_payment_admin_messages(payment_id):
            if (entry["chat"], entry["msg"]) == (message.chat.id, message.message_id) and entry.get("text"):
                return f"{entry['text']}\n\n{verdict_line}"
    except Exception as exc:
        logger.debug(f"Chek kartochkasi matni olinmadi: {exc}")
    return fallback


async def credit_approved_payment(bot, db, payment, user_message: str = None, reply_markup=None):
    """To'lovni tasdiqlangan holatga o'tkazadi va pulni mijoz hisobiga qo'shadi.

    Admin tugmasi ham, avtomatik chek tekshiruvi ham shu yerdan o'tadi: balans, kutayotgan
    buyurtma eslatmasi, taklif bonusi va mijozga xabar bir joyda. Mijoz (`User`) qaytariladi.
    """
    # Update payment status
    await db.update_payment_status(payment.id, "approved")

    # Add balance to user
    user = await db.get_user_by_id(payment.user_id)
    await db.update_user_balance(user.telegram_id, payment.amount)
    # Bepul taqdimotdan keyin berilgan +20% bonus (birinchi to'lov, muddat ichida).
    await reengage.on_payment_approved(_user_bot(bot), db, user, payment.amount)
    await _nudge_pending_order(_user_bot(bot), db, user.telegram_id)
    # Saytda to'lovni kutayotgan buyurtma bo'lsa — o'zi boshlanadi (mijoz saytga qaytmasa ham).
    from services import site_mode, sub_bots, web_jobs
    if sub_bots.current() is None:      # sayt markaziy akkauntlar bilan ishlaydi; qo'shimcha bot mijozi saytga bog'lanmagan
        await web_jobs.start_pending(user.telegram_id)
        # Chet ellik mijozning (Global 3D, /3d) to'lovni kutayotgan buyurtmasi ham o'zi boshlanadi.
        from services.global3d import orders as global3d_orders
        await global3d_orders.start_waiting(user.telegram_id)

    # Check if this is user's first payment and if they were referred
    # If yes, give payment bonus to referrer
    PAYMENT_BONUS = 1000
    if user.referred_by:
        try:
            # Check if referral exists and payment bonus not given yet
            referral = await db.get_referral(user.referred_by, user.telegram_id)
            if referral and not referral.payment_bonus_given:
                # Count approved payments for this user AFTER this approval
                from database.database import DATABASE_FILE
                import aiosqlite
                async with aiosqlite.connect(DATABASE_FILE) as db_conn:
                    async with db_conn.execute(
                        "SELECT COUNT(*) FROM payments WHERE user_id = ? AND status = 'approved'",
                        (user.id,)
                    ) as cursor:
                        approved_count = (await cursor.fetchone())[0]

                # If this is the first approved payment (count = 1 after approval)
                if approved_count == 1:
                    # Give payment bonus to referrer
                    await db.update_user_balance(user.referred_by, PAYMENT_BONUS)
                    await db.update_referral_earnings(user.referred_by, user.telegram_id, PAYMENT_BONUS)
                    await db.update_payment_bonus(user.referred_by, user.telegram_id, True)

                    # Notify referrer
                    referrer = await db.get_user(user.referred_by)
                    if referrer:
                        bonus_text = {
                            'uz': f"💰 Sizning tavsiyangiz bo'yicha foydalanuvchi birinchi to'lovni amalga oshirdi!\n💵 +{PAYMENT_BONUS:,} so'm hisobingizga qo'shildi.",
                            'ru': f"💰 Пользователь по вашей рекомендации совершил первый платеж!\n💵 +{PAYMENT_BONUS:,} сум добавлено на ваш счет.",
                            'en': f"💰 Your referral made their first payment!\n💵 +{PAYMENT_BONUS:,} som added to your balance."
                        }
                        try:
                            if not site_mode.active():     # sayt rejimida bot pul haqida yozmaydi (bonus baribir qo'shildi)
                                await _user_bot(bot).send_message(
                                    user.referred_by,
                                    bonus_text.get(referrer.language, bonus_text['uz'])
                                )
                        except Exception as e:
                            logger.error(f"Failed to notify referrer {user.referred_by}: {e}")

                    logger.info(f"✅ Payment bonus given: referrer={user.referred_by}, referred={user.telegram_id}, amount={PAYMENT_BONUS}")
        except Exception as e:
            logger.error(f"Error processing payment referral bonus: {e}")

    # Notify user — sayt rejimida ham (egasining qarori): tasdiq xabari doim asosiy bot orqali boradi.
    try:
        await _user_bot(bot).send_message(
            user.telegram_id,
            user_message or f"✅ To'lovingiz tasdiqlandi! {payment.amount:,} so'm hisobingizga qo'shildi.",
            reply_markup=reply_markup
        )
    except Exception as notify_error:
        logger.error(f"Failed to notify user {user.telegram_id} about payment approval: {notify_error}")
    return user


async def _edit_payment_card(message, text: str) -> None:
    """To'lov kartochkasini yangilaydi: matnli xabar — matn, chek surati/fayli — izoh (caption).

    Rasmli kartochkada `edit_text` "there is no text in the message to edit" bilan yiqilardi —
    pul tushgan bo'lsa ham admin "Xatolik" ko'rardi, tugmalar qolardi, boshqa adminlarga xabar ketmasdi.
    """
    if message.text is None and (message.photo or message.document or message.caption is not None):
        await message.edit_caption(caption=text[:1024], reply_markup=None, parse_mode=None)
    else:
        await message.edit_text(text, parse_mode=None)


@router.callback_query(F.data.startswith("approve_payment_"))
async def approve_payment(callback: CallbackQuery, db: Database):
    """Approve payment"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[2])

    try:
        # Get payment details
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await callback.answer("❌ To'lov topilmadi.")
            return

        # Check if payment is already processed
        if payment.status != "pending":
            await callback.answer(f"❌ Bu to'lov allaqachon {payment.status} holatida.")
            # Eskirgan kartochka: tugmalarni shu yerda ham olib tashlaymiz,
            # aks holda u ro'yxatda hamisha "qaror kutilmoqda" bo'lib turardi.
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                pass
            return

        user = await credit_approved_payment(callback.bot, db, payment)

        # Keep the message with payment info
        user_link = await _web_accounts.admin_label(user)
        await _edit_payment_card(
            callback.message,
            f"✅ To'lov #{payment_id} tasdiqlandi.\n"
            f"👤 Foydalanuvchi: {user_link}\n"
            f"💵 {payment.amount:,} so'm foydalanuvchi hisobiga qo'shildi.\n"
            f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}")

        # Qolgan adminlarning kartochkasi ham yopiladi va qaror yoziladi.
        admin_name = callback.from_user.username or callback.from_user.full_name
        updated = await close_payment_buttons(
            callback.bot, payment_id,
            verdict=payment_verdict_line(True, admin_name, payment.amount),
            keep=(callback.message.chat.id, callback.message.message_id))

        # Kartochkasi yangilanmaganlarga alohida xabar ketadi.
        await notify_other_admins_about_payment_action(
            callback.bot, payment_id, "tasdiqlandi", admin_name,
            payment.amount, skip=updated)

    except Exception as e:
        logger.error(f"Error approving payment: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.callback_query(F.data.startswith("reject_payment_"))
async def reject_payment(callback: CallbackQuery, db: Database):
    """Reject payment"""
    if not is_admin(callback.from_user.id):
        return

    payment_id = int(callback.data.split("_")[2])

    try:
        # Get payment details
        payment = await db.get_payment_by_id(payment_id)
        if not payment:
            await callback.answer("❌ To'lov topilmadi.")
            return

        # Check if payment is already processed
        if payment.status != "pending":
            await callback.answer(f"❌ Bu to'lov allaqachon {payment.status} holatida.")
            # Eskirgan kartochka: tugmalarni shu yerda ham olib tashlaymiz,
            # aks holda u ro'yxatda hamisha "qaror kutilmoqda" bo'lib turardi.
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                pass
            return

        # Update payment status
        await db.update_payment_status(payment_id, "rejected")

        # Get user details
        user = await db.get_user_by_id(payment.user_id)

        # Notify user with simple message (no retry button)
        with kazakh_scope(user.kazakh):          # xabar mijoz tilida, admin tilida emas
            rejected_text = get_text(user.language, "payment_rejected")
        if not _web_accounts.is_web_only(user.telegram_id):     # Telegramsiz sayt akkauntiga xabar yuborib bo'lmaydi
            try:
                if not _site_quiet(): await _user_bot(callback.bot).send_message(
                    user.telegram_id,
                    rejected_text,
                    parse_mode="Markdown"
                )
            except Exception as notify_error:
                logger.error(f"Failed to notify user {user.telegram_id} about rejection: {notify_error}")

        # Keep the message with payment info
        user_link = await _web_accounts.admin_label(user)
        admin_name = callback.from_user.username or callback.from_user.full_name
        await _edit_payment_card(
            callback.message,
            await decided_card_text(
                payment_id, callback.message, payment_verdict_line(False, admin_name, payment.amount),
                f"❌ To'lov #{payment_id} rad etildi.\n"
                f"👤 Foydalanuvchi: {user_link}\n"
                f"💵 Summa: {payment.amount:,} so'm\n"
                f"📅 {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
                f"Foydalanuvchiga xabar yuborildi."))

        # Qolgan adminlarning kartochkasi ham yopiladi va qaror yoziladi.
        updated = await close_payment_buttons(
            callback.bot, payment_id,
            verdict=payment_verdict_line(False, admin_name, payment.amount),
            keep=(callback.message.chat.id, callback.message.message_id))

        await notify_other_admins_about_payment_action(
            callback.bot, payment_id, "rad etildi", admin_name,
            payment.amount, skip=updated)

    except Exception as e:
        logger.error(f"Error rejecting payment: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.message(F.text == "📢 Kanallar")
async def handle_channel_settings(message: Message):
    """Handle channel settings"""
    if not is_admin(message.from_user.id):
        return

    await message.answer(
        "📢 Kanal sozlamalari",
        reply_markup=get_channel_management_keyboard()
    )

@router.callback_query(F.data == "add_channel")
async def add_channel_start(callback: CallbackQuery, state: FSMContext):
    """Start adding channel"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_back_to_channels_keyboard
    await callback.message.edit_text(
        "📢 Yangi kanal qo'shish\n\n"
        "Kanal ID sini kiriting (masalan: -1001234567890):",
        reply_markup=get_back_to_channels_keyboard(),
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_channel_id)

@router.message(AdminStates.waiting_for_channel_id)
async def add_channel_id(message: Message, state: FSMContext):
    """Handle channel ID input"""
    try:
        channel_id = message.text.strip()

        # Basic validation
        if not channel_id.startswith("-100"):
            from bot.keyboards import get_channel_error_keyboard
            await message.answer(
                "❌ Kanal ID noto'g'ri formatda. -100 bilan boshlanishi kerak.",
                reply_markup=get_channel_error_keyboard()
            )
            return

        # Validate if bot has access to this channel
        channel_service = ChannelService(message.bot)
        if not await channel_service.validate_channel(channel_id):
            from bot.keyboards import get_channel_error_keyboard
            # Get current bot username dynamically
            bot_info = await message.bot.get_me()
            bot_username = bot_info.username
            await message.answer(
                f"❌ Bot ushbu kanalga kirish huquqi yo'q!\n\n"
                f"📝 Quyidagi qadamlarni bajaring:\n"
                f"1. Kanalga @{bot_username} ni admin sifatida qo'shing\n"
                f"2. Bot uchun 'A'zolarni ko'rish' huquqini bering\n"
                f"3. Qayta urinib ko'ring",
                reply_markup=get_channel_error_keyboard()
            )
            return

        await state.update_data(channel_id=channel_id)
        await message.answer("🔗 Kanal linkini kiriting (https://t.me/channelname shaklida):")
        await state.set_state(AdminStates.waiting_for_channel_username)

    except Exception as e:
        logger.error(f"Error adding channel ID: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

@router.message(AdminStates.waiting_for_channel_username)
async def add_channel_username(message: Message, state: FSMContext):
    """Handle channel link input"""
    link = message.text.strip()

    # Extract username from link
    if link.startswith("https://t.me/"):
        username = link.replace("https://t.me/", "")
    elif link.startswith("t.me/"):
        username = link.replace("t.me/", "")
    elif link.startswith("@"):
        username = link.replace("@", "")
    else:
        # If it's just the username without link format
        username = link

    # Store both link and username
    await state.update_data(
        channel_username=username,
        channel_link=link if link.startswith(("https://", "t.me/")) else f"https://t.me/{username}"
    )

    await message.answer("📝 Kanal nomini kiriting:")
    await state.set_state(AdminStates.waiting_for_channel_title)

@router.message(AdminStates.waiting_for_channel_title)
async def add_channel_title(message: Message, state: FSMContext, db: Database):
    """Handle channel title input and complete channel addition"""
    title = message.text.strip()
    data = await state.get_data()

    try:
        await db.add_channel(
            channel_id=data['channel_id'],
            channel_username=data['channel_username'],
            title=title
        )

        await message.answer(
            f"✅ Kanal qo'shildi:\n"
            f"📢 {title}\n"
            f"🆔 {data['channel_id']}\n"
            f"👤 @{data['channel_username']}",
            reply_markup=get_admin_keyboard()
        )

    except Exception as e:
        logger.error(f"Error adding channel: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

    finally:
        await state.clear()

@router.callback_query(F.data == "remove_channel")
async def remove_channel_start(callback: CallbackQuery, db: Database):
    """Start removing channel"""
    if not is_admin(callback.from_user.id):
        return

    channels = await db.get_active_channels()

    if not channels:
        await callback.message.edit_text("📢 Faol kanallar yo'q.", parse_mode=None)
        return

    await callback.message.edit_text(
        "🗑 O'chirish uchun kanalni tanlang:",
        reply_markup=get_channels_list_keyboard(channels),
        parse_mode=None
    )

@router.callback_query(F.data.startswith("delete_channel_"))
async def remove_channel_confirm(callback: CallbackQuery, db: Database):
    """Remove channel"""
    if not is_admin(callback.from_user.id):
        return

    channel_id = callback.data.split("_")[2]

    try:
        await db.remove_channel(channel_id)
        await callback.message.edit_text(
            f"✅ Kanal o'chirildi: {channel_id}",
            parse_mode=None
        )
    except Exception as e:
        logger.error(f"Error removing channel: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.callback_query(F.data == "list_channels")
async def list_channels(callback: CallbackQuery, db: Database):
    """List all channels"""
    if not is_admin(callback.from_user.id):
        return

    channels = await db.get_active_channels()

    if not channels:
        await callback.message.edit_text("📢 Faol kanallar yo'q.", parse_mode=None)
        return

    text = "📢 Faol kanallar:\n\n"
    for channel in channels:
        text += f"• {channel.title}\n"
        text += f"  🆔 {channel.channel_id}\n"
        if channel.channel_username:
            text += f"  👤 @{channel.channel_username}\n"
        text += "\n"

    await callback.message.edit_text(text, parse_mode=None)

@router.message(F.text == "🎟 Promokod boshqaruvi")
async def handle_promocode_management(message: Message):
    """Handle promocode management"""
    if not is_admin(message.from_user.id):
        return

    await message.answer(
        "💬 Promokod boshqaruvi",
        reply_markup=get_promocode_keyboard()
    )

@router.callback_query(F.data == "create_promocode")
async def create_promocode_start(callback: CallbackQuery, state: FSMContext):
    """Start creating promocode"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "💬 Yangi promokod yaratish\n\n"
        "Promokod nomini kiriting (yoki 'auto' deb yozing avtomatik yaratish uchun):",
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_promocode)

@router.message(AdminStates.waiting_for_promocode)
async def create_promocode_finish(message: Message, state: FSMContext, db: Database):
    """Complete promocode creation"""
    try:
        code_input = message.text.strip().upper()

        if code_input == "AUTO":
            # Generate random code
            code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        else:
            code = code_input

        # Set expiry to 24 hours from now
        expires_at = datetime.now() + timedelta(hours=24)

        promocode_id = await db.create_promocode(code, expires_at)

        await message.answer(
            f"✅ Promokod yaratildi:\n"
            f"💬 Kod: {code}\n"
            f"⏰ Amal qilish muddati: 24 soat\n"
            f"📅 Tugaydi: {expires_at.strftime('%d.%m.%Y %H:%M')}",
            reply_markup=get_admin_keyboard()
        )

    except Exception as e:
        logger.error(f"Error creating promocode: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

    finally:
        await state.clear()

@router.callback_query(F.data == "list_promocodes")
async def list_promocodes(callback: CallbackQuery, db: Database):
    """List all promocodes"""
    if not is_admin(callback.from_user.id):
        return

    promocodes = await db.get_active_promocodes()

    if not promocodes:
        await callback.message.edit_text(
            "📋 Faol promokodlar yo'q",
            reply_markup=get_promocode_keyboard(),
            parse_mode=None
        )
        return

    text = f"📋 Faol promokodlar ({len(promocodes)} ta):\n\n"

    for promo in promocodes:
        # Handle both string and datetime expires_at
        if hasattr(promo.expires_at, 'strftime'):
            expires_str = promo.expires_at.strftime('%d.%m.%Y %H:%M')
        else:
            # If it's a string, try to parse it
            try:
                from datetime import datetime
                expires_dt = datetime.fromisoformat(str(promo.expires_at).replace('Z', '+00:00'))
                expires_str = expires_dt.strftime('%d.%m.%Y %H:%M')
            except:
                expires_str = str(promo.expires_at)

        # Count usage
        used_count = await db.count_promocode_usage(promo.id)

        text += f"🎟 **{promo.code}** ← O'chirish uchun bu nomni kiriting\n"
        text += f"📅 Tugaydi: {expires_str}\n"
        text += f"👥 Ishlatilgan: {used_count} marta\n"
        text += "➖➖➖➖➖➖➖➖\n\n"

    # Add deactivate keyboard
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔴 Promokodni o'chirish", callback_data="deactivate_promocode"))
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_promocode_menu"))
    keyboard.adjust(1)

    await callback.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode=None)

@router.callback_query(F.data == "promocode_stats")
async def promocode_stats(callback: CallbackQuery, db: Database):
    """Show promocode statistics"""
    if not is_admin(callback.from_user.id):
        return

    # Get all promocodes with usage stats
    all_promocodes = await db.get_all_promocodes_with_stats()
    active_count = len(await db.get_active_promocodes())

    total_created = len(all_promocodes)
    total_used = sum(promo.get('usage_count', 0) for promo in all_promocodes)

    text = f"📊 Promokod statistikasi:\n\n"
    text += f"🎟 Jami yaratilgan: {total_created}\n"
    text += f"✅ Faol promokodlar: {active_count}\n"
    text += f"❌ Faolsizlashtirilgan: {total_created - active_count}\n"
    text += f"👥 Jami foydalanish: {total_used} marta\n\n"

    # Top used promocodes
    if all_promocodes:
        text += "🔥 Eng ko'p ishlatilanlar:\n"
        sorted_promos = sorted(all_promocodes, key=lambda x: x.get('usage_count', 0), reverse=True)[:5]

        for i, promo in enumerate(sorted_promos, 1):
            usage = promo.get('usage_count', 0)
            text += f"{i}. {promo['code']} - {usage} marta\n"

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_promocode_menu"))

    await callback.message.edit_text(text, reply_markup=keyboard.as_markup(), parse_mode=None)

@router.callback_query(F.data == "deactivate_promocode")
async def start_deactivate_promocode(callback: CallbackQuery, state: FSMContext):
    """Start deactivating promocode"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "🔴 Promokodni faolsizlashtirish\n\n"
        "Faolsizlashtirmoqchi bo'lgan promokod nomini kiriting:\n"
        "Masalan: ABC12345",
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_deactivate_promocode)

@router.message(AdminStates.waiting_for_deactivate_promocode)
async def finish_deactivate_promocode(message: Message, state: FSMContext, db: Database):
    """Complete promocode deactivation"""
    try:
        promocode_code = message.text.strip().upper()

        # Check if promocode exists and is active
        promocode = await db.get_promocode(promocode_code)
        if not promocode:
            await message.answer("❌ Bunday nomli faol promokod topilmadi. Qayta kiriting:")
            return

        # Deactivate promocode by code
        success = await db.deactivate_promocode_by_code(promocode_code)

        if success:
            await message.answer(
                f"✅ Promokod faolsizlashtirildi!\n\n"
                f"🎟 Kod: {promocode.code}\n"
                f"🆔 ID: {promocode.id}",
                reply_markup=get_admin_keyboard()
            )
        else:
            await message.answer("❌ Promokodni faolsizlashtirishda xatolik. Qayta urinib ko'ring.")

    except Exception as e:
        logger.error(f"Error deactivating promocode: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

    finally:
        await state.clear()

@router.callback_query(F.data == "back_to_promocode_menu")
async def back_to_promocode_menu(callback: CallbackQuery):
    """Return to promocode management menu"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "💬 Promokod boshqaruvi",
        reply_markup=get_promocode_keyboard(),
        parse_mode=None
    )

@router.callback_query(F.data == "back_to_channels")
async def back_to_channels(callback: CallbackQuery, state: FSMContext):
    """Return to channel management menu"""
    if not is_admin(callback.from_user.id):
        return

    await state.clear()
    await callback.message.edit_text(
        "📢 Kanal sozlamalari",
        reply_markup=get_channel_management_keyboard(),
        parse_mode=None
    )

@router.callback_query(F.data == "retry_channel_id")
async def retry_channel_id(callback: CallbackQuery, state: FSMContext):
    """Retry channel ID input"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_back_to_channels_keyboard
    await callback.message.edit_text(
        "📢 Yangi kanal qo'shish\n\n"
        "Kanal ID sini kiriting (masalan: -1001234567890):",
        reply_markup=get_back_to_channels_keyboard(),
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_channel_id)

# Removed duplicate handler - using the first one defined above

@router.message(F.text == "👥 Foydalanuvchilar")
async def handle_users_list(message: Message, db: Database):
    """Handle users list request"""
    if not is_admin(message.from_user.id):
        return

    users = await db.get_all_users()

    text = f"👥 Jami foydalanuvchilar: {len(users)}\n\n"
    text += "So'nggi 10 ta foydalanuvchi:\n"

    for user in users[-10:]:
        username = f"@{user.username}" if user.username else "Username yo'q"
        first_name = user.first_name or "Ism yo'q"
        text += f"• {first_name} ({username})\n"
        text += f"  💰 Balans: {user.balance} so'm\n"
        text += f"  🗓 Qo'shilgan: {_fmt_date(user.created_at)[:10]}\n\n"

    await message.answer(text)

@router.message(F.text == "📊 Statistika")
async def handle_statistics(message: Message, db: Database):
    """Open the admin-only analytics Mini App."""
    if not is_admin(message.from_user.id):
        return

    try:
        await message.answer(
            "📊 <b>Edufayl marketing va biznes statistikasi</b>\n"
            "Daromad, foydalanish, yaratilgan xizmatlar va qayta jalb kampaniyalari.",
            reply_markup=get_admin_statistics_keyboard(),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.exception("Admin statistikasi Mini App ochilmadi")
        await message.answer(f"❌ Statistikani ochib bo‘lmadi: {_html.escape(str(exc))}")

@router.message(F.text == "📈 Kunlik statistika")
async def handle_daily_statistics(message: Message, db: Database):
    """Handle daily statistics request with detailed breakdown"""
    if not is_admin(message.from_user.id):
        return

    try:
        from database.database import DATABASE_FILE
        import aiosqlite

        from services import daily_stats

        today = daily_stats.now_uzt()
        # Kun O'zbekiston vaqti bilan: bugun /start bosganlar, ulardan to'lov qilganlar, eski mijozlar to'lovlari.
        day = daily_stats.today_uzt()
        pay = await daily_stats.payment_breakdown(day)
        doc_day = daily_stats._day("completed_at")

        # Get today's detailed statistics
        async with aiosqlite.connect(DATABASE_FILE) as db_conn:
            # Total users in database
            async with db_conn.execute("SELECT COUNT(*) FROM users") as cursor:
                total_users = (await cursor.fetchone())[0]

            async with db_conn.execute(
                f"SELECT COUNT(*) FROM document_stats WHERE {doc_day} = ?", (day,)
            ) as cursor:
                documents_today = (await cursor.fetchone())[0]

            doc_types_today = {
                "presentation":    ("📊 Taqdimotlar", 0),
                "independent_work":("📝 Mustaqil ishlar", 0),
                "referat":         ("📄 Referatlar", 0),
                "tezis":           ("🗒 Tezislar", 0),
                "maqola":          ("📰 Maqolalar", 0),
                "course_work":     ("📚 Kurs ishlari", 0),
                "diploma_work":    ("🎓 Diplom ishlari", 0),
                "bitiruv_ishi":    ("🏆 Bitiruv ishlari", 0),
                "dissertatsiya":   ("🎓 Dissertatsiyalar", 0),
            }
            for dtype in doc_types_today:
                async with db_conn.execute(
                    f"SELECT COUNT(*) FROM document_stats WHERE {doc_day} = ? AND document_type = ?",
                    (day, dtype)
                ) as cursor:
                    count = (await cursor.fetchone())[0]
                    label = doc_types_today[dtype][0]
                    doc_types_today[dtype] = (label, count)

        doc_lines = "\n".join(f"  • {label}: {count} ta" for label, count in doc_types_today.values())
        # To'lov usullari: Payme, Click, Uzum va kartaga (chek) — nechta va qancha.
        try:
            methods_block = daily_stats.methods_text(await daily_stats.by_method(day)) + "\n"
        except Exception as exc:
            logger.warning(f"To'lov usullari statistikasi olinmadi: {exc}")
            methods_block = ""
        try:
            go_block = daily_stats.go_text(await daily_stats.go_stats(day))
            go_block = go_block + "\n" if go_block else ""
        except Exception as exc:
            logger.warning(f"Saytga o'tish statistikasi olinmadi: {exc}")
            go_block = ""
        text = (
            f"📈 Kunlik statistika ({today.strftime('%d.%m.%Y')})\n\n"
            f"👥 Jami foydalanuvchilar: {total_users} ta\n\n"
            f"{daily_stats.summary_text(pay)}\n"
            f"{methods_block}"
            f"{go_block}"
            f"📄 Bugun yaratilgan hujjatlar: {documents_today} ta\n"
            f"{doc_lines}\n\n"
            f"⏰ Yangilandi: {today.strftime('%d.%m.%Y %H:%M')}"
        )

        await message.answer(text)

    except Exception as e:
        logger.error(f"Error in daily statistics: {e}")
        await message.answer("❌ Kunlik statistikani olishda xatolik yuz berdi.")

@router.message(F.text == "🧠 AI nazorati")
async def handle_ai_control(message: Message, db: Database):
    """Bugun nechta rasm saytdan, nechtasi AI dan olindi va qaysi AI modellar ko'p ishladi (foizda)."""
    if not is_admin(message.from_user.id):
        return
    try:
        from services import ai_usage

        today = await ai_usage.day_counts()
        week = await ai_usage.photo_days(7)
        from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS

        model_key, model_id = await _image_model_state(db, "med3d")
        model_info = IMAGE_MODELS.get(model_key) or OPENROUTER_IMAGE_MODELS.get(model_key)
        model_name = model_info["name"] if model_info else model_id
        keyboard = InlineKeyboardBuilder()
        keyboard.button(text="🖼 3D taqdimot rasm AI sini tanlash",
                        callback_data="img_model_target_med3d")
        await message.answer(
            f"{ai_usage.report_text(today, week)}\n\n"
            f"🧬 3D taqdimot rasmlari uchun model: {model_name}\n"
            f"Quyidagi tugma orqali o'zgartirishingiz mumkin.",
            reply_markup=keyboard.as_markup())
    except Exception as e:
        logger.error(f"AI nazorati xatosi: {e}")
        await message.answer("❌ AI nazorati ma'lumotini olishda xatolik yuz berdi.")

@router.message(F.text == "💰 Narxlar sozlamalari")
async def handle_price_settings(message: Message):
    """Handle price settings request"""
    if not is_admin(message.from_user.id):
        return

    from config import PRESENTATION_PRICE, INDEPENDENT_WORK_PRICE, REFERAT_PRICE

    text = (
        f"💰 Joriy narxlar:\n\n"
        f"📊 Taqdimot: {PRESENTATION_PRICE:,} so'm\n"
        f"📄 Mustaqil ish: {INDEPENDENT_WORK_PRICE:,} so'm\n"
        f"📚 Referat: {REFERAT_PRICE:,} so'm\n\n"
        f"Narxlarni o'zgartirish uchun config.py faylini tahrirlang."
    )

    await message.answer(text, reply_markup=get_admin_keyboard())

@router.message(F.text == "🔧 Bot sozlamalari")
async def handle_bot_settings(message: Message):
    """Handle bot settings request"""
    if not is_admin(message.from_user.id):
        return

    from config import ADMIN_IDS, PAYMENT_CARD

    text = (
        f"🔧 Bot sozlamalari:\n\n"
        f"👨‍💼 Admin IDs: {', '.join(map(str, ADMIN_IDS))}\n"
        f"💳 To'lov kartasi: {PAYMENT_CARD}\n"
        f"🤖 Bot ishlayapti va barcha funksiyalar faol\n\n"
        f"Sozlamalarni o'zgartirish uchun config.py faylini tahrirlang."
    )

    await message.answer(text, reply_markup=get_admin_keyboard())

@router.message(F.text == "🗄 Database boshqaruvi")
async def handle_database_management(message: Message, db: Database):
    """Handle database management request"""
    if not is_admin(message.from_user.id):
        return

    try:
        from database.database import DATABASE_FILE
        import aiosqlite
        import os

        async with aiosqlite.connect(DATABASE_FILE) as db_conn:
            async with db_conn.execute("SELECT COUNT(*) FROM users") as cursor:
                total_users = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM users WHERE date(created_at) = date('now')"
            ) as cursor:
                users_today = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', '-7 days')"
            ) as cursor:
                users_week = (await cursor.fetchone())[0]

            async with db_conn.execute("SELECT COUNT(*) FROM document_orders") as cursor:
                total_orders = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM document_orders WHERE status = 'completed'"
            ) as cursor:
                completed_orders = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM document_orders WHERE status = 'failed'"
            ) as cursor:
                failed_orders = (await cursor.fetchone())[0]

            async with db_conn.execute("SELECT COUNT(*) FROM payments") as cursor:
                total_payments = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM payments WHERE status = 'approved'"
            ) as cursor:
                approved_payments = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COUNT(*) FROM payments WHERE status = 'pending'"
            ) as cursor:
                pending_payments = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status = 'approved'"
            ) as cursor:
                total_revenue = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status = 'approved' "
                "AND date(datetime(created_at, '+5 hours')) = date(datetime('now', '+5 hours'))"
            ) as cursor:
                revenue_today = (await cursor.fetchone())[0]

            async with db_conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status = 'approved' AND created_at >= datetime('now', '-30 days')"
            ) as cursor:
                revenue_month = (await cursor.fetchone())[0]

            async with db_conn.execute("SELECT COUNT(*) FROM document_stats") as cursor:
                total_doc_stats = (await cursor.fetchone())[0]

            async with db_conn.execute("SELECT COUNT(*) FROM referrals") as cursor:
                total_referrals = (await cursor.fetchone())[0]

        db_size_mb = round(os.path.getsize(DATABASE_FILE) / 1024 / 1024, 2) if os.path.exists(DATABASE_FILE) else 0

        text = (
            f"🗄 Database holati\n\n"
            f"👥 Foydalanuvchilar:\n"
            f"  • Jami: {total_users:,} ta\n"
            f"  • Bugun: {users_today:,} ta\n"
            f"  • Bu hafta: {users_week:,} ta\n\n"
            f"📋 Buyurtmalar:\n"
            f"  • Jami: {total_orders:,} ta\n"
            f"  • Bajarilgan: {completed_orders:,} ta\n"
            f"  • Xatolik: {failed_orders:,} ta\n\n"
            f"💳 To'lovlar:\n"
            f"  • Jami: {total_payments:,} ta\n"
            f"  • Tasdiqlangan: {approved_payments:,} ta\n"
            f"  • Kutilmoqda: {pending_payments:,} ta\n\n"
            f"💰 Daromad:\n"
            f"  • Jami (all-time): {total_revenue:,} so'm\n"
            f"  • Bu oy: {revenue_month:,} so'm\n"
            f"  • Bugun: {revenue_today:,} so'm\n\n"
            f"📄 Hujjat statistikasi: {total_doc_stats:,} ta\n"
            f"🔗 Referal havolalar: {total_referrals:,} ta\n\n"
            f"💾 Database hajmi: {db_size_mb} MB"
        )

    except Exception as e:
        logger.error(f"Error in database management: {e}")
        text = "❌ Database ma'lumotlarini olishda xatolik yuz berdi."

    await message.answer(text, reply_markup=get_admin_keyboard())

# ───────── Reklama oqimi: har bosqichda oldingi savol va javoblar o'chadi
#
# Reklama bir necha bosqichda tayyorlanadi (material → matn → tugmalar → kimga → tasdiq). Ilgari har
# bosqichning savoli, ko'rinishi va adminning javoblari chatda qolib, ekran to'lib ketardi. Endi oqimdagi
# har xabar (botniki ham, adminniki ham) FSM da eslab qolinadi va keyingi bosqich boshlanishida o'chiriladi:
# ekranda faqat joriy savol turadi. Reklama materiali file_id bilan saqlanadi — xabarni o'chirish unga
# ta'sir qilmaydi.

async def _track(state: FSMContext, *messages) -> None:
    """Oqim xabarlarini eslab qoladi (keyingi bosqichda o'chiriladi)."""
    ids = [m.message_id for m in messages if m is not None and getattr(m, "message_id", None)]
    if ids:
        data = await state.get_data()
        await state.update_data(ad_msgs=list(data.get("ad_msgs") or []) + ids)


async def _forget(bot, chat_id: int, state: FSMContext) -> None:
    """Oldingi bosqichlarning xabarlarini o'chiradi."""
    data = await state.get_data()
    ids = list(data.get("ad_msgs") or [])
    if not ids:
        return
    await state.update_data(ad_msgs=[])
    for message_id in ids:
        try:
            await bot.delete_message(chat_id, message_id)
        except Exception:           # allaqachon o'chirilgan yoki 48 soatdan eski
            pass


async def _say(message: Message, state: FSMContext, text: str, **kwargs) -> Message:
    """Yangi bosqich: eski savol-javoblar o'chadi, yangi savol yuboriladi."""
    await _forget(message.bot, message.chat.id, state)
    sent = await message.answer(text, **kwargs)
    await _track(state, sent)
    return sent


async def _note(message: Message, state: FSMContext, text: str, **kwargs) -> Message:
    """Shu bosqich ichidagi izoh yoki xato: keyingi bosqichda o'chadi."""
    sent = await message.answer(text, **kwargs)
    await _track(state, sent)
    return sent


@router.message(F.text == "📤 Reklama yuborish")
async def handle_broadcast_start(message: Message, state: FSMContext):
    """Start advertisement broadcast"""
    if not is_admin(message.from_user.id):
        return

    await _forget(message.bot, message.chat.id, state)
    await state.clear()
    await _track(state, message)
    await _note(
        message, state,
        "📢 Reklama yuborish\n\n"
        "Reklama materialini yuboring:\n"
        "📝 Matn\n🖼 Rasm\n🎥 Video\n📄 Fayl\n🎞 GIF\n🎙 Ovozli xabar / 🎵 Audio\n\n"
        "Keyin matnni tuzatish, tugma qo'shish va tasdiqlash so'raladi — "
        "tasdiqlamaguncha hech kimga yuborilmaydi."
    )
    await state.set_state(AdminStates.waiting_for_broadcast_message)


def _admin_menu_labels() -> set:
    try:
        from bot.keyboards import get_admin_keyboard

        return {b.text for row in get_admin_keyboard().keyboard for b in row}
    except Exception:
        return set()


_KIND_LABEL = {"text": "Matn", "photo": "Rasm", "video": "Video", "document": "Fayl",
               "animation": "GIF", "voice": "Ovozli xabar", "audio": "Audio"}
_MEDIA_KEYS = {"photo": "photo_id", "video": "video_id", "document": "document_id",
               "animation": "animation_id", "voice": "voice_id", "audio": "audio_id"}
TEXT_LIMIT, CAPTION_LIMIT = 4096, 1024


def _ad_text(data: dict) -> str:
    """Reklamaning hozirgi matni (HTML): matn xabarda — o'zi, mediada — izoh (caption)."""
    return (data.get("message_text") if data.get("message_type") == "text"
            else data.get("caption")) or ""


def _plain_len(html_text: str) -> int:
    return len(_html.unescape(re.sub(r"<[^>]+>", "", html_text or "")))


@router.message(AdminStates.waiting_for_broadcast_message)
async def handle_broadcast_message(message: Message, state: FSMContext):
    """Reklama materiali: matn, rasm, video, fayl, GIF, ovoz yoki audio."""
    if not is_admin(message.from_user.id):
        return
    await _track(state, message)

    # Admin menyusidagi tugma (masalan "📊 Statistika") reklama matni bo'lib
    # qolmasin: ilgari shunday xabar hammaga ketib qolgan.
    if message.text and message.text.strip() in _admin_menu_labels():
        await _note(message, state, "⚠️ Bu admin menyusi tugmasi, reklama matni emas. Reklama materialini "
                                    "yuboring yoki /start bosib chiqing.")
        return

    # Matn va izoh HTML ko'rinishida saqlanadi: qalin, havola va boshqa
    # formatlash yo'qolmaydi (oddiy `text` ularni tashlab yuborardi).
    rich = message.html_text or ""
    if message.text:
        kind, fields = "text", {"message_text": rich}
    elif message.photo:
        kind, fields = "photo", {"photo_id": message.photo[-1].file_id, "caption": rich}
    elif message.video:
        kind, fields = "video", {"video_id": message.video.file_id, "caption": rich}
    elif message.document:
        kind, fields = "document", {"document_id": message.document.file_id, "caption": rich}
    elif message.animation:
        kind, fields = "animation", {"animation_id": message.animation.file_id, "caption": rich}
    elif message.voice:
        kind, fields = "voice", {"voice_id": message.voice.file_id, "caption": rich}
    elif message.audio:
        kind, fields = "audio", {"audio_id": message.audio.file_id, "caption": rich}
    else:
        await _note(message, state, "❌ Ushbu turdagi kontent qo'llab-quvvatlanmaydi.")
        return

    await state.update_data(message_type=kind, buttons=[], target=None,
                            return_confirm=False, **fields)
    await _text_step(message, state)


# ───────── 2. Matn: ko'rish, tuzatish yoki qo'shish

def _text_keyboard(kind: str, has_text: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if kind == "text" or has_text:
        kb.add(InlineKeyboardButton(text="✅ Matn to'g'ri — davom etish", callback_data="adtxt_ok"))
        kb.add(InlineKeyboardButton(text="✏️ Matnni tahrirlash", callback_data="adtxt_edit"))
        if kind != "text":
            kb.add(InlineKeyboardButton(text="🗑 Matnsiz yuborish", callback_data="adtxt_none"))
    else:
        kb.add(InlineKeyboardButton(text="✍️ Matn qo'shish", callback_data="adtxt_edit"))
        kb.add(InlineKeyboardButton(text="⏭ Matnsiz davom etish", callback_data="adtxt_ok"))
    kb.add(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcancel"))
    kb.adjust(1)
    return kb.as_markup()


async def _text_step(message: Message, state: FSMContext):
    """Reklama ko'rinishini (matn bilan) ko'rsatib, matn to'g'rimi deb so'raydi."""
    data = await state.get_data()
    kind = data.get("message_type", "text")
    text = _ad_text(data)
    await state.set_state(AdminStates.waiting_for_broadcast_text)
    await _forget(message.bot, message.chat.id, state)
    try:
        await _track(state, await _send_ad(message.bot, message.chat.id, data))
    except Exception as exc:
        return await _ask_new_text(message, state,
                                   f"❌ Matnda xato (Telegram qabul qilmadi): {exc}\n\n")
    if kind == "text":
        prompt = "👆 Reklama matni shunday ko'rinadi. To'g'rimi yoki tahrirlaysizmi?"
    elif text:
        prompt = (f"👆 {_KIND_LABEL[kind]} ostidagi matn shunday ko'rinadi. "
                  "To'g'rimi, tahrirlaysizmi yoki matnsiz yuboramizmi?")
    else:
        prompt = f"👆 {_KIND_LABEL[kind]} ostiga matn qo'shasizmi? Hozir matn yo'q."
    await _note(message, state, prompt, reply_markup=_text_keyboard(kind, bool(text)))


async def _ask_new_text(message: Message, state: FSMContext, prefix: str = ""):
    data = await state.get_data()
    kind = data.get("message_type", "text")
    limit = TEXT_LIMIT if kind == "text" else CAPTION_LIMIT
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adtxt_back"))
    kb.add(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcancel"))
    kb.adjust(1)
    hint = ("Yuqoridagi xabarni nusxalab, o'zgartirib yuborishingiz mumkin. "
            if _ad_text(data) else "")
    await _say(message, state,
               f"{prefix}✏️ Yangi matnni yuboring (eng ko'pi bilan {limit} belgi).\n"
               f"{hint}Qalin, kursiv va havolalar saqlanadi.",
               reply_markup=kb.as_markup())


@router.callback_query(F.data == "adtxt_edit", AdminStates.waiting_for_broadcast_text)
async def handle_ad_text_edit(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _ask_new_text(callback.message, state)


@router.callback_query(F.data == "adtxt_back", AdminStates.waiting_for_broadcast_text)
async def handle_ad_text_back(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _text_step(callback.message, state)


@router.message(AdminStates.waiting_for_broadcast_text)
async def handle_ad_text_input(message: Message, state: FSMContext):
    """Admin yangi matn yubordi: tekshiriladi, saqlanadi va natija ko'rsatiladi."""
    if not is_admin(message.from_user.id):
        return
    await _track(state, message)
    if not message.text:
        await _note(message, state, "❌ Matn yuboring (rasm yoki fayl emas). Reklama materialini o'zgartirish "
                                    "uchun «❌ Bekor qilish» va qayta boshlang.")
        return
    data = await state.get_data()
    kind = data.get("message_type", "text")
    limit = TEXT_LIMIT if kind == "text" else CAPTION_LIMIT
    rich = message.html_text or ""
    if _plain_len(rich) > limit:
        await _note(message, state,
                    f"❌ Matn juda uzun: {_plain_len(rich)} belgi, ruxsat — {limit}. Qisqartirib qayta yuboring.")
        return
    field = "message_text" if kind == "text" else "caption"
    await state.update_data(**{field: rich})
    await _text_step(message, state)


async def _after_text(message: Message, state: FSMContext, db: Database):
    data = await state.get_data()
    if data.get("return_confirm"):
        await _show_confirm(message, state, db)
    else:
        await _ask_buttons(message, state)


@router.callback_query(F.data.in_({"adtxt_ok", "adtxt_none"}), AdminStates.waiting_for_broadcast_text)
async def handle_ad_text_ok(callback: CallbackQuery, state: FSMContext, db: Database):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    if callback.data == "adtxt_none":
        await state.update_data(caption="")
    data = await state.get_data()
    if data.get("message_type") == "text" and not _plain_len(data.get("message_text")):
        await _note(callback.message, state, "❌ Matn bo'sh bo'lmasin.")
        return
    await _after_text(callback.message, state, db)


# ───────── 3. Tugmalar

async def _ask_buttons(message: Message, state: FSMContext):
    data = await state.get_data()
    buttons = data.get("buttons") or []
    await state.set_state(AdminStates.waiting_for_broadcast_buttons)
    if buttons:
        text = _buttons_summary(buttons)
    else:
        text = ("🔘 Reklama ostiga tugma qo'shasizmi?\n\n"
                "Tugma sayt, kanal, bot yoki botning o'z bo'limiga olib borishi mumkin.")
    await _say(message, state, text, reply_markup=get_broadcast_buttons_keyboard(len(buttons)))


def _buttons_summary(buttons: list) -> str:
    if not buttons:
        return "Hozircha tugma yo'q."
    lines = []
    for number, item in enumerate(buttons, 1):
        where = (item["value"] if item["kind"] == "url"
                 else "botning «" + ad_buttons.target_name(item["value"]) + "» bo'limi")
        lines.append(f"{number}. {item['text']}  →  {where}")
    return "Tugmalar:\n" + "\n".join(lines)


async def _show_buttons_menu(message: Message, state: FSMContext, header: str = ""):
    """Hozirgi tugmalar ro'yxati va keyingi amal tugmalari."""
    data = await state.get_data()
    buttons = data.get("buttons") or []
    await state.set_state(AdminStates.waiting_for_broadcast_buttons)
    await _say(message, state, header + _buttons_summary(buttons),
               reply_markup=get_broadcast_buttons_keyboard(len(buttons)))


@router.callback_query(F.data == "adbtn_add", StateFilter(
    AdminStates.waiting_for_broadcast_buttons, AdminStates.waiting_for_ad_button_url,
    AdminStates.waiting_for_ad_button_label))
async def handle_broadcast_buttons_add(callback: CallbackQuery, state: FSMContext):
    """Tugma turini tanlash: havola yoki ichki bo'lim."""
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    data = await state.get_data()
    if len(data.get("buttons") or []) >= ad_buttons.MAX_BUTTONS:
        await _note(callback.message, state, f"❌ Tugmalar {ad_buttons.MAX_BUTTONS} tadan oshmasin.")
        return
    await state.set_state(AdminStates.waiting_for_broadcast_buttons)
    await _say(callback.message, state, "Tugma nimaga olib borsin?", reply_markup=get_broadcast_button_type_keyboard())


@router.callback_query(F.data == "adbtn_back", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_buttons_back(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _show_buttons_menu(callback.message, state)


@router.callback_query(F.data == "adbtn_skip", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_buttons_skip(callback: CallbackQuery, state: FSMContext, db: Database):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await state.update_data(buttons=[])
    await _after_buttons(callback.message, state, db)


@router.callback_query(F.data == "adbtn_type_url", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_button_url_type(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    me = await callback.bot.me()
    await state.set_state(AdminStates.waiting_for_ad_button_url)
    await _say(
        callback.message, state,
        "🔗 Manzilni yuboring (sayt, kanal yoki bot):\n\n"
        "• Sayt: <code>https://example.uz</code>\n"
        "• Kanal: <code>https://t.me/kanal_nomi</code>\n"
        f"• Bot: <code>@{me.username}</code>",
        parse_mode="HTML")


@router.message(AdminStates.waiting_for_ad_button_url, F.text)
async def handle_broadcast_button_url(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await _track(state, message)
    url = ad_buttons.normalize_link(message.text)
    if not url:
        await _note(message, state, "❌ Manzil tushunarsiz. Sayt (https://...), kanal (t.me/...) yoki @nom yuboring.")
        return
    await state.update_data(pending={"kind": "url", "value": url})
    await state.set_state(AdminStates.waiting_for_ad_button_label)
    await _say(
        message, state,
        "✏️ Tugma ustiga yoziladigan nomni yozing.\n"
        "Foydalanuvchi faqat shu nomni ko'radi, manzilni emas.\n\n"
        "Masalan: «Saytga o'tish», «Kanalga obuna bo'lish»")


@router.callback_query(F.data == "adbtn_type_menu", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_button_menu_type(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _say(callback.message, state, "📲 Qaysi bo'limga olib borsin?", reply_markup=get_broadcast_sections_keyboard())


@router.callback_query(F.data.startswith("adbtn_pick:"), AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_button_pick(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    key = callback.data.split(":", 1)[1]
    if key not in ad_buttons.TARGETS:
        await callback.answer("Bunday bo'lim yo'q", show_alert=True)
        return
    await callback.answer()
    kind = "menu" if ad_buttons.TARGETS[key][0] == "menu" else "cb"
    await state.update_data(pending={"kind": kind, "value": key})
    await state.set_state(AdminStates.waiting_for_ad_button_label)
    name = ad_buttons.target_name(key)
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text=f"«{name}» deb qoldirish", callback_data="adbtn_defname"))
    await _say(callback.message, state,
               "✏️ Tugma ustiga yoziladigan nomni yozing yoki bo'lim nomini qoldiring:",
               reply_markup=kb.as_markup())


async def _finish_button(message: Message, state: FSMContext, label: str):
    data = await state.get_data()
    pending = data.get("pending")
    if not pending:
        return await _show_buttons_menu(message, state)
    buttons = list(data.get("buttons") or [])
    buttons.append({"text": label, "kind": pending["kind"], "value": pending["value"]})
    await state.update_data(buttons=buttons, pending=None)
    await _show_buttons_menu(message, state, "✅ Tugma qo'shildi.\n\n")


@router.callback_query(F.data == "adbtn_defname", AdminStates.waiting_for_ad_button_label)
async def handle_broadcast_button_defname(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    pending = (await state.get_data()).get("pending") or {}
    key = pending.get("value")
    if key not in ad_buttons.TARGETS:
        return await _show_buttons_menu(callback.message, state)
    await _finish_button(callback.message, state, ad_buttons.target_name(key)[:ad_buttons.MAX_LABEL])


@router.message(AdminStates.waiting_for_ad_button_label, F.text)
async def handle_broadcast_button_label(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await _track(state, message)
    label = message.text.strip()
    if not label or len(label) > ad_buttons.MAX_LABEL:
        await _note(message, state, f"❌ Nom 1–{ad_buttons.MAX_LABEL} belgi bo'lsin. Qaytadan yozing.")
        return
    await _finish_button(message, state, label)


@router.callback_query(F.data == "adbtn_undo", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_button_undo(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    data = await state.get_data()
    buttons = list(data.get("buttons") or [])
    if buttons:
        buttons.pop()
        await state.update_data(buttons=buttons)
    await _show_buttons_menu(callback.message, state)


@router.callback_query(F.data == "adbtn_done", AdminStates.waiting_for_broadcast_buttons)
async def handle_broadcast_buttons_done(callback: CallbackQuery, state: FSMContext, db: Database):
    """Tugmalar tayyor: tasdiqlashga (yoki auditoriyani tanlashga) o'tiladi."""
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    data = await state.get_data()
    if not (data.get("buttons") or []):
        await _note(callback.message, state,
                    "Avval kamida bitta tugma qo'shing yoki «Tugmasiz davom etish»ni bosing.")
        return
    await _after_buttons(callback.message, state, db)


async def _after_buttons(message: Message, state: FSMContext, db: Database):
    data = await state.get_data()
    if data.get("target") and data.get("return_confirm"):
        await _show_confirm(message, state, db)
    else:
        await _ask_broadcast_target(message, state)


async def _ask_broadcast_target(message: Message, state: FSMContext):
    await _say(message, state, "👥 Kimga reklama yuborilsin?", reply_markup=get_broadcast_target_keyboard())
    await state.set_state(AdminStates.waiting_for_broadcast_target)


async def _send_ad(bot, chat_id: int, data: dict, markup=None):
    """Reklamani bitta chatga yuboradi (turiga qarab); xato bo'lsa — istisno."""
    kind = data.get('message_type', 'text')
    caption = data.get('caption') or None
    if kind == "text":
        return await bot.send_message(chat_id, data['message_text'], reply_markup=markup,
                                      parse_mode="HTML", disable_web_page_preview=False)
    senders = {
        "photo": (bot.send_photo, "photo", "photo_id"),
        "video": (bot.send_video, "video", "video_id"),
        "document": (bot.send_document, "document", "document_id"),
        "animation": (bot.send_animation, "animation", "animation_id"),
        "voice": (bot.send_voice, "voice", "voice_id"),
        "audio": (bot.send_audio, "audio", "audio_id"),
    }
    send, param, key = senders[kind]
    return await send(chat_id, **{param: data[key]}, caption=caption,
                      parse_mode="HTML", reply_markup=markup)


# ───────── 4. Auditoriya va yakuniy tasdiqlash

async def _target_users(db: Database, target: str) -> list:
    # Telegramsiz (sayt) akkauntlar va admin qo'shgan vaqtinchalik qatorlarga xabar yuborib bo'lmaydi.
    users = [u for u in await db.get_all_users() if u.telegram_id > 0]
    if target == "active":      # oxirgi 30 kunda botdan foydalanganlar
        cutoff = datetime.now() - timedelta(days=30)
        return [u for u in users if u.updated_at >= cutoff]
    return users


_TARGET_LABEL = {"all": "Hamma", "active": "Faqat faollar (30 kun)"}


@router.callback_query(F.data.startswith("broadcast_"), AdminStates.waiting_for_broadcast_target)
async def handle_broadcast_target(callback: CallbackQuery, state: FSMContext, db: Database):
    """Auditoriya tanlandi: reklama hali YUBORILMAYDI — tasdiqlash so'raladi."""
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    target = callback.data.split("_", 1)[1]
    if target not in _TARGET_LABEL:
        return
    await state.update_data(target=target)
    await _show_confirm(callback.message, state, db)


def _confirm_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="✅ Tasdiqlash va yuborish", callback_data="adok"))
    kb.row(InlineKeyboardButton(text="✏️ Matn", callback_data="adedit_text"),
           InlineKeyboardButton(text="🔘 Tugmalar", callback_data="adedit_btn"),
           InlineKeyboardButton(text="👥 Kimga", callback_data="adedit_aud"))
    kb.row(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcancel"))
    return kb.as_markup()


async def _show_confirm(message: Message, state: FSMContext, db: Database):
    """Yakuniy ko'rinish (tugmalar bilan) + xulosa + «Tasdiqlash»."""
    data = await state.get_data()
    buttons = data.get("buttons") or []
    await _forget(message.bot, message.chat.id, state)
    try:
        await _track(state, await _send_ad(message.bot, message.chat.id, data, ad_buttons.markup(buttons)))
    except Exception as exc:
        # Masalan, Telegram havolani qabul qilmagan: foydalanuvchilarga ketguncha bilinadi.
        await _note(
            message, state,
            f"❌ Telegram reklamani qabul qilmadi: {exc}\n\n"
            "Odatda sabab — noto'g'ri tugma manzili yoki matndagi xato. Tugmalarni tekshiring.",
            reply_markup=get_broadcast_buttons_keyboard(len(buttons)))
        await state.set_state(AdminStates.waiting_for_broadcast_buttons)
        return
    target = data.get("target") or "all"
    count = len(await _target_users(db, target))
    kind = data.get("message_type", "text")
    text = _ad_text(data)
    await state.update_data(return_confirm=True)
    await state.set_state(AdminStates.waiting_for_broadcast_confirm)
    await _note(
        message, state,
        "📢 <b>Reklamani tasdiqlang</b>\n\n"
        f"📎 Tur: {_KIND_LABEL.get(kind, kind)}\n"
        f"📝 Matn: {'bor, ' + str(_plain_len(text)) + ' belgi' if text else 'yo‘q'}\n"
        f"🔘 Tugmalar: {len(buttons)} ta\n"
        f"👥 Kimga: {_TARGET_LABEL.get(target, target)} — <b>{count}</b> ta foydalanuvchi\n\n"
        "👆 Yuqoridagi reklama aynan shunday yuboriladi. Yuboraylikmi?",
        parse_mode="HTML", reply_markup=_confirm_keyboard())


@router.callback_query(F.data == "adedit_text", AdminStates.waiting_for_broadcast_confirm)
async def handle_ad_edit_text(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _text_step(callback.message, state)


@router.callback_query(F.data == "adedit_btn", AdminStates.waiting_for_broadcast_confirm)
async def handle_ad_edit_buttons(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _ask_buttons(callback.message, state)


@router.callback_query(F.data == "adedit_aud", AdminStates.waiting_for_broadcast_confirm)
async def handle_ad_edit_audience(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await _ask_broadcast_target(callback.message, state)


@router.callback_query(F.data == "adcancel", StateFilter(
    AdminStates.waiting_for_broadcast_message, AdminStates.waiting_for_broadcast_text,
    AdminStates.waiting_for_broadcast_buttons, AdminStates.waiting_for_ad_button_url,
    AdminStates.waiting_for_ad_button_label, AdminStates.waiting_for_broadcast_target,
    AdminStates.waiting_for_broadcast_confirm))
async def handle_ad_cancel(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await _forget(callback.bot, callback.message.chat.id, state)
    await state.clear()
    await callback.answer("Bekor qilindi")
    await callback.message.answer("❌ Reklama bekor qilindi. Hech kimga yuborilmadi.")


@router.callback_query(F.data == "adok", AdminStates.waiting_for_broadcast_confirm)
async def handle_ad_confirmed(callback: CallbackQuery, state: FSMContext, db: Database):
    """Tasdiqlandi — yuboriladi. Holat DARHOL tozalanadi: ikkinchi bosish qayta yubormaydi."""
    if not is_admin(callback.from_user.id):
        return
    data = await state.get_data()
    await state.clear()
    await callback.answer()
    # Tayyorlash bosqichlarining xabarlari o'chadi: chatda faqat yuborish natijasi qoladi.
    for message_id in data.get("ad_msgs") or []:
        try:
            await callback.bot.delete_message(callback.message.chat.id, message_id)
        except Exception:
            pass
    users = await _target_users(db, data.get("target") or "all")
    progress = await callback.message.answer(f"📢 Yuborilmoqda... 0/{len(users)}")
    sent, failed, blocked = await _deliver(callback.bot, users, data, progress)
    kind = data.get("message_type", "text")
    await progress.edit_text(
        "✅ Reklama yuborish yakunlandi:\n\n"
        f"📊 Tur: {_KIND_LABEL.get(kind, kind)}\n"
        f"✅ {sent} ta yuborildi\n"
        f"🚫 {blocked} ta botni to'sib qo'ygan\n"
        f"❌ {failed} ta xato bilan yetmadi")


async def _deliver(bot, users: list, data: dict, progress=None):
    """Hammaga yuboradi. Telegram cheklovlariga (flood) rioya qiladi.

    Qaytaradi: (yuborildi, xato, to'sib qo'ygan).
    """
    markup = ad_buttons.markup(data.get("buttons") or [])
    sent = failed = blocked = 0
    for index, user in enumerate(users, 1):
        for attempt in range(2):
            try:
                await _send_ad(bot, user.telegram_id, data, markup)
                sent += 1
                break
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after + 1)
                continue
            except TelegramForbiddenError:
                blocked += 1
                break
            except Exception as exc:
                logger.error(f"Failed to send ad to {user.telegram_id}: {exc}")
                failed += 1
                break
        else:
            failed += 1
        await asyncio.sleep(0.04)          # ~25 xabar/soniya — Telegram chegarasidan past
        if progress is not None and index % 100 == 0:
            try:
                await progress.edit_text(f"📢 Yuborilmoqda... {index}/{len(users)}")
            except Exception:
                pass
    return sent, failed, blocked


@router.callback_query(F.data.startswith(("adtxt_", "adedit_", "adok", "adcancel")))
async def handle_stale_ad_button(callback: CallbackQuery):
    """Eskirgan tugma (masalan, reklama allaqachon yuborilgan yoki bekor qilingan)."""
    await callback.answer("Bu tugma eskirgan. «📤 Reklama yuborish»dan qayta boshlang.", show_alert=True)


@router.callback_query(F.data.startswith("ad:"))
async def handle_ad_menu_button(callback: CallbackQuery, state: FSMContext, db: Database,
                                dispatcher: Dispatcher):
    """Reklamadagi ichki tugma: foydalanuvchi uchun botning shu bo'limi ochiladi.

    Pastki menyudagi tugma bosilgandek ishlaydi: tugma matni foydalanuvchi
    yozgan xabar sifatida botning o'z oqimiga beriladi — obuna tekshiruvi,
    to'lov va boshqa hamma qoidalar o'zgarishsiz qo'llanadi.
    """
    key = callback.data.split(":", 1)[1]
    user = await db.get_user(callback.from_user.id)
    await callback.answer()
    await ad_buttons.open_section(callback, state, dispatcher, key, user.language if user else "uz")


async def _feature_keyboard(db):
    """Helper: build feature management keyboard with current statuses."""
    from bot.keyboards import get_feature_management_keyboard as _kb
    from services import sub_bots
    if sub_bots.current() is not None:
        # Qo'shimcha bot admini: faqat start bonus, AI o'ylashi, qayta jalb va juma bonusi.
        from bot.keyboards import get_sub_bot_feature_keyboard
        return get_sub_bot_feature_keyboard(
            await db.get_feature_status("startup_bonus"), await db.get_feature_status("ai_reasoning"),
            await db.get_feature_status(reengage.FEATURE), await db.get_feature_status(reengage.FEATURE_WEEKLY))
    startup = await db.get_feature_status("startup_bonus")
    mahsus = await db.get_feature_status("mahsus_ishlanma")
    receipt_ai = await db.get_feature_status("receipt_ai")
    from services.premium_presentation.slide_anim import FEATURE as TEXT_ANIM
    from services.thanks_anim import FEATURE as THANKS_ANIM
    return _kb(startup, mahsus, receipt_ai, await db.get_feature_status(reengage.FEATURE),
               await db.get_feature_status(reengage.FEATURE_OLD),
               await db.get_feature_status(THANKS_ANIM, default=True),
               await db.get_feature_status(TEXT_ANIM, default=False),
               await db.get_feature_status(reengage.FEATURE_WEEKLY),
               await db.get_feature_status("receipt_full_auto"),
               click_enabled=await db.get_feature_status("click_pay"),
               payme_enabled=await db.get_feature_status("payme_pay"),
               uzum_enabled=await db.get_feature_status("uzum_pay"),
               reasoning_enabled=await db.get_feature_status("ai_reasoning"),
               site_mode_enabled=await db.get_feature_status("bot_site_mode", default=False),
               site_card_enabled=await db.get_feature_status("site_card_pay"))

_FEATURES_TITLE = (
    "🎛 Funksiyalar boshqaruvi\n\n"
    "Quyidagi funksiyalarni yoqish/o'chirish mumkin:"
)

@router.message(F.text == "🎛 Funksiyalar boshqaruvi")
async def handle_feature_management(message: Message, db: Database):
    """Handle feature management request"""
    if not is_admin(message.from_user.id):
        return
    kb = await _feature_keyboard(db)
    await message.answer(_FEATURES_TITLE, reply_markup=kb)

@router.callback_query(F.data.startswith("toggle_startup_bonus_"))
async def toggle_startup_bonus(callback: CallbackQuery, db: Database):
    """Toggle startup bonus feature"""
    if not is_admin(callback.from_user.id):
        return
    action = callback.data.split("_")[3]
    new_status = action == "on"
    await db.set_feature_status("startup_bonus", new_status)
    status_text = "yoqildi" if new_status else "o'chirildi"
    await callback.answer(f"🎁 Start bonus {status_text}!")
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)

@router.callback_query(F.data.startswith(("toggle_reengage_on", "toggle_reengage_off",
                                          "toggle_reengage_old_on", "toggle_reengage_old_off",
                                          "toggle_reengage_weekly_on", "toggle_reengage_weekly_off")))
async def toggle_reengage(callback: CallbackQuery, db: Database):
    """Qayta jalb xabarlari (hammasi) yoki faqat eski bazaga to'lqinni yoqish/o'chirish."""
    if not is_admin(callback.from_user.id):
        return
    name, action = callback.data[len("toggle_"):].rsplit("_", 1)
    await db.set_feature_status(name, action == "on")
    label = {reengage.FEATURE_OLD: "Eski bazaga xabarlar",
             reengage.FEATURE_WEEKLY: "Juma bonusi"}.get(name, "Qayta jalb xabarlari")
    await callback.answer(f"🔁 {label} {'yoqildi' if action == 'on' else 'ochirildi'}".replace("ochirildi", "o'chirildi"))
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.message(F.text == "🔁 Qayta jalb")
async def handle_reengage_report(message: Message, db: Database):
    """Faol bo'lmagan mijozlarga ketgan xabarlar natijasi (30 kun)."""
    if not is_admin(message.from_user.id):
        return
    on = await db.get_feature_status(reengage.FEATURE)
    old = await db.get_feature_status(reengage.FEATURE_OLD)
    weekly = await db.get_feature_status(reengage.FEATURE_WEEKLY)
    head = (f"Holat: {'🟢 yoqilgan' if on else '🔴 ochirilgan'}; eski baza: "
            f"{'🟢 yoqilgan' if old else '🔴 ochirilgan'} (kuniga {reengage.OLD_DAILY} kishigacha)\n"
            f"💎 Juma bonusi: {'🟢 yoqilgan' if weekly else '🔴 ochirilgan'} (yarmiga ertalab, yarmiga kechqurun)\n"
            "Yoqish/o'chirish — «🎛 Funksiyalar boshqaruvi».\n\n").replace("ochirilgan", "o'chirilgan")
    await message.answer(head + await reengage.report(), parse_mode="HTML")


@router.callback_query(F.data.startswith("toggle_receipt_ai_"))
async def toggle_receipt_ai(callback: CallbackQuery, db: Database):
    """To'lov cheklarini AI bilan tekshirishni butunlay yoqish/o'chirish.

    O'chiq: har chek (bot ham, sayt ham) AI'siz to'g'ridan-to'g'ri adminga tugmalar bilan boradi.
    """
    if not is_admin(callback.from_user.id):
        return
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status("receipt_ai", new_status)
    await callback.answer("🧾 To'lovda AI tekshiruv yoqildi!" if new_status
                          else "🧾 AI tekshiruv o'chirildi: cheklar to'g'ridan-to'g'ri adminga boradi.",
                          show_alert=not new_status)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_receipt_full_"))
async def toggle_receipt_full(callback: CallbackQuery, db: Database):
    """To'liq avtomatik to'lov: AI chekni o'zi tasdiqlaydi yoki kamchiliklarini aytib rad etadi.

    O'chiq: AI chekni o'qiydi, lekin haqiqiy cheklar avvalgidek adminga tasdiqlash uchun boradi.
    """
    if not is_admin(callback.from_user.id):
        return
    from services.receipts.flow import FULL_FEATURE
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(FULL_FEATURE, new_status)
    await callback.answer("🤖 To'liq avto to'lov yoqildi: AI o'zi tasdiqlaydi yoki sababini aytib rad etadi."
                          if new_status else "🤖 To'liq avto to'lov o'chirildi: cheklar admin tasdig'iga boradi.",
                          show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_site_card_"))
async def toggle_site_card(callback: CallbackQuery, db: Database):
    """Saytda (edufayl.org) kartaga o'tkazma + chek yuklashni yoqish/o'chirish — masalan, kechasi uxlashdan oldin.

    O'chiq: saytdagi hamyonda karta raqamlari va chek yuklash ko'rinmaydi, chek qabul qilinmaydi; Click/Payme/Uzum
    ishlayveradi. Bot va 3D Slides to'lovlariga ta'sir qilmaydi. Yuborilib bo'lgan cheklar avvalgidek ko'rib chiqiladi.
    """
    if not is_admin(callback.from_user.id):
        return
    from services.receipts.web import CARD_FEATURE
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(CARD_FEATURE, new_status)
    await callback.answer("🏦 Saytda kartaga to'lov yoqildi." if new_status else
                          "🏦 Saytda kartaga to'lov o'chirildi: mijozlar Click/Payme/Uzum orqali to'laydi. "
                          "Ertalab shu tugma bilan qayta yoqing.", show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_click_pay_"))
async def toggle_click_pay(callback: CallbackQuery, db: Database):
    """Click orqali to'lovni yoqish/o'chirish (bot va sayt).

    O'chiq: mijozlarga Click tugmasi ko'rsatilmaydi, darhol karta orqali to'lov ko'rsatmasi chiqadi.
    Allaqachon boshlangan Click to'lovlari baribir yakunlanadi va balansga tushadi.
    """
    if not is_admin(callback.from_user.id):
        return
    from services import click_pay
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(click_pay.FEATURE, new_status)
    if new_status and not click_pay.enabled():
        text = "⚡ Click yoqildi, lekin .env da Click kalitlari yo'q — tugma baribir chiqmaydi."
    elif new_status:
        text = "⚡ Click orqali to'lov yoqildi!"
    else:
        text = "⚡ Click o'chirildi: mijozlar faqat karta orqali to'laydi."
    await callback.answer(text, show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data == "features_close")
async def close_feature_management(callback: CallbackQuery):
    """«Funksiyalar boshqaruvi» panelini yopadi: xabar o'chadi, tugmalar chatda qolmaydi."""
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        # 48 soatdan eski xabarni o'chirib bo'lmaydi — hech bo'lmasa tugmalarni olib tashlaymiz.
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass


@router.callback_query(F.data.startswith("toggle_ai_reasoning_"))
async def toggle_ai_reasoning(callback: CallbackQuery, db: Database):
    """Taqdimot va hujjatlardagi "o'ylaydigan" AI: 18% o'ylash yoki o'ylamaslik. Qayta ishga tushirish shart emas."""
    if not is_admin(callback.from_user.id):
        return
    from services.premium_presentation import llm_client as premium_llm
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status("ai_reasoning", new_status)   # qo'shimcha botda — faqat shu botniki
    from services import sub_bots
    if sub_bots.current() is None:
        premium_llm.set_reasoning(new_status)
    await callback.answer("🧠 AI o'ylashi yoqildi: javob chegarasining 18% i." if new_status
                          else "🧠 AI o'ylamaydi: tezroq va arzonroq, murakkab hisoblarda sifat biroz pasayishi mumkin.",
                          show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_site_mode_"))
async def toggle_site_mode(callback: CallbackQuery, db: Database):
    """Sayt rejimi: yoqilsa xizmat tugmalari saytda ochiladi (botda to'lov yo'q); o'chirilsa hammasi botda, avvalgidek."""
    if not is_admin(callback.from_user.id):
        return
    from services import site_mode
    new_status = callback.data.split("_")[-1] == "on"
    await site_mode.set(db, new_status)
    if new_status:
        text = ("🌐 Sayt rejimi yoqildi.\n\nXizmat tugmalari endi saytda ochiladi, botda to'lov ko'rinmaydi. "
                "Mijozlar menyusi keyingi xabarda yangilanadi. Qaytarish — shu tugmani yana bosing.")
    else:
        text = "🤖 Sayt rejimi o'chirildi: hammasi yana botning o'zida, to'lovlar bilan (avvalgidek)."
    await callback.answer(text, show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_uzum_pay_"))
async def toggle_uzum_pay(callback: CallbackQuery, db: Database):
    """Uzum orqali to'lov tugmasini yoqish/o'chirish (bot va sayt). Uzum webhooklari baribir ishlaydi."""
    if not is_admin(callback.from_user.id):
        return
    import config
    from services import uzum_pay
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(uzum_pay.FEATURE, new_status)
    if new_status and not uzum_pay.enabled():
        text = "🟣 Uzum yoqildi, lekin .env da Uzum sozlamalari yo'q — tugma baribir chiqmaydi."
    elif new_status and config.UZUM_TEST:
        text = "🟣 Uzum yoqildi, lekin UZUM_TEST=1 — sinov tugaguncha tugma chiqmaydi."
    elif new_status:
        text = "🟣 Uzum orqali to'lov yoqildi!"
    else:
        text = "🟣 Uzum o'chirildi."
    await callback.answer(text, show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_payme_pay_"))
async def toggle_payme_pay(callback: CallbackQuery, db: Database):
    """Payme orqali to'lovni yoqish/o'chirish (bot va sayt). Boshlangan to'lovlar baribir yakunlanadi."""
    if not is_admin(callback.from_user.id):
        return
    from services import payme_pay
    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(payme_pay.FEATURE, new_status)
    if new_status and not payme_pay.enabled():
        text = "💠 Payme yoqildi, lekin .env da Payme kalitlari yo'q — tugma baribir chiqmaydi."
    elif new_status:
        text = "💠 Payme orqali to'lov yoqildi!"
    else:
        text = "💠 Payme o'chirildi."
    await callback.answer(text, show_alert=True)
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("rcpt_force_"))
async def force_approve_rejected(callback: CallbackQuery, db: Database):
    """AI rad etgan to'lovni admin baribir tasdiqlaydi (mijoz adminga murojaat qilganda).

    To'lov faqat bir marta qayta ochiladi: ikki admin bir vaqtda bossa ham pul bir marta qo'shiladi.
    """
    if not is_admin(callback.from_user.id):
        return
    from services.receipts import store as receipt_store
    payment_id = int(callback.data.rsplit("_", 1)[1])
    try:
        if not await receipt_store.reopen_rejected(payment_id):
            payment = await db.get_payment_by_id(payment_id)
            await callback.answer(f"❌ Bu to'lov allaqachon {payment.status if payment else 'topilmadi'} holatida.",
                                  show_alert=True)
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                pass
            return
        payment = await db.get_payment_by_id(payment_id)
        user = await credit_approved_payment(callback.bot, db, payment)
        admin_name = callback.from_user.username or callback.from_user.full_name
        await callback.answer("✅ Tasdiqlandi, pul mijoz hisobiga qo'shildi.")
        verdict = payment_verdict_line(True, admin_name, payment.amount)
        try:
            await callback.message.edit_text((callback.message.text or "") + "\n\n" + verdict, parse_mode=None)
        except Exception:
            pass
        # Boshqa adminlardagi shu kartochka tugmasi ham yopiladi.
        await close_payment_buttons(callback.bot, payment_id, verdict=verdict,
                                    keep=(callback.message.chat.id, callback.message.message_id))
        logger.info("AI rad etgan to'lov %s admin %s tomonidan tasdiqlandi (mijoz %s)",
                    payment_id, admin_name, user.telegram_id if user else "?")
    except Exception as e:
        logger.error(f"Error force-approving payment {payment_id}: {e}", exc_info=True)
        await callback.answer("❌ Xatolik yuz berdi.")


@router.callback_query(F.data.startswith("toggle_thanks_anim_"))
async def toggle_thanks_anim(callback: CallbackQuery, db: Database):
    """Taqdimot sozlamalarida «🎬 Rahmat» personajini tanlash qadamini ko'rsatish (sukut bo'yicha yoqilgan)."""
    if not is_admin(callback.from_user.id):
        return
    from services.thanks_anim import FEATURE as THANKS_ANIM

    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(THANKS_ANIM, new_status)
    await callback.answer("🎬 Rahmat animatsiyasi yoqildi!" if new_status
                          else "🎬 Rahmat animatsiyasi o'chirildi: sozlamalarda personaj tanlash chiqmaydi.")
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_text_anim_"))
async def toggle_text_anim(callback: CallbackQuery, db: Database):
    """Buyurtma xulosasida mijozga "✨ Yozuv animatsiyasi" tanlovini ko'rsatish (sukut bo'yicha o'chiq)."""
    if not is_admin(callback.from_user.id):
        return
    from services.premium_presentation.slide_anim import FEATURE as TEXT_ANIM

    new_status = callback.data.split("_")[-1] == "on"
    await db.set_feature_status(TEXT_ANIM, new_status)
    await callback.answer("✨ Yozuv animatsiyasi yoqildi: mijozlar xulosada tanlaydi!" if new_status
                          else "✨ Yozuv animatsiyasi o'chirildi: taqdimotlar animatsiyasiz.")
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data.startswith("toggle_mahsus_ishlanma_"))
async def toggle_mahsus_ishlanma(callback: CallbackQuery, db: Database):
    """Toggle mahsus ishlanma feature"""
    if not is_admin(callback.from_user.id):
        return
    action = callback.data.split("_")[-1]
    new_status = action == "on"
    await db.set_feature_status("mahsus_ishlanma", new_status)
    status_text = "yoqildi" if new_status else "o'chirildi"
    await callback.answer(f"🔬 Mahsus ishlanma {status_text}!")
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


# ══════════════════════════════════════════════════════════════════════════════
# MIJOZ BILAN ISHLASH
# ══════════════════════════════════════════════════════════════════════════════

def _client_info_text(user) -> str:
    name = user.first_name or "—"
    username = f"@{user.username}" if user.username else "yo'q"
    return (
        f"👤 Mijoz ma'lumotlari\n\n"
        f"🆔 ID: {user.telegram_id}\n"
        f"📛 Ism: {name}\n"
        f"🔗 Username: {username}\n"
        f"💰 Balans: {user.balance:,} so'm\n"
        f"🌐 Til: {user.language.upper()}"
    )

@router.message(F.text == "👥 Mijoz bilan ishlash")
async def client_management_start(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_client_search)
    await message.answer(
        "🔍 Mijozni qidirish\n\n"
        "Username (@username) yoki Telegram ID raqamini yuboring:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_client_search")
        ]])
    )


@router.message(F.text == "➕ Yangi mijoz qo'shish")
async def new_client_add_start(message: Message, state: FSMContext):
    """Admin manually adds a user to DB (e.g. after DB wipe)."""
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_new_client_input)
    await message.answer(
        "➕ <b>Yangi mijoz qo'shish</b>\n\n"
        "Mijozning <b>Telegram ID</b> raqamini yoki <b>@username</b> ini yuboring.\n\n"
        "💡 Agar bazada topilmasa — avtomatik qo'shiladi.\n"
        "Agar allaqachon bor bo'lsa — ma'lumotlari ko'rsatiladi.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_client_search")
        ]])
    )


def _extract_telegram_id(text: str):
    """
    Try to extract a numeric Telegram ID from various input formats:
      - Plain number: 123456789
      - tg://user?id=123456789
      - https://t.me/+123456789  (phone link — rare)
    Returns int if found, else None.
    """
    import re
    text = text.strip()
    # tg://user?id=XXXXXXX
    m = re.search(r'[?&]id=(-?\d+)', text)
    if m:
        return int(m.group(1))
    # plain number or @number
    plain = text.lstrip("@").lstrip("+")
    if re.fullmatch(r'-?\d+', plain):
        return int(plain)
    return None


@router.message(AdminStates.waiting_for_new_client_input)
async def new_client_input_handler(message: Message, state: FSMContext, db: Database):
    """Search user in DB by ID or username; create if missing. No profile-open check needed."""
    if not is_admin(message.from_user.id):
        return
    query = (message.text or "").strip()
    await state.clear()

    # ── Try to extract a numeric Telegram ID from input ────────────────────
    tg_id = _extract_telegram_id(query)

    # ── Step 1: Look up in DB ───────────────────────────────────────────────
    user = None
    if tg_id is not None:
        user = await db.get_user(tg_id)
    else:
        # Username input — search DB first
        user = await db.get_user_by_username(query.lstrip("@"))

    if user:
        await message.answer(
            f"✅ Mijoz bazada mavjud!\n\n{_client_info_text(user)}",
            reply_markup=get_client_action_keyboard(user.telegram_id, show_dismiss=True),
        )
        return

    # ── Step 2: Not in DB ───────────────────────────────────────────────────
    if tg_id is not None:
        # Numeric ID given — create directly, no API check needed
        try:
            new_user = await db.create_user(
                telegram_id=tg_id,
                username=None,
                first_name="(Qo'lda qo'shilgan)",
                language="uz",
            )
            await message.answer(
                f"✅ <b>Yangi mijoz muvaffaqiyatli qo'shildi!</b>\n\n"
                f"{_client_info_text(new_user)}\n\n"
                "⬇️ Balans qo'shish yoki boshqa amal:",
                parse_mode="HTML",
                reply_markup=get_client_action_keyboard(new_user.telegram_id, show_dismiss=True),
            )
        except Exception as e:
            logger.error(f"Error creating user {tg_id}: {e}")
            await message.answer(
                f"❌ Qo'shishda xatolik: {e}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="🔄 Qayta urinish", callback_data="new_client_retry"),
                    InlineKeyboardButton(text="❌ Yopish", callback_data="cancel_client_search"),
                ]])
            )
        return

    # ── Step 3: Username not in DB — create directly with a temporary negative ID ─
    import time as _time
    uname_clean = query.lstrip("@")
    temp_id = -int(_time.time() * 1000)  # unique negative ms-timestamp
    try:
        new_user = await db.create_user(
            telegram_id=temp_id,
            username=uname_clean,
            first_name="(Qo'lda qo'shilgan)",
            language="uz",
        )
        await message.answer(
            f"✅ <b>@{uname_clean}</b> bazaga qo'shildi!\n\n"
            f"{_client_info_text(new_user)}\n\n"
            "⚡ Vaqtinchalik yozuv. Foydalanuvchi botga /start bossa — "
            "balansi avtomatik uning akkauntiga o'tadi.\n\n"
            "⬇️ Balans qo'shish yoki boshqa amal:",
            parse_mode="HTML",
            reply_markup=get_client_action_keyboard(new_user.telegram_id, show_dismiss=True),
        )
    except Exception as e:
        logger.error(f"Error creating temp user @{uname_clean}: {e}")
        await message.answer(f"❌ Qo'shishda xatolik: {e}")


@router.callback_query(F.data == "new_client_retry")
async def new_client_retry(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await state.set_state(AdminStates.waiting_for_new_client_input)
    await callback.message.edit_text(
        "➕ <b>Yangi mijoz qo'shish</b>\n\n"
        "Mijozning <b>Telegram ID</b> raqamini yoki <b>@username</b> ini yuboring:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_client_search")
        ]])
    )


@router.callback_query(F.data == "client_dismiss")
async def client_dismiss(callback: CallbackQuery, state: FSMContext):
    """Close the client action card (admin chose 'Not needed')."""
    if not is_admin(callback.from_user.id):
        return
    await callback.answer("Yopildi.")
    await state.clear()
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_reply_markup(reply_markup=None)

@router.callback_query(F.data == "cancel_client_search")
async def cancel_client_search(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.message.edit_text("Bekor qilindi.")
    await callback.answer()

@router.callback_query(F.data == "client_search_again")
async def client_search_again(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_client_search)
    await callback.message.edit_text(
        "🔍 Mijozni qidirish\n\n"
        "Username (@username) yoki Telegram ID raqamini yuboring:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_client_search")
        ]])
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_client_search)
async def client_search_handler(message: Message, state: FSMContext, db: Database):
    if not is_admin(message.from_user.id):
        return
    query = (message.text or "").strip()
    user = None
    if query.lstrip("@").isdigit() or (query.startswith("-") and query[1:].isdigit()):
        user = await db.get_user(int(query.lstrip("@")))
    else:
        user = await db.get_user_by_username(query)

    if not user:
        await message.answer(
            "❌ Mijoz topilmadi.\n\nUsername yoki ID to'g'ri ekanini tekshiring.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🔍 Qayta qidirish", callback_data="client_search_again"),
                InlineKeyboardButton(text="❌ Yopish", callback_data="cancel_client_search"),
            ]])
        )
        return

    await state.update_data(client_tg_id=user.telegram_id)
    await state.set_state(None)
    await message.answer(_client_info_text(user), reply_markup=get_client_action_keyboard(user.telegram_id))


# ── Xabar yuborish ─────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("client_msg_"))
async def client_msg_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    tg_id = int(callback.data.split("_")[2])
    await state.update_data(client_tg_id=tg_id, client_action_msg_id=callback.message.message_id)
    await state.set_state(AdminStates.waiting_for_client_message)
    await callback.message.edit_text(
        "📨 Mijozga xabar yoki fayl yuborish\n\n"
        "Matn yozing yoki shu yerga fayl tashlang — hujjat, rasm, video, "
        "ovozli xabar, stiker. Izoh (caption) bilan yuborsangiz, u ham "
        "mijozga yetib boradi.\n\n(Bekor qilish uchun tugmani bosing)",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"client_action_cancel_{tg_id}")
        ]])
    )
    await callback.answer()

# Mijozga ketadigan xabarning sarlavhasi — u admindan kelganini bildiradi.
_ADMIN_NOTICE = "📩 Admin xabari:"


def _attachment_name(message: Message) -> str:
    """Yuborilgan biriktirmaning nomi — adminga hisobot uchun."""
    if message.document:
        return f"hujjat ({message.document.file_name or 'nomsiz'})"
    for kind, label in (("photo", "rasm"), ("video", "video"),
                        ("animation", "GIF"), ("audio", "audio"),
                        ("voice", "ovozli xabar"), ("video_note", "video xabar"),
                        ("sticker", "stiker")):
        if getattr(message, kind, None):
            return label
    return ""


async def _send_to_client(message: Message, tg_id: int) -> str:
    """Adminning xabarini yoki faylini mijozga yetkazadi.

    Fayl `copy_to` bilan ko'chiriladi: shunda u serverga qayta yuklanmaydi
    va turi (hujjat, rasm, video, ovoz, stiker) o'zgarmaydi. Ilgari bu
    yerda faqat `message.text` yuborilardi — admin fayl tashlasa, mijozga
    "None" degan matn ketardi.
    """
    if message.text:
        await message.bot.send_message(tg_id, f"{_ADMIN_NOTICE}\n\n{message.text}")
        return "✅ Xabar muvaffaqiyatli yuborildi."

    kind = _attachment_name(message)
    if not kind:
        return "❌ Bu turdagi xabarni yuborib bo'lmaydi. Matn yoki fayl yuboring."

    if (message.caption or "").strip() or message.sticker or message.video_note:
        # Admin izoh yozgan bo'lsa unga tegilmaydi: izohdagi formatlash
        # (qalin harf, havola) o'z joyida qolishi uchun sarlavha alohida
        # xabar bo'lib ketadi. Stiker va video xabar esa izohni umuman
        # qabul qilmaydi.
        await message.bot.send_message(tg_id, _ADMIN_NOTICE)
        await message.copy_to(tg_id)
    else:
        # Izoh bo'sh — sarlavhani o'sha joyga yozamiz. `parse_mode=None`:
        # sarlavha oddiy matn, HTML deb o'qilmasin.
        await message.copy_to(tg_id, caption=_ADMIN_NOTICE, parse_mode=None)
    return f"✅ Mijozga {kind} yuborildi."


@router.message(AdminStates.waiting_for_client_message)
async def client_msg_send(message: Message, state: FSMContext, db: Database):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    tg_id = data.get("client_tg_id")
    msg_id = data.get("client_action_msg_id")
    await state.clear()
    try:
        result = await _send_to_client(message, tg_id)
    except Exception as e:
        logger.error(f"Error sending message to client {tg_id}: {e}")
        result = f"❌ Yuborib bo'lmadi: {e}"
    try:
        await message.delete()
    except Exception:
        pass
    user = await db.get_user(tg_id)
    await message.bot.edit_message_text(
        chat_id=message.chat.id, message_id=msg_id,
        text=f"{result}\n\n{_client_info_text(user)}",
        reply_markup=get_client_action_keyboard(tg_id),
    )


# ── Balans qo'shish ────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("client_add_"))
async def client_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    tg_id = int(callback.data.split("_")[2])
    await state.update_data(client_tg_id=tg_id, client_action_msg_id=callback.message.message_id)
    await state.set_state(AdminStates.waiting_for_client_add_amount)
    await callback.message.edit_text(
        "➕ Qo'shilacak summani kiriting (so'mda):\n\nMasalan: 10000",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"client_action_cancel_{tg_id}")
        ]])
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_client_add_amount)
async def client_add_amount(message: Message, state: FSMContext, db: Database):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    tg_id = data.get("client_tg_id")
    msg_id = data.get("client_action_msg_id")
    raw = (message.text or "").strip().replace(" ", "").replace(",", "")
    try:
        amount = int(raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Faqat musbat raqam kiriting.")
        return

    try:
        await message.delete()
    except Exception:
        pass

    await state.update_data(pending_amount=amount)
    await state.set_state(None)

    user = await db.get_user(tg_id)
    confirm_kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"cladok_{tg_id}"),
        InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"client_action_cancel_{tg_id}"),
    ]])
    await message.bot.edit_message_text(
        chat_id=message.chat.id, message_id=msg_id,
        text=(
            f"➕ Tasdiqlaysizmi?\n\n"
            f"👤 Mijoz: {_client_info_text(user).splitlines()[0]}\n"
            f"💰 Hozirgi balans: {user.balance:,} so'm\n"
            f"➕ Qo'shiladi: {amount:,} so'm\n"
            f"💵 Yangi balans: {user.balance + amount:,} so'm"
        ),
        reply_markup=confirm_kb,
    )

@router.callback_query(F.data.startswith("cladok_"))
async def client_add_confirm(callback: CallbackQuery, state: FSMContext, db: Database):
    if not is_admin(callback.from_user.id):
        return
    tg_id = int(callback.data.split("_")[1])
    data = await state.get_data()
    amount = data.get("pending_amount", 0)
    await state.clear()

    await db.update_user_balance(tg_id, amount)
    await _nudge_pending_order(callback.bot, db, tg_id)
    try:
        await callback.bot.send_message(
            tg_id,
            f"✅ Hisobingizga {amount:,} so'm qo'shildi.\n💰 Yangi balans: {(await db.get_user(tg_id)).balance:,} so'm"
        )
    except Exception:
        pass
    user = await db.get_user(tg_id)
    await callback.message.edit_text(
        f"✅ {amount:,} so'm qo'shildi.\n\n{_client_info_text(user)}",
        reply_markup=get_client_action_keyboard(tg_id),
    )
    await callback.answer()


# ── Balansdan yechish ──────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("client_deduct_"))
async def client_deduct_start(callback: CallbackQuery, state: FSMContext, db: Database):
    if not is_admin(callback.from_user.id):
        return
    tg_id = int(callback.data.split("_")[2])
    user = await db.get_user(tg_id)
    await state.update_data(client_tg_id=tg_id, client_action_msg_id=callback.message.message_id)
    await state.set_state(AdminStates.waiting_for_client_deduct_amount)
    await callback.message.edit_text(
        f"➖ Yechilacak summani kiriting (so'mda):\n\nHozirgi balans: {user.balance:,} so'm\n\nMasalan: 5000",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"client_action_cancel_{tg_id}")
        ]])
    )
    await callback.answer()

@router.message(AdminStates.waiting_for_client_deduct_amount)
async def client_deduct_amount(message: Message, state: FSMContext, db: Database):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    tg_id = data.get("client_tg_id")
    msg_id = data.get("client_action_msg_id")
    raw = (message.text or "").strip().replace(" ", "").replace(",", "")
    try:
        amount = int(raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Faqat musbat raqam kiriting.")
        return
    user = await db.get_user(tg_id)
    if user.balance < amount:
        await message.answer(f"❌ Balans yetarli emas. Hozirgi balans: {user.balance:,} so'm")
        return
    await state.clear()
    await db.update_user_balance(tg_id, -amount)
    try:
        await message.bot.send_message(tg_id, f"⚠️ Hisobingizdan {amount:,} so'm yechildi. Yangi balans: {(await db.get_user(tg_id)).balance:,} so'm")
    except Exception:
        pass
    try:
        await message.delete()
    except Exception:
        pass
    user = await db.get_user(tg_id)
    await message.bot.edit_message_text(
        chat_id=message.chat.id, message_id=msg_id,
        text=f"✅ {amount:,} so'm yechildi.\n\n{_client_info_text(user)}",
        reply_markup=get_client_action_keyboard(tg_id),
    )


# ── Bekor qilish (amaldan qaytish) ─────────────────────────────────────────

@router.callback_query(F.data.startswith("client_action_cancel_"))
async def client_action_cancel(callback: CallbackQuery, state: FSMContext, db: Database):
    if not is_admin(callback.from_user.id):
        return
    tg_id = int(callback.data.split("_")[3])
    await state.clear()
    user = await db.get_user(tg_id)
    if user:
        await callback.message.edit_text(_client_info_text(user), reply_markup=get_client_action_keyboard(tg_id))
    else:
        await callback.message.edit_text("Bekor qilindi.")
    await callback.answer()


@router.callback_query(F.data == "mass_gift_start")
async def mass_gift_start(callback: CallbackQuery, state: FSMContext):
    """Start mass gift process"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_back_to_features_keyboard
    await callback.message.edit_text(
        "💰 Barchaga sovg'a yuborish\n\n"
        "Qancha summa yubormoqchisiz? (so'mda)\n"
        "Masalan: 5000",
        reply_markup=get_back_to_features_keyboard()
    )
    await state.set_state(AdminStates.waiting_for_gift_amount)

async def _gift_links_view(bot):
    """«🔗 Tekin taqdimot havolalari» oynasi: faol havolalar, bosganlar va taqdimot olganlar soni."""
    from database import gift_links

    username = (await bot.get_me()).username
    items = await gift_links.links()
    lines = ["🔗 <b>Tekin taqdimot havolalari</b>",
             "",
             "Havolani Instagram avtojavobiga qo'ying. Uni bosgan har bir mijoz (yangi yoki bazada avvaldan "
             "bo'lsa ham) shu havoladan <b>bir marta</b> 10 slaydli rasmli tekin taqdimot oladi."]
    kb = InlineKeyboardBuilder()
    if not items:
        lines += ["", "Hozircha faol havola yo'q."]
    for i, item in enumerate(items, 1):
        created = datetime.fromtimestamp(item["created_at"]).strftime("%d.%m.%Y")
        lines += ["", f"{i}. <code>{gift_links.url(username, item['code'])}</code>",
                  f"   📅 {created} · 👆 bosganlar: {item['clicks']} · 🎁 olganlar: {item['delivered']}"]
        kb.row(InlineKeyboardButton(text=f"⛔ {i}-havolani o'chirish", callback_data=f"giftlink_off:{item['code']}"))
    kb.row(InlineKeyboardButton(text="➕ Yangi havola yaratish", callback_data="giftlink_new"))
    kb.row(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_features"))
    return "\n".join(lines), kb.as_markup()


@router.callback_query(F.data == "giftlinks")
async def gift_links_menu(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    text, kb = await _gift_links_view(callback.bot)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


@router.callback_query(F.data == "giftlink_new")
async def gift_link_new(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from database import gift_links

    code = await gift_links.create()
    await callback.answer("✅ Yangi havola yaratildi")
    text, kb = await _gift_links_view(callback.bot)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
    # Nusxa olish oson bo'lsin: havola alohida xabarda ham yuboriladi.
    username = (await callback.bot.get_me()).username
    await callback.message.answer(gift_links.url(username, code), disable_web_page_preview=True)


@router.callback_query(F.data.startswith("giftlink_off:"))
async def gift_link_off(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from database import gift_links

    await gift_links.deactivate(callback.data.split(":", 1)[1])
    await callback.answer("⛔ Havola o'chirildi")
    text, kb = await _gift_links_view(callback.bot)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


# ─────────────────────────────────────────── 📈 Reklama havolalari (Instagram reklamasini kuzatish)

def _ad_link_urls(bot_username: str, code: str):
    """(Instagram reklamasiga qo'yiladigan manzil, zaxira: botga to'g'ridan-to'g'ri havola).

    Sayt manzili orqali bosganlar ham hisoblanadi; to'g'ridan-to'g'ri bot havolasida faqat Start bosganlar sanaladi.
    """
    import webapp
    from database import ad_links

    direct = ad_links.bot_url(bot_username, code)
    if not webapp.WEBAPP_DOMAIN:
        return direct, direct
    return webapp.public_url(f"/go/{code}"), direct


def _ad_report_text(s: dict, bot_username: str) -> str:
    from database import ad_links

    def pct(part, whole):
        return f"{round(100 * part / whole)}%" if whole else "0%"

    clicks, starts = s["unique"], s["starts"]
    stray = max(clicks - starts, 0)
    site, direct = _ad_link_urls(bot_username, s["code"])
    created = datetime.fromtimestamp(s["created_at"]).strftime("%d.%m.%Y")
    state = "🟢 faol" if s["active"] else "⏸ to'xtatilgan (yangi bosishlar hisoblanmaydi)"
    lines = [f"📈 <b>{_html.escape(s['title'] or 'Nomsiz reklama')}</b>",
             f"📅 {created} · {state}",
             "",
             f"👆 <b>Havolani bosganlar:</b> {clicks} (jami bosish: {s['hits']})",
             f"🤖 <b>Botga kirganlar (Start):</b> {starts} ({pct(starts, clicks)})",
             f"   🆕 Yangi mijozlar: <b>{s['new']}</b> ({pct(s['new'], starts)}) — xizmatdan foydalangan: {s['new_used']}",
             f"   🔄 Eski mijozlar: <b>{s['old']}</b> ({pct(s['old'], starts)}) — xizmatdan foydalangan: {s['old_used']}",
             f"🙈 <b>Start bosmaganlar (adashib bosgan yoki Telegram ochilmagan):</b> {stray} ({pct(stray, clicks)})",
             "",
             "<b>Xulosa</b>",
             ad_links.verdict(s),
             "",
             "Instagram reklamasi manzili:",
             f"<code>{site}</code>"]
    if site != direct:
        lines += ["Zaxira (to'g'ridan botga, bosganlar hisoblanmaydi):", f"<code>{direct}</code>"]
    return "\n".join(lines)


async def _ad_links_view(bot):
    from database import ad_links

    items = await ad_links.links()
    lines = ["📈 <b>Reklama havolalari</b>",
             "",
             "Har Instagram reklamasi uchun alohida havola yarating va uni reklamaning «Veb-sayt» manziliga qo'ying. "
             "Havola ko'rsatadi: reklamani kim bosdi, nechtasi botga kirdi, ulardan nechtasi <b>yangi</b> va nechtasi "
             "<b>eski</b> mijoz (retarget) va nechtasi <b>adashib bosgan</b>."]
    kb = InlineKeyboardBuilder()
    if not items:
        lines += ["", "Hozircha havola yo'q."]
    for item in items:
        s = await ad_links.stats(item["code"])
        mark = "🟢" if item["active"] else "⏸"
        title = item["title"] or "Nomsiz"
        kb.row(InlineKeyboardButton(
            text=f"{mark} {title} · 👆{s['unique']} 🤖{s['starts']} 🆕{s['new']} 🔄{s['old']}",
            callback_data=f"adlink_view:{item['code']}"))
    kb.row(InlineKeyboardButton(text="➕ Yangi havola yaratish", callback_data="adlink_new"))
    kb.row(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_features"))
    return "\n".join(lines), kb.as_markup()


def _ad_link_keyboard(code: str, active: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🔄 Yangilash", callback_data=f"adlink_view:{code}"))
    kb.row(InlineKeyboardButton(text="⏸ To'xtatish" if active else "▶️ Yoqish",
                                callback_data=f"adlink_toggle:{code}"),
           InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"adlink_del:{code}"))
    kb.row(InlineKeyboardButton(text="🔙 Havolalar", callback_data="adlinks"))
    return kb.as_markup()


@router.callback_query(F.data == "adlinks")
async def ad_links_menu(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    await callback.answer()
    text, kb = await _ad_links_view(callback.bot)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


@router.callback_query(F.data == "adlink_new")
async def ad_link_new(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.answer()
    await state.set_state(AdminStates.waiting_for_adlink_title)
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🔙 Bekor qilish", callback_data="adlinks"))
    await callback.message.edit_text(
        "📈 Yangi reklama havolasi\n\nReklamaga nom bering, keyin hisobotda ajratib olasiz.\n"
        "Masalan: <i>Noyabr — retarget, video</i>", reply_markup=kb.as_markup(), parse_mode="HTML")


@router.message(AdminStates.waiting_for_adlink_title)
async def ad_link_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    from database import ad_links

    title = (message.text or "").strip()
    if not title:
        await message.answer("Reklama nomini matn bilan yozing.")
        return
    await state.clear()
    code = await ad_links.create(title)
    stats = await ad_links.stats(code)
    username = (await message.bot.get_me()).username
    await message.answer(_ad_report_text(stats, username), parse_mode="HTML", disable_web_page_preview=True,
                         reply_markup=_ad_link_keyboard(code, True))
    site, _ = _ad_link_urls(username, code)
    # Nusxa olish oson bo'lsin: Instagramga qo'yiladigan manzil alohida xabarda ham yuboriladi.
    await message.answer(site, disable_web_page_preview=True)


@router.callback_query(F.data.startswith("adlink_view:"))
async def ad_link_view(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from database import ad_links

    code = callback.data.split(":", 1)[1]
    stats = await ad_links.stats(code)
    if not stats:
        await callback.answer("Havola topilmadi", show_alert=True)
        return
    await callback.answer()
    username = (await callback.bot.get_me()).username
    try:
        await callback.message.edit_text(_ad_report_text(stats, username), parse_mode="HTML",
                                         disable_web_page_preview=True,
                                         reply_markup=_ad_link_keyboard(code, stats["active"]))
    except Exception:
        pass                                              # «Yangilash» — o'zgarish bo'lmasa Telegram xato beradi


@router.callback_query(F.data.startswith("adlink_toggle:"))
async def ad_link_toggle(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from database import ad_links

    code = callback.data.split(":", 1)[1]
    now_active = not await ad_links.is_active(code)
    await ad_links.set_active(code, now_active)
    await callback.answer("▶️ Havola yoqildi" if now_active else "⏸ Havola to'xtatildi")
    stats = await ad_links.stats(code)
    if stats:
        username = (await callback.bot.get_me()).username
        await callback.message.edit_text(_ad_report_text(stats, username), parse_mode="HTML",
                                         disable_web_page_preview=True,
                                         reply_markup=_ad_link_keyboard(code, stats["active"]))


@router.callback_query(F.data.startswith("adlink_del:"))
async def ad_link_delete(callback: CallbackQuery):
    """O'chirish ikki bosqichli: hisob qaytmaydi."""
    if not is_admin(callback.from_user.id):
        return
    code = callback.data.split(":", 1)[1]
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🗑 Ha, o'chirish", callback_data=f"adlink_del_yes:{code}"),
           InlineKeyboardButton(text="🔙 Yo'q", callback_data=f"adlink_view:{code}"))
    await callback.answer()
    await callback.message.edit_text("Havola va uning butun hisobi o'chiriladi. Davom etasizmi?",
                                     reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("adlink_del_yes:"))
async def ad_link_delete_yes(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from database import ad_links

    await ad_links.delete(callback.data.split(":", 1)[1])
    await callback.answer("🗑 Havola o'chirildi")
    text, kb = await _ad_links_view(callback.bot)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


@router.callback_query(F.data == "back_to_features")
async def back_to_features_handler(callback: CallbackQuery, db: Database):
    """Go back to feature management menu"""
    if not is_admin(callback.from_user.id):
        return
    kb = await _feature_keyboard(db)
    await callback.message.edit_text(_FEATURES_TITLE, reply_markup=kb)


@router.callback_query(F.data == "fix_negative_balances")
async def fix_negative_balances(callback: CallbackQuery, db: Database):
    """Minusga tushib qolgan barcha balanslarni 0 ga tenglaydi"""
    if not is_admin(callback.from_user.id):
        return
    count, total = await db.fix_negative_balances()
    if count:
        await callback.answer(
            f"✅ {count} ta foydalanuvchi balansi 0 ga tenglandi.\nJami minus: {total:,} so'm",
            show_alert=True)
    else:
        await callback.answer("✅ Minus balansli foydalanuvchi yo'q.", show_alert=True)


@router.callback_query(F.data == "mass_take_back_start")
async def mass_take_back_start(callback: CallbackQuery, state: FSMContext):
    """Start mass take back process"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_back_to_features_keyboard
    await callback.message.edit_text(
        "💸 Barchadan pulni qaytib olish\n\n"
        "Qancha summa yechib olmoqchisiz? (so'mda)\n"
        "Masalan: 5000",
        reply_markup=get_back_to_features_keyboard()
    )
    await state.set_state(AdminStates.waiting_for_take_back_amount)

@router.message(AdminStates.waiting_for_take_back_amount)
async def process_take_back_amount(message: Message, state: FSMContext, db: Database):
    """Process take back amount and deduct from all users"""
    if not is_admin(message.from_user.id):
        return

    try:
        amount = int(message.text.strip())
        if amount <= 0:
            await message.answer("❌ Summa 0 dan katta bo'lishi kerak!")
            return

        # Hech kimni minusga tushirmaydi: balansi kam bo'lsa faqat bor pulini oladi
        success_count, total = await db.take_back_from_all(amount)

        await message.answer(
            f"✅ Barchadan pul qaytib olindi!\n\n"
            f"💸 Summa: {amount:,} so'm\n"
            f"👤 Foydalanuvchilar: {success_count} ta\n"
            f"💰 Jami yechildi: {total:,} so'm"
        )
        await state.clear()

    except ValueError:
        await message.answer("❌ Iltimos, faqat son kiriting!")
    except Exception as e:
        logger.error(f"Error in process_take_back_amount: {e}")
        await message.answer("❌ Xatolik yuz berdi.")

@router.message(AdminStates.waiting_for_gift_amount)
async def process_gift_amount(message: Message, state: FSMContext, db: Database):
    """Process gift amount and send to all users"""
    if not is_admin(message.from_user.id):
        return

    try:
        amount = int(message.text.strip())
        if amount <= 0:
            await message.answer("❌ Summa 0 dan katta bo'lishi kerak!")
            return

        # Get all users
        all_users = await db.get_all_users()
        
        if not all_users:
            await message.answer("❌ Foydalanuvchilar topilmadi!")
            await state.clear()
            return

        # Update balances for all users
        success_count = 0
        for user in all_users:
            try:
                await db.update_user_balance(user.telegram_id, amount)
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to add gift to user {user.telegram_id}: {e}")

        await message.answer(
            f"✅ Sovg'a muvaffaqiyatli yuborildi!\n\n"
            f"💰 Summa: {amount:,} so'm\n"
            f"👥 {success_count} ta foydalanuvchiga qo'shildi"
        )
        await state.clear()

    except ValueError:
        await message.answer("❌ Iltimos, faqat raqam kiriting!")
        return

@router.message(F.text == "👤 Foydalanuvchi rejimi")
async def switch_to_user_mode(message: Message, db: Database):
    """Switch to user mode"""
    if not is_admin(message.from_user.id):
        return

    await message.answer(
        "👤 Foydalanuvchi rejimiga o'tdingiz",
        reply_markup=get_main_keyboard("uz", True)
    )

@router.message(F.text == "📁 Namunalar boshqaruvi")
async def handle_sample_management(message: Message):
    """Handle sample management"""
    if not is_admin(message.from_user.id):
        return

    from bot.keyboards import get_sample_management_keyboard
    await message.answer(
        "📁 Namunalar boshqaruvi",
        reply_markup=get_sample_management_keyboard()
    )

@router.callback_query(F.data == "add_sample")
async def add_sample_start(callback: CallbackQuery, state: FSMContext):
    """Start adding sample file"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "📁 Yangi namuna qo'shish\n\n"
        "Namuna faylini yuboring (hujjat yoki rasm):",
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_sample_file)

@router.message(AdminStates.waiting_for_sample_file)
async def add_sample_file(message: Message, state: FSMContext):
    """Handle sample file upload"""
    try:
        if message.document:
            file_id = message.document.file_id
            file_type = 'document'
        elif message.photo:
            file_id = message.photo[-1].file_id
            file_type = 'photo'
        else:
            await message.answer("❌ Faqat hujjat yoki rasm yuboring.")
            return

        await state.update_data(file_id=file_id, file_type=file_type)
        await message.answer("📝 Namuna nomini kiriting:")
        await state.set_state(AdminStates.waiting_for_sample_title)

    except Exception as e:
        logger.error(f"Error handling sample file: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")
        await state.clear()

@router.message(AdminStates.waiting_for_sample_title)
async def add_sample_title(message: Message, state: FSMContext):
    """Handle sample title input"""
    title = message.text.strip()
    await state.update_data(title=title)
    
    await message.answer("📝 Namuna tavsifini kiriting (yoki 'skip' deb yozing):")
    await state.set_state(AdminStates.waiting_for_sample_description)

@router.message(AdminStates.waiting_for_sample_description)
async def add_sample_description(message: Message, state: FSMContext, db: Database):
    """Handle sample description and save"""
    try:
        description = message.text.strip() if message.text.lower() != 'skip' else ''
        data = await state.get_data()

        sample_id = await db.add_sample_file(
            title=data['title'],
            description=description,
            file_id=data['file_id'],
            file_type=data['file_type']
        )

        await message.answer(
            f"✅ Namuna qo'shildi:\n"
            f"📄 {data['title']}\n"
            f"🆔 ID: {sample_id}",
            reply_markup=get_admin_keyboard()
        )

    except Exception as e:
        logger.error(f"Error adding sample: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")

    finally:
        await state.clear()

@router.callback_query(F.data == "delete_sample")
async def delete_sample_start(callback: CallbackQuery, db: Database):
    """Start deleting sample"""
    if not is_admin(callback.from_user.id):
        return

    samples = await db.get_active_sample_files()

    if not samples:
        await callback.message.edit_text("📁 Namunalar yo'q.", parse_mode=None)
        return

    from bot.keyboards import get_samples_list_keyboard
    await callback.message.edit_text(
        "🗑 O'chirish uchun namunani tanlang:",
        reply_markup=get_samples_list_keyboard(samples),
        parse_mode=None
    )

@router.callback_query(F.data.startswith("delete_sample_"))
async def delete_sample_confirm(callback: CallbackQuery, db: Database):
    """Delete sample file"""
    if not is_admin(callback.from_user.id):
        return

    sample_id = int(callback.data.split("_")[2])

    try:
        sample = await db.get_sample_file(sample_id)
        if sample:
            await db.delete_sample_file(sample_id)
            await callback.message.edit_text(
                f"✅ Namuna o'chirildi: {sample['title']}",
                parse_mode=None
            )
        else:
            await callback.answer("❌ Namuna topilmadi.")
    except Exception as e:
        logger.error(f"Error deleting sample: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.callback_query(F.data == "list_samples")
async def list_samples_admin(callback: CallbackQuery, db: Database):
    """List all samples for admin"""
    if not is_admin(callback.from_user.id):
        return

    samples = await db.get_active_sample_files()

    if not samples:
        await callback.message.edit_text("📁 Namunalar yo'q.", parse_mode=None)
        return

    text = f"📁 Barcha namunalar ({len(samples)} ta):\n\n"
    for sample in samples:
        text += f"📄 {sample['title']}\n"
        text += f"🆔 ID: {sample['id']}\n"
        if sample['description']:
            text += f"📝 {sample['description']}\n"
        text += f"📅 {sample['created_at']}\n"
        text += "➖➖➖➖➖➖➖➖\n\n"

    await callback.message.edit_text(text, parse_mode=None)

@router.callback_query(F.data == "back_to_sample_menu")
async def back_to_sample_menu(callback: CallbackQuery):
    """Return to sample management menu"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_sample_management_keyboard
    await callback.message.edit_text(
        "📁 Namunalar boshqaruvi",
        reply_markup=get_sample_management_keyboard(),
        parse_mode=None
    )

@router.message(F.text == "🚫 Foydalanuvchilarni bloklash")
async def handle_block_user_menu(message: Message):
    """Handle block user management menu"""
    if not is_admin(message.from_user.id):
        return

    from bot.keyboards import get_block_user_keyboard
    await message.answer(
        "🚫 Foydalanuvchilarni bloklash boshqaruvi",
        reply_markup=get_block_user_keyboard()
    )

@router.callback_query(F.data == "block_user")
async def start_block_user(callback: CallbackQuery, state: FSMContext):
    """Start blocking a user"""
    if not is_admin(callback.from_user.id):
        return

    await callback.message.edit_text(
        "🚫 Foydalanuvchini bloklash\n\n"
        "Bloklash uchun foydalanuvchi ma'lumotini kiriting:\n"
        "• Telegram ID: 7223515801\n"
        "• Username: @username\n"
        "• Link: tg://user?id=7223515801\n\n"
        "Bir vaqtning o'zida bir nechta foydalanuvchini bloklash uchun ularni probel bilan ajrating:\n"
        "Misol: 7223515801 @username tg://user?id=8232539555",
        parse_mode=None
    )
    await state.set_state(AdminStates.waiting_for_block_user)

@router.message(AdminStates.waiting_for_block_user)
async def process_block_user(message: Message, state: FSMContext, db: Database):
    """Process user blocking"""
    try:
        input_text = message.text.strip()
        
        # Parse input - can be multiple users separated by space
        user_inputs = input_text.split()
        blocked_count = 0
        already_blocked = 0
        not_found = []
        
        for user_input in user_inputs:
            telegram_id = None
            username = None
            
            # Extract telegram_id from different formats
            if user_input.startswith("tg://user?id="):
                telegram_id = int(user_input.split("=")[1])
                # Try to get username from database
                user = await db.get_user(telegram_id)
                username = user.username if user else None
            elif user_input.startswith("@"):
                username = user_input[1:]
                # Find user by username
                all_users = await db.get_all_users()
                for u in all_users:
                    if u.username and u.username.lower() == username.lower():
                        telegram_id = u.telegram_id
                        username = u.username
                        break
            elif user_input.isdigit():
                telegram_id = int(user_input)
                # Try to get username from database
                user = await db.get_user(telegram_id)
                username = user.username if user else None
            
            if telegram_id:
                # Check if already blocked
                is_blocked = await db.is_user_blocked(telegram_id)
                if is_blocked:
                    already_blocked += 1
                else:
                    await db.block_user(
                        telegram_id=telegram_id,
                        username=username or "Unknown",
                        blocked_by=message.from_user.id,
                        reason="Adminlar tomonidan bloklangan"
                    )
                    blocked_count += 1
            else:
                not_found.append(user_input)
        
        # Send result
        result_text = f"✅ Bloklash natijasi:\n\n"
        if blocked_count > 0:
            result_text += f"🚫 Bloklandi: {blocked_count} ta\n"
        if already_blocked > 0:
            result_text += f"⚠️ Allaqachon bloklangan: {already_blocked} ta\n"
        if not_found:
            result_text += f"❌ Topilmadi: {', '.join(not_found)}\n"
        
        await message.answer(result_text, reply_markup=get_admin_keyboard())
        
    except Exception as e:
        logger.error(f"Error blocking users: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib ko'ring.")
    
    finally:
        await state.clear()

@router.callback_query(F.data == "unblock_user")
async def show_blocked_users_for_unblock(callback: CallbackQuery, db: Database):
    """Show blocked users for unblocking"""
    if not is_admin(callback.from_user.id):
        return

    blocked_users = await db.get_blocked_users()
    
    if not blocked_users:
        await callback.message.edit_text(
            "📋 Bloklangan foydalanuvchilar yo'q.",
            parse_mode=None
        )
        return

    from bot.keyboards import get_blocked_users_keyboard
    await callback.message.edit_text(
        "✅ Blokdan chiqarish uchun foydalanuvchini tanlang:",
        reply_markup=get_blocked_users_keyboard(blocked_users),
        parse_mode=None
    )

@router.callback_query(F.data.startswith("unblock_"))
async def unblock_user_confirm(callback: CallbackQuery, db: Database):
    """Unblock a user"""
    if not is_admin(callback.from_user.id):
        return

    telegram_id = int(callback.data.split("_")[1])
    
    try:
        await db.unblock_user(telegram_id)
        await callback.answer("✅ Foydalanuvchi blokdan chiqarildi!")
        
        # Refresh the list
        blocked_users = await db.get_blocked_users()
        if blocked_users:
            from bot.keyboards import get_blocked_users_keyboard
            await callback.message.edit_text(
                "✅ Blokdan chiqarish uchun foydalanuvchini tanlang:",
                reply_markup=get_blocked_users_keyboard(blocked_users),
                parse_mode=None
            )
        else:
            from bot.keyboards import get_block_user_keyboard
            await callback.message.edit_text(
                "✅ Barcha foydalanuvchilar blokdan chiqarildi.",
                reply_markup=get_block_user_keyboard(),
                parse_mode=None
            )
    except Exception as e:
        logger.error(f"Error unblocking user: {e}")
        await callback.answer("❌ Xatolik yuz berdi.")

@router.callback_query(F.data == "list_blocked")
async def list_blocked_users(callback: CallbackQuery, db: Database):
    """List all blocked users"""
    if not is_admin(callback.from_user.id):
        return

    blocked_users = await db.get_blocked_users()
    
    if not blocked_users:
        await callback.message.edit_text(
            "📋 Bloklangan foydalanuvchilar yo'q.",
            parse_mode=None
        )
        return

    text = f"📋 Bloklangan foydalanuvchilar ({len(blocked_users)} ta):\n\n"
    
    for user in blocked_users:
        username_display = f"@{user['username']}" if user['username'] else "Username yo'q"
        text += f"🚫 {username_display}\n"
        text += f"   ID: {user['telegram_id']}\n"
        if user['reason']:
            text += f"   Sabab: {user['reason']}\n"
        text += f"   Sana: {user['blocked_at']}\n"
        text += "➖➖➖➖➖➖➖➖\n\n"

    from bot.keyboards import get_block_user_keyboard
    await callback.message.edit_text(text, reply_markup=get_block_user_keyboard(), parse_mode=None)

@router.callback_query(F.data == "back_to_block_menu")
async def back_to_block_menu(callback: CallbackQuery):
    """Return to block user management menu"""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_block_user_keyboard
    await callback.message.edit_text(
        "🚫 Foydalanuvchilarni bloklash boshqaruvi",
        reply_markup=get_block_user_keyboard(),
        parse_mode=None
    )

# ─────────────────────────────────────────────── AI model sozlamalari
#
# Ikkita alohida tanlov bor: premium taqdimot va qolgan xizmatlar. Premium
# taqdimot eng qimmat xizmat va undagi matn sifati mijozga eng ko'p
# ko'rinadi, shuning uchun unga qimmatroq model qo'yib, kundalik
# hujjatlarni arzonroq modelda qoldirish mumkin.

_AI_TARGETS = {
    "main": ("📄 Hujjatlar va oddiy taqdimot", "hujjatlar"),
    "premium": ("💎 Zamonaviy taqdimot", "zamonaviy taqdimot"),
}


async def _model_key(db: Database, target: str) -> str:
    if target == "premium":
        return await db.get_premium_ai_model()
    return await db.get_current_ai_model()


async def _save_model_key(db: Database, target: str, model_key: str) -> bool:
    if target == "premium":
        return await db.set_premium_ai_model(model_key)
    return await db.set_current_ai_model(model_key)


def _model_info(model_key: str):
    from config import AI_MODELS, DEFAULT_AI_MODEL

    return AI_MODELS.get(model_key, AI_MODELS[DEFAULT_AI_MODEL])


async def _ai_settings_text(db: Database) -> str:
    """Ikkala tanlovni va haqiqatda ishlayotgan modelni ko'rsatadi."""
    from services.ai_service import AIService
    from services import together_service
    from services.premium_presentation import llm_client as premium_llm

    main_info = _model_info(await _model_key(db, "main"))
    premium_info = _model_info(await _model_key(db, "premium"))
    provider_name = "OpenRouter" if await together_service.image_provider() == "openrouter" else "Together AI"

    # Tanlangan model bilan ishlayotgan model boshqa-boshqa bo'lishi
    # mumkin (zaxiraga o'tilgan bo'lsa) — aynan shu farqni ko'rsatish kerak.
    def served_line(actual, chosen) -> str:
        if not actual:
            return ""
        if actual != chosen["id"]:
            return (f"   ⚠️ ishlayapti: <code>{actual}</code> "
                    "(tanlangani ishlamadi)\n")
        return "   ✅ oxirgi so'rov shu model bilan bajarildi\n"

    return (
        "🤖 <b>AI model sozlamalari</b>\n\n"
        f"📄 <b>Hujjatlar va oddiy taqdimot</b>\n"
        f"   {main_info['name']} — {main_info['price']}\n"
        f"{served_line(AIService._last_served_model, main_info)}"
        f"\n💎 <b>Zamonaviy taqdimot</b>\n"
        f"   {premium_info['name']} — {premium_info['price']}\n"
        f"{served_line(premium_llm._WORKING.get('text'), premium_info)}"
        f"\n🖼 <b>Rasm modellari — {provider_name}</b>\n"
        f"{await _image_models_text(db)}"
        "\nQaysi xizmat uchun modelni almashtirasiz?"
    )


async def _image_model_state(db: Database, target: str) -> tuple:
    """(katalog kaliti yoki None, model ID'si) — hozir shu xizmatda ishlaydigan."""
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS, DEFAULT_OPENROUTER_IMAGE_MODEL
    from services.together_service import _env_default, image_provider

    provider = await image_provider()
    models = OPENROUTER_IMAGE_MODELS if provider == "openrouter" else IMAGE_MODELS
    key = await db.get_image_model(f"openrouter_{target}" if provider == "openrouter" else target)
    if key in models:
        return key, models[key]["id"]
    if provider == "openrouter":
        return DEFAULT_OPENROUTER_IMAGE_MODEL, models[DEFAULT_OPENROUTER_IMAGE_MODEL]["id"]
    model_id = _env_default(target)
    for catalog_key, info in IMAGE_MODELS.items():
        if info["id"].lower() == model_id.lower():
            return catalog_key, model_id
    return None, model_id


async def _image_models_text(db: Database) -> str:
    from bot.keyboards import IMAGE_TARGET_TITLES
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS
    from services import together_service

    models = OPENROUTER_IMAGE_MODELS if await together_service.image_provider() == "openrouter" else IMAGE_MODELS

    lines = []
    for target, title in IMAGE_TARGET_TITLES.items():
        key, model_id = await _image_model_state(db, target)
        if key:
            info = models[key]
            label = f"{info['name']} — {info['price']}"
        else:
            label = f"<code>{model_id}</code>"
        lines.append(f"   {title}: {label}\n")
    on = await together_service.routing_on()
    lines.append("\n🧭 <b>Aqlli tanlash</b>: " + (
        "✅ yoqilgan — hujjat va taqdimot rasmlari mavzusiga qarab: oddiy mavzu — xizmat modeli, odam/bemor sahnasi "
        "va anatomiya — yuqoridagi «aqlli» modellar.\n" if on else
        "⏸ o'chiq — hamma rasm xizmatning o'z modelida.\n"))
    return "".join(lines)


def _image_fallback_names(target: str, provider: str = "together") -> str:
    """Xizmat yoki toifa uchun zaxira modellar (haqiqiy zanjir bo'yicha) nomlari."""
    import config
    from services import together_service as ts

    if provider == "openrouter":
        return " → ".join(config.OPENROUTER_IMAGE_MODELS[key]["name"] for key in config.OPENROUTER_IMAGE_FALLBACKS)
    if target in ts.ROUTE_TARGETS:
        ids = ["Qwen/Qwen-Image", *config.IMAGE_ROUTE_FALLBACKS]
    elif target in ts.ROUTED_SERVICES:
        ids = list(config.PRESENTATION_IMAGE_FALLBACKS)
    else:
        ids = list(config.IMAGE_MODEL_FALLBACKS)
    names = {info["id"]: info["name"] for info in config.IMAGE_MODELS.values()}
    return " → ".join(names.get(m, m) for m in dict.fromkeys(ids))


_IMAGE_MODEL_TESTS = set()


@router.callback_query(F.data.startswith("img_model_target_"))
async def image_model_target(callback: CallbackQuery, db: Database):
    """Tanlangan xizmat uchun rasm modellari ro'yxati."""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import IMAGE_TARGET_TITLES, get_image_model_selection_keyboard
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS
    from services import together_service

    target = callback.data.replace("img_model_target_", "")
    if target not in IMAGE_TARGET_TITLES:
        await callback.answer("❌ Noma'lum bo'lim.")
        return

    provider = await together_service.image_provider()
    models = OPENROUTER_IMAGE_MODELS if provider == "openrouter" else IMAGE_MODELS
    key, model_id = await _image_model_state(db, target)
    if key:
        info = models[key]
        current = (f"📌 Hozirgi model: <b>{info['name']}</b>\n"
                   f"💰 Bitta rasm: {info['price']}\n"
                   f"📝 {info['description']}\n\n")
    else:
        current = f"📌 Hozirgi model: <code>{model_id}</code>\n\n"
    await callback.message.edit_text(
        f"🖼 <b>Rasm modeli: {IMAGE_TARGET_TITLES[target]} ({'OpenRouter' if provider == 'openrouter' else 'Together AI'})</b>\n\n"
        f"{current}"
        "Narx — bitta rasm uchun taxminiy. Tanlangan model ishlamay qolsa, "
        f"bot avtomatik {_image_fallback_names(target, provider)} ga o'tadi.\n"
        + ("OpenRouter narxlari taxminiy, o'lcham va provayderga qarab o'zgaradi (18.12.2026).\n"
           "Modelni tanlash yoki qayta bosish uni sinash uchun bitta pullik rasm yaratadi.\n"
           if provider == "openrouter" else "")
        + "\n"
        "Modelni tanlang:",
        reply_markup=get_image_model_selection_keyboard(key, target, provider),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("select_img_model_"))
async def select_image_model(callback: CallbackQuery, db: Database):
    """Rasm modelini tanlaydi va uning mavjudligini tekshiradi."""
    if not is_admin(callback.from_user.id):
        return

    import asyncio
    from bot.keyboards import IMAGE_TARGET_TITLES
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS
    from services import together_service

    suffix = callback.data.replace("select_img_model_", "")
    target = next((t for t in IMAGE_TARGET_TITLES if suffix.startswith(f"{t}_")), None)
    model_key = suffix[len(target) + 1:] if target else ""
    provider = await together_service.image_provider()
    models = OPENROUTER_IMAGE_MODELS if provider == "openrouter" else IMAGE_MODELS
    if not target or model_key not in models:
        await callback.answer("❌ Model topilmadi.")
        return

    current_key, _ = await _image_model_state(db, target)
    if model_key == current_key and provider == "together":
        await callback.answer("Bu model allaqachon tanlangan!")
        return

    info = models[model_key]
    if provider == "openrouter":
        if not together_service.openrouter_image_key():
            await callback.answer("❌ OpenRouter API kaliti sozlanmagan.", show_alert=True)
            return
        if target in _IMAGE_MODEL_TESTS:
            await callback.answer("⏳ Bu bo'lim modeli hozir tekshirilmoqda.", show_alert=True)
            return
        _IMAGE_MODEL_TESTS.add(target)
        try:
            await callback.answer("Model sinovdan o'tkazilmoqda…")
            status = await callback.message.answer(
                f"⏳ <b>{info['name']}</b> tekshirilmoqda: bitta pullik sinov rasmi yaratiladi.")
            if not await together_service.probe_openrouter_image(info["id"]):
                await status.edit_text(
                    f"❌ <b>{info['name']}</b> sinovdan o'tmadi; model almashtirilmadi.\n"
                    "API kaliti, balans, modelga ruxsat yoki vaqtinchalik tarmoq xatosini tekshiring.")
                return
            if await together_service.image_provider() != "openrouter":
                await status.edit_text("⚠️ Sinov muvaffaqiyatli, lekin provayder o'zgargani uchun model saqlanmadi.")
                return
            if not await db.set_image_model(f"openrouter_{target}", model_key):
                await status.edit_text("❌ Model sinovdan o'tdi, lekin tanlovni saqlab bo'lmadi.")
                return
            together_service.forget_image_model_choice(target, f"openrouter:{info['id']}")
            await status.edit_text(
                f"✅ <b>{info['name']}</b> faol: sinov rasmi yaratildi.\n"
                f"<b>{IMAGE_TARGET_TITLES[target]}</b> uchun tanlandi.")
            await callback.message.delete()
        finally:
            _IMAGE_MODEL_TESTS.discard(target)
        return

    # Together hisobidagi ro'yxat bepul tekshiriladi.
    await callback.answer("Model tekshirilmoqda…")
    available = await asyncio.to_thread(together_service.list_account_image_models)
    if available is not None and info["id"].lower() not in available:
        await callback.message.answer(
            f"❌ <b>{info['name']}</b> (<code>{info['id']}</code>) "
            "Together hisobingizda topilmadi, model almashtirilmadi.\n\n"
            "Model nomi o'zgargan yoki hisobingizda ochiq emas. Boshqa modelni "
            "tanlang."
        )
        return

    if not await db.set_image_model(target, model_key):
        await callback.message.answer("❌ Xatolik yuz berdi.")
        return

    together_service.forget_image_model_choice(target)
    checked = ("va Together hisobida borligi tekshirildi"
               if available is not None else
               "(Together ro'yxatini olib bo'lmadi, tekshirilmadi — ishlamasa "
               "bot zaxira modelga o'tadi)")
    await callback.message.answer(
        f"✅ <b>{IMAGE_TARGET_TITLES[target]}</b> rasmlari uchun "
        f"<b>{info['name']}</b> tanlandi {checked}."
    )
    await callback.message.delete()


@router.callback_query(F.data == "img_provider_menu")
async def image_provider_menu(callback: CallbackQuery, db: Database):
    if not is_admin(callback.from_user.id):
        return
    from bot.keyboards import get_image_provider_keyboard
    from services import together_service
    provider = await together_service.image_provider()
    await callback.message.edit_text(
        "🔌 <b>Rasm API provayderi</b>\n\n"
        "Tanlov paneldagi xizmatlar va aqlli rasm toifalariga ta'sir qiladi. "
        "Har bir provayderning model tanlovlari alohida saqlanadi.",
        reply_markup=get_image_provider_keyboard(provider))
    await callback.answer()


@router.callback_query(F.data.startswith("img_provider_set_"))
async def image_provider_set(callback: CallbackQuery, db: Database):
    if not is_admin(callback.from_user.id):
        return
    import os
    from services import sub_bots, together_service
    from bot.keyboards import get_ai_target_keyboard
    provider = callback.data.removeprefix("img_provider_set_")
    if provider not in ("together", "openrouter"):
        await callback.answer("❌ Noma'lum provayder.")
        return
    if provider == "openrouter" and not together_service.openrouter_image_key():
        await callback.answer("❌ OpenRouter API kaliti sozlanmagan.", show_alert=True)
        return
    if provider == "together" and not (os.getenv("TOGETHER_API_KEY") or sub_bots.key("together")):
        await callback.answer("❌ Together API kaliti sozlanmagan.", show_alert=True)
        return
    if not await db.set_bot_setting("image_provider", provider):
        await callback.answer("❌ Sozlamani saqlab bo'lmadi.", show_alert=True)
        return
    together_service.forget_image_model_choice()
    await callback.message.edit_text(await _ai_settings_text(db),
                                     reply_markup=get_ai_target_keyboard(await together_service.routing_on()))
    await callback.answer(f"Rasm API: {'OpenRouter' if provider == 'openrouter' else 'Together AI'}")


@router.message(F.text == "🤖 AI modelni almashtirish")
async def handle_ai_model_settings(message: Message, db: Database):
    """Handle AI model settings"""
    if not is_admin(message.from_user.id):
        return

    from bot.keyboards import get_ai_target_keyboard

    from services import together_service

    await message.answer(await _ai_settings_text(db),
                         reply_markup=get_ai_target_keyboard(await together_service.routing_on()))


@router.callback_query(F.data == "ai_model_back")
async def ai_model_back(callback: CallbackQuery, db: Database):
    if not is_admin(callback.from_user.id):
        return
    from bot.keyboards import get_ai_target_keyboard

    from services import together_service

    await callback.message.edit_text(await _ai_settings_text(db),
                                     reply_markup=get_ai_target_keyboard(await together_service.routing_on()))
    await callback.answer()


@router.callback_query(F.data == "img_routing_toggle")
async def image_routing_toggle(callback: CallbackQuery, db: Database):
    """Aqlli rasm tanlashni yoqadi/o'chiradi (o'chiq — hamma rasm xizmatning o'z modelida, ilgarigidek)."""
    if not is_admin(callback.from_user.id):
        return
    from bot.keyboards import get_ai_target_keyboard
    from services import together_service

    on = not await together_service.routing_on()
    await db.set_bot_setting("image_routing", "1" if on else "0")
    together_service._choice_cache.pop("__routing__", None)
    await callback.answer("Aqlli tanlash yoqildi" if on else "Aqlli tanlash o'chirildi")
    try:
        await callback.message.edit_text(await _ai_settings_text(db),
                                         reply_markup=get_ai_target_keyboard(on))
    except Exception:
        pass


async def _image_quota_view(callback: CallbackQuery, note: str = "") -> None:
    from bot.keyboards import get_image_quota_keyboard
    from services import image_quota

    await image_quota.refresh(force=True)
    values = {kind: image_quota.per10(kind) for kind in image_quota.KINDS}

    def mark(kind):
        return "" if image_quota.override(kind) is None else " (o'zgartirilgan)"

    text = (
        "🔢 <b>Har 10 ta slaydga nechta AI rasm</b>\n\n"
        f"📄 Oddiy taqdimot: <b>{values['classic']}</b>{mark('classic')} — sukut 5\n"
        f"💎 Zamonaviy va infografik: <b>{values['premium']}</b>{mark('premium')} — sukut 4\n\n"
        "Muqova rasmi bunga kirmaydi. Oddiy taqdimotda avval Brave'dan haqiqiy foto qidiriladi, "
        "topilmaganiga AI rasm chiziladi. 0 — AI rasmsiz.\n"
        "Kamaytirsangiz, Together xarajati shunga yarasha kamayadi."
    )
    try:
        await callback.message.edit_text(text, reply_markup=get_image_quota_keyboard(values))
    except Exception:
        pass
    await callback.answer(note)


@router.callback_query(F.data == "img_quota")
async def image_quota_menu(callback: CallbackQuery, db: Database):
    if not is_admin(callback.from_user.id):
        return
    await _image_quota_view(callback)


@router.callback_query(F.data.startswith("img_quota_"))
async def image_quota_change(callback: CallbackQuery, db: Database):
    """−/+ yoki sukutga qaytarish (qiymat 0..10)."""
    if not is_admin(callback.from_user.id):
        return
    from services import image_quota

    action = callback.data.replace("img_quota_", "")
    if action == "reset":
        for kind in image_quota.KINDS:
            await image_quota.save(kind, None)
        return await _image_quota_view(callback, "Sukut tiklandi")
    step, _, kind = action.partition("_")
    if kind not in image_quota.KINDS or step not in ("inc", "dec"):
        return await callback.answer()
    await image_quota.refresh(force=True)
    low, high = image_quota.LIMITS
    value = image_quota.per10(kind) + (1 if step == "inc" else -1)
    value = min(high, max(low, value))
    await image_quota.save(kind, None if value == image_quota.DEFAULTS[kind] else value)
    await _image_quota_view(callback, f"{value} ta")


@router.callback_query(F.data.startswith("ai_model_target_"))
async def ai_model_target(callback: CallbackQuery, db: Database):
    """Tanlangan xizmat uchun modellar ro'yxatini ko'rsatadi."""
    if not is_admin(callback.from_user.id):
        return

    from bot.keyboards import get_ai_model_selection_keyboard

    target = callback.data.replace("ai_model_target_", "")
    if target not in _AI_TARGETS:
        await callback.answer("❌ Noma'lum bo'lim.")
        return

    current_key = await _model_key(db, target)
    info = _model_info(current_key)
    title, _ = _AI_TARGETS[target]
    await callback.message.edit_text(
        f"{title}\n\n"
        f"📌 Hozirgi model: <b>{info['name']}</b>\n"
        f"💰 Narxi: {info['price']}\n"
        f"📝 {info['description']}\n\n"
        "Quyidagi modellardan birini tanlang:",
        reply_markup=get_ai_model_selection_keyboard(current_key, target),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("select_ai_model_"))
async def select_ai_model(callback: CallbackQuery, db: Database):
    """Select AI model"""
    if not is_admin(callback.from_user.id):
        return

    from config import AI_MODELS
    from services.ai_service import AIService

    suffix = callback.data.replace("select_ai_model_", "")
    target = "main"
    for name in _AI_TARGETS:
        if suffix.startswith(f"{name}_"):
            target, suffix = name, suffix[len(name) + 1:]
            break
    model_key = suffix

    if model_key not in AI_MODELS:
        await callback.answer("❌ Model topilmadi.")
        return

    if model_key == await _model_key(db, target):
        await callback.answer("Bu model allaqachon tanlangan!")
        return

    # Model haqiqatan ishlashini avval tekshiramiz. OpenRouter katalogida
    # model nomlari o'zgarib turadi va hisobga ochiq bo'lmasligi mumkin;
    # tekshirmasdan saqlansa, bot keyingi buyurtmada yiqilardi va sabab
    # faqat logda ko'rinardi.
    model_info = AI_MODELS[model_key]
    await callback.answer("Model tekshirilmoqda…")
    ok, problem = await _probe_model(model_info["id"])
    if not ok:
        await callback.message.answer(
            f"❌ <b>{model_info['name']}</b> ishlamadi, model almashtirilmadi.\n\n"
            f"<code>{problem[:300]}</code>\n\n"
            "Model nomi OpenRouter'da o'zgargan yoki hisobingizda ochiq emas. "
            "Boshqa modelni tanlang."
        )
        return

    if not await _save_model_key(db, target, model_key):
        await callback.answer("❌ Xatolik yuz berdi.")
        return

    title, where = _AI_TARGETS[target]
    if target == "premium":
        from services.premium_presentation import llm_client as premium_llm

        premium_llm.set_text_model(model_info["id"])
    else:
        AIService.clear_model_cache()
    await callback.message.answer(
        f"✅ <b>{where.capitalize()}</b> uchun <b>{model_info['name']}</b> "
        "tanlandi va sinov so'rovi muvaffaqiyatli o'tdi."
    )
    await callback.message.delete()


async def _probe_model(model_id: str) -> tuple:
    """Modelga eng kichik so'rov yuboradi: ishlaydimi yoki yo'q.

    Javob mazmuni muhim emas, shuning uchun bitta so'z so'raladi —
    tekshiruv deyarli bepul. Zaxira zanjiri o'chiriladi, aks holda
    ishlamaydigan model "ishladi" bo'lib ko'rinardi.
    """
    from services.ai_service import AIService

    try:
        service = AIService()
        answer = await service._make_request(
            messages=[{"role": "user", "content": "Javob: OK"}],
            max_tokens=5, temperature=0.0, model_id=model_id, fallback=False,
        )
        return bool(answer is not None), ""
    except Exception as e:
        return False, str(e)


# ─────────────────────────────────────────────── Botni GitHub'dan yangilash
#
# Ilgari har yangilanish uchun serverga SSH bilan kirib, `screen` ichida
# qo'lda buyruq yozish kerak edi. Endi admin panelda tugma bor.
#
# Tasdiqlash tugmasi bir martalik token bilan ishlaydi. Token faqat
# xotirada turadi: bot qayta ishga tushgach u yo'qoladi, shuning uchun
# Telegram o'sha bosishni qayta yuborsa ham ikkinchi yangilash boshlanmaydi
# — aks holda bot cheksiz qayta ishga tushaverardi.
_update_tokens: dict = {}


def _new_update_token(admin_id: int) -> str:
    import secrets

    token = secrets.token_urlsafe(8)
    _update_tokens[admin_id] = token
    return token


def _take_update_token(admin_id: int, token: str) -> bool:
    """Tokenni tekshiradi va darhol bekor qiladi — bir marta ishlaydi."""
    return _update_tokens.pop(admin_id, None) == token


def _busy_documents() -> tuple:
    """Hozir nima bajarilmoqda: (tavsiflar, navbatdagilar, tirik ishlar soni).

    Navbat faqat og'ir hujjatlarni biladi; premium taqdimot va loyiha ishi
    undan tashqarida ishlaydi, shuning uchun umumiy hisoblagichdan
    so'raymiz.

    Tavsifda har ishning yoshi bor. Javob bermay qolgan (osilib qolgan)
    ishlar alohida belgilanadi va yangilashni TO'XTATMAYDI: ilgari bitta
    osilgan generatsiya tugmani butunlay ishlamaydigan qilib qo'yardi —
    aslida hech narsa yaratilmayotgan bo'lsa ham.
    """
    from services import workload

    described = workload.describe()
    alive = workload.active()
    try:
        from bot.queue_service import get_doc_queue

        pending = get_doc_queue().pending_count()
    except Exception as e:
        logger.warning(f"Navbat holati o'qilmadi: {e}")
        pending = 0
    return described, pending, alive


def _format_update_status(state: dict) -> tuple:
    """Holatni admin ko'radigan matnga aylantiradi.

    Commit nomlari, fayl nomlari va git xabarlari HTML uchun tozalanadi: nomida «<», «>», «&» bo'lgan commit
    (masalan «nomida <, >, & bo'lsa ham») Telegram'da «can't parse entities» berib, xabar «GitHub tekshirilmoqda...»
    holatida qotib qolardi."""
    def esc(value) -> str:
        return _html.escape(str(value), quote=False)
    if not state.get("ok"):
        return f"🔄 <b>Botni yangilash</b>\n\n❌ {esc(str(state.get('error', '')))}", False

    lines = [
        "🔄 <b>Botni yangilash</b>\n",
        f"🌿 Shoxcha: <code>{esc(state['branch'])}</code>",
        f"📍 Hozirgi: <code>{esc(state['current'])}</code>",
    ]

    if state["dirty"]:
        listed = "\n".join(f"• {esc(name)}" for name in state["dirty"][:8])
        lines.append(f"\n⚠️ <b>Saqlanmagan o'zgarishlar:</b>\n{listed}")
        lines.append("\nYangilash to'xtatiladi — ular yo'qolmasligi kerak.")
        return "\n".join(lines), False

    if state["local_only"]:
        listed = "\n".join(f"• {esc(line)}" for line in state["local_only"][:8])
        lines.append(f"\n⚠️ <b>GitHub'ga yuborilmagan commitlar:</b>\n{listed}")
        lines.append("\nAvval ularni push qiling.")
        return "\n".join(lines), False

    if not state["incoming"]:
        lines.append("\n✅ Bot eng yangi kodda ishlayapti.")
        return "\n".join(lines), False

    listed = "\n".join(f"• {esc(line)}" for line in state["incoming"][:12])
    more = len(state["incoming"]) - 12
    if more > 0:
        listed += f"\n• … va yana {more} ta"
    lines.append(f"\n📥 <b>{len(state['incoming'])} ta yangilanish:</b>\n{listed}")
    lines.append("\nYangilangach bot qayta ishga tushadi (10-20 soniya).")
    return "\n".join(lines), True


async def _safe_edit(msg, text: str, markup=None) -> None:
    """Xabarni yangilaydi; HTML baribir rad etilsa — belgilarsiz oddiy matn (xabar «tekshirilmoqda» da qolmasin)."""
    try:
        await msg.edit_text(text, parse_mode="HTML", reply_markup=markup)
    except Exception as exc:                       # noqa: BLE001
        if "not modified" in str(exc):
            return
        logger.warning("Yangilash oynasi HTML bilan yangilanmadi: %s", exc)
        plain = re.sub(r"<[^>]+>", "", text)
        try:
            await msg.edit_text(_html.unescape(plain), parse_mode=None, reply_markup=markup)
        except Exception as exc2:                  # noqa: BLE001
            logger.warning("Yangilash oynasi umuman yangilanmadi: %s", exc2)


async def _update_status() -> dict:
    """GitHub holati — alohida oqimda va vaqt chegarasi bilan: hech qachon «tekshirilmoqda» da qotib qolmaydi."""
    from services import self_update
    try:
        return await asyncio.wait_for(self_update.in_background(self_update.status), self_update.STATUS_TIMEOUT)
    except asyncio.TimeoutError:
        return {"ok": False, "error": f"GitHub {self_update.STATUS_TIMEOUT} soniyada javob bermadi (server interneti "
                                      "yoki GitHub sekin). Birozdan keyin «🔁 Qayta tekshirish» ni bosing."}
    except Exception as exc:                       # noqa: BLE001
        return {"ok": False, "error": f"Tekshirib bo'lmadi: {exc}"}


@router.message(F.text == "💾 Xotira hisoboti")
async def handle_disk_report(message: Message):
    """Serverdagi disk: qaysi papka, jadval va eski do'kon qancha joy egallaydi (hech narsa o'chirilmaydi)."""
    if not is_admin(message.from_user.id):
        return
    from services import disk_report

    wait = await message.answer("⏳ Hisoblanmoqda...")
    try:
        text = await disk_report.report()
    except Exception as exc:                       # noqa: BLE001
        logger.warning("Xotira hisoboti tuzilmadi: %s", exc)
        text = f"💾 Xotira hisobotini tuzib bo'lmadi: {_html.escape(str(exc), quote=False)}"
    await _safe_edit(wait, text)


@router.message(F.text == "🔄 Botni yangilash")
async def handle_self_update(message: Message):
    """Yangilanishlar bor-yo'qligini ko'rsatadi."""
    if not is_admin(message.from_user.id):
        return

    from bot.keyboards import get_self_update_keyboard
    from services import self_update

    status = await message.answer("⏳ GitHub tekshirilmoqda...")
    state = await _update_status()
    token = _new_update_token(message.from_user.id)
    text, has_updates = _format_update_status(state)
    await _safe_edit(status, text, get_self_update_keyboard(token, has_updates))


@router.callback_query(F.data == "selfupd:check")
async def handle_self_update_check(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    from bot.keyboards import get_self_update_keyboard
    from services import self_update

    await callback.answer("Tekshirilmoqda...")
    state = await _update_status()
    token = _new_update_token(callback.from_user.id)
    text, has_updates = _format_update_status(state)
    await _safe_edit(callback.message, text, get_self_update_keyboard(token, has_updates))


@router.callback_query(F.data == "selfupd:close")
async def handle_self_update_close(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    _update_tokens.pop(callback.from_user.id, None)
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("selfupd:go:"))
async def handle_self_update_go(callback: CallbackQuery):
    """Yangilashdan oldin hujjat yaratilayotganini tekshiradi."""
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return

    from bot.keyboards import get_self_update_force_keyboard

    token = callback.data.split(":", 2)[2]
    if not _take_update_token(callback.from_user.id, token):
        await callback.answer("Bu tugma eskirgan. Qaytadan oching.", show_alert=True)
        return

    described, pending, alive = _busy_documents()
    if alive or pending:
        # Qayta ishga tushirish ishlab turgan generatsiyani uzib qo'yadi —
        # mijoz esa buning uchun pul to'lagan.
        listed = "\n".join(f"• {line}" for line in described[:6]) or "• —"
        fresh = _new_update_token(callback.from_user.id)
        await callback.answer()
        await callback.message.edit_text(
            "⚠️ <b>Hozir ish bajarilmoqda</b>\n\n"
            f"{listed}\nNavbatda: {pending} ta\n\n"
            "Hozir yangilasangiz ular uzilib qoladi va mijozlar to'lagan "
            "pulini qaytarish kerak bo'ladi.\n\n"
            "Bir necha daqiqadan keyin qayta urinib ko'ring — yoki "
            "quyidagi tugma bilan baribir yangilang.",
            parse_mode="HTML",
            reply_markup=get_self_update_force_keyboard(fresh))
        return

    # Osilib qolgan yozuvlar qolgan bo'lsa ular tozalanadi: ish allaqachon
    # tugamaydigan bo'lib qolgan, ro'yxatda turishi esa keyingi safar ham
    # yangilashni to'xtatib turardi.
    if described:
        from services import workload

        dropped = workload.drop_stale()
        logger.info("Yangilashdan oldin %s ta javobsiz ish ro'yxatdan olindi",
                    dropped)

    await _do_self_update(callback)


@router.callback_query(F.data.startswith("selfupd:force:"))
async def handle_self_update_force(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer()
        return
    token = callback.data.split(":", 2)[2]
    if not _take_update_token(callback.from_user.id, token):
        await callback.answer("Bu tugma eskirgan. Qaytadan oching.", show_alert=True)
        return
    await _do_self_update(callback)


async def _do_self_update(callback: CallbackQuery) -> None:
    """Kodni tortadi, kerak bo'lsa kutubxonalarni o'rnatadi va qayta ishga tushadi."""
    from services import self_update

    await callback.answer()
    try:
        await callback.message.edit_text("⏳ Kod yuklab olinmoqda...", parse_mode="HTML")
    except Exception:
        pass

    result = await self_update.in_background(self_update.update)
    if not result.get("ok"):
        await _safe_edit(callback.message,
                         f"🔄 <b>Yangilash bajarilmadi</b>\n\n❌ {_html.escape(str(result.get('error', '')), quote=False)}")
        return

    if not result.get("changed"):
        await _safe_edit(callback.message, "✅ Bot allaqachon eng yangi kodda — qayta ishga tushirish shart emas.")
        return

    steps = "\n".join(f"• {step}" for step in result.get("steps") or [])
    # Xabar yangilanmasa ham bot qayta ishga tushadi (avval xabar xatosi qayta ishga tushirishni to'xtatib qo'yardi).
    await _safe_edit(callback.message,
                     "✅ <b>Kod yangilandi</b>\n\n"
                     f"📍 Yangi holat: <code>{_html.escape(result['current'], quote=False)}</code>\n"
                     f"{_html.escape(steps, quote=False)}\n\n"
                     "♻️ Bot qayta ishga tushmoqda. 10-20 soniyadan keyin /start bosing.")

    # Xabar yetib borishi va Telegram yangilanish raqamini tasdiqlashi uchun
    # biroz kutamiz — aks holda bu bosish qayta yuborilishi mumkin edi.
    await asyncio.sleep(3)
    self_update.restart()



# ── Brave rasm qidiruvi kalitlari: bir nechta kalit, har biri LIMIT so'rovdan keyin almashadi

def _brave_keys_view():
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from services import brave_keys

    rows = brave_keys.status()
    lines = [f"🔑 <b>Brave kalitlari</b> — har kalit {brave_keys.LIMIT} so'rovdan keyin navbatdagisiga almashadi.",
             "Oy boshida hisoblagichlar o'zi nollanadi. Kalit rad etilsa (limit tugagan yoki yaroqsiz) — darhol "
             "keyingisiga o'tiladi, shuning uchun hisobi yuritilmagan eski kalit 900 ga yetmay tugasa ham ish "
             "to'xtamaydi. Qo'lda ham almashtirish mumkin.", ""]
    if not rows:
        lines.append("Hozircha kalit yo'q — rasmlar faqat AI bilan chiziladi.")
    for r in rows:
        mark = "▶️" if r["active"] else ("⛔️" if r["failed"] else ("🔴" if r["spent"] else "▫️"))
        state = "yaroqsiz" if r["failed"] else ("limit tugagan" if r["spent"] and r["error"] else f"{r['used']}/{brave_keys.LIMIT}")
        if r.get("quota"):
            state += f" · Brave: {r['left']}/{r['quota']} qoldi"
        src = " (.env)" if r["added"] == "env" else (f" — {r['added']}" if r["added"] else "")
        err = f"\n    oxirgi rad: {r['error']}" if r["error"] else ""
        lines.append(f"{mark} {r['n']}. <code>{r['mask']}</code> — {state}{src}{err}")
    if rows and all(r["failed"] or r["spent"] for r in rows):
        lines += ["", "🚨 Hamma kalit tugagan yoki yaroqsiz: kredit to'ldiring yoki yangi kalit qo'shing."]
    lines += ["", "Kalit limiti tugasa yoki rad etilsa, adminlarga darhol xabar keladi."]
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Kalit qo'shish", callback_data="brave_add")
    if len(rows) > 1:
        kb.button(text="⏭ Keyingi kalitga o'tish", callback_data="brave_skip")
    for r in rows:
        if not r["active"]:
            kb.button(text=f"▶️ {r['n']}-kalitga o'tish", callback_data=f"brave_use:{r['n'] - 1}")
    kb.button(text="♻️ Hisoblagichlarni nollash", callback_data="brave_reset")
    for r in rows:
        if r["added"] != "env":
            kb.button(text=f"🗑 {r['n']}-kalitni o'chirish", callback_data=f"brave_ask:{r['n'] - 1}")
    kb.button(text="❌ Yopish", callback_data="brave_close")
    kb.adjust(1)
    return "\n".join(lines), kb.as_markup()


@router.message(F.text == "🔑 Brave kalitlari")
async def handle_brave_keys(message: Message):
    if not is_admin(message.from_user.id):
        return
    text, markup = _brave_keys_view()
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "brave_add")
async def brave_add_start(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.waiting_for_brave_key)
    await callback.message.answer("Yangi Brave Search API kalitini yuboring (bir xabarda bir nechta bo'lsa — har biri "
                                  "alohida qatorda). Xavfsizlik uchun xabaringiz o'chiriladi.")
    await callback.answer()


@router.message(AdminStates.waiting_for_brave_key, F.text)
async def brave_add_finish(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    from services import brave_keys

    added = [k for k in (line.strip() for line in message.text.splitlines())
             if len(k) >= 16 and " " not in k and brave_keys.add(k)]
    await state.clear()
    try:
        await message.delete()
    except Exception:
        pass
    text, markup = _brave_keys_view()
    head = f"✅ {len(added)} ta kalit qo'shildi.\n\n" if added else "⚠️ Yangi kalit qo'shilmadi (noto'g'ri yoki bor).\n\n"
    await message.answer(head + text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "brave_reset")
async def brave_reset(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from services import brave_keys

    brave_keys.reset()
    text, markup = _brave_keys_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("Nollandi")


@router.callback_query(F.data.startswith("brave_del:"))
async def brave_delete(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from services import brave_keys

    brave_keys.remove(int(callback.data.split(":", 1)[1]))
    text, markup = _brave_keys_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("O'chirildi")


@router.callback_query(F.data.startswith("brave_use:"))
async def brave_use(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from services import brave_keys

    brave_keys.activate(int(callback.data.split(":", 1)[1]))
    text, markup = _brave_keys_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("Faol kalit almashtirildi")


@router.callback_query(F.data == "brave_skip")
async def brave_skip(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    from services import brave_keys

    nxt = brave_keys.skip()
    text, markup = _brave_keys_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer("Keyingi kalitga o'tildi" if nxt >= 0 else "Ishlaydigan kalit qolmadi")


@router.callback_query(F.data.startswith("brave_ask:"))
async def brave_delete_ask(callback: CallbackQuery):
    """O'chirishdan oldin tasdiq — tugma tasodifan bosilsa kalit yo'qolmasin."""
    if not is_admin(callback.from_user.id):
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    from services import brave_keys

    index = int(callback.data.split(":", 1)[1])
    rows = brave_keys.status()
    if not 0 <= index < len(rows):
        await callback.answer("Kalit topilmadi")
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Ha, o'chirilsin", callback_data=f"brave_del:{index}")
    kb.button(text="↩️ Yo'q, qaytish", callback_data="brave_back")
    kb.adjust(1)
    await callback.message.edit_text(f"🗑 {index + 1}-kalit (<code>{rows[index]['mask']}</code>) rostdan o'chirilsinmi?",
                                     reply_markup=kb.as_markup(), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "brave_back")
async def brave_back(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    text, markup = _brave_keys_view()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "brave_close")
async def brave_close(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_reply_markup(reply_markup=None)
    await callback.answer()
