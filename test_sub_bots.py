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
    check("qo'shimcha bot markaziy sozlamani o'zgartira olmaydi", flag is True
          and await Database().get_feature_status("referat") is True, flag)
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
              and last_buttons() == ["sb:card:main", "sb:card:new", "sb:card:mix", "sb:go:admin_ids"], last_buttons())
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
        calls.clear()
        await press("toggle_site_mode_on", who=admin, on=sub)
        from aiogram.methods import AnswerCallbackQuery
        check("qo'shimcha botda sayt rejimi tugmasi ishlamaydi",
              any(isinstance(m, AnswerCallbackQuery) and "markaziy" in (m.text or "") for m in calls)
              and await Database().get_feature_status("bot_site_mode", default=False) is False, calls)
        from bot.handlers import sub_bots as ui
        with sub_bots.using(record):
            help_ = ui.help_text("uz")
        check("yordam: botning o'z nomi, faqat uning xizmatlari, Edufayl yo'q",
              sub_bots.brand_name(record) in help_ and "Taqdimot" in help_ and "Referat" not in help_
              and "Namunalar" in help_ and "edufayl" not in help_.lower() and "Edufail" not in help_
              and f"tg://user?id={NEW_ADMIN}" in help_, help_)
        check("markaziy botda yordam o'zgarmaydi", ui.help_text("uz") is None)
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


async def part_toggles():
    print("7) Qo'shimcha botning «🎛 Funksiyalar boshqaruvi»: 4 tugma, har bot o'zi")
    from bot.handlers.admin import _feature_keyboard
    from services.premium_presentation import llm_client
    db = Database()
    await db.set_feature_status("startup_bonus", True)
    rec = sub_bots.SubBot(bot_id=4242, token="4242:" + "t" * 35, username="tg_bot")
    await sub_bots.save(rec)
    with sub_bots.using(rec):
        kb = await _feature_keyboard(db)
        names = [b.callback_data for row in kb.inline_keyboard for b in row]
        await db.set_feature_status("startup_bonus", False)
        await db.set_feature_status("ai_reasoning", False)
        await db.set_feature_status("reengage_weekly", True)
        own_bonus = await db.get_feature_status("startup_bonus")
        old = await db.get_feature_status("reengage_old")
        reasoning, _ = llm_client.reasoning_for(1000, "deepseek/x")
    check("faqat start bonus, AI o'ylashi, qayta jalb, juma bonusi (+ Yopish)",
          [n.rsplit("_", 1)[0] for n in names[:-1]] == ["toggle_startup_bonus", "toggle_ai_reasoning",
                                                       "toggle_reengage", "toggle_reengage_weekly"]
          and names[-1] == "features_close", names)
    check("start bonus shu botda o'chdi", own_bonus is False)
    check("markaziy start bonus o'zgarmadi", await db.get_feature_status("startup_bonus") is True)
    check("eski bazaga xabarlar qo'shimcha botda doim o'chiq", old is False)
    check("AI o'ylashi shu botda o'chiq", reasoning == {"effort": "none", "exclude": True}, reasoning)
    saved = await sub_bots.get(4242)
    check("tanlov reestrda saqlandi", saved.toggles == {"startup_bonus": False, "ai_reasoning": False,
                                                       "reengage_weekly": True}, saved.toggles)
    await sub_bots.delete(4242)


async def part_payments():
    print("8) To'lov: kartalar (3 xil) va Click/Payme/Uzum (asosiy + yangi admin)")
    import config as cfg
    from bot.handlers.payments import _card_text
    from services.receipts import flow as receipt_flow
    mix = sub_bots.SubBot(bot_id=77, token="x", card_mode="mix", cards=["4111111111111111"], card_owner="Aliyev Vali")
    with sub_bots.using(mix):
        cards, _ = cfg.payment_cards()
        text = _card_text(5000, "uz")[0]
        tails, owners = receipt_flow.card_tails(), receipt_flow.owner_keys()
    check("asosiy + yangi: hamma kartalar", cards[:1] == [cfg.PAYMENT_CARD] and cards[-1] == "4111111111111111", cards)
    check("har karta ostida o'z egasi", text.count("Karta egasi") == len(cards) and "Aliyev Vali" in text
          and cfg.PAYMENT_CARD_OWNER in text, text)
    check("chek ikkala karta va ikkala ega bo'yicha", "1111" in tails and cfg.PAYMENT_CARD[-4:] in tails
          and "ALIYEV" in owners and len(owners) > 2, (tails, owners))
    with sub_bots.using(sub_bots.SubBot(bot_id=78, token="x", card_mode="main", cards=["4111111111111111"])):
        check("asosiy karta: faqat markaziy", "4111111111111111" not in cfg.payment_cards()[0])

    from services import click_pay, payme_pay, uzum_pay
    both = sub_bots.SubBot(bot_id=4343, token="4343:" + "p" * 35, username="pay_bot", admin_mode="both",
                           admins=[NEW_ADMIN])
    only_new = sub_bots.SubBot(bot_id=4344, token="x", admin_mode="new", admins=[NEW_ADMIN])
    await sub_bots.save(both)
    with mock.patch.object(cfg, "CLICK_SERVICE_ID", "1"), mock.patch.object(cfg, "CLICK_MERCHANT_ID", "1"), \
            mock.patch.object(cfg, "CLICK_SECRET_KEY", "s"):
        central = await click_pay.available()
        with sub_bots.using(both):
            in_both = await click_pay.available()
        with sub_bots.using(only_new):
            in_new = await click_pay.available()
    check("Click: «asosiy + yangi» botda bor, «yangi admin» botida yo'q", in_both == central and in_new is False,
          (central, in_both, in_new))
    with sub_bots.using(both):
        await sub_bots.remember_payment("click", 501)
        account = await sub_bots.uzum_account(7007)
    origin = await sub_bots.payment_origin("click", 501)
    check("Click invoysi qaysi botdan — eslab qolindi", origin is not None and origin.bot_id == 4343, origin)
    check("markaziy invoys — markaziy", await sub_bots.payment_origin("click", 502) is None)
    resolved, tg = await sub_bots.resolve_uzum(account)
    check("Uzum: bot mijoziga alohida hisob raqami", account >= sub_bots.UZUM_ALIAS_BASE and resolved.bot_id == 4343
          and tg == 7007, (account, resolved, tg))
    check("Uzum: markaziy hisob — Telegram ID", await sub_bots.uzum_account(7007) == 7007
          and (await sub_bots.resolve_uzum(7007))[0] is None)
    with sub_bots.using(both):
        await Database.create_user(7007, "m", "Mijoz", "uz")
    with mock.patch("bot.handlers.admin.credit_approved_payment", new=mock.AsyncMock()) as credit:
        try:
            await uzum_pay._credit({"telegram_id": account, "amount": 500000, "trans_id": "t1", "id": 1})
        except Exception as exc:
            print("    (uzum _credit:", exc, ")")
    with sub_bots.using(both):
        payments = await Database.get_user_payments(7007) if hasattr(Database, "get_user_payments") else None
    check("Uzum to'lovi bot bazasiga yozildi", credit.await_count == 1 or payments, (credit.await_count, payments))
    await sub_bots.delete(4343)


def part_brand():
    print("9) Botning o'z nomi: «Edufayl» qo'shimcha botda ko'rinmaydi")
    rec = sub_bots.SubBot(bot_id=5, token="x", username="TaqdimotPro_bot", title="Taqdimot Pro")
    check("@Edufayl_bot → @TaqdimotPro_bot", sub_bots.rebrand("🎓 @Edufayl_bot ga xush kelibsiz!", rec)
          == "🎓 @TaqdimotPro_bot ga xush kelibsiz!")
    check("Edufayl'ga → Taqdimot Pro'ga", sub_bots.rebrand("Siz Edufayl'ga kirgansiz", rec) == "Siz Taqdimot Pro'ga kirgansiz")
    check("havola botning o'ziga", sub_bots.rebrand("https://t.me/Edufayl_bot?start=x", rec)
          == "https://t.me/TaqdimotPro_bot?start=x")
    check("markaziy botda o'zgarmaydi", sub_bots.rebrand("Edufayl") == "Edufayl")
    from aiogram.methods import SendMessage
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
    method = SendMessage(chat_id=1, text="Edufayl sizni kutmoqda", reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Edufayl'ga o'tish", url="https://t.me/Edufayl_bot")]]))
    sub_bots._rebrand_method(method, rec)
    button = method.reply_markup.inline_keyboard[0][0]
    check("chiquvchi xabar va tugma ham", method.text == "Taqdimot Pro sizni kutmoqda"
          and button.text == "Taqdimot Pro'ga o'tish" and button.url == "https://t.me/TaqdimotPro_bot", method)
    limited = sub_bots.SubBot(bot_id=6, token="x", mode=sub_bots.LIMITED, features=["presentation_3d"])
    from bot.keyboards import get_main_keyboard
    with sub_bots.using(limited):
        labels = [b.text for row in get_main_keyboard("uz").keyboard for b in row]
        store = sub_bots.allowed("store")
    check("faqat 3D taqdimot: menyuda 3D, Namunalar, Yordam, Sozlamalar", any("3D" in t for t in labels)
          and "📁 Namunalar" in labels and len(labels) == 4, labels)
    check("tayyor ishlanmalar do'koni qo'shimcha botda yo'q", store is False)


async def part_samples():
    print("10) Namunalar: yangi admin o'z botiga qo'shadi")
    from bot.keyboards import get_admin_keyboard
    db = Database()
    await db.add_sample_file("Taqdimot namunasi", "", "f-pres", "document")
    await db.add_sample_file("Referat namunasi", "", "f-ref", "document")
    await db.add_sample_file("Umumiy namuna", "", "f-gen", "photo")
    rec = sub_bots.SubBot(bot_id=6060, token="x", mode=sub_bots.LIMITED, features=["presentation"])
    other = sub_bots.SubBot(bot_id=6061, token="x")
    with sub_bots.using(rec):
        admin = [b.text for row in get_admin_keyboard().keyboard for b in row]
        fallback = [r["file_id"] for r in await db.get_all_sample_files()]
        own_before = await db.get_active_sample_files()
        await db.add_sample_file("Mening taqdimotim", "", "f-own", "document")
        shown = [r["file_id"] for r in await db.get_all_sample_files()]
        own = await db.get_active_sample_files()
        central_id = next(r["id"] for r in (await Database.get_all_sample_files()) if r["file_id"] == "f-own")
    check("yangi adminda «📁 Namunalar boshqaruvi» bor", "📁 Namunalar boshqaruvi" in admin, admin)
    check("o'z namunasi yo'q: markaziydan faqat shu bot xizmatlari", sorted(fallback) == ["f-gen", "f-pres"], fallback)
    check("admin ro'yxatida markaziy namunalar yo'q", own_before == [], own_before)
    check("o'z namunasi qo'shilgach — faqat o'ziniki", shown == ["f-own"] and [r["file_id"] for r in own] == ["f-own"],
          shown)
    central = [r["file_id"] for r in await db.get_all_sample_files()]
    check("markaziy botda bot namunasi ko'rinmaydi", "f-own" not in central and "f-ref" in central, central)
    with sub_bots.using(other):
        await db.delete_sample_file(central_id)
        other_shown = [r["file_id"] for r in await db.get_all_sample_files()]
    check("boshqa bot o'chira olmaydi va ko'rmaydi", "f-own" not in other_shown and "f-ref" in other_shown, other_shown)
    pres_id = next(r["id"] for r in await db.get_active_sample_files() if r["file_id"] == "f-pres")
    with sub_bots.using(rec):
        await db.delete_sample_file(pres_id)
        mine = [r["file_id"] for r in await db.get_all_sample_files()]
        await db.delete_sample_file(central_id)
        after = await db.get_active_sample_files()
    check("bot markaziy namunani o'chira olmaydi", "f-pres" in [r["file_id"] for r in await db.get_all_sample_files()])
    check("bot o'z namunasini o'chiradi", mine == ["f-own"] and after == [], (mine, after))


async def part_fresh_shared():
    print("11) Yangi o'rnatish: umumiy jadval qo'shimcha botdan birinchi marta — markaziy bazada yaratiladi")
    rec = sub_bots.SubBot(bot_id=7070, token="x")
    os.makedirs(sub_bots.bots_dir(), exist_ok=True)
    import aiosqlite
    with sub_bots.using(rec):
        async with aiosqlite.connect(dbmod.DATABASE_FILE) as conn:
            await conn.execute("CREATE TABLE IF NOT EXISTS payme_orders (id INTEGER PRIMARY KEY, note TEXT)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_po_note ON payme_orders(note)")
            await conn.execute("INSERT INTO payme_orders (note) VALUES ('botdan')")
            await conn.commit()
    check("jadval markaziy bazada, bot faylida soya yo'q", "payme_orders" in tables(dbmod.DATABASE_FILE)
          and "payme_orders" not in tables(rec.db_path), tables(rec.db_path))
    with sqlite3.connect(dbmod.DATABASE_FILE) as conn:
        rows = conn.execute("SELECT note FROM payme_orders").fetchall()
        index = conn.execute("SELECT name FROM sqlite_master WHERE name='idx_po_note'").fetchall()
    check("yozuv va indeks markaziy bazada", rows == [("botdan",)] and index, (rows, index))


async def main():
    await part_db()
    part_admins()
    part_menu()
    part_keys()
    await part_wizard()
    await part_toggles()
    await part_payments()
    part_brand()
    await part_samples()
    await part_fresh_shared()
    print()
    print("HAMMASI O'TDI" if not FAILS else f"XATOLAR: {len(FAILS)} — {FAILS}")
    sys.exit(1 if FAILS else 0)


asyncio.run(main())
