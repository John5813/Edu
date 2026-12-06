"""Bot liniyasi (admin «🤖 Botlar», `services/sub_bots.py`, `bot/handlers/sub_bots.py`).

- har botning bazasi alohida: mijoz, balans, statistika aralashmaydi; markaziy sozlamalar (funksiyalar,
  AI modeli) umumiy bo'lib qoladi va bot bazasida ularning soyasi yaratilmaydi;
- `ADMIN_IDS`: panelga kim kiradi va cheklar kimga ketadi (asosiy / yangi / asosiy + yangi);
- cheklangan botda tanlanmagan xizmat menyuda ko'rinmaydi va bosilsa ishlamaydi;
- markaziy admin bo'limlari («🤖 Botlar», AI modeli, kalitlar ...) qo'shimcha botda yo'q;
- yaratish oqimi: kalit → imkoniyatlar → admin → API kalitlari (har biri sinaladi) → tasdiqlash; har qadamda
  «Orqaga»; kalit yozilgan xabarlar chatdan o'chiriladi;
- bot kontekstidagi API kalitlari (OpenRouter, Together, Brave).

    python test_sub_bots.py
"""
import asyncio, os, sqlite3, sys, tempfile
from datetime import datetime
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "123456:abc")

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

import config
import database.database as dbmod
from database.database import Database, init_db
from services import sub_bots

TMP = tempfile.mkdtemp()
dbmod.DATABASE_FILE = os.path.join(TMP, "bot.db")
MAIN_ADMIN = config.ADMIN_IDS[0] if list.__len__(config.ADMIN_IDS) else 1
NEW_ADMIN = 555000111


def tables(path):
    with sqlite3.connect(path) as conn:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


async def part_db():
    print("1) Har botning bazasi alohida, markaziy sozlamalar umumiy")
    await init_db()
    await Database.create_user(1001, "markaziy", "Ali", "uz")
    rec = sub_bots.SubBot(bot_id=999, token="999:" + "a" * 35, username="yangi_bot")
    with sub_bots.using(rec):
        os.makedirs(sub_bots.bots_dir(), exist_ok=True)
        await init_db()
        await Database.create_user(2002, "qoshimcha", "Vali", "ru")
        await Database.update_user_balance(2002, 7000)
        await Database().set_feature_status("referat", False)
        in_sub = await Database.get_user(2002)
        main_user_seen = await Database.get_user(1001)
        flag = await Database().get_feature_status("referat")
    check("bot bazasi o'z faylida", os.path.exists(rec.db_path), rec.db_path)
    check("bot mijozi bot bazasida, balansi bilan", in_sub is not None and in_sub.balance == 7000, in_sub)
    check("markaziy mijoz bot ichida ko'rinmaydi", main_user_seen is None)
    check("bot mijozi markaziy bazaga tushmadi", await Database.get_user(2002) is None)
    check("funksiya sozlamasi markaziy (umumiy)", flag is False and await Database().get_feature_status("referat") is False)
    sub_tables = tables(rec.db_path)
    check("bot bazasida umumiy jadvallarning soyasi yo'q", not (sub_tables & sub_bots.SHARED),
          sub_tables & sub_bots.SHARED)
    check("bot bazasida mijoz jadvallari bor", {"users", "payments", "promocodes", "channels"} <= sub_tables,
          sub_tables)
    check("bot mijozlari soni — faqat o'ziniki", await sub_bots.count_users(rec) == 1)
    await Database().set_feature_status("referat", True)


def part_admins():
    print("2) Adminlar: panel va cheklar")
    ids = config.ADMIN_IDS
    main = list(list.__iter__(ids))
    base = dict(bot_id=1, token="x", admins=[NEW_ADMIN])
    check("markaziy botda — oddiy ro'yxat", list(ids) == main and NEW_ADMIN not in ids)
    with sub_bots.using(sub_bots.SubBot(admin_mode=sub_bots.ADMIN_NEW, **base)):
        check("yangi admin rejimi: chek faqat yangi adminga", list(ids) == [NEW_ADMIN], list(ids))
        check("yangi admin panelga kira oladi", NEW_ADMIN in ids)
    with sub_bots.using(sub_bots.SubBot(admin_mode=sub_bots.ADMIN_BOTH, **base)):
        check("asosiy + yangi: chek ikkalasiga", list(ids) == main + [NEW_ADMIN], list(ids))
    with sub_bots.using(sub_bots.SubBot(admin_mode=sub_bots.ADMIN_MAIN, bot_id=1, token="x")):
        check("asosiy admin rejimi: chek asosiy adminga", list(ids) == main, list(ids))


def part_menu():
    print("3) Cheklangan bot menyusi va markaziy bo'limlar")
    from bot.keyboards import get_admin_keyboard, get_main_keyboard, get_other_services_keyboard
    def texts(markup):
        rows = getattr(markup, "keyboard", None) or getattr(markup, "inline_keyboard", [])
        return [b.text for row in rows for b in row]
    rec = sub_bots.SubBot(bot_id=1, token="x", mode=sub_bots.LIMITED, features=["presentation", "payment", "tezis"])
    full = texts(get_main_keyboard("uz"))
    with sub_bots.using(rec):
        limited = texts(get_main_keyboard("uz"))
        other = texts(get_other_services_keyboard("uz"))
        admin = texts(get_admin_keyboard())
    check("markaziy menyuda referat bor", "⚡ Referat" in full)
    check("cheklangan menyuda faqat tanlanganlar", "🌟 Taqdimot" in limited and "⚡ Referat" not in limited
          and "💳 To'lov qilish" in limited and "💵 Narxlar" not in limited, limited)
    check("Boshqa xizmatlarda faqat tezis", [t for t in other if "Orqaga" not in t and "Назад" not in t] == ["📝 Tezis"],
          other)
    check("markaziy admin panelida «🤖 Botlar» bor", "🤖 Botlar" in texts(get_admin_keyboard()))
    check("qo'shimcha botda «🤖 Botlar» va markaziy sozlamalar yo'q",
          not set(admin) & set(sub_bots.CENTRAL_ADMIN_BUTTONS) and "📈 Kunlik statistika" in admin, admin)
    check("«🏪 Do'kon katalogi» admin panelidan olindi", "🏪 Do'kon katalogi" not in texts(get_admin_keyboard()))
    check("tugma → imkoniyat (ruscha ham)", sub_bots.feature_of_text("⚡ Реферат") == "referat")
    check("buyruq va havola → imkoniyat", sub_bots.feature_of_text("/book") == "book_translate"
          and sub_bots.feature_of_text("/start buy_ABC") == "store"
          and sub_bots.feature_of_text("/start") is None)
    with sub_bots.using(rec):
        check("tanlanmagan → yopiq, tanlangan → ochiq", not sub_bots.allowed("referat") and sub_bots.allowed("tezis"))


def part_keys():
    print("4) Bot kontekstidagi API kalitlari")
    from services import brave_keys
    rec = sub_bots.SubBot(bot_id=1, token="x", api_mode=sub_bots.API_NEW,
                          keys={"openrouter": "sk-or-own-key-123456", "together": "tg-own-key-1234567",
                                "brave": "brave-own-key-12345"})
    check("markaziy botda o'z kalit yo'q", sub_bots.key("openrouter") == "")
    with sub_bots.using(rec):
        check("bot kaliti beriladi", sub_bots.key("together") == "tg-own-key-1234567")
        check("Brave: bot kaliti, markaziy navbatga tegmaydi", brave_keys.take() == "brave-own-key-12345")
        brave_keys.report_failure("brave-own-key-12345", 401)      # markaziy ro'yxatni buzmaydi
    with sub_bots.using(sub_bots.SubBot(bot_id=1, token="x", api_mode=sub_bots.API_MAIN, keys=rec.keys)):
        check("«asosiy API» botida — markaziy kalit", sub_bots.key("openrouter") == "")
    from services.ai_service import AIService
    service = AIService()
    with sub_bots.using(rec):
        check("AIService bot kaliti bilan so'raydi", service.client.api_key == "sk-or-own-key-123456")
    check("AIService markaziy botda o'z kaliti bilan", service.client.api_key != "sk-or-own-key-123456")


# ─────────────────────────────────────────────── yaratish oqimi (dispatcher orqali)

async def part_wizard():
    print("5) «🤖 Botlar»: yaratish oqimi, orqaga, tasdiqlash, o'chirish")
    from aiogram import Bot, Dispatcher
    from aiogram.fsm.storage.memory import MemoryStorage
    from aiogram.methods import DeleteMessage, EditMessageReplyMarkup, EditMessageText, GetMe, SendMessage
    from aiogram.types import CallbackQuery, Chat, Message, Update, User
    from bot.handlers import sub_bots as handler
    from bot.middlewares import DatabaseMiddleware, LanguageMiddleware

    calls, counter = [], [100]
    chat = Chat(id=MAIN_ADMIN, type="private")
    admin = User(id=MAIN_ADMIN, is_bot=False, first_name="Admin")

    async def fake_call(self, method, request_timeout=None):
        calls.append(method)
        if isinstance(method, GetMe):
            return User(id=999000 if self.token.startswith("999000:") else 123456, is_bot=True,
                        first_name="Yangi", username="yangi_bot" if self.token.startswith("999000:") else "markaz_bot")
        if isinstance(method, (SendMessage, EditMessageText)):
            counter[0] += 1
            return Message(message_id=counter[0], date=datetime.now(), chat=chat, text=method.text)
        return True

    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(sub_bots.context_middleware)
    for observer in (dp.message, dp.callback_query):
        observer.middleware(DatabaseMiddleware()); observer.middleware(LanguageMiddleware())
        observer.outer_middleware(handler.SubBotGate())
    dp.include_router(handler.router)
    bot = Bot("123456:" + "m" * 35)
    n = [0]

    def last_text():
        for m in reversed(calls):
            if isinstance(m, (EditMessageText, SendMessage)):
                return m.text or ""
        return ""

    def last_buttons():
        for m in reversed(calls):
            if isinstance(m, (EditMessageText, SendMessage, EditMessageReplyMarkup)) and m.reply_markup is not None:
                return [b.callback_data for row in m.reply_markup.inline_keyboard for b in row]
        return []

    async def text(value, who=admin, on=None):
        n[0] += 1
        msg = Message(message_id=n[0], date=datetime.now(), chat=Chat(id=who.id, type="private"), from_user=who,
                      text=value)
        await dp.feed_update(on or bot, Update(update_id=n[0], message=msg))

    async def press(data, who=admin, on=None):
        n[0] += 1
        msg = Message(message_id=50, date=datetime.now(), chat=Chat(id=who.id, type="private"), text="x")
        cb = CallbackQuery(id=str(n[0]), from_user=who, chat_instance="c", message=msg, data=data)
        await dp.feed_update(on or bot, Update(update_id=n[0], callback_query=cb))

    launched = []
    async def fake_launch(record):
        launched.append(record)
    async def fake_test(name, secret):
        return (secret.endswith("good")), ("ishladi" if secret.endswith("good") else "kalit noto'g'ri (401)")

    with mock.patch.object(Bot, "__call__", fake_call), mock.patch.object(sub_bots, "launch", fake_launch), \
            mock.patch.object(sub_bots, "test_key", fake_test):
        await text("🤖 Botlar")
        check("panel: nechta bot, Yaratish / O'chirish / Orqaga", "jami 0 ta" in last_text()
              and last_buttons() == ["sb:new", "sb:del", "sb:close"], (last_text(), last_buttons()))
        await press("sb:new")
        check("1-qadam: kalit so'raladi, Orqaga — ro'yxatga", "Bot kaliti" in last_text()
              and last_buttons() == ["sb:panel"], last_text())
        calls.clear()
        await text("yaroqsiz")
        check("noto'g'ri kalit: xabar o'chirildi, qayta so'raldi",
              any(isinstance(m, DeleteMessage) for m in calls) and "o'xshamaydi" in last_text(), last_text())
        await text("999000:" + "b" * 35)
        check("2-qadam: imkoniyatlar (hammasi / cheklangan / orqaga)", "@yangi_bot" in last_text()
              and last_buttons() == ["sb:mode:full", "sb:mode:limited", "sb:go:token"], last_buttons())
        await press("sb:mode:limited")
        buttons = last_buttons()
        check("cheklangan: barcha imkoniyatlar tugma bo'lib chiqdi (yashirinlari ham)",
              all(f"sb:f:{k}" in buttons for k in sub_bots.FEATURE_KEYS) and "sb:fok" in buttons
              and "sb:go:mode" in buttons, buttons)
        await press("sb:fok")
        check("hech narsa tanlanmasa tasdiqlab bo'lmaydi", "Cheklangan imkoniyatlar" in last_text())
        for key in ("presentation", "referat", "book_translate", "referat"):
            await press(f"sb:f:{key}")
        await press("sb:fok")
        check("tasdiqlandi: tanlov tugmalari ketdi, 3-qadam — admin", "3/5. Admin" in last_text()
              and not any(b.startswith("sb:f:") for b in last_buttons())
              and "cheklangan (2 ta)" in last_text(), (last_text(), last_buttons()))
        await press("sb:go:features")
        check("orqaga: tanlov saqlangan holda qaytdi", "✅ 🌟 Taqdimot" in str(calls[-1].reply_markup))
        await press("sb:fok")
        await press("sb:adm:both")
        check("asosiy + yangi: yangi admin ID so'raladi", "Yangi admin" in last_text()
              and last_buttons() == ["sb:go:admin"], last_text())
        await text(f"{NEW_ADMIN}")
        check("4-qadam: karta (asosiy / yangi / orqaga)", "4/5. To'lov kartasi" in last_text()
              and last_buttons() == ["sb:card:main", "sb:card:new", "sb:go:admin_ids"], last_buttons())
        await press("sb:card:new")
        check("yangi karta: raqam so'raladi", "Karta raqami" in last_text() and last_buttons() == ["sb:go:card"])
        await text("8600 1234 5678 9013")
        check("noto'g'ri karta raqami rad etildi", "noto'g'ri" in last_text() and "Karta raqami" in last_text())
        await text("4111 1111 1111 1111")
        check("karta qabul qilindi → egasi so'raladi", "Karta egasi" in last_text()
              and last_buttons() == ["sb:go:card_number"], last_text())
        await text("Aliyev Vali")
        check("5-qadam: API (asosiy / yangi)", "5/5. API" in last_text() and str(NEW_ADMIN) in last_text()
              and "4111 1111 1111 1111" in last_text() and "sb:go:card_owner" in last_buttons(), last_text())
        await press("sb:api:new")
        check("yangi API: OpenRouter so'raladi", "OpenRouter kaliti" in last_text())
        await text("sk-or-v1-bad")
        check("ishlamagan kalit: sababi aytildi, qayta so'raladi", "ishlamadi" in last_text()
              and "OpenRouter kaliti" in last_text(), last_text())
        await text("sk-or-v1-good")
        check("ishladi → Together so'raladi", "Together AI kaliti" in last_text() and "✅ OpenRouter" in last_text())
        await press("sb:go:key:openrouter")
        check("orqaga: OpenRouter qayta so'raladi", "OpenRouter kaliti (1/3)" in last_text())
        await text("sk-or-v1-good")
        await text("together-good")
        await text("brave-good")
        check("kalitlar tugadi → tasdiqlash", "sb:launch" in last_buttons() and "Hammasi tayyor" in last_text(),
              last_text())
        check("kalitlar ekranda to'liq ko'rinmaydi", "together-good" not in last_text())
        await press("sb:launch")
        record = await sub_bots.get(999000)
        check("bot saqlandi va ishga tushirildi", record is not None and launched and launched[-1].bot_id == 999000)
        check("saqlangan sozlamalar to'g'ri", record and record.mode == "limited"
              and record.features == ["presentation", "book_translate"] and record.admin_mode == "both"
              and record.admins == [NEW_ADMIN] and record.keys.get("brave") == "brave-good"
              and record.card_mode == "new" and record.cards == ["4111111111111111"]
              and record.card_owner == "Aliyev Vali", record)
        await press("sb:panel")
        check("ro'yxatda 1 ta bot", "jami 1 ta" in last_text() and "@yangi_bot" in last_text(), last_text())

        # ── qo'shimcha bot ichida
        print("6) Qo'shimcha bot ichida: cheklovlar va admin")
        sub = Bot(record.token)
        done = asyncio.get_running_loop().create_future(); done.set_result(None)
        sub_bots._RUNNING[999000] = sub_bots._Runtime(record, sub, asyncio.ensure_future(done))
        calls.clear()
        customer = User(id=7007, is_bot=False, first_name="Mijoz")
        from bot.handlers.payments import _card_text
        from services.receipts import flow as receipt_flow
        with sub_bots.using(record):
            card_text = _card_text(5000, "uz")[0]
            tails, owners = receipt_flow.card_tails(), receipt_flow.owner_keys()
        check("bot mijoziga botning o'z kartasi ko'rsatiladi", "4111 1111 1111 1111" in card_text
              and "Aliyev Vali" in card_text and config.PAYMENT_CARD[:4] + " " + config.PAYMENT_CARD[4:8] not in card_text,
              card_text)
        check("chek shu karta va egasi bo'yicha tekshiriladi", tails == ("1111",) and owners == ("ALIYEV", "VALI"),
              (tails, owners))
        check("markaziy botda — markaziy karta", config.PAYMENT_CARD[-4:] in receipt_flow.card_tails())
        await text("⚡ Referat", who=customer, on=sub)
        check("tanlanmagan xizmat: «bu botda mavjud emas»", "mavjud emas" in last_text(), last_text())
        calls.clear()
        await text("🤖 Botlar", who=admin, on=sub)
        check("qo'shimcha botda «🤖 Botlar» ochilmaydi", "faqat markaziy botda" in last_text() and
              "jami" not in last_text(), last_text())
        calls.clear()
        await press("sb:new", who=admin, on=sub)
        check("qo'shimcha botda yaratish tugmasi ishlamaydi", not any(isinstance(m, EditMessageText) for m in calls))
        del sub_bots._RUNNING[999000]
        await sub.session.close()

        await press("sb:del")
        check("o'chirish: bot tanlanadi", "sb:del:999000" in last_buttons() and "sb:panel" in last_buttons())
        await press("sb:del:999000")
        check("tasdiq so'raladi, Orqaga bor", "sb:delok:999000" in last_buttons() and "sb:del" in last_buttons())
        await press("sb:delok:999000")
        check("o'chirildi, baza arxivda", await sub_bots.get(999000) is None and "jami 0 ta" in last_text()
              and any(f.startswith("999000.db.deleted-") for f in os.listdir(sub_bots.bots_dir())),
              os.listdir(sub_bots.bots_dir()))
    await bot.session.close()


async def main():
    await part_db()
    part_admins()
    part_menu()
    part_keys()
    await part_wizard()
    print()
    print("HAMMASI O'TDI" if not FAILS else f"XATOLAR: {len(FAILS)} — {FAILS}")
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
