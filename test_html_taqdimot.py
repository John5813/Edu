"""HTML slaydli premium taqdimot tizimini tekshiradi.

Eski ikki tizimda joylashuv koddan kelardi: avval AI koordinata aytar,
keyin 24 ta qat'iy qolip bo'lardi. Endi AI butun slaydni HTML/CSS/SVG
qilib chizadi, biz uni brauzerda 1920×1080 da suratga olamiz. Kod
faqat qobiq shartlarini va joylashuv kategoriyalarini beradi.

Shu fayl aynan o'sha kafolatlarni sinaydi:

1. Promptda qobiq shartlari bor, qat'iy varaqma-varaq shablon yo'q.
2. Chala kelgan HTML hujjat tashlab yuboriladi.
3. Reja kelmasa ham slaydlar xilma-xil kategoriyalarda bo'ladi.
4. Brauzer HTML ni haqiqatan 1920×1080 PNG qiladi.
5. PPTX slaydi TAHRIRLANADI: matn — matn qutisi, jadval — jadval,
   blok — shakl. Faqat diagramma rasm bo'lib qoladi.

    python test_html_taqdimot.py
"""

import asyncio
import os
import re
import subprocess
import sys

sys.path.insert(0, ".")
os.environ.setdefault("BOT_TOKEN", "test")

from services.premium_presentation import (  # noqa: E402
    deck_charts, deck_logic, deck_math, deck_shape, deck_style, html_extract, html_images, html_render,
    html_slides, llm_client, prompts, themes)

FAILS = []


def check(name, condition, detail=""):
    print(f"  ok   {name}" if condition else f"  XATO {name} — {detail}")
    if not condition:
        FAILS.append(name)


def _page(title="Sinov", extra=""):
    """Model qaytaradigan slayd mazmuni (to'liq hujjat emas)."""
    inner = extra or '<p class="note">Matn.</p>'
    return ('<section class="slide"><div class="head">'
            f'<h2 class="title">{title}</h2><div class="rule"></div></div>'
            f'<div class="body">{inner}</div></section>')


def check_handler_names():
    """Taqdimot oqimida aniqlanmagan o'zgaruvchi qolmaganini tekshiradi.

    Tizim qayta yozilganda eski o'zgaruvchiga qilingan bitta havola
    qolib ketgan edi: slaydlar yaratilib, fayl tayyor bo'lgandan keyin
    "yuborilmoqda" xabarida `NameError` chiqar va mijoz to'lagan puli
    qaytarilar edi. Sintaksis tekshiruvi bunday xatoni ko'rmaydi.
    """
    print("\n0) Oqimda aniqlanmagan nom yo'qligi")
    try:
        from pyflakes import api, reporter
    except ImportError:
        print("  o'tkazildi   pyflakes o'rnatilmagan")
        return

    import io

    files = [
        "bot/handlers/premium_presentation.py",
        "services/premium_presentation/html_render.py",
        "services/premium_presentation/html_slides.py",
        "services/premium_presentation/html_extract.py",
        "services/premium_presentation/pptx_build.py",
    ]
    for path in files:
        out, err = io.StringIO(), io.StringIO()
        api.checkPath(path, reporter.Reporter(out, err))
        undefined = [line for line in out.getvalue().splitlines()
                     if "undefined name" in line]
        check(f"{os.path.basename(path)} da aniqlanmagan nom yo'q",
              not undefined, "; ".join(undefined[:2]))


def check_prompt():
    """Model bilan MAZMUN haqida gaplashiladi, dizayn haqida emas.

    Ilgari promptda "shriftni shunday ber, rangni bunday qil" degan
    o'nlab qoida turardi va model ularning yarmini unutardi — har
    slayd boshqacha chiqardi. Endi dizayn CSS da qat'iy turibdi,
    model esa faqat qaysi blok va ichida qanday matn bo'lishini
    aytadi.
    """
    print("\n1) Mazmun qoidalari")
    theme = themes.get("zumrad")
    rules = html_slides.shell_rules(theme, "uz")

    check("ajratuvchi aytilgan", html_slides.MARKER in rules)
    check("varaq tuzilishi berilgan",
          '<section class="slide">' in rules and '<div class="body">' in rules)
    check("bo'sh joy egasi taqiqlangan", "o'rin egallovchi" in rules)
    check("bo'sh blok taqiqlangan", "BO'SH BLOK QOLDIRMA" in rules)
    check("ikonka ro'yxati bor", "data-icon" in rules)

    # Dizayn haqida so'ralmaydi: rang, piksel va CSS promptda YO'Q.
    check("CSS yozish taqiqlangan",
          "`<style>`" in rules and 'style="..."' in rules)
    check("rang tanlash so'ralmagan", theme.accent not in rules, theme.accent)
    check("SVG chizish taqiqlangan", "`<svg>` yozma" in rules)
    check("diagramma ma'lumot bilan beriladi",
          'data-kind="bar"' in rules and "data-series" in rules)

    for name in ("cols-3", "kpi", "timeline", "steps", "quote",
                 "table", "card", "list"):
        check(f"{name} bloki bor", name in deck_style.BLOCKS)


def check_design_system():
    """Dizayn CSS da qat'iy va bir xil bo'lsin."""
    print("\n1b) Dizayn tizimi")
    theme = themes.get("binafsha")
    css = deck_style.stylesheet(theme)

    check("almashtirilmagan kalit qolmadi",
          not any(word in css for word in
                  ("BACKGROUND", "HEADING", "ACCENT", "BANDCARD", "SANS")),
          css[:80])
    check("tanlangan sxema ishlatilgan", "#" + theme.accent in css)
    check("varaq o'lchami qat'iy", "width:1920px" in css and "1080px" in css)
    check("soya yo'q", "shadow" not in css.lower())

    # Qutiga qat'iy balandlik berilmasa, matn undan chiqib keta
    # olmaydi. Slaydning o'zi va bezaklargina o'lchamli bo'ladi.
    # San'at rahbari bezaklari (doira, halqa, tasma — `deck_art`) o'lchamli bo'ladi: ular matn qutisi emas.
    lines = [line for line in css.split("\n")
             if "height:" in line and "line-height" not in line and "art-" not in line
             and "min-height" not in line and "max-height" not in line]
    loose = [line for line in lines if "auto" not in line
             and "100%" not in line and "1080px" not in line
             and "0" not in line
             and not any(f"height:{n}px" in line for n in
                         (4, 5, 6, 14, 16, 22, 30, 36, 44, 48, 54, 56, 68, 84, 96,
                          104))]
    check("kartochkaga qat'iy balandlik yo'q", not loose, str(loose[:2]))

    other = deck_style.stylesheet(themes.get("qizil"))
    check("sxema butun uslubni almashtiradi", other != css)
    check("tuzilish o'zgarmaydi", css.count("{") == other.count("{"))

    page = deck_style.page(theme, '<section class="slide">x</section>')
    check("to'liq hujjat yig'iladi",
          page.startswith("<!DOCTYPE html>") and page.endswith("</html>"))
    check("CSS hujjat ichida", "<style>" in page)


def check_charts():
    """Diagrammani kod chizadi — hisob har safar to'g'ri bo'ladi."""
    print("\n1c) Diagrammalar")
    import re as _re

    theme = themes.get("ko'k")
    body = ('<div class="chart" data-kind="bar" data-labels="2016,2018,2020" '
            'data-series="Patent: 12,18,24|Nashr: 20,28,35" '
            'data-unit="ming"></div>')
    out = deck_charts.draw(body, theme)
    check("SVG chizildi", "<svg" in out and "</svg>" in out)
    check("ustunlar soni to'g'ri", out.count("<rect") >= 6,
          str(out.count("<rect")))
    check("qiymatlar yozildi", ">12<" in out and ">35<" in out)
    check("o'q yozuvlari bor", ">2016<" in out and ">2020<" in out)
    check("qatorlar imzolandi", ">Patent<" in out and ">Nashr<" in out)
    check("birlik ko'rsatildi", ">ming<" in out)
    check("sxema rangi ishlatildi", "#" + theme.chart[0] in out)

    # Oxirgi ikki to'rtburchak — izoh belgisi, ustun emas.
    tall = [float(m) for m in _re.findall(r'<rect[^>]*height="(\d+)"', out)][:6]
    check("ustun balandligi nolga teng emas", all(v > 0 for v in tall),
          str(tall[:4]))
    check("eng katta qiymat eng baland", tall and max(tall) == tall[-1],
          str(tall))

    line = deck_charts.draw(
        '<div class="chart" data-kind="line" data-labels="a,b,c" '
        'data-series="X: 3,6,9"></div>', theme)
    check("chiziqli diagramma chizildi", "<path" in line and "<circle" in line)

    donut = deck_charts.draw(
        '<div class="chart" data-kind="donut" data-labels="Bir,Ikki" '
        'data-series="Ulush: 75,25"></div>', theme)
    check("halqa chizildi", "<path" in donut)
    check("ulush foizga o'girildi", "75%" in donut and "25%" in donut)

    empty = deck_charts.draw('<div class="chart" data-kind="bar"></div>', theme)
    check("bo'sh diagramma olib tashlandi", "chart" not in empty, empty[:60])


def check_split():
    """Javob slayd mazmunlariga ajratilsin, uslub esa o'tkazilmasin."""
    print("\n2) Javobni slaydlarga ajratish")
    one = '<section class="slide"><div class="body">Bir</div></section>'
    two = '<section class="slide dark"><div class="body">Ikki</div></section>'

    parts = html_slides.split_slides(one + f"\n{html_slides.MARKER}\n" + two)
    check("ikkita slayd ajratildi", len(parts) == 2, str(len(parts)))
    check("sinf nomi saqlandi", len(parts) == 2 and "slide dark" in parts[1])

    half = one + f"\n{html_slides.MARKER}\n" + '<section class="slide">chala'
    check("chala slayd tashlandi",
          len(html_slides.split_slides(half)) == 1)

    fenced = "```html\n" + one + "\n```"
    check("markdown ramkasi olib tashlandi",
          len(html_slides.split_slides(fenced)) == 1)

    thinking = "<think>o'ylayapman</think>" + one
    parts = html_slides.split_slides(thinking)
    check("o'ylash bloki olib tashlandi",
          len(parts) == 1 and "o'ylayapman" not in parts[0])
    check("bo'sh javobdan slayd chiqmaydi", html_slides.split_slides("") == [])

    # Model uslub yozib yuborsa ham dizayn tizimi buzilmasin.
    dirty = ('<style>.card{color:red}</style>'
             '<section class="slide"><div class="body" style="padding:200px">'
             '<div class="card" style="background:red">Matn</div>'
             '</div></section>')
    parts = html_slides.split_slides(dirty)
    check("tashqi uslub olib tashlandi",
          len(parts) == 1 and "color:red" not in parts[0], str(parts)[:120])
    check("style atributi olib tashlandi",
          parts and "style=" not in parts[0])
    check("mazmun o'z joyida", parts and "Matn" in parts[0])

    theme = themes.get("ko'k")
    page = html_slides.build_pages(
        ['<section class="slide"><div class="body">'
         '<div class="chart" data-kind="bar" data-labels="a,b" '
         'data-series="X: 1,2"></div></div></section>'], theme)[0]
    check("sahifa to'liq hujjat", page.startswith("<!DOCTYPE html>"))
    check("CSS qo'shildi", "<style>" in page and "#" + theme.accent in page)
    check("diagramma chizildi", "<svg" in page)


def check_math():
    """Formula slaydda o'qiladigan bo'lsin.

    Matematika, fizika va iqtisod mavzularida model formulani deyarli
    har doim LaTeX bilan yozadi — u shunday o'rgatilgan. Brauzerda
    LaTeX ni hech kim o'qib bermaydi, shuning uchun slaydga dollar
    belgilari va teskari chiziqlar bilan "$nx^{n-1}$" bo'lib
    tushardi.
    """
    print("\n1d) Formula va misol")

    pairs = (
        ("Masalan, $1/n$ ketma-ketligi", "1/n"),
        ("$x \\to \\infty$ da", "x \u2192 \u221e"),
        ("$x^n$ uchun $nx^{n-1}$", "nx\u207f\u207b\u00b9"),
        ("$a_1$ va $a_2$", "a\u2081"),
        ("$\\sqrt{x^2 + y^2}$", "\u221a(x\u00b2 + y\u00b2)"),
        ("$\\alpha + \\beta \\leq \\pi$", "\u03b1 + \u03b2 \u2264 \u03c0"),
        ("$\\lim_{h \\to 0} x$", "lim (h \u2192 0) x"),
    )
    for source, want in pairs:
        got = deck_math.render(source)
        check(f"{source[:26]} \u2192 {want[:18]}", want in got, got)

    check("dollar belgisi qolmadi",
          "$" not in deck_math.render("$x^2$ va $y_1$"))
    check("teskari chiziq qolmadi",
          "\\" not in deck_math.render("$\\alpha \\to \\beta$"))
    check("formulasiz matn tegilmaydi",
          deck_math.render("Oddiy jumla.") == "Oddiy jumla.")

    # Kasr ustma-ust yoziladi.
    frac = deck_math.render("$\\frac{a+b}{2}$")
    check("kasr ustma-ust", 'class="frac"' in frac and "a+b" in frac, frac)

    # Teg ichidagi matnga tegilmaydi.
    tagged = deck_math.render('<div class="a_b" data-x="$1$">$x^2$</div>')
    check("atributga tegilmadi", 'class="a_b"' in tagged and
          'data-x="$1$"' in tagged, tagged)
    check("matn o'girildi", ">x\u00b2<" in tagged, tagged)

    # Dizayn tizimida blok va qoidalar bor.
    theme = themes.get("ko'k")
    css = deck_style.stylesheet(theme)
    check("formula uslubi bor", ".formula-body{" in css)
    check("kasr uslubi bor", ".frac{" in css and ".frac .dn{" in css)
    check("misol uslubi bor", ".misol{" in css and ".misol-answer{" in css)

    rules = html_slides.shell_rules(theme, "uz")
    check("formula bloki tushuntirilgan", "formula-body" in rules)
    check("misol bloki tushuntirilgan", "misol-answer" in rules)
    check("va'da qoidasi bor", "VA'DA QILINGAN NARSA" in rules)

    guide = deck_shape.guidance("aniq")
    check("aniq fanlarda misol bloki aytilgan", "`misol` bloki" in guide)
    check("aniq fanlarda formula bloki aytilgan",
          "`formula`" in guide)
    check("iqtisodda ham formula aytilgan",
          "`formula` blokida" in deck_shape.guidance("ijtimoiy"))


def check_fraction_boxes():
    """Kasr PowerPointda ham ustma-ust tursin.

    Kasr ota matnga qo'shib olinsa, surat va maxraj yonma-yon bitta
    qatorga tushib, formula ma'nosini yo'qotardi.
    """
    print("\n1e) Kasrning joylashuvi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    page = html_slides.build_pages(
        ['<section class="slide"><div class="body"><div class="formula">'
         '<div class="formula-body">y = $\\frac{a+b}{2}$ qiymat</div>'
         "</div></div></section>"], theme)[0]

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            handle = context.new_page()
            handle.set_content(page, wait_until="load")
            blocks = [b for b in html_extract.read_layout(handle)["blocks"]
                      if b["kind"] == "text"]
            context.close()
        finally:
            browser.close()

    by_text = {b["text"]: b for b in blocks}
    up = by_text.get("a+b")
    down = by_text.get("2")
    check("surat alohida quti", up is not None, str(list(by_text)))
    check("maxraj alohida quti", down is not None, str(list(by_text)))
    if up and down:
        check("maxraj suratning ostida", down["y"] > up["y"] + up["h"] - 6,
              f"{up['y']:.0f}+{up['h']:.0f} vs {down['y']:.0f}")
        check("ikkisi bir ustunda",
              abs((up["x"] + up["w"] / 2) - (down["x"] + down["w"] / 2)) < 30,
              f"{up['x']:.0f} vs {down['x']:.0f}")
    check("qolgan matn butun qoldi",
          any(t.startswith("y =") for t in by_text), str(list(by_text)))


def check_no_quotas():
    """Promptda majburlovchi kvota qolmasin.

    Bu xato ikki marta takrorlandi, shuning uchun qorovul sinov
    yozildi. Biz yozgan qoidalarning o'zi modelga prompt bo'lib
    ketadi: "har uch slaydning birida diagramma bo'lsin" desak,
    adabiyotda ham statistika o'ylab topiladi; "kamida bitta misol
    bo'lsin" desak, misol kerak bo'lmagan joyga ham tiqiladi.

    Qoida MAZMUNNI emas, KO'RINISHNI boshqarishi kerak. Shuning
    uchun promptning hamma bo'lagi — umumiy qoidalar, oila
    yo'riqnomalari, reja va slayd so'rovlari — miqdor talabiga
    tekshiriladi.
    """
    print("\n2b) Majburlovchi kvota yo'qligi")
    theme = themes.get("ko'k")

    pieces = {"qoidalar": html_slides.shell_rules(theme, "uz")}
    for key in deck_shape.FAMILY_KEYS:
        pieces[f"oila:{key}"] = deck_shape.guidance(key)
    pieces["slayd so'rovi"] = html_slides._user_prompt(
        "Mavzu", 1, 3, 9, [{"brief": "b", "category": "kartalar"}],
        [], 2, "", "", "", "aniq")

    seen = {}

    def catch(system, user, temperature=0.7, max_tokens=16000):
        seen["reja"] = user
        return {"fan": "aniq", "slides": []}

    original = llm_client._call_openrouter
    try:
        llm_client._call_openrouter = catch
        html_slides.plan_outline("Mavzu", 6, "uz")
    finally:
        llm_client._call_openrouter = original
    pieces["reja so'rovi"] = seen.get("reja", "")

    # Miqdor talab qiladigan iboralar. "Yuqori chegara" qoladi —
    # u varaqqa sig'ish uchun, tuzilishni buyurish uchun emas.
    banned = ("majburiy", "har uch slayd", "bo'lishi shart",
              "har slaydda bo'lsin", "tagacha", "albatta",
              "har slaydda bitta", "3-6 ta")
    # "Har 4-5 slaydda bitta" kabi davriy talab.
    periodic = re.compile(r"har \d+(?:-\d+)? ?(?:-?chi )?slayd")
    for name, text in pieces.items():
        low = text.lower()
        hits = [word for word in banned if word in low]
        hits += periodic.findall(low)
        check(f"{name}da kvota yo'q", not hits, str(hits))

    # Aksincha — shaklni mazmun tanlashi AYTILGAN bo'lsin.
    rules = pieces["qoidalar"]
    check("blokni TO'G'RI tanlash aytilgan (mazmunga qarab)",
          "BLOKNI TO'G'RI TANLANG" in rules and "avval mazmun, keyin shakl" in rules)
    check("ketma-ket bir xil blokdan va kartochkaga qaytaverishdan qochish aytilgan",
          "Ketma-ket ikki slayd bir xil blokdan iborat" in rules
          and "Kartochka eng oson yo'l" in rules)
    # Diagramma taqiq tilida emas, ijobiy aytiladi: ilgari "diagramma bo'lmasligi
    # ham to'g'ri" va "statistika yozmang" qoidalari modelni diagrammani butunlay
    # chetlab o'tishga olib kelgan edi.
    check("diagramma ma'lumoti alohida tahlilchidan: tayyor blok ko'chiriladi",
          "ma'lumotini siz yozmaysiz" in rules and "TAYYOR blok" in rules and "SHARTLI MISOL" not in rules)
    check("diagrammani butunlay chetlab o'tishga ruxsat yo'q",
          "birorta diagramma bo'lmasligi" not in rules and "STATISTIKA BU YERDA KERAK EMAS" not in
          " ".join(pieces[f"oila:{key}"] for key in deck_shape.FAMILY_KEYS))
    check("har oilada diagramma o'rinli deyilgan",
          all("DIAGRAMMA" in pieces[f"oila:{key}"] for key in deck_shape.FAMILY_KEYS if key != "hisob"))
    check("reja so'rovida diagramma ixtiyoriy, faqat yuqori chegara",
          "diagramma" in pieces["reja so'rovi"].lower() and "ko'pi bilan" in pieces["reja so'rovi"].lower()
          and "kamida 1" not in pieces["reja so'rovi"].lower())
    check("so'rovda to'g'ri blok tanlash aytilgan",
          "BLOKNI TO'G'RI TANLANG" in pieces["slayd so'rovi"])

    # Formula va misol — imkoniyat, talab emas.
    exact = pieces["oila:aniq"]
    # Formula tushunchaga bog'langan: formulasi bor tushuncha
    # formulasiz qolmaydi, lekin formula soni talab qilinmaydi.
    check("formula shartli aytilgan",
          "formulasi bor tushuncha" in exact, exact)
    check("misol shartli aytilgan", "mumkin bo'lsa" in exact, exact)
    check("iqtisodda formula shartli",
          "uchrasa" in pieces["oila:ijtimoiy"])

    # Miqdor chegarasi faqat YUQORI chegara bo'lsin.
    check("chegara yuqoridan berilgan",
          "oshmasin" in rules and "kerak emas" in rules)


def check_outline():
    """Reja mavzudan kelib chiqsin, kvotadan emas.

    Ilgari reja "kamida oltita turli kategoriya" va "ketma-ket ikki
    slayd bir xil bo'lmasin" degan kvotalarga bo'ysunardi, hatto kod
    darajasida takrorlangan kategoriya majburan almashtirilardi.
    Natijada mantiqan ketma-ket kelishi kerak bo'lgan ikki ro'yxat
    sun'iy ravishda ajratilib, taqdimotning fikri uzilardi.
    """
    print("\n3) Reja va mavzu oilasi")
    seen = {}

    def fake(system, user, temperature=0.7, max_tokens=16000):
        seen["prompt"] = user
        return {"fan": "gumanitar",
                "slides": [{"brief": f"{i}-slayd", "category": "kartalar"}
                           for i in range(1, 9)]}

    original = llm_client._call_openrouter
    try:
        llm_client._call_openrouter = fake
        plan = html_slides.plan_outline("Navoiy ijodi", 8, "uz")
    finally:
        llm_client._call_openrouter = original

    outline = plan["slides"]
    check("reja to'liq", len(outline) == 8, str(len(outline)))
    check("birinchisi muqova", outline[0]["category"] == "muqova")
    check("oxirgisi yakun", outline[-1]["category"] == "yakun")
    check("mavzu oilasi olindi", plan["family"] == "gumanitar",
          plan["family"])

    # Kvota yo'q: model bir xil kategoriya bersa, u saqlanadi.
    # (Kod faqat diagramma va rasm kvotasini belgilaydi — qolgani tegilmaydi.)
    middle = [o["category"] for o in outline[2:-1]]
    check("ketma-ket takror majburan almashtirilmadi",
          all(c in ("kartalar", "diagramma", "matn_rasm") for c in middle)
          and sum(1 for c in middle if c == "kartalar") >= 1, str(middle))
    check("rasm kvotasi: har 10 slaydga 4 ta (8 slayd — 3 ta rasmli)",
          sum(1 for c in middle if c == "matn_rasm") == deck_logic.photo_quota(8) == 3, str(middle))
    # Gumanitar mavzuda diagramma majburlanmaydi: kvota uchun qo'yilgan begona statistika slaydi
    # taqdimotning fikrini uzardi. Lekin taqiqlanmaydi ham: reja bersa bittasi qoladi (test_taqdimot_mantiq.py).
    check("gumanitar mavzuda diagramma majburlanmaydi (kod o'zi qo'shmaydi, chegara 1)",
          sum(1 for c in middle if c == "diagramma") == 0 and deck_logic.chart_limit(8, "gumanitar") == 1, str(middle))
    check("rejada xilma-xillik kvotasi yo'q",
          "kamida oltita" not in seen["prompt"], "")
    check("rejada mazmunga qarab tanlash aytilgan",
          "MAZMUNGA QARAB" in seen["prompt"])
    check("gumanitar rejada voqealar/g'oyalar ketma-ketligi ijobiy aytilgan",
          prompts.get("uz").PLAN["narrative"] in seen["prompt"]
          and "shartli misol" not in seen["prompt"].lower())
    check("reja so'rovida sarlavha so'raladi", '"title"' in seen["prompt"])

    # AI javob bermasa ham reja tuzilishi kerak.
    def broken(*a, **k):
        raise RuntimeError("model javob bermadi")

    try:
        llm_client._call_openrouter = broken
        fallback = html_slides.plan_outline("Alisher Navoiy she'riyati",
                                            6, "uz")
    finally:
        llm_client._call_openrouter = original

    check("reja kelmasa ham slaydlar bor", len(fallback["slides"]) == 6)
    check("oila kalit so'zdan topildi", fallback["family"] == "gumanitar",
          fallback["family"])
    # Zaxira rejada raqamga tayanadigan kategoriya bo'lmasin: mavzuni
    # bilmay turib diagramma so'rash — statistika o'ylab toptirishdir.
    kinds = {o["category"] for o in fallback["slides"]}
    check("zaxirada raqamga tayanadigan boshqa kategoriya yo'q",
          not (kinds & {"korsatkichlar", "jadval", "vaqt_oqi"}), str(kinds))
    check("zaxira rejada diagramma yo'q (majburlanmaydi)",
          sum(1 for o in fallback["slides"] if o["category"] == "diagramma") == 0, str(kinds))


def check_family_shape():
    """Har mavzu oilasiga o'z yo'riqnomasi berilsin."""
    print("\n3b) Mavzuga moslashish")

    pairs = (("Amir Temur saltanati", "tarix"),
             ("Alisher Navoiy ijodi", "gumanitar"),
             ("Fotosintez jarayoni", "tabiiy"),
             ("Yashirin iqtisodiyot", "ijtimoiy"),
             ("Pedagogik mahorat", "amaliy"))
    for topic, want in pairs:
        got = deck_shape.of(topic)
        check(f"{topic} → {want}", got == want, got)

    check("model taxmini ustun", deck_shape.of("Mavzu", "aniq") == "aniq")
    check("notanish taxmin yiqitmaydi",
          deck_shape.of("Mavzu", "allaqanday") == "umumiy")

    # Hamma oilada diagramma mumkin; aniq raqam bilmasa "Shartli misol" deyiladi.
    human = deck_shape.guidance("gumanitar")
    social = deck_shape.guidance("ijtimoiy")
    exact = deck_shape.guidance("aniq")
    check("adabiyotda diagramma ham mumkin (tayyor haqiqiy ma'lumot bilan)",
          "DIAGRAMMA" in human and "haqiqiy ma'lumot" in human and "Shartli misol" not in human
          and "YOZMANG" not in human)
    check("adabiyotda iqtibos tavsiya qilingan", "Iqtibos bloki" in human)
    check("matematikada diagramma tabiiy (grafik)",
          "DIAGRAMMA bu yerda tabiiy" in exact and "STATISTIKA BU YERDA KERAK EMAS" not in exact)
    check("matematikada isbot aytilgan", "isbot" in exact)
    check("iqtisodda ko'rsatkich o'rinli", "o'rinli" in social)
    check("hamma oilada diagramma ma'lumoti tayyor va haqiqiy (o'zi to'qimaydi)",
          all("haqiqiy" in deck_shape.guidance(k).lower() for k in deck_shape.FAMILY_KEYS),
          str(deck_shape.FAMILY_KEYS))


def check_writer():
    print("\n4) Slaydlarni bo'laklab yozish")
    calls = []

    def fake(system, user, temperature=0.7, max_tokens=1800, accept=None, history=None):
        calls.append(user)
        # Mazmunli varaq: yupqa varaq qo'shimcha so'rov bilan
        # to'ldiriladi, bu yerda esa faqat bo'laklash sinaladi.
        block = ('<div class="list"><div class="item"><span class="item-dot">'
                 '</span><div class="item-text">Band.</div></div></div>')
        pages = [_page(f"Slayd {len(calls)}.{i}", block) for i in range(3)]
        return f"\n{html_slides.MARKER}\n".join(pages)

    def fake_plan(system, user, temperature=0.7, max_tokens=16000):
        return {"slides": [{"brief": f"{i}", "category": "kartalar"}
                           for i in range(1, 7)]}

    orig_text, orig_json = llm_client._call_openrouter_text, llm_client._call_openrouter
    orig_reworks = html_slides.MAX_REWORKS
    try:
        llm_client._call_openrouter_text = fake
        llm_client._call_openrouter = fake_plan
        # Bu yerda bo'laklash sinaladi; bir xil slaydlarni qayta yozish
        # (diversify) alohida testda — shuning uchun o'chirib qo'yiladi.
        html_slides.MAX_REWORKS = 0
        pages = html_slides.write_slides("Mavzu", 4, themes.get("ko'k"), "uz")
    finally:
        llm_client._call_openrouter_text = orig_text
        llm_client._call_openrouter = orig_json
        html_slides.MAX_REWORKS = orig_reworks

    check("so'ralgan slayd soni chiqdi", len(pages) == 6, str(len(pages)))
    # (Birinchi ikkitasi bo'laklar; undan keyingilari mantiq tekshiruvi qayta yozishlari.)
    check("bo'laklab so'raldi", len(calls) >= 2 and "1-slayddan" in calls[0]
          and "4-slayddan" in calls[1], f"{len(calls)} ta so'rov")
    check("rejadagi o'rin ko'rsatilgan", "→" in calls[0], calls[0][:60])
    check("ikkinchi bo'lak avvalgisini biladi",
          "qayta aytmang" in calls[1].lower(), calls[1][:80])


def check_browser_setup():
    print("\n5) Brauzer tayyorligi")
    original_globs = html_render._BROWSER_GLOBS
    original_system = html_render._SYSTEM_BROWSERS
    original_run = subprocess.run
    calls = []

    def fake_run(command, **kwargs):
        calls.append(list(command))

        class Result:
            # Brauzerni yuklab olish tushadi, kutubxonalar esa o'rnatiladi.
            returncode = 0 if "install-deps" in command else 1
            stdout = ""
            stderr = "tarmoq yo'q"

        return Result()

    try:
        # Brauzersiz server holatini yasaymiz.
        html_render._BROWSER_GLOBS = ("yo-q-*/chrome",)
        html_render._SYSTEM_BROWSERS = ()
        html_render._install_done = False
        subprocess.run = fake_run

        check("brauzersiz serverda topilmaydi", not html_render._executable())
        check("available() yolg'on aytmaydi", not html_render.available())

        failure = html_render.install_browser()
        check("o'zi o'rnatishga urinadi", bool(calls), str(calls))
        check("to'g'ri buyruq chaqiriladi",
              calls and calls[0][-3:] == ["install", "chromium"] or
              calls and "install" in calls[0], str(calls[:1]))
        check("xato matni qaytariladi", "tarmoq" in failure, failure)

        # Ikkinchi marta qayta yuklab olishga urinmasin.
        count = len(calls)
        html_render.install_browser()
        check("ikki marta yuklab olmaydi", len(calls) == count, str(len(calls)))

        # Brauzer bor, lekin GTK kutubxonalari yo'q — eng ko'p uchraydigan
        # holat. Kod kutubxonalarni o'rnatib, qayta sinashi kerak.
        calls.clear()
        html_render._deps_done = False
        failure = html_render.install_dependencies()
        check("kutubxonalar o'rnatiladi", bool(calls), str(calls))
        check("avval install-deps sinaladi",
              calls and "install-deps" in calls[0], str(calls[:1]))
        check("kutubxona xatosi qaytmadi", failure == "", failure)
    finally:
        subprocess.run = original_run
        html_render._BROWSER_GLOBS = original_globs
        html_render._SYSTEM_BROWSERS = original_system
        html_render._install_done = False
        html_render._deps_done = False

    check("brauzer topilganda o'rnatish so'ralmaydi",
          html_render.prepare(install=False) == "" if html_render._executable()
          else True)


def check_shot():
    print("\n6) Brauzerda suratga olish")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return False

    images = html_render.shoot([_page("Birinchi slayd")], out_dir="temp")
    check("slayd suratga olindi", len(images) == 1, str(len(images)))
    if not images:
        return True
    try:
        from PIL import Image
        with Image.open(images[0]) as picture:
            size = picture.size
            colours = picture.convert("RGB").getcolors(maxcolors=200000) or []
        check("surat 1920×1080", size == (1920, 1080), str(size))
        check("slayd bo'sh emas", len(colours) > 2, str(len(colours)))
    finally:
        for image in images:
            if os.path.exists(image):
                os.remove(image)
    return True


def check_editable():
    print("\n7) Tahrirlanadigan PPTX")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("zumrad")
    font = html_slides.FONT_STACK
    slide = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:84px;background:#FFFFFF;
    font-family:{font};overflow:hidden}}
    h2{{font-size:52px;color:#{theme.heading};font-weight:700}}
    .bar{{width:180px;height:9px;background:#{theme.accent};margin:26px 0 40px}}
    .card{{background:#{theme.accent_soft};border-radius:20px;padding:30px;
    width:520px}}
    .v{{font-size:56px;font-weight:700;color:#{theme.accent}}}
    table{{border-collapse:collapse;width:700px;margin-top:40px}}
    th{{background:#{theme.accent};color:#FFFFFF;font-size:22px;padding:14px}}
    td{{font-size:21px;color:#{theme.body};padding:13px}}
    </style></head><body>
    <h2>Bandlik ko'rsatkichlari<br>ikkinchi qator</h2>
    <div class="bar"></div>
    <div class="card"><div class="v">14,4 mln</div></div>
    <table><tr><th>Hudud</th><th>2026</th></tr>
    <tr><td>Toshkent shahri</td><td>1 260</td></tr></table>
    <svg width="400" height="200"><circle cx="100" cy="100" r="80"
    fill="#{theme.accent}"/></svg></body></html>"""

    path = html_render.render([slide], out_dir="temp", name="sinov")
    try:
        from pptx import Presentation
        from pptx.util import Pt

        presentation = Presentation(path)
        check("slayd yaratildi", len(presentation.slides._sldIdLst) == 1)
        check("slayd 16:9 varaq",
              abs(presentation.slide_width / 914400 - 13.333) < 0.01
              and abs(presentation.slide_height / 914400 - 7.5) < 0.01)

        shapes = list(list(presentation.slides)[0].shapes)
        texts = [s.text_frame.text for s in shapes
                 if s.has_text_frame and s.text_frame.text.strip()]
        check("sarlavha matn bo'lib turibdi",
              any("Bandlik ko'rsatkichlari" in t for t in texts), str(texts[:4]))
        check("qator ko'chishi saqlandi",
              any("\n" in t for t in texts), str(texts[:4]))
        check("ko'rsatkich matni bor", any("14,4 mln" in t for t in texts))

        check("jadval haqiqiy jadval", any(s.has_table for s in shapes))
        table = next(s.table for s in shapes if s.has_table)
        check("jadval kataklari o'qiladi",
              table.cell(0, 0).text == "Hudud"
              and table.cell(1, 0).text == "Toshkent shahri",
              table.cell(0, 0).text)

        pictures = [s for s in shapes if s.shape_type == 13]
        check("diagramma rasm bo'lib qo'yildi", len(pictures) == 1,
              str(len(pictures)))
        check("rasm butun varaqni egallamaydi",
              all(p.width < presentation.slide_width * 0.9 for p in pictures),
              str([p.width for p in pictures]))

        # Bezak bloklari — shakl; matnsiz.
        filled = [s for s in shapes
                  if s.shape_type == 1 and not s.text_frame.text.strip()]
        check("bezak bloklari shakl bo'ldi", len(filled) >= 2, str(len(filled)))

        title = next(s for s in shapes if s.has_text_frame
                     and "Bandlik" in s.text_frame.text)
        run = title.text_frame.paragraphs[0].runs[0]
        check("sarlavha o'lchami saqlandi",
              abs(run.font.size.pt - 26) < 1.5, str(run.font.size.pt))
        check("shrift PowerPointnikiga o'girildi",
              run.font.name == "Arial", str(run.font.name))
        check("rang saqlandi",
              str(run.font.color.rgb) == theme.heading.upper(),
              str(run.font.color.rgb))
        check("slayd foni oq",
              str(list(presentation.slides)[0].background.fill.fore_color.rgb)
              == "FFFFFF")
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_layout_guard():
    """Joylashuv tekshiruvi va tuzatish bosqichi.

    AI HTML ni brauzersiz yozadi, shuning uchun ba'zan matn ustiga
    matn tushadi yoki mazmun yuqoriga to'planib qoladi. Buni faqat
    brauzer ko'radi — shuning uchun slayd chizilishidan oldin
    tekshiriladi va bir marta qayta so'raladi.
    """
    print("\n8) Joylashuv qorovuli")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    font = html_slides.FONT_STACK

    broken = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:84px;background:#FFFFFF;
    font-family:{font};overflow:hidden}}
    h2{{font-size:48px;color:#{theme.heading}}}
    .line{{position:relative;height:6px;background:#{theme.accent};margin-top:30px}}
    .card{{position:absolute;bottom:100%;margin-bottom:40px;width:320px;
    background:#{theme.accent_soft};padding:24px}}
    .c1{{left:0}} .c2{{left:460px}}
    </style></head><body><h2>Vaqt o'qi</h2><div class="line">
    <div class="card c1"><b>2022</b><div>Birinchi.</div></div>
    <div class="card c2"><b>2023</b><div>Ikkinchi.</div></div></div></body></html>"""

    whole = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:84px;background:#FFFFFF;
    font-family:{font};overflow:hidden;display:flex;flex-direction:column;
    justify-content:space-between}}
    h2{{font-size:48px;color:#{theme.heading}}}
    .row{{display:flex;gap:40px}}
    .card{{flex:1;background:#{theme.accent_soft};padding:30px;font-size:32px}}
    .foot{{font-size:20px;color:#{theme.muted}}}
    </style></head><body><h2>To'g'ri joylashgan slayd</h2>
    <div class="row"><div class="card"><b>2022</b><div>Birinchi voqea.</div></div>
    <div class="card"><b>2023</b><div>Ikkinchi voqea.</div></div></div>
    <div class="foot">Manba: statistika qo'mitasi</div></body></html>"""

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            page = context.new_page()
            page.set_content(broken, wait_until="load")
            problems = html_extract.check_layout(page)
            check("buzuq joylashuv topiladi", bool(problems), str(problems))
            check("matn ustiga matn ko'riladi",
                  any("matn ustiga matn" in item for item in problems),
                  str(problems))
            check("bo'sh pastki qism ko'riladi",
                  any("bo'sh qolgan" in item for item in problems),
                  str(problems))

            page.set_content(whole, wait_until="load")
            check("to'g'ri slaydda shikoyat yo'q",
                  html_extract.check_layout(page) == [],
                  str(html_extract.check_layout(page)))
            context.close()
        finally:
            browser.close()

    # Tuzatish bosqichi chaqiriladimi va natijasi ishlatiladimi.
    asked = []

    def repair(html, problems):
        asked.append(problems)
        return whole

    path = html_render.render([broken], out_dir="temp", name="sinov",
                              repair=repair)
    try:
        check("buzuq slayd tuzatishga yuboriladi", bool(asked), str(asked))
        from pptx import Presentation
        texts = [shape.text_frame.text
                 for shape in list(Presentation(path).slides)[0].shapes
                 if shape.has_text_frame]
        check("tuzatilgan slayd ishlatildi",
              any("To'g'ri joylashgan" in t for t in texts), str(texts[:3]))
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_decoration():
    """Shaffof bezak va doira to'g'ri o'girilishi."""
    print("\n9) Bezak ranglari va shakllari")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    page_html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;background:#FFFFFF;overflow:hidden;
    position:relative;font-family:{html_slides.FONT_STACK}}}
    .dot{{position:absolute;border-radius:50%;background:#{theme.accent};
    opacity:.08;width:200px;height:200px;top:120px;left:160px}}
    .hidden{{position:absolute;top:-400px;left:40px;width:300px;height:300px;
    background:#{theme.accent}}}
    h1{{font-size:56px;color:#{theme.heading};padding:400px 90px}}
    </style></head><body><div class="dot"></div><div class="hidden"></div>
    <h1>Bezak sinovi</h1></body></html>"""

    path = html_render.render([page_html], out_dir="temp", name="sinov")
    try:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE

        shapes = list(list(Presentation(path).slides)[0].shapes)
        ovals = [s for s in shapes
                 if s.shape_type == 1 and s.auto_shape_type == MSO_SHAPE.OVAL]
        check("border-radius 50% doira bo'ldi", len(ovals) == 1, str(len(ovals)))
        if ovals:
            colour = str(ovals[0].fill.fore_color.rgb)
            check("shaffof bezak och rangga o'girildi",
                  colour != theme.accent.upper() and colour != "FFFFFF", colour)
        filled = [s for s in shapes if s.shape_type == 1]
        check("slayddan chiqqan blok qo'yilmadi", len(filled) == 1,
              str(len(filled)))
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_icons():
    """Tayyor ikonkalar — eski tizimdagi 142 ta siluet."""
    print("\n11) Ikonkalar")
    from services.premium_presentation import icon_render

    names = icon_render.icon_names()
    check("ikonkalar joyida", len(names) > 100, str(len(names)))
    check("tanish nomlar bor",
          all(name in names for name in ("education", "finance", "research")),
          str(names[:5]))

    rules = html_slides.shell_rules(themes.get("zumrad"), "uz")
    check("promptda ikonka aytilgan", "data-icon" in rules)
    check("promptda ro'yxat berilgan", "education" in rules)

    theme = themes.get("zumrad")
    page = ('<html><body>'
            '<img data-icon="education" class="ikon">'
            '<img data-icon="finance" class="ikon" data-icon-color="FFFFFF">'
            '<img data-icon="yo-q-bunday-ikonka" class="ikon" style="width:60px">'
            '</body></html>')
    filled, count = html_images.apply_icons([page], theme)

    check("ikonkalar qo'yildi", count >= 2, str(count))
    check("HTML ichiga joylashdi",
          filled[0].count('src="data:image/png;base64,') >= 2, str(count))
    check("noma'lum nom slaydni buzmaydi", "<img" not in filled[0]
          or filled[0].count("<img") <= count, filled[0][:80])

    # Rang: aksent va oq — ikki xil fayl bo'lishi kerak.
    education = icon_render.resolve("education")
    check("ikonka fayli topiladi", bool(education), str(education))
    if education:
        painted = icon_render.tinted(education, theme.accent)
        white = icon_render.tinted(education, "FFFFFF")
        check("ikonka bo'yaladi", bool(painted) and painted != white,
              f"{painted} / {white}")
        from PIL import Image

        with Image.open(painted) as image:
            pixels = list(image.convert("RGBA").getdata())
        ink = {p[:3] for p in pixels if p[3] > 200}
        wanted = tuple(int(theme.accent[i:i + 2], 16) for i in (0, 2, 4))
        check("bo'yog'i sxema rangida", ink == {wanted} if ink else False,
              str(list(ink)[:3]))


def check_accent_strip():
    """Bir tomonlama chegara butun ramka bo'lib qolmasin."""
    print("\n12) Aksent chizig'i")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("zumrad")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    .card{{width:600px;height:300px;background:#{theme.accent_soft};
    border-radius:20px;border-top:8px solid #{theme.accent};padding:40px}}
    .boxed{{width:600px;height:200px;margin-top:60px;
    border:4px solid #{theme.accent};padding:30px}}
    </style></head><body>
    <div class="card"><p>Tepasida aksent chizig'i</p></div>
    <div class="boxed"><p>To'liq ramka</p></div></body></html>"""

    path = html_render.render([page], out_dir="temp", name="sinov")
    try:
        from pptx import Presentation

        shapes = [s for s in list(Presentation(path).slides)[0].shapes
                  if s.shape_type == 1]
        # Kartochka + uning tepasidagi tasma + to'liq ramkali blok.
        strips = [s for s in shapes if s.height / 914400 < 0.12]
        check("aksent chizig'i alohida tasma bo'ldi", len(strips) == 1,
              str([round(s.height / 914400, 3) for s in shapes]))
        outlined = [s for s in shapes if s.line.fill.type == 1]
        check("to'liq ramka ramka bo'lib qoldi", len(outlined) == 1,
              str(len(outlined)))
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_inline_text():
    """Abzats ichidagi <b>/<span> matni ajralib ketmasligi.

    Ekstraktor faqat elementning O'Z matn tugunlarini olardi. Abzats
    ichida <b> bo'lsa, uning matni otasidan tushib qolar va alohida
    quti bo'lib o'sha abzatsning USTIGA chiqardi: varaqda matn ham
    uzilgan, ham ustma-ust bo'lib ko'rinardi.
    """
    print("\n13) Abzats ichidagi ajratilgan matn")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    h2{{font-size:52px;color:#{theme.heading}}}
    p{{font-size:28px;color:#{theme.body};max-width:1200px;line-height:1.5;
    margin-top:40px}}
    b{{color:#{theme.accent}}}
    .uzun{{max-width:700px}}
    </style></head><body>
    <h2>Sarlavha <b>ajratilgan</b> so'z bilan</h2>
    <p>Yalpi ichki mahsulot <b>2026-yilda</b> pasaydi.</p>
    <p class="uzun">Bu ko'rsatkich <b>uch yil</b> davomida pasayishda davom
    etishi va ishlab chiqarish hajmiga hamda bandlik darajasiga sezilarli
    ta'sir ko'rsatishi kutilmoqda.</p>
    </body></html>"""

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            page_handle = context.new_page()
            page_handle.set_content(page, wait_until="load")
            blocks = [b for b in html_extract.read_layout(page_handle)["blocks"]
                      if b["kind"] == "text"]
            problems = html_extract.check_layout(page_handle)
            context.close()
        finally:
            browser.close()

    texts = [b["text"] for b in blocks]
    check("har abzats bitta quti", len(blocks) == 3, str(len(blocks)))
    check("ajratilgan so'z o'z joyida qoldi",
          any("2026-yilda pasaydi" in t for t in texts), str(texts))
    check("sarlavha ham butun",
          any(t.startswith("Sarlavha ajratilgan so'z") for t in texts),
          str(texts[:1]))
    check("matn ikki marta olinmadi",
          sum(t.count("2026-yilda") for t in texts) == 1, str(texts))
    check("soxta to'qnashuv yo'q",
          not any("matn ustiga matn" in item for item in problems),
          str(problems))

    single = [b for b in blocks if b.get("lines") == 1]
    multi = [b for b in blocks if b.get("lines", 1) > 1]
    check("qator soni o'lchanadi", bool(single) and bool(multi),
          str([b.get("lines") for b in blocks]))


def check_text_box_width():
    """Matn qutisi brauzerdagi o'lchamda qolsin.

    Ilgari har quti o'n piksel kengaytirilardi. Ko'p qatorli matnda bu
    o'rashni o'zgartirar, matn qayta o'ralib qo'shnisining ustiga
    chiqardi.
    """
    print("\n14) Matn qutisining kengligi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    .box{{width:800px;font-size:26px;color:#{theme.body};line-height:1.5}}
    </style></head><body>
    <div class="box">Bu matn sakkiz yuz piksel kenglikdagi blokda turadi va
    bir necha qatorga joylashadi, shuning uchun uning kengligi aynan
    saqlanishi kerak.</div></body></html>"""

    path = html_render.render([page], out_dir="temp", name="sinov")
    try:
        from pptx import Presentation

        shape = next(s for s in list(Presentation(path).slides)[0].shapes
                     if s.has_text_frame and s.text_frame.text.strip())
        # 800 px = 5.56 dyuym. Zaxira ikki pikseldan oshmasin.
        width = shape.width / 914400
        check("ko'p qatorli quti o'z kengligida",
              abs(width - 800 * 13.333 / 1920) < 0.03, f"{width:.3f} dyuym")
        check("matn to'liq ko'chdi",
              "saqlanishi kerak" in shape.text_frame.text,
              shape.text_frame.text[-40:])
        check("o'rash yoqilgan", shape.text_frame.word_wrap is True)
    finally:
        if os.path.exists(path):
            os.remove(path)


def check_double_text():
    """Bir matn slaydda ikki marta yozilmasin.

    Dizayn qilayotgan model sarlavhaga soya yoki nur berish uchun
    uning ikkinchi nusxasini qo'yadi: `<span>` ichida, ustma-ust
    `position:absolute` bilan yoki `filter: blur` qo'yilgan qatlamda.
    Brauzerda ikkalasi ustma-ust tushib bittadek ko'rinadi, PowerPoint
    esa ikkita alohida matn qutisi chizadi — mijoz muqovada sarlavha
    ikki marta yozilganini ko'radi.

    Chizuvchi nusxani olib tashlashi va tekshiruv HTML ning o'zi
    tuzatilishini so'rashi kerak. Ayni paytda turli joydagi bir xil
    matn (masalan ikki kartada bir sarlavha) o'chib ketmasligi kerak.
    """
    print("\n15) Matn ikki marta yozilishi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    head = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    h1{{font-size:88px;color:#{theme.heading};position:relative}}
    .soya{{position:absolute;left:6px;top:6px;color:rgba(0,0,0,.35)}}
    .nur{{position:absolute;left:90px;top:90px;filter:blur(6px);
    color:#{theme.accent}}}
    .izoh{{margin-top:48px;font-size:28px;color:#{theme.body};
    line-height:1.6;max-width:1400px}}
    .karta{{display:inline-block;width:520px;padding:32px;
    background:#{theme.accent_soft};margin-right:24px}}
    .karta h3{{font-size:32px;color:#{theme.heading}}}
    </style></head><body>"""
    tail = "</body></html>"

    pages = {
        # Soya uchun ustma-ust qo'yilgan nusxa.
        "soya": head + """
        <h1><span class="soya">Muqova sarlavhasi</span>Muqova sarlavhasi</h1>
        <p class="izoh">Sarlavha ostidagi izoh matni.</p>""" + tail,
        # Xiralashtirilgan "nur" qatlami.
        "nur": head + """
        <h1 class="nur">Muqova sarlavhasi</h1>
        <h1>Muqova sarlavhasi</h1>
        <p class="izoh">Sarlavha ostidagi izoh matni.</p>""" + tail,
        # Matn oqimi ichidagi nusxa: innerText ikki marta qaytaradi.
        "oqim": head + """
        <h1><span style="color:rgba(0,0,0,.2)">Muqova sarlavhasi</span>Muqova sarlavhasi</h1>
        <p class="izoh">Sarlavha ostidagi izoh matni.</p>""" + tail,
        # Turli joydagi bir xil matn — nusxa emas, ikkalasi qolsin.
        "alohida": head + """
        <h1>Ikki karta</h1>
        <div class="karta"><h3>Yalpi ichki mahsulot</h3></div>
        <div class="karta"><h3>Yalpi ichki mahsulot</h3></div>
        <p class="izoh">Bir xil sarlavha ikki kartada, lekin ustma-ust emas.</p>"""
        + tail,
    }

    from playwright.sync_api import sync_playwright

    found = {}
    warned = {}
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for name, html in pages.items():
                handle = context.new_page()
                handle.set_content(html, wait_until="load")
                found[name] = [
                    block["text"]
                    for block in html_extract.read_layout(handle)["blocks"]
                    if block["kind"] == "text"]
                warned[name] = any("ikki marta yozilgan" in item
                                   for item in html_extract.check_layout(handle))
                handle.close()
            context.close()
        finally:
            browser.close()

    for name in ("soya", "nur", "oqim"):
        titles = [t for t in found[name] if "Muqova sarlavhasi" in t]
        check(f"{name}: sarlavha bir marta tushdi",
              len(titles) == 1 and titles[0] == "Muqova sarlavhasi",
              str(titles))

    check("soya: HTML tuzatilishi so'raladi", warned["soya"])
    check("nur: HTML tuzatilishi so'raladi", warned["nur"])

    apart = [t for t in found["alohida"] if t == "Yalpi ichki mahsulot"]
    check("turli joydagi bir xil matn saqlandi", len(apart) == 2, str(apart))
    check("alohida matn nusxa deb sanalmadi", not warned["alohida"])


def check_no_shadow():
    """Slaydda soya umuman qolmasin.

    Soya PowerPointga o'tmaydi: shakl soyasini biz o'chiramiz, matn
    soyasini esa model ko'pincha matnning ikkinchi nusxasi bilan
    chizadi — shunda sarlavha ikki marta yozilgan bo'lib chiqadi.
    Shuning uchun soya HTML ning o'zidan kesib tashlanadi: model
    qoidani unutsa ham slaydda soya qolmaydi.
    """
    print("\n16) Soya butunlay olib tashlanadi")
    theme = themes.get("ko'k")

    page = ("<!DOCTYPE html><html><head><style>"
            ".karta{box-shadow:0 4px 12px rgba(0,0,0,.2);width:400px}"
            "h1{text-shadow:2px 2px 6px #000;font-size:80px}"
            ".nur{filter:drop-shadow(0 2px 4px rgba(0,0,0,.3))}"
            ".xira{filter:blur(4px) drop-shadow(0 2px 4px #000)}"
            "</style></head><body>"
            '<div class="karta" style="box-shadow:0 2px 4px #0002;color:red">'
            "<h1>Sarlavha</h1></div></body></html>")

    out = html_slides.strip_shadows(page)
    check("slayd o'qildi", bool(out))

    check("box-shadow qolmadi", "box-shadow" not in out.lower())
    check("text-shadow qolmadi", "text-shadow" not in out.lower())
    check("drop-shadow qolmadi", "drop-shadow" not in out.lower())
    check("blur o'z joyida qoldi", "blur(4px)" in out, out[-160:])
    check("boshqa uslub tegilmadi",
          "width:400px" in out and "color:red" in out and "80px" in out, out)

    check("dizayn tizimida soya yo'q",
          "shadow" not in deck_style.stylesheet(theme).lower())


def check_repair_keeps_images():
    """Slayd qayta chizilganda rasm va ikonka yo'qolmasin.

    Tuzatish so'rovi slaydning butun HTML ini modelga yuborardi —
    ichidagi `src="data:image/png;base64,..."` bilan birga. Bitta
    fotosurat yuz minglab belgi bo'ladi: so'rov kontekstga sig'maydi,
    sig'sa ham model uzun satrni qayta yoza olmay rasmni tushirib
    qoldiradi. Natijada slaydda buzuq rasm belgisi alt matni bilan
    qolardi — mijoz uni "ortiqcha snoska" deb ko'rardi.
    """
    print("\n17) Tuzatishda rasm saqlanadi")
    theme = themes.get("ko'k")

    photo = "data:image/png;base64," + "A" * 4000
    page = ("<!DOCTYPE html><html><head><style>"
            ".foto{width:600px}</style></head><body>"
            f'<img class="foto" src="{photo}" alt="Sanoat">'
            '<img class="ikon" src="data:image/png;base64,BBBB" alt="">'
            "<h1>Sarlavha</h1></body></html>")

    parked, store = html_slides._park_images(page)
    check("rasm so'rovdan chiqarildi", "base64,AAAA" not in parked)
    check("belgi qo'yildi", 'src="#rasm1"' in parked, parked[:200])
    check("so'rov qisqardi", len(parked) < len(page) - 3900,
          f"{len(page)} → {len(parked)}")
    check("ikkala rasm ham saqlandi", len(store) == 2, str(len(store)))
    check("belgilar qaytariladi",
          html_slides._unpark_images(parked, store) == page)

    # Model belgini tushirib qoldirsa — buzuq rasm qolmasin.
    lost = parked.replace('src="#rasm1"', "")
    restored = html_slides._restore(lost, theme)
    check("egasiz rasm blokka aylandi",
          "<img" not in restored.replace('<img class="ikon"', ""),
          restored[:300])
    check("sarlavha joyida", "Sarlavha" in restored)


def check_photo_has_no_text():
    """Rasm suratiga uning ustidagi matn tushmasin.

    Brauzerning element surati ELEMENTNI emas, sahifaning o'sha
    joyini oladi. Muqovada fotosurat butun slaydni egallaydi,
    shuning uchun sarlavha, ost sarlavha va pastki qator rasmning
    ichiga ham kirib qolardi. Keyin biz o'sha matnlarni yana haqiqiy
    matn qutisi qilib ustiga qo'yardik — mijoz har bir qatorni ikki
    marta, bir-biridan sal siljigan holda ko'rardi.

    Bezak qatlami (to'q parda) esa rasmda QOLISHI kerak: u
    PowerPointda alohida shakl bo'lib chiqmaydi.
    """
    print("\n18) Rasm ichida matn qolmasin")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    # Bir rangli "fotosurat": ustidagi matn bo'lsa darhol bilinadi.
    photo = ("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5v"
             "cmcvMjAwMC9zdmciIHdpZHRoPSI4MDAiIGhlaWdodD0iNDUwIj48cmVjdCB3"
             "aWR0aD0iODAwIiBoZWlnaHQ9IjQ1MCIgZmlsbD0iI0ZGRkZGRiIvPjwvc3Zn"
             "Pg==")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;font-family:{html_slides.FONT_STACK};
    overflow:hidden}}
    .slide{{position:relative;width:1920px;height:1080px;overflow:hidden}}
    .photo{{position:absolute;inset:0;width:100%;height:100%;
    object-fit:cover}}
    .parda{{position:absolute;inset:0;background:rgb(20,40,70)}}
    .ichi{{position:absolute;left:0;right:0;top:400px;text-align:center;
    color:#FFFFFF}}
    h1{{font-size:88px}}
    .belgi{{position:absolute;left:100px;top:900px}}
    </style></head><body><div class="slide">
    <img class="photo" src="{photo}" alt="">
    <div class="parda"></div>
    <div class="ichi"><h1>MUQOVA SARLAVHASI</h1></div>
    <svg class="belgi" width="300" height="120">
      <rect width="300" height="120" fill="#FFFFFF"></rect>
      <text x="20" y="70" font-size="40" fill="#000000">Diagramma</text>
    </svg>
    </div></body></html>"""

    out = os.path.join("temp", "sinov_surat")
    os.makedirs(out, exist_ok=True)
    from playwright.sync_api import sync_playwright

    blocks = []
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                device_scale_factor=1)
            handle = context.new_page()
            handle.set_content(page, wait_until="load")
            blocks = html_extract.read_layout(handle)["blocks"]
            html_extract.capture_images(handle, blocks, out, 1)
            after = handle.evaluate(
                "() => getComputedStyle(document.querySelector('h1'))"
                ".visibility")
            context.close()
        finally:
            browser.close()

    shots = [b for b in blocks if b.get("path")]
    check("ikkala vizual ham suratga olindi", len(shots) == 2, str(len(shots)))
    check("matn qayta ko'rinadigan qilindi", after == "visible", str(after))

    from PIL import Image

    try:
        wide = next(b for b in shots if b["w"] > 1000)
        small = next(b for b in shots if b["w"] < 1000)

        image = Image.open(wide["path"]).convert("RGB")
        band = image.crop((300, 400, 1620, 520))
        check("fotosuratda sarlavha qolmadi",
              len(set(band.getdata())) == 1,
              f"{len(set(band.getdata()))} xil rang")
        check("parda rasmda qoldi",
              band.getpixel((10, 10)) == (20, 40, 70),
              str(band.getpixel((10, 10))))

        mark = Image.open(small["path"]).convert("RGB")
        check("diagramma o'z yozuvini saqladi",
              len(set(mark.getdata())) > 1,
              f"{len(set(mark.getdata()))} xil rang")
    finally:
        for block in shots:
            if os.path.exists(block["path"]):
                os.remove(block["path"])


def check_rotated_label():
    """Tik yozilgan o'q yozuvi PowerPointda ham tik tursin.

    Diagrammaning tik o'q yozuvi (`rotate(-90deg)` yoki
    `writing-mode: vertical-rl`) uchun brauzer ingichka va baland
    qamrov beradi. Uni shundayligicha matn qutisi qilsak, PowerPoint
    har harfni alohida qatorga tushirib yuboradi — slaydda chetda
    bir ustun harf turardi.
    """
    print("\n19) Burilgan o'q yozuvi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    .oq{{width:360px;font-size:24px;transform:rotate(-90deg);
    position:absolute;left:60px;top:500px}}
    .tik{{font-size:24px;writing-mode:vertical-rl;position:absolute;
    left:300px;top:400px}}
    .yotiq{{font-size:24px;position:absolute;left:700px;top:400px}}
    </style></head><body>
    <div class="oq">Iqtisodiyotga ta'sir (%)</div>
    <div class="tik">Hajmi</div>
    <div class="yotiq">Oddiy yozuv</div>
    </body></html>"""

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            handle = context.new_page()
            handle.set_content(page, wait_until="load")
            blocks = [b for b in html_extract.read_layout(handle)["blocks"]
                      if b["kind"] == "text"]
            context.close()
        finally:
            browser.close()

    found = {b["text"]: b for b in blocks}
    axis = found.get("Iqtisodiyotga ta'sir (%)")
    check("o'q yozuvi topildi", axis is not None, str(list(found)))
    if axis:
        check("burilish o'lchandi", axis.get("rotation") == -90,
              str(axis.get("rotation")))
        check("quti burilishdan oldingi o'lchamda",
              axis["w"] > axis["h"] and axis["w"] > 300,
              f"{axis['w']:.0f}x{axis['h']:.0f}")
        check("bitta qatorga sig'di", axis.get("lines") == 1,
              str(axis.get("lines")))

    upright = found.get("Hajmi")
    check("vertical-rl ham burilgan deb olindi",
          upright is not None and upright.get("rotation") == 90,
          str(upright.get("rotation") if upright else None))

    plain = found.get("Oddiy yozuv")
    check("oddiy yozuv burilmadi",
          plain is not None and not plain.get("rotation"),
          str(plain.get("rotation") if plain else None))


def check_side_gap():
    """Slaydning bir yoni bo'sh qolganini tekshiruv ko'rsin.

    Diagramma ko'pincha shunday buziladi: model ustunlarga qat'iy
    `width` berib, ularni `flex` qatoriga tiqadi — ustunlar chap
    chekkaga to'planadi va slaydning o'ng yarmi bo'm-bo'sh qoladi.
    Tepadan pastga qarab tekshiruvchi qoidalar buni ko'rmasdi.

    Markazga qo'yilgan blok (ikki yoni baravar bo'sh) xato emas —
    u ataylab shunday qilingan.
    """
    print("\n20) Bo'sh yon maydonini o'lchash")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    head = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    h2{{font-size:52px;color:#{theme.heading};margin-bottom:60px}}
    .ustun{{width:100px;background:#{theme.accent}}}
    .qator{{display:flex;gap:20px;align-items:flex-end;height:520px}}
    .keng{{justify-content:space-between}}
    .keng .ustun{{flex:1}}
    .markaz{{margin:0 auto;width:900px;height:520px;
    background:#{theme.accent_soft}}}
    .yon{{display:flex;gap:40px;height:520px}}
    .yon>div{{flex:1;background:#{theme.accent_soft}}}
    </style></head><body><h2>Sarlavha</h2>"""
    tail = "</body></html>"
    bars = "".join(f'<div class="ustun" style="height:{h}%"></div>'
                   for h in (90, 80, 70, 60, 50, 40, 30))

    pages = {
        # Ustunlar chap chekkada — xato.
        "chap": head + f'<div class="qator">{bars}</div>' + tail,
        # O'sha ustunlar butun enni egallagan — to'g'ri.
        "keng": head + f'<div class="qator keng">{bars}</div>' + tail,
        # Markazga qo'yilgan blok — xato emas.
        "markaz": head + '<div class="markaz"></div>' + tail,
        # Ikki ustunli slayd — xato emas.
        "ikki": head + '<div class="yon"><div></div><div></div></div>' + tail,
    }

    from playwright.sync_api import sync_playwright

    seen = {}
    problems = {}
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for name, html in pages.items():
                handle = context.new_page()
                handle.set_content(html, wait_until="load")
                seen[name] = html_extract.gap_area(handle)
                problems[name] = html_extract.check_layout(handle)
                handle.close()
            context.close()
        finally:
            browser.close()

    check("chap chekkaga siqilgani topildi", seen["chap"] is not None)
    check("butun enni egallagani bo'sh emas", seen["keng"] is None)
    check("markazdagi blok bo'sh emas", seen["markaz"] is None)
    check("ikki ustunli slayd bo'sh emas", seen["ikki"] is None)

    area = seen["chap"]
    if area:
        check("bo'sh yon o'ng tomonda", area["side"] == "right",
              str(area["side"]))
        check("maydon o'lchamlari to'g'ri",
              area["w"] > 1920 * 0.30 and area["h"] > 1080 * 0.15,
              f"{area['w']:.0f}x{area['h']:.0f}")
        check("bo'sh yon xato deb sanalmadi",
              not any("bir yoniga" in item for item in problems["chap"]),
              str(problems["chap"]))

        # Bo'sh joyga izoh qo'yiladi — slayd qayta chizilmaydi.
        filled = html_slides.fill_gap(
            pages["chap"], area, theme, "uz")
        check("izohsiz slayd o'zgarmaydi", filled == pages["chap"],
              "model chaqirilmasligi kerak edi")

    # Diagramma endi kod chizadi va u butun enni egallaydi — model
    # uni tor qilib qo'ya olmaydi.
    svg = deck_charts.draw(
        '<div class="chart" data-kind="bar" data-labels="a,b" '
        'data-series="X: 1,2"></div>', theme)
    check("diagramma butun enni egallaydi",
          f'width="{deck_charts.W}"' in svg, svg[:120])


def check_gap_text():
    """Bo'sh yonga diagramma izohi qo'yilsin.

    Slaydning bir yoni bo'sh qolsa uni QAYTA CHIZISH shart emas:
    joylashuv to'g'ri, shunchaki joy bor. O'sha joyga diagrammani
    tushuntiruvchi matn qo'yiladi — slayd ham to'ladi, mazmuni ham
    boyiydi.
    """
    print("\n21) Bo'sh yonga qo'yiladigan izoh")
    theme = themes.get("ko'k")
    page = ("<!DOCTYPE html><html><head><style>"
            ".q{width:600px;height:500px}</style></head><body>"
            '<div class="q">Diagramma<svg width="10" height="10"></svg></div>'
            '</body></html>')
    area = {"side": "right", "x": 800.0, "y": 300.0, "w": 900.0, "h": 500.0}

    # Modelni chaqirmaymiz — matnni o'zimiz beramiz.
    izoh = ("Ko'rsatkich 2020-yildagi 60 foizdan 2026-yilga kelib 30 "
            "foizga tushgan. Bu <kurashish> choralari samara berayotganini "
            "bildiradi.")
    asl = html_slides.explain_visual
    html_slides.explain_visual = lambda *a, **k: izoh
    try:
        out = html_slides.fill_gap(page, area, theme, "uz")
    finally:
        html_slides.explain_visual = asl

    check("izoh slaydga qo'shildi", "foizga tushgan" in out, out[-200:])
    check("bo'sh joyga qo'yildi", "left:848px" in out, out[-260:])
    check("</body> ichida qoldi", out.rstrip().endswith("</body></html>"),
          out[-40:])
    check("asl mazmun o'zgarmadi", '<div class="q">Diagramma<svg' in out)
    check("teg qochirildi", "&lt;kurashish&gt;" in out and "<kurashish>" not in out)
    check("aksent chizig'i qo'yildi", 'class="rule"' in out)

    # Maydon juda kichik bo'lsa tegilmaydi.
    tor = html_slides.fill_gap(page, {"x": 0, "y": 0, "w": 150, "h": 500},
                               theme, "uz")
    check("tor joyga matn tiqilmaydi", tor == page)
    check("maydonsiz chaqiruv xavfsiz",
          html_slides.fill_gap(page, None, theme, "uz") == page)


def check_text_spill():
    """Matn o'z qutisidan chiqib ketgani topilsin.

    Sxemalarda model natija tugunini doira qilib chizadi va ichiga
    ikki so'zlik yorliq yozadi. Doiraga matn sig'maydi: harflar
    chetidan chiqib, bog'lovchi chiziqqa minadi. Brauzer buni aniq
    aytadi — mazmun qutidan kattami yoki yo'q.
    """
    print("\n22) Matn qutisiga sig'masligi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    head = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1920px;height:1080px;padding:90px;background:#FFFFFF;
    font-family:{html_slides.FONT_STACK};overflow:hidden}}
    h2{{font-size:52px;color:#{theme.heading};margin-bottom:60px}}
    .doira{{width:110px;height:110px;border-radius:50%;
    background:#{theme.accent};color:#FFFFFF;font-size:28px;
    display:flex;align-items:center;justify-content:center;
    text-align:center}}
    .keng{{width:240px;height:240px}}
    .quti{{width:520px;padding:28px;background:#{theme.accent_soft};
    border-radius:16px;font-size:26px;color:#{theme.body}}}
    .qator{{display:flex;gap:48px;align-items:center;height:420px}}
    </style></head><body><h2>Sxema</h2>"""
    tail = "</body></html>"

    pages = {
        # Doiraga uzun yorliq — sig'maydi.
        "toshgan": head + '<div class="qator"><div class="doira">'
                   "Yashirin Iqtisodiyot</div></div>" + tail,
        # Qutisi matnga qarab cho'ziladi — sig'adi.
        "sigdi": head + '<div class="qator"><div class="quti">'
                 "Yashirin iqtisodiyot davlat nazoratidan tashqarida "
                 "qolgan faoliyat turlari.</div></div>" + tail,
        # Doirada qisqa raqam — sig'adi.
        "raqam": head + '<div class="qator"><div class="doira">01</div>'
                 "</div>" + tail,
        # Doira matnga yetarlicha keng — sig'adi.
        "keng": head + '<div class="qator"><div class="doira keng">'
                "Yashirin Iqtisodiyot</div></div>" + tail,
    }

    from playwright.sync_api import sync_playwright

    seen = {}
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for name, html in pages.items():
                handle = context.new_page()
                handle.set_content(html, wait_until="load")
                seen[name] = [item for item in html_extract.check_layout(handle)
                              if "sig'magan" in item]
                handle.close()
            context.close()
        finally:
            browser.close()

    check("doiradan toshgan matn topildi", bool(seen["toshgan"]),
          str(seen["toshgan"]))
    check("cho'ziladigan quti xato emas", not seen["sigdi"],
          str(seen["sigdi"]))
    check("doiradagi raqam xato emas", not seen["raqam"],
          str(seen["raqam"]))
    check("keng doira xato emas", not seen["keng"], str(seen["keng"]))

    # Sxemadagi qutilar endi bir xil bo'lishi SHART emas — ular
    # dizayn tizimidan kelgani uchun boshqacha bo'la olmaydi.
    css = deck_style.stylesheet(theme)
    check("kartochka bitta qoidadan keladi",
          css.count("\n.card{background:") == 1,
          str(css.count("\n.card{background:")))
    body = css.split("\n.card{background:")[1].split("}")[0]
    # Faqat qat'iy `height` taqiqlanadi. `min-height` xavfsiz: mazmun
    # ko'p bo'lsa quti baribir cho'ziladi, matn chiqib ketmaydi.
    import re as _re
    check("qutiga qat'iy balandlik berilmaydi",
          not _re.search(r"(?<!min-)(?<!max-)height:", body), body)
    check("matn uchun doira yo'q — faqat ikonka uchun",
          "border-radius:50%" in css and ".ikon-dot{" in css)


def check_colour_harmony():
    """To'q fonda qora matn qolmasin, yassi fon quruq ko'rinmasin.

    Mijoz taqdimotida to'q ko'k kartochka ichidagi ro'yxat qora
    rangda qolib, umuman o'qilmagan edi: uslubda `.item-text` ning
    to'q fon uchun varianti yo'q edi. Bu ikki yo'l bilan yopildi:
    uslubda to'q sirtdagi hamma matn sanab chiqildi, chizuvchida esa
    kontrast qorovuli qo'yildi — sinf unutilsa ham matn o'qiladigan
    rangga o'giriladi.
    """
    print("\n23) Rang uyg'unligi va gradient")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")
    solid = ('<section class="slide"><div class="body"><div class="cols cols-2">'
             '<div class="card"><div class="card-title">Och</div>'
             '<div class="list"><div class="item"><span class="item-dot"></span>'
             '<div class="item-text">Och kartadagi band</div></div></div></div>'
             '<div class="card solid"><div class="card-title">To\'q</div>'
             '<div class="list"><div class="item"><span class="item-dot"></span>'
             '<div class="item-text"><b>Kalit.</b> To\'q kartadagi band</div>'
             '</div></div></div></div></div></section>')
    dark = ('<section class="slide dark"><div class="body">'
            '<h1 class="title big">Muqova</h1><p class="lead">Izoh</p>'
            '</div></section>')
    pages = html_slides.build_pages([solid, dark], theme)

    # Qasddan buzilgan uslub: to'q blokda to'q matn. Qorovul uni
    # o'qiladigan rangga o'girishi kerak.
    broken = ("<!DOCTYPE html><html><head><style>"
              "body{margin:0;width:1920px;height:1080px}"
              ".q{background:#10243F;padding:60px;width:900px}"
              ".q p{color:#1A2A40;font-size:40px}</style></head><body>"
              "<div class='q'><p>Ko'rinmas matn</p></div></body></html>")

    from playwright.sync_api import sync_playwright

    layouts = []
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for html in pages + [broken]:
                handle = context.new_page()
                handle.set_content(html, wait_until="load")
                layouts.append(html_extract.read_layout(handle))
                handle.close()
            context.close()
        finally:
            browser.close()

    def texts(layout):
        return {b["text"]: b for b in layout["blocks"] if b["kind"] == "text"}

    def light(colour):
        r, g, b = (int(colour[i:i + 2], 16) for i in (0, 2, 4))
        return (r + g + b) / 3 > 170

    first = texts(layouts[0])
    band = next((b for t, b in first.items() if "To'q kartadagi" in t), None)
    plain = first.get("Och kartadagi band")
    check("to'q kartada matn OCHIQ", band is not None and light(band["color"]),
          str(band and band["color"]))
    check("och kartada matn TO'Q", plain is not None and not light(plain["color"]),
          str(plain and plain["color"]))

    cover = texts(layouts[1])
    check("muqova sarlavhasi oq", "Muqova" in cover and
          light(cover["Muqova"]["color"]), str(cover.get("Muqova", {}).get("color")))
    ramps = [b for b in layouts[1]["blocks"]
             if b["kind"] == "rect" and b.get("gradient")]
    check("to'q varaq gradientli", bool(ramps), str(len(ramps)))
    check("gradient ikki tusli", bool(ramps) and len(ramps[0]["gradient"]["stops"]) >= 2)
    circles = [b for b in layouts[1]["blocks"]
               if b["kind"] == "rect" and b.get("circle")]
    check("bezak doiralari bor", len(circles) >= 2, str(len(circles)))

    fixed = texts(layouts[2]).get("Ko'rinmas matn")
    check("qorovul to'q fondagi to'q matnni ochdi",
          fixed is not None and light(fixed["color"]),
          str(fixed and fixed["color"]))

    # PowerPointda gradient haqiqiy to'ldirish bo'lsin.
    path = html_render.render(pages[1:], out_dir="temp", name="gradient")
    try:
        import zipfile
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("ppt/slides/slide1.xml").decode("utf-8")
        check("PowerPointda gradient to'ldirish", "gradFill" in xml)
    finally:
        if os.path.exists(path):
            os.remove(path)

    # Shrift telefonda ham o'qilsin.
    import re as _re
    css = deck_style.stylesheet(theme)

    def size(sel):
        m = _re.search(r"\n" + _re.escape(sel) + r"\{[^}]*?font-size:(\d+)px", css)
        return int(m.group(1)) if m else 0

    for sel, least in ((".item-text", 36), (".card-note", 30),
                       (".kpi-note", 30), (".note", 28), ("body", 28)):
        check(f"{sel} yetarlicha yirik", size(sel) >= least, f"{size(sel)}px")


def check_icon_cards():
    """Rangli ikonkali kartochkalar va to'g'ri chiziq.

    Eski tizimda eng jonli ko'rinadigan narsa ikonkalar edi: har
    kartochka o'z rangida, oq ikonka shu rangdagi doirada, pastida
    shu rangdagi tasma. Dizayn tizimiga o'tganda hamma kartochka bir
    xil och ko'k bo'lib qolgan edi — shu qaytarildi.

    Sarlavha ostidagi ingichka chiziq (120x6, radiusi 3) esa
    "radius qisqa tomonning yarmi" shartiga tushib, PowerPointda
    ellips bo'lib chiqayotgan edi.
    """
    print("\n24) Rangli ikonkalar va sarlavha chizig'i")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return

    theme = themes.get("ko'k")

    def card(title):
        return ('<div class="card"><div class="ikon-dot">'
                '<img class="ikon" data-icon="chart" alt=""></div>'
                f'<div class="card-title">{title}</div>'
                '<div class="card-note">Izoh matni.</div></div>')

    body = ('<section class="slide"><div class="head">'
            '<h2 class="title">Sarlavha</h2><div class="rule"></div></div>'
            '<div class="body"><div class="cols cols-3">'
            + card("Bir") + card("Ikki") + card("Uch") +
            '</div></div></section>')
    check("doiradagi ikonka oq qilinadi",
          'data-icon-color="FFFFFF"' in html_slides._whiten_icons(body))
    page = html_slides.build_pages([body], theme)[0]

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            handle = context.new_page()
            handle.set_content(page, wait_until="load")
            blocks = html_extract.read_layout(handle)["blocks"]
            context.close()
        finally:
            browser.close()

    rects = [b for b in blocks if b["kind"] == "rect"]
    rule = [b for b in rects if 100 < b["w"] < 140 and b["h"] < 10]
    check("sarlavha chizig'i topildi", bool(rule), str(len(rule)))
    check("chiziq ellips emas", rule and not rule[0]["circle"],
          str(rule[0] if rule else None))

    dots = [b for b in rects if b.get("circle") and 90 < b["w"] < 120]
    check("uchta rangli doira", len(dots) == 3, str(len(dots)))
    check("doiralar har xil rangda",
          len({d["fill"] for d in dots}) == 3, str([d["fill"] for d in dots]))
    check("birinchi doira mavzu aksentida",
          bool(dots) and dots[0]["fill"] == theme.accent,
          str(dots[0]["fill"] if dots else None))
    check("doiralar bir balandlikda",
          len({round(d["y"]) for d in dots}) == 1,
          str([round(d["y"]) for d in dots]))

    cards = [b for b in rects if b["w"] > 400 and b["h"] > 200]
    check("kartochkalar har xil tusda",
          len({c.get("fill") for c in cards}) == 3,
          str([c.get("fill") for c in cards]))
    bars = [b for b in rects if b["h"] <= 10 and b["w"] > 400]
    check("pastida rangli tasma", len(bars) == 3, str(len(bars)))
    if dots and cards:
        check("doira kartochka chetidan chiqib turadi",
              dots[0]["y"] < min(c["y"] for c in cards),
              f"{dots[0]['y']:.0f} vs {min(c['y'] for c in cards):.0f}")

    css = deck_style.stylesheet(theme)
    check("rang kalitlari almashtirildi",
          "TONE" not in css and "TINT" not in css)


def check_auto_icons():
    """Ikonkani model emas, kod qo'yadi — model yozmasa ham chiqadi."""
    print("\n25) Ikonkalar avtomatik qo'yiladi")

    def item(text):
        return ('<div class="item"><span class="item-dot"></span>'
                f'<div class="item-text">{text}</div></div>')

    body = ('<section class="slide"><div class="head">'
            '<h2 class="title">Inqiroz oqibatlari</h2></div><div class="body">'
            '<div class="list">' + item("<b>Bank tizimi.</b> Banklar yopildi.")
            + item("<b>Ishsizlik.</b> Ish o'rinlari qisqardi.")
            + item("<b>Savdo.</b> Eksport kamaydi.") + '</div>'
            '<div class="steps"><div class="card"><div class="card-title">'
            '1-qadam</div><div class="card-note">Ta\'lim tizimi</div></div>'
            '<div class="arrow">&#8594;</div><div class="card">'
            '<div class="card-title">2-qadam</div><div class="card-note">'
            'Investitsiya</div></div></div>'
            '<div class="cols cols-2"><div class="card"><div class="card-title">'
            'Moliya</div><div class="list">' + item("ichki band") +
            '</div></div><div class="card"><div class="ikon-dot"><img '
            'class="ikon" data-icon="chart" alt=""></div><div class="card-title">'
            'Grafik</div></div></div></div></section>')
    out = html_slides._auto_icons(body)
    names = re.findall(r'data-icon="([^"]+)"', out)
    check("ro'yxat bandlariga ikonka", out.count('class="item-ikon"') == 3,
          str(out.count('class="item-ikon"')))
    check("kartochka ichidagi ro'yxatga tegilmaydi",
          out.count('class="item-dot"') == 1, str(out.count('class="item-dot"')))
    check("qadam va kartochkalarga ikonka", out.count('class="ikon-dot"') == 4,
          str(out.count('class="ikon-dot"')))
    check("model qo'ygan ikonka saqlanadi", names.count("chart") == 1, str(names))
    check("slaydda ikonka takrorlanmaydi", len(names) == len(set(names)),
          str(names))
    check("topilmagan ikonka yo'q", "default" not in names, str(names))
    check("ikki marta yurgizilsa o'zgarmaydi",
          html_slides._auto_icons(out) == out)

    class Theme:
        heading = body_ = muted = "333333"
        body = "333333"
        chart = ["2F7BE0", "E8A33D"]

    one = '<div class="chart" data-kind="donut" data-series="100"></div>'
    two = '<div class="chart" data-kind="donut" data-series="60,40"></div>'
    single = deck_charts.draw(one, Theme())
    check("bitta qiymatli halqa chizilmaydi, raqam ko'rsatkich bo'ladi",
          "<svg" not in single and 'class="kpi-value">100<' in single,
          single)
    check("ikki qiymatli halqa chiziladi",
          "<svg" in deck_charts.draw(two, Theme()))
    check("mazmun sarlavha ustiga chiqmaydi (safe center)",
          "safe center" in deck_style.stylesheet(themes.get("ko'k")))

    if not html_render.available():
        return
    theme = themes.get("ko'k")
    page = html_slides.build_pages([body], theme)[0]
    check("ikonkalar rasmga aylandi", page.count("data:image") >= 7,
          str(page.count("data:image")))


def check_repair_keeps_rich_slides():
    """To'q varaq "buzuq" deb topilib soddalashtirilmasin.

    Bezak doiralari ataylab varaq chetidan chiqib turadi. Qorovul
    ularni xato deb sanardi, shuning uchun har bir to'q varaq —
    muqova, ajratkich, to'q qadamlar — modelga qayta yozdirilardi.
    Qayta yozish "qisqart" degani uchun varaq sarlavha va bitta
    jumlaga aylanardi, muammo soni esa kamaymasa ham yangi varaq
    qabul qilinardi.
    """
    print("\n26) Qayta yozish varaqni soddalashtirmaydi")
    if not html_render.available():
        check("brauzer o'rnatilgan", False, html_render._INSTALL_HINT)
        return
    theme = themes.get("ko'k")

    divider = ('<section class="slide dark"><div class="body">'
               '<h2 class="title big">Termodinamika</h2><div class="rule">'
               '</div><p class="lead">Issiqlik va ish.</p></div></section>')
    steps = ('<section class="slide dark"><div class="head"><h2 class="title">'
             'Bosqichlar</h2></div><div class="body"><div class="steps">'
             + '<div class="arrow">&#8594;</div>'.join(
                 f'<div class="card"><div class="card-title">Bosqich {i}</div>'
                 '<div class="card-note">Izoh matni.</div></div>'
                 for i in range(4)) + '</div></div></section>')
    pages = html_slides.build_pages([divider, steps], theme)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for name, page in zip(("ajratkich", "to'q qadamlar"), pages):
                handle = context.new_page()
                handle.set_content(page, wait_until="load")
                problems = html_extract.check_layout(handle)
                check(f"{name}: bezak xato deb sanalmaydi", not problems,
                      str(problems))
                handle.close()
            context.close()
        finally:
            browser.close()

    calls = []

    def repair(html, problems):
        calls.append(problems)
        return html

    out_dir = os.path.join("temp", "test_repair")
    path = html_render.render(pages, out_dir=out_dir, name="qayta",
                              repair=repair)
    check("to'q varaq qayta yozdirilmaydi", not calls, str(calls))

    # Tuzatish muammoni kamaytirmasa — asl varaq qoladi.
    broken = ('<section class="slide"><div class="head"><h2 class="title">'
              'Sarlavha</h2></div><div class="body"><div class="cols cols-2">'
              '<div class="card"><div class="card-title">Bir</div>'
              '<div class="card-note">Izoh.</div></div><div class="card">'
              '<div class="card-title">Ikki</div><div class="card-note">'
              'Izoh.</div></div></div></div></section>')
    page = html_slides.build_pages([broken], theme)[0]
    simple = html_slides.build_pages(
        ['<section class="slide"><div class="head"><h2 class="title">'
         'Sarlavha</h2></div><div class="body"><p class="lead">Bitta '
         'jumla.</p></div></section>'], theme)[0]
    original = html_extract.check_layout
    try:
        html_extract.check_layout = lambda handle: ["1 ta element slayddan "
                                                    "chiqib ketgan"]
        path = html_render.render([page], out_dir=out_dir, name="qayta2",
                                  repair=lambda html, problems: simple)
    finally:
        html_extract.check_layout = original
    from pptx import Presentation

    texts = [shape.text_frame.text for shape in
             Presentation(path).slides[0].shapes if shape.has_text_frame]
    check("yaxshilamagan tuzatish qabul qilinmaydi",
          "Bir" in texts and "Bitta jumla." not in texts, str(texts))
    check("og'irlik soni bo'yicha solishtiriladi",
          html_render._severity(["2 ta element", "1 joyda matn"]) == 3
          and html_render._severity(["matn toshgan"]) == 1)


def check_repair_edits_same_slide():
    """Tuzatishda slaydning O'ZI tuzatiladi, yangisi yozilmaydi."""
    print("\n27) Tuzatish — o'sha slaydning o'zi")
    theme = themes.get("ko'k")

    def card(title, note):
        return (f'<div class="card"><div class="card-title">{title}</div>'
                f'<div class="card-note">{note}</div></div>')

    source = ('<section class="slide"><div class="head"><h2 class="title">'
              'Nyuton qonunlari</h2></div><div class="body">'
              '<div class="cols cols-3">'
              + card("Inertsiya", "Jism tashqi kuch bo'lmasa tinch turadi "
                     "yoki tekis harakatlanadi.")
              + card("Kuch", "Tezlanish kuchga to'g'ri, massaga teskari "
                     "proporsional.")
              + card("Aks ta'sir", "Har ta'sirga teng va qarama-qarshi aks "
                     "ta'sir bor.")
              + '</div><div class="chart" data-kind="bar" '
              'data-labels="A,B" data-series="1,2"></div></div></section>')
    page = html_slides.build_pages([source], theme)[0]
    check("asl slayd sahifada saqlanadi",
          html_slides.source_of(page) == source)
    check("chizilgan sahifada ikonka va diagramma bor",
          "data:image" in page and "<svg" in page)

    shorter = source.replace(" yoki tekis harakatlanadi", "")
    simple = ('<section class="slide"><div class="head"><h2 class="title">'
              'Nyuton qonunlari</h2></div><div class="body"><p class="lead">'
              'Uch qonun mexanikaning asosi.</p></div></section>')
    check("qisqartirish — tuzatish", html_slides._rewritten(source, shorter)
          == "", html_slides._rewritten(source, shorter))
    check("soddalashtirish — qayta yozish",
          bool(html_slides._rewritten(source, simple)))
    check("to'q varaq oqarsa — qayta yozish", bool(html_slides._rewritten(
        source.replace('class="slide"', 'class="slide dark"', 1), source)))
    other = source
    for word in ("Inertsiya", "Kuch", "Aks ta'sir", "Jism", "Tezlanish",
                 "Har", "tashqi", "kuchga", "teng", "massaga", "tinch",
                 "qarama-qarshi", "proporsional", "harakatlanadi", "turadi",
                 "bor", "aks", "ta'sirga", "to'g'ri", "teskari"):
        other = other.replace(word, "boshqa")
    check("matni almashgan — qayta yozish",
          bool(html_slides._rewritten(source, other)))

    seen = {}

    def reply(text):
        def call(system, user, temperature=0.7, max_tokens=4000, accept=None, history=None):
            seen["user"] = user
            return text
        return call

    problems = ["1 ta blokda matn qutisiga sig'magan: «Jism tashqi kuch»"]
    original = llm_client._call_openrouter_text
    try:
        llm_client._call_openrouter_text = reply(simple)
        kept = html_slides.fix_slide(page, problems, theme)
        prompt = seen.get("user", "")
        llm_client._call_openrouter_text = reply(shorter)
        fixed = html_slides.fix_slide(page, problems, theme)
    finally:
        llm_client._call_openrouter_text = original
    check("modelga asl slayd yuboriladi", source in prompt)
    check("modelga chizilgan nusxa yuborilmaydi",
          "data:image" not in prompt and "<svg" not in prompt)
    check("xato joyi aytiladi", "«Jism tashqi kuch»" in prompt)
    check("yangisini yozmaslik aytiladi", "yangisini yozmang" in prompt)
    check("soddalashtirilgan javob qabul qilinmaydi", kept == page)
    check("kichik tuzatish qabul qilinadi",
          html_slides.source_of(fixed) == shorter)

    if not html_render.available():
        return
    from playwright.sync_api import sync_playwright

    # Doiraga uzun yorliq — sig'maydi (22-bo'limdagi namuna).
    handle_page = ('<!DOCTYPE html><html><head><meta charset="utf-8">'
                   '<style>*{margin:0}.doira{width:110px;height:110px;'
                   'border-radius:50%;font-size:28px;display:flex;'
                   'align-items:center;justify-content:center}</style>'
                   '</head><body><div class="doira">Juda uzun sarlavha '
                   'yorlig\'i</div></body></html>')
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            handle = browser.new_page(viewport={"width": 1920, "height": 1080})
            handle.set_content(handle_page, wait_until="load")
            found = html_extract.check_layout(handle)
        finally:
            browser.close()
    check("xato xabarida matn nomlanadi",
          any("«Juda uzun sarlavha" in item for item in found), str(found))


def check_no_sections_and_photo_text():
    """Bo'lim varag'i yo'q, yupqa varaq yo'q, halqa qaytdi."""
    print("\n28) Bo'limsiz, yupqasiz; matn va rasm; halqa diagramma")
    theme = themes.get("ko'k")

    # Halqa: ulushlar alohida qator qilib yozilsa ham chiziladi.
    donut = deck_charts.draw(
        '<div class="chart" data-kind="donut" '
        'data-series="AQSh: 45|Yevropa: 30|Osiyo: 25"></div>', theme)
    check("alohida qatorli ulushlar halqa bo'lib chiziladi",
          "AQSh — 45%" in donut and "Osiyo — 25%" in donut, donut[:200])
    bar = deck_charts.draw(
        '<div class="chart" data-kind="bar" '
        'data-series="AQSh: 45|Yevropa: 30"></div>', theme)
    check("alohida qatorli ustunlar ham chiziladi",
          "<svg" in bar and ">AQSh<" in bar, bar[:200])

    rules = html_slides.shell_rules(theme, "uz")
    catalogue = html_slides.catalogue_text()
    check("ajratkich bloki yo'q",
          "AJRATKICH (" not in rules and "ajratkich" not in catalogue)
    check("bayonot bloki yo'q",
          "BAYONOT" not in rules and "bayonot" not in catalogue
          and "lead huge" not in rules)
    check("har varaq mazmun berishi aytilgan (bo'lim nomli bo'sh varaq yo'q)",
          "Har varaq mazmun beradi" in rules)
    check("matn va rasm bloki bor",
          "MATN VA RASM" in rules and 'class="rasm"' in rules
          and "matn_rasm" in catalogue)

    head = ('<section class="slide"><div class="head"><h2 class="title">'
            'Sarlavha</h2></div><div class="body">')
    divider = ('<section class="slide dark"><div class="body"><h2 class="title '
               'big">Bo\'lim: 20-asr</h2><p class="lead">Bir jumla.</p>'
               '</div></section>')
    lead = head + '<p class="lead">Bitta jumla.</p></div></section>'
    listed = (head + '<div class="list"><div class="item"><span class="item-dot">'
              '</span><div class="item-text">Band.</div></div></div>'
              '</div></section>')
    table = head + '<table><tr><th>A</th></tr></table></div></section>'
    photo = (head + '<div class="split"><div class="list"><div class="item">'
             '<span class="item-dot"></span><div class="item-text">Ipoteka '
             'kreditlari tarqaldi.</div></div></div><div class="rasm" '
             'data-prompt="bank building in New York"><p class="rasm-matn">'
             'Qo\'shimcha matn: banklar tavakkalni yashirdi.</p></div></div>'
             '</div></section>')
    check("ajratkich — yupqa", html_slides._thin(divider))
    check("sarlavha + bitta jumla — yupqa", html_slides._thin(lead))
    check("ro'yxat — yupqa emas", not html_slides._thin(listed))
    check("jadval — yupqa emas", not html_slides._thin(table))
    check("matn va rasm — yupqa emas", not html_slides._thin(photo))

    original = llm_client._call_openrouter_text
    try:
        llm_client._call_openrouter_text = lambda *a, **k: photo
        thick = html_slides._thicken(lead, "tizim", theme)
        llm_client._call_openrouter_text = lambda *a, **k: lead
        still = html_slides._thicken(lead, "tizim", theme)
    finally:
        llm_client._call_openrouter_text = original
    check("yupqa varaq matn va rasmga aylanadi", thick == photo)
    check("javob ham yupqa bo'lsa asl varaq qoladi", still == lead)

    # write_slides: 2-varaqdan boshlab yupqasi to'ldiriladi, muqova emas.
    cover = ('<section class="slide dark"><div class="body"><h1 class="title '
             'big">Mavzu</h1></div></section>')
    calls = []
    saved = (html_slides.plan_outline, html_slides._write_chunk,
             html_slides._thicken)
    try:
        html_slides.plan_outline = lambda *a, **k: {
            "family": "umumiy",
            "slides": [{"brief": "b", "category": "kartalar"}] * 4}
        html_slides._write_chunk = lambda system, user, count: (
            [cover, listed, divider][:count] if "1-slayddan" in user
            else [listed])
        html_slides._thicken = lambda body, system, theme: (
            calls.append(body) or photo)
        pages = html_slides.write_slides("Mavzu", 4, theme)
    finally:
        (html_slides.plan_outline, html_slides._write_chunk,
         html_slides._thicken) = saved
    # Manbada sahna sinflari bor (`deck_art`) — mazmun solishtiriladi.
    sources = [html_slides.deck_art.strip(html_slides.source_of(page)) for page in pages]
    check("muqova tegilmaydi", sources[0] == cover)
    check("2-slayd — yozilgan slaydlardan yig'ilgan reja", "Taqdimot rejasi" in pages[1])
    check("ajratkich o'rniga matn va rasm (matn tomoni yaxlit abzats)",
          sources[2] == html_slides.deck_logic.flow_photo_text(photo) and 'class="rasm"' in sources[2]
          and calls == [divider], str(len(calls)))

    # Rasm: yoqilmagan bo'lsa matn qoladi; chiqsa rasm qo'yiladi.
    import asyncio as _asyncio
    import tempfile

    page = html_slides.build_pages([photo], theme)[0]
    check("rasm bloki topiladi",
          [item[2] for item in html_images.photo_blocks(page)]
          == ["bank building in New York"])
    same, placed = _asyncio.run(html_images.fill_photos([page]))
    check("rasm o'chiq bo'lsa matn qoladi",
          same == [page] and placed == 0)

    async def none(prompt):
        return None

    kept, placed = _asyncio.run(html_images.fill_photos([page],
                                                        generate=none))
    check("rasm chiqmasa matn qoladi",
          kept == [page] and placed == 0 and "rasm-matn" in kept[0])

    from PIL import Image

    async def make(prompt):
        handle, path = tempfile.mkstemp(suffix=".png")
        os.close(handle)
        Image.new("RGB", (40, 30), (120, 90, 60)).save(path)
        return path

    done, placed = _asyncio.run(html_images.fill_photos([page],
                                                        generate=make))
    check("rasm chiqsa matn o'rniga rasm",
          placed == 1 and 'class="photo"' in done[0]
          and "rasm-matn" not in done[0].split("</head>", 1)[1])

    if not html_render.available():
        return
    from pptx import Presentation

    out_dir = os.path.join("temp", "test_rasm")
    path = html_render.render([page, done[0]], out_dir=out_dir, name="rasm")
    slides = Presentation(path).slides
    texts = [shape.text_frame.text for shape in slides[0].shapes
             if shape.has_text_frame]
    check("rasm o'rnidagi matn PPTX da bor",
          any("Qo'shimcha matn" in text for text in texts), str(texts))
    pictures = [shape for shape in slides[1].shapes
                if shape.shape_type == 13 and shape.width > 3_000_000]
    check("rasm PPTX da katta rasm bo'lib turadi", bool(pictures),
          str([(shape.shape_type, shape.width) for shape in slides[1].shapes]))


def check_conclusion_only():
    """Xulosada faqat xulosa matni — rahmat va savollarsiz."""
    print("\n29) Xulosa — faqat xulosa matni")
    theme = themes.get("ko'k")
    rules = html_slides.shell_rules(theme, "uz")
    check("taqdimot xulosa slaydi bilan tugashi aytilgan",
          "XULOSA slaydi bilan" in rules and "faqat xulosa matni" in rules)
    check("yakun kategoriyasida rahmat yo'q",
          "rahmat qatori" not in html_slides.catalogue_text())

    body = ('<section class="slide"><div class="head"><h2 class="title">'
            'Xulosa</h2></div><div class="body"><div class="list">'
            '<div class="item"><span class="item-dot"></span>'
            '<div class="item-text"><b>Asosiy.</b> Bu savol muhim ekani '
            'ko\'rindi.</div></div></div><p class="lead">E\'tiboringiz '
            'uchun rahmat!</p><p class="note">Savollar?</p></div></section>')
    out = html_slides._drop_thanks(body)
    check("rahmat qatori olib tashlanadi", "rahmat" not in out.lower())
    check("savollar qatori olib tashlanadi", "Savollar?" not in out)
    check("xulosa mazmuni qoladi", "Bu savol muhim" in out
          and ">Xulosa<" in out)

    # write_slides: faqat oxirgi varaq tozalanadi.
    thanks = body.replace("Xulosa", "Kirish")
    saved = (html_slides.plan_outline, html_slides._write_chunk)
    try:
        html_slides.plan_outline = lambda *a, **k: {
            "family": "umumiy",
            "slides": [{"brief": "b", "category": "kartalar"}] * 4}
        html_slides._write_chunk = lambda system, user, count: (
            [thanks] * 3 if "1-slayddan" in user else [body])
        pages = html_slides.write_slides("Mavzu", 4, theme)
    finally:
        html_slides.plan_outline, html_slides._write_chunk = saved
    sources = [html_slides.deck_art.strip(html_slides.source_of(page)) for page in pages]
    check("oxirgi varaq tozalanadi", "rahmat" not in sources[-1].lower())
    check("boshqa varaqlarga tegilmaydi", sources[2] == thanks)


def check_chart_formats():
    """Model yozadigan har xil ma'lumot shakli diagramma bo'lib chiqsin."""
    print("\n30) Diagramma ma'lumoti shakllari")
    theme = themes.get("ko'k")

    def draw(series, kind="bar", labels=""):
        extra = f' data-labels="{labels}"' if labels else ""
        return deck_charts.draw(
            f'<div class="chart" data-kind="{kind}"{extra} '
            f'data-series="{series}"></div>', theme)

    pairs = draw("2022: 0.29, 2023: 0.29, 2024: 0.28", "line")
    check("yil: qiymat juftlari chiziladi",
          "<svg" in pairs and ">2024<" in pairs and ">0,28<" in pairs,
          pairs[:200])
    shares = draw("Mehnat: 62%, Tadbirkorlik: 20%, Transfer: 18%", "donut")
    check("foizli juftlar halqa bo'ladi", "Mehnat — 62%" in shares)
    semi = deck_charts._series("Real: 100,108,115; Nominal: 110,122,135")
    check("nuqtali vergul bilan ikki qator ajraladi",
          semi == [("Real", [100.0, 108.0, 115.0]),
                   ("Nominal", [110.0, 122.0, 135.0])], str(semi))
    lines = deck_charts._series("Real: 100,108\nNominal: 110,122")
    check("yangi qator bilan ikki qator ajraladi", len(lines) == 2,
          str(lines))
    check("oddiy shakl o'zgarmaydi",
          deck_charts._series("Ulush: 45,30,25") == [("Ulush",
                                                      [45.0, 30.0, 25.0])])
    check("kichik kasr yaxlitlanmaydi",
          [deck_charts._fmt(v) for v in (0.29, 2.75, 12.34, 100)]
          == ["0,29", "2,75", "12,3", "100"])
    kpi = draw("Gini: 0.29", "line")
    check("yagona raqam ko'rsatkich bo'ladi",
          'class="kpi-value">0,29<' in kpi and "Gini" in kpi, kpi)

    body = ('<div class="split"><div class="chart" data-kind="bar" '
            'data-series="A: 1,2"></div><p class="note">Izoh</p></div>'
            '<div class="chart" data-kind="bar" data-series="B: 1,2"></div>')
    marked = html_slides._half_charts(body)
    check("ikki ustundagi diagramma yarim o'lchamda",
          marked.count('data-size="half"') == 1
          and marked.index('data-size="half"') < marked.index("B: 1,2"))

    rules = html_slides.shell_rules(theme, "uz")
    check("diagrammali slaydda faqat diagramma va izoh",
          "faqat diagramma va uni tushuntiradigan matn" in rules)
    check("qatorlar | bilan ajratilishi aytilgan",
          "faqat | bilan ajratiladi" in rules)

    conclusion = ('<section class="slide"><div class="head"><h2 class="title">'
                  'Xulosa</h2></div><div class="body"><div class="split">'
                  '<div class="list"><div class="item"><span class="item-dot">'
                  '</span><div class="item-text">Band.</div></div></div>'
                  '<div class="rasm" data-prompt="x"><p class="rasm-matn">'
                  'Oxirgi fikr.</p></div></div></div></section>')
    out = html_slides._no_photo(conclusion)
    check("xulosada rasm bloki qolmaydi",
          'class="rasm"' not in out and "data-prompt" not in out)
    check("rasm o'rnidagi matn saqlanadi", "Oxirgi fikr." in out
          and 'class="split"' not in out and "Band." in out, out)
    check("xulosa rasmsiz ekani aytilgan", "rasmsiz" in rules)

    saved = (html_slides.plan_outline, html_slides._write_chunk)
    try:
        html_slides.plan_outline = lambda *a, **k: {
            "family": "umumiy",
            "slides": [{"brief": "b", "category": "kartalar"}] * 4}
        html_slides._write_chunk = lambda system, user, count: (
            [conclusion] * 3 if "1-slayddan" in user else [conclusion])
        pages = html_slides.write_slides("Mavzu", 4, theme)
    finally:
        html_slides.plan_outline, html_slides._write_chunk = saved
    sources = [html_slides.source_of(page) for page in pages]
    check("faqat xulosadan rasm olinadi",
          'class="rasm"' in sources[2] and 'class="rasm"' not in sources[-1])


def check_fit_to_slide():
    """Sig'maydigan mazmun varaqdan chiqib ketmasin — zichlansin."""
    print("\n31) Mazmun varaqqa sig'diriladi")
    theme = themes.get("ko'k")
    rules = html_slides.shell_rules(theme, "uz")
    check("ko'rsatkichga manba talab qilinadi",
          "manbasi aytiladi" in rules)
    check("yarim ustunga ko'p narsa sig'masligi aytilgan",
          "yarim ustunga ko'p narsa sig'maydi" in rules)
    if not html_render.available():
        return

    def item(text):
        return ('<div class="item"><span class="item-dot"></span>'
                f'<div class="item-text"><b>{text}.</b> Bu aholining umumiy '
                'milliy daromaddagi ulushini anglatadi va farovonlikni '
                'bildiradi.</div></div>')

    def card(title):
        return (f'<div class="card"><div class="card-title">{title}</div>'
                '<div class="card-note">Sifatli ta\'limga ega bo\'lish '
                'daromad imkoniyatlarini oshiradi.</div></div>')

    head = ('<section class="slide"><div class="head"><h2 class="title">'
            'Sarlavha</h2><div class="rule"></div></div><div class="body">')
    crowded = (head + '<div class="split"><div class="list">'
               + "".join(item(f"Band {i}") for i in range(5)) + '</div>'
               '<div class="rasm" data-prompt="x"><p class="rasm-matn">'
               'Qo\'shimcha matn.</p></div></div></div></section>')
    grid = (head + '<div class="cols cols-3">'
            + "".join(card(f"Karta {i}") for i in range(6))
            + '</div></div></section>')
    light = (head + '<div class="list">' + item("Bitta") +
             '</div></div></section>')
    pages = html_slides.build_pages([crowded, grid, light], theme)

    lowest = ("() => { let low = 0; for (const el of document.querySelectorAll("
              "'section.slide .body *')) { const r = el.getBoundingClientRect();"
              " if (r.width > 2 && r.height > 2) low = Math.max(low, r.bottom);"
              " } return low; }")
    from playwright.sync_api import sync_playwright

    seen = {}
    with sync_playwright() as playwright:
        browser = html_render._launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080})
            for name, page in zip(("zich", "panjara", "yengil"), pages):
                raw = context.new_page()
                raw.set_content(page, wait_until="load")
                before = raw.evaluate(lowest)
                raw.close()
                handle = html_render._open_page(context, page)
                seen[name] = (before, handle.evaluate(lowest),
                              handle.evaluate("() => document.querySelector("
                                              "'section.slide').className"))
                if name == "panjara":
                    dots = handle.evaluate(
                        "() => [...document.querySelectorAll('.ikon-dot')]"
                        ".map(d => d.getBoundingClientRect().top)")
                    cards = handle.evaluate(
                        "() => [...document.querySelectorAll('.cols>.card')]"
                        ".map(c => c.getBoundingClientRect().bottom)")
                    seen["dots"] = (dots, cards)
                handle.close()
            context.close()
        finally:
            browser.close()

    before, after, classes = seen["zich"]
    check("sig'maydigan varaq sig'diriladi",
          before > 1080 and after <= 1080 - 40, str(seen["zich"]))
    before, after, classes = seen["panjara"]
    check("olti kartochkali panjara sig'diriladi", after <= 1040,
          str(seen["panjara"]))
    check("sig'gan varaqqa tegilmaydi", "fit" not in seen["yengil"][2],
          str(seen["yengil"]))
    dots, cards = seen["dots"]
    check("pastki qator doirasi yuqori kartochkaga minmaydi",
          min(dots[3:]) >= max(cards[:3]), f"{dots} {cards}")


def check_formula_rich():
    """Formula mavzuga qarab ko'rinsin va buzilmasin."""
    print("\n32) Formulalar va rasm")
    catalogue = html_slides.catalogue_text()
    check("rejada formula va misol turlari bor",
          "formula —" in catalogue and "misol —" in catalogue)
    rules = html_slides.shell_rules(themes.get("ko'k"), "uz")
    check("tushuncha formulasi bilan ko'rsatilishi aytilgan",
          "formulasi `formula` blokida" in rules)

    mean = deck_math.formula(r"\bar{x} = \frac{\sum_{i=1}^{n} x_i}{n}")
    check("ichma-ich qavsli kasr ustma-ust chiziladi",
          mean.startswith("x\u0304 = ") and 'class="up">∑ᵢ₌₁ⁿ xᵢ<' in mean
          and 'class="dn">n<' in mean, mean)
    sigma = deck_math.formula(
        r"\sigma = \sqrt{\frac{\sum (x_i - \bar{x})^2}{n-1}}")
    check("ildiz ostidagi kasr ham ustma-ust",
          sigma.startswith("σ = √<span class=\"frac\">")
          and "(xᵢ - x\u0304)²" in sigma, sigma)
    check("baho belgisi: ŷ",
          deck_math.formula(r"\hat{y} = b_0 + b_1 x") == "y\u0302 = b₀ + b₁ x")
    check("foiz belgisi tozalanadi",
          deck_math.formula(r"V = 100\%").endswith("100%"))
    nested = deck_math.formula(r"\frac{\frac{a}{b}}{c}")
    check("kasr ichidagi kasr qator ichida",
          nested.count('class="frac"') == 1 and "a/b" in nested, nested)
    check("eski shakllar o'zgarmaydi",
          deck_math.formula(r"nx^{n-1}") == "nxⁿ⁻¹"
          and deck_math.formula(r"x \to \infty") == "x → ∞")

    page = html_slides.build_pages([
        '<section class="slide"><div class="head"><h2 class="title">T</h2>'
        '</div><div class="body"><div class="split"><div class="list">'
        '<div class="item"><span class="item-dot"></span><div class='
        '"item-text">Band.</div></div></div><div class="rasm" data-prompt='
        '"x"><p class="rasm-matn">Matn.</p></div></div></div></section>'],
        themes.get("ko'k"))[0]
    calls = []
    original = html_slides.explain_visual
    try:
        html_slides.explain_visual = lambda *a, **k: calls.append(1) or "Izoh"
        same = html_slides.fill_gap(page, {"x": 960, "y": 300, "w": 900,
                                           "h": 500}, themes.get("ko'k"))
    finally:
        html_slides.explain_visual = original
    check("diagrammasiz varaqqa izoh qo'yilmaydi", same == page and not calls)

    import os as _os

    saved = {key: _os.environ.get(key)
             for key in ("PREMIUM_PHOTOS", "TOGETHER_API_KEY")}
    try:
        _os.environ.pop("PREMIUM_PHOTOS", None)
        _os.environ["TOGETHER_API_KEY"] = "kalit"
        check("Together kaliti bo'lsa rasm yoqiladi",
              html_images.photos_enabled())
        _os.environ["PREMIUM_PHOTOS"] = "0"
        check("PREMIUM_PHOTOS=0 bilan o'chiriladi",
              not html_images.photos_enabled())
        _os.environ.pop("PREMIUM_PHOTOS", None)
        _os.environ.pop("TOGETHER_API_KEY", None)
        check("kalit bo'lmasa rasm o'chiq", not html_images.photos_enabled())
    finally:
        for key, value in saved.items():
            if value is None:
                _os.environ.pop(key, None)
            else:
                _os.environ[key] = value


def check_no_half_decks():
    """Chala taqdimot berilmasin; yetmagan slayd bittadan so'ralsin."""
    print("\n33) Chala taqdimot berilmaydi")
    theme = themes.get("ko'k")
    block = ('<div class="list"><div class="item"><span class="item-dot">'
             '</span><div class="item-text">Band.</div></div></div>')

    def run(chunk_reply, single_reply):
        calls = []

        def chunk(system, user, count):
            calls.append(count)
            return chunk_reply(count) if count > 1 else single_reply()

        saved = (html_slides.plan_outline, html_slides._write_chunk,
                 html_slides._plain_slide)
        try:
            html_slides.plan_outline = lambda *a, **k: {
                "family": "umumiy",
                "slides": [{"brief": "b", "category": "kartalar"}] * 10}
            html_slides._write_chunk = chunk
            html_slides._plain_slide = lambda *a, **k: ""
            try:
                pages = html_slides.write_slides("Mavzu", 8, theme)
                error = ""
            except RuntimeError as exc:
                pages, error = [], str(exc)
        finally:
            (html_slides.plan_outline, html_slides._write_chunk,
             html_slides._plain_slide) = saved
        return pages, error, calls

    slide = _page("Slayd", block)
    pages, error, calls = run(lambda count: [], lambda: [slide])
    check("katta bo'lak xato bersa slaydlar bittadan yoziladi",
          len(pages) == 10 and not error, f"{len(pages)} {error}")
    check("bittadan so'rov faqat yetmaganlariga",
          calls.count(1) >= 10 and calls.count(3) == 6, str(calls))
    pages, error, calls = run(lambda count: [slide] * (count - 1),
                              lambda: [slide])
    check("chala bo'lakning yetmagani to'ldiriladi", len(pages) == 10,
          str(len(pages)))
    pages, error, calls = run(lambda count: [], lambda: [])
    check("hech narsa chiqmasa xato", "birorta" in error, error)
    state = {"left": 2}

    def two():
        if state["left"]:
            state["left"] -= 1
            return [slide]
        return []

    pages, error, calls = run(lambda count: [], two)
    check("ikki slaydlik taqdimot berilmaydi (pul qaytadi)",
          not pages and "faqat 2" in error, error)
    check("bir-ikki slayd yetmasa taqdimot beriladi",
          html_slides._enough(10) == 8 and html_slides._enough(5) == 4)

    class Reply:
        status_code = 402
        text = ('{"error":{"message":"This request requires more credits, or '
                'fewer max_tokens. You requested up to 12600 tokens, but can '
                'only afford 8150."}}')

    check("402 da hisob yetadigan chegara olinadi",
          llm_client._affordable(Reply(), {"max_tokens": 12600}) == 8100)
    Reply.text = "can only afford 900"
    check("juda kichik chegara bilan qayta so'ralmaydi",
          llm_client._affordable(Reply(), {"max_tokens": 12600}) == 0)
    Reply.status_code = 500
    check("boshqa xatoda qayta so'ralmaydi",
          llm_client._affordable(Reply(), {"max_tokens": 12600}) == 0)

    source = open("bot/handlers/start.py", encoding="utf-8").read()
    check("rus tilidagi obuna xabarida buzuq teg yo'q", "<bos>" not in source)
    check("eskirgan tugma ushlanadi",
          "@router.callback_query()\nasync def handle_stale_button" in source)
    check("jarayondagi kutilmagan xabarga javob beriladi",
          "@router.message()\nasync def handle_unexpected_in_step" in source)
    main = open("main.py", encoding="utf-8").read()
    routers = [line for line in main.splitlines()
               if "dp.include_router(" in line]
    check("start router eng oxirida", "start.router" in routers[-1],
          routers[-1])


def check_blocked_replies():
    """Filtr kesgan yoki bo'sh javob keyingi modelga o'tkazilsin.

    Mijozning "Pandemiya davrida O'zbekiston ishsizlarini ijtimoiy
    himoya qilish" mavzusida 15 slayddan 8 tasi yozilgan: HTTP 200
    kelgan, lekin javob bo'sh yoki to'xtatilgan bo'lgan va u
    muvaffaqiyat deb hisoblangan. Boshqa model sinalmagan.
    """
    print("\n34) Yaroqsiz javobda boshqa model sinaladi")

    def reply(content, finish="stop", native=None):
        choice = {"message": {"content": content}, "finish_reason": finish}
        if native:
            choice["native_finish_reason"] = native
        return {"choices": [choice]}

    check("RECITATION yaroqsiz",
          "recitation" in llm_client._unusable(
              reply("<section", "content_filter", "RECITATION")))
    check("bo'sh javob yaroqsiz", llm_client._unusable(reply(None)) != "")
    check("200 ichidagi xato yaroqsiz",
          llm_client._unusable({"error": {"message": "x"}}) != "")
    check("oddiy javob yaroqli", llm_client._unusable(reply("salom")) == "")

    class Resp:
        status_code = 200
        text = ""

        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    slide = ('<section class="slide"><div class="head"><h2 class="title">'
             'Sarlavha</h2></div><div class="body"><p class="lead">Matn.'
             '</p></div></section>')
    replies = {"a": reply("", "content_filter", "RECITATION"),
               "b": reply("<section class=\"slide\"><div>chala"),
               "c": reply(slide + "\n" + html_slides.MARKER)}
    asked = []

    def post(url, headers=None, json=None, timeout=None):
        asked.append(json["model"])
        return Resp(replies[json["model"]])

    saved = (llm_client.requests.post, llm_client.config.OPENROUTER_API_KEY,
             llm_client.config.OPENROUTER_TEXT_MODELS,
             dict(llm_client._WORKING), dict(llm_client._preferred))
    try:
        llm_client.requests.post = post
        llm_client.config.OPENROUTER_API_KEY = "test"
        llm_client.config.OPENROUTER_TEXT_MODELS = ["a", "b", "c"]
        llm_client._WORKING.clear()
        llm_client._preferred.clear()
        got = html_slides._write_chunk("s", "u", 1)
        check("to'xtatilgan va chala javobdan keyin uchinchi model yozadi",
              len(got) == 1 and asked == ["a", "b", "c"], str(asked))
        check("zaxira model eslab qolinmaydi",
              "text" not in llm_client._WORKING, str(llm_client._WORKING))
        replies["c"] = reply("")
        asked.clear()
        text = llm_client._call_openrouter_text(
            "s", "u", accept=lambda raw: bool(html_slides.split_slides(raw)))
        check("hech biri yaroqli bo'lmasa qisman javob qaytadi",
              text.startswith("<section") and asked == ["a", "b", "c"],
              f"{asked} {text[:30]}")
    finally:
        (llm_client.requests.post, llm_client.config.OPENROUTER_API_KEY,
         llm_client.config.OPENROUTER_TEXT_MODELS) = saved[:3]
        llm_client._WORKING.clear()
        llm_client._WORKING.update(saved[3])
        llm_client._preferred.clear()
        llm_client._preferred.update(saved[4])

    class Broke(Resp):
        status_code = 402
        text = ('{"error":{"message":"This request requires more credits, or '
                'fewer max_tokens. You requested up to 4200 tokens, but can '
                'only afford 217."}}')

        def raise_for_status(self):
            raise llm_client.requests.exceptions.HTTPError("402")

    tried = []

    def broke(url, headers=None, json=None, timeout=None):
        tried.append(json["model"])
        return Broke({})

    saved = (llm_client.requests.post, llm_client.config.OPENROUTER_API_KEY,
             llm_client.config.OPENROUTER_TEXT_MODELS)
    try:
        llm_client.requests.post = broke
        llm_client.config.OPENROUTER_API_KEY = "test"
        llm_client.config.OPENROUTER_TEXT_MODELS = ["a", "b", "c"]
        try:
            html_slides._write_chunk("s", "u", 1)
            raised = False
        except llm_client.NoCredits:
            raised = True
    finally:
        (llm_client.requests.post, llm_client.config.OPENROUTER_API_KEY,
         llm_client.config.OPENROUTER_TEXT_MODELS) = saved
    check("mablag' tugasa (402) boshqa modellar sinalmaydi va xato ko'tariladi",
          raised and tried == ["a"], str(tried))
    handler = open("bot/handlers/premium_presentation.py", encoding="utf-8").read()
    check("402 da adminga xabar boradi",
          "_warn_admins_no_credits(callback.bot" in handler)
    check("xato bilan tugagan ish admin panelda osilib qolmaydi",
          'logger.exception("Premium taqdimot generatsiyasida xato: %s", e)\n'
          '        workload.end(work_id)' in handler)

    flash = llm_client._body({"max_tokens": 4200}, "google/gemini-2.5-flash")
    check("Gemini 2.5 Flash o'ylashi chegaralanadi, javob joyi saqlanadi",
          flash.get("reasoning", {}).get("max_tokens") == 1024
          and flash["max_tokens"] == 4200 + 1024, str(flash))
    check("Gemini 2.5 Pro ham chegaralanadi",
          "reasoning" in llm_client._body({}, "google/gemini-2.5-pro"))
    lite = llm_client._body({"max_tokens": 4200}, "google/gemini-2.5-flash-lite")
    other = llm_client._body({"max_tokens": 4200}, "anthropic/claude-sonnet-4.5")
    check("Flash Lite va boshqa modellarga tegilmaydi",
          "reasoning" not in lite and "reasoning" not in other
          and lite["max_tokens"] == other["max_tokens"] == 4200)

    theme = themes.get("ko'k")
    saved = (html_slides.plan_outline, html_slides._write_chunk,
             llm_client._call_openrouter)
    try:
        html_slides.plan_outline = lambda *a, **k: {
            "family": "umumiy",
            "slides": [{"brief": "b", "category": "kartalar"}] * 6}
        html_slides._write_chunk = lambda system, user, count: []
        llm_client._call_openrouter = lambda *a, **k: {
            "title": "Ishsizlik <nafaqasi>",
            "points": [{"key": "Nafaqa", "text": "To'lov muddati uzaytirildi."},
                       {"key": "Kredit", "text": "Soliq ta'tili berildi."}]}
        pages = html_slides.write_slides("Pandemiya davrida himoya", 4, theme,
                                         author="Temirbaeva Nuriya")
    finally:
        (html_slides.plan_outline, html_slides._write_chunk,
         llm_client._call_openrouter) = saved
    check("HTML slayd chiqmasa zaxira slaydlar bilan taqdimot to'liq",
          len(pages) == 6, str(len(pages)))
    check("zaxira muqovada mavzu va muallif",
          "Pandemiya davrida himoya" in pages[0]
          and "Temirbaeva Nuriya" in pages[0])
    check("zaxira slayd matni HTML sifatida xavfsiz",
          "&lt;nafaqasi&gt;" in pages[2] and "To'lov muddati" in pages[2])
    check("promptda hujjatni ko'chirmaslik qoidasi",
          "so'zma-so'z" in html_slides.shell_rules(theme, "uz"))


def check_cover_credit():
    """Muqovada o'ylab topilgan ism, fan va yil bo'lmasin.

    Model namunadagi "Tayyorladi: ... | Fan: ... | 2026" qatorini
    to'ldirib, mijoz ism kiritmagan bo'lsa ham begona ism yozardi va u
    do'konga ham chiqib ketardi.
    """
    print("\n35) Muqovada faqat mijoz kiritgan ism")
    theme = themes.get("ko'k")
    cover = ('<section class="slide dark"><div class="body">'
             '<h1 class="title big">Pandemiya davrida himoya</h1>'
             '<div class="rule"></div><p class="lead">Taqdimot choralarni tahlil qiladi.</p>'
             '<p class="note">Tayyorladi: Abdug\'aniyeva M.M. | Fan: Ijtimoiy himoya | 2026</p>'
             '<p>Fan: Iqtisodiyot</p></div></section>')
    bare = html_slides._cover_credit(cover, "", "uz")
    check("ism kiritilmasa muqovada ism, fan va yil yo'q",
          "Abdug" not in bare and "Fan" not in bare and "2026" not in bare
          and "Tayyorladi" not in bare, bare)
    check("muqovaning asosiy matni qoladi",
          "Taqdimot choralarni tahlil qiladi." in bare and "title big" in bare)
    named = html_slides._cover_credit(cover, "Temirbaeva Nuriya", "uz")
    check("ism kiritilsa faqat o'sha ism qo'yiladi",
          named.count("Tayyorladi: Temirbaeva Nuriya") == 1
          and "Abdug" not in named and "2026" not in named, named)
    check("ism muqova ichida turadi",
          named.index("Temirbaeva") < named.rindex("</div>"))
    rules = html_slides.shell_rules(theme, "uz")
    check("namunada fan va yil yo'q", "Fan: ..." not in rules and "| 2026" not in rules)
    prompt = html_slides._user_prompt("M", 1, 3, 9, [{"brief": "b", "category": "muqova"}],
                                      [], 2, "", "", "Temirbaeva Nuriya", "umumiy")
    check("ism AI ga berilmaydi (uni kod qo'yadi)", "Temirbaeva" not in prompt)

    saved = (html_slides.plan_outline, html_slides._write_chunk)
    try:
        html_slides.plan_outline = lambda *a, **k: {
            "family": "umumiy",
            "slides": [{"brief": "b", "category": "kartalar"}] * 4}
        block = ('<div class="list"><div class="item"><span class="item-dot">'
                 '</span><div class="item-text">Band.</div></div></div>')
        html_slides._write_chunk = lambda system, user, count: (
            [cover] + [_page("Slayd", block)] * (count - 1)
            if "1-slayddan" in user else [_page("Slayd", block)] * count)
        pages = html_slides.write_slides("Mavzu", 4, theme)
    finally:
        html_slides.plan_outline, html_slides._write_chunk = saved
    check("butun oqimda ham muqova tozalanadi",
          "Abdug" not in pages[0] and "2026" not in html_slides.source_of(pages[0]))

    import tempfile
    from pptx import Presentation
    from pptx.util import Inches
    from services import store_publisher
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
    box.text_frame.text = "Tayyorladi: Abdug'aniyeva M.M. | Fan: Ijtimoiy himoya | 2026"
    keep = slide.shapes.add_textbox(Inches(1), Inches(3), Inches(6), Inches(1))
    keep.text_frame.text = "Kitob muallifi Alisher Navoiy hayoti haqida"
    src = os.path.join(tempfile.mkdtemp(), "t.pptx")
    deck.save(src)
    clean = Presentation(store_publisher.anonymize(src, ""))
    texts = [sh.text_frame.text for sh in clean.slides[0].shapes if sh.has_text_frame]
    check("do'konda o'ylab topilgan ism qatori ham o'chiriladi",
          "Abdug" not in " ".join(texts) and "Alisher Navoiy" in " ".join(texts), str(texts))

    # Ismni quruvchi o'zi qo'yadi va qutisini belgilaydi — do'kon nusxasida faqat shu quti
    # bo'shatiladi. Ilgari ism butun matndan qidirilib, "Asim" ismi "Ponasimon" so'zida topilardi
    # va mavzu nomi bor hamma sarlavha va gap o'chib ketardi.
    from services import author_mark
    from services.premium_presentation import pptx_build
    from services.premium_presentation.designer import parse as design_parse
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    lines = ["Ponasimon suyak va chakka suyaklari", "Tayyorladi: Asim Karimov",
             "Ponasimon suyakning tanasi turk egarini hosil qiladi.", "Amir Temur",
             "Asim Karimov ishida aytilganidek, ta'lim sifati oshdi.", "Asim Karimov"]
    boxes = []
    for row, line in enumerate(lines):
        boxes.append(slide.shapes.add_textbox(Inches(1), Inches(0.5 + row), Inches(8), Inches(1)))
        boxes[-1].text_frame.text = line
    author_mark.mark(boxes[1])
    src = os.path.join(tempfile.mkdtemp(), "t.pptx")
    deck.save(src)
    clean = Presentation(store_publisher.anonymize(src, "Asim Karimov"))
    texts = [sh.text_frame.text for sh in clean.slides[0].shapes if sh.has_text_frame]
    check("do'kon nusxasida belgilangan ism qutisi bo'shatiladi, shakl o'z joyida",
          texts[1] == "" and len(texts) == len(lines), str(texts))
    check("slayd mazmuniga tegilmaydi (Asim ≠ Ponasimon, Amir Temur, gap)",
          texts[0] == lines[0] and texts[2] == lines[2] and texts[3] == lines[3] and texts[4] == lines[4],
          str(texts))
    check("belgisiz eski faylda faqat butun satri ism bo'lgan qator bo'shatiladi", texts[5] == "", str(texts))

    cover = html_slides._cover_credit(
        '<section class="slide dark"><div class="body"><h1 class="title big">Mavzu</h1></div></section>',
        "Asim Karimov", "uz")
    check("muqovadagi ism satri `author` bilan belgilanadi", 'class="note author"' in cover, cover)
    spec = design_parse.spec_of(cover, 0, 5)
    check("vektor dizaynerda ism alohida maydon", spec["author"] == "Tayyorladi: Asim Karimov"
          and "Asim" not in spec["credit"], spec)
    built = pptx_build.new_presentation()
    pptx_build.add_slide(built, {"blocks": [
        {"kind": "text", "text": "Ponasimon suyak", "x": 100, "y": 100, "w": 900, "h": 120, "lines": 1, "size": 60},
        {"kind": "text", "text": "Tayyorladi: Asim Karimov", "x": 100, "y": 900, "w": 900, "h": 40,
         "lines": 1, "size": 24, "author": True}]})
    names = {sh.text_frame.text: author_mark.is_author(sh) for sh in built.slides[0].shapes if sh.has_text_frame}
    check("HTML dan chizilgan PPTX da faqat ism qutisi belgilanadi",
          names == {"Ponasimon suyak": False, "Tayyorladi: Asim Karimov": True}, names)


def check_image_models():
    print("\n37) Rasm modeli har xizmat uchun alohida tanlanadi")
    import base64 as _b64
    import types

    from bot.keyboards import IMAGE_TARGET_TITLES, get_image_model_selection_keyboard
    from config import IMAGE_MODELS
    from database.database import Database
    from services import together_service as ts

    choices = {"docs": "flux1_schnell", "presentation": "qwen_image", "premium": "imagen4_ultra",
               "med3d": "flux2_flex"}
    calls = []
    broken = {"google/imagen-4.0-ultra"}

    class Images:
        def generate(self, prompt, model, n=1, **extra):
            calls.append((model, extra))
            if model in broken:
                raise RuntimeError("Error code: 404 - model not available")
            item = types.SimpleNamespace(url=None, b64_json=_b64.b64encode(b"png").decode())
            return types.SimpleNamespace(data=[item])

    async def fake_get(target):
        return choices.get(target)

    old_get = Database.get_image_model
    Database.get_image_model = staticmethod(fake_get)
    service = object.__new__(ts.TogetherImageService)
    service.client = types.SimpleNamespace(images=Images())
    service.image_semaphore = asyncio.Semaphore(2)
    ts.forget_image_model_choice()
    made = []
    try:
        for target in ("docs", "presentation", "premium", "med3d"):
            calls.clear()
            path = asyncio.run(service.generate_image("a quiet library", target=target))
            made.append(path)
            check(f"{target}: tanlangan model ishlatiladi",
                  calls and calls[0][0] == IMAGE_MODELS[choices[target]]["id"], str(calls))
        calls.clear()
        asyncio.run(service.generate_image("x", target="docs"))
        schnell_steps = calls[0][1].get("steps")
        calls.clear()
        asyncio.run(service.generate_image("x", target="presentation"))
        check("steps faqat qabul qiladigan modelga",
              schnell_steps == 4 and "steps" not in calls[0][1], str(calls))
        check("ishlamagan model o'rniga zaxira chizadi",
              made[2] is not None, str(made))
        calls.clear()
        asyncio.run(service.generate_image("x", target="premium"))
        check("ishlamagan model keyingi safar birinchi sinalmaydi",
              calls and calls[0][0] == "black-forest-labs/FLUX.2-dev", str(calls))
        choices["docs"] = "flux2_dev"
        ts.forget_image_model_choice("docs")
        calls.clear()
        asyncio.run(service.generate_image("x", target="docs"))
        check("admin almashtirgach yangi model darhol ishlaydi",
              calls and calls[0][0] == "black-forest-labs/FLUX.2-dev", str(calls))
    finally:
        Database.get_image_model = old_get
        ts.forget_image_model_choice()
        for path in made:
            if path and os.path.exists(path):
                os.remove(path)

    too_long = [b.callback_data for target in IMAGE_TARGET_TITLES
                for row in get_image_model_selection_keyboard(None, target).inline_keyboard
                for b in row if len(b.callback_data.encode()) > 64]
    check("tugma ma'lumoti 64 baytdan oshmaydi", not too_long, str(too_long))

    seen = []

    class FakeTogether:
        async def generate_image(self, prompt, aspect_ratio="16:9", target="docs", topic=""):
            seen.append(target)
            return None

    old_factory = ts.get_together_service
    old_flag = os.environ.get("PREMIUM_PHOTOS")
    ts.get_together_service = lambda: FakeTogether()
    os.environ["PREMIUM_PHOTOS"] = "1"
    try:
        page = _page(extra='<div class="rasm" data-prompt="city skyline at dusk">'
                           '<p>matn</p></div>')
        asyncio.run(html_images.fill_photos([page]))
    finally:
        ts.get_together_service = old_factory
        if old_flag is None:
            os.environ.pop("PREMIUM_PHOTOS", None)
        else:
            os.environ["PREMIUM_PHOTOS"] = old_flag
    check("zamonaviy taqdimot rasmlari o'z modelida",
          bool(seen) and all(target == "premium" for target in seen), str(seen))


def check_inline_math_in_pptx():
    """Misol qadamlari PowerPointda ham brauzerdagidek tursin.

    "Matematik statistika" taqdimotida uch xato bor edi: matn ichidagi
    kasr atrofidagi so'zlar bitta qutiga yopishib ("x̄ = = = 77.5")
    kasr ustiga tushgan; doiradagi qadam raqami chap-yuqori burchakda
    va qora rangda chiqqan; ikki formulali varaq sig'may, izohi kesilgan.
    """
    print("\n36) Kasrli qator, qadam raqami va sig'dirish")
    check("indeksda kasr chizig'i qoladi",
          deck_math.formula(r"M_e = x_{(n+1)/2}") == "Mₑ = x₍ₙ₊₁₎⁄₂")
    check("daraja kasri", deck_math.formula(r"x^{1/2}") == "x¹⁄²")
    if not html_render.available():
        print("  (brauzer yo'q — PPTX tekshiruvi o'tkazib yuborildi)")
        return
    import tempfile
    from pptx import Presentation
    from pptx.util import Emu

    theme = themes.get("ko'k")
    head = lambda t: (f'<section class="slide"><div class="head"><h2 class="title">{t}'
                      '</h2><div class="rule"></div></div><div class="body">')
    step = lambda n, t: (f'<div class="misol-step"><span class="misol-num">{n}</span>'
                         f'<div class="misol-text">{t}</div></div>')
    misol = (head("Misol") + '<div class="misol"><div class="misol-tag">Misol</div>'
             '<div class="misol-task">Ballar: 75, 80, 65.</div><div class="misol-steps">'
             + step(1, "Yig'indi: $\\sum x_i = 775$.")
             + step(2, "Formula bo'yicha: $\\bar{x} = \\frac{\\sum x_i}{n} = \\frac{775}{10} = 77.5$.")
             + '</div><div class="misol-answer">Javob: 77.5.</div></div></div></section>')
    item = lambda t: (f'<div class="item"><span class="item-dot"></span>'
                      f'<div class="item-text">{t}</div></div>')
    note = "Belgilar izohi va formula nimani hisoblashi haqida ikki-uch jumlalik tushuntirish. " * 2
    crowded = (head("Markaziy tendensiya o'lchovlari") + '<div class="list">'
               + "".join(item("Ma'lumotlar to'plamining markaziy nuqtasi haqida band.") for _ in range(3))
               + '</div>' + "".join(
                   '<div class="formula"><div class="formula-body">$\\bar{x} = '
                   '\\frac{\\sum_{i=1}^{n} x_i}{n}$</div>'
                   f'<div class="formula-note">{note}</div></div>' for _ in range(3))
               + '</div></section>')
    path = html_render.render(html_slides.build_pages([misol, crowded], theme),
                              out_dir=tempfile.mkdtemp(), name="t36")
    deck = Presentation(path)
    px = lambda v: Emu(v).inches * 1920 / 13.333
    shapes = list(deck.slides[0].shapes)
    texts = [sh for sh in shapes if sh.has_text_frame and sh.text_frame.text.strip()]
    joined = " | ".join(sh.text_frame.text for sh in texts)
    check("kasr atrofidagi so'zlar bir-biriga yopishmaydi", "= =" not in joined, joined)

    def overlap(a, b):
        w = min(a.left + a.width, b.left + b.width) - max(a.left, b.left)
        h = min(a.top + a.height, b.top + b.height) - max(a.top, b.top)
        return w > Emu(914400 * 0.02) and h > Emu(914400 * 0.02)

    frac_parts = [sh for sh in texts if sh.text_frame.text.strip() in ("∑ xᵢ", "n", "775", "10")]
    others = [sh for sh in texts if sh not in frac_parts]
    clash = [(a.text_frame.text, b.text_frame.text) for a in frac_parts for b in others if overlap(a, b)]
    check("kasr qismlari boshqa matn ustiga tushmaydi", not clash and len(frac_parts) >= 4,
          str(clash or len(frac_parts)))

    number = next(sh for sh in texts if sh.text_frame.text.strip() == "1")
    circle = min((sh for sh in shapes if not (sh.has_text_frame and sh.text_frame.text.strip())
                  and abs(px(sh.width) - 48) < 4 and abs(px(sh.height) - 48) < 4),
                 key=lambda sh: abs(sh.top - number.top))
    centre = lambda sh: (px(sh.left) + px(sh.width) / 2, px(sh.top) + px(sh.height) / 2)
    (nx, ny), (cx, cy) = centre(number), centre(circle)
    check("qadam raqami doira o'rtasida", abs(nx - cx) < 3 and abs(ny - cy) < 3,
          f"{nx:.0f},{ny:.0f} vs {cx:.0f},{cy:.0f}")
    run = number.text_frame.paragraphs[0].runs[0]
    check("qadam raqami doira ustida o'qiladi (oq)", str(run.font.color.rgb) == "FFFFFF",
          str(run.font.color.rgb))

    height = Emu(deck.slide_height).cm
    lowest = max(Emu(sh.top + sh.height).cm for sh in deck.slides[1].shapes
                 if sh.has_text_frame and sh.text_frame.text.strip())
    check("sig'magan varaq kichraytirilib, pastda chet qoladi", lowest < height - 0.3,
          f"{lowest:.2f} / {height:.2f}")


def main():
    check_handler_names()
    check_prompt()
    check_design_system()
    check_charts()
    check_math()
    if html_render.available():
        check_fraction_boxes()
    check_split()
    check_no_quotas()
    check_outline()
    check_family_shape()
    check_writer()
    check_browser_setup()
    if check_shot():
        check_editable()
        check_layout_guard()
        check_decoration()
    check_icons()
    if html_render.available():
        check_accent_strip()
        check_inline_text()
        check_text_box_width()
        check_double_text()
    check_no_shadow()
    check_repair_keeps_images()
    if html_render.available():
        check_photo_has_no_text()
        check_rotated_label()
        check_side_gap()
    check_gap_text()
    if html_render.available():
        check_text_spill()
        check_colour_harmony()
        check_icon_cards()
    check_auto_icons()
    check_repair_keeps_rich_slides()
    check_repair_edits_same_slide()
    check_no_sections_and_photo_text()
    check_conclusion_only()
    check_chart_formats()
    check_fit_to_slide()
    check_formula_rich()
    check_no_half_decks()
    check_blocked_replies()
    check_cover_credit()
    check_inline_math_in_pptx()
    check_image_models()

    print()
    if FAILS:
        print(f"❌ {len(FAILS)} ta tekshiruv o'tmadi: {', '.join(FAILS[:5])}")
        return 1
    print("✅ HTML slaydlar chiziladi va tahrirlanadigan PPTX ga tushadi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
