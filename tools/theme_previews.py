"""3D taqdimot uslublari namunalari: har uslubda bitta namuna taqdimot (AI'siz, tayyor reja) quriladi va
LibreOffice bilan rasmga aylantiriladi.

    python tools/theme_previews.py              # saytdagi kichik rasmlar (webapp/site/static/g3d/themes/<key>.jpg)
                                                # va botdagi umumiy rasm (assets/med3d/uslublar.jpg)
    python tools/theme_previews.py --sheet DIR  # tekshirish uchun: har uslubdan 4 slayd, DIR/<key>_N.png

Modellar diskda bo'lishi shart emas: rasm uchun katalogdagi preview + niqob (fonsiz rasm) ishlatiladi, GLB o'rnida
kichik soxta fayl qo'yiladi (LibreOffice 3D ni baribir zaxira rasm sifatida chizadi).
"""
import argparse
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
_MODELS = tempfile.mkdtemp(prefix="uslub_glb_")
os.environ["KATALOG3D_DIR"] = _MODELS
os.environ.setdefault("BOT_TOKEN", "1:x")

import numpy as np  # noqa: E402

from services import katalog3d  # noqa: E402
from services.med3d import design, glb  # noqa: E402

NEFERTITI = "ce5b14926e494558ab584375a8d63ca7"
SKARABEY = "c8a568f1c1a746d4b2939b2f9a46f3d9"
SATURN = "ast_saturn"
YER = "ast_yer"
IDS = (NEFERTITI, SKARABEY, SATURN, YER)
OUT_THUMBS = os.path.join(ROOT, "webapp", "site", "static", "g3d", "themes")
OUT_SHEET = os.path.join(ROOT, "assets", "med3d", "uslublar.jpg")


def _fake_models() -> None:
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    nrm = np.array([[0, 0, 1]] * 3, dtype=np.float32)
    cat = katalog3d.katalog()
    for mid in IDS:
        path = os.path.join(_MODELS, cat[mid]["fayl"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(glb.write_glb([glb.Primitive(pos, nrm, np.array([0, 1, 2]), (0.8, 0.7, 0.5, 1))]))
    katalog3d.mavjud(ttl=0)


def _plan(style: str, full: bool) -> dict:
    from services.kat3d import reja

    slides = [{"layout": "muqova", "kicker": "History", "title": "Ancient Egypt",
               "subtitle": "Gods, pharaohs and the art of the Nile", "models": ["m0", "m1"]}]
    if full:
        slides += [
            {"layout": "chap", "kicker": "The queen", "title": "Nefertiti",
             "points": ["Great Royal Wife of the pharaoh Akhenaten", "Her painted bust was found in 1912",
                        "One of the most copied works of ancient Egypt"], "models": ["m0"]},
            {"layout": "kartalar", "kicker": "The sky", "title": "Planets of the Sun",
             "cards": [{"title": "Saturn", "text": "Its rings are made of ice and rock."},
                       {"title": "Earth", "text": "The only planet known to have life."},
                       {"title": "Size", "text": "Saturn is about nine times wider than Earth."}], "models": ["m2"]},
            {"layout": "yakun", "kicker": "Summary", "title": "What we learned",
             "points": ["Egypt left us art and writing", "Planets differ in size and nature"], "models": ["m0", "m3"]},
        ]
    codes = {f"m{i}": mid for i, mid in enumerate(IDS)}
    out = reja.normalize({"slides": slides}, len(slides), list(IDS), codes)
    out.update(topic="Ancient Egypt", language="en", style=style)
    return out


def _render(style: str, full: bool, work: str):
    from services.kat3d import deck

    path = os.path.join(work, f"{style}.pptx")
    deck.build(_plan(style, full), path, credits=False)
    return path


def main() -> None:
    from PIL import Image, ImageDraw, ImageFont

    from services import web_decks
    from services.kat3d import uslub

    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", help="har uslubdan 4 slayd shu papkaga (tekshirish uchun)")
    ap.add_argument("--only", help="vergul bilan uslublar")
    args = ap.parse_args()
    _fake_models()
    # Tibbiyotga xos uslublar (rentgen, laboratoriya) 3D katalog taqdimotida yo'q — namuna uchun vaqtincha qo'shiladi.
    uslub.STYLES.update({k: design.STYLES[k] for k in design.STYLE_ORDER if k not in uslub.STYLES})
    every = list(design.STYLE_ORDER) + [k for k in uslub.ORDER if k not in design.STYLE_ORDER]
    keys = [k for k in every if not args.only or k in args.only.split(",")]
    work = tempfile.mkdtemp(prefix="uslub_")
    paths = [_render(k, True, work) for k in keys]
    pages = web_decks.pptx_previews_many(paths, os.path.join(work, "png"))
    if args.sheet:
        os.makedirs(args.sheet, exist_ok=True)
        for key, imgs in zip(keys, pages):
            for n, img in enumerate(imgs):
                shutil.copy(img, os.path.join(args.sheet, f"{key}_{n + 1}.png"))
        print(args.sheet)
        return
    os.makedirs(OUT_THUMBS, exist_ok=True)
    thumbs = []
    for key, imgs in zip(keys, pages):
        with Image.open(imgs[0]) as im:
            th = im.convert("RGB").resize((480, 270), Image.LANCZOS)
        th.save(os.path.join(OUT_THUMBS, f"{key}.jpg"), "JPEG", quality=84, optimize=True)
        thumbs.append((key, th))
    # Botdagi umumiy rasm: 4 ustun, har kartada nomi (o'zbekcha).
    cols, tw, thh, pad, cap = 4, 360, 203, 14, 34
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + pad) + pad, rows * (thh + cap + pad) + pad), "#F3F4F8")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(os.path.join(ROOT, "assets", "fonts", "LiberationSerif-Bold.ttf"), 20)
    for n, (key, th) in enumerate(thumbs):
        x, y = pad + (n % cols) * (tw + pad), pad + (n // cols) * (thh + cap + pad)
        sheet.paste(th.resize((tw, thh), Image.LANCZOS), (x, y))
        draw.text((x + 4, y + thh + 6), f"{design.STYLE_EMOJI.get(key, '')} {design.style_name(key, 'uz')}".strip(),
                  fill="#1F2937", font=font)
    sheet.save(OUT_SHEET, "JPEG", quality=85, optimize=True)
    print(OUT_THUMBS, OUT_SHEET)


if __name__ == "__main__":
    main()
