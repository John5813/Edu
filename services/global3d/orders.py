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

from . import min_topup_usd, money, new_price_usd, new_price_uzs, price_uzs, price_usd, to_uzs, usd_rate

log = logging.getLogger(__name__)

KIND = "global3d"            # tayyor taqdimotga 3D qo'shish
NEW_KIND = "global3d_new"    # yangi 3D taqdimot yaratish (istalgan tilda)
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
            "language": meta.get("language") or "en", "topic": meta.get("name") or "",
            "free": bool(raw.get("free"))}


def _price(params: Dict) -> int:
    return 0 if params.get("free") else price_uzs(params["slides"])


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


def _new_normalize(raw: Dict) -> Dict:
    import services.global3d as g3d
    from services import author_mark

    upload = str(raw.get("upload") or "")
    meta = g3d.owned(upload, int(raw.get("_telegram_id") or 0)) if raw.get("_telegram_id") is not None else g3d.load(upload)
    if not meta or meta.get("type") != "new":
        raise JobError("Presentation not found. Please start again.", "not_found")
    out = {"upload": upload, "topic": meta["topic"], "language": meta.get("language") or "en",
           "slide_count": int(meta.get("slides") or 8), "preferences": meta.get("preferences") or "",
           "author": author_mark.compose(meta.get("author"), meta.get("group"), meta.get("university")), "title": meta["topic"], "slides": int(meta.get("slides") or 8)}
    if meta.get("models"):
        out["models"] = list(meta["models"])
    from services import web_kinds

    out.update(web_kinds.three_d_look(meta))
    return out


def _new_price(params: Dict) -> int:
    return new_price_uzs()


async def _new_run(params: Dict, report: Report) -> Tuple[str, str]:
    """O'zbek saytidagi «3D taqdimot» bilan bir xil yig'uvchi — faqat til istalgan bo'lishi mumkin (`x-Polish`)."""
    from services import web_kinds

    return await web_kinds._three_d_run(params, report)


register(Kind(key=NEW_KIND, label="Global 3D (yangi)", normalize=_new_normalize, price=_new_price,
              title=lambda p: p["title"], run=_new_run, heavy=True))


def _spec(telegram_id: int, raw: Dict) -> Tuple[str, Dict, int, float]:
    """Buyurtma turi, parametrlari, narxi (so'm) va dollardagi narxi — yuklama turiga qarab."""
    import services.global3d as g3d

    meta = g3d.owned(str(raw.get("upload") or ""), telegram_id) or {}
    if meta.get("type") == "new":
        params = _new_normalize({**raw, "_telegram_id": telegram_id})
        return NEW_KIND, params, new_price_uzs(), new_price_usd()
    params = _normalize({**raw, "_telegram_id": telegram_id})
    return KIND, params, price_uzs(params["slides"]), price_usd(params["slides"])


async def free_status(telegram_id: int) -> Tuple[bool, str]:
    """(birinchi «3D qo'shish» bepulmi, bajarilmay qolgan avvalgi bepul buyurtma id si)."""
    import services.global3d as g3d
    from database import global3d as store
    from database import web_store

    if not g3d.free_first():
        return False, ""
    current = await store.free_job(telegram_id)
    if current is None or current == "":           # hali belgilanmagan akkaunt ham — bepul
        return True, ""
    if current == "claim":
        return False, ""
    job = await web_store.get_job(current)
    if job and job["status"] == "failed":          # bepul buyurtma bajarilmadi — imkoniyat qaytadi
        return True, current
    return False, ""


def topup_uzs(price: int, balance: int) -> int:
    """Kartaga o'tkazma summasi: yetmagan qism, lekin kamida `min_topup_usd` (ortgani balansda qoladi)."""
    return max(price - balance, to_uzs(min_topup_usd()), 1000)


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

    from database import global3d as store

    kind, params, price, usd = _spec(telegram_id, raw)
    if kind == KIND:
        free, previous = await free_status(telegram_id)
        if free:
            await store.mark_user(telegram_id)          # band qilish uchun qator kerak (manba o'zgarmaydi)
        if free and await store.claim_free(telegram_id, previous):
            try:
                job = await web_jobs.submit(telegram_id, kind, {**raw, "free": True})
            except BaseException:
                await store.set_free_job(telegram_id, previous)
                raise
            await store.set_free_job(telegram_id, job["id"])
            remember_job(params["upload"], job["id"])
            return {"job": job, "free": True}
    user = await Database.get_user(telegram_id)
    balance = int(getattr(user, "balance", 0) or 0)
    if balance >= price:
        job = await web_jobs.submit(telegram_id, kind, {**raw})
        remember_job(params["upload"], job["id"])
        return {"job": job}
    pay = topup_uzs(price, balance)
    pay_usd = round(pay / usd_rate(), 2)
    return {"need_payment": True, "usd": money(usd), "pay_usd": money(pay_usd),
            "uzs": price, "pay_uzs": pay, "balance": balance}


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
                kind = NEW_KIND if order["params"].get("kind") == NEW_KIND else KIND
                params = {k: v for k, v in order["params"].items() if k != "kind"}
                job = await web_jobs.submit(telegram_id, kind, params)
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
    from services.receipts import accept, once

    if accept.problem(filename, mime, len(data)):
        raise ValueError("Please upload the receipt as an image (JPG, PNG) or PDF, up to 5 MB.")
    if not data:
        raise ValueError("The receipt file is empty.")
    kind, params, price, usd = _spec(telegram_id, raw)
    user = await Database.get_user(telegram_id)
    if not user:
        raise ValueError("Please sign in again.")
    seen = await once.find(telegram_id, data)
    if seen:
        return {"status": "duplicate", "payment_status": seen["status"]}
    balance = int(user.balance or 0)
    amount = topup_uzs(price, balance)
    payment_id = await Database.create_payment(user.id, amount, "", "web")
    await once.remember(telegram_id, data, "", payment_id)
    order_id = await store.add_order(telegram_id, params["upload"],
                                     {**{k: v for k, v in raw.items() if not k.startswith("_")}, "kind": kind},
                                     price, usd, payment_id)
    meta = g3d.load(params["upload"]) or {}
    who = await web_accounts.admin_label(user)
    source = await store.source_of(telegram_id)
    what = (f"🆕 Yangi taqdimot: «{meta.get('name', '')}» — {params['slides']} slayd, til: {params['language']}"
            if kind == NEW_KIND else
            f"📄 {meta.get('name', '')} — {params['slides']} slayd, 3D: {sum(1 for v in params['picks'].values() if v)} ta")
    text = (f"🌍 Global 3D — chet ellik mijoz (sayt)\n👤 {who}\n{what}\n"
            f"💵 Narx ${money(usd)}; o'tkazma ${money(round(amount / usd_rate(), 2))} ≈ {amount:,} so'm "
            f"(kurs {usd_rate():,}; ortgani balansda qoladi)\n".replace(",", " ")
            + (f"📣 Manba: {source}\n" if source else "")
            + f"📅 To'lov ID: {payment_id}\n\n⬆️ Chekni tekshiring: pul Visa yoki Humo kartaga tushgan bo'lishi kerak "
              "(xorijiy o'tkazmada komissiya sababli summa biroz kam tushishi tabiiy). Tasdiqlasangiz taqdimot o'zi yig'iladi.")
    if not await _to_admins(bot, telegram_id, payment_id, text, data, filename, mime):
        await store.set_status(order_id, "failed")
        raise RuntimeError("We could not deliver your receipt right now. Please try again in a few minutes.")
    return {"status": "review", "order": order_id, "payment": payment_id}


async def _to_admins(bot, telegram_id: int, payment_id: int, text: str, data: bytes, filename: str, mime: str) -> bool:
    """Chek nusxasi va tasdiqlash tugmalari har adminga. Qaytaradi: kamida bittasiga yetib bordimi."""
    import config
    from bot.keyboards import get_payment_review_keyboard
    from database.database import Database
    from services import admin_bot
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
    return sent_any


async def submit_topup(bot, telegram_id: int, usd: float, data: bytes, filename: str, mime: str) -> Dict:
    """Buyurtmasiz balans to'ldirish (sayt «Billing» sahifasi): chek adminga boradi, tasdiqlansa summa balansga
    tushadi. usd — mijoz o'tkazgan summa (kamida `min_topup_usd`). Qaytadi: {status, payment}."""
    from database import global3d as store
    from database import web_accounts
    from database.database import Database
    from services.receipts import accept, once

    if accept.problem(filename, mime, len(data)):
        raise ValueError("Please upload the receipt as an image (JPG, PNG) or PDF, up to 5 MB.")
    if not data:
        raise ValueError("The receipt file is empty.")
    try:
        usd = round(float(usd), 2)
    except (TypeError, ValueError):
        raise ValueError("Please enter the amount you transferred.") from None
    if not min_topup_usd() <= usd <= 1000:
        raise ValueError(f"The amount must be from ${money(min_topup_usd())} to $1000.")
    user = await Database.get_user(telegram_id)
    if not user:
        raise ValueError("Please sign in again.")
    seen = await once.find(telegram_id, data)
    if seen:
        return {"status": "duplicate", "payment_status": seen["status"]}
    amount = to_uzs(usd)
    payment_id = await Database.create_payment(user.id, amount, "", "web")
    await once.remember(telegram_id, data, "", payment_id)
    who = await web_accounts.admin_label(user)
    source = await store.source_of(telegram_id)
    text = (f"🌍 Global 3D — chet ellik mijoz (sayt)\n👤 {who}\n💳 Balansni to'ldirish (buyurtmasiz)\n"
            f"💵 ${money(usd)} ≈ {amount:,} so'm (kurs {usd_rate():,})\n".replace(",", " ")
            + (f"📣 Manba: {source}\n" if source else "")
            + f"📅 To'lov ID: {payment_id}\n\n⬆️ Chekni tekshiring: pul Visa yoki Humo kartaga tushgan bo'lishi kerak. "
              "Tasdiqlasangiz summa mijoz balansiga tushadi.")
    if not await _to_admins(bot, telegram_id, payment_id, text, data, filename, mime):
        raise RuntimeError("We could not deliver your receipt right now. Please try again in a few minutes.")
    return {"status": "review", "payment": payment_id}
