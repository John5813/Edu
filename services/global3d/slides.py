"""Mijoz yuklagan tayyor taqdimotni o'qish: har slayd matni, shakllari, bo'sh joyi va kerak bo'lsa joy ochish.

Asosiy qoida — mijozning matni o'zgarmaydi: harf ham, shrift ham, rang ham. Ruxsat etilgani faqat joylashuv:
3D model uchun bo'sh joy yetmasa, slayd mazmuni (fon rasmisiz) bir tomonga yig'iladi va proporsional
kichraytiriladi — shrift o'lchami ham shu nisbatda (o'qib bo'lmaydigan darajada emas: `MIN_FONT_PT`).

Bo'sh joy ikki yo'l bilan topiladi:
  1. sahifa rasmi bo'yicha (LibreOffice chizgan) — shablon bezaklari, logotiplar, rasm ichidagi matn ham ko'rinadi;
  2. shakllar bo'yicha — fon rasmi (slaydning katta qismini qoplagan rasm) to'siq hisoblanmaydi.
Birinchisi yetarli joy bermasa ikkinchisi, u ham bermasa — joy ochish (`side`), o'qib bo'lmaydigan darajada
kichrayib ketsa — slayd o'zgartirilmaydi (`skip`).
"""
import copy
import logging
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from lxml import etree
from pptx.oxml.ns import qn

log = logging.getLogger(__name__)

EMU = 914400
BACKGROUND_SHARE = 0.70        # slaydning shuncha qismini qoplagan shakl — fon (to'siq emas)
MIN_MODEL = 0.40               # 3D ramka kamida slayd balandligining shuncha qismi bo'lsin
MAX_MODEL = 0.80
SIDE_SHARE = 0.58              # joy ochishda mazmun slayd kengligining shuncha qismiga yig'iladi
MIN_FONT_PT = 10.0             # kichraytirilgan matn bundan maydalashmasin
MIN_SCALE = 0.50
GRID = 96                      # bo'sh joy to'ri (eni bo'yicha katakchalar)
_WS = re.compile(r"\s+")


@dataclass
class Block:
    """Slayddagi bitta (yuqori darajadagi) shakl."""
    x: float
    y: float
    w: float
    h: float
    kind: str                  # text | picture | table | chart | group | shape
    text: str = ""
    background: bool = False
    sid: int = 0


@dataclass
class SlideInfo:
    index: int
    title: str
    text: str
    blocks: List[Block] = field(default_factory=list)
    has_text: bool = False     # tahrirlanadigan matni bor (yo'q bo'lsa — butun slayd rasm: Canva ba'zan shunday beradi)
    transition: bool = False   # mijozning o'z o'tish effekti bor


def _inch(value) -> float:
    return float(value or 0) / EMU


def _clean(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


def _kind(shape) -> str:
    tag = etree.QName(shape._element).localname
    if tag == "grpSp":
        return "group"
    if tag == "pic":
        return "picture"
    if tag == "graphicFrame":
        if getattr(shape, "has_table", False) and shape.has_table:
            return "table"
        if getattr(shape, "has_chart", False) and shape.has_chart:
            return "chart"
        return "chart"
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame and shape.text_frame.text.strip():
        return "text"
    return "shape"


def _shape_text(shape) -> str:
    parts = []
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        parts.append(shape.text_frame.text)
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    if etree.QName(shape._element).localname == "grpSp":
        for child in shape.shapes:
            parts.append(_shape_text(child))
    return "\n".join(p for p in parts if p and p.strip())


def has_transition(slide) -> bool:
    el = slide._element
    if el.find(qn("p:transition")) is not None:
        return True
    for alt in el.iterchildren("{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"):
        if alt.find(".//" + qn("p:transition")) is not None:
            return True
    return False


def read(prs) -> Tuple[float, float, List[SlideInfo]]:
    """(eni, bo'yi dyuymda, slaydlar)."""
    W, H = _inch(prs.slide_width), _inch(prs.slide_height)
    out: List[SlideInfo] = []
    for index, slide in enumerate(prs.slides):
        blocks, title, texts = [], "", []
        try:
            if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
                title = _clean(slide.shapes.title.text_frame.text)
        except Exception:                                   # noqa: BLE001  (buzuq placeholder)
            title = ""
        for shape in slide.shapes:
            try:
                x, y, w, h = _inch(shape.left), _inch(shape.top), _inch(shape.width), _inch(shape.height)
            except Exception:                               # noqa: BLE001
                continue
            if w <= 0 or h <= 0:
                continue
            kind = _kind(shape)
            text = _shape_text(shape)
            covered = (min(x + w, W) - max(x, 0)) * (min(y + h, H) - max(y, 0))
            background = kind in ("picture", "shape") and not text.strip() and covered >= BACKGROUND_SHARE * W * H
            blocks.append(Block(x, y, w, h, kind, _clean(text)[:600], background, int(shape.shape_id)))
            if text.strip():
                texts.append(_clean(text))
        if not title and texts:
            title = texts[0][:120]
        info = SlideInfo(index, title[:160], "\n".join(texts)[:1500], blocks,
                         has_text=any(b.text for b in blocks), transition=has_transition(slide))
        out.append(info)
    return W, H, out


# ─────────────────────────────────────────────────────────────────── bo'sh joy

def busy_from_image(png_path: str, cols: int = GRID) -> np.ndarray:
    """Sahifa rasmidan band joylar to'ri (True — band): matn, rasm, bezak. Bir tekis fon va silliq gradient — bo'sh."""
    from PIL import Image, ImageFilter

    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
    w, h = rgb.size
    rows = max(8, int(round(cols * h / max(w, 1))))
    small = rgb.resize((cols * 4, rows * 4), Image.BILINEAR)
    edges = small.convert("L").filter(ImageFilter.FIND_EDGES)
    arr = np.asarray(edges, dtype=np.float32)
    arr[:2, :] = arr[-2:, :] = 0
    arr[:, :2] = arr[:, -2:] = 0
    cells = arr.reshape(rows, 4, cols, 4).max(axis=(1, 3))
    busy = cells > 18
    return _dilate(busy, 1)


def busy_from_blocks(blocks: Sequence[Block], W: float, H: float, cols: int = GRID) -> np.ndarray:
    rows = max(8, int(round(cols * H / max(W, 1e-6))))
    busy = np.zeros((rows, cols), dtype=bool)
    for b in blocks:
        if b.background:
            continue
        c0, c1 = int(max(0, b.x / W * cols)), int(min(cols, np.ceil((b.x + b.w) / W * cols)))
        r0, r1 = int(max(0, b.y / H * rows)), int(min(rows, np.ceil((b.y + b.h) / H * rows)))
        if c1 > c0 and r1 > r0:
            busy[r0:r1, c0:c1] = True
    return _dilate(busy, 1)


def _dilate(mask: np.ndarray, k: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def largest_square(busy: np.ndarray, margin: int = 2) -> Tuple[int, int, int]:
    """Eng katta bo'sh kvadrat (katakchalarda): (qator, ustun, tomoni) — chap-tepa burchagi.

    Teng kattalikdagilardan slaydning o'ng tomonidagisi olinadi (o'qish tartibida matndan keyin keladi)."""
    rows, cols = busy.shape
    free = ~busy
    free[:margin, :] = free[-margin:, :] = False
    free[:, :margin] = free[:, -margin:] = False
    dp = np.zeros((rows + 1, cols + 1), dtype=np.int32)
    best = (0, 0, 0)
    best_key = (0, -1.0)
    for r in range(rows):
        row = free[r]
        for c in range(cols):
            if row[c]:
                v = 1 + min(dp[r, c + 1], dp[r + 1, c], dp[r, c])
                dp[r + 1, c + 1] = v
                key = (v, c / cols)
                if key > best_key:
                    best_key = key
                    best = (r - v + 1, c - v + 1, int(v))
    return best


@dataclass
class Spot:
    """3D uchun joy: `mode` — free (bo'sh joy bor), side (joy ochiladi), skip (3D qo'yilmaydi)."""
    mode: str
    x: float = 0.0             # dyuymda: hudud (model va yorliqlar uchun)
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    scale: float = 1.0         # side: mazmun shu nisbatda kichrayadi
    side: str = "left"         # side: mazmun qaysi tomonga yig'iladi
    content: Tuple[float, float, float, float] = (0, 0, 0, 0)   # side: mazmunning yangi qutisi
    reason: str = ""

    def frac(self, W: float, H: float) -> Dict[str, float]:
        return {"x": round(self.x / W, 4), "y": round(self.y / H, 4), "w": round(self.w / W, 4),
                "h": round(self.h / H, 4)}


def _square_spot(busy: np.ndarray, W: float, H: float) -> Optional[Spot]:
    rows, cols = busy.shape
    r, c, n = largest_square(busy)
    if not n:
        return None
    cell_w, cell_h = W / cols, H / rows
    side = n * min(cell_w, cell_h)
    if side < MIN_MODEL * H:
        return None
    x, y = c * cell_w, r * cell_h
    # Kvadratdan o'ngga/chapga yana bo'sh joy bo'lsa — yorliqlar uchun hudud kengayadi.
    right = c + n
    while right < cols - 2 and not busy[r:r + n, right].any():
        right += 1
    left = c
    while left > 2 and not busy[r:r + n, left - 1].any():
        left -= 1
    x0, x1 = left * cell_w, right * cell_w
    side_in = min(side, MAX_MODEL * H)
    cy = y + side / 2
    return Spot("free", x0, cy - side_in / 2, x1 - x0, side_in)


def find_spot(info: SlideInfo, W: float, H: float, image_busy: Optional[np.ndarray],
              min_font_pt: Optional[float]) -> Spot:
    """Bo'sh joy yetarli katta bo'lsa — shu (mijoz slaydiga umuman tegilmaydi); kichik bo'lsa va mazmunni bir oz
    yig'ib ancha katta model sig'sa — joy ochiladi."""
    free = _square_spot(image_busy, W, H) if image_busy is not None else None
    if free:
        free.reason = "image"
    if not info.has_text:
        return free or Spot("skip", reason="flat")   # butun slayd rasm: faqat rasmdagi bo'sh joy
    if free is None and image_busy is None:
        free = _square_spot(busy_from_blocks(info.blocks, W, H), W, H)
        if free:
            free.reason = "shapes"
    side = side_spot(info, W, H, min_font_pt, ink_box(image_busy, info.blocks, W, H))
    if free and (side.mode != "side" or free.h >= COMFORT * H or free.h >= side.h * 0.8):
        return free
    if side.mode == "side":
        return side
    if free is None and image_busy is not None:     # sahifa rasmi band, lekin fon rasmi ustida joy bor
        shapes = _square_spot(busy_from_blocks(info.blocks, W, H), W, H)
        if shapes:
            shapes.reason = "shapes"
            return shapes
    return free or side


COMFORT = 0.58                 # bo'sh joy shundan katta bo'lsa — joy ochilmaydi


def content_box(blocks: Sequence[Block]) -> Optional[Tuple[float, float, float, float]]:
    items = [b for b in blocks if not b.background]
    if not items:
        return None
    x0 = min(b.x for b in items)
    y0 = min(b.y for b in items)
    x1 = max(b.x + b.w for b in items)
    y1 = max(b.y + b.h for b in items)
    return x0, y0, x1 - x0, y1 - y0


def ink_box(busy: Optional[np.ndarray], blocks: Sequence[Block], W: float, H: float):
    """Ko'chadigan mazmunning haqiqiy "siyohi" (sahifa rasmidan, shakllar ichida): matn qutisi keng bo'lsa ham
    matnning o'zi qayergacha yetgani. (x0, y0, x1, y1) dyuymda yoki None."""
    if busy is None:
        return None
    rows, cols = busy.shape
    inside = ~busy_from_blocks(blocks, W, H, cols)
    if inside.shape != busy.shape:
        return None
    mask = busy & ~inside
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return xs.min() * W / cols, ys.min() * H / rows, (xs.max() + 1) * W / cols, (ys.max() + 1) * H / rows


def side_spot(info: SlideInfo, W: float, H: float, min_font_pt: Optional[float], ink=None) -> Spot:
    box = content_box(info.blocks)
    if box is None:
        return Spot("skip", reason="empty")
    bx, by, bw, bh = box
    ix0, iy0, ix1, iy1 = ink or (bx, by, bx + bw, by + bh)
    ix0, ix1 = max(ix0, bx), min(ix1, bx + bw)
    iy0, iy1 = max(iy0, by), min(iy1, by + bh)
    iw, ih = max(ix1 - ix0, 0.5), max(iy1 - iy0, 0.5)
    margin = max(0.25, 0.035 * W)
    room_w = W * SIDE_SHARE - margin
    scale = min(1.0, room_w / iw, (H - 2 * margin) / ih)
    if scale < MIN_SCALE or (min_font_pt and min_font_pt * scale < MIN_FONT_PT):
        return Spot("skip", reason="small")
    # Mazmunning og'irligi o'ngda bo'lsa — o'ngga yig'iladi, 3D chapga.
    side = "right" if (ix0 + ix1) / 2 > W * 0.58 else "left"
    if side == "left":
        nx = margin - (ix0 - bx) * scale
        ink_right = margin + iw * scale
        free_x0, free_x1 = ink_right + margin * 0.6, W - margin * 0.6
    else:
        nx = W - margin - (ix1 - bx) * scale
        ink_left = W - margin - iw * scale
        free_x0, free_x1 = margin * 0.6, ink_left - margin * 0.6
    centre = (iy0 + iy1) / 2
    ny = centre - (centre - by) * scale
    top_ink = ny + (iy0 - by) * scale
    bottom_ink = ny + (iy1 - by) * scale
    if top_ink < margin * 0.5:
        ny += margin * 0.5 - top_ink
    elif bottom_ink > H - margin * 0.5:
        ny -= bottom_ink - (H - margin * 0.5)
    region_w = free_x1 - free_x0
    size = min(region_w, H - 2 * margin, MAX_MODEL * H)
    if size < MIN_MODEL * H * 0.9:
        return Spot("skip", reason="narrow")
    return Spot("side", free_x0, (H - size) / 2, region_w, size, scale, side, (nx, ny, bw * scale, bh * scale), "side")


# ────────────────────────────────────────────────────── matn o'lchami (meros bilan)

_LVL = re.compile(r"lvl(\d)pPr")


def _sz(el) -> Optional[float]:
    if el is None:
        return None
    value = el.get("sz")
    return int(value) / 100.0 if value and value.isdigit() else None


def _style_size(lst, level: int) -> Optional[float]:
    if lst is None:
        return None
    node = lst.find(qn(f"a:lvl{level}pPr"))
    if node is None:
        return None
    return _sz(node.find(qn("a:defRPr")))


def _placeholder_chain(shape):
    """Shakl placeholder bo'lsa — maket va master'dagi mos placeholder (o'lcham merosi uchun)."""
    out = []
    try:
        if not shape.is_placeholder:
            return out
        layout_ph = shape.part.slide_layout.placeholders.get(idx=shape.placeholder_format.idx)
        if layout_ph is None:
            ph_type = shape.placeholder_format.type
            for ph in shape.part.slide_layout.placeholders:
                if ph.placeholder_format.type == ph_type:
                    layout_ph = ph
                    break
        if layout_ph is not None:
            out.append(layout_ph)
            master = shape.part.slide_layout.slide_master
            for ph in master.placeholders:
                if ph.placeholder_format.type == layout_ph.placeholder_format.type:
                    out.append(ph)
                    break
    except Exception:                                       # noqa: BLE001
        pass
    return out


def _master_default(shape, level: int) -> float:
    try:
        master = shape.part.slide_layout.slide_master
        styles = master._element.find(qn("p:txStyles"))
        if styles is not None:
            name = "p:otherStyle"
            if shape.is_placeholder:
                kind = str(shape.placeholder_format.type)
                name = "p:titleStyle" if "TITLE" in kind else "p:bodyStyle"
            size = _style_size(styles.find(qn(name)), level)
            if size:
                return size
    except Exception:                                       # noqa: BLE001
        pass
    return 18.0


def run_sizes(shape) -> List[Tuple[object, float, bool]]:
    """Matndagi har bo'lak (run) uchun: (rPr elementi yoki None, haqiqiy o'lcham pt, o'lcham aniq yozilganmi)."""
    if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
        return []
    body = shape.text_frame._txBody
    chain = _placeholder_chain(shape)
    out = []
    for p in body.iter(qn("a:p")):
        ppr = p.find(qn("a:pPr"))
        level = int(ppr.get("lvl", "0")) + 1 if ppr is not None else 1
        inherited = _style_size(body.find(qn("a:lstStyle")), level)
        for ph in chain:
            if inherited:
                break
            try:
                inherited = _style_size(ph.text_frame._txBody.find(qn("a:lstStyle")), level)
            except Exception:                               # noqa: BLE001
                inherited = None
        if not inherited:
            inherited = _master_default(shape, level)
        for r in p.iter(qn("a:r")):
            rpr = r.find(qn("a:rPr"))
            size = _sz(rpr)
            out.append((rpr, size or inherited, size is not None))
    return out


def smallest_font(slide) -> Optional[float]:
    sizes = []
    for shape in _walk(slide.shapes):
        for _, size, _ in run_sizes(shape):
            sizes.append(size)
    return min(sizes) if sizes else None


def _walk(shapes):
    for shape in shapes:
        if etree.QName(shape._element).localname == "grpSp":
            yield from _walk(shape.shapes)
        else:
            yield shape


# ───────────────────────────────────────────────────────────────── joy ochish

def _xfrm(el):
    tag = etree.QName(el).localname
    if tag == "grpSp":
        return el.find(qn("p:grpSpPr")).find(qn("a:xfrm"))
    if tag == "graphicFrame":
        return el.find(qn("p:xfrm"))
    sppr = el.find(qn("p:spPr"))
    return sppr.find(qn("a:xfrm")) if sppr is not None else None


def _ensure_xfrm(shape):
    """Placeholder joylashuvi maketdan meros bo'lsa — slaydga aniq yoziladi (keyin o'zgartirish uchun)."""
    el = shape._element
    xfrm = _xfrm(el)
    if xfrm is not None and xfrm.find(qn("a:off")) is not None:
        return xfrm
    left, top, width, height = shape.left, shape.top, shape.width, shape.height
    shape.left, shape.top, shape.width, shape.height = left, top, width, height
    return _xfrm(el)


def _scale_text(shape, scale: float) -> None:
    """Matn o'lchamini `scale` nisbatda kichraytiradi (meros o'lcham aniq yoziladi — harf/rang/shrift o'zgarmaydi)."""
    if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
        return
    body = shape.text_frame._txBody
    for r in body.iter(qn("a:r")):
        if r.find(qn("a:rPr")) is None:
            r.insert(0, etree.Element(qn("a:rPr")))
    for rpr, size, _explicit in run_sizes(shape):
        if rpr is not None:
            rpr.set("sz", str(int(round(max(1.0, size * scale) * 100))))
    for el in list(body.iter(qn("a:endParaRPr"))) + list(body.iter(qn("a:defRPr"))):
        size = _sz(el)
        if size:
            el.set("sz", str(int(round(max(1.0, size * scale) * 100))))
    bpr = body.find(qn("a:bodyPr"))
    if bpr is not None:                     # ichki chekinishlar ham shu nisbatda
        for key in ("lIns", "rIns", "tIns", "bIns"):
            if bpr.get(key, "").isdigit():
                bpr.set(key, str(int(int(bpr.get(key)) * scale)))


def _scale_table(shape, scale: float) -> None:
    tbl = shape._element.find(".//" + qn("a:tbl"))
    if tbl is None:
        return
    for col in tbl.iter(qn("a:gridCol")):
        col.set("w", str(int(int(col.get("w", "0")) * scale)))
    for row in tbl.iter(qn("a:tr")):
        row.set("h", str(int(int(row.get("h", "0")) * scale)))
    for el in list(tbl.iter(qn("a:rPr"))) + list(tbl.iter(qn("a:endParaRPr"))):
        size = _sz(el)
        if size:
            el.set("sz", str(int(round(max(1.0, size * scale) * 100))))
    for r in tbl.iter(qn("a:r")):
        rpr = r.find(qn("a:rPr"))
        if rpr is None:
            rpr = etree.Element(qn("a:rPr"))
            r.insert(0, rpr)
        if not rpr.get("sz"):
            rpr.set("sz", str(int(round(18 * scale * 100))))


def make_room(slide, spot: Spot, info: SlideInfo) -> int:
    """`side` rejimi: mazmun (fon rasmisiz) `spot.content` qutisiga proporsional joylanadi. O'zgargan shakllar soni."""
    box = content_box(info.blocks)
    if box is None or spot.mode != "side":
        return 0
    bx, by, bw, bh = box
    nx, ny, nw, nh = spot.content
    s = spot.scale
    moved = 0
    movable = {b.sid for b in info.blocks if not b.background}
    for shape in list(slide.shapes):
        if int(shape.shape_id) not in movable:
            continue
        try:
            xfrm = _ensure_xfrm(shape)
        except Exception:                                   # noqa: BLE001
            continue
        if xfrm is None:
            continue
        off, ext = xfrm.find(qn("a:off")), xfrm.find(qn("a:ext"))
        if off is None or ext is None:
            continue
        x, y = _inch(off.get("x")), _inch(off.get("y"))
        w, h = _inch(ext.get("cx")), _inch(ext.get("cy"))
        off.set("x", str(int((nx + (x - bx) * s) * EMU)))
        off.set("y", str(int((ny + (y - by) * s) * EMU)))
        ext.set("cx", str(max(1, int(w * s * EMU))))
        ext.set("cy", str(max(1, int(h * s * EMU))))
        tag = etree.QName(shape._element).localname
        if tag == "grpSp":
            for child in _walk(shape.shapes):
                if getattr(child, "has_text_frame", False) and child.has_text_frame:
                    _scale_text(child, s)
                elif getattr(child, "has_table", False) and child.has_table:
                    _scale_table(child, s)
        elif getattr(shape, "has_table", False) and shape.has_table:
            _scale_table(shape, s)
        elif getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            _scale_text(shape, s)
        _scale_line(shape, s)
        moved += 1
    return moved


def _scale_line(shape, scale: float) -> None:
    for ln in shape._element.iter(qn("a:ln")):
        w = ln.get("w")
        if w and w.isdigit():
            ln.set("w", str(max(1, int(int(w) * scale))))


def snapshot(slide):
    """Slayd XML nusxasi (xato bo'lsa qaytarish uchun)."""
    return copy.deepcopy(slide._element)
