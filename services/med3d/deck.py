"""Tibbiy 3D taqdimotni rejadan yig'adi: chapda matn, o'ngda 3D model, yorliq chiziqlari, Morph o'tishi.

Reja (keyinchalik AI tuzadi):

    {"scene": "skull",
     "slides": [
        {"title": "Bosh suyagi", "text": "...", "show": ["cranium", "mandible"], "rot": [0, 0, 0],
         "labels": ["frontal", "parietal_r", "mandible"]},
        {"title": "Pastki jag'", "text": "...", "show": ["mandible"], "rot": [70, 0, 0],
         "labels": ["incisors_lower", "molars_lower_l"], "exit": "up"}]}

- `show` — slaydda ko'rinadigan guruhlar; oldingi slaydda bo'lib, bunda yo'q guruh `exit` tomonga
  (sukut bo'yicha yuqoriga) slayddan chiqib ketadi — Morph uni silliq olib chiqadi.
- `focus` — kamera qaysi guruhlarga moslanadi (sukut — `show`); `rot` — gradus (X, Y, Z).
- Bir slayddagi hamma guruh bir xil ramka va aylanishda — qismlar bir-biriga aniq yopishadi.
"""
import logging
import math
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from services.pro3d.build import add_entrances, add_morph

from . import ASSETS_DIR, design, load_scene
from .camera import Camera, IdBuffer, sides
from .glb import bounds as glb_bounds
from .pptx3d import add_model3d

log = logging.getLogger(__name__)

W, H = 13.333, 7.5
MORPH_MS = 2200
HELPER_MS = 1300
PAL = dict(bg="0B1220", ink="F3F6FB", muted="9FB0C8", accent="38BDF8", pill="14213A", pill_ink="E8F3FF",
           line="38BDF8")
TEXT_BOX = (0.65, 0.75, 4.35)                  # x, y, eni — chapdagi matn ustuni
MODEL_REGION = (7.05, 0.6, 4.2, 6.3)           # yorliqlar bo'lsa: ikki yonida yorliq ustunlari
MODEL_REGION_WIDE = (5.4, 0.45, 7.5, 6.6)      # yorliqsiz slayd: model kattaroq
FILL = 0.9
# 3D ramka tomoni (dyuym) — PowerPoint juda katta ramkani sekinroq chizishi mumkin.
# Mayda organlarga yaqin plan berish uchun limit 40 dyuymgacha.
MAX_FRAME = 40.0
SCENE_FRAME_LIMIT = 26.0
LABEL_DPI = 80
LABEL_H, LABEL_GAP, LABEL_MAX_W = 0.36, 0.5, 3.0
LABEL_H2, LABEL_GAP2 = 0.54, 0.66              # ikki qatorli yorliq: o'zbekcha nom + lotincha nom
HIDDEN_SHARE = 0.08                            # organ yuzasining shundan kami ko'rinsa — yorliq qo'yilmaydi
ZOOM_LIMIT = 1.6                               # fokusga yaqinlashish: butun ko'rinishdan ko'pi bilan shuncha katta
LABEL_X_MIN, LABEL_X_MAX = 5.15, W - 0.2
ALERT = "E5483F"                               # zararlangan organ yorlig'i, chizig'i va rasmga strelka
EXITS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
# Chiqib ketishdagi qo'shimcha burilish (X, Y, Z gradus) va masshtab. Har burilish < 180° — Morph qaysi
# yo'nalishda aylantirishidan qat'i nazar aylanish yaqqol ko'rinadi; Z (ekran tekisligida) — buralish (spiral).
SPINS = {"down": ((55, -150, 165), 0.5), "up": ((-70, 120, -40), 0.7),
         "left": ((25, -165, -35), 0.8), "right": ((25, 165, 35), 0.8)}


def _wrap(angle: float) -> float:
    return angle - 360.0 if angle > 359.0 else (angle + 360.0 if angle < -359.0 else angle)


class Frame:
    """Bir slayddagi 3D ramka: markaz (dyuym), tomoni, aylanish."""

    def __init__(self, cx: float, cy: float, size: float, rot: Sequence[float]):
        self.cx, self.cy, self.size, self.rot = cx, cy, size, tuple(float(a) for a in rot)

    @property
    def left(self) -> float:
        return self.cx - self.size / 2

    @property
    def top(self) -> float:
        return self.cy - self.size / 2

    def to_slide(self, u: float, v: float) -> Tuple[float, float]:
        return self.cx + u * self.size, self.cy + v * self.size

    def moved_out(self, direction: str) -> "Frame":
        """Slayd tashqarisidagi joy — uchib chiqish/kirish uchun. Model to'g'ri chiziqda sirpanib ketmaydi: Morph
        burilishni ham oraliqlaydi, shuning uchun tashqaridagi nusxa boshqa burchakda va kichikroq turadi —
        pastga ketayotgan organ o'z o'qi atrofida buralib (spiral) uzoqlashadi, yon tomonga ketayotgani orqasiga
        aylanib, qiyshayib chiqadi. Kirishda xuddi shu harakat teskari: aylanib kelib, o'z holatiga yoziladi."""
        dx, dy = EXITS.get(direction, EXITS["up"])
        spin, shrink = SPINS.get(direction, SPINS["up"])
        size = self.size * shrink
        cx = self.cx + dx * (W + size) * 0.75 if dx else self.cx
        cy = -size / 2 - 0.4 if dy < 0 else (H + size / 2 + 0.4 if dy > 0 else self.cy)
        rot = tuple(_wrap(a + d) for a, d in zip(self.rot, spin))
        return Frame(cx, cy, size, rot)


def _pivot_frame(cam: Camera, frame: Frame, pivot) -> Tuple[float, float, float]:
    """Organ markazida aylanadigan model (`auto.centred_box`) uchun ramka: (chap, tepa, tomon) dyuymda.

    Sahna kamerasida organ markazi slaydning qayeriga tushsa, ramka markazi o'sha yerga qo'yiladi; perspektiva
    uchun tomoni organ chuqurligiga qarab tuzatiladi (kameraga yaqin organ — biroz katta). Natijada model
    slaydda avvalgidek turadi, lekin Morph uni organning o'z o'qi atrofida aylantiradi."""
    if pivot is None:
        return frame.left, frame.top, frame.size
    uv, depth = cam.project([pivot], frame.rot)
    size = frame.size * cam.distance / max(cam.distance - float(depth[0]), 1e-6)
    cx, cy = frame.to_slide(float(uv[0, 0]), float(uv[0, 1]))
    return cx - size / 2, cy - size / 2, size


def _text_boxes(lay) -> List[Tuple[float, float, float, float]]:
    """Kompozitsiyadagi matn joylari (x0, y0, x1, y1): sarlavha, matn va matn kartasi."""
    out = []
    for box in (lay.title, lay.body, lay.panel):
        if box:
            x, y, w, h = box
            out.append((x, y, x + w, y + h))
    return out


def _path_hits(cam: Camera, points, start: Frame, end: Frame, fading_out, fading_in, steps: int = 9) -> float:
    """Morph `start` → `end` yo'lida model matn ustidan qanchalik o'tadi (0 — umuman tegmaydi).

    Ketayotgan slayd matni so'nib boradi (og'irligi 1-t), kelayotganniki paydo bo'ladi (t)."""
    total = 0.0
    for k in range(1, steps):
        t = k / steps
        rot = tuple(a + (b - a) * t for a, b in zip(start.rot, end.rot))
        size = start.size + (end.size - start.size) * t
        cx, cy = start.cx + (end.cx - start.cx) * t, start.cy + (end.cy - start.cy) * t
        u0, v0, u1, v1 = cam.extent(points, rot)
        x0, y0, x1, y1 = cx + u0 * size, cy + v0 * size, cx + u1 * size, cy + v1 * size
        area = max((x1 - x0) * (y1 - y0), 1e-6)
        for boxes, weight in ((fading_out, 1 - t), (fading_in, t)):
            for bx0, by0, bx1, by1 in boxes:
                ox, oy = min(x1, bx1) - max(x0, bx0), min(y1, by1) - max(y0, by0)
                if ox > 0 and oy > 0:
                    total = max(total, weight * ox * oy / min(area, (bx1 - bx0) * (by1 - by0)))
    return total


def clear_way(items, prefer: Optional[str], fading_out, fading_in, arriving: bool = False) -> str:
    """Uchib chiqish/kirish yo'nalishi: model matn ustidan o'tmaydigani (rejissyor tanlagani — birinchi navbatda).

    items — [(kamera, nuqtalar, ramka)]: har ketayotgan (kelayotgan) model o'z ramkasi bilan. Ilgari yo'nalish
    tasodifiy edi: o'ngdagi model chapga ketsa (yoki chapdan kirsa), slayd bo'ylab chapdagi matn ustunining
    ustidan uchib o'tardi — Morph paytida «chegaradan chiqib ketgandek» ko'rinardi."""
    order = [prefer] if prefer in EXITS else []
    order += [w for w in ("up", "down", "right", "left") if w not in order]
    best, score = order[0], None
    for way in order:
        hit = 0.0
        for cam, points, frame in items:
            out = frame.moved_out(way)
            hit = max(hit, _path_hits(cam, points, out, frame, fading_out, fading_in) if arriving else
                      _path_hits(cam, points, frame, out, fading_out, fading_in))
        if hit <= 0.02:
            return way
        if score is None or hit < score:
            best, score = way, hit
    return best


def fit_frame(cam: Camera, points, rot, region, fill: float = FILL) -> Frame:
    u0, v0, u1, v1 = cam.extent(points, rot)
    rx, ry, rw, rh = region
    size = min(rw * fill / max(u1 - u0, 1e-6), rh * fill / max(v1 - v0, 1e-6), MAX_FRAME)
    return Frame(rx + rw / 2 - size * (u0 + u1) / 2, ry + rh / 2 - size * (v0 + v1) / 2, size, rot)


TEXT_EDGE = 5.15            # chapdagi matn ustuni shu yerda tugaydi — 3D model undan chapga o'tmasin


def keep_clear(cam: Camera, frame: Frame, focus_points, all_points, area=TEXT_EDGE) -> Frame:
    """Model matnga tegmasin: `area` — model chiqib turishi mumkin bo'lgan to'rtburchak (x0, y0, x1, y1).

    Matn chapda bo'lsa — model o'ngga, o'ngda bo'lsa — chapga, pastda bo'lsa — tepaga suriladi (fokusdagi organ
    slayddan chiqib ketmaguncha), bo'lmasa — fokus atrofida kichraytiriladi. Matn yo'q tomondan slayd chetidan
    chiqib turish mumkin (kesilgan "yaqin plan" ko'rinishi). Eski chaqiruv: `area` — chap chegara (son).
    """
    ax0, ay0, ax1, ay1 = (area, -9.0, 99.0, 99.0) if isinstance(area, (int, float)) else area
    for _ in range(14):
        u0, v0, u1, v1 = cam.extent(all_points, frame.rot)
        x0, y0 = frame.to_slide(u0, v0)
        x1, y1 = frame.to_slide(u1, v1)
        dx = ax0 - x0 if x0 < ax0 - 1e-3 else (ax1 - x1 if x1 > ax1 + 1e-3 else 0.0)
        dy = ay0 - y0 if y0 < ay0 - 1e-3 else (ay1 - y1 if y1 > ay1 + 1e-3 else 0.0)
        f0, g0, f1, g1 = cam.extent(focus_points, frame.rot)
        fx0, fy0 = frame.to_slide(f0, g0)
        fx1, fy1 = frame.to_slide(f1, g1)
        focus_inside = fx0 >= -0.05 and fy0 >= -0.05 and fx1 <= W + 0.05 and fy1 <= H + 0.05
        if not dx and not dy and focus_inside:
            return frame
        # Model joyga sig'adi (faqat bir chetidan chiqqan) — suriladi; ikkala chetidan chiqsa surish bir tomonni
        # tuzatib, ikkinchisini battar qiladi — kichraytiriladi.
        fits = x1 - x0 <= ax1 - ax0 + 1e-3 and y1 - y0 <= ay1 - ay0 + 1e-3
        if fits and fx0 + dx >= -0.1 and fx1 + dx <= W - 0.25 and fy0 + dy >= -0.2 and fy1 + dy <= H + 0.2:
            frame = Frame(frame.cx + dx, frame.cy + dy, frame.size, frame.rot)
            continue
        fu, fv = (f0 + f1) / 2, (g0 + g1) / 2
        fx, fy = frame.cx + fu * frame.size, frame.cy + fv * frame.size
        size = frame.size * 0.85
        frame = Frame(fx - fu * size, fy - fv * size, size, frame.rot)
    return frame


def _too_big(cam: Camera, frame: Frame, points) -> bool:
    """Kamera boshqa organga yaqinlashganda bu organ slayddan bir yarim barobar katta bo'lib ketadimi.

    Masalan, klapanlarga yaqinlashganda yonidagi aorta butun ekranni to'sib qo'yadi — bunday organ shu
    slayddan chiqariladi (Morph uni uchirib yuboradi), keyingi umumiy ko'rinishda qaytadi.
    """
    u0, v0, u1, v1 = cam.extent(points, frame.rot)
    return (u1 - u0) * frame.size > 1.5 * W or (v1 - v0) * frame.size > 1.5 * H


def _spread(ys: List[float], top: float, bottom: float, gap: float) -> List[float]:
    """Yorliqlarni anchor balandligiga yaqin, lekin ustma-ust tushmaydigan qilib joylaydi."""
    out = [min(max(y, top), bottom) for y in ys]
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] + gap)
    if out and out[-1] > bottom:
        out[-1] = bottom
        for i in range(len(out) - 2, -1, -1):
            out[i] = min(out[i], out[i + 1] - gap)
    return out


def _near(seg, point, tol: float = 0.13) -> bool:
    """Chiziq (seg) boshqa yorliq nuqtasi ustidan o'tadimi."""
    (x1, y1), (x2, y2), (px, py) = seg[0], seg[1], point
    dx, dy = x2 - x1, y2 - y1
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy or 1e-9)))
    return (x1 + t * dx - px) ** 2 + (y1 + t * dy - py) ** 2 < tol * tol


def _cross(a, b) -> bool:
    """Ikki chiziq kesishadimi."""
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    (p1, p2), (q1, q2) = a, b
    return (orient(p1, p2, q1) * orient(p1, p2, q2) < 0) and (orient(q1, q2, p1) * orient(q1, q2, p2) < 0)


def _untangle(edges: List[float], anchors: List[Tuple[float, float]], ys: List[float]) -> List[float]:
    """Chiziq qo'shni nuqta ustidan o'tsa, ikki yorliq o'rnini almashtiradi (kesishishlar kamaysa)."""
    def conflicts(order):
        segs = [((e, y), a) for e, y, a in zip(edges, order, anchors)]
        n = len(segs)
        over = sum(_near(segs[i], anchors[j]) for i in range(n) for j in range(n) if i != j)
        return over + sum(_cross(segs[i], segs[j]) for i in range(n) for j in range(i + 1, n))

    ys = list(ys)
    for _ in range(len(ys) * 2):
        best, swap = conflicts(ys), None
        for i in range(len(ys) - 1):
            trial = ys[:i] + [ys[i + 1], ys[i]] + ys[i + 2:]
            score = conflicts(trial)
            if score < best:
                best, swap = score, trial
        if swap is None:
            break
        ys = swap
    return ys


def _stop_before(start, target, outline, gap: float = 0.2) -> Tuple[float, float]:
    """Yorliqdan `target` ga (yopilgan organ joyiga) boradigan chiziq qayerda to'xtaydi: model siluetiga `gap`
    dyuym qolganda. Chiziq boshidanoq model ustida bo'lsa — yorliqdan qisqa strelka organ tomonga.
    outline — model piksel xaritasi (`IdBuffer`) yoki silueti nuqtalari (N×2, dyuym)."""
    (x0, y0), (x1, y1) = start, target
    length = math.hypot(x1 - x0, y1 - y0)
    if isinstance(outline, IdBuffer):
        near = lambda px, py: outline.near_model(px, py, gap)                     # noqa: E731
    else:
        if not len(outline):
            return x1, y1
        near = lambda px, py: float(np.min((outline[:, 0] - px) ** 2 + (outline[:, 1] - py) ** 2)) < gap * gap  # noqa: E731
    if length < 1e-6:
        return x1, y1
    steps = max(2, int(length / 0.03))
    for k in range(steps + 1):
        t = k / steps
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        if near(px, py):
            t = max(t - 0.05 / length, min(0.6 / length, 1.0))     # kamida 0.6 dyuymli strelka
            return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
    return x1, y1


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


# ───────────────────────────────────────────── yorliqlar

def _label_size(st, value: str, latin: str) -> Tuple[float, float, int, int]:
    """Yorliq (eni, bo'yi, nom shrifti, lotin shrifti)."""
    size = 11 if len(value) <= 24 else 10
    small = 9 if len(latin) <= 28 else 8
    name_w = len(value) * size * 0.56 / 72 + 0.36
    latin_w = len(latin) * small * 0.52 / 72 + 0.36 if latin else 0
    if st.label == "pill":
        width = min(LABEL_MAX_W, max(1.0, name_w, latin_w))
        return width, (LABEL_H2 if latin else LABEL_H), size, small
    # tag / plain: nom (kartochka yoki matn) va ostida lotincha nom
    width = min(LABEL_MAX_W, max(1.0, name_w, latin_w))
    return width, (0.34 + (0.24 if latin else 0)), size, small


def _draw_marker(slide, st, key: str, item: dict, dx: float = 0.0) -> List:
    """Savol slaydi: nom o'rniga raqamli doira (javoblar bosilganda chiqadi)."""
    d = 0.42
    x = item["x"] + item["w"] - d if item["side"] == "left" else item["x"]
    circle = design.shape(slide, f"lbl_{key}", MSO_SHAPE.OVAL, x + dx, item["y"] - d / 2, d, d, st.accent,
                          line=st.pill_line if not st.light else st.bg, line_pt=1.5)
    frame = circle.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    para = frame.paragraphs[0]
    para.alignment = PP_ALIGN.CENTER
    run = para.add_run()
    run.text = str(item["number"])
    run.font.name, run.font.size, run.font.bold = st.head_font, Pt(15), True
    run.font.color.rgb = _rgb(st.bg if not st.light else "FFFFFF")
    return [circle]


def _plain(value: str) -> str:
    return re.sub(r"[^\w]+", "", str(value or "").casefold())


def _second_name(name: str, latin: str) -> str:
    """Yorliqning ikkinchi (lotincha) qatori. Ingliz tilida ko'p nomlar lotinchasi bilan bir xil: «Aorta / Aorta»,
    «Sternum / Sternum» — bunda ikkinchi qator takror, u chiqmaydi."""
    a, b = _plain(name), _plain(latin)
    if not b or a == b or (len(b) >= 4 and b in a):
        return ""
    return latin


def _draw_label(slide, st, key: str, item: dict, dx: float = 0.0) -> List:
    """Bitta yorliq (nom va lotincha nom). dx — siljitish (oldingi slaydda slayd tashqarisidagi nusxa uchun).

    Qaytaradi: Morph bilan uchib kiradigan shakllar (kartochka, lotincha matn)."""
    if item.get("number"):
        return _draw_marker(slide, st, key, item, dx)
    x, y, w, h = item["x"] + dx, item["y"], item["w"], item["h"]
    size, small, value, latin = item["size"], item["small"], item["uz"], item["la"]
    align = PP_ALIGN.RIGHT if item["side"] == "left" else PP_ALIGN.LEFT
    shapes = []
    if st.label == "pill":
        pill = design.shape(slide, f"lbl_{key}", MSO_SHAPE.ROUNDED_RECTANGLE, x, y - h / 2, w, h, st.pill,
                            round_=st.pill_round if not latin else 0.35,
                            line=ALERT if item.get("alert") else st.pill_line,
                            line_pt=1.75 if item.get("alert") else 0.75)
        frame = pill.text_frame
        frame.margin_left = frame.margin_right = Inches(0.1)
        frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.word_wrap = False
        para = frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        run = para.add_run()
        run.text = value
        run.font.name, run.font.size, run.font.bold = st.body_font, Pt(size), True
        run.font.color.rgb = _rgb(st.pill_ink)
        if latin:
            second = frame.add_paragraph()
            second.alignment = PP_ALIGN.CENTER
            lat = second.add_run()
            lat.text = latin
            lat.font.name, lat.font.size, lat.font.italic = st.body_font, Pt(small), True
            lat.font.color.rgb = _rgb(st.latin if not st.light else st.body)
        shapes.append(pill)
        return shapes
    top = y - h / 2
    if st.label == "tag":
        tw = min(w, len(value) * size * 0.6 / 72 + 0.4)
        tx = x + w - tw if item["side"] == "left" else x
        tag = design.shape(slide, f"lbl_{key}", MSO_SHAPE.ROUNDED_RECTANGLE, tx, top, tw, 0.32,
                           ALERT if item.get("alert") else st.pill, round_=0.5)
        frame = tag.text_frame
        frame.margin_left = frame.margin_right = Inches(0.08)
        frame.margin_top = frame.margin_bottom = 0
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.word_wrap = False
        para = frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        run = para.add_run()
        run.text = value.upper()
        run.font.name, run.font.size, run.font.bold = st.head_font, Pt(size - 1), True
        run.font.color.rgb = _rgb(st.pill_ink)
        shapes.append(tag)
    else:                                    # plain: matn va ostida ingichka chiziq
        shapes.append(design.textbox(slide, f"lbl_{key}", x, top, w, 0.3, value, size=size + 1, color=st.ink,
                                     font=st.head_font, bold=True, align=align, anchor=MSO_ANCHOR.BOTTOM))
        shapes.append(design.shape(slide, f"lbl_{key}_rule", MSO_SHAPE.RECTANGLE, x, top + 0.31, w,
                                   0.03 if item.get("alert") else 0.012, ALERT if item.get("alert") else st.line))
    if latin:
        shapes.append(design.textbox(slide, f"lbl_{key}_la", x, top + 0.34, w, 0.24, latin, size=small,
                                     color=st.latin, font=st.body_font, italic=True, align=align))
    return shapes


def _connector(slide, st, key: str, start, end, alert: bool = False, hidden: bool = False) -> List:
    """Yorliq chizig'i va organdagi nuqta. hidden — organ boshqasi ortida: nuqta o'rniga strelka uchi (chiziq
    3D modelga yetmasdan to'xtaydi — "shu tomonda, orqada"). Ko'rsatkichning uchi hisoblangan anchor'ga aniq
    borishi uchun PowerPoint avtomatik egadigan elbow/curve o'rniga to'g'ri chiziq ishlatiladi."""
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(start[0]), Inches(start[1]),
                                      Inches(end[0]), Inches(end[1]))
    line.name = f"lbl_{key}_line"
    line.line.color.rgb = _rgb(ALERT if alert else st.line)
    line.line.width = Pt(1.75 if alert or hidden else 1.25)
    if hidden:
        line.line.dash_style = 4                 # MSO_LINE.DASH
        tail = etree.SubElement(line.line._get_or_add_ln(), qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
        return [line]
    dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(end[0] - 0.06), Inches(end[1] - 0.06), Inches(0.12),
                                 Inches(0.12))
    dot.name = f"lbl_{key}_dot"
    dot.fill.solid()
    dot.fill.fore_color.rgb = _rgb(ALERT if alert else (st.accent if not st.light else st.line))
    dot.line.color.rgb = _rgb(st.bg if st.light else "FFFFFF")
    dot.line.width = Pt(1)
    dot.shadow.inherit = False
    return [dot, line]


def _labels(cam: Camera, scene: dict, frame: Frame, keys: Sequence[str], visible: Sequence[str],
            model_box: Tuple[float, float, float, float], st, lay, offsets: Dict[str, Tuple[float, float]]
            ) -> List[Tuple[str, dict]]:
    """Yorliqlar joyi: [(kalit, {x, y, w, h, side, ax, ay, ...})]. Chizilmaydi — chizish `_draw_label` da."""
    known = scene["labels"]
    items = []
    alerts = set()                               # zararlangan organ yorliqlari (qizil)
    hidden: set = set()                          # boshqa organ ortidagi organlar — strelka
    outline: Dict[str, object] = {}              # ular uchun model silueti (piksel xaritasi yoki nuqtalar)
    x_lo, x_hi = lay.labels_x
    # Aniq yuza (avtomatik sahnalar): piksel xaritasi — har pikselda qaysi organ ko'rinadi.
    buf = None
    if all("surface" in scene["groups"][g] for g in visible if g in scene["groups"]):
        layers = []
        for g in visible:
            gx, gy = offsets.get(g, (0.0, 0.0))
            for organ, pts in scene["groups"][g]["surface"]:
                uv, z = cam.project(pts, frame.rot)
                layers.append(((g, organ), frame.cx + gx + uv[:, 0] * frame.size,
                               frame.cy + gy + uv[:, 1] * frame.size, z))
        buf = IdBuffer(layers, W, H, dpi=LABEL_DPI)
    for key in keys:
        info = known.get(key)
        if not info or info["group"] not in visible:
            log.warning("med3d: yorliq tashlab ketildi: %s", key)
            continue
        ox, oy = offsets.get(info["group"], (0.0, 0.0))
        # Birlashgan modelda (bir nechta organ — bitta GLB) to'suvchilar yorliqning o'zida beriladi.
        others = info.get("occluders") or [p for g in visible if g != info["group"] for p in scene["groups"][g]["samples"]]
        radius = 0.12 / frame.size
        if buf is not None:
            covered = False
        else:
            covered = bool(others) and cam.visible_share(info["samples"], frame.rot, others, radius) < HIDDEN_SHARE
        # Uzun organ (qizilo'ngach, aorta) qisman slayddan chiqib turishi mumkin: nuqta slayd ichidagi qismidan.
        pts = np.asarray(info["samples"], float)
        uv, _ = cam.project(pts, frame.rot)
        sx, sy = frame.cx + ox + uv[:, 0] * frame.size, frame.cy + oy + uv[:, 1] * frame.size
        inside = (sx >= x_lo) & (sx <= x_hi) & (sy >= 0.15) & (sy <= H - 0.15)
        if inside.sum() >= 3:
            pts = pts[inside]
        exact = None
        if buf is not None:
            exact = buf.anchor((info["group"], info.get("organ")))
            spot = None if exact is None else (0.0, 0.0)
        else:
            spot = None if covered else cam.anchor(pts, frame.rot, others, radius)
        if spot is None:
            # Organ boshqasi ortida: chiziq sirtdagi nuqtaga emas (u boshqa organ ustiga tushardi), organ turgan
            # tomonga strelka bo'lib boradi va 3D modelga yetmasdan to'xtaydi (`_stop_before`).
            parts = sides(pts)
            near = max(parts, key=lambda part: float(cam.project(part, frame.rot)[1].mean()))
            u, v = (float(c) for c in cam.project(near, frame.rot)[0].mean(axis=0))
            hidden.add(key)
            if buf is not None:
                outline[key] = buf
                ax, ay = frame.cx + ox + u * frame.size, frame.cy + oy + v * frame.size
                name = re.sub(r"\s*\([^)]*\)", "", info["uz"]).strip() or info["uz"]
                if x_lo <= ax <= x_hi and 0.15 <= ay <= H - 0.15:
                    items.append((key, name, ax, ay, _second_name(name, info.get("la", ""))))
                    if info.get("alert"):
                        alerts.add(key)
                continue
            sil = []
            for g in visible:
                gx, gy = offsets.get(g, (0.0, 0.0))
                guv, _ = cam.project(scene["groups"][g]["samples"], frame.rot)
                sil.append(np.stack([frame.cx + gx + guv[:, 0] * frame.size, frame.cy + gy + guv[:, 1] * frame.size], 1))
            if info.get("occluders"):
                guv, _ = cam.project(info["occluders"], frame.rot)
                sil.append(np.stack([frame.cx + ox + guv[:, 0] * frame.size, frame.cy + oy + guv[:, 1] * frame.size], 1))
            outline[key] = np.vstack(sil)
        elif exact is not None:
            u, v = (exact[0] - frame.cx - ox) / frame.size, (exact[1] - frame.cy - oy) / frame.size
        else:
            u, v = spot
        ax, ay = frame.cx + ox + u * frame.size, frame.cy + oy + v * frame.size
        if not (x_lo <= ax <= x_hi and 0.15 <= ay <= H - 0.15):
            log.warning("med3d: yorliq nuqtasi slayddan tashqarida, qo'yilmadi: %s", key)
            continue
        # Yorliqda qavs ichidagi izoh kerak emas: "Yelka bo'g'imi (kapsula va boylamlar)" → "Yelka bo'g'imi" —
        # uzun yorliq tor ustunga sig'may, o'z nuqtasining ustiga chiqib qolardi.
        name = re.sub(r"\s*\([^)]*\)", "", info["uz"]).strip() or info["uz"]
        items.append((key, name, ax, ay, _second_name(name, info.get("la", ""))))
        if info.get("alert"):
            alerts.add(key)
    if not items:
        return []
    left, top, right, bottom = model_box
    mid = (left + right) / 2
    y_lo, y_hi = lay.labels_y
    out = []
    for side in ("left", "right"):
        col = sorted((it for it in items if (it[2] < mid) == (side == "left")), key=lambda it: it[3])
        if not col:
            continue
        sizes = [_label_size(st, it[1], it[4]) for it in col]
        tallest = max(h for _, h, _, _ in sizes)
        gap = tallest + 0.14
        widths = [w for w, _, _, _ in sizes]
        if side == "left":
            edges = [max(x_lo + wd, min(left - 0.3, it[2] - 0.5)) for it, wd in zip(col, widths)]
        else:
            edges = [min(x_hi - wd, max(right + 0.3, it[2] + 0.5)) for it, wd in zip(col, widths)]
        # Yorliq yonida joy yetmasa (nuqta slayd chetiga yaqin) — yorliq nuqtaning ustiga chiqib uni yopardi:
        # bunday yorliq nuqtadan yuqoriroqqa (sig'masa — pastroqqa) qo'yiladi, chiziq qiya tushadi.
        targets = []
        for it, edge, (w, h, _, _) in zip(col, edges, sizes):
            ax, ay = it[2], it[3]
            covers = edge > ax - 0.3 if side == "left" else edge < ax + 0.3
            if covers:
                lift = h / 2 + 0.4
                ay = ay - lift if ay - lift - h / 2 >= y_lo else ay + lift
            targets.append(ay)
        order = sorted(range(len(col)), key=lambda k: targets[k])
        col = [col[k] for k in order]
        sizes = [sizes[k] for k in order]
        widths = [widths[k] for k in order]
        edges = [edges[k] for k in order]
        targets = [targets[k] for k in order]
        ys = _spread(targets, y_lo + tallest / 2, y_hi - tallest / 2, gap)   # yorliq to'liq chegarada
        ys = _untangle(edges, [(it[2], it[3]) for it in col], ys)
        for (key, uz, ax, ay, la), ly, edge, (w, h, size, small) in zip(col, ys, edges, sizes):
            x = edge - w if side == "left" else edge
            start = (edge, ly) if st.label != "plain" else (edge, ly - h / 2 + 0.32)
            if st.label == "tag":
                start = (edge, ly - h / 2 + 0.16)
            item = dict(uz=uz, la=la, x=x, y=ly, w=w, h=h, size=size, small=small, side=side,
                        start=start, ax=ax, ay=ay, alert=key in alerts)
            if key in hidden:
                item["hidden"] = True
                item["tip"] = _stop_before(start, (ax, ay), outline[key])
            out.append((key, item))
    return out


# ───────────────────────────────────────────── matn ustuni

PICTURE_LAYOUTS = ("chap_matn", "ong_matn", "karta")    # matn ustunida rasmga joy bor kompozitsiyalar
PIC_H = 2.05                                            # kasallik rasmi kartasi balandligi (16:9)
STAGE_NAMES = {
    "uz": {"anatomy": "Anatomiya", "disease": "Kasallik", "diagnosis": "Tashxis", "treatment": "Davolash",
           "summary": "Xulosa"},
    "ru": {"anatomy": "Анатомия", "disease": "Заболевание", "diagnosis": "Диагностика", "treatment": "Лечение",
           "summary": "Итоги"},
    "en": {"anatomy": "Anatomy", "disease": "Disease", "diagnosis": "Diagnosis", "treatment": "Treatment",
           "summary": "Summary"},
    "kk": {"anatomy": "Анатомия", "disease": "Ауру", "diagnosis": "Диагностика", "treatment": "Емдеу",
           "summary": "Қорытынды"},
}


def _picture_of(data: dict) -> str:
    """Slayd rasmi: kasallik ko'rinishi (zararlangan joydan strelka bilan) yoki davolash tasviri (strelkasiz)."""
    return data.get("picture_path") or data.get("scene_path") or ""


def _has_picture(data: dict, lay) -> bool:
    path = _picture_of(data)
    return bool(path) and os.path.exists(path) and lay.key in PICTURE_LAYOUTS and not data.get("_no_picture")


BODY_SMALLEST = 11.0          # matn shu o'lchamdan kichraymaydi (sig'masa — avval rasm olib tashlanadi)
BODY_LAST_RESORT = 9.5        # rasmsiz ham sig'masa — shu o'lchamgacha
PAGE_GAP = 0.12               # matn va sahifa raqami orasidagi bo'sh joy


def _page_spot(lay) -> Tuple[float, float]:
    """Sahifa raqami joyi. «pastki» da ilgari tepada (model ustida) edi — endi sarlavha ostida, pastda."""
    return (0.65, H - 0.45) if lay.key == "pastki" else (0.65, H - 0.62)


def _body_room(data: dict, lay, picture: bool, top: float = 0.0) -> Tuple[float, float, float, float]:
    """Matn qutisi: rasm bo'lsa uning tepasigacha, sahifa raqami ustida tugaydi. top — tepadan band joy (muqovada
    mijoz ismi va guruhi)."""
    bx, by, bw, bh = lay.body
    by, bh = by + top, bh - top
    if picture:                                          # rasm matn ostida — matn qisqaroq joyda
        bh = bh - PIC_H - 0.3
    if data.get("latin"):
        by, bh = by + 0.42, bh - 0.42
    fx, fy = _page_spot(lay)
    if bx < fx + 1.2 and fx < bx + bw:                   # sahifa raqami matn ustunining ostida
        bh = min(bh, fy - PAGE_GAP - by)
    return bx, by, bw, max(bh, 0.4)


def _trim_to_fit(text: str, w: float, h: float, size: float, font: str, line: float) -> str:
    """Eng kichik o'lchamda ham sig'masa — oxirgi gap/band olib tashlanadi (matn sahifa raqami yoki rasm
    ustiga chiqqandan ko'ra qisqa matn yaxshiroq). Bittadan kam qolmaydi."""
    parts = [p for p in str(text or "").split("\n") if p.strip()]
    if len(parts) == 1:
        parts = re.split(r"(?<=[.!?;])\s+", parts[0])
        joiner = " "
    else:
        joiner = "\n"
    while len(parts) > 1 and not design.fit_text(joiner.join(parts), w, h, size, size, line, font)[1]:
        parts.pop()
    return joiner.join(parts)


def plan_body(data: dict, lay, st, top: float = 0.0) -> Tuple[str, Tuple[float, float, float, float], float]:
    """Matn qayerga va qanday o'lchamda yoziladi. Sig'masa: kasallik rasmi olib tashlanadi, keyin o'lcham
    kichrayadi, oxiri — matn qisqaradi. Qaytaradi: (matn, quti, o'lcham). `data["_no_picture"]` belgilanadi."""
    text = data.get("text", "")
    line = 1.25 + 0.06
    picture = _has_picture(data, lay)
    box = _body_room(data, lay, picture, top)
    size, ok = design.fit_text(text, box[2], box[3], lay.body_size, BODY_SMALLEST, line, st.body_font)
    if not ok and picture:
        data["_no_picture"] = True
        box = _body_room(data, lay, False, top)
        size, ok = design.fit_text(text, box[2], box[3], lay.body_size, BODY_SMALLEST, line, st.body_font)
    if not ok:
        size, ok = design.fit_text(text, box[2], box[3], BODY_SMALLEST, BODY_LAST_RESORT, line, st.body_font)
    if not ok:
        text = _trim_to_fit(text, box[2], box[3], BODY_LAST_RESORT, st.body_font, line)
        size = BODY_LAST_RESORT
    return text, box, size


def _picture_box(lay) -> Tuple[float, float, float, float]:
    bx, by, bw, bh = lay.body
    w = min(bw, PIC_H * 16 / 9)
    return bx, by + bh - PIC_H, w, PIC_H


def _picture(slide, st, lay, path: str, target: Optional[Tuple[float, float]], lang: str) -> List:
    """Kasallik rasmi (AI chizgan, 16:9 ga kesiladi) matn ostida va zararlangan joydan unga strelka.
    Qaytaradi: o'tishdan keyin paydo bo'ladigan shakllar (strelka)."""
    from PIL import Image

    x, y, w, h = _picture_box(lay)
    design.shape(slide, "!!pic_frame", MSO_SHAPE.ROUNDED_RECTANGLE, x - 0.05, y - 0.05, w + 0.1, h + 0.1, ALERT,
                 round_=0.06)
    pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    pic.name = "!!pic"
    with Image.open(path) as im:
        iw, ih = im.size
    want = w / h
    if iw / ih > want:                                    # keng — yon tomonlari kesiladi
        cut = (1 - want * ih / iw) / 2
        pic.crop_left = pic.crop_right = cut
    else:
        cut = (1 - iw / ih / want) / 2
        pic.crop_top = pic.crop_bottom = cut
    if target is None:
        return []
    tx, ty = target
    ex = x + w + 0.05 if tx > x + w else x - 0.05         # rasmning zararlangan joyga qaragan cheti
    ey = min(max(ty, y + 0.25), y + h - 0.25)
    arrow = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(tx), Inches(ty), Inches(ex), Inches(ey))
    arrow.name = "!!pic_arrow"
    arrow.line.color.rgb = _rgb(ALERT)
    arrow.line.width = Pt(2.25)
    arrow.line.dash_style = 4                            # MSO_LINE.DASH — rasm "kattalashtirilgan ko'rinish"
    ln = arrow.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    ring = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(tx - 0.17), Inches(ty - 0.17), Inches(0.34), Inches(0.34))
    ring.name = "!!pic_ring"
    ring.fill.background()
    ring.line.color.rgb = _rgb(ALERT)
    ring.line.width = Pt(2)
    ring.shadow.inherit = False
    return [ring, arrow]


def _text_column(slide, data: dict, number: int, total: int, source: str, st, lay, lang: str = "uz",
                 author: str = "") -> List:
    tx, ty, tw, th = lay.title
    from services import author_mark
    from services.premium_presentation.html_slides import _CREDIT_LABEL

    credit, rows = "", 0
    if number == 0 and author:                           # mijoz ismi (va guruh · OTM): muqovada, sarlavha ostida
        name, extra = author_mark.split(author)
        label = _CREDIT_LABEL.get(lang, _CREDIT_LABEL['en' if lang.startswith('x-') else 'uz'])
        credit = "\n".join(x for x in (f"{label}: {name}" if name else "", extra) if x)
        rows = credit.count("\n") + 1 if credit else 0
    gap = lay.body[1] - (ty + th)
    below = lay.body[0] < tx + tw                        # matn sarlavha ostida (bir ustunda)
    reserve = max(0.0, 0.3 * rows + 0.12 - gap) if rows and below else 0.0   # matn shuncha pastroqdan boshlanadi
    text, (bx, by, bw, bh), body_size = plan_body(data, lay, st, reserve)
    if data.get("latin"):                                # kasallikning lotincha nomi — matn ustida, kursivda
        design.textbox(slide, "!!latin", bx, by - 0.47, bw, 0.36, data["latin"], size=lay.body_size + 1,
                       smallest=10, color=st.accent, font=st.head_font, italic=True)
    if lay.panel:
        px, py, pw, ph = lay.panel
    else:                                     # boshqa kompozitsiyada panel slayd tashqarisida kutib turadi
        px, py, pw, ph = -6.0, 0.45, 5.05, 6.6
    design.shape(slide, "!!panel", MSO_SHAPE.ROUNDED_RECTANGLE, px, py, pw, ph, st.panel, alpha=st.panel_alpha,
                 round_=0.06, shadow=(st.shadow, st.panel_shadow) if st.panel_shadow else None)
    ax, ay = lay.accent
    design.shape(slide, "!!accent", MSO_SHAPE.ROUNDED_RECTANGLE, ax, ay, 0.9, 0.07, st.accent, round_=0.5)
    if data.get("stage"):                                # kasallik taqdimoti: bo'lim nomi (anatomiya → davolash)
        names = STAGE_NAMES.get(lang, STAGE_NAMES["en"])
        design.textbox(slide, "!!stage", ax + 1.05, ay - 0.13, 3.2, 0.22, names.get(data["stage"], ""), size=10,
                       color=ALERT if data["stage"] in ("disease", "diagnosis") else st.accent, font=st.body_font,
                       bold=True, caps=True)
    title = design.textbox(slide, "!!title", tx, ty, tw, th, data.get("title", ""), size=lay.title_size,
                           smallest=20, color=st.ink, font=st.head_font, bold=True, line=1.04, caps=st.title_caps)
    body = design.textbox(slide, "!!body", bx, by, bw, bh, text, size=body_size, color=st.body,
                          font=st.body_font, line=1.25)
    fx, fy = _page_spot(lay)
    design.textbox(slide, "!!page", fx, fy, 1.2, 0.3, f"{number + 1:02d} / {total:02d}", size=10, color=st.muted,
                   font=st.body_font)
    if credit:
        author_mark.mark(design.textbox(slide, "!!author", tx, ty + th + 0.02, tw, 0.3 * rows, credit, size=13,
                                        smallest=9, color=st.accent, font=st.body_font, bold=True))
    # Manba (litsenziya talabi: BodyParts3D — CC BY 4.0, Z-Anatomy — CC BY-SA 4.0): izohda, fayl xususiyatlarida
    # va taqdimot oxiridagi mualliflar slaydida (`design.credits_slide`).
    slide.notes_slide.notes_text_frame.text = f"3D: {source}"
    return [title, body]


_CNVPR_NAME = etree.XPath("./*/p:cNvPr/@name",
                          namespaces={"p": "http://schemas.openxmlformats.org/presentationml/2006/main"})


def _answers_timing(slide, auto_steps, click_steps) -> None:
    """Animatsiya: `auto_steps` o'tishdan keyin o'zi, `click_steps` — bosilganda (savol slaydidagi javoblar)."""
    from services.premium_presentation import slide_anim

    def group(steps, cid, first_click):
        xml = []
        for n, (shape, kind, delay) in enumerate(steps):
            part, used = slide_anim._effect(cid, shape.shape_id, kind, delay)
            if first_click and n == 0:
                part = part.replace('nodeType="withEffect"', 'nodeType="clickEffect"', 1)
            xml.append(part)
            cid += used
        return "".join(xml), cid

    auto_xml, cid = group(auto_steps, 7, False)
    click_xml, cid = group(click_steps, cid + 2, True)
    pars = []
    if auto_xml:
        pars.append('<p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="indefinite"/>'
                    '<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
                    f'<p:par><p:cTn id="4" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
                    f'{auto_xml}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')
    if click_xml:
        pars.append('<p:par><p:cTn id="5" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>'
                    '<p:childTnLst><p:par><p:cTn id="6" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
                    f'<p:childTnLst>{click_xml}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')
    builds = "".join(f'<p:bldP spid="{sh.shape_id}" grpId="0"/>' for sh, _, _ in auto_steps + click_steps
                     if etree.QName(sh._element).localname == "sp" and sh.has_text_frame and sh.text_frame.text.strip())
    xml = (f'<p:timing {slide_anim.P_NS}><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" '
           f'nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" '
           f'nodeType="mainSeq"><p:childTnLst>{"".join(pars)}</p:childTnLst></p:cTn>'
           f'<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
           f'<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>'
           f'</p:seq></p:childTnLst></p:cTn></p:par></p:tnLst>'
           f'{"<p:bldLst>" + builds + "</p:bldLst>" if builds else ""}</p:timing>')
    node = etree.fromstring(xml)
    ext = slide._element.find(qn("p:extLst"))
    if ext is not None:
        ext.addprevious(node)
    else:
        slide._element.append(node)


def _answer_card(slide, st, lay, items: List[Tuple[str, dict]]):
    """Savol slaydidagi javoblar kartasi (bosilganda chiqadi): 1 — Jigar (Hepar) ..."""
    bx, by, bw, bh = lay.body
    lines = [f"{it['number']}  —  {it['uz']}" + (f"  ·  {it['la']}" if it["la"] else "") for _, it in
             sorted(items, key=lambda kv: kv[1]["number"])]
    card = design.shape(slide, "!!answers", MSO_SHAPE.ROUNDED_RECTANGLE, bx - 0.15, by - 0.1, bw + 0.3,
                        min(bh + 0.2, 0.45 + 0.36 * len(lines)), st.panel if not st.light else "FFFFFF", alpha=0.97,
                        round_=0.08, line=st.accent, line_pt=1)
    frame = card.text_frame
    frame.margin_left = frame.margin_right = Inches(0.2)
    frame.margin_top = Inches(0.12)
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.word_wrap = True
    for n, line in enumerate(lines):
        para = frame.paragraphs[0] if n == 0 else frame.add_paragraph()
        para.space_after = Pt(4)
        run = para.add_run()
        run.text = line
        run.font.name, run.font.size, run.font.bold = st.body_font, Pt(14), n >= 0
        run.font.color.rgb = _rgb(st.ink if not st.light else st.ink)
    return card


def _overlap(a, b, pad: float = 0.0) -> bool:
    return a[0] < b[2] - pad and b[0] < a[2] - pad and a[1] < b[3] - pad and b[1] < a[3] - pad


def quality(lay, model_box, labels: List[Tuple[str, dict]], text_boxes, focus_box=None) -> List[str]:
    """Sifat nazorati (slayd yig'ilgach): yorliqlar bir-biriga, matnga tegmasin, model matn ustiga chiqmasin;
    fokusdagi organ slayddan chiqib ketmasin va juda kichik bo'lmasin, yorliq chizig'i model ustiga tushsin."""
    issues = []
    if focus_box is not None:
        fx0, fy0, fx1, fy1 = focus_box
        if fx0 < -0.05 or fy0 < -0.05 or fx1 > W + 0.05 or fy1 > H + 0.05:
            issues.append("fokus slayddan chiqib ketgan")
        rx, ry, rw, rh = lay.region
        if max(fx1 - fx0, fy1 - fy0) < 0.3 * min(rw, rh):
            issues.append("fokus juda kichik")
    mx0, my0, mx1, my1 = model_box
    for k, it in labels:
        if it.get("hidden") or focus_box is None:       # portlashda bo'laklar ramkadan siljigan
            continue
        if not (mx0 - 0.1 <= it["ax"] <= mx1 + 0.1 and my0 - 0.1 <= it["ay"] <= my1 + 0.1):
            issues.append(f"yorliq chizig'i modeldan tashqarida: {k}")
    rects = [(k, (it["x"], it["y"] - it["h"] / 2, it["x"] + it["w"], it["y"] + it["h"] / 2)) for k, it in labels]
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if _overlap(rects[i][1], rects[j][1], 0.02):
                issues.append(f"yorliqlar ustma-ust: {rects[i][0]} / {rects[j][0]}")
    for k, r in rects:
        for name, t in text_boxes:
            if _overlap(r, t, 0.05):
                issues.append(f"yorliq matnga tegadi: {k} / {name}")
    for k, (x0, y0, x1, y1) in rects:              # yorliq o'z nuqtasini (yoki boshqasinikini) yopmasin
        for k2, it2 in labels:
            if not it2.get("hidden") and x0 - 0.05 <= it2["ax"] <= x1 + 0.05 and y0 - 0.05 <= it2["ay"] <= y1 + 0.05:
                issues.append(f"yorliq nuqtani yopadi: {k} / {k2}")
    for name, t in text_boxes:
        if _overlap(model_box, t, 0.35):
            issues.append(f"model matnga tegadi: {name}")
    return issues


def _send_back(slide) -> None:
    """Bezaklar, panel va soya — eng orqada (fon ustida, 3D model ortida)."""
    tree = slide.shapes._spTree
    anchor = tree.find(qn("p:grpSpPr"))
    back = []
    for el in list(tree):
        names = _CNVPR_NAME(el)
        if names and (names[0].startswith("!!deco_") or names[0] in ("!!panel", "!!shadow")):
            back.append(el)
    for el in reversed(back):
        anchor.addnext(el)


def _model_name(scene_key: str, group: str, main: str) -> str:
    # Morph faqat bir xil nomli modellarni bog'laydi. Boshqa sahnadagi model (boshqa chegara qutisi)
    # bilan bog'lanmasligi uchun nomda sahna ham bor; asosiy sahnada — qisqa nom.
    return f"!!m3d_{group}" if scene_key == main else f"!!m3d_{scene_key}_{group}"


def _explode_offsets(cam: Camera, groups: dict, show: Sequence[str], frame: Frame, factor: float
                     ) -> Dict[str, Tuple[float, float]]:
    """Ajralish (portlash): har organ umumiy markazdan o'z tomoniga suriladi (dyuymda)."""
    if not factor or len(show) < 2:
        return {}
    centers = {g: cam.project(groups[g]["samples"], frame.rot)[0].mean(axis=0) for g in show}
    mid = np.mean(list(centers.values()), axis=0)
    out = {}
    for g, c in centers.items():
        d = (c - mid) * frame.size
        n = float(np.hypot(*d)) or 1.0
        push = factor * (0.6 + n)                 # yaqin turganlar ham ajralsin
        out[g] = (float(d[0] / n * push), float(d[1] / n * push))
    return out


def build(plan: dict, out_path: str, *, assets_dir: str = ASSETS_DIR, scenes: Optional[Dict[str, dict]] = None,
          share: bool = True, credits: bool = True) -> str:
    """Reja → PPTX. Slayd o'z sahnasini `scene` bilan tanlashi mumkin (sukut — rejaning `scene`).

    scenes — xotirada tayyorlangan sahnalar (avtomatik tizim): {kalit: {bbox_min, bbox_max, source,
    groups: {g: {samples, glb}}, labels}}; berilmasa — `assets_dir` dagi tayyor sahnalar o'qiladi.
    share — bir xil GLB slaydlar orasida bitta faylga yoziladi (taqdimot hajmi bir necha barobar kichik).
    credits — oxirida 3D model mualliflari slaydi (CC BY talabi).

    Rejada `style` (design.STYLES) va har slaydda ixtiyoriy: `layout` (design.LAYOUTS), `deco` (bezak varianti),
    `explode` (organlar ajralishi, 0 — yo'q), `enter`/`exit` (uchib kirish/chiqish tomoni).
    """
    main = plan["scene"]
    st = design.style(plan.get("style"))
    seed = int(plan.get("seed") or 0)
    ready = scenes or {}
    scenes = {}
    cams: Dict[str, Camera] = {}
    glbs: Dict[Tuple[str, str], bytes] = {}
    parts: Optional[Dict] = {} if share else None

    def use(key: str) -> dict:
        if key not in scenes:
            scenes[key] = ready[key] if key in ready else load_scene(key, assets_dir)
            cams[key] = Camera(scenes[key]["bbox_min"], scenes[key]["bbox_max"])
            for g, info in scenes[key]["groups"].items():
                if "glb" in info:
                    glbs[(key, g)] = info["glb"]
                else:
                    with open(os.path.join(scenes[key]["dir"], info["file"]), "rb") as fh:
                        glbs[(key, g)] = fh.read()
        return scenes[key]

    organ_cams: Dict[Tuple[str, str], Camera] = {}

    def organ_cam(k: str, g: str) -> Camera:
        """Modelning o'z kamerasi (GLB chegarasi bo'yicha — PowerPoint ham shunday ko'radi)."""
        if (k, g) not in organ_cams:
            organ_cams[(k, g)] = Camera(*glb_bounds(glbs[(k, g)]))
        return organ_cams[(k, g)]

    def organ_frame(k: str, g: str, frame: Frame) -> Frame:
        """Sahna ramkasidagi model — o'z markazidagi ramkada (uchib chiqish/kirish shu ramkadan hisoblanadi)."""
        left, top, side = _pivot_frame(cams[k], frame, scenes[k]["groups"][g].get("pivot"))
        return Frame(left + side / 2, top + side / 2, side, frame.rot)

    # 1-bosqich: har slaydning sahnasi, ramkasi va ko'rinadigan organlari.
    slides = plan["slides"]
    plans = []
    # Joyida almashish (yordamchi slayd) shu slayd kamerasini oladi: unda qo'shiladigan organlar ham matnga
    # tegmasligi uchun kadr oldindan ular bilan birga hisoblanadi.
    later: Dict[int, List[str]] = {}
    for j, s in enumerate(slides):
        if s.get("frame_of") is not None:
            root = s["frame_of"]
            while slides[root].get("frame_of") is not None:
                root = slides[root]["frame_of"]
            later.setdefault(root, []).extend(s.get("show") or [])
    for index, data in enumerate(slides):
        key = data.get("scene") or main
        scene, cam = use(key), cams[key]
        groups = scene["groups"]
        lay = design.layout(data.get("layout"))
        show = [g for g in (data.get("show") or list(groups)) if g in groups]
        focus = [g for g in (data.get("focus") or show) if g in show] or show
        labels = list(data.get("labels") or [])
        region = lay.region if labels else lay.wide
        points = data.get("focus_points") or [p for g in focus for p in groups[g]["samples"]]
        if data.get("frame_of") is not None:         # kamera aynan oldingi slayddagidek (joyida almashish)
            frame = plans[data["frame_of"]]["frame"]
            lay = plans[data["frame_of"]]["layout"]
        else:
            rot = data.get("rot") or (0, 0, 0)
            everything = [p for g in show for p in groups[g]["samples"]]
            extra = [p for g in later.get(index, []) if g in groups and g not in show for p in groups[g]["samples"]]
            frame = fit_frame(cam, points, rot, region, lay.fill)
            # Tayanch suyaklar (bo'g'im slaydida) yaqinlashish chegarasini belgilamaydi: bo'g'imga yaqindan qaraladi.
            whole = fit_frame(cam, data.get("whole_points") or everything, rot, region, lay.fill)
            if frame.size > whole.size * lay.zoom_limit:     # haddan tashqari yaqin: qo'shni organlar kesiladi
                f0, g0, f1, g1 = cam.extent(points, rot)
                fx, fy = frame.to_slide((f0 + f1) / 2, (g0 + g1) / 2)
                size = whole.size * lay.zoom_limit
                frame = Frame(fx - (f0 + f1) / 2 * size, fy - (g0 + g1) / 2 * size, size, rot)
            if data.get("zoom"):                         # harakat: yaqinlashish / uzoqlashish (fokus atrofida)
                f0, g0, f1, g1 = cam.extent(points, rot)
                fx, fy = frame.to_slide((f0 + f1) / 2, (g0 + g1) / 2)
                size = min(frame.size * float(data["zoom"]), MAX_FRAME, whole.size * lay.zoom_limit * 1.3)
                frame = Frame(fx - (f0 + f1) / 2 * size, fy - (g0 + g1) / 2 * size, size, rot)
            frame = keep_clear(cam, frame, points, everything + extra, lay.area)
        show = [g for g in show if g in focus or not _too_big(cam, frame, groups[g]["samples"])]
        offsets = _explode_offsets(cam, groups, show, frame, float(data.get("explode") or 0))
        plans.append({"key": key, "scene": scene, "cam": cam, "frame": frame, "show": show, "layout": lay,
                      "labels": labels, "offsets": offsets,
                      "names": {_model_name(key, g, main): (key, g) for g in show}})

    # 2-bosqich: slaydlar. Har o'tishda hamma narsa harakatlanadi: model, matn, bezaklar; ketayotgan organ
    # slayddan uchib chiqadi, keladigani chetdan uchib kiradi, yorliqlar yon tomondan suzib kiradi.
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    built = []
    quality_log: List[Tuple[int, List[str]]] = []
    total = sum(1 for s in slides if not s.get("auto"))
    for index, (data, cur) in enumerate(zip(slides, plans)):
        key, scene, cam, frame, show = cur["key"], cur["scene"], cur["cam"], cur["frame"], cur["show"]
        lay, offsets = cur["layout"], cur["offsets"]
        slide = prs.slides.add_slide(blank)
        design.background(slide, st)
        groups = scene["groups"]
        vis_points = [p for g in show for _, surface in groups[g].get("surface", ()) for p in surface]
        if not vis_points:
            vis_points = [p for g in show for p in groups[g]["samples"]]
        u0, v0, u1, v1 = cam.extent(vis_points, frame.rot)
        model_box = (*frame.to_slide(u0, v0), *frame.to_slide(u1, v1))
        variant = data.get("deco") if data.get("deco") is not None else seed * 31 + index
        design.draw_deco(slide, design.deco_specs(st, lay, int(variant), model_box))
        design.ground_shadow(slide, st, model_box)
        # Yordamchi (avtomatik o'tadigan) slaydlar raqamga kirmaydi va MATNSIZ: ular faqat modelni yangi joyga
        # olib o'tadi. Matn qo'yilsa, telefon ilovalari, WPS va oddiy ko'rishda (avtomatik o'tish ishlamaydi)
        # mijoz keyingi slayd matnini ketma-ket 2-3 marta ko'radi — mantiq uzilgandek. Slayd-shouda esa eski matn
        # so'nadi, model joyini almashtiradi va yangi matn paydo bo'ladi.
        number = sum(1 for s in slides[:index] if not s.get("auto"))
        if data.get("auto"):
            slide.notes_slide.notes_text_frame.text = f"3D: {scene['source']}"
        else:
            _text_column(slide, data, number, total, scene["source"], st, lay, plan.get("language") or "uz",
                         plan.get("author") or "")

        placed = set(cur["names"])
        # fade — bu slaydga o'tishda organlar uchib kelmaydi, o'z joyida asta almashadi (Morph o'zi so'ndiradi).
        if index and not data.get("fade"):           # oldingi slayddan ketayotganlar
            before = plans[index - 1]
            leaving = [(name, k, g) for name, (k, g) in before["names"].items() if name not in placed]
            items = [(organ_cam(k, g), before["scene"]["groups"][g]["samples"], organ_frame(k, g, before["frame"]))
                     for name, k, g in leaving]
            way = (data.get("exit") or "up") if before["key"] == key else (data.get("exit") or "left")
            if items:
                way = clear_way(items, way, _text_boxes(before["layout"]), _text_boxes(lay))
            for (name, k, g), (_, _, own) in zip(leaving, items):
                out = own.moved_out(way)               # organning o'z ramkasi — slayddan to'liq chiqadi
                add_model3d(slide, glbs[(k, g)], name, out.left, out.top, out.size, out.rot, parts,
                            lights=st.lights)
                placed.add(name)
        if index + 1 < len(plans) and not slides[index + 1].get("fade"):   # keyingilari — hozircha tashqarida
            after = plans[index + 1]
            arriving = [(name, k, g) for name, (k, g) in after["names"].items() if name not in placed]
            items = [(organ_cam(k, g), after["scene"]["groups"][g]["samples"], organ_frame(k, g, after["frame"]))
                     for name, k, g in arriving]
            way = slides[index + 1].get("enter") or ("down" if after["key"] == key else "right")
            if items:
                way = clear_way(items, way, _text_boxes(lay), _text_boxes(after["layout"]), arriving=True)
            for (name, k, g), (_, _, own) in zip(arriving, items):
                incoming = own.moved_out(way)
                add_model3d(slide, glbs[(k, g)], name, incoming.left, incoming.top, incoming.size,
                            incoming.rot, parts, lights=st.lights)
                placed.add(name)
        # Har model alohida qatlam: PowerPoint ular orasida chuqurlikni solishtirmaydi. Uzoqdagisi avval
        # (orqaga), yaqinidagisi keyin qo'yiladi.
        def depth(item):
            k, g = item[1]
            return float(np.median(cams[k].project(scenes[k]["groups"][g]["samples"], frame.rot)[1]))
        for name, (k, g) in sorted(cur["names"].items(), key=depth):
            ox, oy = offsets.get(g, (0.0, 0.0))
            left, top, side = _pivot_frame(cams[k], frame, scenes[k]["groups"][g].get("pivot"))
            add_model3d(slide, glbs[(k, g)], name, left + ox, top + oy, side, frame.rot, parts,
                        lights=st.lights)

        placed_labels = _labels(cam, scene, frame, cur["labels"], show, model_box, st, lay, offsets)
        steps, fly = [], []
        for i, (lkey, item) in enumerate(placed_labels):
            drawn = _draw_label(slide, st, lkey, item)
            extras = _connector(slide, st, f"{lkey}_slide{index + 1}", item["start"],
                                item.get("tip") or (item["ax"], item["ay"]),
                                item.get("alert", False), item.get("hidden", False))
            delay = 250 + (i // 3) * 220
            if index:                                # kartochka Morph bilan yon tomondan suzib keladi
                fly.append((lkey, item))
                steps += [(s, "fade", delay + 500) for s in extras]
            else:
                steps += [(s, "fade", delay) for s in drawn + extras]
        if _has_picture(data, lay) and not data.get("auto"):   # kasallik rasmi (yordamchi slaydda — yo'q)
            sick = [it for _, it in placed_labels if it.get("alert")]
            target = (sick[0].get("tip") or (sick[0]["ax"], sick[0]["ay"])) if sick else None
            if not data.get("picture_path"):         # davolash tasviri — zararlangan joyga strelka yo'q
                target = None
            steps += [(s, "fade", 900) for s in _picture(slide, st, lay, _picture_of(data), target,
                                                          plan.get("language") or "uz")]
        if fly and built:
            prev_slide, prev_names = built[-1]
            for lkey, item in fly:
                if f"lbl_{lkey}" in prev_names:      # oldingi slaydda ham bor — Morph o'zi suradi
                    continue
                dx = -(item["x"] + item["w"] + 0.4) if item["side"] == "left" else (W - item["x"] + 0.4)
                _draw_label(prev_slide, st, lkey, item, dx)
        bx, by, bw, bh = lay.body
        tx, ty, tw, th = lay.title
        f0, g0, f1, g1 = cam.extent(data.get("focus_points") or vis_points, frame.rot)
        focus_box = (*frame.to_slide(f0, g0), *frame.to_slide(f1, g1))
        boxes = [("sarlavha", (tx, ty, tx + tw, ty + th)), ("matn", (bx, by, bx + bw, by + bh))]
        if _has_picture(data, lay):
            px, py, pw, ph = _picture_box(lay)
            boxes.append(("rasm", (px, py, px + pw, py + ph)))
        issues = quality(lay, model_box, placed_labels, boxes,
                         None if data.get("explode") else focus_box)
        if issues:
            log.warning("med3d sifat (%d-slayd, %s): %s", index + 1, lay.key, "; ".join(issues))
        quality_log.append((index, issues))
        if steps:
            add_entrances(slide, steps)
        _send_back(slide)
        design.clear_text(slide)
        if index:
            # Yordamchi (joyida almashish, yig'ilish) o'tishlar qisqaroq — ketma-ket kelganda harakat sust tuyulmasin.
            add_morph(slide, HELPER_MS if data.get("auto") else MORPH_MS)
            if data.get("auto"):                     # yordamchi slayd: o'tish tugashi bilan keyingisiga o'tadi
                for node in slide._element.iter("{http://schemas.openxmlformats.org/presentationml/2006/main}transition"):
                    node.set("advClick", "0")
                    node.set("advTm", "0")
        built.append((slide, {f"lbl_{k}" for k, _ in placed_labels}))

    sources = sorted({p["scene"]["source"] for p in plans})
    prs.core_properties.comments = "3D: " + "; ".join(sources)
    # CC BY / CC BY-SA muallifni ko'rsatishni talab qiladi: oxirida bitta toza slayd (raqamlanmaydi).
    # O'zimiz yasagan (mikro) modellar ro'yxatga kirmaydi.
    from .lugat import SOURCES as OWN

    lines = []
    for source in sources:
        for part in source.split("; "):
            if part and part != OWN.get("mikro") and design.license_line(part) not in lines:
                lines.append(design.license_line(part))
    if credits and design.credits_slide(prs, st, lines, plan.get("language") or "en") is not None:
        add_morph(prs.slides[-1], HELPER_MS)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    prs.save(out_path)
    LAST_QUALITY[:] = quality_log
    return out_path


LAST_QUALITY: List[Tuple[int, List[str]]] = []     # oxirgi `build` ning sifat hisoboti (test va log uchun)


DEMO_PLAN = {
    "scene": "skull",
    "slides": [
        {"title": "Bosh suyagi",
         "text": "Bosh suyagi miya qutisi va yuz suyaklaridan iborat. U miyani himoya qiladi, sezgi "
                 "a'zolari va chaynov apparatiga tayanch bo'ladi. Pastki jag' — bosh suyagining yagona "
                 "harakatchan suyagi.",
         "show": ["cranium", "mandible"], "rot": [0, 0, 0],
         "labels": ["frontal", "parietal_r", "temporal_l", "zygomatic_r", "nasal", "maxilla_l", "mandible"]},
        {"title": "Pastki jag' suyagi",
         "text": "Pastki jag' chakka suyagi bilan bo'g'im hosil qiladi va chaynashda harakatlanadi. "
                 "Yuqoridan qaraganda tishlar taqasimon ravoq bo'lib joylashgan: oldinda kesuv tishlar, "
                 "yonlarida qoziq va oziq tishlar.",
         "show": ["mandible"], "rot": [70, 0, 0], "exit": "up",
         "labels": ["incisors_lower", "canine_lower_l", "premolars_lower_l", "molars_lower_r"]},
        {"title": "Yon tomondan ko'rinish",
         "text": "Qismlar qayta birlashganda bosh suyagining yon tomoni ko'rinadi: chakka suyagi, ensa "
                 "suyagi va pastki jag'ning chakka-pastki jag' bo'g'imi.",
         "show": ["cranium", "mandible"], "rot": [0, 90, 0],
         "labels": ["frontal", "parietal_r", "temporal_r", "occipital", "zygomatic_r", "mandible"]},
    ],
}
