"""HTML slaydni brauzerda ochib, PowerPointga o'giradi.

Slaydni rasm qilib qo'yish oson bo'lardi, lekin o'shanda mijoz matnni
tuzata olmaydi. Shuning uchun brauzerdan har bir elementning aniq
o'rni, o'lchami va uslubi o'qib olinadi va PowerPointda o'sha
o'rinlarga haqiqiy matn qutisi, shakl va jadval qo'yiladi: joylashuvni
brauzer hisoblagani uchun hech narsa ustma-ust tushmaydi, matn esa
tahrirlanadigan bo'lib qoladi. Diagramma va murakkab grafika (SVG)
rasm bo'lib qo'yiladi.

Joylashuvni o'qib bo'lmasa, o'sha slayd butunicha suratga olinadi —
bo'sh slayd chiqmaydi.

Brauzer bitta marta ishga tushiriladi va slaydlar navbat bilan
ochiladi: server kichik (1 vCPU / 2 GB), bir vaqtda ikkita Chromium
oynasi ochilsa xotira yetmaydi. Shuning uchun brauzer ochadigan har
funksiya `heavy_gate` dan ruxsat oladi: boshqa mijozning brauzeri yoki
boshqa og'ir ish xotirani band qilgan bo'lsa — kutadi, xotirani to'ldirmaydi.
"""

import glob
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
from typing import List, Optional

from services import heavy_gate

log = logging.getLogger("html_render")

SLIDE_W_PX = 1920
SLIDE_H_PX = 1080
SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5

# Chromium root ostida ishlaganda sandbox bilan darhol yopiladi.
_LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--disable-software-rasterizer",
    "--hide-scrollbars",
]

# Sahifa tashqi fayl so'ramaydi, shuning uchun "networkidle" ni kutish
# shart emas — u ba'zan bekorga sekundlar yeydi.
_WAIT_UNTIL = "load"
_TIMEOUT_MS = 30000


# Playwright brauzerni O'Z versiyasi bo'yicha qidiradi: kutubxona
# yangilansa, u yangi raqamli papkani kutadi va serverdagi eski brauzerni
# ko'rmaydi ("Executable doesn't exist at .../chromium_headless_shell-1243").
# Shuning uchun brauzer diskdan o'zimiz ham qidiramiz.
#
# Playwright brauzerlarni shu yerda saqlaydi:
#   $PLAYWRIGHT_BROWSERS_PATH yoki ~/.cache/ms-playwright
# ichida chromium-<raqam>/ va chromium_headless_shell-<raqam>/ papkalari.
_BROWSER_GLOBS = (
    "chromium-*/chrome-linux/chrome",
    "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
)

# Tizimga o'rnatilgan brauzerlar — Playwright papkasi umuman bo'lmasa.
_SYSTEM_BROWSERS = (
    # Replit's Chromium binary is more reliable than a downloaded
    # Playwright headless shell in this environment.
    "/repl/tools/bin/chromium",
    "/opt/pw-browsers/chromium",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
)

_INSTALL_HINT = ("Serverda brauzer ishga tushmadi.\n"
                 "Qo'lda bajaring (root ostida):\n"
                 "  venv/bin/playwright install chromium\n"
                 "  venv/bin/playwright install-deps chromium")

# Chromium ishlashi uchun kerak bo'ladigan tizim kutubxonalari.
# `install-deps` ishlamay qolsa (masalan apt manbasi boshqacha), shu
# ro'yxat to'g'ridan-to'g'ri o'rnatiladi.
_SYSTEM_PACKAGES = (
    "libatk1.0-0", "libatk-bridge2.0-0", "libcups2", "libdrm2",
    "libxkbcommon0", "libxcomposite1", "libxdamage1", "libxfixes3",
    "libxrandr2", "libgbm1", "libpango-1.0-0", "libcairo2",
    "libasound2", "libnss3", "libnspr4", "fonts-liberation",
)

# Brauzer bor, lekin ishga tushmadi — sabab tizim kutubxonasida.
_MISSING_LIBRARY = "shared librar"

# Brauzer bir marta o'rnatiladi. Bir vaqtda ikkita buyurtma kelsa,
# ikkovi ham yuklab olishga urinmasin.
_INSTALL_LOCK = threading.Lock()
_install_done = False
_install_error = ""


def install_browser(timeout: int = 900) -> str:
    """Brauzerni o'zimiz yuklab olamiz. Xato matnini qaytaradi ("" — joyida).

    Serverda `playwright install` ni qo'lda bajarish oson tushib
    ketardi: kutubxona yangilangach, u yangi brauzerni kutadi va eskisi
    yaramaydi. Shuning uchun brauzer topilmasa, kod o'zi yuklab oladi —
    bu bir marta bo'ladi va keyin hamma buyurtmada tayyor turadi.
    """
    global _install_done, _install_error

    with _INSTALL_LOCK:
        if _executable():
            _install_done = True
            return ""
        if _install_done:
            return _install_error or "brauzer o'rnatilmadi"

        command = [sys.executable, "-m", "playwright", "install", "chromium"]
        log.warning("Brauzer topilmadi — yuklab olinmoqda: %s",
                    " ".join(command))
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=timeout)
        except Exception as exc:
            _install_done = True
            _install_error = str(exc)[:300]
            log.error("Brauzerni yuklab bo'lmadi: %s", _install_error)
            return _install_error

        _install_done = True
        if _executable():
            log.info("Brauzer o'rnatildi: %s", _executable())
            _install_error = ""
            return ""

        _install_error = ((result.stderr or result.stdout or "").strip()[-300:]
                          or f"chiqish kodi {result.returncode}")
        log.error("Brauzer o'rnatilmadi: %s", _install_error)
        return _install_error


_DEPS_LOCK = threading.Lock()
_deps_done = False


def install_dependencies(timeout: int = 900) -> str:
    """Chromium uchun tizim kutubxonalarini o'rnatadi.

    Brauzerning o'zi yuklab olinsa ham, u GTK kutubxonalarisiz ishga
    tushmaydi: "libatk-1.0.so.0: cannot open shared object file". Bu
    kutubxonalar apt orqali o'rnatiladi va buning uchun root kerak —
    bot odatda root ostida ishlaydi, shuning uchun o'zi bajara oladi.
    """
    global _deps_done

    with _DEPS_LOCK:
        if _deps_done:
            return ""
        _deps_done = True

        environment = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
        commands = [
            [sys.executable, "-m", "playwright", "install-deps", "chromium"],
            ["apt-get", "update"],
            ["apt-get", "install", "-y", "--no-install-recommends",
             *_SYSTEM_PACKAGES],
        ]

        failure = ""
        for command in commands:
            log.warning("Tizim kutubxonalari: %s", " ".join(command[:4]))
            try:
                result = subprocess.run(command, capture_output=True,
                                        text=True, timeout=timeout,
                                        env=environment)
            except Exception as exc:
                failure = str(exc)[:200]
                continue
            if result.returncode == 0:
                # Birinchi buyruq yetib qolsa, qolganlari kerak emas.
                if command[0] != "apt-get" or command[1] != "update":
                    log.info("Tizim kutubxonalari o'rnatildi")
                    return ""
                continue
            failure = (result.stderr or result.stdout or "").strip()[-200:]

        log.error("Tizim kutubxonalarini o'rnatib bo'lmadi: %s", failure)
        return failure or "apt ishlamadi"


def _browser_roots() -> List[str]:
    roots = []
    configured = os.getenv("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if configured and configured != "0":
        roots.append(configured)
    roots.append(os.path.expanduser("~/.cache/ms-playwright"))
    # Bot boshqa foydalanuvchi ostida ishga tushirilgan bo'lishi mumkin,
    # brauzer esa root ostida o'rnatilgan bo'ladi.
    roots.append("/root/.cache/ms-playwright")
    return [root for root in roots if os.path.isdir(root)]


def _executable() -> str:
    """Diskdagi eng yangi Chromium — Playwright topolmaganda ishlatiladi."""
    override = os.getenv("PREMIUM_CHROMIUM_PATH", "").strip()
    if override and os.path.exists(override):
        return override

    found = []
    for root in _browser_roots():
        for pattern in _BROWSER_GLOBS:
            found.extend(glob.glob(os.path.join(root, pattern)))
    if found:
        # Papka nomidagi raqam — build raqami; eng kattasi eng yangisi.
        def build_number(path: str) -> int:
            match = re.search(r"-(\d+)[/\\]", path)
            return int(match.group(1)) if match else 0

        return max(found, key=build_number)

    for path in _SYSTEM_BROWSERS:
        if os.path.exists(path):
            return path
    return ""


def available() -> bool:
    """Playwright ham, brauzer ham shu serverda bormi.

    Ilgari bu faqat kutubxona import bo'lishini tekshirardi va brauzer
    yo'qligi mijoz to'lovdan keyin bilinardi.
    """
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        return False
    return bool(_executable())


def prepare(install: bool = True) -> str:
    """Bot ishga tushganda chaqiriladi: brauzer tayyorligini ta'minlaydi.

    Xato matnini qaytaradi; hammasi joyida bo'lsa — bo'sh satr. Buyurtma
    kelguncha yuklab olinsa, mijoz kutib qolmaydi.
    """
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        return "playwright kutubxonasi o'rnatilmagan"
    if not _executable():
        if not install:
            return "brauzer o'rnatilmagan"
        failure = install_browser()
        if failure:
            return failure

    # Brauzer borligi yetarli emas: u tizim kutubxonalarisiz ishga
    # tushmaydi. Buni bot ishga tushganda bilib olgan yaxshi — mijoz
    # to'lovdan keyin emas.
    return _launch_check(install)


@heavy_gate.guard("brauzer (tekshiruv)", heavy_gate.BROWSER_MB, heavy_gate.FON)
def _launch_check(install: bool) -> str:
    """Brauzerni haqiqatan ishga tushirib ko'radi."""
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as playwright:
            browser = _launch(playwright) if install else \
                playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS,
                                           executable_path=_executable())
            browser.close()
        return ""
    except Exception as exc:
        return str(exc).strip().splitlines()[0][:300]


def _launch(playwright):
    """Brauzerni ishga tushiradi va uni (Playwright drayveri bilan) xotira tugaganda Linux birinchi
    o'chiradigan jarayon qilib belgilaydi — bot emas, brauzer qurbon bo'lsin."""
    browser = _launch_any(playwright)
    try:
        heavy_gate.mark_children()
    except Exception:                       # noqa: BLE001 — belgilash ixtiyoriy
        pass
    return browser


def _launch_any(playwright):
    """Brauzerni ishga tushiradi — uch usulni ketma-ket sinab.

    1. Playwright o'zi bilgan brauzer (odatdagi holat).
    2. To'liq Chromium: yangi Playwright `headless=True` uchun alohida
       "headless shell" ni kutadi, serverda esa ko'pincha faqat to'liq
       Chromium o'rnatilgan bo'ladi.
    3. Diskdan topilgan brauzer yo'li.
    """
    attempts = []
    try:
        return playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS)
    except Exception as exc:
        attempts.append(str(exc).splitlines()[0][:160])

    try:
        return playwright.chromium.launch(
            headless=True, args=_LAUNCH_ARGS, channel="chromium")
    except Exception as exc:
        attempts.append(str(exc).splitlines()[0][:160])

    path = _executable()
    if not path:
        # Brauzer umuman yo'q — o'zimiz yuklab olamiz.
        failure = install_browser()
        path = _executable()
        if not path:
            raise RuntimeError(
                f"{_INSTALL_HINT}\n\nO'rnatish xatosi: {failure}\n"
                + "\n".join(attempts))
        try:
            return playwright.chromium.launch(headless=True, args=_LAUNCH_ARGS)
        except Exception as exc:
            attempts.append(str(exc).splitlines()[0][:160])

    try:
        log.warning("Playwright brauzerni topmadi (%s) — %s ishlatiladi",
                    attempts[0], path)
        return playwright.chromium.launch(
            headless=True, args=_LAUNCH_ARGS, executable_path=path)
    except Exception as exc:
        attempts.append(str(exc).splitlines()[0][:160])

    # Brauzer bor, lekin ishga tushmadi. Deyarli har doim sabab bitta:
    # GTK kutubxonalari o'rnatilmagan. Ularni o'rnatib, qayta sinaymiz.
    if not any(_MISSING_LIBRARY in attempt.lower() for attempt in attempts):
        joined = "\n".join(attempts)
        if _MISSING_LIBRARY not in joined.lower():
            log.info("Brauzer ishga tushmadi — kutubxonalar sinab ko'riladi")
    failure = install_dependencies()
    try:
        return playwright.chromium.launch(
            headless=True, args=_LAUNCH_ARGS, executable_path=path)
    except Exception as exc:
        attempts.append(str(exc).splitlines()[0][:200])

    raise RuntimeError(
        f"{_INSTALL_HINT}\n\nKutubxona xatosi: {failure}\n"
        + "\n".join(attempts[-2:]))


def _open_page(context, html: str):
    page = context.new_page()
    page.set_content(html, wait_until=_WAIT_UNTIL, timeout=_TIMEOUT_MS)
    fit(page)
    soften_photos(page)
    return page


# Rasm o'z joyidan ancha boshqa shaklda bo'lsa (masalan tik rasm keng joyda), `object-fit:cover` uni
# ikki chetidan yoki tepa-pastidan qirqib tashlardi — rasmning yarmi ko'rinmasdi. Shunday rasm joyning
# o'lchamida qayta chiziladi: orqada o'zining xira kattalashgan nusxasi, ustida rasm butunligicha.
# Natija oddiy <img> bo'lib qoladi — PowerPointga avvalgidek bitta rasm bo'lib o'tadi.
SOFT_KEEP = 0.72        # rasmning shu ulushidan kamrog'i ko'rinadigan bo'lsa — butunligicha qo'yiladi
_SOFT_SCRIPT = r"""
(keep) => {
  let done = 0;
  for (const img of document.querySelectorAll(".rasm img.photo, .cover-img img.photo")) {
    if (img.classList.contains("fit") || img.dataset.soft) continue;
    const r = img.getBoundingClientRect();
    const nw = img.naturalWidth, nh = img.naturalHeight;
    if (!nw || !nh || r.width < 40 || r.height < 40) continue;
    const a = nw / nh, b = r.width / r.height;
    if (Math.min(a / b, b / a) >= keep) continue;
    const scale = Math.min(2, Math.max(1, Math.max(nw / r.width, nh / r.height)));
    const W = Math.round(r.width * scale), H = Math.round(r.height * scale);
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const g = c.getContext("2d");
    const cover = Math.max(W / nw, H / nh) * 1.15;
    g.filter = "blur(" + Math.round(Math.max(W, H) / 40) + "px) saturate(0.85) brightness(0.92)";
    g.drawImage(img, (W - nw * cover) / 2, (H - nh * cover) / 2, nw * cover, nh * cover);
    g.filter = "none";
    const fitk = Math.min(W / nw, H / nh);
    g.drawImage(img, (W - nw * fitk) / 2, (H - nh * fitk) / 2, nw * fitk, nh * fitk);
    try {
      img.src = c.toDataURL("image/jpeg", 0.9);
    } catch (e) { continue; }
    img.style.objectFit = "cover";
    img.style.objectPosition = "50% 50%";
    img.dataset.soft = "1";
    done += 1;
  }
  return done;
}
"""


def soften_photos(page) -> int:
    """Joyiga sig'maydigan (qattiq qirqiladigan) rasmlarni butunligicha ko'rsatadi. Qaytaradi: soni."""
    try:
        done = page.evaluate(_SOFT_SCRIPT, SOFT_KEEP)
        if done:
            page.wait_for_function(        # yangi src yuklansin
                "() => [...document.querySelectorAll('img[data-soft]')].every(i => i.complete)", timeout=5000)
            log.info("Rasm butunligicha qo'yildi: %d ta", done)
        return done
    except Exception as exc:
        log.warning("Rasm moslanmadi: %s", exc)
        return 0


# Mazmunning eng past nuqtasi (px). Mazmun varaq TEPASIDAN chiqsa yoki katta sarlavhadagi so'z bir
# qatorga sig'may bo'linib ketsa ("O'zbekistonnin / g") — varaq sig'madi deb hisoblanadi: muqovada matn
# pastga tekislangan (`justify-content:flex-end`), uzun sarlavha esa yuqoriga, varaqdan tashqariga o'sardi.
_MEASURE = r"""
(slide) => {
  const TOO_BIG = 100000;
  // Telefon va WPS da Times New Roman o'rniga kengroq shrift keladi: so'z u yerda ham bir qatorga sig'sin.
  const WORD_SLACK = 1.2;
  let low = 0;
  for (const el of slide.querySelectorAll(".head *, .body *")) {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) continue;
    // Muqovadagi to'liq balandlikdagi rasm varaq chetigacha boradi — bu sig'masligi emas.
    if (el.closest(".cover-img") || el.classList.contains("cover-text")) continue;
    // Rasmli varaqda rasm varaqning butun bo'yi bo'ylab chetda turadi (deck_style) — bu ham sig'masligi emas.
    const side = el.closest(".rasm.photo-in");
    if (side && getComputedStyle(side).position === "absolute") continue;
    // Bezak doiralari ataylab varaq chetidan chiqib turadi.
    if (el.closest(".bezak")) continue;
    if (r.top < -1) return TOO_BIG;
    low = Math.max(low, r.bottom);
  }
  for (const title of slide.querySelectorAll(".title.big")) {
    const words = (title.textContent || "").split(/\s+/).filter(Boolean);
    if (!words.length || !title.clientWidth) continue;
    const probe = document.createElement("span");
    probe.style.whiteSpace = "nowrap";
    probe.style.font = "inherit";
    probe.style.letterSpacing = "inherit";
    title.appendChild(probe);
    let widest = 0;
    for (const word of words) {
      probe.textContent = word;
      widest = Math.max(widest, probe.getBoundingClientRect().width);
    }
    probe.remove();
    if (widest * WORD_SLACK > title.clientWidth) return TOO_BIG;
  }
  return low;
}
"""


# `level` bosqichdagi zichlash sinfi qo'yilgandan keyin o'lchanadi.
_FIT_SCRIPT = r"""
(level) => {
  const slide = document.querySelector("section.slide");
  if (!slide) return 0;
  slide.classList.remove("fit1", "fit2", "fit3");
  if (level) slide.classList.add("fit" + level);
  return (""" + _MEASURE + r""")(slide);
}
"""

# Varaq pastida qoldiriladigan eng kam chet (px).
_FIT_MARGIN = 40

# Oxirgi chora (bir tekis kichraytirish): qadam va qadamlar soni.
_SHRINK_FACTOR = 0.95
_SHRINK_STEPS = 7

# Oxirgi chora: uch bosqichdan keyin ham sig'magan mazmun bir tekis
# kichraytiriladi — shrift, qator oralig'i, bo'shliqlar va rasmlar.
# Ilgari bunday varaq shundayligicha qolib, pastki kartochka izohi
# PowerPointda kesilib ketardi.
_SHRINK_SCRIPT = r"""
(factor) => {
  const slide = document.querySelector("section.slide");
  if (!slide) return 0;
  const px = (v) => parseFloat(v) || 0;
  const items = Array.from(slide.querySelectorAll(".head, .body, .head *, .body *"));
  const plan = items.map((el) => {
    const s = getComputedStyle(el);
    return {el, s: {
      fontSize: px(s.fontSize), lineHeight: s.lineHeight,
      rowGap: px(s.rowGap), columnGap: px(s.columnGap),
      paddingTop: px(s.paddingTop), paddingBottom: px(s.paddingBottom),
      marginTop: px(s.marginTop), marginBottom: px(s.marginBottom),
      height: px(s.height), width: px(s.width),
    }, tag: el.tagName.toLowerCase()};
  });
  for (const {el, s, tag} of plan) {
    const st = el.style;
    if (s.fontSize) st.fontSize = (s.fontSize * factor) + "px";
    if (String(s.lineHeight).endsWith("px")) st.lineHeight = (px(s.lineHeight) * factor) + "px";
    if (s.rowGap) st.rowGap = (s.rowGap * factor) + "px";
    if (s.columnGap) st.columnGap = (s.columnGap * factor) + "px";
    st.paddingTop = (s.paddingTop * factor) + "px";
    st.paddingBottom = (s.paddingBottom * factor) + "px";
    if (s.marginTop > 0) st.marginTop = (s.marginTop * factor) + "px";
    if (s.marginBottom > 0) st.marginBottom = (s.marginBottom * factor) + "px";
    if (tag === "svg" || tag === "img" || tag === "canvas") {
      st.height = (s.height * factor) + "px";
      st.width = (s.width * factor) + "px";
    }
  }
  return (""" + _MEASURE + r""")(slide);
}
"""


def fit(page) -> int:
    """Mazmun varaqqa sig'maguncha bosqichma-bosqich zichlaydi.

    Model ba'zan varaqqa sig'maydigan mazmun yozadi: pastki
    kartochkalar yoki oxirgi bandlar varaq chetidan chiqib, PowerPointda
    kesilib qoladi. Buni modelga qayta yozdirish ishonchsiz va
    qimmat — shuning uchun avval oraliqlar, keyin shrift kichraytiriladi.
    Sig'gan varaqqa tegilmaydi. Qaytaradi: qo'llangan bosqich (0-4).
    """
    try:
        for level in range(4):
            low = page.evaluate(_FIT_SCRIPT, level)
            if low <= SLIDE_H_PX - _FIT_MARGIN:
                if level:
                    log.info("Varaq sig'dirildi: %d-bosqich", level)
                return level
        # Mayda qadamlar: ilgari 0.9 ning 5 qadami (jami 59%) bor edi — mazmun
        # sig'ishi bilan ham shrift 12 pt gacha tushib, varaqning yarmi bo'sh
        # qolardi. Endi sig'ishi bilanoq to'xtaydi va 70% dan pastga tushmaydi.
        for step in range(1, _SHRINK_STEPS + 1):
            low = page.evaluate(_SHRINK_SCRIPT, _SHRINK_FACTOR)
            if low <= SLIDE_H_PX - _FIT_MARGIN:
                log.info("Varaq sig'dirildi: mazmun %d%% ga kichraytirildi",
                         round(100 - 100 * _SHRINK_FACTOR ** step))
                return 4
        log.warning("Varaq kichraytirilgandan keyin ham to'liq sig'madi")
        return 4
    except Exception as exc:
        log.warning("Varaqni sig'dirib bo'lmadi: %s", exc)
        return 0


@heavy_gate.guard("brauzer (surat)", heavy_gate.BROWSER_MB)
def shoot(html_slides: List[str], out_dir: str = "temp") -> List[str]:
    """Har HTML hujjatni to'liq PNG qilib saqlaydi.

    Tahrirlanadigan slayd asosiy yo'l; bu yerdagi surat ko'rish va
    tekshirish uchun kerak (do'kondagi namunalar ham shundan olinadi).
    """
    from playwright.sync_api import sync_playwright

    os.makedirs(out_dir, exist_ok=True)
    paths: List[str] = []

    with sync_playwright() as playwright:
        browser = _launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": SLIDE_W_PX, "height": SLIDE_H_PX},
                device_scale_factor=1,
            )
            try:
                page = context.new_page()
                for index, html in enumerate(html_slides, 1):
                    path = os.path.join(
                        out_dir, f"slide_{os.getpid()}_{index:02d}.png")
                    try:
                        page.set_content(html, wait_until=_WAIT_UNTIL,
                                         timeout=_TIMEOUT_MS)
                        soften_photos(page)
                        page.screenshot(path=path, type="png",
                                        clip={"x": 0, "y": 0,
                                              "width": SLIDE_W_PX,
                                              "height": SLIDE_H_PX})
                        paths.append(path)
                    except Exception as exc:
                        log.error("%d-slayd chizilmadi: %s", index, exc)
            finally:
                context.close()
        finally:
            browser.close()

    log.info("Slaydlar suratga olindi: %d/%d", len(paths), len(html_slides))
    return paths


def _save(presentation, out_dir: str, name: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    handle, out_path = tempfile.mkstemp(
        prefix=f"{name}_", suffix=".pptx", dir=out_dir)
    os.close(handle)
    presentation.save(out_path)
    return out_path


def build_pptx(image_paths: List[str], out_dir: str = "temp",
               name: str = "taqdimot") -> str:
    """PNG larni to'liq varaqni egallagan slaydlarga aylantiradi."""
    from . import pptx_build

    if not image_paths:
        raise RuntimeError("Birorta slayd suratga olinmadi")

    presentation = pptx_build.new_presentation()
    for path in image_paths:
        pptx_build.add_picture_slide(presentation, path)
    return _save(presentation, out_dir, name)


def _severity(problems: List[str]) -> int:
    """Joylashuv xatolarining og'irligi.

    Har xabar sonidan boshlanadi ("2 ta element ..."); soni yo'q
    xabar bitta hisoblanadi.
    """
    total = 0
    for item in problems:
        head = str(item).split(" ", 1)[0]
        total += int(head) if head.isdigit() else 1
    return total


@heavy_gate.guard("brauzer (taqdimot)", heavy_gate.BROWSER_MB)
def render(html_slides: List[str], out_dir: str = "temp",
           name: str = "taqdimot", repair=None, explain=None,
           collect: Optional[List[str]] = None,
           shots_dir: Optional[str] = None, native=None) -> str:
    """HTML → tahrirlanadigan PPTX.

    Har slayd brauzerda ochiladi, joylashuvi o'qiladi va PowerPointning
    haqiqiy matn qutilari, shakllari va jadvallariga aylanadi. Bir slayd
    o'qilmasa, o'sha slaydning o'zi surat bo'lib tushadi — qolganlari
    baribir tahrirlanadi.

    `repair(html, problems) -> html` berilsa, joylashuvi buzilgan slayd
    bir marta qayta chizdiriladi: AI HTML ni brauzersiz yozadi va
    ba'zan varaqdan chiqib ketadigan yoki matn ustiga matn qo'yadigan
    kod chiqaradi. Buni faqat brauzer ko'radi.

    `explain(html, area) -> html` berilsa, bir yoni bo'sh qolgan
    slaydning o'sha maydoniga diagrammani tushuntiruvchi matn
    qo'yiladi. Bunda slayd QAYTA CHIZILMAYDI — mavjud joylashuvga
    tegilmaydi, faqat bo'sh joy to'ldiriladi.

    `collect` berilsa, har slaydning YAKUNIY HTML i (tuzatish va izohdan
    keyingi) shu ro'yxatga tartib bilan qo'shiladi; `shots_dir` berilsa,
    har slaydning aynan shu ko'rinishi `shot_01.png` ... bo'lib saqlanadi
    (saytda ko'rib chiqish uchun: PPTX bilan bir xil ko'rinish).

    `native(presentation, html, indeks, jami) -> bool` berilsa (kam matnli taqdimot, `designer`), sahifa
    avval vektor dizaynerga beriladi: u slaydni o'zi chizsa (True), HTML o'qilmaydi va tuzatilmaydi.
    """
    from playwright.sync_api import sync_playwright

    from . import html_extract, pptx_build

    if not html_slides:
        raise RuntimeError("Slayd yo'q")

    os.makedirs(out_dir, exist_ok=True)
    presentation = pptx_build.new_presentation()
    temporary: List[str] = []
    editable = 0

    with sync_playwright() as playwright:
        browser = _launch(playwright)
        try:
            context = browser.new_context(
                viewport={"width": SLIDE_W_PX, "height": SLIDE_H_PX},
                device_scale_factor=1,
            )
            try:
                for index, html in enumerate(html_slides, 1):
                    page = None
                    final_html = html
                    if native is not None and _native(native, presentation, html, index, len(html_slides)):
                        editable += 1
                        if collect is not None:
                            collect.append(html)
                        if shots_dir:
                            try:
                                page = _open_page(context, html)
                                _shot(page, shots_dir, index)
                            except Exception as exc:
                                log.warning("%d-slayd surati olinmadi: %s", index, exc)
                            finally:
                                if page is not None:
                                    page.close()
                        continue
                    try:
                        page = _open_page(context, html)

                        # Bir yoni bo'sh qolgan bo'lsa, o'sha joyga
                        # diagramma izohi qo'yiladi. Slaydni qayta
                        # chizish shart emas: joylashuv to'g'ri, faqat
                        # bo'sh joy bor.
                        if explain is not None:
                            area = html_extract.gap_area(page)
                            if area:
                                log.info("%d-slayd: bo'sh yon (%d%%) izoh "
                                         "bilan to'ldiriladi", index,
                                         round(area["w"] * 100 / SLIDE_W_PX))
                                filled = explain(html, area)
                                if filled and filled != html:
                                    html = filled
                                    final_html = html
                                    page.close()
                                    page = _open_page(context, html)

                        if repair is not None:
                            problems = html_extract.check_layout(page)
                            if problems:
                                log.warning("%d-slayd joylashuvi: %s",
                                            index, "; ".join(problems))
                                fixed = repair(html, problems)
                                if fixed and fixed != html:
                                    page.close()
                                    page = _open_page(context, fixed)
                                    left = html_extract.check_layout(page)
                                    if _severity(left) >= _severity(problems):
                                        # Tuzatish yaxshilamadi — eskisi
                                        # qaytariladi. Muammo kamaymagan
                                        # bo'lsa qayta yozilgan slayd
                                        # faqat soddalashgan bo'ladi.
                                        page.close()
                                        page = _open_page(context, html)
                                    else:
                                        final_html = fixed
                                        log.info("%d-slayd tuzatildi", index)

                        if shots_dir:
                            _shot(page, shots_dir, index)
                        layout = html_extract.read_layout(page)
                        blocks = layout.get("blocks") or []
                        if not blocks:
                            raise RuntimeError("element topilmadi")
                        missing_text = html_extract.missing_key_text(page, layout)
                        if missing_text:
                            raise RuntimeError("matn bloklariga tushmagan sarlavha/bosh gap: "
                                               + "; ".join(missing_text))
                        html_extract.capture_images(
                            page, blocks, out_dir, index)
                        temporary.extend(
                            block["path"] for block in blocks
                            if block.get("path"))
                        pptx_build.add_slide(presentation, layout)
                        editable += 1
                    except Exception as exc:
                        log.warning("%d-slayd o'qilmadi (%s) — surat qilinadi",
                                    index, exc)
                        _picture_fallback(presentation, page, out_dir,
                                          index, temporary)
                    finally:
                        if collect is not None:
                            collect.append(final_html)
                        if page is not None:
                            try:
                                page.close()
                            except Exception:
                                pass
            finally:
                context.close()
        finally:
            browser.close()

    log.info("Taqdimot tayyor: %d/%d slayd tahrirlanadi",
             editable, len(html_slides))
    try:
        return _save(presentation, out_dir, name)
    finally:
        for path in temporary:
            try:
                os.remove(path)
            except OSError:
                pass


def _native(native, presentation, html: str, index: int, total: int) -> bool:
    try:
        return bool(native(presentation, html, index - 1, total))
    except Exception as exc:
        log.warning("%d-slayd vektor dizaynda chizilmadi: %s", index, exc)
        return False


def _shot(page, shots_dir: str, index: int) -> None:
    """Slaydning hozirgi ko'rinishini `shot_NN.png` qilib saqlaydi (xato bo'lsa jim)."""
    try:
        os.makedirs(shots_dir, exist_ok=True)
        page.screenshot(path=os.path.join(shots_dir, f"shot_{index:02d}.png"), type="png",
                        clip={"x": 0, "y": 0, "width": SLIDE_W_PX, "height": SLIDE_H_PX})
    except Exception as exc:
        log.warning("%d-slayd surati olinmadi: %s", index, exc)


def _picture_fallback(presentation, page, out_dir: str, index: int,
                      temporary: List[str]) -> None:
    """Slayd o'qilmasa — o'sha slaydning suratini qo'yadi."""
    if page is None:
        return
    path = os.path.join(out_dir, f"fallback_{os.getpid()}_{index:02d}.png")
    try:
        page.screenshot(path=path, type="png",
                        clip={"x": 0, "y": 0,
                              "width": SLIDE_W_PX, "height": SLIDE_H_PX})
        temporary.append(path)
        from . import pptx_build
        pptx_build.add_picture_slide(presentation, path)
    except Exception as exc:
        log.error("%d-slayd butunlay chiqmadi: %s", index, exc)
