"""Admin panel «🤖 Botlar»: markaziy botga ulangan botlar liniyasini boshqarish (faqat markaziy botda).

Oqim bitta xabarda (har qadamda shu xabar tahrirlanadi, oldingi qadam tugmalari ekrandan ketadi):
  ro'yxat → ➕ Yaratish: bot kaliti → imkoniyatlar (hammasi / cheklangan: tanlab, tasdiqlab) →
  admin (asosiy / yangi / asosiy + yangi) → to'lov kartasi (asosiy / yangi: raqam va egasi) → API (asosiy / yangi: OpenRouter, Together, Brave — har biri
  sinab ko'riladi) → tasdiqlash va ishga tushirish. Har qadamda «🔙 Orqaga».
Mijoz yuborgan kalit va ID xabarlari chatdan o'chiriladi (kalitlar ekranda qolmasin).

`SubBotGate` — qo'shimcha botdagi cheklovlar: tanlanmagan imkoniyat ishlamaydi, markaziy admin bo'limlari
(botlar, AI modeli, kalitlar, funksiyalar ...) yopiq.
"""
import html
import logging
import re
import time
from typing import Any, Awaitable, Callable, Dict, List, Optional

from aiogram import BaseMiddleware, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import ADMIN_IDS
from services import sub_bots

log = logging.getLogger(__name__)
router = Router()

BUTTON = "🤖 Botlar"
TOKEN_RE = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,}$")
KEY_TITLES = {"openrouter": "OpenRouter", "together": "Together AI", "brave": "Brave Search"}
KEY_HINTS = {
    "openrouter": "openrouter.ai → Keys (kalit <code>sk-or-</code> bilan boshlanadi)",
    "together": "api.together.ai → Settings → API Keys",
    "brave": "api-dashboard.search.brave.com → API Keys",
}
MODE_TEXT = {sub_bots.FULL: "hamma imkoniyat", sub_bots.LIMITED: "cheklangan"}
ADMIN_TEXT = {sub_bots.ADMIN_MAIN: "asosiy admin", sub_bots.ADMIN_NEW: "yangi admin",
              sub_bots.ADMIN_BOTH: "asosiy + yangi admin"}
API_TEXT = {sub_bots.API_MAIN: "asosiy API", sub_bots.API_NEW: "yangi API"}
CARD_TEXT = {"main": "asosiy karta", "new": "yangi karta", "mix": "asosiy + yangi karta"}


class SubBotWizard(StatesGroup):
    step = State()          # tugma bilan tanlanadigan qadamlar
    token = State()         # bot kaliti kutilmoqda
    admin_ids = State()     # yangi admin ID si kutilmoqda
    key = State()           # API kaliti kutilmoqda
    card_number = State()   # karta raqami kutilmoqda
    card_owner = State()    # karta egasining ismi kutilmoqda


def _is_central_admin(user_id: int) -> bool:
    return sub_bots.current() is None and user_id in ADMIN_IDS


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _kb(*rows: List[InlineKeyboardButton]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[list(r) for r in rows if r])


def _back(step: str) -> List[InlineKeyboardButton]:
    return [_btn("🔙 Orqaga", f"sb:go:{step}")]


# ─────────────────────────────────────────────────────────────── ro'yxat

async def _panel() -> tuple:
    records = await sub_bots.list_all()
    lines = [f"🤖 <b>Botlar</b> — jami {len(records)} ta\n"]
    if not records:
        lines.append("Hozircha markaziy botga ulangan bot yo'q. «➕ Yaratish» bilan qo'shing.")
    for n, r in enumerate(records, 1):
        state = "🟢 ishlayapti" if sub_bots.running(r.bot_id) else "🔴 to'xtagan"
        mode = MODE_TEXT.get(r.mode, r.mode) + (f" ({len(r.features)} ta)" if r.mode == sub_bots.LIMITED else "")
        users = await sub_bots.count_users(r)
        lines.append(f"{n}. @{html.escape(r.username)} — {state}\n"
                     f"    {mode} · {ADMIN_TEXT.get(r.admin_mode, r.admin_mode)} · "
                     f"{CARD_TEXT.get(r.card_mode, r.card_mode)} · {API_TEXT.get(r.api_mode, r.api_mode)} · "
                     f"👥 {users} mijoz")
    lines.append("\n<i>Har bir botning mijozlari, to'lovlari va statistikasi alohida yuritiladi; "
                 "xizmatlar bitta tizimda yaratiladi.</i>")
    markup = _kb([_btn("➕ Yaratish", "sb:new"), _btn("🗑 O'chirish", "sb:del")],
                 [_btn("🔙 Orqaga", "sb:close")])
    return "\n".join(lines), markup


@router.message(F.text == BUTTON)
async def open_panel(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await state.clear()
    text, markup = await _panel()
    await message.answer(text, reply_markup=markup, parse_mode="HTML")


@router.callback_query(F.data == "sb:noop")
async def noop(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data == "sb:close")
async def close_panel(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await state.clear()
    await callback.answer()
    try:
        await callback.message.delete()
    except Exception:
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == "sb:panel")
async def back_to_panel(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await state.clear()
    await callback.answer()
    text, markup = await _panel()
    await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")


# ─────────────────────────────────────────────────────────────── o'chirish

@router.callback_query(F.data == "sb:del")
async def delete_list(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await state.clear()
    await callback.answer()
    records = await sub_bots.list_all()
    if not records:
        await callback.message.edit_text("🗑 O'chiradigan bot yo'q.", reply_markup=_kb([_btn("🔙 Orqaga", "sb:panel")]))
        return
    rows = [[_btn(f"🗑 @{r.username}", f"sb:del:{r.bot_id}")] for r in records]
    rows.append([_btn("🔙 Orqaga", "sb:panel")])
    await callback.message.edit_text("🗑 Qaysi botni o'chiramiz?", reply_markup=_kb(*rows))


@router.callback_query(F.data.regexp(r"^sb:del:\d+$"))
async def delete_confirm(callback: CallbackQuery):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    record = await sub_bots.get(int(callback.data.rsplit(":", 1)[1]))
    if record is None:
        text, markup = await _panel()
        await callback.message.edit_text("❌ Bot topilmadi.\n\n" + text, reply_markup=markup, parse_mode="HTML")
        return
    users = await sub_bots.count_users(record)
    await callback.message.edit_text(
        f"⚠️ <b>@{html.escape(record.username)}</b> o'chirilsinmi?\n\n"
        f"Bot darhol to'xtaydi. Uning {users} ta mijozi, to'lovlari va statistikasi o'chirilmaydi — "
        "arxiv fayli sifatida serverda qoladi.",
        reply_markup=_kb([_btn("✅ Ha, o'chirish", f"sb:delok:{record.bot_id}")], [_btn("🔙 Orqaga", "sb:del")]),
        parse_mode="HTML")


@router.callback_query(F.data.regexp(r"^sb:delok:\d+$"))
async def delete_do(callback: CallbackQuery):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    bot_id = int(callback.data.rsplit(":", 1)[1])
    record = await sub_bots.get(bot_id)
    await sub_bots.delete(bot_id)
    await callback.answer("🗑 O'chirildi")
    text, markup = await _panel()
    done = f"✅ @{html.escape(record.username)} o'chirildi.\n\n" if record else ""
    await callback.message.edit_text(done + text, reply_markup=markup, parse_mode="HTML")


# ─────────────────────────────────────────────────────────────── yaratish: ko'rinish

def _summary(data: dict) -> str:
    lines = ["🤖 <b>Yangi bot</b>"]
    if data.get("username"):
        lines.append(f"✅ Bot: @{html.escape(data['username'])}")
    if data.get("mode"):
        mode = MODE_TEXT[data["mode"]]
        if data["mode"] == sub_bots.LIMITED and data.get("features_done"):
            mode += f" ({len(data.get('features') or [])} ta)"
        lines.append(f"✅ Imkoniyatlar: {mode}")
    if data.get("admin_mode") and data.get("admin_done"):
        admin = ADMIN_TEXT[data["admin_mode"]]
        if data.get("admins"):
            admin += " — " + ", ".join(f"<code>{a}</code>" for a in data["admins"])
        lines.append(f"✅ Admin: {admin}")
    if data.get("card_mode") and data.get("card_done"):
        card = CARD_TEXT[data["card_mode"]]
        if data.get("cards"):
            card += " — " + ", ".join(f"<code>{sub_bots.card_view(c)}</code>" for c in data["cards"])
            card += f" ({html.escape(data.get('card_owner') or '')})"
        lines.append(f"✅ Karta: {card}")
    if data.get("api_mode") and data.get("api_done"):
        lines.append(f"✅ API: {API_TEXT[data['api_mode']]}")
    for name in sub_bots.KEY_NAMES:
        if (data.get("keys") or {}).get(name):
            lines.append(f"    🔑 {KEY_TITLES[name]}: <code>{html.escape(sub_bots.mask(data['keys'][name]))}</code> ✓")
    return "\n".join(lines)


def _features_markup(selected: List[str]) -> InlineKeyboardMarkup:
    rows: List[List[InlineKeyboardButton]] = []
    for group, title in sub_bots.GROUPS:
        rows.append([_btn(f"— {title} —", "sb:noop")])
        row: List[InlineKeyboardButton] = []
        for feature in sub_bots.FEATURES:
            if feature["group"] != group:
                continue
            mark = "✅" if feature["key"] in selected else "▫️"
            row.append(_btn(f"{mark} {feature['label']}", f"sb:f:{feature['key']}"))
            if len(row) == 2:
                rows.append(row)
                row = []
        if row:
            rows.append(row)
    every = len(selected) == len(sub_bots.FEATURE_KEYS)
    rows.append([_btn("☑️ Hammasini olib tashlash" if every else "☑️ Hammasini belgilash", "sb:fall")])
    rows.append([_btn(f"✅ Tasdiqlash ({len(selected)} ta)", "sb:fok")])
    rows.append(_back("mode"))
    return _kb(*rows)


def _view(step: str, data: dict, note: str = "") -> tuple:
    """Qadam matni va tugmalari."""
    head = _summary(data) + "\n\n"
    note = f"{note}\n\n" if note else ""
    if step == "token":
        text = (head + note + "<b>1/5. Bot kaliti</b>\n"
                "@BotFather → /newbot orqali yangi bot oching va uning kalitini (token) shu yerga yuboring.\n"
                "Masalan: <code>123456789:AAH…</code>\n\n<i>Kalit yozilgan xabar chatdan o'chiriladi.</i>")
        return text, _kb([_btn("🔙 Orqaga", "sb:panel")])
    if step == "mode":
        text = head + note + "<b>2/5. Imkoniyatlar</b>\nYangi botga qaysi imkoniyatlar beriladi?"
        return text, _kb([_btn("1️⃣ Hamma imkoniyatni berish", "sb:mode:full")],
                         [_btn("2️⃣ Cheklangan imkoniyat berish", "sb:mode:limited")], _back("token"))
    if step == "features":
        text = (head + note + "<b>2/5. Cheklangan imkoniyatlar</b>\n"
                "Botdagi barcha ko'rinadigan va yashirin imkoniyatlar. Keraklilarini bosib belgilang, "
                "so'ng «✅ Tasdiqlash».")
        return text, _features_markup(data.get("features") or [])
    if step == "admin":
        text = (head + note + "<b>3/5. Admin</b>\nYangi bot admini kim bo'ladi?\n\n"
                "• <b>Asosiy admin</b> — to'lov cheklari sizga keladi.\n"
                "• <b>Yangi admin</b> — cheklar faqat yangi adminga keladi, sizga kelmaydi.\n"
                "• <b>Asosiy + yangi</b> — cheklar ikkalangizga ham keladi.")
        back = "features" if data.get("mode") == sub_bots.LIMITED else "mode"
        return text, _kb([_btn("1️⃣ Asosiy admin", "sb:adm:main")], [_btn("2️⃣ Yangi admin", "sb:adm:new")],
                         [_btn("3️⃣ Asosiy + yangi", "sb:adm:both")], _back(back))
    if step == "admin_ids":
        text = (head + note + "<b>3/5. Yangi admin</b>\n"
                "Yangi adminning Telegram ID raqamini yuboring (bir nechta bo'lsa — vergul bilan) "
                "yoki uning istalgan xabarini shu yerga forward qiling.\n"
                "<i>ID ni @userinfobot orqali bilish mumkin.</i>")
        return text, _kb(_back("admin"))
    if step == "card":
        text = (head + note + "<b>4/5. To'lov kartasi</b>\nMijozlar pulni qaysi kartaga o'tkazadi?\n\n"
                "• <b>Asosiy karta</b> — hozirgi (markaziy botning) kartalari qoladi.\n"
                "• <b>Yangi karta</b> — faqat shu bot uchun alohida karta; cheklar shu karta bo'yicha tekshiriladi.\n"
                "• <b>Asosiy + yangi</b> — hozirgi kartalar ham qoladi, yoniga yangi adminning kartasi qo'shiladi.")
        back = "admin_ids" if data.get("admin_mode") in (sub_bots.ADMIN_NEW, sub_bots.ADMIN_BOTH) else "admin"
        return text, _kb([_btn("1️⃣ Asosiy karta", "sb:card:main")], [_btn("2️⃣ Yangi karta", "sb:card:new")],
                         [_btn("3️⃣ Asosiy + yangi karta", "sb:card:mix")], _back(back))
    if step == "card_number":
        text = (head + note + "<b>4/5. Karta raqami</b>\n16 xonali karta raqamini yuboring "
                "(ikkita bo'lsa — vergul bilan).\nMasalan: <code>8600 1234 5678 9012</code>")
        return text, _kb(_back("card"))
    if step == "card_owner":
        text = (head + note + "<b>4/5. Karta egasi</b>\nKarta egasining ism-familiyasini yuboring "
                "(mijozga ko'rsatiladi va chekdagi qabul qiluvchi shu ism bilan solishtiriladi).")
        return text, _kb(_back("card_number"))
    if step == "api":
        text = (head + note + "<b>5/5. API kalitlar</b>\nYangi bot qaysi kalitlar bilan ishlaydi?\n\n"
                "• <b>Asosiy</b> — markaziy botning kalitlari (xarajat umumiy hisobdan).\n"
                "• <b>Yangi</b> — OpenRouter, Together va Brave kalitlarini berasiz; har biri sinab ko'riladi.")
        back = "card_owner" if data.get("card_mode") in ("new", "mix") else "card"
        return text, _kb([_btn("1️⃣ Asosiy API", "sb:api:main")], [_btn("2️⃣ Yangi API", "sb:api:new")], _back(back))
    if step.startswith("key:"):
        name = step[4:]
        index = sub_bots.KEY_NAMES.index(name)
        back = "api" if index == 0 else f"key:{sub_bots.KEY_NAMES[index - 1]}"
        text = (head + note + f"<b>5/5. 🔑 {KEY_TITLES[name]} kaliti ({index + 1}/3)</b>\n"
                f"Kalitni yuboring — {KEY_HINTS[name]}.\nKalit kichik so'rov bilan sinab ko'riladi; "
                "ishlasa keyingisi so'raladi.\n\n<i>Kalit yozilgan xabar chatdan o'chiriladi.</i>")
        return text, _kb(_back(back))
    if step == "confirm":
        back = f"key:{sub_bots.KEY_NAMES[-1]}" if data.get("api_mode") == sub_bots.API_NEW else "api"
        extra = ""
        admins = data.get("admins") or []
        if admins:
            extra = ("\n\n⚠️ Yangi admin(lar) yangi botga /start bosishi kerak — aks holda bot ularga to'lov "
                     "cheklarini yubora olmaydi.")
        if data.get("admin_mode") in (sub_bots.ADMIN_MAIN, sub_bots.ADMIN_BOTH):
            extra += "\n⚠️ Siz ham yangi botga /start bosing — cheklar sizga shu bot orqali keladi."
        text = (head + note + "<b>Hammasi tayyor.</b> Tasdiqlasangiz bot ishga tushadi."
                "\nMijozlar, to'lovlar va statistika bu botda alohida yuritiladi." + extra)
        return text, _kb([_btn("✅ Tasdiqlash va ishga tushirish", "sb:launch")], _back(back))
    return head + note, _kb([_btn("🔙 Orqaga", "sb:panel")])


async def _show(bot, state: FSMContext, step: str, note: str = "", message: Optional[Message] = None) -> None:
    """Qadamni ko'rsatish: o'sha bitta xabar tahrirlanadi."""
    data = await state.get_data()
    wizard = dict(data.get("sbw") or {})
    wizard["step"] = step
    await state.update_data(sbw=wizard)
    target = {"token": SubBotWizard.token, "admin_ids": SubBotWizard.admin_ids,
              "card_number": SubBotWizard.card_number, "card_owner": SubBotWizard.card_owner}.get(step)
    await state.set_state(target or (SubBotWizard.key if step.startswith("key:") else SubBotWizard.step))
    text, markup = _view(step, wizard, note)
    if message is not None:
        try:
            await message.edit_text(text, reply_markup=markup, parse_mode="HTML", disable_web_page_preview=True)
            await state.update_data(sbw_chat=message.chat.id, sbw_msg=message.message_id)
            return
        except Exception as exc:
            if "not modified" in str(exc):
                return
    chat_id, message_id = data.get("sbw_chat"), data.get("sbw_msg")
    if chat_id and message_id:
        try:
            await bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=markup,
                                        parse_mode="HTML", disable_web_page_preview=True)
            return
        except Exception as exc:
            if "not modified" in str(exc):
                return
    if chat_id:
        sent = await bot.send_message(chat_id, text, reply_markup=markup, parse_mode="HTML",
                                      disable_web_page_preview=True)
        await state.update_data(sbw_msg=sent.message_id)


async def _wizard(state: FSMContext) -> dict:
    return dict((await state.get_data()).get("sbw") or {})


async def _save_wizard(state: FSMContext, wizard: dict) -> None:
    await state.update_data(sbw=wizard)


def _admin_labels() -> set:
    from bot.keyboards import get_admin_keyboard
    return {b.text for row in get_admin_keyboard().keyboard for b in row}


async def _leave_if_menu(message: Message, state: FSMContext) -> None:
    """Kalit kutilayotganda admin menyu tugmasini yoki buyruqni bossa — oqim yopiladi, tugma o'z ishini qiladi."""
    from aiogram.dispatcher.event.bases import SkipHandler
    text = (message.text or "").strip()
    if text.startswith("/") or text in _admin_labels():
        await state.clear()
        raise SkipHandler()


async def _forget(message: Message) -> None:
    """Admin yuborgan kalit / ID xabarini o'chirish (kalit chatda ochiq qolmasin)."""
    try:
        await message.delete()
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────── yaratish: qadamlar

@router.callback_query(F.data == "sb:new")
async def start_wizard(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    await state.clear()
    await state.update_data(sbw={}, sbw_chat=callback.message.chat.id, sbw_msg=callback.message.message_id)
    await _show(callback.bot, state, "token", message=callback.message)


@router.callback_query(F.data.startswith("sb:go:"))
async def go_step(callback: CallbackQuery, state: FSMContext):
    """«🔙 Orqaga»: avvalgi qadamga qaytish (tanlovlar saqlanib qoladi)."""
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    step = callback.data[len("sb:go:"):]
    wizard = await _wizard(state)
    if not wizard.get("token") and step != "token":
        await state.clear()                       # bot qayta ishga tushgan — boshidan
        text, markup = await _panel()
        return await callback.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
    # Qaytilgan qadamdan keyingi tanlovlar «hali tanlanmagan» bo'lib ko'rinadi.
    if step in ("token", "mode", "features"):
        wizard.pop("features_done", None)
    if step in ("token", "mode", "features", "admin", "admin_ids"):
        wizard.pop("admin_done", None)
    if step in ("token", "mode", "features", "admin", "admin_ids", "card", "card_number", "card_owner"):
        wizard.pop("card_done", None)
    if step in ("card", "card_number"):
        wizard.pop("cards", None)
        wizard.pop("card_owner", None)
    if step in ("token", "mode", "features", "admin", "admin_ids", "card", "card_number", "card_owner", "api") \
            or step.startswith("key:"):
        wizard.pop("api_done", None)
    if step.startswith("key:"):
        index = sub_bots.KEY_NAMES.index(step[4:])
        keys = dict(wizard.get("keys") or {})
        for name in sub_bots.KEY_NAMES[index:]:
            keys.pop(name, None)
        wizard["keys"] = keys
    if step == "api":
        wizard["keys"] = {}
    if step == "token":
        for name in ("token", "bot_id", "username", "title"):
            wizard.pop(name, None)
    await _save_wizard(state, wizard)
    await _show(callback.bot, state, step, message=callback.message)


@router.message(SubBotWizard.token)
async def got_token(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await _leave_if_menu(message, state)
    token = (message.text or "").strip()
    await _forget(message)
    if not TOKEN_RE.match(token):
        return await _show(message.bot, state, "token", note="❌ Bu bot kalitiga o'xshamaydi. Qaytadan yuboring.")
    from aiogram import Bot
    probe = Bot(token=token)
    try:
        me = await probe.get_me()
    except Exception as exc:
        log.info("Bot kaliti ishlamadi: %s", exc)
        return await _show(message.bot, state, "token",
                           note="❌ Telegram bu kalitni qabul qilmadi (noto'g'ri yoki bekor qilingan). Qaytadan yuboring.")
    finally:
        await probe.session.close()
    from services import admin_bot
    if me.id == message.bot.id or (admin_bot.BOT is not None and me.id == admin_bot.BOT.id):
        return await _show(message.bot, state, "token", note="❌ Bu markaziy botning o'zi. Boshqa bot kalitini yuboring.")
    if await sub_bots.get(me.id) is not None:
        return await _show(message.bot, state, "token", note=f"❌ @{me.username} allaqachon ro'yxatda.")
    wizard = await _wizard(state)
    wizard.update(token=token, bot_id=me.id, username=me.username or "", title=me.full_name or "")
    await _save_wizard(state, wizard)
    await _show(message.bot, state, "mode")


@router.callback_query(SubBotWizard.step, F.data.in_({"sb:mode:full", "sb:mode:limited"}))
async def choose_mode(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    wizard = await _wizard(state)
    wizard["mode"] = callback.data.rsplit(":", 1)[1]
    if wizard["mode"] == sub_bots.FULL:
        wizard["features"], wizard["features_done"] = [], True
        await _save_wizard(state, wizard)
        return await _show(callback.bot, state, "admin", message=callback.message)
    wizard.setdefault("features", [])
    wizard.pop("features_done", None)
    await _save_wizard(state, wizard)
    await _show(callback.bot, state, "features", message=callback.message)


@router.callback_query(SubBotWizard.step, F.data.startswith("sb:f:"))
async def toggle_feature(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    key = callback.data[len("sb:f:"):]
    wizard = await _wizard(state)
    selected = list(wizard.get("features") or [])
    if key in sub_bots.FEATURE_KEYS:
        if key in selected:
            selected.remove(key)
        else:
            selected.append(key)
    wizard["features"] = [k for k in sub_bots.FEATURE_KEYS if k in selected]
    await _save_wizard(state, wizard)
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=_features_markup(wizard["features"]))


@router.callback_query(SubBotWizard.step, F.data == "sb:fall")
async def toggle_all(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    wizard = await _wizard(state)
    every = len(wizard.get("features") or []) == len(sub_bots.FEATURE_KEYS)
    wizard["features"] = [] if every else list(sub_bots.FEATURE_KEYS)
    await _save_wizard(state, wizard)
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=_features_markup(wizard["features"]))


@router.callback_query(SubBotWizard.step, F.data == "sb:fok")
async def confirm_features(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    wizard = await _wizard(state)
    if not wizard.get("features"):
        return await callback.answer("Kamida bitta imkoniyatni belgilang.", show_alert=True)
    await callback.answer("✅ Tasdiqlandi")
    wizard["features_done"] = True
    await _save_wizard(state, wizard)
    # Tanlov tugmalari ekrandan ketadi: xabar keyingi savolga aylanadi.
    await _show(callback.bot, state, "admin", message=callback.message)


@router.callback_query(SubBotWizard.step, F.data.in_({"sb:adm:main", "sb:adm:new", "sb:adm:both"}))
async def choose_admin(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    wizard = await _wizard(state)
    wizard["admin_mode"] = callback.data.rsplit(":", 1)[1]
    if wizard["admin_mode"] == sub_bots.ADMIN_MAIN:
        wizard["admins"], wizard["admin_done"] = [], True
        await _save_wizard(state, wizard)
        return await _show(callback.bot, state, "card", message=callback.message)
    wizard.pop("admin_done", None)
    await _save_wizard(state, wizard)
    await _show(callback.bot, state, "admin_ids", message=callback.message)


def _parse_admin_ids(message: Message) -> List[int]:
    origin = getattr(message, "forward_origin", None)
    sender = getattr(origin, "sender_user", None)
    if sender is not None and not sender.is_bot:
        return [int(sender.id)]
    found = []
    for part in re.split(r"[\s,;]+", message.text or ""):
        if part.isdigit() and 0 < int(part) < 10 ** 13 and int(part) not in found:
            found.append(int(part))
    return found


@router.message(SubBotWizard.admin_ids)
async def got_admin_ids(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await _leave_if_menu(message, state)
    ids = _parse_admin_ids(message)
    await _forget(message)
    if getattr(message, "forward_origin", None) is not None and not ids:
        return await _show(message.bot, state, "admin_ids",
                           note="❌ Bu odam ID sini yashirgan. ID raqamini o'zi yuborsin (@userinfobot).")
    if not ids:
        return await _show(message.bot, state, "admin_ids", note="❌ ID raqam topilmadi. Masalan: <code>123456789</code>")
    wizard = await _wizard(state)
    wizard["admins"], wizard["admin_done"] = ids, True
    await _save_wizard(state, wizard)
    await _show(message.bot, state, "card")


@router.callback_query(SubBotWizard.step, F.data.in_({"sb:card:main", "sb:card:new", "sb:card:mix"}))
async def choose_card(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    wizard = await _wizard(state)
    wizard["card_mode"] = callback.data.rsplit(":", 1)[1]
    wizard.pop("cards", None)
    wizard.pop("card_owner", None)
    if wizard["card_mode"] == "main":
        wizard["card_done"] = True
        await _save_wizard(state, wizard)
        return await _show(callback.bot, state, "api", message=callback.message)
    wizard.pop("card_done", None)
    await _save_wizard(state, wizard)
    await _show(callback.bot, state, "card_number", message=callback.message)


@router.message(SubBotWizard.card_number)
async def got_card_number(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await _leave_if_menu(message, state)
    raw = message.text or ""
    await _forget(message)
    cards = []
    for part in re.split(r"[,;\n]+", raw):
        digits = re.sub(r"[\s-]", "", part)
        if digits:
            cards.append(digits)
    bad = [c for c in cards if not sub_bots.card_ok(c)]
    if not cards or len(cards) > 2 or bad:
        why = ("❌ Ko'pi bilan 2 ta karta." if len(cards) > 2 else
               "❌ Karta raqami noto'g'ri (16 raqam bo'lishi va nazorat soni to'g'ri kelishi kerak).")
        return await _show(message.bot, state, "card_number", note=why)
    wizard = await _wizard(state)
    wizard["cards"] = list(dict.fromkeys(cards))
    await _save_wizard(state, wizard)
    await _show(message.bot, state, "card_owner")


@router.message(SubBotWizard.card_owner)
async def got_card_owner(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await _leave_if_menu(message, state)
    owner = " ".join((message.text or "").split())
    await _forget(message)
    if not (3 <= len(owner) <= 60) or not any(ch.isalpha() for ch in owner):
        return await _show(message.bot, state, "card_owner", note="❌ Ism-familiyani to'g'ri yuboring.")
    wizard = await _wizard(state)
    wizard["card_owner"], wizard["card_done"] = owner, True
    await _save_wizard(state, wizard)
    await _show(message.bot, state, "api")


@router.callback_query(SubBotWizard.step, F.data.in_({"sb:api:main", "sb:api:new"}))
async def choose_api(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    await callback.answer()
    wizard = await _wizard(state)
    wizard["api_mode"] = callback.data.rsplit(":", 1)[1]
    wizard["keys"] = {}
    if wizard["api_mode"] == sub_bots.API_MAIN:
        wizard["api_done"] = True
        await _save_wizard(state, wizard)
        return await _show(callback.bot, state, "confirm", message=callback.message)
    wizard.pop("api_done", None)
    await _save_wizard(state, wizard)
    await _show(callback.bot, state, f"key:{sub_bots.KEY_NAMES[0]}", message=callback.message)


@router.message(SubBotWizard.key)
async def got_key(message: Message, state: FSMContext):
    if not _is_central_admin(message.from_user.id):
        return
    await _leave_if_menu(message, state)
    secret = (message.text or "").strip()
    await _forget(message)
    wizard = await _wizard(state)
    step = wizard.get("step") or ""
    if not step.startswith("key:"):
        return
    name = step[4:]
    await _show(message.bot, state, step, note=f"⏳ {KEY_TITLES[name]} kaliti sinab ko'rilmoqda…")
    ok, why = await sub_bots.test_key(name, secret)
    if not ok:
        return await _show(message.bot, state, step,
                           note=f"❌ {KEY_TITLES[name]} kaliti ishlamadi: {html.escape(why)}. Boshqa kalit yuboring.")
    wizard = await _wizard(state)
    keys = dict(wizard.get("keys") or {})
    keys[name] = secret
    wizard["keys"] = keys
    index = sub_bots.KEY_NAMES.index(name)
    done = f"✅ {KEY_TITLES[name]}: {html.escape(why)}"
    if index + 1 < len(sub_bots.KEY_NAMES):
        await _save_wizard(state, wizard)
        return await _show(message.bot, state, f"key:{sub_bots.KEY_NAMES[index + 1]}", note=done)
    wizard["api_done"] = True
    await _save_wizard(state, wizard)
    await _show(message.bot, state, "confirm", note=done)


@router.callback_query(SubBotWizard.step, F.data == "sb:launch")
async def launch(callback: CallbackQuery, state: FSMContext):
    if not _is_central_admin(callback.from_user.id):
        return await callback.answer()
    wizard = await _wizard(state)
    needed = ("token", "bot_id", "mode", "admin_done", "card_done", "api_done")
    if not all(wizard.get(k) for k in needed):
        await callback.answer("Ba'zi qadamlar to'ldirilmagan.", show_alert=True)
        return
    await callback.answer("⏳ Ishga tushirilmoqda…")
    record = sub_bots.SubBot(
        bot_id=int(wizard["bot_id"]), token=wizard["token"], username=wizard.get("username", ""),
        title=wizard.get("title", ""), mode=wizard["mode"], features=list(wizard.get("features") or []),
        admin_mode=wizard.get("admin_mode", sub_bots.ADMIN_MAIN), admins=list(wizard.get("admins") or []),
        api_mode=wizard.get("api_mode", sub_bots.API_MAIN), keys=dict(wizard.get("keys") or {}),
        card_mode=wizard.get("card_mode", "main"), cards=list(wizard.get("cards") or []),
        card_owner=wizard.get("card_owner", ""),
        created_by=callback.from_user.id, created_at=time.time())
    try:
        await sub_bots.save(record)
        await sub_bots.launch(record)
    except Exception as exc:
        log.exception("Yangi bot ishga tushmadi")
        await sub_bots.delete(record.bot_id)
        return await _show(callback.bot, state, "confirm", message=callback.message,
                           note=f"❌ Bot ishga tushmadi: {html.escape(str(exc))[:300]}")
    await state.clear()
    await callback.message.edit_text(
        _summary(wizard) + f"\n\n🚀 <b>@{html.escape(record.username)} ishga tushdi!</b>\n"
        f"Havola: https://t.me/{html.escape(record.username)}",
        reply_markup=_kb([_btn("🔙 Botlar ro'yxati", "sb:panel")]), parse_mode="HTML",
        disable_web_page_preview=True)


# ─────────────────────────────────────────────────────────────── qo'shimcha botdagi cheklovlar

REFUSE = {
    "uz": "⛔ Bu xizmat ushbu botda mavjud emas.",
    "ru": "⛔ Эта услуга недоступна в этом боте.",
    "en": "⛔ This service is not available in this bot.",
    "kk": "⛔ Бұл қызмет бұл ботта қолжетімсіз.",
}
CENTRAL_ONLY = "🔒 Bu bo'lim faqat markaziy botda ishlaydi."
CENTRAL_CALLBACKS = ("giftlinks", "adlinks", "mass_gift_start", "mass_take_back_start", "fix_negative_balances")


async def _lang(event) -> str:
    from database.database import Database
    user = await Database.get_user(event.from_user.id) if event.from_user else None
    lang = ((user.language if user else None) or "uz")[:2]
    return lang if lang in REFUSE else "uz"


class SubBotGate(BaseMiddleware):
    """Qo'shimcha botda: tanlanmagan imkoniyat va markaziy admin bo'limlari ishlamaydi.

    Tashqi (outer) middleware sifatida ulanadi: filtrlardan oldin, holatdan (FSM) qat'i nazar ishlaydi."""

    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]], event: Any,
                       data: Dict[str, Any]) -> Any:
        record = sub_bots.current()
        if record is None:
            return await handler(event, data)
        if isinstance(event, Message):
            text = (event.text or "").strip()
            command = text[1:].split(" ", 1)[0].split("@", 1)[0].lower() if text.startswith("/") else ""
            if text in sub_bots.CENTRAL_ADMIN_BUTTONS or command in sub_bots.CENTRAL_ADMIN_COMMANDS:
                if event.from_user and event.from_user.id in ADMIN_IDS:
                    await event.answer(CENTRAL_ONLY)
                return None
            feature = sub_bots.feature_of_text(text)
            if feature and not sub_bots.allowed(feature):
                state = data.get("state")
                if state is not None:
                    await state.clear()
                lang, markup = await _lang(event), None
                try:
                    from bot.handlers.start import _main_keyboard
                    from database.database import Database
                    markup = await _main_keyboard(lang, Database())
                except Exception:
                    pass
                await event.answer(REFUSE[lang], reply_markup=markup)
                return None
        elif isinstance(event, CallbackQuery):
            data_ = event.data or ""
            # Markaziy «Funksiyalar boshqaruvi» tugmalari (eski xabardan bosilsa ham) — qo'shimcha botda ishlamaydi.
            if ((data_.startswith("toggle_") and data_ not in sub_bots.BOT_TOGGLE_CALLBACKS)
                    or data_ in CENTRAL_CALLBACKS):
                await event.answer(CENTRAL_ONLY, show_alert=True)
                return None
            feature = sub_bots.feature_of_callback(data_)
            if feature and not sub_bots.allowed(feature):
                await event.answer(REFUSE[await _lang(event)], show_alert=True)
                return None
        return await handler(event, data)


# ─────────────────────────────────────────────────────────────── botning o'z «Yordam» bo'limi

HELP_HEAD = {
    "uz": ("📞 <b>Yordam bo'limi — {name}</b>\n\n💡 Bot qanday ishlaydi:\n1️⃣ Hisobingizni to'ldiring\n"
           "2️⃣ Kerakli xizmatni tanlang\n3️⃣ Mavzuni kiriting\n4️⃣ Tayyor faylni oling!\n\n"
           "⚡️ Odatda 2-5 daqiqada tayyor bo'ladi.\n\n🟩 <b>{name} xizmatlari:</b>\n"),
    "ru": ("📞 <b>Помощь — {name}</b>\n\n💡 Как работает бот:\n1️⃣ Пополните счёт\n2️⃣ Выберите услугу\n"
           "3️⃣ Введите тему\n4️⃣ Получите готовый файл!\n\n⚡️ Обычно готово за 2-5 минут.\n\n"
           "🟩 <b>Услуги {name}:</b>\n"),
    "en": ("📞 <b>Help — {name}</b>\n\n💡 How the bot works:\n1️⃣ Top up your balance\n2️⃣ Choose a service\n"
           "3️⃣ Enter the topic\n4️⃣ Get the ready file!\n\n⚡️ Usually ready in 2-5 minutes.\n\n"
           "🟩 <b>{name} services:</b>\n"),
    "kk": ("📞 <b>Көмек — {name}</b>\n\n💡 Бот қалай жұмыс істейді:\n1️⃣ Шотыңызды толтырыңыз\n"
           "2️⃣ Қызметті таңдаңыз\n3️⃣ Тақырыпты енгізіңіз\n4️⃣ Дайын файлды алыңыз!\n\n"
           "⚡️ Әдетте 2-5 минутта дайын.\n\n🟩 <b>{name} қызметтері:</b>\n"),
}
HELP_ALWAYS = {
    "uz": "\n📁 Namunalar — tayyor ishlardan namunalar\n⚙️ Sozlamalar — tilni o'zgartirish va promokod\n",
    "ru": "\n📁 Образцы — примеры готовых работ\n⚙️ Настройки — смена языка и промокод\n",
    "en": "\n📁 Samples — examples of finished work\n⚙️ Settings — language and promo code\n",
    "kk": "\n📁 Үлгілер — дайын жұмыс үлгілері\n⚙️ Баптаулар — тілді өзгерту және промокод\n",
}
HELP_CONTACT = {
    "uz": "\n📞 Muammo va savollar uchun: {who}",
    "ru": "\n📞 По вопросам и проблемам: {who}",
    "en": "\n📞 For questions and issues: {who}",
    "kk": "\n📞 Сұрақ пен мәселе бойынша: {who}",
}
HELP_ADMIN_WORD = {"uz": "bot admini", "ru": "администратор бота", "en": "bot admin", "kk": "бот әкімшісі"}


def help_text(lang: str) -> Optional[str]:
    """Qo'shimcha botning o'z «Yordam» matni (HTML): bot nomi, faqat shu botdagi xizmatlar, shu botning admini.
    Markaziy botda — None (odatdagi matn)."""
    record = sub_bots.current()
    if record is None:
        return None
    from translations import get_text
    lang = lang if lang in HELP_HEAD else "uz"
    name = html.escape(sub_bots.brand_name(record))
    lines = []
    for feature in sub_bots.FEATURES:
        if feature["group"] == "hidden" or not sub_bots.allowed(feature["key"]):
            continue
        label = feature["label"]
        if feature.get("texts"):
            translated = get_text(lang, feature["texts"][0])
            if translated and translated != feature["texts"][0]:
                label = translated
        lines.append(f"• {html.escape(label)}")
    text = HELP_HEAD[lang].format(name=name) + "\n".join(lines) + "\n" + HELP_ALWAYS[lang]
    # Murojaat — shu botning yangi admini (markaziy qo'llab-quvvatlash havolasi ko'rsatilmaydi).
    if record.admins and record.admin_mode in (sub_bots.ADMIN_NEW, sub_bots.ADMIN_BOTH):
        who = f'<a href="tg://user?id={record.admins[0]}">{HELP_ADMIN_WORD[lang]}</a>'
        text += HELP_CONTACT[lang].format(who=who)
    return text
