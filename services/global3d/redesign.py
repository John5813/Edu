"""«AI dizayner»: mijozning tayyor slaydi 3D model uchun qaytadan joylashtiriladi.

Qoidasi: so'zlar o'zgarmaydi. AI matn yozmaydi — faqat slayd rasmiga qarab har bo'lakning vazifasini aytadi
(sarlavha, matn, pastki yozuv, saqlanadigan foto) va maket tanlaydi. Joylashuvni kod hisoblaydi:

  - `split`        — bir tomonda matn ustuni, boshqa tomonda katta 3D model;
  - `photo_split`  — chetda balandligi bo'ylab foto, o'rtada matn, boshqa tomonda 3D model;
  - `keep`         — slayd dizayni tegilmaydi (jadval, diagramma, sxema...) — eski usul: bo'sh joyga 3D.

Matn ustuniga sig'masa shrift bir xil nisbatda kichrayadi (`MIN_FONT_PT` dan pastga tushmaydi), baribir sig'masa —
`keep`. Matn yangi joyda foni bilan qo'shilib ketsa (kontrast past) — rangi o'qiladiganiga almashtiriladi.
Har slayd uchun bitta AI so'rovi; qayta urinish yo'q (kredit tejaladi).
"""
import base64
import copy
import io
import json
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from lxml import etree
from pptx.oxml.ns import qn

from . import slides as sl

log = logging.getLogger(__name__)

EMU = 914400
LAYOUTS = ("split", "photo_split", "keep")
MODEL_SHARE = 0.47          # 3D model hududi — slayd enining shuncha qismi
PHOTO_SHARE = 0.25          # photo_split: chetdagi foto ustuni
MIN_FONT_PT = 10.0          # 13.33" slayd uchun; kattaroq slaydda proporsional
TITLE_CAP = 0.085           # sarlavha shrifti slayd balandligining shu qismidan oshmaydi
_FONT_DIR = "/usr/share/fonts/opentype/inter"


@dataclass
class El:
    n: int                   # AI uchun raqam (1 dan)
    shape: object
    kind: str                # text | picture | background | panel | decor | line | table | chart | group
    x: float
    y: float
    w: float
    h: float
    text: str = ""
    pt: float = 0.0
    has_text: bool = False


@dataclass
class Plan:
    layout: str = "keep"
    side: str = "right"                      # 3D model qaysi tomonda
    title: Optional[int] = None
    content: List[int] = field(default_factory=list)
    footer: List[int] = field(default_factory=list)
    photo: Optional[int] = None
    accent: str = ""
    why: str = ""

    def as_dict(self) -> Dict:
        return dict(self.__dict__)

    @classmethod
    def of(cls, d: Optional[Dict]) -> "Plan":
        p = cls()
        for k, v in (d or {}).items():
            if hasattr(p, k):
                setattr(p, k, v)
        return p


# ─────────────────────────────────────────────────────────── slayd bo'laklari

def _box(shape) -> Optional[Tuple[float, float, float, float]]:
    try:
        x, y, w, h = shape.left, shape.top, shape.width, shape.height
    except Exception:                                       # noqa: BLE001
        return None
    if x is None or w is None:
        return None
    return x / EMU, y / EMU, w / EMU, h / EMU


def _max_pt(shape) -> float:
    if etree.QName(shape._element).localname == "grpSp":
        return max((_max_pt(c) for c in shape.shapes), default=0.0)
    return max((size for _, size, _ in sl.run_sizes(shape)), default=0.0)


def elements(slide, W: float, H: float) -> List[El]:
    out: List[El] = []
    for shape in slide.shapes:
        box = _box(shape)
        if not box or box[2] <= 0 or box[3] <= 0:
            continue
        x, y, w, h = box
        cx0, cy0, cx1, cy1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if cx1 <= cx0 or cy1 <= cy0:
            continue                                        # slayddan tashqarida
        area = (cx1 - cx0) * (cy1 - cy0)
        kind = sl._kind(shape)
        text = sl._clean(sl._shape_text(shape))
        tag = etree.QName(shape._element).localname
        if kind in ("picture", "shape", "group") and not text and area >= sl.BACKGROUND_SHARE * W * H:
            kind = "background"
        elif kind == "group":
            kind = "group" if text else ("panel" if area >= 0.04 * W * H else "decor")
        elif kind == "shape":
            if tag == "cxnSp" or min(w, h) < 0.04:
                kind = "line"
            else:
                kind = "panel" if area >= 0.04 * W * H else "decor"
        out.append(El(len(out) + 1, shape, kind, x, y, w, h, text, _max_pt(shape) if text else 0.0, bool(text)))
    return out


# ────────────────────────────────────────────────────────────────── AI so'rovi

PROMPT = """You are an art director redesigning ONE slide of a student's presentation so a large rotating 3D model
("{model}") fits beside the content. The deck topic: {topic}.

The image shows the slide; numbered boxes mark its elements. Elements:
{items}

You may NOT change any words. You only decide each element's role. Return JSON only:
{{"layout": "split" | "photo_split" | "keep",
  "side": "right" | "left",            // where the 3D model goes
  "title": <number or null>,           // the slide heading
  "content": [numbers],                // other text in reading order (all text that is not title/footer)
  "footer": [numbers],                 // tiny marginal text: page numbers, running labels, logos text
  "photo": <number or null>,           // photo_split only: the ONE most meaningful photo to keep
  "accent": "#RRGGBB",                 // main accent colour of this design
  "why": "<10 words>"}}

Rules:
- "split": text column + big 3D model. Decorative photos are removed. Best for most slides.
- "photo_split": like split but one meaningful photo stays as a tall strip at the edge. Use when a photo clearly
  illustrates the slide (a place, a person, food, an object) and the slide has little text (<= 4 text elements).
- "keep": do not touch the design — only for tables, charts, diagrams, timelines, numbered process graphics, or
  slides whose text is spread in many separate cells (more than 7 text elements).
- Captions under photos and labels that explain something are content, not footer.
- Every text element number must appear exactly once in title, content or footer.
- side: put the model where the visual weight is lighter; alternate if unsure."""


def _annotated(png: str, els: Sequence[El], W: float, H: float) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    with Image.open(png) as im:
        im = im.convert("RGB")
        im.thumbnail((1280, 1280))
        k = im.width / W
        draw = ImageDraw.Draw(im)
        try:
            font = ImageFont.truetype(os.path.join(_FONT_DIR, "Inter-Bold.otf"), 18)
        except OSError:
            font = ImageFont.load_default()
        for el in els:
            if el.kind not in ("text", "picture", "group", "table", "chart", "background"):
                continue
            colour = {"text": (230, 30, 120), "picture": (20, 120, 255)}.get(el.kind, (0, 160, 90))
            x0, y0 = max(0, el.x) * k, max(0, el.y) * k
            x1, y1 = min(W, el.x + el.w) * k, min(H, el.y + el.h) * k
            if el.kind != "background":
                draw.rectangle([x0, y0, x1, y1], outline=colour, width=3)
            label = str(el.n)
            tw = draw.textlength(label, font=font) + 8
            draw.rectangle([x0, y0, x0 + tw, y0 + 24], fill=colour)
            draw.text((x0 + 4, y0 + 2), label, fill=(255, 255, 255), font=font)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return buf.getvalue()


def _item_line(el: El, W: float, H: float) -> str:
    where = f"x{100 * el.x / W:.0f}% y{100 * el.y / H:.0f}% w{100 * el.w / W:.0f}% h{100 * el.h / H:.0f}%"
    text = f' "{el.text[:70]}"' if el.text else ""
    size = f" {el.pt:.0f}pt" if el.pt else ""
    return f"{el.n}. {el.kind}{size} [{where}]{text}"


def ask(png: str, els: Sequence[El], W: float, H: float, model: str, topic: str) -> Plan:
    from services.premium_presentation import llm_client

    shown = [e for e in els if e.kind in ("text", "picture", "group", "table", "chart", "background")]
    if not shown:
        return Plan(layout="keep", why="no elements")
    picture = _annotated(png, els, W, H)
    text = PROMPT.format(model=model, topic=topic or "-", items="\n".join(_item_line(e, W, H) for e in shown))
    content = [{"type": "text", "text": text},
               {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(picture).decode()}}]
    data = llm_client._request("design", {"temperature": 0.2, "max_tokens": 700,
                                          "messages": [{"role": "user", "content": content}]}, timeout=120)
    raw = llm_client._content(data) or ""
    raw = raw[raw.find("{"):raw.rfind("}") + 1]
    got = json.loads(raw)
    return check(Plan.of(got), els)


def check(plan: Plan, els: Sequence[El]) -> Plan:
    """AI javobini tozalash: har matn bo'lagi aynan bir marta; noma'lum raqamlar tashlanadi."""
    by_n = {e.n: e for e in els}
    texts = [e.n for e in els if e.has_text]
    plan.layout = plan.layout if plan.layout in LAYOUTS else "keep"
    plan.side = "left" if plan.side == "left" else "right"
    seen = set()

    def ok(n) -> bool:
        return isinstance(n, int) and n in by_n and by_n[n].has_text and n not in seen

    plan.title = plan.title if ok(plan.title) else None
    if plan.title:
        seen.add(plan.title)
    content, footer = [], []
    for n in plan.content or []:
        if ok(n):
            content.append(n)
            seen.add(n)
    for n in plan.footer or []:
        if ok(n):
            footer.append(n)
            seen.add(n)
    content += [n for n in texts if n not in seen]           # AI unutgani — mazmun oxiriga
    plan.content, plan.footer = content, footer
    photo = by_n.get(plan.photo) if isinstance(plan.photo, int) else None
    plan.photo = photo.n if photo and photo.kind in ("picture", "background") else None
    if plan.layout == "photo_split" and not plan.photo:
        plan.layout = "split"
    if any(by_n[n].kind in ("table", "chart") for n in texts):
        plan.layout = "keep"
    if sum(1 for n in texts if by_n[n].kind == "group") >= 2 or \
            sum(1 for n in texts if re.fullmatch(r"[\d.,]+\s?%", by_n[n].text.strip())) >= 2:
        plan.layout = "keep"                                 # diagramma (foizli doiralar, sxema) — buzilmasin
    if plan.title is None and not plan.content:
        plan.layout = "keep"
    acc = str(plan.accent or "").lstrip("#")
    plan.accent = acc.upper() if len(acc) == 6 and all(c in "0123456789abcdefABCDEF" for c in acc) else ""
    return plan


def plan_deck(prs, pages: Sequence[str], rows: Sequence[Dict], topic: str, workers: int = 4) -> Dict[int, Dict]:
    """Har 3D modelli slayd uchun reja (slayd raqami → Plan dict). AI javob bermasa — `keep`."""
    W, H = prs.slide_width / EMU, prs.slide_height / EMU
    jobs = []
    slides = list(prs.slides)
    for row in rows:
        n = row["n"]
        mid = row.get("model")
        if not mid or n - 1 >= len(pages):
            continue
        jobs.append((n, slides[n - 1], pages[n - 1], mid))

    def one(job):
        n, slide, png, mid = job
        els = elements(slide, W, H)
        try:
            return n, ask(png, els, W, H, mid.split("/")[-1].replace("_", " "), topic).as_dict()
        except Exception as exc:                            # noqa: BLE001
            log.warning("AI dizayner: %d-slayd rejasi olinmadi: %s", n, exc)
            return n, Plan(layout="keep", why="ai error").as_dict()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(one, jobs))


# ──────────────────────────────────────────────────────────── matn o'lchash

@lru_cache(maxsize=8)
def _font(bold: bool):
    from PIL import ImageFont

    name = "Inter-Bold.otf" if bold else "Inter-Regular.otf"
    try:
        return ImageFont.truetype(os.path.join(_FONT_DIR, name), 100)
    except OSError:
        return ImageFont.load_default()


def _spacing(ppr, lst, level: int) -> Tuple[float, float, float]:
    """(qator oralig'i ko'paytuvchisi, oldidan pt, keyin pt) — xatboshi yoki matn uslubidan."""
    line, before, after = None, None, None
    for src in (ppr, lst.find(qn(f"a:lvl{level}pPr")) if lst is not None else None):
        if src is None:
            continue
        ln = src.find(qn("a:lnSpc"))
        if line is None and ln is not None:
            pct, pts = ln.find(qn("a:spcPct")), ln.find(qn("a:spcPts"))
            if pct is not None:
                line = ("pct", int(pct.get("val", "100000")) / 100000.0)
            elif pts is not None:
                line = ("pts", int(pts.get("val", "0")) / 100.0)
        for tag, name in (("a:spcBef", "before"), ("a:spcAft", "after")):
            el = src.find(qn(tag))
            if el is None:
                continue
            pts = el.find(qn("a:spcPts"))
            val = int(pts.get("val", "0")) / 100.0 if pts is not None else 0.0
            if name == "before" and before is None:
                before = val
            if name == "after" and after is None:
                after = val
    return (line or ("pct", 1.0)), before or 0.0, after or 0.0


def _paragraphs(shape) -> List[Tuple]:
    """(matn, eng katta o'lcham pt, qalinmi, qator oralig'i, oldidan pt, keyin pt) — har xatboshi uchun."""
    sizes = sl.run_sizes(shape)
    body = shape.text_frame._txBody
    lst = body.find(qn("a:lstStyle"))
    out, k = [], 0
    for p in body.iter(qn("a:p")):
        runs = list(p.iter(qn("a:r")))
        text = "".join((r.find(qn("a:t")).text or "") for r in runs if r.find(qn("a:t")) is not None)
        pts = [sizes[k + i][1] for i in range(len(runs)) if k + i < len(sizes)]
        bold = any((r.find(qn("a:rPr")) is not None and r.find(qn("a:rPr")).get("b") == "1") for r in runs)
        k += len(runs)
        ppr = p.find(qn("a:pPr"))
        level = int(ppr.get("lvl", "0")) + 1 if ppr is not None else 1
        line, before, after = _spacing(ppr, lst, level)
        out.append((text, max(pts) if pts else 18.0, bold, line, before, after))
    return out


def text_height(paras: Sequence[Tuple], width: float, scale: float) -> float:
    """Xatboshilar `width` dyuymga sig'ganda balandlik (dyuym) — Inter o'lchami, 6% zaxira bilan."""
    inner = max(0.5, width - 0.2)
    total = 0.1
    for text, pt, bold, line, before, after in paras:
        size = pt * scale
        font = _font(bold)
        per = size / 100.0 / 72.0 * 1.06                     # 100 pt shrift o'lchami → dyuym
        lines, cur = 1, 0.0
        space = font.getlength(" ") * per
        for word in text.split():
            wl = font.getlength(word) * per
            if cur and cur + space + wl > inner:
                lines += 1
                cur = wl
            else:
                cur += (space if cur else 0) + wl
            while cur > inner:                              # juda uzun so'z — bir necha qatorga
                lines += 1
                cur -= inner
        step = size * 1.2 * line[1] if line[0] == "pct" else line[1] * scale
        total += (lines * step + (before + after) * scale) / 72.0
    return total


def longest_word_scale(paras: Sequence[Tuple], width: float) -> float:
    """Eng uzun so'z ustunga butun sig'ishi uchun shrift ko'paytuvchisi (so'z bo'linib ketmasin)."""
    inner = max(0.5, width - 0.2)
    need = 0.0
    for text, pt, bold, *_ in paras:
        font = _font(bold)
        for word in text.split():
            need = max(need, font.getlength(word) * pt / 100.0 / 72.0 * 1.06)
    return 1.0 if need <= inner else inner / need


def _text_shape(el: El):
    return el.shape if getattr(el.shape, "has_text_frame", False) and el.shape.has_text_frame else None


# ────────────────────────────────────────────────────────────── qo'llash

def _set_box(shape, x: float, y: float, w: float, h: float) -> None:
    xfrm = sl._ensure_xfrm(shape)
    off, ext = xfrm.find(qn("a:off")), xfrm.find(qn("a:ext"))
    off.set("x", str(int(x * EMU)))
    off.set("y", str(int(y * EMU)))
    ext.set("cx", str(max(1, int(w * EMU))))
    ext.set("cy", str(max(1, int(h * EMU))))
    for key in ("rot", "flipH", "flipV"):
        if key in xfrm.attrib:
            del xfrm.attrib[key]


def _prepare_text(shape, align: str) -> None:
    body = shape.text_frame._txBody
    bpr = body.find(qn("a:bodyPr"))
    if bpr is not None:
        for key in ("vert", "rot"):
            if key in bpr.attrib:
                del bpr.attrib[key]
        bpr.set("wrap", "square")
        bpr.set("anchor", "t")
        for child in list(bpr):
            if etree.QName(child).localname in ("spAutoFit", "normAutofit", "noAutofit"):
                bpr.remove(child)
        etree.SubElement(bpr, qn("a:noAutofit"))
    for p in body.iter(qn("a:p")):
        ppr = p.find(qn("a:pPr"))
        if ppr is None:
            ppr = etree.Element(qn("a:pPr"))
            p.insert(0, ppr)
        ppr.set("algn", align)
        for key in ("indent", "marL"):
            if key in ppr.attrib and ppr.find(qn("a:buChar")) is None and ppr.find(qn("a:buAutoNum")) is None:
                del ppr.attrib[key]


def _crop_fill(pic, w: float, h: float) -> None:
    """Rasm `w×h` qutini to'ldiradi (ortiqchasi teng kesiladi)."""
    try:
        px_w, px_h = pic.image.size
    except Exception:                                       # noqa: BLE001
        return
    if not px_w or not px_h:
        return
    a_img, a_box = px_w / px_h, w / h
    pic.crop_left = pic.crop_right = pic.crop_top = pic.crop_bottom = 0.0
    if a_img > a_box:
        cut = (1 - a_box / a_img) / 2
        pic.crop_left = pic.crop_right = cut
    else:
        cut = (1 - a_img / a_box) / 2
        pic.crop_top = pic.crop_bottom = cut


def _remove(shape) -> None:
    el = shape._element
    el.getparent().remove(el)


def _hit(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    """`a` ning `b` ichidagi ulushi."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    if aw < 0.06:                                           # chiziq: eni/bo'yi nol bo'lsa ham to'sadi
        ax, aw = ax - 0.03, 0.06
    if ah < 0.06:
        ay, ah = ay - 0.03, 0.06
    ix = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0.0, min(ay + ah, by + bh) - max(ay, by))
    return ix * iy / max(1e-6, aw * ah)


@dataclass
class Result:
    zone: Tuple[float, float, float, float]  # 3D model hududi
    moved: List[int]                         # ko'chirilgan matn shakllari (shape_id)
    accent: str


def _clusters(ids: Sequence[int], els: Dict[int, El]) -> List[List[int]]:
    """Yonma-yon turgan matnlar (bir qatorda, ustunlarda: «01 | Madrid») bitta blok bo'lib ko'chadi — juftlik buzilmasin."""
    parent = {n: n for n in ids}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ea, eb = els[a], els[b]
            oy = min(ea.y + ea.h, eb.y + eb.h) - max(ea.y, eb.y)
            ox = min(ea.x + ea.w, eb.x + eb.w) - max(ea.x, eb.x)
            if oy > 0.4 * min(ea.h, eb.h) and ox < 0.2 * min(ea.w, eb.w):
                parent[find(b)] = find(a)
    groups: Dict[int, List[int]] = {}
    for n in ids:
        groups.setdefault(find(n), []).append(n)
    order = {n: k for k, n in enumerate(ids)}
    out = sorted(groups.values(), key=lambda g: min(order[n] for n in g))
    # bir blokdagi ustunlar tepadan pastga (bir xil qator bo'lsa — chapdan o'ngga) o'qiladi
    return [sorted(g, key=lambda n: (els[n].y, els[n].x)) for g in out]


def _bounds(ids: Sequence[int], els: Dict[int, El]) -> Tuple[float, float, float, float]:
    x0 = min(els[n].x for n in ids)
    y0 = min(els[n].y for n in ids)
    x1 = max(els[n].x + els[n].w for n in ids)
    y1 = max(els[n].y + els[n].h for n in ids)
    return x0, y0, x1 - x0, y1 - y0


def _scale_any(shape, s: float) -> None:
    if abs(s - 1.0) < 1e-3:
        return
    if etree.QName(shape._element).localname == "grpSp":
        for child in sl._walk(shape.shapes):
            if getattr(child, "has_text_frame", False) and child.has_text_frame:
                sl._scale_text(child, s)
    elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        sl._scale_text(shape, s)


def apply(slide, plan: Plan, W: float, H: float) -> Optional[Result]:
    """Rejani slaydga qo'llaydi. Sig'masa — None (slayd o'zgarmaydi, chaqiruvchi eski usulga o'tadi)."""
    if plan.layout not in ("split", "photo_split"):
        return None
    els = {e.n: e for e in elements(slide, W, H)}
    if plan.title and plan.title not in els:
        return None
    m = 0.055 * H
    zone_w = MODEL_SHARE * W
    right = plan.side != "left"
    zone = (W - zone_w - 0.3 * m, 0.6 * m, zone_w, H - 1.2 * m) if right else (0.3 * m, 0.6 * m, zone_w, H - 1.2 * m)
    photo_w = PHOTO_SHARE * W if plan.layout == "photo_split" and plan.photo in els else 0.0
    if right:
        col_x0 = (photo_w + 0.9 * m) if photo_w else 1.3 * m
        col_x1 = zone[0] - 0.5 * m
        photo_box = (0.0, 0.0, photo_w, H)
    else:
        col_x0 = zone[0] + zone_w + 0.5 * m
        col_x1 = W - ((photo_w + 0.9 * m) if photo_w else 1.3 * m)
        photo_box = (W - photo_w, 0.0, photo_w, H)
    col_w = col_x1 - col_x0
    col_y0, col_h = 1.1 * m, H - 2.6 * m
    if col_w < 0.2 * W:
        return None
    col = (col_x0, col_y0, col_w, col_h)

    footers_keep, footers_move = [], []
    for n in plan.footer:
        e = els.get(n)
        if not e:
            continue
        box = (e.x, e.y, e.w, e.h)
        if _hit(box, zone) > 0.02 or _hit(box, col) > 0.02 or (photo_w and _hit(box, photo_box) > 0.02):
            footers_move.append(n)
        else:
            footers_keep.append(n)
    body = [n for n in plan.content if n in els]
    blocks: List[List[int]] = ([[plan.title]] if plan.title else []) + _clusters(body, els)

    min_pt = MIN_FONT_PT * W / 13.333
    cap = TITLE_CAP * H * 72
    gap = 0.16 * H / 7.5

    def block_size(block: List[int], scale: float):
        """(balandlik, matn ko'paytuvchisi, joy ko'paytuvchisi)."""
        if len(block) == 1:
            e = els[block[0]]
            s = min(scale, cap / max(1.0, e.pt))
            shape = _text_shape(e)
            if shape is None:
                k = min(s, col_w / max(0.1, e.w))
                return e.h * k, k, k
            paras = _paragraphs(shape)
            s = min(s, longest_word_scale(paras, col_w))
            return text_height(paras, col_w, s), s, s
        bx, by, bw, bh = _bounds(block, els)
        k = min(scale, col_w / max(0.1, bw), cap / max(1.0, max(els[n].pt for n in block)))
        return bh * k, k, k

    smallest = min((els[n].pt for b in blocks[1 if plan.title else 0:] for n in b if els[n].pt), default=None)
    chosen = None
    scale = 1.0
    while scale >= 0.3:
        sizes = [block_size(b, scale) for b in blocks]
        total = sum(h for h, _, _ in sizes) + gap * (len(sizes) - 1) + (gap * 1.2 if plan.title else 0)
        tiny = any(len(b) > 1 and min(els[n].pt for n in b) * k < min_pt * 0.9 for b, (_, k, _) in zip(blocks, sizes))
        if total <= col_h and not tiny and (smallest is None or smallest * scale >= min_pt or scale >= 0.999):
            chosen = (sizes, total)
            break
        if smallest is not None and smallest * scale < min_pt:
            break
        scale -= 0.04
    if chosen is None:
        return None
    sizes, total = chosen

    # Olib tashlanadiganlar: ishlatilmagan fotolar, ustun/model hududini to'sadigan bezaklar
    for e in els.values():
        if e.has_text or (e.n == plan.photo and photo_w):
            continue
        box = (e.x, e.y, e.w, e.h)
        if e.kind == "picture":
            _remove(e.shape)
        elif e.kind == "background":
            if e.shape.__class__.__name__ == "Picture":
                _remove(e.shape)                             # foto-fon ustida matn ham, model ham ko'rinmaydi
        elif e.kind in ("panel", "decor", "line", "group"):
            if _hit(box, zone) > 0.04 or _hit(box, col) > 0.04 or (photo_w and _hit(box, photo_box) > 0.04):
                _remove(e.shape)

    if photo_w:
        pic = els[plan.photo].shape
        _set_box(pic, *photo_box)
        if pic.__class__.__name__ == "Picture":
            _crop_fill(pic, photo_box[2], photo_box[3])

    y = col_y0 + max(0.0, (col_h - total) * 0.42)
    moved = []
    for block, (h, s, k) in zip(blocks, sizes):
        if len(block) == 1:
            e = els[block[0]]
            shape = e.shape
            _scale_any(shape, s)
            if _text_shape(e) is not None:
                _prepare_text(shape, "l")
                _set_box(shape, col_x0, y, col_w, h)
            else:
                _set_box(shape, col_x0, y, e.w * k, h)
            moved.append(int(shape.shape_id))
        else:
            bx, by, bw, bh = _bounds(block, els)
            for n in block:
                e = els[n]
                _scale_any(e.shape, k)
                _set_box(e.shape, col_x0 + (e.x - bx) * k, y + (e.y - by) * k, e.w * k, e.h * k)
                moved.append(int(e.shape.shape_id))
        y += h + gap + (gap * 1.2 if block == blocks[0] and plan.title else 0)

    # To'sib qolgan pastki yozuvlar — ustun ostida bir qatorga
    fx, fy = col_x0, H - 0.7 * m
    for n in footers_move:
        e = els[n]
        shape = e.shape
        w = min(e.w, col_w)
        h = min(e.h, 0.6 * m)
        if fx + w > col_x1:
            break
        _set_box(shape, fx, fy - h, w, h)
        moved.append(int(shape.shape_id))
        fx += w + 0.3 * m
    return Result(zone, moved, plan.accent)


def backdrop(slide, frame: Tuple[float, float, float], obj: Sequence[float], accent: str, model_sid: int) -> None:
    """3D obyekt ortida deck rangidagi yumshoq doira (model dizaynning bir qismi bo'lib ko'rinsin)."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches

    x, y, size = frame
    ox0, oy0, ox1, oy1 = obj
    cx, cy = x + (ox0 + ox1) / 2 * size, y + (oy0 + oy1) / 2 * size
    d = max(ox1 - ox0, oy1 - oy0) * size * 1.02
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - d / 2), Inches(cy - d / 2), Inches(d), Inches(d))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(accent)
    srgb = shape.fill._xPr.find(qn("a:solidFill")).find(qn("a:srgbClr"))
    etree.SubElement(srgb, qn("a:alpha")).set("val", "18000")
    shape.line.fill.background()
    shape.name = "!!g3d_backdrop"
    tree = slide.shapes._spTree
    node = shape._element
    for el in tree:
        cnv = el.find(".//" + qn("p:cNvPr"))
        if cnv is not None and cnv.get("id") == str(model_sid):
            tree.remove(node)
            el.addprevious(node)
            break


def text_on_top(slide, ids: Sequence[int]) -> None:
    """Ko'chirilgan matnlar eng ustki qatlamga (model ramkasining bo'sh cheti ularni yopmasin)."""
    tree = slide.shapes._spTree
    wanted = {str(i) for i in ids}
    for el in list(tree):
        cnv = el.find(".//" + qn("p:cNvPr"))
        if cnv is not None and cnv.get("id") in wanted:
            tree.remove(el)
            tree.append(el)


# ─────────────────────────────────────────────────────────────── kontrast

def _lum(rgb) -> float:
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def fix_contrast(prs, moved: Dict[int, List[int]], before: Sequence[str], after: Sequence[str]) -> int:
    """`before` — matnsiz chizilgan sahifalar, `after` — matnli. Ko'chirilgan matn foni bilan qo'shilib ketsa
    (kontrast < 2.2) — rangi foniga qarab to'q yoki och qilinadi. Almashtirilgan shakllar soni."""
    import numpy as np
    from PIL import Image

    W, H = prs.slide_width / EMU, prs.slide_height / EMU
    fixed = 0
    slides = list(prs.slides)
    for n, ids in moved.items():
        if n - 1 >= len(before) or n - 1 >= len(after):
            continue
        with Image.open(before[n - 1]) as a, Image.open(after[n - 1]) as b:
            bg = np.asarray(a.convert("RGB"), dtype=np.int16)
            fg = np.asarray(b.convert("RGB").resize(a.size), dtype=np.int16)
        k = bg.shape[1] / W
        slide = slides[n - 1]
        for shape in slide.shapes:
            if int(shape.shape_id) not in ids:
                continue
            box = _box(shape)
            if not box:
                continue
            x0, y0 = int(max(0, box[0]) * k), int(max(0, box[1]) * k)
            x1, y1 = int(min(W, box[0] + box[2]) * k), int(min(H, box[1] + box[3]) * k)
            if x1 - x0 < 3 or y1 - y0 < 3:
                continue
            region_bg, region_fg = bg[y0:y1, x0:x1].reshape(-1, 3), fg[y0:y1, x0:x1].reshape(-1, 3)
            diff = np.abs(region_bg - region_fg).sum(axis=1)
            ink = region_fg[diff > 60]
            back = np.median(region_bg, axis=0)
            if len(ink) < 20:
                ok = False                                  # matn deyarli ko'rinmaydi — fon bilan bir xil
            else:
                ok = contrast(np.median(ink, axis=0), back) >= 2.2
            if ok:
                continue
            dark = _lum(back) > 0.35
            colour = "1F1F1F" if dark else "FFFFFF"
            _recolour(shape, colour)
            fixed += 1
    return fixed


def _recolour(shape, hexcolour: str) -> None:
    shapes = sl._walk(shape.shapes) if etree.QName(shape._element).localname == "grpSp" else [shape]
    for s in shapes:
        if not (getattr(s, "has_text_frame", False) and s.has_text_frame):
            continue
        for r in s.text_frame._txBody.iter(qn("a:r")):
            rpr = r.find(qn("a:rPr"))
            if rpr is None:
                rpr = etree.Element(qn("a:rPr"))
                r.insert(0, rpr)
            for child in list(rpr):
                if etree.QName(child).localname in ("solidFill", "gradFill", "noFill", "pattFill"):
                    rpr.remove(child)
            fill = etree.Element(qn("a:solidFill"))
            clr = etree.SubElement(fill, qn("a:srgbClr"))
            clr.set("val", hexcolour)
            ln = rpr.find(qn("a:ln"))
            rpr.insert(0 if ln is None else list(rpr).index(ln) + 1, fill)


def strip_text(prs, ids_by_slide: Dict[int, List[int]]) -> None:
    """Kontrast tekshiruvi uchun: ko'chirilgan matnlar olib tashlangan nusxa (foni ko'rinsin)."""
    slides = list(prs.slides)
    for n, ids in ids_by_slide.items():
        for shape in list(slides[n - 1].shapes):
            if int(shape.shape_id) in ids:
                _remove(shape)


def polish(pptx_path: str, moved: Dict[int, List[int]]) -> int:
    """Tayyor faylda ko'chirilgan matnlar kontrastini tekshiradi va tuzatadi (faqat shu slaydlar chiziladi)."""
    import shutil
    import tempfile

    from pptx import Presentation

    from . import _drop_slides, render_pages

    order = sorted(moved)
    keep = {n - 1 for n in order}
    local = {k + 1: moved[n] for k, n in enumerate(order)}
    work = tempfile.mkdtemp(prefix="g3d_polish_")
    try:
        clean = Presentation(pptx_path)
        strip_text(clean, moved)
        _drop_slides(clean, keep)
        clean.save(os.path.join(work, "clean.pptx"))
        full = Presentation(pptx_path)
        _drop_slides(full, keep)
        full.save(os.path.join(work, "full.pptx"))
        before = render_pages(os.path.join(work, "clean.pptx"), os.path.join(work, "a"))
        after = render_pages(os.path.join(work, "full.pptx"), os.path.join(work, "b"))
        prs = Presentation(pptx_path)
        view = _Subset(prs, order)
        fixed = fix_contrast(view, local, before, after)
        if fixed:
            prs.save(pptx_path)
        return fixed
    finally:
        shutil.rmtree(work, ignore_errors=True)


class _Subset:
    """Taqdimotning faqat tanlangan slaydlari (kontrast tekshiruvi uchun)."""

    def __init__(self, prs, numbers: Sequence[int]):
        all_slides = list(prs.slides)
        self.slides = [all_slides[n - 1] for n in numbers]
        self.slide_width, self.slide_height = prs.slide_width, prs.slide_height
