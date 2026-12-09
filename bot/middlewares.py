from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from database.database import Database
from config import ADMIN_IDS, ADMIN_CONTACT
from translations import set_kazakh, reset_kazakh, kazakh_scope
import logging

logger = logging.getLogger(__name__)

class DatabaseMiddleware(BaseMiddleware):
    """Middleware to inject database instance"""

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        data["db"] = Database()
        return await handler(event, data)

class LanguageMiddleware(BaseMiddleware):
    """Middleware to inject user language and feature statuses"""

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        db = data.get("db")
        kazakh_token = None
        if db:
            user_id = event.from_user.id
            user = await db.get_user(user_id)

            if not user:
                logger.warning(f"⚠️ User not found in database: user_id={user_id}, defaulting to 'uz' language")

            data["user_lang"] = user.language if user else "uz"
            data["user"] = user
            # Qozoq foydalanuvchi: `user_lang` "ru" bo'lib qoladi, matnlar esa
            # qozoqchada chiqadi (translations.py dagi izohga qarang).
            kazakh_token = set_kazakh(bool(user and getattr(user, "kazakh", False)))

            # Add feature statuses
            data["presentation_enabled"] = await db.get_feature_status("presentation")
            data["independent_work_enabled"] = await db.get_feature_status("independent_work")
            data["referat_enabled"] = await db.get_feature_status("referat")
        try:
            return await handler(event, data)
        finally:
            if kazakh_token is not None:
                reset_kazakh(kazakh_token)

class BlockedUserMiddleware(BaseMiddleware):
    """Middleware to check if user is blocked"""
    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id

        # Skip check for admins
        if user_id in ADMIN_IDS:
            return await handler(event, data)

        # Check if user is blocked
        db = Database()
        is_blocked = await db.is_user_blocked(user_id)

        if is_blocked:
            # Don't process the message/callback for blocked users
            if isinstance(event, Message):
                await event.answer("🚫 Siz botdan foydalanish huquqiga ega emassiz. "
                                   f"Adminga murojaat qiling: {ADMIN_CONTACT}")
            elif isinstance(event, CallbackQuery):
                await event.answer("🚫 Siz botdan foydalanish huquqiga ega emassiz. "
                                   f"Adminga murojaat qiling: {ADMIN_CONTACT}", show_alert=True)
            return

        return await handler(event, data)

class CommandResetMiddleware(BaseMiddleware):
    """Buyruq yoki menyu tugmasi kelsa, tugallanmagan suhbat holatini bekor qiladi.

    Har bir xizmat o'z holatida hamma xabarni ushlaydi: kitob tarjimasi
    fayl kutayotganda `/admin` yozilsa ham "fayl turi to'g'ri kelmadi"
    derdi va mijoz fayl tashlamaguncha undan chiqolmasdi. Buyruq esa
    doim yangi harakat — oldingisi bekor qilinadi.

    `outer_middleware` sifatida ulanadi: holat filtrlari tekshirilishidan
    oldin ishlaydi.
    """

    # Shu buyruqlar aynan holat ichida ishlaydi (do'kon: nashrni bekor qilish).
    KEEP = {"bekor"}
    # `/start <parametr>` — mini ilovadan qaytish: buyurtma holati saqlanadi. «Rahmat» personajini mini ilovada
    # tanlash `/start thx_<kalit>` bilan qaytadi; holat tozalansa, buyurtma sozlamalari yo'qolardi.
    KEEP_START_PREFIXES = ("thx_",)

    _menu_labels = None

    @classmethod
    def menu_labels(cls) -> set:
        """Asosiy menyu tugmalarining barcha tillardagi yozuvi."""
        if cls._menu_labels is None:
            labels = set()
            try:
                from bot.keyboards import get_main_keyboard

                for lang, kazakh in (("uz", False), ("ru", False), ("en", False), ("ru", True)):
                    with kazakh_scope(kazakh):       # ("ru", True) — qozoqcha menyu
                        for row in get_main_keyboard(lang).keyboard:
                            labels.update(button.text.strip() for button in row)
            except Exception as exc:
                logger.warning("Menyu tugmalari yig'ilmadi: %s", exc)
            cls._menu_labels = labels
        return cls._menu_labels

    _admin_labels = None

    @classmethod
    def admin_labels(cls) -> set:
        if cls._admin_labels is None:
            try:
                from bot.keyboards import get_admin_keyboard

                cls._admin_labels = {b.text.strip() for row in get_admin_keyboard().keyboard for b in row}
            except Exception as exc:
                logger.warning("Admin tugmalari yig'ilmadi: %s", exc)
                cls._admin_labels = set()
        return cls._admin_labels

    async def __call__(self, handler, event: Message, data: Dict[str, Any]) -> Any:
        text = (getattr(event, "text", None) or "").strip()
        state = data.get("state")
        if state is not None and data.get("raw_state"):
            # Asosiy menyu tugmasi ham yangi harakat: ilgari "Professional
            # xizmatlar" tugmasi taqdimot mavzusi bo'lib qolgan edi.
            # Admin reklama tugmasiga "📞 Yordam" kabi nom yozishi mumkin —
            # uning holatlariga tegilmaydi.
            if text in self.menu_labels() and not str(data["raw_state"]).startswith("AdminStates"):
                await state.clear()
                data["raw_state"] = None
            # Admin biror kiritishni kutayotgan holatda (namuna fayli, reklama matni,
            # mijozga xabar, promokod ...) admin menyusi tugmasini bossa, kutish bekor
            # bo'ladi va tugma o'z ishini qiladi. Ilgari faqat namuna holati bekor
            # bo'lardi: qolganida "🔄 Botni yangilash" bosilsa promokod yaratilar,
            # mijozga xabar bo'lib ketar yoki jimgina o'chirilardi.
            elif (str(data["raw_state"]).startswith(("SampleStates", "AdminStates", "G3dAdmin"))
                  and text in self.admin_labels()):
                await state.clear()
                data["raw_state"] = None
            elif text.startswith("/"):
                parts = text[1:].split(maxsplit=1) if len(text) > 1 else []
                command = parts[0].split("@", 1)[0].lower() if parts else ""
                argument = parts[1].strip() if len(parts) > 1 else ""
                keep_start = command == "start" and argument.startswith(self.KEEP_START_PREFIXES)
                if command and command not in self.KEEP and not keep_start:
                    await state.clear()
                    data["raw_state"] = None
        return await handler(event, data)


class UzScriptMiddleware(BaseMiddleware):
    """Mijoz hujjatni yangi o'zbek lotin alifbosida tanlagan bo'lsa (FSM: `uz_new`), shu
    so'rov ichidagi hamma ish (AI so'rovlari, fayl yaratish) shu yozuvda bo'ladi.

    Yozuv `uz_script.use` orqali kontekstga qo'yiladi: handler ichida boshlangan fon
    vazifalariga ham o'tadi, tayyor fayllar `uz_script.wrap_file_methods` orqali o'giriladi.
    """

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        from services import uz_script

        state = data.get("state")
        new_alphabet = False
        if state is not None:
            try:
                fsm = await state.get_data()
                if fsm.get("topic") or "uz_new" in fsm:
                    new_alphabet = bool(fsm.get("uz_new"))
                else:
                    # Balans to'ldirilgach buyurtma FSM dan emas, saqlangan nusxadan tiklanadi.
                    from bot import checkout
                    user = getattr(event, "from_user", None)
                    saved = checkout.pending(user.id) if user else {}
                    new_alphabet = bool((saved.get("data") or {}).get("uz_new"))
            except Exception:
                new_alphabet = False
        if not new_alphabet:
            return await handler(event, data)
        token = uz_script.use(uz_script.LATIN_NEW)
        try:
            return await handler(event, data)
        finally:
            uz_script.reset(token)
