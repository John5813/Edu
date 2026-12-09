"""/admin2 — «3D Slides» (chet elliklar oynasi) uchun tugmali admin paneli.

- /admin2 panelni ochadi: holat va pastda alohida tugmalar;
- har bir sozlama tugmasi hozirgi qiymatni ko'rsatadi, yozilgan qiymat saqlanadi va saytda ishlaydi;
- noto'g'ri qiymat qabul qilinmaydi, «❌ Bekor qilish» kutishni tugatadi;
- tekin birinchi taqdimot — yoqish/o'chirish tugmasi; statistika va havolalar;
- admin bo'lmagan odamga panel ochilmaydi; eski «/global narx 1» ham ishlaydi.

    python test_admin2_panel.py
"""
import asyncio, datetime, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")
os.chdir(tempfile.mkdtemp())

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import GetMe
from aiogram.types import Message, Update, User

from bot.handlers import admin, global3d_admin as panel
from bot.middlewares import CommandResetMiddleware, DatabaseMiddleware
import services.global3d as g3d

ADMIN, STRANGER = 777, 555
sent = []


class FakeSession(BaseSession):
    async def make_request(self, bot, method, timeout=None):
        sent.append((type(method).__name__, getattr(method, "text", None), getattr(method, "reply_markup", None)))
        if isinstance(method, GetMe):
            return User(id=123, is_bot=True, first_name="B", username="b")
        if "Message" in str(method.__returning__):
            return Message.model_validate({"message_id": 1, "date": 0, "chat": {"id": ADMIN, "type": "private"},
                                           "text": getattr(method, "text", None) or "x"}).as_(bot)
        return True

    async def stream_content(self, *a, **k):
        yield b""

    async def close(self):
        pass


def texts():
    return "\n".join(str(t) for _, t, _ in sent if t)


def buttons():
    out = []
    for _, _, markup in sent:
        for row in getattr(markup, "keyboard", None) or []:
            out += [b.text for b in row]
    return out


def inline():
    out = []
    for _, _, markup in sent:
        for row in getattr(markup, "inline_keyboard", None) or []:
            out += [b.callback_data for b in row]
    return out


async def main():
    from database.database import init_db
    from database import global3d as store

    await init_db()
    admin.ADMIN_IDS = [ADMIN]
    panel.ADMIN_IDS = [ADMIN]
    bot = Bot("123:abc", session=FakeSession())
    dp = Dispatcher(storage=MemoryStorage())

    async def inject(handler, event, data):
        data.update(user_lang="uz")
        return await handler(event, data)

    dp.message.outer_middleware(CommandResetMiddleware())
    dp.message.middleware(DatabaseMiddleware())
    dp.message.middleware(inject)
    for r in (panel.router, admin.router):
        r._parent_router = None
        dp.include_router(r)
    n = [0]

    async def send(text, who=ADMIN):
        n[0] += 1
        sent.clear()
        await dp.feed_update(bot, Update.model_validate({"update_id": n[0], "message": {
            "message_id": n[0], "date": int(datetime.datetime.now().timestamp()),
            "chat": {"id": who, "type": "private"}, "from": {"id": who, "is_bot": False, "first_name": "A"},
            "text": text}}))
        return await dp.storage.get_state(StorageKey(bot_id=123, chat_id=who, user_id=who))

    async def press(data):
        n[0] += 1
        sent.clear()
        await dp.feed_update(bot, Update.model_validate({"update_id": n[0], "callback_query": {
            "id": str(n[0]), "chat_instance": "c", "data": data,
            "from": {"id": ADMIN, "is_bot": False, "first_name": "A"},
            "message": {"message_id": 5, "date": int(time.time()), "chat": {"id": ADMIN, "type": "private"}, "text": "x"}}}))

    print("1) /admin2 paneli")
    await send("/admin2")
    check("holat: kartalar, narxlar, kurslar", "3D Slides" in texts() and "4278" in texts() and "$1" in texts()
          and "$2" in texts() and "$3" in texts(), texts())
    need = {panel.B_VISA, panel.B_HUMO, panel.B_OWNER, panel.B_PRICE, panel.B_NEW, panel.B_MIN, panel.B_RATE,
            panel.B_RUB, panel.B_KZT, panel.B_FREE, panel.B_UP, panel.B_MOVE, panel.B_STATS, panel.B_LINKS, panel.B_BACK}
    check("pastda hamma tugmalar bor", need <= set(buttons()), buttons())
    await send("/admin2", STRANGER)
    check("admin bo'lmaganga panel ochilmaydi", "huquqi yo'q" in texts() and not buttons(), texts())

    print("2) Narxni tugma bilan o'zgartirish")
    state = await send(panel.B_PRICE)
    check("hozirgi qiymat va namuna ko'rsatiladi", "Hozir: <b>$1</b>" in texts() and state, texts())
    check("faqat «Bekor qilish» tugmasi", buttons() == [panel.B_CANCEL], buttons())
    state = await send("bir dollar")
    check("noto'g'ri qiymat qabul qilinmaydi, kutish davom etadi", "❌" in texts() and state, texts())
    state = await send("1.5")
    check("saqlandi va panel qaytdi", "Saqlandi" in texts() and state is None and panel.B_VISA in buttons(), texts())
    check("saytda yangi narx", g3d.price_usd() == 1.5 and g3d.price_uzs() == 19200, g3d.price_usd())

    print("3) Visa kartalar")
    await send(panel.B_VISA)
    await send("4278 3200 2940 0438, 4111 1111 1111 1111")
    visa = [c["number"] for c in g3d.cards() if c["kind"] == "visa"]
    check("ikkala karta saqlandi", len(visa) == 2 and "1111" in visa[1], visa)
    await send(panel.B_VISA)
    await send("1234")
    check("qisqa raqam qabul qilinmaydi", "16 ta raqam" in texts(), texts())
    state = await send(panel.B_CANCEL)
    check("«Bekor qilish» kutishni tugatadi", state is None and "Bekor qilindi" in texts(), texts())
    await send(panel.B_VISA)
    await send("-")
    check("«-» standart kartalarga qaytaradi", len([c for c in g3d.cards() if c["kind"] == "visa"]) == 2
          and "0782" in g3d.cards()[1]["number"], g3d.cards())

    print("4) Kurs, egasi, rubl")
    await send(panel.B_RATE)
    await send("13 000")
    check("dollar kursi", g3d.usd_rate() == 13000, g3d.usd_rate())
    await send(panel.B_OWNER)
    await send("Javlonbek M.")
    check("karta egasi", g3d.owner() == "Javlonbek M.", g3d.owner())
    await send(panel.B_RUB)
    await send("0")
    check("nol kurs qabul qilinmaydi", "❌" in texts(), texts())
    await send("85")
    check("rubl kursi", g3d.local_rates()["rub"] == 85, g3d.local_rates())

    print("5) Tekin birinchi taqdimot")
    await send(panel.B_FREE)
    check("hozirgi holat va «O'chirish»", "yoqilgan" in texts() and inline() == ["g3dfree:off"], (texts(), inline()))
    await press("g3dfree:off")
    check("o'chirildi", not g3d.free_first() and "g3dfree:on" in inline(), (g3d.free_first(), sent))
    await press("g3dfree:on")
    check("qayta yoqildi", g3d.free_first())

    print("5b) Tayyor taqdimotga 3D qo'shish (saytda yashirin / ko'rinadi)")
    check("standart — yashirin", not g3d.upgrade_on())
    await send(panel.B_UP)
    check("holat va «Ko'rsatish» tugmasi", "yashirin" in texts() and inline() == ["g3dup:on"], (texts(), inline()))
    await press("g3dup:on")
    check("saytda ko'rinadi", g3d.upgrade_on() and "g3dup:off" in inline(), (g3d.upgrade_on(), sent))
    await press("g3dup:off")
    check("yana yashirildi", not g3d.upgrade_on())

    print("5c) Yangi domen (slides3d.cloud)")
    check("standart — o'chiq", not g3d.move_on())
    await send(panel.B_MOVE)
    check("holat va «Yoqish» tugmasi", "slides3d.cloud" in texts() and inline() == ["g3dmove:on"], (texts(), inline()))
    await press("g3dmove:on")
    check("yoqildi", g3d.move_on() and "g3dmove:off" in inline(), (g3d.move_on(), sent))
    await send(panel.B_LINKS)
    check("havolalar yangi domenda", "https://slides3d.cloud/?src=meta" in texts(), texts())
    await press("g3dmove:off")
    check("o'chirildi", not g3d.move_on())

    print("6) Statistika, havolalar, orqaga")
    await store.mark_user(901, "meta")
    await store.mark_user(902, "meta")
    await store.add_upload(901, "u1", "Egypt")
    await send(panel.B_STATS)
    check("statistika: mijozlar va manba", "Yangi mijozlar: 2" in texts() and "meta 2" in texts()
          and "Yuklangan taqdimotlar: 1" in texts(), texts())
    await send(panel.B_LINKS)
    check("reklama havolalari", "/3d?src=meta" in texts() and "src=tiktok" in texts(), texts())
    await send(panel.B_BACK)
    check("asosiy admin panelga qaytadi", "Admin panel" in texts() and "📊 Statistika" in buttons(), buttons())
    await send(panel.OPEN_BUTTON)
    check("asosiy paneldagi «🌍 3D Slides paneli» tugmasi ochadi", panel.B_PRICE in buttons(), buttons())

    print("7) Kutish paytida asosiy admin tugmasi va buyruq")
    await send(panel.B_MIN)
    state = await send("📊 Statistika")
    check("asosiy admin tugmasi narx bo'lib saqlanmaydi", state is None and g3d.min_topup_usd() == 3, texts())
    await send(panel.B_MIN)
    state = await send("/admin2")
    check("buyruq kutishni bekor qiladi", state is None and panel.B_PRICE in buttons())

    print("8) Eski «/global» buyrug'i")
    await send("/global yangi 2.5")
    check("/global yangi 2.5", g3d.new_price_usd() == 2.5 and "Tugmali panel: /admin2" in texts(), texts())
    await send("/global narx abc")
    check("/global xato qiymat", "❌" in texts() and g3d.price_usd() == 1.5, texts())
    await bot.session.close()


asyncio.run(main())
print()
if FAILS:
    print(f"XATOLAR: {len(FAILS)}"); sys.exit(1)
print("Hammasi joyida")
