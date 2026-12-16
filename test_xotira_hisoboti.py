"""Admin «💾 Xotira hisoboti»: disk, papkalar, baza jadvallari va eski do'kon raqamlari; hech narsa o'chirilmaydi.

    python test_xotira_hisoboti.py
"""
import asyncio
import os
import sys
import tempfile
from unittest.mock import AsyncMock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

FAILS = []


def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond:
        FAILS.append(name)


import aiosqlite
import config
import database.database as dbmod

TMP = tempfile.mkdtemp()
dbmod.DATABASE_FILE = os.path.join(TMP, "test.db")
config.ADMIN_IDS = [1]


async def main():
    from database.database import init_db
    from bot.handlers import admin
    from bot.keyboards import get_admin_keyboard
    from services import disk_report

    await init_db()
    async with aiosqlite.connect(dbmod.DATABASE_FILE) as db:
        # Eski (hali tozalanmagan) server bazasidagi do'kon jadvallari.
        await db.execute("CREATE TABLE store_items (id INTEGER PRIMARY KEY AUTOINCREMENT, public_code TEXT, title TEXT, "
                         "file_id TEXT, file_type TEXT, price INTEGER, is_active BOOLEAN DEFAULT 1)")
        await db.execute("CREATE TABLE store_orders (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, "
                         "telegram_id INTEGER, price INTEGER, status TEXT DEFAULT 'pending', "
                         "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, paid_at TIMESTAMP)")
        for n in range(3):
            await db.execute("INSERT INTO store_items (public_code, title, file_id, file_type, price, is_active) "
                             "VALUES (?, ?, 'f', 'pptx', 5000, ?)", (f"CODE000{n}", f"Ish {n}", 1 if n else 0))
        await db.execute("INSERT INTO store_orders (item_id, telegram_id, price, status, paid_at) "
                         "VALUES (1, 5, 5000, 'paid', '2026-09-01 10:00:00')")
        await db.execute("INSERT INTO store_orders (item_id, telegram_id, price, status) VALUES (2, 6, 4000, 'pending')")
        await db.commit()
    before = os.path.getsize(dbmod.DATABASE_FILE)

    print("1) Ma'lumot")
    data = disk_report.collect()
    check("disk o'lchami", data["disk"]["total"] > 0 and data["disk"]["free"] > 0)
    check("loyiha papkalari", any(name == "services" for name, _ in data["top"]))
    check("eng kattasi birinchi", [s for _, s in data["top"]] == sorted([s for _, s in data["top"]], reverse=True))
    tables = {t: c for t, c, _ in data["tables"]}
    check("jadvallar sanaldi", tables.get("store_items") == 3 and tables.get("store_orders") == 2, tables)
    store = data["store"]
    check("do'kon raqamlari", (store["items"], store["active"], store["orders"], store["paid_sum"], store["last_sale"])
          == (3, 2, 1, 5000, "2026-09-01"), store)

    print("2) Matn")
    text = disk_report.render(data)
    check("sarlavha", text.startswith("💾 <b>Xotira hisoboti</b>"))
    check("do'kon qatori", "Ishlar: 3 ta (faol 2)" in text and "Sotuvlar: 1 ta, 5 000 so'm, oxirgisi 2026-09-01" in text, text)
    check("Telegram chegarasidan qisqa", len(text) < 4000, len(text))
    check("baza o'zgarmadi", os.path.getsize(dbmod.DATABASE_FILE) == before)

    print("3) Tugma va admin")
    buttons = [b.text for row in get_admin_keyboard().keyboard for b in row]
    check("admin panelda tugma", "💾 Xotira hisoboti" in buttons)
    wait = AsyncMock()
    message = AsyncMock()
    message.from_user.id = 1
    message.answer = AsyncMock(return_value=wait)
    await admin.handle_disk_report(message)
    shown = wait.edit_text.call_args
    check("hisobot ko'rsatildi", shown and "Xotira hisoboti" in shown.args[0] and shown.kwargs.get("parse_mode") == "HTML",
          shown)
    stranger = AsyncMock()
    stranger.from_user.id = 99
    await admin.handle_disk_report(stranger)
    check("begona admin emas", not stranger.answer.called)

    from services import sub_bots
    check("qo'shimcha botda ko'rinmaydi", "💾 Xotira hisoboti" in sub_bots.CENTRAL_ADMIN_BUTTONS)

    print("\nHAMMASI OK" if not FAILS else f"\n{len(FAILS)} ta XATO: {FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
