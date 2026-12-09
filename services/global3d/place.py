"""Tayyor slaydga 3D model, ko'rsatkich yozuvlari, Morph o'tishi va mualliflar slaydini qo'yish.

Model katalogdagi haqiqiy `.glb` (kat3d bilan bir xil yo'l: rangsiz modellar bo'yaladi, GLB faylga bir marta
yoziladi). Ko'rsatkichlar uchun model aynan PowerPoint'dagi burchakda chiziladi (`med3d.preview.render`), vision
modeli qismlar o'rnini shu rasmda topadi — shuning uchun chiziq PowerPoint'da ham qismning ustiga tushadi.
Telefon va LibreOffice uchun zaxira rasm — katalog preview'si (teksturali), shu ramkaga tekislangan.
"""
import io
import logging
import os
import tempfile
from types import SimpleNamespace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from lxml import etree
from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.package import Part
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

log = logging.getLogger(__name__)

BASE_ROT = (14.0, -30.0, 0.0)
SWING = (0.0, 26.0, -20.0, 14.0, -30.0)
LABEL_PT = 12.5
CREDITS_TITLE = {"en": "3D model credits", "ru": "Авторы 3D-моделей", "kk": "3D модельдер авторлары",
                 "uz": "3D modellar mualliflari", "tr": "3B model kaynakları", "de": "3D-Modell-Nachweise",
                 "fr": "Crédits des modèles 3D", "es": "Créditos de los modelos 3D", "uk": "Автори 3D-моделей",
                 "pl": "Autorzy modeli 3D", "it": "Crediti dei modelli 3D", "pt": "Créditos dos modelos 3D"}


class Ctx:
    """Bitta taqdimot: GLB qismlari, rasmlar keshi, mualliflar ro'yxati."""

    def __init__(self, prs, language: str = "en"):
        from services.kat3d import deck as kdeck

        self.prs = prs
        self.language = language
        self.k = kdeck.Ctx(prs, SimpleNamespace(lights="studio"), {"slides": [], "language": language, "spin": []})
        self.credits: List[str] = []
        self.seen: Dict[str, int] = {}
        self.anchor_cache: Dict[tuple, list] = {}

    def glb(self, mid: str):
        return self.k.glb(mid)

    def credit(self, mid: str) -> None:
        from services import katalog3d

        text = (katalog3d.katalog().get(mid) or {}).get("attribution_full") or ""
        if text and text not in self.credits:
            self.credits.append(text)


# ─────────────────────────────────────────────────────────────── rasmlar

def _bbox(alpha: np.ndarray, level: int = 40) -> Optional[Tuple[int, int, int, int]]:
    ys, xs = np.nonzero(alpha > level)
    if not len(xs):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def framed_pictures(ctx: Ctx, mid: str, rot: Sequence[float], px: int = 640) -> Tuple[bytes, np.ndarray]:
    """(zaxira PNG, aniq siluet niqobi). Katalog rasmi aniq render siluetiga tekislanadi (masshtab + markaz)."""
    from services.med3d import preview

    raw, _lo, _hi = ctx.glb(mid)
    exact = preview.render(raw, rot, px, supersample=1)
    alpha = np.asarray(exact.split()[-1])
    target = _bbox(alpha)
    try:
        cut = Image.open(io.BytesIO(ctx.k.picture(mid))).convert("RGBA")
    except Exception:                                       # noqa: BLE001
        cut = None
    if cut is None or cut.size[0] < 8 or target is None:
        buf = io.BytesIO()
        exact.save(buf, "PNG", optimize=True)
        return buf.getvalue(), alpha
    source = _bbox(np.asarray(cut.split()[-1]))
    if source is None:
        buf = io.BytesIO()
        exact.save(buf, "PNG", optimize=True)
        return buf.getvalue(), alpha
    sx0, sy0, sx1, sy1 = source
    tx0, ty0, tx1, ty1 = target
    scale = ((tx1 - tx0) / max(1, sx1 - sx0) + (ty1 - ty0) / max(1, sy1 - sy0)) / 2
    piece = cut.crop(source)
    nw, nh = max(1, int(piece.width * scale)), max(1, int(piece.height * scale))
    piece = piece.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    cx, cy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
    canvas.alpha_composite(piece, (int(cx - nw / 2), int(cy - nh / 2)))
    buf = io.BytesIO()
    canvas.save(buf, "PNG", optimize=True)
    return buf.getvalue(), alpha


def object_box(alpha: np.ndarray) -> Tuple[float, float, float, float]:
    """Ko'rinadigan obyektning ramkadagi qutisi (0..1)."""
    box = _bbox(alpha, 24)
    if box is None:
        return 0.2, 0.2, 0.8, 0.8
    h, w = alpha.shape
    x0, y0, x1, y1 = box
    return x0 / w, y0 / h, x1 / w, y1 / h


def locate(ctx: Ctx, mid: str, rot: Sequence[float], picture_png: bytes, alpha: np.ndarray,
           labels: Sequence[str]) -> List[Tuple[float, float]]:
    """Har yozuv uchun model ramkasidagi nuqta (0..1). Vision javob bermasa — siluet chetidagi nuqtalar."""
    from services import katalog3d
    from services.pro3d import images

    key = (mid, tuple(round(a, 1) for a in rot), tuple(labels))
    if key in ctx.anchor_cache:
        return ctx.anchor_cache[key]
    small = np.asarray(Image.fromarray(alpha).resize((160, 160), Image.BILINEAR))
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        with open(path, "wb") as fh:
            fh.write(picture_png)
        pic = images.Picture(path=path, width=640, height=640, transparent=True, alpha=small)
        name = (katalog3d.katalog().get(mid) or {}).get("nom") or "object"
        points = images.locate(pic, f"a 3D model of {name}", list(labels))
        missing = [i for i, p in enumerate(points) if p is None]
        if missing:
            sides = ["left" if i % 2 == 0 else "right" for i in missing]
            rows = [0.25 + 0.5 * k / max(1, len(missing) - 1) if len(missing) > 1 else 0.5 for k in range(len(missing))]
            for i, p in zip(missing, images.edge_points(pic, sides, rows)):
                points[i] = p
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    ctx.anchor_cache[key] = [tuple(p) for p in points]
    return ctx.anchor_cache[key]


# ─────────────────────────────────────────────────────────────── 3D ob'ekt

def place_model(ctx: Ctx, slide, mid: str, x: float, y: float, size: float, rot: Sequence[float],
                picture_png: bytes) -> int:
    from services.med3d.pptx3d import CT_GLB, RT_MODEL3D, _model_xml, _next_id

    raw, lo, hi = ctx.glb(mid)
    pkg = slide.part.package
    part = ctx.k.parts.get(mid)
    if part is None:
        part = Part(pkg.next_partname("/ppt/media/model3d%d.glb"), CT_GLB, pkg, raw)
        ctx.k.parts[mid] = part
    rid_model = slide.part.relate_to(part, RT_MODEL3D)
    _, rid_png = slide.part.get_or_add_image_part(io.BytesIO(picture_png))
    tree = slide.shapes._spTree
    sid = _next_id(tree)
    node = etree.fromstring(_model_xml(sid, "!!m_" + mid[:24], int(Inches(x)), int(Inches(y)), int(Inches(size)),
                                       int(Inches(size)), rid_model, rid_png, lo, hi, rot, "studio"))
    for sppr in node.iter(qn("p:spPr")):
        ln = etree.SubElement(sppr, qn("a:ln"))
        etree.SubElement(ln, qn("a:noFill"))
    tree.append(node)
    ctx.credit(mid)
    return sid


# ─────────────────────────────────────────────────────────────── ko'rsatkichlar

def _text_h(text: str, w: float, pt: float) -> Tuple[float, int]:
    per_line = max(4, int((w - 0.22) / (pt * 0.53 / 72)))
    lines = 0
    for word_line in [text]:
        words, cur = word_line.split(), 0
        lines += 1
        for word in words:
            if cur and cur + 1 + len(word) > per_line:
                lines += 1
                cur = len(word)
            else:
                cur += (1 if cur else 0) + len(word)
    return lines * pt * 1.22 / 72 + 0.16, lines


def _slots(wanted: List[float], heights: List[float], top: float, bottom: float, gap: float = 0.1) -> List[float]:
    """Yozuvlarni anchor balandligiga yaqin, bir-birini bosmaydigan qilib joylaydi (tepa koordinatalari)."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    ys = [0.0] * len(wanted)
    cur = top
    for i in order:
        y = max(cur, wanted[i] - heights[i] / 2)
        ys[i] = y
        cur = y + heights[i] + gap
    overflow = cur - gap - bottom
    if overflow > 0:
        for i in order:
            ys[i] -= overflow
        floor = top
        for i in order:
            ys[i] = max(ys[i], floor)
            floor = ys[i] + heights[i] + gap
    return ys


def _palette(dark: bool) -> Dict[str, str]:
    if dark:
        return {"fill": "0F172A", "fill_alpha": 0.78, "text": "FFFFFF", "line": "E2E8F0", "dot": "38BDF8"}
    return {"fill": "FFFFFF", "fill_alpha": 0.92, "text": "0F172A", "line": "334155", "dot": "2563EB"}


def _alpha(shape, value: float) -> None:
    fill = shape.fill._xPr.find(qn("a:solidFill"))
    if fill is None:
        return
    clr = fill[0]
    for old in clr.findall(qn("a:alpha")):
        clr.remove(old)
    etree.SubElement(clr, qn("a:alpha")).set("val", str(int(value * 100000)))


def _label_w(text: str, limit: float) -> float:
    """Yozuv qutisining eni: bitta qatorga sig'sa — matn eni, aks holda `limit`; eng uzun so'z bo'linmaydi."""
    em = LABEL_PT * 0.6 / 72
    longest = max((len(w) for w in text.split()), default=1)
    want = len(text) * em + 0.34
    return min(max(longest * em + 0.34, min(want, limit)), max(limit, longest * em + 0.34))


def draw_labels(slide, labels: Sequence[str], anchors: Sequence[Tuple[float, float]], frame: Tuple[float, float, float],
                region: Tuple[float, float, float, float], dark: bool, obj=(0.1, 0.1, 0.9, 0.9)) -> List:
    """Yozuvlar obyektning ikki yonida (joy bo'lsa), chiziq bilan qismga ulanadi. Qaytaradi: [(chiziq, nuqta, quti)]."""
    mx, my, ms = frame
    rx, ry, rw, rh = region
    pal = _palette(dark)
    W = slide.part.package.presentation_part.presentation.slide_width / 914400
    left_edge, right_edge = mx + obj[0] * ms, mx + obj[2] * ms        # ko'rinadigan obyekt chetlari
    gap = 0.22
    lo, hi = max(0.1, rx), min(W - 0.15, rx + rw)          # yozuvlar faqat bo'sh hudud ichida (matn ustiga chiqmaydi)
    left_w = left_edge - gap - lo
    right_w = hi - (right_edge + gap)
    points = [(mx + ax * ms, my + ay * ms) for ax, ay in anchors]
    sides = []
    for (px, _py) in points:
        side = "left" if px < (left_edge + right_edge) / 2 else "right"
        if side == "left" and left_w < 1.0:
            side = "right"
        if side == "right" and right_w < 1.0:
            side = "left"
        sides.append(side)
    shapes = []
    top_y, bottom_y = max(0.1, min(ry, my + obj[1] * ms)), max(ry + rh, my + obj[3] * ms)
    for side in ("left", "right"):
        idx = [i for i, s in enumerate(sides) if s == side]
        if not idx:
            continue
        limit = min(2.4, left_w if side == "left" else right_w)
        if limit < 0.8:
            continue
        widths = [_label_w(labels[i], limit) for i in idx]
        heights = [_text_h(labels[i], w, LABEL_PT)[0] for i, w in zip(idx, widths)]
        tops = _slots([points[i][1] for i in idx], heights, top_y + 0.05, bottom_y - 0.05)
        for i, top, h, est_w in zip(idx, tops, heights, widths):
            text = labels[i]
            x = (left_edge - gap - est_w) if side == "left" else (right_edge + gap)
            px, py = points[i]
            ex = x + est_w if side == "left" else x
            ey = top + h / 2
            line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(ex), Inches(ey), Inches(px), Inches(py))
            line.line.color.rgb = RGBColor.from_string(pal["line"])
            line.line.width = Pt(1.25)
            line.name = f"g3d line {i + 1}"
            dot_r = 0.055
            dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(px - dot_r), Inches(py - dot_r), Inches(2 * dot_r),
                                         Inches(2 * dot_r))
            dot.fill.solid()
            dot.fill.fore_color.rgb = RGBColor.from_string(pal["dot"])
            dot.line.color.rgb = RGBColor.from_string("FFFFFF")
            dot.line.width = Pt(1)
            dot.name = f"g3d dot {i + 1}"
            box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(top), Inches(est_w), Inches(h))
            box.adjustments[0] = 0.35
            box.fill.solid()
            box.fill.fore_color.rgb = RGBColor.from_string(pal["fill"])
            _alpha(box, pal["fill_alpha"])
            box.line.color.rgb = RGBColor.from_string(pal["dot"])
            box.line.width = Pt(1)
            box.shadow.inherit = False
            box.name = f"g3d label {i + 1}"
            tf = box.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = Inches(0.1)
            tf.margin_top = tf.margin_bottom = Inches(0.04)
            para = tf.paragraphs[0]
            para.alignment = PP_ALIGN.CENTER
            run = para.add_run()
            run.text = text
            run.font.size = Pt(LABEL_PT)
            run.font.bold = True
            run.font.color.rgb = RGBColor.from_string(pal["text"])
            shapes.append((line, dot, box))
    return shapes


# ─────────────────────────────────────────────────────── o'tish va animatsiya

def add_morph(slide) -> bool:
    """Mijozning o'z o'tishi bo'lmasa — Morph (bir xil model qo'shni slaydlarda silliq suzadi)."""
    from services.global3d.slides import has_transition
    from services.pro3d.build import add_morph as _morph

    if has_transition(slide):
        return False
    _morph(slide)
    return True


def animate(slide, groups: List) -> None:
    """Yozuvlar o'tishdan keyin navbat bilan chiqadi — faqat slaydda mijozning o'z animatsiyalari bo'lmasa."""
    from services.pro3d.build import add_entrances

    if not groups or slide._element.find(qn("p:timing")) is not None:
        return
    steps = []
    for k, (line, dot, box) in enumerate(groups):
        delay = 350 + k * 260
        steps.extend([(dot, "zoom", delay), (line, "fade", delay), (box, "fade", delay + 60)])
    try:
        add_entrances(slide, steps)
    except Exception as exc:                                # noqa: BLE001
        log.debug("Yozuv animatsiyasi qo'shilmadi: %s", exc)


# ───────────────────────────────────────────────────────────── mualliflar

def _blank_layout(prs):
    best, fewest = prs.slide_layouts[0], 99
    for layout in prs.slide_layouts:
        count = len(layout.placeholders)
        if count < fewest:
            best, fewest = layout, count
    return best


def credits_slide(ctx: Ctx, dark: bool) -> None:
    """CC BY litsenziyasi muallifni ko'rsatishni talab qiladi — taqdimot oxirida bitta toza slayd."""
    if not ctx.credits:
        return
    prs = ctx.prs
    W, H = prs.slide_width / 914400, prs.slide_height / 914400
    slide = prs.slides.add_slide(_blank_layout(prs))
    for ph in list(slide.placeholders):
        ph._element.getparent().remove(ph._element)
    ink = "FFFFFF" if dark else "0F172A"
    soft = "CBD5E1" if dark else "475569"
    title = slide.shapes.add_textbox(Inches(W * 0.07), Inches(H * 0.08), Inches(W * 0.86), Inches(0.8))
    run = title.text_frame.paragraphs[0].add_run()
    run.text = CREDITS_TITLE.get(ctx.language, CREDITS_TITLE["en"])
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.color.rgb = RGBColor.from_string(ink)
    body = slide.shapes.add_textbox(Inches(W * 0.07), Inches(H * 0.08 + 1.0), Inches(W * 0.86), Inches(H * 0.7))
    tf = body.text_frame
    tf.word_wrap = True
    size = 13 if len(ctx.credits) <= 8 else 11 if len(ctx.credits) <= 14 else 9
    for k, line in enumerate(ctx.credits):
        para = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        r = para.add_run()
        r.text = "• " + line
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor.from_string(soft)
        para.space_after = Pt(4)
