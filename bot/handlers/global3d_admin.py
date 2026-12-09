"""«3D Slides» (chet elliklar oynasi, /3d) uchun alohida admin paneli: /admin2.

Har bir sozlama — pastdagi tugma: bosiladi, hozirgi qiymat va namuna ko'rsatiladi, yangisi yoziladi.
Eski «/global narx 1» buyruqlari ham ishlaydi (o'sha tekshiruvlardan o'tadi).
"""
import html
import re
import time
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

from config import ADMIN_IDS
from database.database import Database

router = Router()

B_STATUS = "📋 3D holati"
B_STATS = "📊 3D statistika"
B_VISA = "💳 Visa kartalar"
B_HUMO = "💳 Humo/Uzcard karta"
B_OWNER = "👤 Karta egasi"
B_LINKS = "🔗 Sayt havolalari"
B_PRICE = "💵 3D qo'shish narxi"
B_NEW = "🆕 Yangi taqdimot narxi"
B_MIN = "⬇️ Eng kam to'lov"
B_RATE = "💱 Dollar kursi"
B_RUB = "🇷🇺 Rubl kursi"
B_KZT = "🇰🇿 Tenge kursi"
B_FREE = "🎁 Birinchisi tekin"
B_UP = "⬆️ Tayyor taqdimotga 3D"
B_MOVE = "🌐 Yangi domen"
B_BACK = "⬅️ Asosiy admin panel"
B_CANCEL = "❌ Bekor qilish"
OPEN_BUTTON = "🌍 3D Slides paneli"          # asosiy admin panelidan kirish

# Tugma → (/global kalit so'zi, nima ekanligi, namuna)
FIELDS = {
    B_VISA: ("visa", "Visa karta raqamlari (chet ellik mijozlar shu kartaga o'tkazadi).\n"
                     "Bir nechta bo'lsa — vergul bilan.", "4278 3200 2940 0438, 4231 2000 0870 0782"),
    B_HUMO: ("humo", "Humo/Uzcard karta (Rossiya, MDH mijozlari uchun).", "9860 1234 5678 9012"),
    B_OWNER: ("ega", "Karta egasining ismi (to'lov oynasida ko'rinadi).", "Ism Familiya"),
    B_PRICE: ("narx", "Tayyor taqdimotga 3D qo'shish narxi, dollarda.", "1"),
    B_NEW: ("yangi", "Mavzudan yangi 3D taqdimot yaratish narxi, dollarda.", "2"),
    B_MIN: ("min", "Eng kam to'ldirish summasi, dollarda (ortgani mijoz balansida qoladi).", "3"),
    B_RATE: ("kurs", "1 dollar necha so'm (balans so'mda yuritiladi).", "12800"),
    B_RUB: ("rubl", "1 dollar necha rubl (mijozga taxminiy summa sifatida ko'rsatiladi).", "80"),
    B_KZT: ("tenge", "1 dollar necha tenge (mijozga taxminiy summa sifatida ko'rsatiladi).", "510"),
}

KEYS = {"visa": "g3d_visa", "humo": "g3d_humo", "uzcard": "g3d_humo", "ega": "g3d_owner", "kurs": "g3d_rate",
        "narx": "g3d_price", "yangi": "g3d_new_price", "min": "g3d_min", "rubl": "g3d_rub", "tenge": "g3d_kzt",
        "tekin": "g3d_free", "tayyor": "g3d_upgrade", "domen": "g3d_move"}

PANEL_BUTTONS = (B_STATUS, B_STATS, B_VISA, B_HUMO, B_OWNER, B_LINKS, B_PRICE, B_NEW, B_MIN, B_RATE, B_RUB, B_KZT,
                 B_FREE, B_UP, B_MOVE, B_BACK, OPEN_BUTTON)


class G3dAdmin(StatesGroup):
    value = State()


def _admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def panel_keyboard() -> ReplyKeyboardMarkup:
    rows = [(B_STATUS, B_STATS), (B_VISA, B_HUMO), (B_OWNER, B_LINKS), (B_PRICE, B_NEW), (B_MIN, B_RATE),
            (B_RUB, B_KZT), (B_FREE, B_UP), (B_MOVE, B_BACK)]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in row] for row in rows], resize_keyboard=True,
                               input_field_placeholder="3D Slides sozlamalari")


def _cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=B_CANCEL)]], resize_keyboard=True)


# ───────────────────────────────────────────── qiymatni tekshirish va saqlash (/admin2 va /global uchun umumiy)

async def apply(word: str, value: str) -> Optional[str]:
    """Sozlamani saqlaydi. Xato bo'lsa — admin uchun matn, aks holda None. «-» — standart qiymatga qaytaradi."""
    import services.global3d as g3d

    key = KEYS.get((word or "").lower())
    if not key:
        return "Noma'lum sozlama."
    value = (value or "").strip()
    if value == "-":
        value = ""
    elif key in ("g3d_visa", "g3d_humo"):
        numbers = [re.sub(r"\D", "", x) for x in re.split(r"[,;\n]", value) if re.sub(r"\D", "", x)]
        if not numbers or not all(16 <= len(x) <= 19 for x in numbers):
            return "Karta raqami 16 ta raqamdan iborat bo'lsin (bir nechtasi — vergul bilan)."
        value = ",".join(numbers if key == "g3d_visa" else numbers[:1])
    elif key == "g3d_owner":
        if len(value) < 2:
            return "Ism-familiyani yozing."
    elif key == "g3d_rate":
        value = re.sub(r"\D", "", value)
        if not value or not 1000 <= int(value) <= 100000:
            return "Kurs: 1 dollar necha so'm (masalan 12800)."
    elif key in ("g3d_free", "g3d_upgrade", "g3d_move"):
        value = "0" if value.lower() in ("off", "0", "yo'q", "yoq", "no", "o'chir") else "1"
    else:
        try:
            number = float(value.replace(",", ".").replace("$", "").strip())
        except ValueError:
            number = -1
        if not 0 <= number <= 100000:
            return "Raqam yozing, masalan: 1 yoki 2.5"
        if key in ("g3d_rub", "g3d_kzt") and number <= 0:
            return "Kurs noldan katta bo'lsin."
        value = str(number)
    await Database.set_bot_setting(key, value[:200])
    await g3d.load_settings()
    return None


def current(word: str) -> str:
    """Sozlamaning hozirgi (ishlayotgan) qiymati — admin ko'rishi uchun."""
    import services.global3d as g3d

    if word in ("visa", "humo"):
        kind = "visa" if word == "visa" else "humo"
        found = [c["number"] for c in g3d.cards() if (c["kind"] == "visa") == (kind == "visa")]
        return ", ".join(found) or "yo'q"
    if word == "ega":
        return g3d.owner() or "yo'q"
    if word == "narx":
        return f"${g3d.money(g3d.price_usd())}"
    if word == "yangi":
        return f"${g3d.money(g3d.new_price_usd())}"
    if word == "min":
        return f"${g3d.money(g3d.min_topup_usd())}"
    if word == "kurs":
        return f"{g3d.usd_rate():,} so'm".replace(",", " ")
    rates = g3d.local_rates()
    if word == "rubl":
        return f"{rates['rub']:g} ₽"
    if word == "tenge":
        return f"{rates['kzt']:g} ₸"
    return ""


def status_text() -> str:
    import services.global3d as g3d

    cards = g3d.cards()
    lines = [f"{'Visa' if c['kind'] == 'visa' else 'Humo/Uzcard'}: <code>{c['number']}</code>" for c in cards]
    rates = g3d.local_rates()
    return (
        "🌍 <b>3D Slides</b> — chet elliklar oynasi\n"
        f"Sayt: {html.escape(_site())}\n"
        f"Yangi domen ({html.escape(g3d.portal_domain() or '—')}): "
        f"{'✅ asosiy (edufayl.org/3d u yerga o‘tkaziladi)' if g3d.move_on() else '⏸ hali yoqilmagan'}\n\n"
        "<b>Kartalar</b>\n" + ("\n".join(lines) or "Karta yo'q") + f"\nEgasi: {html.escape(g3d.owner())}\n\n"
        "<b>Narxlar</b>\n"
        f"3D qo'shish: ${g3d.money(g3d.price_usd())} ({g3d.price_uzs():,} so'm)\n".replace(",", " ")
        + f"Yangi taqdimot: ${g3d.money(g3d.new_price_usd())} ({g3d.new_price_uzs():,} so'm)\n".replace(",", " ")
        + f"Eng kam to'lov: ${g3d.money(g3d.min_topup_usd())}\n"
        f"Birinchi taqdimot (3D qo'shish) tekin: {'✅ yoqilgan' if g3d.free_first() else '❌ o‘chirilgan'}\n"
        f"Tayyor taqdimotga 3D qo'shish saytda: {'✅ ko‘rinadi' if g3d.upgrade_on() else '🙈 yashirin'}\n\n"
        "<b>Kurslar</b>\n"
        + f"1$ = {g3d.usd_rate():,} so'm ≈ {rates['rub']:g} ₽ ≈ {rates['kzt']:g} ₸".replace(",", " ")
        + "\n\nO'zgartirish uchun pastdagi tugmani bosing.")


def _site() -> str:
    """Reklama va mijozlar uchun asosiy manzil: yangi domen yoqilgan bo'lsa — u, aks holda edufayl.org/3d."""
    import webapp
    import services.global3d as g3d
    return f"https://{g3d.portal_domain()}/" if g3d.move_on() else webapp.public_url("/3d")


def _links_text() -> str:
    base = _site()
    rows = [("Asosiy havola", base), ("Meta (Instagram/Facebook) reklamasi", f"{base}?src=meta"),
            ("TikTok reklamasi", f"{base}?src=tiktok"), ("Google reklamasi", f"{base}?src=google"),
            ("Telegram", f"{base}?src=telegram")]
    return ("🔗 <b>Sayt havolalari</b>\n"
            "Har reklama o'z havolasi bilan qo'yilsa, «📊 3D statistika»da mijoz qayerdan kelgani ko'rinadi.\n"
            "<code>src=</code> dan keyin istalgan so'z yozish mumkin.\n\n"
            + "\n\n".join(f"{name}:\n<code>{html.escape(url)}</code>" for name, url in rows))


async def _stats_text() -> str:
    import services.global3d as g3d
    from database import global3d as store

    now = time.time()
    local = time.localtime(now)
    midnight = time.mktime((local.tm_year, local.tm_mon, local.tm_mday, 0, 0, 0, 0, 0, -1))
    parts = []
    for title, since in (("Bugun", midnight), ("7 kun", now - 7 * 86400), ("Hammasi", 0)):
        s = await store.stats(since)
        usd = s["charged"] / max(1, g3d.usd_rate())
        sources = ", ".join(f"{html.escape(str(name))} {n}" for name, n in s["sources"]) or "—"
        parts.append(
            f"<b>{title}</b>\n"
            f"👤 Yangi mijozlar: {s['users']} (manba: {sources})\n"
            f"📤 Yuklangan taqdimotlar: {s['uploads']}\n"
            f"✨ 3D qo'shish: {s['upgrade']} (shundan tekin: {s['free']}) · 🆕 yangi taqdimot: {s['new']}\n"
            f"✅ Tayyor: {s['done']} · ⚠️ xato: {s['failed']}\n"
            f"🧾 Cheklar: {s['receipts']} (tekshiruv kutmoqda: {s['waiting']})\n"
            f"💰 Balansdan yechildi: {s['charged']:,} so'm ≈ ${usd:.2f}".replace(",", " "))
    return "📊 <b>3D Slides statistikasi</b>\n\n" + "\n\n".join(parts)


# ───────────────────────────────────────────── panel

async def show_panel(message: Message, state: FSMContext) -> None:
    import services.global3d as g3d

    await state.clear()
    await g3d.load_settings()
    await message.answer(status_text(), parse_mode="HTML", reply_markup=panel_keyboard(),
                         disable_web_page_preview=True)


@router.message(Command("admin2"))
async def admin2(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        await message.answer("❌ Sizda admin huquqi yo'q.")
        return
    await show_panel(message, state)


@router.message(F.text.in_({OPEN_BUTTON, B_STATUS}))
async def panel_status(message: Message, state: FSMContext):
    if _admin(message.from_user.id):
        await show_panel(message, state)


@router.message(F.text == B_BACK)
async def panel_back(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    from bot.keyboards import get_admin_keyboard

    await state.clear()
    await message.answer("👨‍💼 Admin panel", reply_markup=get_admin_keyboard())


@router.message(F.text == B_STATS)
async def panel_stats(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(await _stats_text(), parse_mode="HTML", reply_markup=panel_keyboard())


@router.message(F.text == B_LINKS)
async def panel_links(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(_links_text(), parse_mode="HTML", reply_markup=panel_keyboard(),
                         disable_web_page_preview=True)


def _free_markup(on: bool) -> InlineKeyboardMarkup:
    button = (InlineKeyboardButton(text="❌ O'chirish", callback_data="g3dfree:off") if on
              else InlineKeyboardButton(text="✅ Yoqish", callback_data="g3dfree:on"))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def _free_text(on: bool) -> str:
    return ("🎁 <b>Birinchi taqdimot tekin</b>\n"
            "Har bir yangi akkaunt birinchi marta o'z taqdimotiga 3D qo'shishni tekin qiladi "
            "(yangi taqdimot yaratish tekin emas).\n\n"
            f"Hozir: {'✅ yoqilgan' if on else '❌ o‘chirilgan'}")


@router.message(F.text == B_FREE)
async def panel_free(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    import services.global3d as g3d

    await state.clear()
    await g3d.load_settings()
    on = g3d.free_first()
    await message.answer(_free_text(on), parse_mode="HTML", reply_markup=_free_markup(on))


@router.callback_query(F.data.startswith("g3dfree:"))
async def panel_free_toggle(callback: CallbackQuery):
    if not _admin(callback.from_user.id):
        await callback.answer()
        return
    import services.global3d as g3d

    await apply("tekin", callback.data.split(":", 1)[1])
    on = g3d.free_first()
    await callback.answer("Yoqildi" if on else "O'chirildi")
    try:
        await callback.message.edit_text(_free_text(on), parse_mode="HTML", reply_markup=_free_markup(on))
    except Exception:                                   # noqa: BLE001 — xabar o'zgarmagan bo'lsa
        pass


def _up_markup(on: bool) -> InlineKeyboardMarkup:
    button = (InlineKeyboardButton(text="🙈 Yashirish", callback_data="g3dup:off") if on
              else InlineKeyboardButton(text="👁 Saytda ko'rsatish", callback_data="g3dup:on"))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def _up_text(on: bool) -> str:
    return ("⬆️ <b>Tayyor taqdimotga 3D qo'shish</b>\n"
            "Mijoz o'z taqdimotini yuklaydi, biz unga 3D modellar qo'shamiz. Yashirin bo'lsa saytda faqat «yangi 3D "
            "taqdimot yaratish» qoladi (kod va eski buyurtmalar ishlayveradi).\n\n"
            f"Hozir: {'👁 saytda ko‘rinadi' if on else '🙈 yashirin'}")


@router.message(F.text == B_UP)
async def panel_upgrade(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    import services.global3d as g3d

    await state.clear()
    await g3d.load_settings()
    on = g3d.upgrade_on()
    await message.answer(_up_text(on), parse_mode="HTML", reply_markup=_up_markup(on))


@router.callback_query(F.data.startswith("g3dup:"))
async def panel_upgrade_toggle(callback: CallbackQuery):
    if not _admin(callback.from_user.id):
        await callback.answer()
        return
    import services.global3d as g3d

    await apply("tayyor", callback.data.split(":", 1)[1])
    on = g3d.upgrade_on()
    await callback.answer("Saytda ko'rinadi" if on else "Yashirildi")
    try:
        await callback.message.edit_text(_up_text(on), parse_mode="HTML", reply_markup=_up_markup(on))
    except Exception:                                   # noqa: BLE001 — xabar o'zgarmagan bo'lsa
        pass


def _move_markup(on: bool) -> InlineKeyboardMarkup:
    button = (InlineKeyboardButton(text="⏸ O'chirish (edufayl.org/3d qoladi)", callback_data="g3dmove:off") if on
              else InlineKeyboardButton(text="🌐 Yoqish", callback_data="g3dmove:on"))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


def _move_text(on: bool) -> str:
    import services.global3d as g3d

    domain = g3d.portal_domain() or "—"
    return ("🌐 <b>Yangi domen</b>\n"
            f"Portal <b>{html.escape(domain)}</b> manzilida har doim ochiladi (DNS va SSL sozlangan bo'lsa).\n"
            "Yoqilsa: edufayl.org/3d va eski reklama havolalari shu domenga o'tkaziladi, /admin2 havolalari ham "
            "yangi domenni beradi. Avval domen brauzerda ochilishini tekshirib, keyin yoqing.\n\n"
            f"Hozir: {'✅ yoqilgan' if on else '⏸ o‘chiq'}")


@router.message(F.text == B_MOVE)
async def panel_move(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    import services.global3d as g3d

    await state.clear()
    await g3d.load_settings()
    on = g3d.move_on()
    await message.answer(_move_text(on), parse_mode="HTML", reply_markup=_move_markup(on))


@router.callback_query(F.data.startswith("g3dmove:"))
async def panel_move_toggle(callback: CallbackQuery):
    if not _admin(callback.from_user.id):
        await callback.answer()
        return
    import services.global3d as g3d

    await apply("domen", callback.data.split(":", 1)[1])
    on = g3d.move_on()
    await callback.answer("Yoqildi" if on else "O'chirildi")
    try:
        await callback.message.edit_text(_move_text(on), parse_mode="HTML", reply_markup=_move_markup(on))
    except Exception:                                   # noqa: BLE001 — xabar o'zgarmagan bo'lsa
        pass


@router.message(F.text.in_(set(FIELDS)))
async def panel_field(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        return
    import services.global3d as g3d

    word, about, example = FIELDS[message.text]
    await g3d.load_settings()
    await state.set_state(G3dAdmin.value)
    await state.update_data(g3d_word=word)
    await message.answer(
        f"{message.text}\n\n{about}\n\nHozir: <b>{html.escape(current(word))}</b>\n\n"
        f"Yangi qiymatni yozing. Masalan: <code>{html.escape(example)}</code>\n"
        "Standart qiymatga qaytarish uchun: <code>-</code>",
        parse_mode="HTML", reply_markup=_cancel_keyboard())


@router.message(G3dAdmin.value, F.text == B_CANCEL)
async def panel_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=panel_keyboard())


@router.message(G3dAdmin.value)
async def panel_value(message: Message, state: FSMContext):
    if not _admin(message.from_user.id):
        await state.clear()
        return
    word = (await state.get_data()).get("g3d_word", "")
    error = await apply(word, message.text or "")
    if error:
        await message.answer(f"❌ {error}\nQaytadan yozing yoki «{B_CANCEL}» ni bosing.",
                             reply_markup=_cancel_keyboard())
        return
    await state.clear()
    await message.answer(f"✅ Saqlandi: <b>{html.escape(current(word))}</b>", parse_mode="HTML")
    await message.answer(status_text(), parse_mode="HTML", reply_markup=panel_keyboard(),
                         disable_web_page_preview=True)
