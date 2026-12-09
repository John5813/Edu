"""Tayyor PPTX dagi 3D modelni saytda o'zgartirish: joyi, o'lchami va burilishi (aylantirish).

Saytdagi tahrirlash oynasi modelni brauzerda PowerPoint kamerasining o'zi bilan chizadi: qiymatlar shu yerda
PPTX ning o'zidan olinadi (`am3d:camera`, `am3d:trans`, ramka `p:xfrm`), shuning uchun saytda ko'rgani bilan
PowerPoint'da ochgani bir xil bo'ladi. Saqlashda faqat ramka (joy, o'lcham), `am3d:rot` va zaxira rasm
(3D ko'rsatmaydigan dasturlar uchun — brauzerda o'sha holatda chizilgan PNG) almashadi. Model nomi (`!!m_…`)
o'zgarmaydi — Morph o'tishlari ishlayveradi, model yangi holatlar orasida harakatlanadi.

Slayd tashqarisida kutib turgan nusxalar (Morph uchun uchib kiradigan/chiqadigan) tahrirlanmaydi.
"""
import io
import math
import zipfile
from typing import Dict, List, Optional, Tuple

from lxml import etree

AM3D = "http://schemas.microsoft.com/office/drawing/2017/model3d"
NS = {"am3d": AM3D,
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006"}
R_EMBED = "{%s}embed" % NS["r"]
UNIT = 36000000.0                     # PowerPoint 3D koordinatalari: 1 birlik
MAX_PNG = 6 * 1024 * 1024


class ModelEditError(ValueError):
    pass


def _open(path: str):
    from pptx import Presentation
    try:
        return Presentation(path)
    except Exception as exc:                                   # noqa: BLE001
        raise ModelEditError("Faylni ochib bo'lmadi.") from exc


def _slide(prs, number: int):
    if not 1 <= int(number) <= len(prs.slides):
        raise ModelEditError("Bunday sahifa yo'q.")
    return prs.slides[int(number) - 1]


def _frames(slide) -> List[Tuple[etree._Element, etree._Element]]:
    """(mc:AlternateContent, p:graphicFrame) — slayddagi 3D modellar."""
    out = []
    for alt in slide.shapes._spTree.iter("{%s}AlternateContent" % NS["mc"]):
        frame = alt.find("mc:Choice/p:graphicFrame", NS)
        if frame is not None and frame.find(".//am3d:model3d", NS) is not None:
            out.append((alt, frame))
    return out


def _num(el: Optional[etree._Element], attr: str, default: float = 0.0) -> float:
    try:
        return float(el.get(attr)) if el is not None and el.get(attr) is not None else default
    except ValueError:
        return default


def _ratio(el: Optional[etree._Element], default: float = 1.0) -> float:
    if el is None:
        return default
    n, d = _num(el, "n", default), _num(el, "d", 1.0) or 1.0
    return n / d


def _labels(slide, width: int, height: int) -> int:
    """Slayddagi ko'rsatkich yozuvlari (3D Anatomiya: `lbl_…`) — model burilsa, ular eski holatga qarab qoladi."""
    count = 0
    for shape in slide.shapes:
        if (shape.name or "").startswith("lbl_") and (shape.name or "").endswith("_line"):
            try:
                if int(shape.left) < width and int(shape.top) < height and int(shape.left) + int(shape.width) > 0:
                    count += 1
            except (TypeError, ValueError):
                continue
    return count


def slide_models(path: str, number: int) -> Dict:
    """Sahifadagi 3D modellar: ramka (slayd ulushida), burilish (gradus), kamera va GLB fayl nomi."""
    prs = _open(path)
    slide = _slide(prs, number)
    W, H = int(prs.slide_width), int(prs.slide_height)
    models = []
    for _alt, frame in _frames(slide):
        off, ext = frame.find("p:xfrm/a:off", NS), frame.find("p:xfrm/a:ext", NS)
        x, y, cx, cy = _num(off, "x"), _num(off, "y"), _num(ext, "cx"), _num(ext, "cy")
        if cx <= 0 or cy <= 0 or x + cx <= 0 or y + cy <= 0 or x >= W or y >= H:
            continue                                           # Morph uchun slayd tashqarisida kutib turgan nusxa
        model = frame.find(".//am3d:model3d", NS)
        rel = slide.part.rels.get(model.get(R_EMBED))
        if rel is None or rel.is_external:
            continue
        cam = model.find("am3d:camera", NS)
        trans = model.find("am3d:trans", NS)
        pre = trans.find("am3d:preTrans", NS) if trans is not None else None
        rot = trans.find("am3d:rot", NS) if trans is not None else None
        post = trans.find("am3d:postTrans", NS) if trans is not None else None
        scale = trans.find("am3d:scale", NS) if trans is not None else None
        name_el = frame.find("p:nvGraphicFramePr/p:cNvPr", NS)
        models.append({
            "id": int(name_el.get("id")), "name": name_el.get("name") or "",
            "x": x / W, "y": y / H, "w": cx / W, "h": cy / H,
            "rot": [round(_num(rot, a) / 60000.0, 3) for a in ("ax", "ay", "az")],
            "glb": rel.target_part.partname.split("/")[-1],
            "camera": {
                "z": _num(cam.find("am3d:pos", NS), "z", UNIT * 2) / UNIT if cam is not None else 2.0,
                "x": _num(cam.find("am3d:pos", NS), "x") / UNIT if cam is not None else 0.0,
                "y": _num(cam.find("am3d:pos", NS), "y") / UNIT if cam is not None else 0.0,
                "fov": _num(cam.find("am3d:perspective", NS), "fov", 2700000) / 60000.0 if cam is not None else 45.0},
            "mpu": _ratio(trans.find("am3d:meterPerModelUnit", NS) if trans is not None else None),
            "pre": [_num(pre, a) / UNIT for a in ("dx", "dy", "dz")],
            "post": [_num(post, a) / UNIT for a in ("dx", "dy", "dz")],
            "scale": [_ratio(scale.find(f"am3d:{a}", NS)) if scale is not None else 1.0 for a in ("sx", "sy", "sz")],
        })
    return {"slide": {"w": W, "h": H}, "models": models, "labels": _labels(slide, W, H) if models else 0}


def glb_bytes(path: str, name: str) -> bytes:
    """PPTX ichidagi `ppt/media/<name>` (faqat .glb) fayli."""
    if "/" in name or not name.endswith(".glb"):
        raise ModelEditError("Topilmadi.")
    with zipfile.ZipFile(path) as z:
        try:
            return z.read("ppt/media/" + name)
        except KeyError as exc:
            raise ModelEditError("Topilmadi.") from exc


def _set_xfrm(xfrm: Optional[etree._Element], x: int, y: int, cx: int, cy: int) -> None:
    if xfrm is None:
        return
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is not None:
        off.set("x", str(x))
        off.set("y", str(y))
    if ext is not None:
        ext.set("cx", str(cx))
        ext.set("cy", str(cy))


def _angle(value) -> int:
    v = float(value)
    if not math.isfinite(v):
        raise ModelEditError("Noto'g'ri burchak.")
    v = v % 360.0
    return int(round(v * 60000)) % 21600000


def apply(path: str, number: int, changes: List[Dict], pictures: Dict[int, bytes],
          hide_labels: bool = False) -> int:
    """`changes` — [{id, x, y, w, h (slayd ulushida), rot: [ax, ay, az] gradus}], `pictures` — {id: PNG}.
    Qaytaradi: nechta model o'zgardi. Ramka nisbati saqlanadi (kvadrat)."""
    prs = _open(path)
    slide = _slide(prs, number)
    W, H = int(prs.slide_width), int(prs.slide_height)
    frames = {int(f.find("p:nvGraphicFramePr/p:cNvPr", NS).get("id")): (alt, f) for alt, f in _frames(slide)}
    done = 0
    for change in changes or []:
        try:
            sid = int(change.get("id"))
        except (TypeError, ValueError):
            raise ModelEditError("Noto'g'ri model.")
        if sid not in frames:
            raise ModelEditError("Model topilmadi. Sahifani yangilab, qaytadan urinib ko'ring.")
        alt, frame = frames[sid]
        ext = frame.find("p:xfrm/a:ext", NS)
        old_cx, old_cy = _num(ext, "cx", 1), _num(ext, "cy", 1)
        try:
            fx, fy, fw = (float(change.get(k)) for k in ("x", "y", "w"))
        except (TypeError, ValueError):
            raise ModelEditError("Noto'g'ri o'lcham.")
        if not all(math.isfinite(v) for v in (fx, fy, fw)) or not 0.03 <= fw <= 1.5:
            raise ModelEditError("Model juda kichik yoki juda katta.")
        cx = int(round(fw * W))
        cy = int(round(cx * old_cy / old_cx))                  # nisbat o'zgarmaydi (PowerPoint ham qulflaydi)
        x, y = int(round(fx * W)), int(round(fy * H))
        if x + cx < cx * 0.25 or y + cy < cy * 0.25 or x > W - cx * 0.25 or y > H - cy * 0.25:
            raise ModelEditError("Model slayddan chiqib ketdi.")
        rot = change.get("rot") or [0, 0, 0]
        if len(rot) != 3:
            raise ModelEditError("Noto'g'ri burchak.")
        _set_xfrm(frame.find("p:xfrm", NS), x, y, cx, cy)
        model = frame.find(".//am3d:model3d", NS)
        _set_xfrm(model.find("am3d:spPr/a:xfrm", NS), 0, 0, cx, cy)
        viewport = model.find("am3d:objViewport", NS)
        if viewport is not None:
            viewport.set("viewportSz", str(max(cx, cy)))
        rot_el = model.find("am3d:trans/am3d:rot", NS)
        if rot_el is not None:
            for key, value in zip(("ax", "ay", "az"), rot):
                rot_el.set(key, str(_angle(value)))
        pic = alt.find("mc:Fallback/p:pic", NS)
        if pic is not None:
            _set_xfrm(pic.find("p:spPr/a:xfrm", NS), x, y, cx, cy)
        png = pictures.get(sid)
        if png:
            if len(png) > MAX_PNG or not png.startswith(b"\x89PNG"):
                raise ModelEditError("Rasm noto'g'ri.")
            _, rid = slide.part.get_or_add_image_part(io.BytesIO(png))
            olds = set()
            for blip in [model.find("am3d:raster/am3d:blip", NS),
                         pic.find("p:blipFill/a:blip", NS) if pic is not None else None]:
                if blip is not None:
                    if blip.get(R_EMBED) and blip.get(R_EMBED) != rid:
                        olds.add(blip.get(R_EMBED))
                    blip.set(R_EMBED, rid)
            for old in olds:
                try:
                    slide.part.drop_rel(old)                   # boshqa joyda ishlatilmasa — eski rasm fayldan ketadi
                except Exception:                              # noqa: BLE001
                    pass
        done += 1
    if hide_labels and done:
        for shape in list(slide.shapes):
            if (shape.name or "").startswith("lbl_"):
                el = shape._element
                el.getparent().remove(el)
    if done:
        prs.save(path)
    return done


def strip_models(src: str, dest: str) -> None:
    """Hamma 3D modellarsiz nusxa — tahrirlash oynasida slayd foni (model ustiga brauzerda jonli chiziladi)."""
    prs = _open(src)
    for slide in prs.slides:
        for alt, _frame in _frames(slide):
            alt.getparent().remove(alt)
    prs.save(dest)
