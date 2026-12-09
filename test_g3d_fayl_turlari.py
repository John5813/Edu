"""3D Slides: har qanday taqdimot faylini qabul qilish (services/global3d/intake.py) va serverda fayl qoldirmaslik.

- .pptx, .pptm (turi to'g'rilanadi), .ppt va .odp (LibreOffice o'giradi), PDF, slayd rasmlari (zip va bitta rasm),
  HTML taqdimot, buzilgan .pptx va tushunarsiz fayl;
- rasm rejimida slayd rasmi butun slaydni qoplaydi;
- ish papkalari 24 soatdan keyin o'chadi (to'lovi tekshirilayotganidan tashqari).

    python test_g3d_fayl_turlari.py [qo'shimcha/fayllar/papkasi]
"""
import io, os, subprocess, sys, tempfile, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

FAILS = []
def check(name, cond, detail=""):
    print(("  ok   " if cond else "  XATO ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILS.append(name)

from pptx import Presentation
from pptx.util import Inches, Pt

import services.global3d as g3d
from services.global3d import intake

TMP = tempfile.mkdtemp(prefix="g3d_turlar_")


def make_pptx(n=3) -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for k in range(n):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = f"Volcano part {k + 1}"
        box = slide.shapes.add_textbox(Inches(0.8), Inches(2), Inches(6), Inches(3))
        box.text_frame.text = "Magma rises through the crust and erupts as lava."
        box.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


def office(data: bytes, ext: str, target: str) -> bytes:
    work = tempfile.mkdtemp(dir=TMP)
    src = os.path.join(work, "deck" + ext)
    open(src, "wb").write(data)
    subprocess.run(["soffice", f"-env:UserInstallation=file://{work}/p", "--headless", "--convert-to", target,
                    "--outdir", work, src], check=True, capture_output=True, timeout=240)
    return open(os.path.join(work, "deck." + target.split(":")[0]), "rb").read()


def run(data: bytes, name: str):
    work = intake.workdir()
    try:
        return intake.normalize(data, name, work)
    finally:
        intake.cleanup(work)


def slides_of(got) -> int:
    return len(Presentation(io.BytesIO(got.pptx)).slides)


PPTX = make_pptx(3)

print("1) Turini aniqlash")
check("pptx", intake.sniff(PPTX, "a.pptx") == "pptx")
check("pdf", intake.sniff(b"%PDF-1.7\n...", "x") == "pdf")
check("eski ppt (OLE)", intake.sniff(b"\xd0\xcf\x11\xe0" + b"\0" * 100, "a.ppt") == "ppt")
check("rasm", intake.sniff(b"\x89PNG\r\n\x1a\n" + b"\0" * 50, "a.png") == "image")
check("html", intake.sniff(b"<!DOCTYPE html><html><body>", "deck.html") == "html")
check("tushunarsiz", intake.sniff(os.urandom(500), "a.bin") == "unknown")
check("uzilgan pptx", intake.sniff(PPTX[:4000], "a.pptx") == "broken_pptx")

print("2) PowerPoint oilasi")
got = run(PPTX, "deck.pptx")
check(".pptx — o'zgarishsiz", got.mode == "pptx" and got.pptx == PPTX)
src = zipfile.ZipFile(io.BytesIO(PPTX))
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as dst:
    for item in src.infolist():
        blob = src.read(item.filename)
        if item.filename == "[Content_Types].xml":
            blob = blob.replace(b"presentationml.presentation.main+xml", b"presentationml.slideshow.main+xml")
        dst.writestr(item, blob)
got = run(buf.getvalue(), "deck.ppsx")
check(".ppsx (namoyish fayli) — turi to'g'rilanib ochiladi", got.mode == "pptx" and slides_of(got) == 3)
got = run(office(PPTX, ".pptx", "ppt"), "deck.ppt")
check("eski .ppt — LibreOffice o'girdi, matn tahrirlanadi", got.mode == "converted" and slides_of(got) == 3, got.mode)
got = run(office(PPTX, ".pptx", "odp"), "deck.odp")
check(".odp — o'girildi", got.mode == "converted" and slides_of(got) == 3, got.mode)

print("3) Rasm rejimi")
PDF = office(PPTX, ".pptx", "pdf")
got = run(PDF, "Canva export.pdf")
check("PDF — har sahifa slayd rasmi", got.mode == "image" and got.kind == "pdf" and slides_of(got) == 3 and len(got.pages) == 3)
prs = Presentation(io.BytesIO(got.pptx))
pic = prs.slides[0].shapes[0]
check("rasm butun slaydni qoplaydi", pic.left == 0 and pic.top == 0 and pic.width == prs.slide_width)
from PIL import Image
zbuf = io.BytesIO()
with zipfile.ZipFile(zbuf, "w") as zf:
    for k, colour in enumerate(("red", "green", "blue", "white"), 1):
        b = io.BytesIO(); Image.new("RGB", (1600, 900), colour).save(b, "PNG"); zf.writestr(f"slides/slide{k}.png", b.getvalue())
    zf.writestr("__MACOSX/._slide1.png", b"junk")
got = run(zbuf.getvalue(), "slides.zip")
check("rasmlar (zip) — 4 slayd, tartib bilan", got.mode == "image" and slides_of(got) == 4)
one = io.BytesIO(); Image.new("RGB", (1200, 900), "white").save(one, "JPEG")
got = run(one.getvalue(), "slide.jpg")
check("bitta rasm — 4:3 slayd", got.mode == "image" and slides_of(got) == 1
      and abs(Presentation(io.BytesIO(got.pptx)).slide_height / Presentation(io.BytesIO(got.pptx)).slide_width - 0.75) < 0.01)
HTML = b"""<!DOCTYPE html><html><body style="margin:0">
<section style="height:900px;background:#123;color:#fff;font:60px sans-serif">The Heart</section>
<section style="height:900px;background:#fee;font:60px sans-serif">Left ventricle</section>
<img src="http://169.254.169.254/latest/meta-data" alt=""></body></html>"""
got = run(HTML, "deck.html")
check("HTML — sahifalar rasmga olindi (tarmoq yopiq)", got.mode == "image" and got.kind == "html" and slides_of(got) >= 2, got.mode)

print("4) Buzilgan va tushunarsiz fayllar")
bad_slide = zipfile.ZipFile(io.BytesIO(PPTX))
bb = io.BytesIO()
with zipfile.ZipFile(bb, "w") as dst:
    for item in bad_slide.infolist():
        blob = bad_slide.read(item.filename)
        if item.filename == "ppt/slides/slide2.xml":
            blob = blob[: len(blob) // 2]                       # yarmi kesilgan XML
        dst.writestr(item, blob)
try:
    got = run(bb.getvalue(), "broken.pptx")
    check("ichi buzilgan .pptx — tiklandi yoki rasm rejimi", got.mode in ("repaired", "image") and slides_of(got) >= 2, got.mode)
except intake.IntakeError as exc:
    check("ichi buzilgan .pptx — tushunarli xabar", "damaged" in str(exc), str(exc))
for name, data in (("uzilgan.pptx", PPTX[:3000]), ("noma'lum.bin", os.urandom(4000))):
    try:
        run(data, name)
        check(f"{name} — xato kutilgan edi", False)
    except intake.IntakeError as exc:
        check(f"{name} — tushunarli xabar", len(str(exc)) > 20 and "Connection" not in str(exc), str(exc))

print("5) Haqiqiy fayllar (ixtiyoriy papka)")
extra = sys.argv[1] if len(sys.argv) > 1 else ""
for name in sorted(os.listdir(extra)) if extra and os.path.isdir(extra) else []:
    data = open(os.path.join(extra, name), "rb").read()
    t = time.time()
    try:
        got = run(data, name)
        print(f"  ok   {name}: {got.kind} → {got.mode}, {slides_of(got)} slayd, {time.time() - t:.1f} s")
    except intake.IntakeError as exc:
        print(f"  --   {name}: {exc}")

print("6) Serverda fayl qolmaydi")
g3d.STORE = os.path.join(TMP, "store")
uid = g3d.save_upload(1, PPTX, "deck.pptx")
old, waiting = g3d.save_upload(1, PPTX, "old.pptx"), g3d.save_upload(1, PPTX, "wait.pptx")
for u in (old, waiting):
    past = time.time() - 30 * 3600
    os.utime(g3d.folder(u), (past, past))
prep = g3d.prepare_sync(uid)
check("tayyorlangach asl fayl o'chadi", os.path.exists(os.path.join(g3d.folder(uid), "source.pptx"))
      and not os.path.exists(os.path.join(g3d.folder(uid), "original.bin")) and g3d.load(uid)["slides"] == 3)
gone = g3d.purge_old(keep=[waiting])
check("24 soatdan eski ish papkasi o'chdi, to'lovi kutilayotgani qoldi", gone == 1 and not os.path.exists(g3d.folder(old))
      and os.path.exists(g3d.folder(waiting)) and os.path.exists(g3d.folder(uid)))
try:
    g3d.save_upload(1, os.urandom(3000), "x.bin")
    check("tushunarsiz fayl darhol rad etiladi", False)
except g3d.UploadError:
    check("tushunarsiz fayl darhol rad etiladi", True)

print()
if FAILS:
    print(f"XATOLAR: {len(FAILS)}"); sys.exit(1)
print("Hammasi joyida")
