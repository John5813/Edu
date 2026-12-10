"""Tayyor PPTX ichidagi matnni saytda qo'lda tahrirlash (3D va Klassik taqdimotlar).

Zamonaviy taqdimot HTML sahifalardan qayta yig'iladi (`manual_edit`); 3D va Klassik taqdimotlarda esa manba —
PPTX faylning o'zi. Shu sababli matn to'g'ridan-to'g'ri PPTX dagi matn bloklarida almashtiriladi: shrift, rang,
o'lcham va joylashuv birinchi bo'lak (run) dan saqlanadi; 3D modellar, Morph o'tishlari va rasmlarga tegilmaydi
(python-pptx o'zi tanimagan qismlarni o'zgarishsiz saqlaydi).

Blok slayd ichidagi `shape_id` bilan topiladi (guruh ichidagilar ham) — u faylni saqlagandan keyin o'zgarmaydi.
"""
import copy
import re
from typing import Dict, Iterator, List, Optional, Tuple

MAX_TEXT = 2000


class TextEditError(ValueError):
    pass


def _shapes(shapes) -> Iterator:
    for shape in shapes:
        if getattr(shape, "shape_type", None) == 6 and hasattr(shape, "shapes"):     # guruh
            yield from _shapes(shape.shapes)
        else:
            yield shape


def _kind(shape, index: int, slide) -> str:
    """Brauzerdagi yorliq uchun: sarlavha, matn yoki kichik yozuv."""
    try:
        if shape.is_placeholder and shape.placeholder_format.type in (1, 3):     # TITLE, CENTER_TITLE
            return "title"
    except Exception:
        pass
    name = (shape.name or "").lower()
    if name.startswith("lbl_"):                  # 3D taqdimot: organ yorlig'i («Ascending aorta») — matn emas
        return "label"
    if name in ("!!body", "!!latin"):
        return "text"
    if "title" in name or "sarlavha" in name or name == "!!credits":
        return "title"
    size = 0
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            if run.font.size:
                size = max(size, run.font.size.pt)
    if size >= 26:
        return "title"
    return "text" if len(shape.text_frame.text) > 40 or size >= 14 else "label"


def _off_slide(shape, width: int, height: int) -> bool:
    """Blok butunlay slayd tashqarisida: 3D taqdimotda Morph uchun kutib turgan yorliqlar (keyingi slaydda uchib
    kiradi). Ular sahifada ko'rinmaydi — tahrirlash ro'yxatida turib mijozni chalg'itmasin."""
    try:
        left, top = int(shape.left or 0), int(shape.top or 0)
        right, bottom = left + int(shape.width or 0), top + int(shape.height or 0)
    except (TypeError, ValueError):
        return False
    return bool(width and height) and (right <= 0 or bottom <= 0 or left >= width or top >= height)


def _editable(slide) -> List:
    found = []
    if any((shape.name or "") == "!!credits" for shape in slide.shapes):
        return found                 # 3D model mualliflari slaydi: litsenziya talabi — o'zgartirilmaydi
    prs = slide.part.package.presentation_part.presentation
    width, height = int(prs.slide_width or 0), int(prs.slide_height or 0)
    for shape in _shapes(slide.shapes):
        if not getattr(shape, "has_text_frame", False) or not shape.has_text_frame:
            continue
        top_level = shape._element.getparent().tag.endswith("}spTree")    # guruh ichidagilar guruhga nisbatan
        if top_level and _off_slide(shape, width, height):
            continue
        text = shape.text_frame.text.strip()
        if not text or text.isdigit() or len(text) <= 1:      # bo'sh bloklar va sahifa raqamlari
            continue
        if (shape.name or "") in ("!!page", "!!num") or re.fullmatch(r"\d+\s*/\s*\d+", text):   # «03 / 08»
            continue
        found.append(shape)
    return found


def slide_texts(pptx_path: str, number: int) -> List[Dict]:
    """`number`-sahifadagi tahrirlanadigan matnlar: [{id, kind, text}] (yuqoridan pastga, chapdan o'ngga)."""
    from pptx import Presentation

    prs = Presentation(pptx_path)
    if not 1 <= number <= len(prs.slides):
        raise TextEditError("Bunday sahifa yo'q.")
    slide = prs.slides[number - 1]
    width, height = int(prs.slide_width or 1), int(prs.slide_height or 1)
    shapes = sorted(_editable(slide), key=lambda s: (int(s.top or 0), int(s.left or 0)))
    return [{"id": int(s.shape_id), "kind": _kind(s, i, slide), "text": s.text_frame.text,
             **_place(s, width, height)} for i, s in enumerate(shapes)]


def _place(shape, width: int, height: int) -> Dict:
    """Brauzerda matnni slaydning o'zida tahrirlash uchun: joyi (slayd ulushida), shrift o'lchami (pt), tekislash.
    Guruh ichidagi shakl (koordinatasi guruhga nisbatan) — joysiz: u faqat ro'yxatda tahrirlanadi."""
    out: Dict = {}
    if shape._element.getparent().tag.endswith("}spTree"):
        try:
            x, y = int(shape.left or 0), int(shape.top or 0)
            w, h = int(shape.width or 0), int(shape.height or 0)
            if w > 0 and h > 0:
                out["box"] = [round(x / width, 5), round(y / height, 5), round(w / width, 5), round(h / height, 5)]
        except (TypeError, ValueError):
            pass
    size, align, bold = 0.0, "left", False
    for paragraph in shape.text_frame.paragraphs:
        if paragraph.alignment is not None and int(paragraph.alignment) in (2, 3):
            align = "center" if int(paragraph.alignment) == 2 else "right"
        for run in paragraph.runs:
            if run.font.size and not size:
                size = run.font.size.pt
                bold = bool(run.font.bold)
    out.update(size=size or 14.0, align=align, bold=bold)
    return out


def _set_text(text_frame, value: str) -> None:
    """Matnni almashtiradi, birinchi bo'lak ko'rinishini saqlaydi. Qatorlar — alohida paragraflar."""
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    paragraphs = list(text_frame.paragraphs)
    # Yetmagan paragraflar oxirgisidan nusxa olinadi (marker va uslubi bilan).
    while len(paragraphs) < len(lines):
        last = paragraphs[-1]._p
        clone = copy.deepcopy(last)
        last.addnext(clone)
        paragraphs = list(text_frame.paragraphs)
    for paragraph in paragraphs[len(lines):]:            # ortiqchalari olib tashlanadi
        paragraph._p.getparent().remove(paragraph._p)
    for paragraph, line in zip(text_frame.paragraphs, lines):
        runs = list(paragraph.runs)
        if runs:
            runs[0].text = line
            for run in runs[1:]:
                run._r.getparent().remove(run._r)
        else:
            paragraph.add_run().text = line


MIN_SIZE, MAX_SIZE = 6, 120


def _first_size(text_frame) -> float:
    for paragraph in text_frame.paragraphs:
        for run in paragraph.runs:
            if run.font.size:
                return run.font.size.pt
    return 14.0


def _set_size(text_frame, size: float) -> bool:
    """Blokdagi shriftni `size` pt ga keltiradi (birinchi bo'lak bo'yicha); boshqa bo'laklar shu nisbatda
    o'zgaradi — sarlavha/izoh farqi saqlanadi. O'zgarmasa — False."""
    from pptx.util import Pt

    old = _first_size(text_frame)
    if abs(old - size) < 0.25:
        return False
    ratio = size / old
    for paragraph in text_frame.paragraphs:
        for run in paragraph.runs:
            current = run.font.size.pt if run.font.size else old
            run.font.size = Pt(max(MIN_SIZE, min(MAX_SIZE, round(current * ratio * 2) / 2)))
        end = paragraph._p.find("{http://schemas.openxmlformats.org/drawingml/2006/main}endParaRPr")
        if end is not None and end.get("sz"):
            end.set("sz", str(int(round(int(end.get("sz")) * ratio / 50) * 50)))
    # Avtomatik kichraytirish (normAutofit fontScale) tanlangan o'lchamni buzmasin.
    body = text_frame._txBody.bodyPr
    auto = body.find("{http://schemas.openxmlformats.org/drawingml/2006/main}normAutofit")
    if auto is not None:
        for key in ("fontScale", "lnSpcReduction"):
            auto.attrib.pop(key, None)
    return True


def apply(pptx_path: str, number: int, edits: List[Dict]) -> Tuple[int, Optional[str]]:
    """Matnlarni PPTX ga yozadi (joyida). Qaytaradi: (o'zgargan bloklar soni, sahifaning yangi sarlavhasi)."""
    from pptx import Presentation

    prs = Presentation(pptx_path)
    if not 1 <= number <= len(prs.slides):
        raise TextEditError("Bunday sahifa yo'q.")
    slide = prs.slides[number - 1]
    by_id = {int(s.shape_id): s for s in _editable(slide)}
    changed = 0
    for edit in edits or []:
        try:
            shape = by_id.get(int(edit.get("id")))
        except (TypeError, ValueError, AttributeError):
            shape = None
        if shape is None:
            raise TextEditError("Matn bloki topilmadi. Sahifani yangilab, qaytadan urinib ko'ring.")
        value = str(edit.get("text") or "").strip()
        if not value:
            raise TextEditError("Matn bo'sh bo'lmasin.")
        if len(value) > MAX_TEXT:
            raise TextEditError(f"Matn juda uzun ({MAX_TEXT} belgidan oshmasin).")
        done = False
        if value != shape.text_frame.text.strip():
            _set_text(shape.text_frame, value)
            done = True
        if edit.get("size") is not None:
            try:
                size = float(edit.get("size"))
            except (TypeError, ValueError):
                raise TextEditError("Shrift o'lchami noto'g'ri.")
            if not MIN_SIZE <= size <= MAX_SIZE:
                raise TextEditError(f"Shrift o'lchami {MIN_SIZE}–{MAX_SIZE} pt oralig'ida bo'lsin.")
            done = _set_size(shape.text_frame, size) or done
        changed += done
    if changed:
        prs.save(pptx_path)
    texts = slide_texts(pptx_path, number) if changed else []
    title = next((t["text"] for t in texts if t["kind"] == "title"), None)
    return changed, title
