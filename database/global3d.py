"""«Global 3D» (chet ellik mijozlar) uchun jadvallar.

- `g3d_users` — `/3d` havolasi orqali kirgan akkauntlar (qaysi reklamadan kelgani bilan). Ular o'zbek saytidagi
  majburiy kanal obunasidan ozod, narxlar dollarda ko'rsatiladi.
- `g3d_orders` — to'lovni kutayotgan buyurtma: chek adminga ketgan, admin tasdiqlashi bilan o'zi boshlanadi
  (`start_waiting`, `credit_approved_payment` dan chaqiriladi). Sayt `web_pending` idan farqi: chet el to'lovi
  bir necha soat yurishi mumkin — 3 kun eslab turiladi.
"""
import json
import logging
import time
from typing import Dict, List, Optional

import aiosqlite

from database import database as _db

log = logging.getLogger(__name__)

WAIT_TTL = 3 * 86400
_known: Dict[int, bool] = {}

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS g3d_users (
        telegram_id INTEGER PRIMARY KEY,
        source TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL,
        free_job TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS g3d_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        upload_id TEXT NOT NULL,
        params TEXT NOT NULL,
        price INTEGER NOT NULL,
        usd REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'waiting',
        payment_id INTEGER,
        job_id TEXT,
        created_at REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_g3d_orders_user ON g3d_orders (telegram_id, status)",
    """CREATE TABLE IF NOT EXISTS g3d_uploads (
        id TEXT PRIMARY KEY,
        telegram_id INTEGER NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_g3d_uploads_user ON g3d_uploads (telegram_id, created_at)",
    # Taqdimotni havola orqali ko'rsatish (slides3d.cloud/p/<token>): bitta taqdimotga bitta havola, egasi o'chirib
    # qo'ysa — 404, qayta yoqsa — o'sha havola yana ishlaydi.
    """CREATE TABLE IF NOT EXISTS g3d_shares (
        job_id TEXT PRIMARY KEY,
        token TEXT NOT NULL UNIQUE,
        telegram_id INTEGER NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL
    )""",
)


_ready = {"db": ""}


async def _create(conn) -> None:
    if _ready["db"] == _db.DATABASE_FILE:
        return
    for sql in _SCHEMA:
        await conn.execute(sql)
    for table, column in (("g3d_users", "free_job TEXT NOT NULL DEFAULT ''"),     # birinchi bepul taqdimot
                          # Ko'rish paketi yopiq guruhda (ombor): bo'laklar file_id lari (JSON ro'yxat), qaysi
                          # taqdimot nusxasidan yig'ilgani va hajmi. Serverda nusxa faqat vaqtincha (kesh) turadi.
                          ("g3d_shares", "pkg TEXT NOT NULL DEFAULT ''"),
                          ("g3d_shares", "pkg_source TEXT NOT NULL DEFAULT ''"),
                          ("g3d_shares", "pkg_size INTEGER NOT NULL DEFAULT 0")):
        try:      # eski jadval — ustun keyin qo'shilgan
            await conn.execute(f"ALTER TABLE {table} ADD COLUMN {column}")
        except aiosqlite.OperationalError:
            pass
    _ready["db"] = _db.DATABASE_FILE


# ───────────────────────────────────────────── havola orqali ko'rsatish

async def share_of(job_id: str) -> Optional[Dict]:
    rows = await _rows("SELECT * FROM g3d_shares WHERE job_id = ?", (job_id,))
    return rows[0] if rows else None


async def share_by_token(token: str) -> Optional[Dict]:
    rows = await _rows("SELECT * FROM g3d_shares WHERE token = ?", (token,))
    return rows[0] if rows else None


async def set_share(job_id: str, telegram_id: int, enabled: bool, token: str) -> Dict:
    """Havolani yoqadi/o'chiradi. Birinchi marta yoqilganda `token` saqlanadi, keyin o'sha token qoladi."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("INSERT OR IGNORE INTO g3d_shares (job_id, token, telegram_id, enabled, created_at) "
                           "VALUES (?, ?, ?, ?, ?)", (job_id, token, int(telegram_id), int(bool(enabled)), time.time()))
        await conn.execute("UPDATE g3d_shares SET enabled = ? WHERE job_id = ?", (int(bool(enabled)), job_id))
        await conn.commit()
    return await share_of(job_id)


async def set_package(job_id: str, file_ids: List[str], source: str, size: int) -> None:
    """Ko'rish paketi omborga yuklandi (yoki `file_ids=[]` — paket eskirdi, yangisi yuklanadi)."""
    import json

    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("UPDATE g3d_shares SET pkg = ?, pkg_source = ?, pkg_size = ? WHERE job_id = ?",
                           (json.dumps(list(file_ids)) if file_ids else "", source if file_ids else "",
                            int(size) if file_ids else 0, job_id))
        await conn.commit()


async def shares() -> List[Dict]:
    return await _rows("SELECT * FROM g3d_shares")


async def drop_share(job_id: str) -> None:
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("DELETE FROM g3d_shares WHERE job_id = ?", (job_id,))
        await conn.commit()


# ───────────────────────────────────────────── birinchi taqdimot — bepul (tayyor taqdimotga 3D qo'shish)

async def free_job(telegram_id: int) -> Optional[str]:
    """None — akkaunt belgilanmagan; "" — bepul imkoniyat ishlatilmagan; aks holda — o'sha buyurtma id si."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        async with conn.execute("SELECT free_job FROM g3d_users WHERE telegram_id = ?", (int(telegram_id),)) as cur:
            row = await cur.fetchone()
    return None if row is None else (row[0] or "")


async def claim_free(telegram_id: int, previous: str = "") -> bool:
    """Bepul imkoniyatni band qiladi (bir vaqtda ikki marta ishlatilmasin). `previous` — bajarilmay qolgan avvalgisi."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        cur = await conn.execute("UPDATE g3d_users SET free_job = 'claim' WHERE telegram_id = ? AND free_job = ?",
                                 (int(telegram_id), previous or ""))
        await conn.commit()
        return cur.rowcount > 0


async def set_free_job(telegram_id: int, job_id: str) -> None:
    """Buyurtma id si (yoki "" — bepul imkoniyat qaytarildi)."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("UPDATE g3d_users SET free_job = ? WHERE telegram_id = ?", (job_id or "", int(telegram_id)))
        await conn.commit()


async def mark_user(telegram_id: int, source: str = "") -> bool:
    """Akkauntni «global» deb belgilaydi (birinchi kelgan manbasi saqlanadi). True — yangi belgilandi."""
    source = "".join(ch for ch in str(source or "") if ch.isalnum() or ch in "-_.")[:40]
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        cur = await conn.execute("INSERT OR IGNORE INTO g3d_users (telegram_id, source, created_at) VALUES (?, ?, ?)",
                                 (int(telegram_id), source, time.time()))
        await conn.commit()
        _known[int(telegram_id)] = True
        return cur.rowcount > 0


async def is_user(telegram_id: int) -> bool:
    tid = int(telegram_id)
    if tid in _known:
        return _known[tid]
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        async with conn.execute("SELECT 1 FROM g3d_users WHERE telegram_id = ?", (tid,)) as cur:
            found = await cur.fetchone() is not None
    if len(_known) > 20000:
        _known.clear()
    _known[tid] = found
    return found


async def source_of(telegram_id: int) -> str:
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        async with conn.execute("SELECT source FROM g3d_users WHERE telegram_id = ?", (int(telegram_id),)) as cur:
            row = await cur.fetchone()
    return row[0] if row else ""


async def add_order(telegram_id: int, upload_id: str, params: Dict, price: int, usd: float,
                    payment_id: Optional[int] = None) -> int:
    """Yangi kutayotgan buyurtma (shu yuklamaning avvalgi kutayotgani bekor bo'ladi)."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("UPDATE g3d_orders SET status = 'replaced' WHERE telegram_id = ? AND upload_id = ? "
                           "AND status = 'waiting'", (int(telegram_id), upload_id))
        cur = await conn.execute(
            "INSERT INTO g3d_orders (telegram_id, upload_id, params, price, usd, status, payment_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'waiting', ?, ?)",
            (int(telegram_id), upload_id, json.dumps(params, ensure_ascii=False), int(price), float(usd), payment_id,
             time.time()))
        await conn.commit()
        return int(cur.lastrowid)


async def _rows(sql: str, args=()) -> List[Dict]:
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        conn.row_factory = aiosqlite.Row
        async with conn.execute(sql, args) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        try:
            r["params"] = json.loads(r.get("params") or "{}")
        except ValueError:
            r["params"] = {}
    return rows


async def orders(telegram_id: int, limit: int = 30) -> List[Dict]:
    return await _rows("SELECT * FROM g3d_orders WHERE telegram_id = ? ORDER BY id DESC LIMIT ?",
                       (int(telegram_id), int(limit)))


async def order_for(telegram_id: int, upload_id: str) -> Optional[Dict]:
    rows = await _rows("SELECT * FROM g3d_orders WHERE telegram_id = ? AND upload_id = ? AND status != 'replaced' "
                       "ORDER BY id DESC LIMIT 1", (int(telegram_id), upload_id))
    return rows[0] if rows else None


async def by_payment(payment_id: int) -> Optional[Dict]:
    rows = await _rows("SELECT * FROM g3d_orders WHERE payment_id = ? ORDER BY id DESC LIMIT 1", (int(payment_id),))
    return rows[0] if rows else None


async def set_status(order_id: int, status: str, job_id: Optional[str] = None, only_from: Optional[str] = None) -> bool:
    """Holatni o'zgartiradi. `only_from` — faqat shu holatda bo'lsa (ikki marta boshlanmasin). True — o'zgardi."""
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        sql, args = "UPDATE g3d_orders SET status = ?", [status]
        if job_id is not None:
            sql += ", job_id = ?"
            args.append(job_id)
        sql += " WHERE id = ?"
        args.append(int(order_id))
        if only_from:
            sql += " AND status = ?"
            args.append(only_from)
        cur = await conn.execute(sql, args)
        await conn.commit()
        return cur.rowcount > 0


async def waiting(telegram_id: int) -> List[Dict]:
    rows = await _rows("SELECT * FROM g3d_orders WHERE telegram_id = ? AND status = 'waiting' ORDER BY id",
                       (int(telegram_id),))
    fresh = []
    for row in rows:
        if time.time() - float(row["created_at"]) > WAIT_TTL:
            await set_status(row["id"], "expired", only_from="waiting")
        else:
            fresh.append(row)
    return fresh


async def add_upload(telegram_id: int, upload_id: str, name: str) -> None:
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)
        await conn.execute("INSERT OR IGNORE INTO g3d_uploads (id, telegram_id, name, created_at) VALUES (?, ?, ?, ?)",
                           (upload_id, int(telegram_id), name[:80], time.time()))
        await conn.commit()


async def uploads(telegram_id: int, limit: int = 20) -> List[Dict]:
    return await _rows("SELECT id, telegram_id, name, created_at, '{}' AS params FROM g3d_uploads "
                       "WHERE telegram_id = ? ORDER BY created_at DESC LIMIT ?", (int(telegram_id), int(limit)))


async def uploads_today(telegram_id: int) -> int:
    rows = await _rows("SELECT COUNT(*) AS n, '{}' AS params FROM g3d_uploads WHERE telegram_id = ? AND created_at > ?",
                       (int(telegram_id), time.time() - 86400))
    return int(rows[0]["n"]) if rows else 0


# ───────────────────────────────────────────── admin paneli (/admin2) uchun statistika

async def stats(since: float) -> Dict:
    """`since` dan beri: yangi mijozlar (manbasi bilan), yuklangan fayllar, cheklar va taqdimotlar."""
    out = {"users": 0, "sources": [], "uploads": 0, "receipts": 0, "waiting": 0,
           "upgrade": 0, "new": 0, "free": 0, "done": 0, "failed": 0, "charged": 0}
    async with aiosqlite.connect(_db.DATABASE_FILE) as conn:
        await _create(conn)

        async def one(sql, args=()):
            async with conn.execute(sql, args) as cur:
                row = await cur.fetchone()
            return (row[0] or 0) if row else 0

        out["users"] = await one("SELECT COUNT(*) FROM g3d_users WHERE created_at > ?", (since,))
        async with conn.execute("SELECT COALESCE(NULLIF(source, ''), '—'), COUNT(*) FROM g3d_users WHERE created_at > ? "
                                "GROUP BY 1 ORDER BY 2 DESC LIMIT 6", (since,)) as cur:
            out["sources"] = [(r[0], r[1]) for r in await cur.fetchall()]
        out["uploads"] = await one("SELECT COUNT(*) FROM g3d_uploads WHERE created_at > ?", (since,))
        out["receipts"] = await one("SELECT COUNT(*) FROM g3d_orders WHERE created_at > ?", (since,))
        out["waiting"] = await one("SELECT COUNT(*) FROM g3d_orders WHERE status = 'waiting' AND created_at > ?",
                                   (max(since, time.time() - WAIT_TTL),))
        try:
            async with conn.execute(
                    "SELECT kind, status, charged, params, price FROM web_jobs WHERE kind IN ('global3d', 'global3d_new') "
                    "AND created_at > ?", (since,)) as cur:
                jobs = await cur.fetchall()
        except aiosqlite.OperationalError:          # sayt jadvali hali yaratilmagan
            jobs = []
    for kind, status, charged, params, price in jobs:
        out["upgrade" if kind == "global3d" else "new"] += 1
        if status == "done":
            out["done"] += 1
        elif status == "failed":
            out["failed"] += 1
        try:
            free = bool(json.loads(params or "{}").get("free"))
        except ValueError:
            free = False
        out["free"] += free
        if charged and status != "failed":
            out["charged"] += int(price or 0)     # balansdan yechilgan so'm (qaytarilgani hisobga kirmaydi)
    return out
