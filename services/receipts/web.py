"""Sayt orqali balansni to'ldirish: chek yuklash (bot bilan bir xil tekshiruv qoidalari).

To'lov tizimlari (Click, Payme, Uzum) keyinroq ulanadi: shu uchun usullar ro'yxati (`methods`) alohida
turadi va har biri `enabled` bayrog'i bilan keladi. Telegram orqali to'lash shart emas: chek
saytdan yuklanadi, admin kartochkasi esa avvalgidek adminga boradi.
"""
from database import web_accounts as _web_accounts
import logging
from datetime import datetime
from types import SimpleNamespace
from typing import Dict, List, Optional

import config
from database.database import Database
from services import click_pay, payme_pay, uzum_pay
from . import flow, rules, texts

log = logging.getLogger(__name__)

MIN_AMOUNT = 1000
MAX_AMOUNT = 5_000_000
from .accept import MAX_BYTES as MAX_FILE, MAX_MB  # noqa: E402  (faqat rasm yoki PDF, 5 MB gacha)
PRESETS = (10_000, 15_000, 20_000, 25_000, 30_000, 50_000)

# Saytda (edufayl.org) kartaga o'tkazma + chek yuklash. Admin «🎛 Funksiyalar boshqaruvi»dan o'chiradi (masalan,
# kechasi cheklarni tekshiradigan odam yo'q). Bot va 3D Slides (slides3d.cloud) to'lovlariga ta'sir qilmaydi.
CARD_FEATURE = "site_card_pay"
CARD_OFF_TEXT = ("Kartaga o'tkazma hozir vaqtincha o'chirilgan. Click, Payme yoki Uzum orqali to'lang "
                 "yoki birozdan keyin (ertalab) qayta urinib ko'ring.")


async def card_available() -> bool:
    """Saytda kartaga to'lov ochiqmi (sukut — ha). Holatni o'qib bo'lmasa — ochiq."""
    try:
        return bool(await Database().get_feature_status(CARD_FEATURE))
    except Exception as exc:                      # noqa: BLE001
        log.warning("Kartaga to'lov holati o'qilmadi: %s", exc)
        return True


def card_view(number: str) -> str:
    number = "".join(ch for ch in str(number or "") if ch.isdigit())
    return " ".join(number[i:i + 4] for i in range(0, len(number), 4))


def methods(click_on: Optional[bool] = None, payme_on: Optional[bool] = None,
            uzum_on: Optional[bool] = None, card_on: bool = True) -> List[Dict]:
    """Balansni to'ldirish usullari. `enabled=False` — tez orada (Uzum) yoki o'chirilgan.

    `click_on`/`payme_on` — `available()` natijasi (admin tugmasi ham hisobga olingan); berilmasa kalitlarga qaraladi.
    """
    if click_on is None:
        click_on = click_pay.enabled()
    if payme_on is None:
        payme_on = payme_pay.enabled()
    if uzum_on is None:
        uzum_on = uzum_pay.enabled() and not config.UZUM_TEST
    cards = [card_view(c) for c in (config.PAYMENT_CARD, config.PAYMENT_CARD_2) if c] if card_on else []
    return [
        {"key": "receipt", "label": "Kartaga o'tkazma (chek yuklash)", "enabled": bool(card_on),
         "cards": cards, "owner": config.PAYMENT_CARD_OWNER if card_on else "",
         "note": "Pulni kartalardan biriga o'tkazing, so'ng to'lov chekini yuklang." if card_on else CARD_OFF_TEXT},
        {"key": "click", "label": "Click", "enabled": bool(click_on)},
        {"key": "payme", "label": "Payme", "enabled": bool(payme_on)},
        {"key": "uzum", "label": "Uzum", "enabled": bool(uzum_on)},
    ]


class WebMessage:
    """Telegram xabari o'rnini bosuvchi: `flow._process` faqat shu ko'rinishdan foydalanadi."""

    def __init__(self, bot, telegram_id: int, data: bytes, filename: str, mime: str):
        self.bot = bot
        self.chat = SimpleNamespace(id=telegram_id)
        self.message_id = 0
        self.web_data = data
        self.web_name = filename or ""
        self.web_mime = mime or ""
        self.replies: List[str] = []

    async def answer(self, text: str, reply_markup=None, parse_mode=None, **_):
        # Telegram belgilari (Markdown yulduzchalari) saytda ko'rinmasin.
        self.replies.append(str(text).replace("*", "").replace("`", ""))
        return SimpleNamespace(delete=_noop)

    async def send_copy(self, bot, admin_id: int, silent: bool = False) -> Optional[str]:
        """Chek faylini adminga yuboradi va Telegram `file_id` ni qaytaradi."""
        from aiogram.types import BufferedInputFile

        is_image = self.web_mime.startswith("image/") or self.web_name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        file = BufferedInputFile(self.web_data, filename=self.web_name or ("chek.jpg" if is_image else "chek"))
        if is_image:
            sent = await bot.send_photo(admin_id, file, disable_notification=silent)
            return sent.photo[-1].file_id if sent.photo else None
        sent = await bot.send_document(admin_id, file, disable_notification=silent)
        return sent.document.file_id if sent.document else None


async def _noop(*_, **__):
    return None


def _validate(amount, size: int) -> int:
    try:
        amount = int(amount)
    except (TypeError, ValueError):
        raise ValueError("Summani raqam bilan kiriting.")
    if amount < MIN_AMOUNT:
        raise ValueError(f"Minimal to'lov miqdori {MIN_AMOUNT:,} so'm.".replace(",", " "))
    if amount > MAX_AMOUNT:
        raise ValueError(f"Bir martalik to'lov {MAX_AMOUNT:,} so'mdan oshmasin.".replace(",", " "))
    if size <= 0:
        raise ValueError("Chek fayli bo'sh.")
    if size > MAX_FILE:
        raise ValueError(f"Fayl {MAX_MB} MB dan katta.")
    return amount


async def submit(bot, telegram_id: int, amount, started_iso: str, data: bytes, filename: str, mime: str) -> Dict:
    """Chekni tekshiradi. Qaytadi: {verdict, message, retry, credited}. `ValueError` — noto'g'ri kiritish."""
    amount = _validate(amount, len(data))
    from . import accept
    if accept.problem(filename, mime, len(data)):
        raise ValueError("Chek sifatida faqat rasm (JPG, PNG) yoki PDF qabul qilinadi.")
    user = await Database.get_user(telegram_id)
    if not user:
        raise ValueError("Avval botda /start bosing.")
    lang = user.language if user.language in ("uz", "ru", "en") else "uz"
    if _web_accounts.is_web_only(telegram_id):      # admin kartasida email ko'rinsin
        user.web_email = ((await _web_accounts.identity_of(telegram_id)) or {}).get("email", "")
    try:
        datetime.fromisoformat(started_iso)
    except (TypeError, ValueError):
        started_iso = rules.now_tashkent().isoformat()

    # Bir chek — bir marta: shu mijoz adminga yetib borgan chekini qayta yuklasa, u adminga bormaydi.
    from . import once
    try:
        seen = await once.find(telegram_id, data)
    except Exception as exc:
        log.warning("Sayt cheki takrorini tekshirib bo'lmadi (%s): %s", telegram_id, exc)
        seen = None
    if seen:
        return {"verdict": "own_pending", "retry": False, "credited": None, "pending": seen["status"] == "pending",
                "message": texts.user_text(lang, once.reply_key(seen["status"])).replace("*", "")}

    # Click/Payme/Uzum orqali shu summa yaqinda avtomatik qabul qilingan — bu o'sha to'lovning cheki, adminga bormaydi.
    from . import auto_paid
    paid = await auto_paid.match(telegram_id, amount)
    if paid:
        return {"verdict": "auto_paid", "retry": True, "credited": None, "pending": False,
                "message": auto_paid.user_reply(lang, paid).replace("*", "")}

    web = WebMessage(bot, telegram_id, data, filename, mime)
    state = {"payment_amount": amount, "payment_started_at": started_iso}
    outcome = await flow.process_web(web, state, Database, user, lang)
    if outcome is None:
        return await _manual(web, bot, user, amount, lang)
    if outcome.payment_id:
        await once.remember(telegram_id, data, "", outcome.payment_id)

    credited = None
    pending = False
    if outcome.payment_id:
        payment = await Database.get_payment_by_id(outcome.payment_id)
        status = str(getattr(payment, "status", "")) if payment else ""
        if status == "approved":
            credited = int(payment.amount)
        pending = status == "pending"       # AI rad etgan to'lov («rejected») kutilmoqda deb ko'rsatilmaydi
    return {"verdict": outcome.verdict, "message": "\n\n".join(web.replies), "retry": not outcome.clear_state,
            "credited": credited, "pending": pending}


async def _manual(web: WebMessage, bot, user, amount: int, lang: str) -> Dict:
    """AI o'chiq yoki ishlamadi: chek odam tekshiruviga yuboriladi (botdagi avvalgi qo'lda yo'l)."""
    from bot.keyboards import get_payment_review_keyboard

    payment_id = await Database.create_payment(user.id, amount, "", "web")
    from . import once
    await once.remember(user.telegram_id, web.web_data, "", payment_id)
    from services import admin_bot
    bot = admin_bot.for_admins(bot)
    link = await _web_accounts.admin_label(user)
    text = (f"🧾 Yangi to'lov (sayt):\n👤 Foydalanuvchi: {link}\n💵 Summasi: {amount:,} so'm\n"
            f"📅 To'lov ID: {payment_id}\n\n⬆️ Yuqoridagi chekni tekshiring va to'lovni tasdiqlang:")
    sent_any = False
    for admin_id in config.ADMIN_IDS:
        try:
            file_id = await web.send_copy(bot, admin_id)
            if file_id:
                await Database.set_payment_screenshot(payment_id, file_id)
            sent = await bot.send_message(admin_id, text, reply_markup=get_payment_review_keyboard(payment_id))
            await Database.add_payment_admin_message(payment_id, sent.chat.id, sent.message_id, text=text)
            sent_any = True
        except Exception as exc:
            log.error("Admin %s ga sayt cheki yuborilmadi: %s", admin_id, exc)
    message = texts.user_text(lang, "review")
    if not sent_any:
        message = "❌ Chekni adminga yuborib bo'lmadi. Birozdan keyin qayta urinib ko'ring."
    return {"verdict": "review", "message": message.replace("*", ""), "retry": not sent_any,
            "credited": None, "pending": sent_any}
