"""3D Slides: har qanday taqdimot faylini qabul qilish.

Mijozlar faqat toza .pptx tashlamaydi: eski .ppt, LibreOffice .odp, Keynote, Canva/Gamma PDF, buzilganroq .pptx,
faqat rasmlardan iborat taqdimot, slayd rasmlari (zip), HTML taqdimot (reveal.js, Gamma eksporti). Fayl turi
kengaytmadan emas, ichidagi baytlardan aniqlanadi va hammasi bitta .pptx ga keltiriladi:

- ``pptx``     — o'zi .pptx (yoki .pptm/.ppsx/.potx: turi to'g'rilanadi) va python-pptx bilan ochiladi;
- ``repaired`` — .pptx ochilmadi: LibreOffice qayta saqlab tikladi (matn tahrirlanadigan bo'lib qoladi);
- ``converted``— .ppt/.odp/.key LibreOffice orqali .pptx ga o'girildi (matn tahrirlanadigan);
- ``image``    — PDF, rasmlar, HTML yoki tiklab bo'lmagan fayl: har sahifa rasm bo'lib slaydga qo'yiladi
                 ("rasm rejimi": 3D modellar aylanadi va Morph ishlaydi, lekin slayd matni tahrirlanmaydi).

Rasm rejimida slayd matni AI ko'zi (vision) bilan o'qiladi — mavzu va 3D model tanlovi shunga tayanadi.
"""
import io
import logging
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

log = logging.getLogger(__name__)

SLIDE_W_IN = 13.333            # rasm rejimidagi slayd eni (16:9 da bo'yi 7.5)
PAGE_PX = 1600                 # PDF/HTML sahifasi shu enlikda rasmga olinadi
OFFICE_TIMEOUT = 240


class IntakeError(ValueError):
    """Mijozga ko'rsatiladigan tushunarli sabab (inglizcha — sayt tarjima qiladi kod bo'yicha)."""

    def __init__(self, message: str, code: str = "format"):
        super().__init__(message)
        self.code = code


@dataclass
class Intake:
    pptx: bytes
    mode: str                  # pptx | repaired | converted | image
    kind: str                  # pptx | ppt | odp | key | pdf | images | html
    pages: List[str] = field(default_factory=list)   # rasm rejimida: sahifa rasmlari (tahlil uchun)


# ───────────────────────────────────────────────────────────── turini aniqlash

_PPTX_TYPES = (b"presentationml.slideshow.main+xml", b"presentationml.template.main+xml",
               b"presentation.macroEnabled.main+xml", b"slideshow.macroEnabled.main+xml",
               b"template.macroEnabled.main+xml")
_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def sniff(data: bytes, filename: str = "") -> str:
    head = data[:2048]
    lower = (filename or "").lower()
    if head.startswith(b"%PDF") or b"%PDF-" in head[:1024]:
        return "pdf"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "ppt"
    if head[:4] in (b"\x89PNG", ) or head[:3] == b"\xff\xd8\xff" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP") \
            or head[:6] in (b"GIF87a", b"GIF89a"):
        return "image"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = zf.namelist()
                mimetype = zf.read("mimetype")[:120] if "mimetype" in names else b""
        except (zipfile.BadZipFile, OSError, KeyError):
            return "broken_pptx" if lower.endswith((".pptx", ".pptm", ".ppsx", ".potx")) else "unknown"
        if "ppt/presentation.xml" in names:
            return "pptx"
        if b"opendocument.presentation" in mimetype or "content.xml" in names and lower.endswith(".odp"):
            return "odp"
        if any(n.startswith("Index/") and n.endswith(".iwa") for n in names) or lower.endswith(".key"):
            return "key"
        if [n for n in names if n.lower().endswith(_IMAGE_EXT) and not n.startswith("__MACOSX")]:
            return "images"
        return "broken_pptx" if lower.endswith((".pptx", ".pptm", ".ppsx", ".potx")) else "unknown"
    text = head.lstrip().lower()
    if text.startswith((b"<!doctype html", b"<html", b"<head", b"<?xml")) or b"<html" in text[:600]:
        return "html"
    return "unknown"                # .pptx deb nomlangan, lekin zip emas — PowerPoint fayli emas


# ───────────────────────────────────────────────────────────── yordamchilar

def _fix_content_type(data: bytes) -> bytes:
    """.pptm/.ppsx/.potx: asosiy qism turi .pptx niki qilinadi (python-pptx boshqasini ochmaydi), makros olib tashlanadi."""
    src = zipfile.ZipFile(io.BytesIO(data))
    ctypes = src.read("[Content_Types].xml")
    if not any(t in ctypes for t in _PPTX_TYPES):
        return data
    for t in _PPTX_TYPES:
        ctypes = ctypes.replace(t, b"presentationml.presentation.main+xml")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            if item.filename == "[Content_Types].xml":
                dst.writestr(item, ctypes)
            elif "vbaProject" in item.filename:
                continue
            else:
                dst.writestr(item, src.read(item.filename))
    return out.getvalue()


def opens(data: bytes) -> Optional[int]:
    """python-pptx bilan to'liq o'qiladimi (slaydlar va shakllar). Qaytaradi: slaydlar soni yoki None."""
    try:
        from pptx import Presentation

        from .slides import read

        prs = Presentation(io.BytesIO(data))
        read(prs)
        return len(prs.slides)
    except Exception as exc:                                # noqa: BLE001
        log.info("Intake: python-pptx ochmadi: %s", exc)
        return None


def _office(src: str, target: str, work: str) -> Optional[str]:
    """LibreOffice bilan o'girish (pptx yoki pdf). Qaytaradi: natija fayl yo'li yoki None."""
    from services import heavy_gate

    out = os.path.join(work, "out_" + target)
    os.makedirs(out, exist_ok=True)
    filt = {"pptx": "pptx:Impress MS PowerPoint 2007 XML", "pdf": "pdf"}[target]
    try:
        with heavy_gate.slot("LibreOffice (fayl qabul qilish)", heavy_gate.OFFICE_MB):
            subprocess.run(["soffice", f"-env:UserInstallation=file://{work}/profile", "--headless", "--convert-to",
                            filt, "--outdir", out, src], check=True, capture_output=True, timeout=OFFICE_TIMEOUT)
    except Exception as exc:                                # noqa: BLE001
        log.info("Intake: LibreOffice %s ga o'girmadi: %s", target, exc)
        return None
    found = [f for f in os.listdir(out) if f.lower().endswith("." + target)]
    return os.path.join(out, found[0]) if found else None


def _pdf_pages(pdf_path: str, work: str, limit: int) -> List[str]:
    import pymupdf

    paths = []
    with pymupdf.open(pdf_path) as doc:
        if doc.page_count < 1:
            raise IntakeError("The PDF has no pages.", "empty")
        if doc.page_count > limit:
            raise IntakeError(f"Up to {limit} slides per presentation, please.", "too_many")
        for number, page in enumerate(doc, 1):
            zoom = PAGE_PX / max(page.rect.width, 1)
            path = os.path.join(work, f"page{number:03d}.png")
            page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(path)
            paths.append(path)
    return paths


def _image_files(data: bytes, kind: str, work: str, limit: int) -> List[str]:
    from PIL import Image

    blobs: List[Tuple[str, bytes]] = []
    if kind == "image":
        blobs.append(("slide", data))
    else:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = sorted((n for n in zf.namelist() if n.lower().endswith(_IMAGE_EXT) and not n.startswith("__MACOSX")),
                           key=lambda n: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", n)])
            if len(names) > limit:
                raise IntakeError(f"Up to {limit} slides per presentation, please.", "too_many")
            blobs = [(n, zf.read(n)) for n in names]
    paths = []
    for k, (_, blob) in enumerate(blobs, 1):
        try:
            with Image.open(io.BytesIO(blob)) as im:
                im = im.convert("RGB")
                if im.width > PAGE_PX:
                    im = im.resize((PAGE_PX, int(im.height * PAGE_PX / im.width)), Image.LANCZOS)
                path = os.path.join(work, f"page{k:03d}.png")
                im.save(path, "PNG")
                paths.append(path)
        except Exception:                                   # noqa: BLE001 — buzuq rasm: o'tkazib yuboriladi
            continue
    if not paths:
        raise IntakeError("We could not read any slide images in this file.", "format")
    return paths


_HTML_JS = """() => {
  const reveal = window.Reveal && document.querySelector('.reveal .slides');
  if (reveal) return {reveal: true, total: Reveal.getTotalSlides ? Reveal.getTotalSlides() : 0};
  return {reveal: false, height: document.documentElement.scrollHeight};
}"""


def _html_pages(data: bytes, work: str, limit: int) -> List[str]:
    """HTML taqdimotni brauzerda ochib, har slaydni rasmga oladi. Tarmoq yopiq (faqat faylning o'zi)."""
    from playwright.sync_api import sync_playwright

    from services import heavy_gate
    from services.premium_presentation.html_render import _LAUNCH_ARGS, _executable

    src = os.path.join(work, "deck.html")
    with open(src, "wb") as fh:
        fh.write(data)
    paths: List[str] = []
    width, height = PAGE_PX, int(PAGE_PX * 9 / 16)
    with heavy_gate.slot("Brauzer (HTML taqdimot)", heavy_gate.BROWSER_MB), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=_executable() or None, args=list(_LAUNCH_ARGS))
        try:
            page = browser.new_page(viewport={"width": width, "height": height})
            # Xavfsizlik: mijoz HTML'i serverdan tashqariga yoki ichki tarmoqqa so'rov yubora olmaydi.
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(("file://", "data:"))
                       else route.abort())
            page.goto("file://" + src, wait_until="load", timeout=30000)
            page.wait_for_timeout(800)
            info = page.evaluate(_HTML_JS)
            if info.get("reveal") and info.get("total"):
                for k in range(min(int(info["total"]), limit)):
                    page.evaluate(f"() => Reveal.slide({k})" if k == 0 else "() => Reveal.next()")
                    page.wait_for_timeout(350)
                    path = os.path.join(work, f"page{k + 1:03d}.png")
                    page.screenshot(path=path)
                    paths.append(path)
            else:
                total = max(1, min(limit, -(-int(info.get("height") or height) // height)))
                for k in range(total):
                    page.evaluate(f"() => window.scrollTo(0, {k * height})")
                    page.wait_for_timeout(200)
                    path = os.path.join(work, f"page{k + 1:03d}.png")
                    page.screenshot(path=path)
                    paths.append(path)
        finally:
            browser.close()
    if not paths:
        raise IntakeError("We could not open this HTML presentation.", "format")
    return paths


def image_deck(pages: List[str]) -> bytes:
    """Har sahifa rasmi — alohida slayd, butun slaydni qoplaydi. Slayd o'lchami birinchi sahifaga qarab."""
    from PIL import Image
    from pptx import Presentation
    from pptx.util import Emu, Inches

    with Image.open(pages[0]) as im:
        ratio = im.height / max(1, im.width)
    ratio = min(max(ratio, 0.4), 1.8)
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Emu(int(Inches(SLIDE_W_IN) * ratio))
    blank = prs.slide_layouts[6]
    for path in pages:
        slide = prs.slides.add_slide(blank)
        with Image.open(path) as im:
            r = im.height / max(1, im.width)
        w, h = prs.slide_width, prs.slide_height
        if abs(r - ratio) < 0.02:
            slide.shapes.add_picture(path, 0, 0, w, h)
        else:                                               # boshqa o'lchamdagi sahifa: markazga, nisbati saqlanadi
            pw = min(w, int(h / r))
            ph = int(pw * r)
            slide.shapes.add_picture(path, int((w - pw) / 2), int((h - ph) / 2), pw, ph)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


# ───────────────────────────────────────────────────────────── asosiy

def normalize(data: bytes, filename: str, work: str, limit: int = 60) -> Intake:
    """Istalgan taqdimot fayli → .pptx. `IntakeError` — mijozga ko'rsatiladigan sabab."""
    if not data:
        raise IntakeError("The file is empty.", "empty")
    kind = sniff(data, filename)
    src = os.path.join(work, "input")
    if kind == "pptx":
        fixed = _fix_content_type(data)
        if opens(fixed):
            return Intake(fixed, "pptx", "pptx")
        kind = "broken_pptx"
        data = fixed
    if kind in ("broken_pptx", "ppt", "odp", "key"):
        ext = {"broken_pptx": ".pptx", "ppt": ".ppt", "odp": ".odp", "key": ".key"}[kind]
        with open(src + ext, "wb") as fh:
            fh.write(data)
        out = _office(src + ext, "pptx", work)
        if out:
            with open(out, "rb") as fh:
                converted = fh.read()
            if opens(converted):
                return Intake(converted, "repaired" if kind == "broken_pptx" else "converted",
                              "pptx" if kind == "broken_pptx" else kind)
        pdf = _office(src + ext, "pdf", work)          # o'girib bo'lmadi — hech bo'lmasa sahifalar rasm bo'lib
        if not pdf:
            if kind == "key":
                raise IntakeError("We could not open this Keynote file. In Keynote: File → Export To → PowerPoint, "
                                  "then upload the .pptx.", "format")
            raise IntakeError("This file is damaged and we could not open it. Please save or export it again "
                              "as .pptx or PDF.", "format")
        pages = _pdf_pages(pdf, work, limit)
        return Intake(image_deck(pages), "image", "pptx" if kind == "broken_pptx" else kind, pages)
    if kind == "pdf":
        with open(src + ".pdf", "wb") as fh:
            fh.write(data)
        try:
            pages = _pdf_pages(src + ".pdf", work, limit)
        except IntakeError:
            raise
        except Exception as exc:                            # noqa: BLE001
            log.info("Intake: PDF ochilmadi: %s", exc)
            raise IntakeError("We could not open this PDF (it may be damaged or password-protected).", "format")
        return Intake(image_deck(pages), "image", "pdf", pages)
    if kind in ("image", "images"):
        pages = _image_files(data, kind, work, limit)
        return Intake(image_deck(pages), "image", "images", pages)
    if kind == "html":
        try:
            pages = _html_pages(data, work, limit)
        except IntakeError:
            raise
        except Exception as exc:                            # noqa: BLE001
            log.warning("Intake: HTML ochilmadi: %s", exc)
            raise IntakeError("We could not open this HTML presentation. Please export it as PDF or .pptx.", "format")
        return Intake(image_deck(pages), "image", "html", pages)
    raise IntakeError("We can't read this file type. Upload a presentation: .pptx, .ppt, .odp, .key, PDF, "
                      "slide images or HTML.", "format")


# ───────────────────────────────────────────────────────────── rasm rejimi: slayd matnini AI ko'zi bilan o'qish

VISION_PROMPT = """You see {n} presentation slide image(s), in order. For each slide return its title and its visible
text (main points, short), exactly as written in the slide's language. Ignore page numbers and logos.
Return ONLY JSON: {{"slides": [{{"title": "...", "text": "..."}}]}} with exactly {n} items."""


def read_slides(pages: List[str], batch: int = 4) -> List[dict]:
    """Rasm sahifalaridagi sarlavha va matn. Xato bo'lsa — bo'sh (tahlil baribir davom etadi)."""
    import base64
    import json

    from PIL import Image

    from services.premium_presentation import llm_client

    out: List[dict] = []
    for start in range(0, len(pages), batch):
        group = pages[start:start + batch]
        content = [{"type": "text", "text": VISION_PROMPT.format(n=len(group))}]
        for path in group:
            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((1280, 1280))
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=80)
            content.append({"type": "image_url", "image_url": {
                "url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}})
        items: List[dict] = []
        try:
            data = llm_client._request("ocr", {"temperature": 0.0, "max_tokens": 600 * len(group),
                                               "messages": [{"role": "user", "content": content}]}, timeout=150)
            raw = llm_client._content(data) or ""
            raw = raw[raw.find("{"):raw.rfind("}") + 1]
            items = list((json.loads(raw) or {}).get("slides") or [])
        except Exception as exc:                            # noqa: BLE001
            log.warning("Intake: slayd rasmlari o'qilmadi: %s", exc)
        for k in range(len(group)):
            item = items[k] if k < len(items) and isinstance(items[k], dict) else {}
            out.append({"title": str(item.get("title") or "")[:160], "text": str(item.get("text") or "")[:1500]})
    return out


def workdir() -> str:
    return tempfile.mkdtemp(prefix="g3d_in_")


def cleanup(work: str) -> None:
    shutil.rmtree(work, ignore_errors=True)
