"""AI dizayner (services/global3d/redesign.py): slayd qayta joylanadi, so'zlar o'zgarmaydi.

AI so'rovisiz: reja qo'lda beriladi (AI faqat bo'laklar vazifasini aytadi, joylashuvni kod hisoblaydi).
"""
import io
import os
import sys

os.environ.setdefault("BOT_TOKEN", "1:x")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt

from services.global3d import planner, redesign

failed = []


def check(name, ok):
    print(("  ok   " if ok else "  FAIL ") + name)
    if not ok:
        failed.append(name)


def words(slide):
    out = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            out += sh.text_frame.text.split()
    return sorted(out)


def deck():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(20), Inches(11.25)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    t = s.shapes.add_textbox(Inches(-0.5), Inches(0.2), Inches(21), Inches(3)).text_frame
    t.text = "Ko'krak saratoni haqida xabardorlik oyi"
    t.paragraphs[0].runs[0].font.size = Pt(110)               # juda katta sarlavha — slayddan chiqib ketgan
    b = s.shapes.add_textbox(Inches(12), Inches(8), Inches(7), Inches(1)).text_frame
    b.text = "Har oy ko'zgu oldida oddiy o'z-o'zini tekshirish tavsiya etiladi."
    b.paragraphs[0].runs[0].font.size = Pt(24)
    n1 = s.shapes.add_textbox(Inches(1), Inches(6), Inches(1), Inches(0.6)).text_frame
    n1.text = "01"
    n2 = s.shapes.add_textbox(Inches(2.5), Inches(6), Inches(4), Inches(0.6)).text_frame
    n2.text = "Madrid"
    f = s.shapes.add_textbox(Inches(18.5), Inches(10.5), Inches(1), Inches(0.4)).text_frame
    f.text = "07"
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (200, 80, 90)).save(buf, "PNG")
    buf.seek(0)
    s.shapes.add_picture(buf, Inches(5), Inches(2), Inches(9), Inches(7))
    return prs, s


prs, slide = deck()
W, H = 20.0, 11.25
els = redesign.elements(slide, W, H)
kinds = [e.kind for e in els]
check("bo'laklar aniqlandi (5 matn + 1 foto)", kinds.count("text") == 5 and kinds.count("picture") == 1)

plan = redesign.check(redesign.Plan.of({"layout": "split", "side": "right", "title": 1, "content": [2], "footer": [5],
                                        "accent": "#e05570", "photo": 6}), els)
check("AI unutgan matnlar mazmun oxiriga qo'shildi", set(plan.content) == {2, 3, 4})
check("rang tozalandi", plan.accent == "E05570")
before = words(slide)
done = redesign.apply(slide, plan, W, H)
check("reja qo'llandi", done is not None)
check("so'zlar aynan o'sha", words(slide) == before)
zx, zy, zw, zh = done.zone
check("3D model hududi o'ngda, slaydning ~yarmi", zx > W * 0.45 and zw > W * 0.4)
texts = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
inside = all(sh.left / 914400 >= 0 and (sh.left + sh.width) / 914400 <= zx + 0.01 for sh in texts
             if sh.text_frame.text != "07")
check("matnlar ustunda, model hududiga kirmaydi", inside)
title = next(sh for sh in texts if sh.text_frame.text.startswith("Ko'krak"))
size = max(r.font.size.pt for p in title.text_frame.paragraphs for r in p.runs)
check("katta sarlavha kichraydi (slaydga sig'adi)", size < 110 and title.top / 914400 + title.height / 914400 <= H)
check("bezak foto olib tashlandi", not any(sh.shape_type == 13 for sh in slide.shapes))
pair = {sh.text_frame.text: sh for sh in texts}
check("yonma-yon juftlik («01 | Madrid») bir qatorda qoldi",
      abs(pair["01"].top - pair["Madrid"].top) < 914400 * 0.05 and pair["01"].left < pair["Madrid"].left)

# Diagramma (foizli doiralar) — tegilmaydi
prs2, s2 = deck()
for k, v in enumerate(("43%", "60%")):
    s2.shapes.add_textbox(Inches(2 + 3 * k), Inches(9), Inches(1.5), Inches(0.6)).text_frame.text = v
p2 = redesign.check(redesign.Plan.of({"layout": "split", "title": 1}), redesign.elements(s2, W, H))
check("foizli diagramma slaydi `keep`", p2.layout == "keep")

# Bir model ko'pi bilan 3 slaydda
picks = {n: {"model": "laptop", "alt": ["phone"], "labels": []} for n in range(1, 9)}
planner.spread(picks)
used = [picks[n]["model"] for n in range(1, 9)]
check("bitta model 3 tadan ko'p emas", used.count("laptop") == 3 and used.count("phone") == 3 and used.count(None) == 2)

print("\nHammasi joyida" if not failed else f"\n{len(failed)} ta xato")
sys.exit(1 if failed else 0)
