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
import re
from typing import Dict, List, Optional, Sequence, Tuple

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


def slide_models(path: str, number: int, outside: bool = False) -> Dict:
    """Sahifadagi 3D modellar: ramka (slayd ulushida), burilish (gradus), kamera va GLB fayl nomi.

    `outside` — slayd tashqarisida kutib turgan Morph nusxalari ham (`"out": True` bilan): PowerPoint model shu
    joydan uchib kiradi / shu joyga uchib chiqadi. Ko'rish sahifasidagi Morph uchun; tahrirlash oynasida ular yo'q."""
    prs = _open(path)
    slide = _slide(prs, number)
    W, H = int(prs.slide_width), int(prs.slide_height)
    models = []
    for _alt, frame in _frames(slide):
        off, ext = frame.find("p:xfrm/a:off", NS), frame.find("p:xfrm/a:ext", NS)
        x, y, cx, cy = _num(off, "x"), _num(off, "y"), _num(ext, "cx"), _num(ext, "cy")
        out = x + cx <= 0 or y + cy <= 0 or x >= W or y >= H
        if cx <= 0 or cy <= 0 or (out and not outside):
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
            "id": int(name_el.get("id")), "name": name_el.get("name") or "", **({"out": True} if out else {}),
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
    shown = [m for m in models if not m.get("out")]
    return {"slide": {"w": W, "h": H}, "models": models, "labels": _labels(slide, W, H) if shown else 0}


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


_GLOW = ("!!deco_", "!!shadow")          # model ortidagi nur (halo/dog') va ostidagi soya — model bilan birga yuradi


def _follow(slide, old: Tuple[int, int, int, int], new: Tuple[int, int, int, int], moved: set) -> None:
    """Model surilsa yoki kattalashsa, uning ortidagi nur va ostidagi soya ham shunga moslanadi. Ilgari ular eski
    joyida qolib, model yonida yetim ko'k dog' turardi. Markazi eski model ramkasi ichida (biroz kengroq) bo'lgan
    shakllargina — boshqa modelning nuri yoki slayd bezagi tegilmaydi."""
    ox, oy, ocx, ocy = old
    nx, ny, ncx, ncy = new
    if (ox, oy, ocx, ocy) == (nx, ny, ncx, ncy) or ocx <= 0 or ocy <= 0:
        return
    k = ncx / ocx
    pad_x, pad_y = ocx * 0.15, ocy * 0.15
    ocx_c, ocy_c = ox + ocx / 2, oy + ocy / 2
    ncx_c, ncy_c = nx + ncx / 2, ny + ncy / 2
    for shape in slide.shapes:
        name = shape.name or ""
        if not name.startswith(_GLOW) or shape.shape_id in moved:
            continue
        try:
            sx, sy, sw, sh = int(shape.left), int(shape.top), int(shape.width), int(shape.height)
        except (TypeError, ValueError):
            continue
        cx, cy = sx + sw / 2, sy + sh / 2
        if not (ox - pad_x <= cx <= ox + ocx + pad_x and oy - pad_y <= cy <= oy + ocy + pad_y):
            continue
        w, h = sw * k, sh * k
        mx, my = ncx_c + (cx - ocx_c) * k, ncy_c + (cy - ocy_c) * k
        shape.left, shape.top = int(round(mx - w / 2)), int(round(my - h / 2))
        shape.width, shape.height = int(round(w)), int(round(h))
        moved.add(shape.shape_id)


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
    moved: set = set()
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
        off = frame.find("p:xfrm/a:off", NS)
        old_box = (int(_num(off, "x")), int(_num(off, "y")), int(old_cx), int(old_cy))
        _set_xfrm(frame.find("p:xfrm", NS), x, y, cx, cy)
        _follow(slide, old_box, (x, y, cx, cy), moved)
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


# ───────────────────────────────────────────── modelni almashtirish

def _paragraph_replace(text_frame, old: str, new: str) -> bool:
    changed = False
    for para in text_frame.paragraphs:
        runs = list(para.runs)
        whole = "".join(r.text for r in runs)
        if not runs or old not in whole:
            continue
        text = whole.replace(old, new)
        if not text.strip(" •\u2022-—") and len(text_frame.paragraphs) > 1:   # yangi model o'zimizniki — qator olib tashlanadi
            para._p.getparent().remove(para._p)
        else:
            runs[0].text = text
            for run in runs[1:]:
                run.text = ""
        changed = True
    return changed


def _caption_fix(slide, olds: Sequence[str], new: str, box: Tuple[int, int, int, int], width: int, height: int) -> None:
    """Slayd ostidagi muallif yozuvida (`credit`) eski modelnikini yangisiga almashtiradi. Yozuv bo'lmasa va yangi
    model muallifni ko'rsatishni talab qilsa — modelning ostiga kichik yozuv qo'shiladi."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    boxes = [s for s in slide.shapes if getattr(s, "has_text_frame", False) and (s.name or "").startswith("credit")]
    for shape in boxes:
        whole = shape.text_frame.text
        old = next((o for o in olds if o and o in whole), "")
        if old:
            text = re.sub(r"\s{4,}", "   ", whole.replace(old, new)).strip()
            para = shape.text_frame.paragraphs[0]
            runs = list(para.runs)
            if runs:
                runs[0].text = text
                for run in runs[1:]:
                    run.text = ""
            return
    if not new:
        return
    if boxes:                                   # boshqa modellarning yozuvi bor — yoniga qo'shiladi
        runs = list(boxes[0].text_frame.paragraphs[0].runs)
        if runs and new not in boxes[0].text_frame.text:
            runs[-1].text = runs[-1].text + "   " + new
        return
    x, y, cx, cy = box
    w = max(cx, int(3 * 914400))
    x = max(0, min(x, width - w))
    top = min(y + cy + int(0.02 * 914400), height - int(0.36 * 914400))
    tb = slide.shapes.add_textbox(x, top, w, int(0.26 * 914400))
    tb.name = "credit"
    tf = tb.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = new
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x7A, 0x84, 0x9E)


def _credits_add(prs, line: str) -> None:
    """Mualliflar slaydiga yangi qator (eski model o'zimizniki bo'lib, ro'yxatda yo'q edi)."""
    import copy

    for sl in prs.slides:
        names = {s.name for s in sl.shapes}
        if "!!credits" not in names:
            continue
        body = next((s for s in sl.shapes if s.name == "!!body" and getattr(s, "has_text_frame", False)), None)
        if body is None or line in body.text_frame.text:
            return
        paras = body.text_frame.paragraphs
        last = max((i for i, p in enumerate(paras) if p.text.strip().startswith(("•", "\u2022"))), default=-1)
        if last < 0:
            return
        new = copy.deepcopy(paras[last]._p)
        paras[last]._p.addnext(new)
        runs = new.findall(".//a:r", NS)
        for i, r in enumerate(runs):
            t = r.find("a:t", NS)
            if t is not None:
                t.text = ("• " + line) if i == 0 else ""
        return


def swap(path: str, number: int, frame_id: int, data: bytes, png: bytes, new_key: str,
         credits: Sequence[Tuple[str, str]] = (), captions: Tuple[Sequence[str], str] = ((), ""),
         credit_add: str = "") -> int:
    """`number`-sahifadagi `frame_id` modelini boshqa GLB ga almashtiradi — shu model turgan HAMMA slaydlarda
    (Morph uchun slayd tashqarisidagi nusxalar ham), shunda o'tishlar buzilmaydi. Joy, o'lcham va burilish saqlanadi;
    kamera va masshtab yangi modelning o'lchamiga qarab qayta hisoblanadi. Eski modelning ko'rsatkich yozuvlari
    (`lbl_…`) olib tashlanadi — ular endi boshqa qismni ko'rsatardi. Mualliflar slaydi va izohdagi manba qatori
    (`credits` — [(eski, yangi)], to'liq qator avval) almashtiriladi. Qaytaradi: nechta 3D ob'ekt almashdi."""
    import numpy as np
    from pptx.opc.package import Part
    from services.med3d import glb as glbmod
    from services.med3d.pptx3d import CT_GLB, RT_MODEL3D, _FOV60K

    if not data or data[:4] != b"glTF":
        raise ModelEditError("Model fayli noto'g'ri.")
    prs = _open(path)
    slide = _slide(prs, number)
    target = None
    for _alt, frame in _frames(slide):
        el = frame.find("p:nvGraphicFramePr/p:cNvPr", NS)
        if int(el.get("id")) == int(frame_id):
            target = el.get("name") or ""
    if target is None:
        raise ModelEditError("Model topilmadi. Sahifani yangilab, qaytadan urinib ko'ring.")
    lo, hi = glbmod.bounds(data)
    lo, hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
    half, center = (hi - lo) / 2, (hi + lo) / 2
    mpu = 1.0 / (float((hi - lo).max()) or 1.0)
    radius = float(np.linalg.norm(half)) / (2 * float(half.max()) or 1.0)
    cam_z = int(radius / math.sin(math.radians(_FOV60K / 60000 / 2)) * UNIT)
    pre = [int(-c * mpu * UNIT) for c in center]
    new_name = "!!m_" + new_key[:24]
    package = prs.part.package
    part = Part(package.next_partname("/ppt/media/model3d%d.glb"), CT_GLB, package, data)
    W, H = int(prs.slide_width), int(prs.slide_height)
    count = 0
    for sl in prs.slides:
        rid_model = rid_png = None
        here = False
        place = None
        for alt, frame in _frames(sl):
            name_el = frame.find("p:nvGraphicFramePr/p:cNvPr", NS)
            if (name_el.get("name") or "") != target:
                continue
            if rid_model is None:
                rid_model = sl.part.relate_to(part, RT_MODEL3D)
            model = frame.find(".//am3d:model3d", NS)
            old_rid = model.get(R_EMBED)
            model.set(R_EMBED, rid_model)
            trans = model.find("am3d:trans", NS)
            if trans is not None:
                m_el = trans.find("am3d:meterPerModelUnit", NS)
                if m_el is not None:
                    m_el.set("n", str(int(mpu * 1000000)))
                    m_el.set("d", "1000000")
                p_el = trans.find("am3d:preTrans", NS)
                if p_el is not None:
                    for key, value in zip(("dx", "dy", "dz"), pre):
                        p_el.set(key, str(value))
            pos = model.find("am3d:camera/am3d:pos", NS)
            if pos is not None:
                pos.set("z", str(cam_z))
            name_el.set("name", new_name)
            pic = alt.find("mc:Fallback/p:pic", NS)
            if pic is not None:
                pic_name = pic.find("p:nvPicPr/p:cNvPr", NS)
                if pic_name is not None:
                    pic_name.set("name", new_name)
            off, ext = frame.find("p:xfrm/a:off", NS), frame.find("p:xfrm/a:ext", NS)
            x, y, cx, cy = _num(off, "x"), _num(off, "y"), _num(ext, "cx"), _num(ext, "cy")
            on_slide = cx > 0 and x + cx > 0 and y + cy > 0 and x < W and y < H
            if on_slide and place is None:
                place = (x, y, cx, cy)
            if on_slide and png:
                here = True
                if rid_png is None:
                    _, rid_png = sl.part.get_or_add_image_part(io.BytesIO(png))
                for blip in (model.find("am3d:raster/am3d:blip", NS),
                             pic.find("p:blipFill/a:blip", NS) if pic is not None else None):
                    if blip is not None:
                        blip.set(R_EMBED, rid_png)
            if old_rid and old_rid != rid_model:
                try:
                    sl.part.drop_rel(old_rid)
                except Exception:                              # noqa: BLE001
                    pass
            count += 1
        if here:
            for shape in list(sl.shapes):
                if (shape.name or "").startswith("lbl_"):
                    shape._element.getparent().remove(shape._element)
        if place is not None and (captions[0] or captions[1]):
            _caption_fix(sl, captions[0], captions[1], place, W, H)
    if not count:
        return 0
    pairs = [(a, b or "") for a, b in credits if a and a != b]
    for sl in prs.slides:
        frames = [shape.text_frame for shape in sl.shapes
                  if getattr(shape, "has_text_frame", False) and (shape.name or "") == "!!body"]
        if sl.has_notes_slide:
            frames.append(sl.notes_slide.notes_text_frame)
        for frame in frames:
            for old, new in pairs:
                if _paragraph_replace(frame, old, new):
                    break
    if credit_add:
        _credits_add(prs, credit_add)
    prs.save(path)
    return count


def model_key(name: str) -> str:
    """«!!m_<katalog id boshi>» → katalog id si (to'liq), topilmasa bo'sh qator."""
    if not (name or "").startswith("!!m_"):
        return ""
    head = name[4:]
    try:
        from services import katalog3d

        ids = [mid for mid in katalog3d.katalog() if mid[:24] == head[:24]]
    except Exception:                                          # noqa: BLE001
        return ""
    return ids[0] if len(ids) == 1 else ""
