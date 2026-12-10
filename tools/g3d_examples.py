"""3D Slides namuna taqdimotlarini yasaydi: `webapp/g3d_examples.py` rejalaridan PPTX (kat3d) va sahifa rasmlari.

    python tools/g3d_examples.py [slug ...]

Natija: webapp/site/static/g3d/examples/<slug>.pptx va <slug>/NN.jpg (1200px). Modellar diskda bo'lishi kerak
(katalog). AI ishlatilmaydi."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ.setdefault("BOT_TOKEN", "1:x")

OUT = os.path.join(HERE, "webapp", "site", "static", "g3d", "examples")
WIDTH = 1200


def build(example: dict) -> None:
    import pymupdf
    from PIL import Image

    from services import katalog3d
    from services.kat3d import deck, reja

    have = katalog3d.mavjud(ttl=0)
    missing = [m for m in example["models"] if m not in have]
    if missing:
        raise SystemExit(f"{example['slug']}: modellar diskda yo'q: {missing}")
    codes = {f"m{i}": m for i, m in enumerate(example["models"])}
    plan = reja.normalize({"slides": example["slides"]}, len(example["slides"]), example["models"], codes)
    plan.update(topic=example["title"], language="en", style=example["style"])
    work = tempfile.mkdtemp(prefix="g3dex_")
    try:
        pptx = os.path.join(work, f"{example['slug']}.pptx")
        deck.build(plan, pptx)
        subprocess.run(["soffice", f"-env:UserInstallation=file://{work}/profile", "--headless", "--convert-to",
                        "pdf", "--outdir", work, pptx], check=True, capture_output=True, timeout=600)
        folder = os.path.join(OUT, example["slug"])
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        with pymupdf.open(pptx[:-5] + ".pdf") as doc:
            for number, page in enumerate(doc, 1):
                zoom = WIDTH / max(page.rect.width, 1)
                png = os.path.join(work, f"{number:02d}.png")
                page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(png)
                with Image.open(png) as im:
                    im.convert("RGB").save(os.path.join(folder, f"{number:02d}.jpg"), "JPEG", quality=80,
                                           optimize=True, progressive=True)
        shutil.copy(pptx, os.path.join(OUT, f"{example['slug']}.pptx"))
        print(example["slug"], len(os.listdir(folder)), "sahifa,",
              os.path.getsize(os.path.join(OUT, f"{example['slug']}.pptx")) // 1024, "KB")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(slugs) -> None:
    from webapp.g3d_examples import EXAMPLES

    os.makedirs(OUT, exist_ok=True)
    for example in EXAMPLES:
        if not slugs or example["slug"] in slugs:
            build(example)


if __name__ == "__main__":
    main(sys.argv[1:])
