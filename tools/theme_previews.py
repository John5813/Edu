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

# Har uslubga o'z chiroyli namunasi (haykal emas): mashinalar, kosmos, tabiat, okean. (kicker, sarlavha, izoh, modellar)
PORSCHE_TURBO, FERRARI, GULLWING = "de1ffd344c41481892511f7fd332c136", "82b38bec977044be82822ce598abafc6", \
    "505241c829c540a4921533000736904e"
LAMBO_GOLD, PORSCHE_GT3, DUCATI = "888e37a3641d4f7b94bc1a39396e2441", "78d5c47ab2554c2592b7e499179a0792", \
    "ee644039cc634ae88be57e68a83c4aeb"
SHUTTLE, ASTRONAUT, JWST = "si_d8c636ce-4ebc-11ea-b77f-2e728ce88125", "d5a16f7ec11c4b1d876059cbf6adbf56", \
    "6c92c08a672640afb58ee44d248fd0fe"
BUTTERFLY, HUMMINGBIRD, ORCHID, ROSE = "3a5fc9a496cb402297ffdb6700d2ab60", "db761226ef2b41b5b6dbdae5a80e715b", \
    "75d19624c0d04b65975e011a04ae77a0", "74520e87c3ed46898668c83356dd9cfa"
SUNFLOWER, DOLPHIN, ORCA, TURTLE = "eed0588360284db1bcd4af720c258c10", "2ec20f15b08c4c2fb16e4df5d837b893", \
    "63b680d7e58f463a9868ed7bf163094a", "79d10dc4aa45412ca40f7cf6f099230c"
GLOBE, TELESCOPE, HELICOPTER = "gg_globus", "7220b6283360440fbbf8ccff08e25a7f", "42927f1c939e4447978b09dd1e22521c"
SATURN, YER = "ast_saturn", "ast_yer"
SAMPLES = {
    "osmon": ("Space", "Journey to Orbit", "How shuttles carried people into space", [SHUTTLE, YER]),
    "yashil": ("Nature", "Life in the Garden", "Butterflies, flowers and the balance of nature", [BUTTERFLY, SUNFLOWER]),
    "quyosh": ("Design", "The Art of Supercars", "Speed, light and gold", [LAMBO_GOLD, DUCATI]),
    "marjon": ("Engineering", "Italian Speed", "Legends of the road", [FERRARI, DUCATI]),
    "gul": ("Botany", "The World of Flowers", "Colour, scent and pollinators", [ORCHID, BUTTERFLY]),
    "binafsha": ("Astronomy", "The Planets", "Giants, rings and our blue home", [SATURN, YER]),
    "klassik": ("Design history", "Classic Automobiles", "Icons that shaped the 20th century", [GULLWING, PORSCHE_TURBO]),
    "mint": ("Biology", "Life in the Ocean", "Dolphins, turtles and coral seas", [DOLPHIN, TURTLE]),
    "apelsin": ("Technology", "Sports Cars", "Aerodynamics and power", [PORSCHE_GT3, DUCATI]),
    "aurora": ("Space", "Humans in Space", "From the first walk to the far planets", [ASTRONAUT, SATURN]),
    "moviy": ("Oceans", "Giants of the Sea", "Whales and dolphins", [ORCA, DOLPHIN]),
    "tropik": ("Wildlife", "Tropical Wonders", "Birds and flowers of the rainforest", [HUMMINGBIRD, ORCHID]),
    "kobalt": ("Science", "Eyes on the Universe", "Telescopes from the backyard to deep space", [JWST, TELESCOPE]),
    "pastel": ("Botany", "Roses and Butterflies", "A garden in spring", [ROSE, BUTTERFLY]),
    "atlas": ("Geography", "Age of Discovery", "Maps, globes and the stars", [GLOBE, TELESCOPE]),
    "oq": ("Design", "Timeless Design", "Cars that never get old", [PORSCHE_TURBO, GULLWING]),
    "laboratoriya": ("Science", "Our Planet", "Studying the Earth", [YER, GLOBE]),
}
DEFAULT_SAMPLE = ("Aviation", "Flight", "How machines took to the sky", [HELICOPTER, SHUTTLE])
IDS = tuple(dict.fromkeys(m for v in list(SAMPLES.values()) + [DEFAULT_SAMPLE] for m in v[3]))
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

    kicker, title, sub, models = SAMPLES.get(style, DEFAULT_SAMPLE)
    slides = [{"layout": "muqova", "kicker": kicker, "title": title, "subtitle": sub, "models": ["m0", "m1"]}]
    if full:
        slides += [
            {"layout": "chap", "kicker": kicker, "title": title.split()[-1].title(),
             "points": ["A clear idea, shown in real 3D", "Rotate it right on the slide",
                        "Morph moves it smoothly between slides"], "models": ["m0"]},
            {"layout": "kartalar", "kicker": "Facts", "title": "Three things to know",
             "cards": [{"title": "Shape", "text": "Every detail can be seen from any side."},
                       {"title": "Motion", "text": "The model turns as the slides change."},
                       {"title": "Size", "text": "Resize and place it anywhere you like."}], "models": ["m1"]},
            {"layout": "yakun", "kicker": "Summary", "title": "What we learned",
             "points": ["3D makes ideas easy to see", "Design and text stay in balance"], "models": ["m0", "m1"]},
        ]
    codes = {f"m{i}": mid for i, mid in enumerate(models)}
    out = reja.normalize({"slides": slides}, len(slides), list(models), codes)
    out.update(topic=title, language="en", style=style)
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
