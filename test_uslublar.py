"""3D taqdimot uslublari va matn hajmi.

- tanlovda faqat yorqin/ochiq uslublar (qora fonli yo'q), avtomatik ham faqat shulardan;
- har uslubda namuna taqdimot quriladi: ko'zga tashlanadigan bezak (halqa, nuqta, romb) matn yoki kartochka
  ustiga tushmaydi; rangli fonda model ortida yorug' nur bor; «karta» bezagi model ortida;
- matn hajmi (kam / o'rtacha / ko'p) AI rejaga ko'rsatma bo'lib boradi; buyurtma parametrlari tozalanadi.
"""
import os
import sys
import tempfile

os.environ.setdefault("BOT_TOKEN", "1:x")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "tools"))

FAILS = []


def check(name, ok, info=""):
    print(("  ok   " if ok else "  XATO ") + name + ("" if ok else f" — {info}"))
    if not ok:
        FAILS.append(name)


import theme_previews  # noqa: E402  (soxta modellar katalog papkasiga qo'yiladi)

from pptx import Presentation  # noqa: E402

from services import text_volume, web_kinds  # noqa: E402
from services.kat3d import deck, reja, uslub  # noqa: E402
from services.med3d import design  # noqa: E402

print("1) Tanlov ro'yxati")
check("tanlovda qora fonli uslub yo'q (bot)", not set(design.STYLE_ORDER) & set(design.DARK_STYLES), design.STYLE_ORDER)
check("tanlovda qora fonli uslub yo'q (katalog 3D)", not set(uslub.ORDER) & set(uslub.DARK), uslub.ORDER)
check("avtomatik ham faqat yorqinlardan", not set(design.AUTO_STYLES) & set(design.DARK_STYLES)
      and set(uslub.AUTO) <= set(uslub.ORDER))
check("ko'k, yashil, sariq, qizil, pushti, binafsha, klassik bor",
      {"osmon", "yashil", "quyosh", "marjon", "gul", "binafsha", "klassik"} <= set(uslub.ORDER))


def lum(hex_):
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


check("hech bir tanlanadigan uslub foni qora emas (eng to'qi — ko'k)",
      all(min(lum(uslub.STYLES[k].bg), lum(uslub.STYLES[k].bg2 or uslub.STYLES[k].bg)) > 0.12 for k in uslub.ORDER),
      [(k, round(lum(uslub.STYLES[k].bg), 2)) for k in uslub.ORDER])
check("mavzu fani bo'yicha uslub — yorqin", all(v in uslub.ORDER for v in uslub.BY_FAN.values()), uslub.BY_FAN)
check("AI qora uslub tanlasa — olinmaydi", reja.normalize(
    {"style": "vitrina", "slides": [{"layout": "muqova", "title": "A", "models": ["m0"]},
                                    {"layout": "chap", "title": "B", "points": ["x"], "models": ["m0"]},
                                    {"layout": "yakun", "title": "C", "points": ["y"], "models": ["m0"]}]},
    3, [theme_previews.SATURN], {"m0": theme_previews.SATURN})["style"] == "")

print("2) Har uslubda namuna taqdimot: bezak matn ustiga tushmaydi")
theme_previews._fake_models()
tmp = tempfile.mkdtemp()


def box(sp):
    return (sp.left / 914400, sp.top / 914400, (sp.left + sp.width) / 914400, (sp.top + sp.height) / 914400)


def cross(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


bad, halo_missing, card_off = [], [], []
for key in uslub.ORDER:
    path = os.path.join(tmp, key + ".pptx")
    deck.build(theme_previews._plan(key, True), path, credits=False)
    st = uslub.STYLES[key]
    for n, slide in enumerate(Presentation(path).slides):
        texts = [box(sp) for sp in slide.shapes if not (sp.name or "").startswith("!!deco_")
                 and getattr(sp, "has_text_frame", False) and sp.text_frame.text.strip()]
        decos = [sp for sp in slide.shapes if (sp.name or "").startswith("!!deco_")]
        for sp in decos:
            if design._deco_strong(sp) and not sp._element.nvSpPr.cNvPr.get("descr"):
                hit = [t for t in texts if cross(box(sp), t)]
                if hit:
                    bad.append((key, n + 1, sp.name))
        marks = [sp._element.nvSpPr.cNvPr.get("descr") for sp in decos]
        if not st.light and "fit-halo" not in marks:
            halo_missing.append((key, n + 1))
        for sp in decos:
            if sp._element.nvSpPr.cNvPr.get("descr") == "fit-model":
                frames = design._model_frames(slide)
                if frames and not any(cross(box(sp), (f[0], f[1], f[0] + f[2], f[1] + f[3])) for f in frames):
                    card_off.append((key, n + 1))
check(f"{len(uslub.ORDER)} uslub × 4 slayd: kuchli bezak matnga tegmaydi", not bad, bad[:6])
check("rangli (oq matnli) fonda model ortida yorug' nur", not halo_missing, halo_missing)
check("«karta» bezagi model ortida", not card_off, card_off)

print("3) Soya")
st = design.STYLES["osmon"]
prs = Presentation()
sl = prs.slides.add_slide(prs.slide_layouts[6])
sp = design.shape(sl, "x", 1, 0, 0, 1, 1, "FFFFFF", shadow=("000000", 0.2), soft=0.1)
eff = sp._element.spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}effectLst")
tags = [c.tag.split("}")[1] for c in eff]
check("tashqi soya va yumshoq chet to'g'ri tartibda", tags == ["outerShdw", "softEdge"], tags)

print("4) Matn hajmi")
check("3 variant", text_volume.LEVELS == ("kam", "orta", "kop"))
check("noma'lum — o'rtacha", text_volume.clean("xyz") == "orta" and text_volume.clean(None) == "orta")
check("inglizcha nomlar ham", text_volume.clean("Brief") == "kam" and text_volume.clean("Detailed") == "kop")
w = text_volume.with_rule("kam", "Talabalar uchun")
check("qoida istaklardan oldin, istaklar saqlanadi", w.startswith("TEXT AMOUNT: BRIEF") and w.endswith("Talabalar uchun"))
check("istaksiz — faqat qoida", text_volume.with_rule("kop") == text_volume.RULES["kop"])
n = web_kinds._three_d_normalize({"topic": "Vulqonlar", "style": "vitrina", "volume": "kop"})
check("buyurtma: qora uslub olinmaydi, hajm saqlanadi", "style" not in n and n["volume"] == "kop", n)
n = web_kinds._three_d_normalize({"topic": "Vulqonlar", "style": "gul"})
check("buyurtma: yorqin uslub olinadi, hajm — o'rtacha", n.get("style") == "gul" and n["volume"] == "orta", n)
opts = web_kinds._three_d_options()
check("o'zbek sayti: uslublar va hajmlar", len(opts["themes"]) == len(uslub.ORDER) and len(opts["volumes"]) == 3)
check("uslub rasmlari diskda", all(os.path.isfile(os.path.join(ROOT, "webapp", "site", t["img"].lstrip("/")))
                                   for t in opts["themes"]), [t["img"] for t in opts["themes"]])

print("5) Bo'sh joysiz yozuvlar (xitoy, yapon): matn balandligi to'g'ri hisoblanadi")
zh = "水分子由两个氢原子和一个氧原子组成，化学式为H₂O。每个氢原子通过共价键与氧原子相连，形成稳定的分子结构。"
check("xitoycha gap bir qator emas (kat3d taxmini)", deck._lines(zh, 5.98, 19.95, 0.5) >= 3, deck._lines(zh, 5.98, 19.95, 0.5))
check("xitoycha gap bir qator emas (shrift bilan o'lchash)", (design.text_lines(zh, 4.0, 18) or 0) >= 3,
      design.text_lines(zh, 4.0, 18))
check("lotin matni o'zgarmadi", design.em_lines("hello world this is a test of the line count", 2, 18, 0.5) == 3)

print()
print("HAMMASI OK" if not FAILS else f"XATOLAR: {len(FAILS)} — {FAILS}")
sys.exit(1 if FAILS else 0)
