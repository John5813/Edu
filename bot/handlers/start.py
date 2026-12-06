import logging
import sqlite3
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from bot.keyboards import get_language_keyboard, get_main_keyboard, get_subscription_check_keyboard
from database.database import Database
from services.channel_service import ChannelService
from translations import get_text, kazakh_scope, legacy_language
from config import ADMIN_IDS

router = Router()
logger = logging.getLogger(__name__)

@router.message(Command("start"))
async def start_command(message: Message, state: FSMContext, db: Database):
    """Handle /start command"""
    # IMPORTANT: Clear any active state when /start is pressed
    await state.clear()
    
    user_id = message.from_user.id
    user = await db.get_user(user_id)

    # Extract referral code from command if present (e.g., /start ref_ABC123)
    referral_code = None
    referred_by_id = None
    if message.text and len(message.text.split()) > 1:
        command_args = message.text.split()[1]
        if command_args.startswith("ref_"):
            referral_code = command_args[4:]  # Remove "ref_" prefix
            
            # Get referrer by referral code
            referrer = await db.get_user_by_referral_code(referral_code)
            if referrer and referrer.telegram_id != user_id:
                referred_by_id = referrer.telegram_id
                await state.update_data(referred_by=referred_by_id)

    # Sayt (edufayl.org) orqali kirish: /start weblogin_<token>
    if message.text and len(message.text.split()) > 1 and message.text.split()[1].startswith("weblogin_"):
        try:
            from database import web_store

            confirmed = await web_store.confirm_login(message.text.split()[1][len("weblogin_"):], user_id)
            await message.answer("✅ Saytga kirish tasdiqlandi. Brauzerga qayting." if confirmed
                                 else "⌛ Kirish havolasi eskirgan. Saytdan qaytadan urinib ko'ring.")
        except Exception as web_err:
            logger.warning("Sayt orqali kirishni tasdiqlab bo'lmadi: %s", web_err)

    # Tekin taqdimot havolasi (Instagram avtojavobi): /start g_<kod> — menyudan keyin sovg'a tugmasi beriladi.
    gift_code = None
    if message.text and len(message.text.split()) > 1:
        from database import gift_links

        gift_code = gift_links.code_of(message.text.split()[1])

    # Reklama havolasi (Instagram reklamasi, `/go/<kod>` orqali): /start ad_<kod>. Kim kirdi — yangi yoki eski mijoz —
    # shu yerda, mijoz bazaga yozilishidan OLDIN aniqlanadi. Hisob xatosi mijozning kirishini to'smaydi.
    if message.text and len(message.text.split()) > 1:
        from database import ad_links

        ad_code = ad_links.code_of(message.text.split()[1])
        if ad_code:
            try:
                await ad_links.record_start(ad_code, user_id, was_new=user is None)
            except Exception as ad_err:
                logger.warning("Reklama havolasi hisobi yozilmadi (%s): %s", ad_code, ad_err)

    # Saytdagi Google akkauntni shu Telegramga ulash: /start weblink_<token> (avval aniq tasdiq so'raladi)
    if message.text and len(message.text.split()) > 1 and message.text.split()[1].startswith("weblink_"):
        await _offer_web_link(message, message.text.split()[1][len("weblink_"):], user)

    if not user:
        # Check if admin pre-added this user by username (temp negative ID record)
        temp_balance = 0
        username_now = message.from_user.username
        if username_now:
            temp_user = await db.get_user_by_username(username_now)
            if temp_user and temp_user.telegram_id < 0:
                temp_balance = temp_user.balance or 0
                # Remove the temporary placeholder record
                try:
                    from database.database import DATABASE_FILE
                    import aiosqlite
                    async with aiosqlite.connect(DATABASE_FILE) as _db:
                        await _db.execute("DELETE FROM users WHERE telegram_id = ?", (temp_user.telegram_id,))
                        await _db.commit()
                    logger.info(f"Merged temp record for @{username_now} (balance={temp_balance}) into real user {user_id}")
                except Exception as merge_err:
                    logger.warning(f"Could not delete temp user record: {merge_err}")

        # CRITICAL: Create user IMMEDIATELY on /start to prevent silent failures
        logger.info(f"Creating new user on /start: telegram_id={user_id}, username={username_now}, referred_by={referred_by_id}")
        try:
            user = await db.create_user(
                telegram_id=user_id,
                username=username_now,
                first_name=message.from_user.first_name,
                language="uz",  # Default language, will be updated when user selects
                referred_by=referred_by_id
            )
            logger.info(f"✅ User created successfully on /start: user_id={user_id}")

            # Transfer pre-added balance from temp record if any
            if temp_balance > 0:
                await db.update_user_balance(user_id, temp_balance)
                logger.info(f"✅ Transferred pre-added balance {temp_balance} to user {user_id}")
                try:
                    await message.bot.send_message(
                        user_id,
                        f"💰 Hisobingizga <b>{temp_balance:,} so'm</b> qo'shib qo'yilgan edi — muvaffaqiyatli o'tkazildi!",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass

            # Check if startup bonus is enabled and add 5000 so'm
            startup_bonus_enabled = await db.get_feature_status("startup_bonus")
            if startup_bonus_enabled:
                STARTUP_BONUS = 5000
                await db.update_user_balance(user_id, STARTUP_BONUS)
                logger.info(f"✅ Startup bonus {STARTUP_BONUS} added to user {user_id}")
            
            # Process referral signup bonus if applicable
            if referred_by_id:
                try:
                    # Create referral record
                    await db.create_referral(referred_by_id, user_id)

                    # Give 2500 som signup bonus to referrer
                    SIGNUP_BONUS = 2500
                    await db.update_user_balance(referred_by_id, SIGNUP_BONUS)
                    await db.update_referral_earnings(referred_by_id, user_id, SIGNUP_BONUS)
                    await db.update_signup_bonus(referred_by_id, user_id, True)

                    # Notify referrer
                    referrer_user = await db.get_user(referred_by_id)
                    if referrer_user:
                        bonus_text = {
                            'uz': f"🎉 Yangi foydalanuvchi sizning havolangiz orqali botga qo'shildi!\n💰 +{SIGNUP_BONUS:,} so'm hisobingizga qo'shildi.",
                            'ru': f"🎉 Новый пользователь присоединился к боту по вашей ссылке!\n💰 +{SIGNUP_BONUS:,} сум добавлено на ваш счет.",
                            'en': f"🎉 New user joined the bot via your referral link!\n💰 +{SIGNUP_BONUS:,} som added to your balance."
                        }
                        from services import site_mode
                        if site_mode.active():          # sayt rejimida botda pul summasi yozilmaydi
                            from translations import get_text as _gt
                            bonus_text = {code: _gt(code, "site_mode_referral_joined") for code in ("uz", "ru", "en")}
                        try:
                            await message.bot.send_message(
                                referred_by_id,
                                bonus_text.get(referrer_user.language, bonus_text['uz'])
                            )
                        except Exception as e:
                            logger.error(f"Failed to notify referrer {referred_by_id}: {e}")
                except Exception as e:
                    logger.error(f"Error processing referral: {e}")
        except sqlite3.IntegrityError:
            # /start ikki marta tez bosildi: parallel so'rov mijozni allaqachon yaratgan (bonuslarni ham u berdi).
            user = await db.get_user(user_id)
            if user is None:
                raise
            logger.info(f"User {user_id} parallel /start bilan yaratilgan — qayta yaratilmadi")
        except Exception as e:
            logger.error(f"❌ CRITICAL: Failed to create user on /start {user_id}: {e}", exc_info=True)
            await message.answer(
                "❌ Xatolik yuz berdi. Iltimos, qaytadan /start bosing.\n\n"
                "❌ Произошла ошибка. Пожалуйста, нажмите /start снова.\n\n"
                "❌ An error occurred. Please press /start again."
            )
            return
        
        # New user - show language selection
        await message.answer(
            "@EDUfail_bot sizga mustaqil ish referat va taqdimotlarni tez va sifatli yaratib beradi.\n"
            "4 tilda: o'zbek, rus, ingliz, qozoq\n\n"
            "Tilni tanlang / Выберите язык / Choose language / Тілді таңдаңыз:",
            reply_markup=get_language_keyboard()
        )
    else:
        # Existing user - show brief welcome back, then check channel subscription
        welcome_texts = {
            'uz': "👋 Xush kelibsiz! @Edufayl_bot — akademik hujjatlar yaratish boti.",
            'ru': "👋 Добро пожаловать! @Edufayl_bot — бот для создания академических документов.",
            'en': "👋 Welcome back! @Edufayl_bot — academic document creation bot.",
        }
        lang = user.language if user.language in welcome_texts else 'uz'
        welcome = welcome_texts[lang]
        if getattr(user, "kazakh", False):
            welcome = "👋 Қош келдіңіз! @Edufayl_bot — академиялық құжаттар жасау боты."
        await message.answer(welcome)
        await check_subscription_and_show_menu(message, user, db)

    if gift_code:
        try:
            from bot.handlers.reengage import offer_link_gift

            await offer_link_gift(message, db, gift_code)
        except Exception as gift_err:
            logger.warning("Tekin taqdimot havolasi ishlamadi (%s): %s", gift_code, gift_err)

@router.callback_query(F.data.startswith("lang_"))
async def language_selected(callback: CallbackQuery, state: FSMContext, db: Database):
    """Handle language selection - only update language preference"""
    language = callback.data.split("_")[1]
    user_id = callback.from_user.id
    
    logger.info(f"Language selection callback: user_id={user_id}, language={language}")

    # Get user (should exist from /start handler)
    user = await db.get_user(user_id)
    
    if not user:
        # This should NOT happen if /start worked correctly
        logger.error(f"❌ CRITICAL: User not found in language_selected callback: user_id={user_id}")
        await callback.answer(
            "❌ Xatolik yuz berdi. Iltimos, /start bosing.\n\n"
            "❌ Произошла ошибка. Пожалуйста, нажмите /start.\n\n"
            "❌ An error occurred. Please press /start.",
            show_alert=True
        )
        return
    
    # Update language preference
    await db.update_user_language(user_id, language)
    # Qozoq tili bazada "kk", botning qolgan qismida "ru" + qozoq belgisi.
    user.language, user.kazakh = legacy_language(language)
    logger.info(f"✅ Language updated: user_id={user_id}, new_language={language}")

    # Delete the language selection message
    await callback.message.delete()

    # Check channel subscription
    with kazakh_scope(user.kazakh):
        await check_subscription_and_show_menu(callback.message, user, db)

async def check_subscription_and_show_menu(message: Message, user, db: Database):
    """Check channel subscription and show main menu"""
    channels = await db.get_active_channels()

    if channels:
        # Check subscription to all required channels
        channel_service = ChannelService(message.bot)
        is_subscribed = await channel_service.check_user_subscription(user.telegram_id, channels)

        if not is_subscribed:
            # Show subscription requirement
            if user.language == "uz":
                text = "📢 Botdan foydalanish uchun quyidagi kanallarga a'zo bo'lishingiz shart:\n\n👇 Kanalga o'tish uchun tugmani bosing:"
            elif user.language == "ru":
                text = "📢 Для использования бота необходимо подписаться на следующие каналы:\n\n👇 Нажмите кнопку для перехода в канал:"
            else:  # en
                text = "📢 To use the bot, you must subscribe to the following channels:\n\n👇 Click the button to go to the channel:"

            await message.answer(
                text,
                reply_markup=get_subscription_check_keyboard(user.language, channels)
            )
            return

    # Show main menu with language selected message
    await message.answer(
        get_text(user.language, "language_selected"),
        reply_markup=await _main_keyboard(user.language, db)
    )


async def _main_keyboard(language: str, db: Database):
    """Bosh menyu — hamma xizmat bayroqlari bilan.

    Eski tugma yoki tanilmagan xabarga javobda ham aynan shu menyu
    yuboriladi: mijozning eski klaviaturasi yangisiga almashadi va
    /start bosish shart bo'lmaydi.
    """
    return get_main_keyboard(
        language,
        await db.get_feature_status("presentation"),
        await db.get_feature_status("independent_work"),
        await db.get_feature_status("referat"),
        media_enabled=await db.get_feature_status("media"),
        book_translate_enabled=await db.get_feature_status("book_translate"),
        mahsus_ishlanma_enabled=await db.get_feature_status("mahsus_ishlanma"),
    )

@router.callback_query(F.data == "check_subscription")
async def check_subscription(callback: CallbackQuery, db: Database, user_lang: str):
    """Handle subscription check"""
    user_id = callback.from_user.id
    channels = await db.get_active_channels()

    if channels:
        channel_service = ChannelService(callback.message.bot)
        is_subscribed = await channel_service.check_user_subscription(user_id, channels)

        if is_subscribed:
            media_enabled = await db.get_feature_status("media")
            book_translate_enabled = await db.get_feature_status("book_translate")
            mahsus_ishlanma_enabled = await db.get_feature_status("mahsus_ishlanma")
            await callback.message.edit_text(
                get_text(user_lang, "subscription_verified"),
                reply_markup=None
            )
            await callback.message.answer(
                "🎓 Bot ishga tayyor!",
                reply_markup=get_main_keyboard(user_lang, media_enabled=media_enabled, book_translate_enabled=book_translate_enabled, mahsus_ishlanma_enabled=mahsus_ishlanma_enabled)
            )
        else:
            await callback.answer(
                get_text(user_lang, "subscription_not_verified"),
                show_alert=True
            )
    else:
        # No channels required
        media_enabled = await db.get_feature_status("media")
        book_translate_enabled = await db.get_feature_status("book_translate")
        mahsus_ishlanma_enabled = await db.get_feature_status("mahsus_ishlanma")
        await callback.message.edit_text(
            get_text(user_lang, "subscription_verified"),
            reply_markup=None
        )
        await callback.message.answer(
            "🎓 Bot ishga tayyor!",
            reply_markup=get_main_keyboard(user_lang, media_enabled=media_enabled, book_translate_enabled=book_translate_enabled, mahsus_ishlanma_enabled=mahsus_ishlanma_enabled)
        )

@router.message(Command("admin"))
async def admin_command(message: Message):
    """Handle /admin command"""
    user_id = message.from_user.id
    if user_id in ADMIN_IDS:
        from bot.keyboards import get_admin_keyboard
        await message.answer(
            "👨‍💼 Admin panel",
            reply_markup=get_admin_keyboard()
        )
    else:
        await message.answer("❌ Sizda admin huquqi yo'q.")

@router.message(StateFilter(None))
async def handle_unknown_message(message: Message, state: FSMContext, db: Database):
    """Handle any unrecognized message - catch-all handler (only when no active state)"""
    user_id = message.from_user.id
    user = await db.get_user(user_id)

    if not user:
        await message.answer(
            "👋 Salom! Botdan foydalanish uchun /start buyrug'ini bosing.\n\n"
            "👋 Привет! Нажмите /start для использования бота.\n\n"
            "👋 Hello! Press /start to use the bot."
        )
    else:
        # Ko'pincha bu eski klaviaturadagi tugma yoki bot yangilanganda
        # uzilib qolgan jarayon — menyu yangisi bilan almashtiriladi.
        if user.language == "uz":
            text = ("❓ Bu buyruq tushunilmadi yoki bot yangilangan. "
                    "Menyu yangilandi — quyidagi tugmalardan birini tanlang:")
        elif user.language == "ru":
            text = ("❓ Команда не распознана или бот обновлён. "
                    "Меню обновлено — выберите одну из кнопок ниже:")
        else:
            text = ("❓ Command not recognized or the bot was updated. "
                    "The menu is refreshed — please choose a button below:")

        await message.answer(
            text,
            reply_markup=await _main_keyboard(user.language, db)
        )


_STALE_BUTTON = {
    "uz": "Bu tugma eskirgan (bot yangilangan). Menyudan xizmatni qaytadan tanlang.",
    "ru": "Эта кнопка устарела (бот обновлён). Выберите услугу в меню заново.",
    "en": "This button is outdated (the bot was updated). Choose the service again from the menu.",
}
_WRONG_STEP = {
    "uz": ("❓ Bu bosqichda boshqa javob kutilmoqda. So'ralgan ma'lumotni "
           "yuboring yoki qaytadan boshlash uchun menyudan xizmatni tanlang."),
    "ru": ("❓ На этом шаге ожидается другой ответ. Отправьте запрошенные "
           "данные или выберите услугу в меню, чтобы начать заново."),
    "en": ("❓ A different answer is expected at this step. Send what was "
           "asked, or choose the service in the menu to start over."),
}


@router.message()
async def handle_unexpected_in_step(message: Message, state: FSMContext, db: Database):
    """Jarayon ichida kutilmagan xabar (masalan matn o'rniga rasm).

    Ilgari bunday xabarga bot umuman javob bermasdi va mijoz bot
    ishlamay qoldi deb o'ylardi.
    """
    user = await db.get_user(message.from_user.id)
    language = user.language if user else "uz"
    await message.answer(_WRONG_STEP.get(language, _WRONG_STEP["uz"]))


@router.callback_query()
async def handle_stale_button(callback: CallbackQuery, state: FSMContext, db: Database):
    """Hech bir handler tanimagan tugma — eski xabardagi yoki eski
    tizimdagi tugma.

    Ilgari bunday tugma bosilganda hech narsa bo'lmasdi (faqat
    aylanayotgan belgi). Endi mijozga aytiladi va, jarayon ichida
    bo'lmasa, yangi menyu yuboriladi.
    """
    user = await db.get_user(callback.from_user.id)
    language = user.language if user else "uz"
    logger.info("Eskirgan tugma: %s (foydalanuvchi %s)", callback.data,
                callback.from_user.id)
    try:
        await callback.answer(_STALE_BUTTON.get(language, _STALE_BUTTON["uz"]),
                              show_alert=True)
    except Exception:
        pass
    if user and await state.get_state() is None and callback.message:
        await callback.message.answer(
            "👇", reply_markup=await _main_keyboard(language, db))


# ───────────────────────────────────────── saytdagi Google akkauntni Telegramga ulash

_LINK_TEXT = {
    "uz": {"ask": "🔗 Saytdagi Google akkaunt ({email}) shu Telegram akkauntingizga ulansinmi?\n\n"
                  "Saytdagi balans ({balance} so'm) va buyurtmalar shu akkauntga qo'shiladi.\n"
                  "Bu siz boshlagan amal bo'lmasa, «Yo'q» ni bosing.",
           "yes": "✅ Ha, ulash", "no": "❌ Yo'q",
           "done": "✅ Ulandi! Saytdagi balans ({moved} so'm) hisobingizga qo'shildi. Saytga qayting.",
           "cancel": "Bekor qilindi. Hech narsa ulanmadi.",
           "old": "⌛ Havola eskirgan. Saytdagi profildan qaytadan urinib ko'ring."},
    "ru": {"ask": "🔗 Подключить Google-аккаунт с сайта ({email}) к этому Telegram-аккаунту?\n\n"
                  "Баланс с сайта ({balance} сум) и заказы будут добавлены в этот аккаунт.\n"
                  "Если это не вы, нажмите «Нет».",
           "yes": "✅ Да, подключить", "no": "❌ Нет",
           "done": "✅ Подключено! Баланс с сайта ({moved} сум) добавлен на ваш счёт. Вернитесь на сайт.",
           "cancel": "Отменено. Ничего не подключено.",
           "old": "⌛ Ссылка устарела. Повторите попытку в профиле на сайте."},
    "en": {"ask": "🔗 Link the website Google account ({email}) to this Telegram account?\n\n"
                  "The website balance ({balance} som) and orders will be added to this account.\n"
                  "If this wasn't you, press “No”.",
           "yes": "✅ Yes, link", "no": "❌ No",
           "done": "✅ Linked! The website balance ({moved} som) was added to your account. Go back to the site.",
           "cancel": "Cancelled. Nothing was linked.",
           "old": "⌛ The link has expired. Try again from your profile on the website."},
}


def _link_text(language: str, key: str, **kw) -> str:
    table = _LINK_TEXT.get(language) or _LINK_TEXT["uz"]
    return table[key].format(**kw) if kw else table[key]


async def _offer_web_link(message: Message, token: str, user) -> None:
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    from database import web_accounts

    language = (user.language if user else None) or (message.from_user.language_code or "uz")[:2]
    language = language if language in _LINK_TEXT else "uz"
    try:
        info = await web_accounts.link_preview(token)
    except Exception as exc:
        logger.warning("Telegramni ulash havolasi o'qilmadi: %s", exc)
        info = None
    if not info:
        await message.answer(_link_text(language, "old"))
        return
    markup = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=_link_text(language, "yes"), callback_data=f"weblink_ok:{token}"),
        InlineKeyboardButton(text=_link_text(language, "no"), callback_data="weblink_no")]])
    await message.answer(_link_text(language, "ask", email=info["email"] or info["name"] or "Google",
                                    balance=f"{info['balance']:,}"), reply_markup=markup)


@router.callback_query(F.data == "weblink_no")
async def web_link_declined(callback: CallbackQuery, db: Database):
    await callback.answer()
    user = await db.get_user(callback.from_user.id)
    language = user.language if user and user.language in _LINK_TEXT else "uz"
    try:
        await callback.message.edit_text(_link_text(language, "cancel"))
    except Exception:
        pass


@router.callback_query(F.data.startswith("weblink_ok:"))
async def web_link_confirmed(callback: CallbackQuery, db: Database):
    from database import web_accounts

    await callback.answer()
    token = callback.data.split(":", 1)[1]
    user = await db.get_user(callback.from_user.id)
    language = user.language if user and user.language in _LINK_TEXT else "uz"
    if not user:
        await callback.message.edit_text(_link_text(language, "old"))
        return
    try:
        moved = await web_accounts.complete_link(token, callback.from_user.id)
        text = _link_text(language, "done", moved=f"{moved:,}")
    except web_accounts.MergeError as exc:
        text = f"⚠️ {exc}"
    except Exception as exc:
        logger.error("Telegramni ulab bo'lmadi: %s", exc)
        text = _link_text(language, "old")
    try:
        await callback.message.edit_text(text)
    except Exception:
        pass
