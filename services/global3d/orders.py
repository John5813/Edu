"""«Global 3D» buyurtmasi: web_jobs xizmati (`global3d`), to'lov cheki → admin → buyurtma o'zi boshlanadi.

Narx dollarda ko'rsatiladi, ichkarida so'mga o'giriladi (balans va to'lovlar jadvali so'mda). Chet el cheklari
har xil (Visa Direct, Paysend, rus va qozoq banklari) — AI tekshiruvisiz to'g'ridan-to'g'ri adminga boradi.
Admin «✅ Tasdiqlash» ni bosganda pul balansga tushadi va `start_waiting` buyurtmani boshlaydi.
"""
import asyncio
import logging
import os
import re
import tempfile
from typing import Dict, Optional, Tuple

from services import web_jobs
from services.web_jobs import JobError, Kind, Report, register

from . import price_uzs, price_usd, usd_rate

log = logging.getLogger(__name__)

KIND = "global3d"
_MID = re.compile(r"^[\w\-]{6,64}$")


def _normalize(raw: Dict) -> Dict:
    import services.global3d as g3d

    upload = str(raw.get("upload") or "")
    meta = g3d.owned(upload, int(raw.get("_telegram_id") or 0)) if raw.get("_telegram_id") is not None else g3d.load(upload)
    if not meta:
        raise JobError("Presentation not found. Please upload it again.", "not_found")
    if meta.get("status") != "ready":
        raise JobError("The presentation is still being analysed.", "not_ready")
    rows = {int(r["n"]): r for r in meta.get("rows") or []}
    allowed = set(meta.get("pool") or [])
    for r in rows.values():
        allowed.update(r.get("alt") or [])
    picks: Dict[str, Optional[str]] = {}
    given = raw.get("picks") if isinstance(raw.get("picks"), dict) else None
    for n, row in rows.items():
        mid = row.get("model")
        if given is not None and str(n) in given:
            value = given.get(str(n))
            mid = value if (value and _MID.match(str(value)) and value in allowed) else None
        if row["spot"]["mode"] == "skip":
            mid = None
        picks[str(n)] = mid
    if not any(picks.values()):
        raise JobError("Choose at least one slide for a 3D model.", "empty")
    return {"upload": upload, "picks": picks, "labels": bool(raw.get("labels", True)),
            "title": meta.get("name") or "Presentation", "slides": int(meta.get("slides") or len(rows)),
            "language": meta.get("language") or "en", "topic": meta.get("name") or ""}


def _price(params: Dict) -> int:
    return price_uzs(params["slides"])


async def _run(params: Dict, report: Report) -> Tuple[str, str]:
    import services.global3d as g3d

    upload = params["upload"]
    job_id = params.get("_job_id") or ""
    report("images", 10)
    web_jobs.note(job_id, slides=params["slides"])
    picks = {int(n): mid for n, mid in params["picks"].items()}
    fd, out = tempfile.mkstemp(suffix=".pptx", prefix="g3d_")
    os.close(fd)
    path = await asyncio.to_thread(g3d.build_sync, upload, picks, bool(params.get("labels", True)), out_path=out)
    report("render", 85)
    if job_id:
        try:
            pages = await asyncio.to_thread(g3d.render_after, upload, path, job_id)
            g3d.update(upload, last_job=job_id, after_pages={**(g3d.load(upload) or {}).get("after_pages", {}), job_id: pages})
        except Exception as exc:                            # noqa: BLE001
            log.warning("Global 3D: tayyor sahifalar chizilmadi (%s): %s", job_id, exc)
    name = re.sub(r"\s+", "_", params.get("title") or "Presentation")[:60]
    return path, f"{name}_3D.pptx"


register(Kind(key=KIND, label="Global 3D", normalize=_normalize, price=_price, title=lambda p: p["title"],
              run=_run, heavy=True))


# ─────────────────────────────────────────────────────────────── buyurtma

def remember_job(upload_id: str, job_id: str) -> None:
    import services.global3d as g3d

    try:
        meta = g3d.load(upload_id) or {}
        g3d.update(upload_id, jobs=(list(meta.get("jobs") or []) + [job_id])[-10:])
    except Exception as exc:                                # noqa: BLE001
        log.warning("Global 3D: buyurtma yuklamaga yozilmadi (%s): %s", upload_id, exc)


async def place(telegram_id: int, raw: Dict) -> Dict:
    """Balans yetsa — darhol boshlanadi ({job}); yetmasa — to'lov kerak ({need_payment, usd, uzs})."""
    from database.database import Database

    params = _normalize({**raw, "_telegram_id": telegram_id})
    price = _price(params)
    user = await Database.get_user(telegram_id)
    balance = int(getattr(user, "balance", 0) or 0)
    if balance >= price:
        job = await web_jobs.submit(telegram_id, KIND, {**raw})
        remember_job(params["upload"], job["id"])
        return {"job": job}
    return {"need_payment": True, "usd": price_usd(params["slides"]), "uzs": price, "balance": balance}


async def start_waiting(telegram_id: int) -> int:
    """To'lov tasdiqlangach chaqiriladi: kutayotgan buyurtmalar (balans yetganlari) boshlanadi. Xato ko'tarmaydi."""
    from database import global3d as store
    from database.database import Database

    started = 0
    try:
        for order in await store.waiting(telegram_id):
            user = await Database.get_user(telegram_id)
            if int(getattr(user, "balance", 0) or 0) < int(order["price"]):
                continue
            if not await store.set_status(order["id"], "starting", only_from="waiting"):
                continue
            try:
                job = await web_jobs.submit(telegram_id, KIND, dict(order["params"]))
            except JobError as exc:
                log.warning("Global 3D buyurtmasi boshlanmadi (%s): %s", telegram_id, exc)
                await store.set_status(order["id"], "failed")
                continue
            await store.set_status(order["id"], "started", job_id=job["id"])
            remember_job(order["upload_id"], job["id"])
            started += 1
            log.info("Global 3D: to'lov tasdiqlandi — buyurtma boshlandi %s", job["id"])
    except Exception as exc:                                # noqa: BLE001
        log.warning("Global 3D: kutayotgan buyurtmalarni boshlab bo'lmadi (%s): %s", telegram_id, exc)
    return started


async def submit_receipt(bot, telegram_id: int, raw: Dict, data: bytes, filename: str, mime: str) -> Dict:
    """Chek: adminga (AI siz) yuboriladi, buyurtma kutishga qo'yiladi. Qaytadi: {status, order, payment}."""
    import services.global3d as g3d
    from database import global3d as store
    from database import web_accounts
    from database.database import Database
    from services import admin_bot
    from services.receipts import accept, once

    import config
    from bot.keyboards import get_payment_review_keyboard

    if accept.problem(filename, mime, len(data)):
        raise ValueError("Please upload the receipt as an image (JPG, PNG) or PDF, up to 5 MB.")
    if not data:
        raise ValueError("The receipt file is empty.")
    params = _normalize({**raw, "_telegram_id": telegram_id})
    user = await Database.get_user(telegram_id)
    if not user:
        raise ValueError("Please sign in again.")
    seen = await once.find(telegram_id, data)
    if seen:
        return {"status": "duplicate", "payment_status": seen["status"]}
    price = _price(params)
    usd = price_usd(params["slides"])
    balance = int(user.balance or 0)
    amount = max(price - balance, 1000)
    payment_id = await Database.create_payment(user.id, amount, "", "web")
    await once.remember(telegram_id, data, "", payment_id)
    order_id = await store.add_order(telegram_id, params["upload"], {k: v for k, v in raw.items() if not k.startswith("_")},
                                     price, usd, payment_id)
    meta = g3d.load(params["upload"]) or {}
    who = await web_accounts.admin_label(user)
    source = await store.source_of(telegram_id)
    text = (f"🌍 Global 3D — chet ellik mijoz (sayt)\n👤 {who}\n"
            f"📄 {meta.get('name', '')} — {params['slides']} slayd, 3D: {sum(1 for v in params['picks'].values() if v)} ta\n"
            f"💵 ${usd} ≈ {amount:,} so'm (kurs {usd_rate():,})\n".replace(",", " ")
            + (f"📣 Manba: {source}\n" if source else "")
            + f"📅 To'lov ID: {payment_id}\n\n⬆️ Chekni tekshiring: pul Visa yoki Humo kartaga tushgan bo'lishi kerak "
              "(xorijiy o'tkazmada komissiya sababli summa biroz kam tushishi tabiiy). Tasdiqlasangiz taqdimot o'zi yig'iladi.")
    from services.receipts.web import WebMessage
    web = WebMessage(bot, telegram_id, data, filename, mime)
    admins = admin_bot.for_admins(bot)
    sent_any = False
    for admin_id in config.ADMIN_IDS:
        try:
            file_id = await web.send_copy(admins, admin_id)
            if file_id:
                await Database.set_payment_screenshot(payment_id, file_id)
            sent = await admins.send_message(admin_id, text, reply_markup=get_payment_review_keyboard(payment_id))
            await Database.add_payment_admin_message(payment_id, sent.chat.id, sent.message_id, text=text)
            sent_any = True
        except Exception as exc:                            # noqa: BLE001
            log.error("Global 3D: admin %s ga chek yuborilmadi: %s", admin_id, exc)
    if not sent_any:
        await store.set_status(order_id, "failed")
        raise RuntimeError("We could not deliver your receipt right now. Please try again in a few minutes.")
    return {"status": "review", "order": order_id, "payment": payment_id}
