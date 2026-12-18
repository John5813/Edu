import os

# Bot configuration - no default values for security
BOT_TOKEN = os.getenv("BOT_TOKEN")
TOGETHER_API_KEY = os.getenv("TOGETHER_API_KEY")
FAL_API_KEY = os.getenv("FAL_API_KEY")

# Telegram Stars conversion rate: 1 Star ≈ 165 so'm (bot developer receive rate)
STARS_RATE = 165

# Media generation prices (in so'm)
IMAGE_PRICE = 2000
IMAGE_EDIT_PRICE = 2000

# Legacy single-model video prices (kept for backward compat)
VIDEO_PRICES = {5: 5000, 10: 10000}

# Per-model video prices (in so'm) — always max duration:
# Grok Video:   $0.10/s × 10s = $1.00 → 12,500 som → charge 18,000
# Veo 3.1:      $0.15/s × 10s = $1.50 → 18,750 som → charge 26,000
# Kling v3 Pro: $0.14/s × 10s = $1.40 → 17,500 som → charge 24,000
VIDEO_MODEL_PRICES = {
    "grok":  18_000,
    "veo":   26_000,
    "kling": 24_000,
}
IMG2VIDEO_PRICE = 13_000
VID2VID_PRICE = 5000

def som_to_stars(price_som: int) -> int:
    """Convert som price to equivalent Telegram Stars (ceiling)"""
    import math
    return math.ceil(price_som / STARS_RATE)

# Validate required environment variables
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable is required")
# TOGETHER_API_KEY is optional - images won't be generated if not provided

# Admin configuration
class _AdminIds(list):
    """Markaziy adminlar ro'yxati, qo'shimcha botlar kontekstini hisobga oladi (`services/sub_bots.py`).

    Markaziy botda — oddiy ro'yxat. Qo'shimcha bot yangilanishida:
      * `x in ADMIN_IDS` — admin paneliga kira oladimi (markaziy adminlar + shu botning yangi adminlari);
      * `for a in ADMIN_IDS` — to'lov cheklari va admin xabarlari kimga ketadi (botning admin rejimi:
        asosiy / yangi / asosiy + yangi).
    """

    @staticmethod
    def _bot():
        import sys
        module = sys.modules.get("services.sub_bots")
        return module.current() if module is not None else None

    def __contains__(self, item) -> bool:
        record = self._bot()
        if record is not None and item in record.admins:
            return True
        return list.__contains__(self, item)

    def __iter__(self):
        record = self._bot()
        if record is None:
            return list.__iter__(self)
        return iter(record.receipt_admins(list.__iter__(self)))


ADMIN_IDS = _AdminIds(map(int, filter(None, os.getenv("ADMIN_IDS", "5304482470").split(",")))) if os.getenv("ADMIN_IDS") else _AdminIds([5304482470])

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///bot.db")

# Payment configuration
PAYMENT_CARD = os.getenv("PAYMENT_CARD", "9860160606136655")
PAYMENT_CARD_2 = os.getenv("PAYMENT_CARD_2", "9860160104562378")
PAYMENT_CARD_OWNER = os.getenv("PAYMENT_CARD_OWNER", "Moʻydinov Javlonbek")


def payment_card_groups():
    """To'lov kartalari egasi bo'yicha: [(kartalar ro'yxati, egasining ismi), ...].

    Qo'shimcha bot (`services/sub_bots.py`): `card_mode` "new" — faqat botning o'z kartasi,
    "mix" — markaziy kartalar + botning kartasi, "main" — markaziy `PAYMENT_CARD`, `PAYMENT_CARD_2`."""
    import sys
    module = sys.modules.get("services.sub_bots")
    record = module.current() if module is not None else None
    central = ([c for c in (PAYMENT_CARD, PAYMENT_CARD_2) if c], PAYMENT_CARD_OWNER)
    if record is None or not record.cards or record.card_mode not in ("new", "mix"):
        return [central]
    own = (list(record.cards), record.card_owner)
    return [own] if record.card_mode == "new" else [central, own]


def payment_cards():
    """Barcha to'lov kartalari va egasi: (kartalar ro'yxati, egasining ismi — bir nechta bo'lsa « / » bilan)."""
    groups = payment_card_groups()
    cards = [c for group, _ in groups for c in group]
    owners = list(dict.fromkeys(owner for _, owner in groups if owner))
    return cards, " / ".join(owners)

# Click (SHOP API, services/click_pay.py). Kalitlar Click kabinetidan (merchant.click.uz → Sozlamalar).
# Uchalasi (SERVICE_ID, MERCHANT_ID, SECRET_KEY) bo'lsa — Click tugmasi botda ham, saytda ham chiqadi.
# Kabinetdagi Prepare/Complete manzillari: https://<domen>/click/prepare va https://<domen>/click/complete.
CLICK_SERVICE_ID = os.getenv("CLICK_SERVICE_ID", "").strip()
CLICK_MERCHANT_ID = os.getenv("CLICK_MERCHANT_ID", "").strip()
CLICK_SECRET_KEY = os.getenv("CLICK_SECRET_KEY", "").strip()
# Faqat Merchant API uchun; to'lov havolasiga qo'yilmaydi (havolada bo'lsa Click «Поставщик не найден» deydi).
CLICK_MERCHANT_USER_ID = os.getenv("CLICK_MERCHANT_USER_ID", "").strip()
# To'lovdan keyin mijoz qaytadigan sahifa (bo'sh bo'lsa — bot: https://t.me/<bot>).
CLICK_RETURN_URL = os.getenv("CLICK_RETURN_URL", "").strip()
# Botdagi «Click orqali» tugmasidagi Click ikonkasi — maxsus emoji ID si (adminda: /emojiid + emoji).
# Telegram buni bot egasida Premium bo'lsa ko'rsatadi; rad etsa tugma ikonkasiz yuboriladi.
CLICK_EMOJI_ID = os.getenv("CLICK_EMOJI_ID", "").strip()

# Payme (Merchant API, services/payme_pay.py). Kalitlar Payme biznes kabinetidan (merchant.paycom.uz).
# Kabinetdagi «Адрес эндпоинта»: https://<domen>/payme ; hisob maydoni (account): order_id.
# PAYME_TEST=1 — sinov rejimi: test kaliti va test.paycom.uz («Песочница»dan o'tkazish uchun).
# Sinovdan o'tgach PAYME_TEST=0 qiling — shunda faqat haqiqiy kalit (PAYME_KEY) qabul qilinadi.
PAYME_MERCHANT_ID = os.getenv("PAYME_MERCHANT_ID", "").strip()
PAYME_KEY = os.getenv("PAYME_KEY", "").strip()
PAYME_TEST_KEY = os.getenv("PAYME_TEST_KEY", "").strip()
PAYME_TEST = os.getenv("PAYME_TEST", "0").lower() in {"1", "true", "yes"}
PAYME_ACCOUNT = os.getenv("PAYME_ACCOUNT", "order_id").strip() or "order_id"
# To'lovdan keyin mijoz qaytadigan sahifa (bo'sh bo'lsa — bot: https://t.me/<bot>).
PAYME_RETURN_URL = os.getenv("PAYME_RETURN_URL", "").strip()
# Fiskalizatsiya (chekni Payme chiqaradi): IKPU (MXIK) va qadoq kodi tasnif.soliq.uz dan.
# PAYME_IKPU bo'lsa — CheckPerformTransaction javobida chek ma'lumoti (`detail`) yuboriladi.
PAYME_IKPU = os.getenv("PAYME_IKPU", "").strip()
PAYME_PACKAGE_CODE = os.getenv("PAYME_PACKAGE_CODE", "").strip()
PAYME_VAT_PERCENT = int(os.getenv("PAYME_VAT_PERCENT", "0") or 0)        # QQS to'lovchisi bo'lmasa — 0
PAYME_ITEM_TITLE = os.getenv("PAYME_ITEM_TITLE", "").strip() or "Hisobni to'ldirish (xizmatlar uchun oldindan to'lov)"

# Uzum Bank Merchant API (services/uzum_pay.py). Uzum serveri <sayt>/uzum/webhook/{check,create,confirm,reverse,status}
# manzillariga Basic Auth (UZUM_LOGIN:UZUM_PASSWORD) bilan so'rov yuboradi. Login, parol va ServiceId'ni
# sinov uchun o'zimiz belgilaymiz; sinovdan keyin Uzum haqiqiy ServiceId beradi.
# Mijoz Uzum ilovasida xizmatni topib, hisob maydoniga Telegram ID'sini (UZUM_ACCOUNT="user_id") yozadi.
UZUM_SERVICE_ID = os.getenv("UZUM_SERVICE_ID", "").strip()
UZUM_LOGIN = os.getenv("UZUM_LOGIN", "").strip()
UZUM_PASSWORD = os.getenv("UZUM_PASSWORD", "").strip()
UZUM_ACCOUNT = os.getenv("UZUM_ACCOUNT", "user_id").strip() or "user_id"
# Saytdagi oferta va to'lov sahifalaridagi rekvizitlar (webapp/legal.py). Bo'sh qatori sahifada ko'rsatilmaydi.
LEGAL_NAME = os.getenv("LEGAL_NAME", "YTT «MO‘YDINOV JAVLONBEK JUMANAZAR O‘G‘LI»").strip()
LEGAL_STIR = os.getenv("LEGAL_STIR", "").strip()            # YTT uchun JShShIR (14 raqam), MChJ uchun STIR
LEGAL_REG = os.getenv("LEGAL_REG", "").strip()              # davlat ro'yxatidan o'tganlik: sana va raqam
LEGAL_ADDRESS = os.getenv("LEGAL_ADDRESS", "").strip()
LEGAL_PHONE = os.getenv("LEGAL_PHONE", "").strip()
LEGAL_EMAIL = os.getenv("LEGAL_EMAIL", "").strip()
LEGAL_BANK = os.getenv("LEGAL_BANK", "").strip()            # bank nomi, MFO va hisob raqami — bitta qatorda
LEGAL_DATE = os.getenv("LEGAL_DATE", "27.10.2026").strip()  # oferta kuchga kirgan sana
# UZUM_TEST=1 — sinov rejimi: /confirm qabul qilinadi, lekin balansga pul qo'shilmaydi.
UZUM_TEST = os.getenv("UZUM_TEST", "0").lower() in {"1", "true", "yes"}

# Chekni AI bilan avtomatik tekshirish (services/receipts).
# Mijoz adminga shu manzil orqali murojaat qiladi (eski chek, takroriy chek).
ADMIN_CONTACT = os.getenv("ADMIN_CONTACT", "@javlon58_02")
RECEIPT_AI = os.getenv("RECEIPT_AI", "1").lower() in {"1", "true", "yes"}       # 0 — avvalgidek qo'lda
RECEIPT_AUTO = os.getenv("RECEIPT_AUTO", "0").lower() in {"1", "true", "yes"}   # 0 — haqiqiy chek adminga tasdiqlash uchun (sukut); 1 — ishonchlilari avtomatik
RECEIPT_FULL_AUTO = os.getenv("RECEIPT_FULL_AUTO", "1").lower() in {"1", "true", "yes"}  # 1 — AI o'zi tasdiqlaydi yoki sabablari bilan rad etadi (admin paneldan ham o'chiriladi)
RECEIPT_MAX_AGE_MIN = int(os.getenv("RECEIPT_MAX_AGE_MIN", "45"))               # chek shuncha daqiqadan eski bo'lmasin
RECEIPT_AUTO_MAX = int(os.getenv("RECEIPT_AUTO_MAX", "100000"))                 # shundan katta summa — admin tasdig'i
RECEIPT_AUTO_MAX_NOID = int(os.getenv("RECEIPT_AUTO_MAX_NOID", "30000"))        # ID'siz chek uchun chegara

# Payment amounts with descriptions (for reference - actual values in keyboards.py)
PAYMENT_OPTIONS_REFERENCE = [
    (10000, "10,000 so'm"),
    (15000, "15,000 so'm"),
    (20000, "20,000 so'm"),
    (25000, "25,000 so'm")
]

# PDF to DOCX conversion prices (in som) based on page count
PDF_CONVERT_PRICES = {
    "1_30": 5000,
    "31_100": 10000,
    "101_plus": 20000,
}

# Book translation prices (in som) based on word count
BOOK_TRANSLATE_PRICES = {
    5000: 15_000,
    15000: 30_000,
    40000: 60_000,
    999999999: 100_000,
}

# ── Telegram fayl cheklovlari
#
# Oddiy Bot API bot'ga 20 MB dan katta faylni bermaydi va 50 MB dan katta
# fayl yuborishga ruxsat bermaydi. Serverda mahalliy Bot API server
# (telegram-bot-api) ishga tushirilsa, ikkala chegara 2000 MB ga ko'tariladi:
#   TELEGRAM_API_SERVER=http://127.0.0.1:8081
# Server Docker ichida bo'lsa va fayllari boshqa papkada ko'rinsa:
#   TELEGRAM_API_FILES_SERVER_DIR=/var/lib/telegram-bot-api
#   TELEGRAM_API_FILES_LOCAL_DIR=/srv/telegram-bot-api
TELEGRAM_API_SERVER = os.getenv("TELEGRAM_API_SERVER", "").strip().rstrip("/")
TELEGRAM_API_FILES_SERVER_DIR = os.getenv("TELEGRAM_API_FILES_SERVER_DIR", "").strip()
TELEGRAM_API_FILES_LOCAL_DIR = os.getenv("TELEGRAM_API_FILES_LOCAL_DIR", "").strip()
_MB = 1024 * 1024
TELEGRAM_DOWNLOAD_LIMIT = (2000 if TELEGRAM_API_SERVER else 20) * _MB
TELEGRAM_UPLOAD_LIMIT = (2000 if TELEGRAM_API_SERVER else 50) * _MB

# Kitob tarjimasi uchun eng katta fayl. Telegram orqali sig'magani sayt
# orqali yuklanadi (bot bir martalik havola beradi).
BOOK_MAX_UPLOAD_MB = int(os.getenv("BOOK_MAX_UPLOAD_MB", "150"))
# Kitob shu betlik qismlarga bo'lib tarjima qilinadi va har qism tayyor
# bo'lishi bilan yuboriladi. Qism xotiraga sig'masa, avtomatik kichrayadi.
BOOK_PART_PAGES = int(os.getenv("BOOK_PART_PAGES", "20"))

# Skaner qilingan kitob (betlar faqat rasm): ko'rish AI orqali matnga o'tkaziladi (OCR).
# Narx betiga; tannarx taxminan 8-40 so'm/bet (model va rasm hajmiga qarab), shuning uchun 100 so'm.
BOOK_OCR_PRICE_PER_PAGE = int(os.getenv("BOOK_OCR_PRICE_PER_PAGE", "100"))
BOOK_OCR_MIN_PRICE = int(os.getenv("BOOK_OCR_MIN_PRICE", "2000"))
BOOK_OCR_MAX_PAGES = int(os.getenv("BOOK_OCR_MAX_PAGES", "500"))


# Saytda Google bilan kirish (Google Cloud Console → APIs & Services → Credentials → OAuth client ID, "Web application").
# Ruxsat etilgan yo'naltirish manzili: https://<domen>/api/v1/auth/google/callback. Ikkalasi ham bo'sh bo'lsa tugma ko'rinmaydi.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

# Saytda taqdimotning bitta sahifasini AI ga qayta yozdirish narxi (har bir urinish uchun).
SLIDE_REWRITE_PRICE = int(os.getenv("SLIDE_REWRITE_PRICE", "900"))


def book_ocr_price(pages: int) -> int:
    """Skaner kitobni matnga o'tkazish narxi (500 so'mga yuqoriga yaxlitlanadi)."""
    raw = max(int(pages), 1) * BOOK_OCR_PRICE_PER_PAGE
    return max(BOOK_OCR_MIN_PRICE, -(-raw // 500) * 500)


# Katta PDF kitob tarjimasi uchun modellar zanjiri: birinchisi ishlamasa
# keyingisi. `BOOK_TRANSLATE_MODEL` muhit o'zgaruvchisi bilan boshqasini
# birinchi qo'yish mumkin. Gemini 2.5 Flash — sifat/narx bo'yicha eng mosi:
# 200 betlik kitob taxminan $0.5-1 turadi.
BOOK_TRANSLATE_MODELS = [
    "google/gemini-2.5-flash",
    "openai/gpt-4.1-mini",
]

# Article prices (in som)
# Maqola va tezis — qisqa ishlar, narxi arzon: 7-10 varoq 3 000 so'm
# (avval 10 000), qolgan zinapoyalar shu nisbatda (x0,3, 500 ga yaxlitlangan).
ARTICLE_PRICES = {
    "4_5": 1500,
    "5_7": 2000,
    "7_10": 3000,
}

# Dynamic pricing based on slide/page count (in som)
PRESENTATION_PRICES = {
    10: 5000,
    15: 7000,
    20: 10000
}

DOCUMENT_PRICES = {
    "10_15": 5000,
    "15_20": 7000,
    "20_25": 10000,
    "25_30": 12000,
    "tezis": 3000
}

# Course work prices (with chapters)
COURSE_WORK_PRICES = {
    "15_20_3": 10000,
    "20_25_3": 15000,
    "25_30_3": 20000,
    "30_35_3": 25000,
    # Kurs ishi qaysi hajmda bo'lmasin uch bobdan iborat: shunday
    # yoziladi. Katta hajmda bob qo'shilmaydi, har bobga qo'shimcha
    # kichik bo'lim qo'shiladi — aks holda bitta kichik bo'limga 1400
    # so'zdan tushib, matn suyulib ketardi.
    #
    # Narx zinapoyaning +5 000 ritmini davom ettiradi. Ilgari u varoq soniga
    # to'g'ri proporsional edi va varog'iga tushadigan narx hajm oshgani sari
    # ko'tarilib borardi (500 → 833) — ya'ni ko'p buyurtma qilgan mijoz
    # qimmatroq to'lardi. Endi aksincha: 40-50 da 600, 50-60 da 583 so'm.
    "40_50_3": 30000,
    "50_60_3": 35000,
}

# Diploma work prices (same structure as course work)
DIPLOMA_WORK_PRICES = {
    "15_20_2": 10000,
    "20_25_2": 15000,
    "25_30_3": 20000,
    "30_35_3": 25000
}

# Graduation qualifying work prices (bitiruv malakaviy ishi)
GRADUATION_WORK_PRICES = {
    "30_40_3": 35000,
    "40_50_3": 50000,
    "50_60_3": 65000,
    "60_70_3": 80000,
}

# Master's dissertation prices (Magistrlik dissertatsiyasi)
DISSERTATION_PRICES = {
    "60_70_3":  90000,
    "70_80_3":  110000,
    "80_90_4":  140000,
    "90_100_4": 170000,
}

# Loyiha ishi — hajmi bo'yicha ikki daraja
# Loyiha ishi hajmi. Ilgari ikkita variant bor edi ("standart" va
# "kengaytirilgan") va ular faqat bo'lim matnini cho'zardi — bo'limlar soniga
# ta'sir qilmasdi. Shu sababli "~15-20 bet" deb yozilgan tugma 40 varoqli
# hujjat berardi. Endi varoq soni haqiqiy chegara: unga qarab mijoz nechta
# mazmun bloki tanlay olishi ham, matn uzunligi ham belgilanadi
# (`services/project_work/layout.py`).
PROJECT_WORK_SIZES = {
    "10_15": {"pages": (10, 15), "price": 10_000},
    "15_20": {"pages": (15, 20), "price": 15_000},
    "20_25": {"pages": (20, 25), "price": 20_000},
    "25_30": {"pages": (25, 30), "price": 25_000},
    "30_40": {"pages": (30, 40), "price": 35_000},
}

# To'lovgacha yetib kelgan eski buyurtmalar holatida hali eski kalit turishi
# mumkin — ular yangi hajmga o'giriladi, aks holda KeyError bilan yiqilardi.
_LEGACY_SIZE_KEYS = {"standart": "15_20", "keng": "25_30"}


def project_work_size(key: str) -> dict:
    """Hajm kaliti bo'yicha varoq oralig'i va narxi."""
    key = _LEGACY_SIZE_KEYS.get(key, key)
    return PROJECT_WORK_SIZES.get(key, PROJECT_WORK_SIZES["15_20"])

# Extras prices (in so'm) added on top of base document price
EXTRAS_PRICES = {
    "formulas":   1000,
    "images":     2000,
    "scheme":     1000,
    "tables":     1000,
    "glossary":   1000,
    "statistics": 1000,
}

# AI configuration (OpenRouter)
# Support both Replit AI Integrations and a user-provided OpenRouter key.
AI_INTEGRATIONS_OPENROUTER_API_KEY = (
    os.getenv("AI_INTEGRATIONS_OPENROUTER_API_KEY")
    or os.getenv("OPENROUTER_API_KEY")
)
AI_INTEGRATIONS_OPENROUTER_BASE_URL = (
    os.getenv("AI_INTEGRATIONS_OPENROUTER_BASE_URL")
    or os.getenv("OPENROUTER_BASE_URL")
    or "https://openrouter.ai/api/v1"
)

MAX_TOKENS = 4000
TEMPERATURE = 0.7

# Available AI Models for OpenRouter (samarali modellar)
#
# Tartib muhim: ro'yxat admin panelda shu ketma-ketlikda ko'rinadi va
# birinchilari eng kuchli modellar. Narxlar taxminiy (OpenRouter'da vaqt
# o'tishi bilan o'zgaradi), shuning uchun "~" bilan yozilgan.
AI_MODELS = {
    "claude_sonnet_5": {
        "id": "anthropic/claude-sonnet-5",
        "name": "Claude Sonnet 5",
        "price": "~$3/1M",
        "description": "Eng kuchli — chuqur, tabiiy va ishonchli matn"
    },
    "claude_sonnet_45": {
        "id": "anthropic/claude-sonnet-4.5",
        "name": "Claude Sonnet 4.5",
        "price": "~$3/1M",
        "description": "Kuchli, uzun matnlarda barqaror"
    },
    "gpt_41": {
        "id": "openai/gpt-4.1",
        "name": "GPT-4.1",
        "price": "~$2/1M",
        "description": "OpenAI, ko'rsatmalarga qat'iy amal qiladi"
    },
    "gemini_25_pro": {
        "id": "google/gemini-2.5-pro",
        "name": "Gemini 2.5 Pro",
        "price": "~$1.25/1M",
        "description": "Google'ning kuchli modeli, arzonroq"
    },
    "gemini_3_flash": {
        "id": "google/gemini-3-flash-preview",
        "name": "Gemini 3 Flash",
        "price": "~$0.50/$3 1M",
        "description": "Google, 2.5 Flash'dan kuchliroq"
    },
    "kimi_k25": {
        "id": "moonshotai/kimi-k2.5",
        "name": "Kimi K2.5",
        "price": "~$0.50/$2.50 1M",
        "description": "Kuchli, uzun matnlarda yaxshi"
    },
    "gpt_5_mini": {
        "id": "openai/gpt-5-mini",
        "name": "GPT-5 Mini",
        "price": "~$0.25/$2 1M",
        "description": "OpenAI, Flash darajasida yoki kuchliroq"
    },
    "deepseek_v4_pro": {
        "id": "deepseek/deepseek-v4-pro",
        "name": "DeepSeek V4 Pro",
        "price": "~$0.44/$0.89 1M",
        "description": "Kuchli va arzon"
    },
    "gemini_25_flash": {
        "id": "google/gemini-2.5-flash",
        "name": "Gemini 2.5 Flash",
        "price": "$0.30/$2.50 1M",
        "description": "Tez va yuqori sifatli"
    },
    "gemini_25_flash_lite": {
        "id": "google/gemini-2.5-flash-lite",
        "name": "Gemini 2.5 Flash Lite",
        "price": "$0.10/1M",
        "description": "Eng tez, arzon"
    },
    "gemini_31_flash_lite": {
        "id": "google/gemini-3.1-flash-lite",
        "name": "Gemini 3.1 Flash Lite",
        "price": "~$0.25/$1.50 1M",
        "description": "Google, arzon va tez"
    },
    "deepseek_v41_flash": {
        "id": "deepseek/deepseek-v4.1-flash",
        "name": "DeepSeek V4.1 Flash",
        "price": "~$0.30/$1.20 1M",
        "description": "Arzon, Flash darajasida"
    },
    "gpt_54_nano": {
        "id": "openai/gpt-5.4-nano",
        "name": "GPT-5.4 Nano",
        "price": "~$0.20/$1.25 1M",
        "description": "OpenAI, arzon va tez"
    },
    "qwen38_flash": {
        "id": "qwen/qwen3.8-flash",
        "name": "Qwen 3.8 Flash",
        "price": "~$0.15/$0.47 1M",
        "description": "Juda arzon"
    },
    "deepseek_v4_flash": {
        "id": "deepseek/deepseek-v4-flash",
        "name": "DeepSeek V4 Flash",
        "price": "~$0.09/$0.18 1M",
        "description": "Eng arzonlaridan, sifatini sinab ko'ring"
    },
    "gpt_4o_mini": {
        "id": "openai/gpt-4o-mini",
        "name": "GPT-4o Mini",
        "price": "$0.15/1M",
        "description": "OpenAI, tez va aqlli"
    },
    "qwen3_14b": {
        "id": "qwen/qwen3-14b",
        "name": "Qwen3 14B",
        "price": "$0.06/1M",
        "description": "Eng arzon, yaxshi sifat"
    },
    "llama_33_70b": {
        "id": "meta-llama/llama-3.3-70b-instruct",
        "name": "Llama 3.3 70B",
        "price": "$0.10/1M",
        "description": "Open-source, kuchli"
    }
}

# Default AI model.
#
# Gemini Flash arzon, lekin u cheklovlarni ko'rganda eng kam ish qilishni
# tanlaydi: yetkazilgan taqdimotlarda "kamida 80 so'z" talab qilingan
# slaydlarda 34-38 so'z chiqqan va matnda markdown belgilar qolib ketgan.
# Model admin panelda tanlanadi; bu faqat admin hech narsa tanlamagan holat uchun.
# Claude modellari sukut ham, zaxira ham bo'lmaydi — faqat admin o'zi tanlasa ishlaydi.
DEFAULT_AI_MODEL = "gpt_41"

# Premium taqdimot uchun alohida tanlov. Admin uni tanlamagan bo'lsa — hujjatlar uchun
# tanlangan model (`Database.get_premium_ai_model`), bu qiymat faqat ikkalasi ham bo'lmasa.
PREMIUM_DEFAULT_AI_MODEL = DEFAULT_AI_MODEL

# Tanlangan model ishlamasa (hisobda yo'q, nomi o'zgargan, provayder javob
# bermayapti) shu ro'yxat bo'yicha keyingisiga o'tiladi. Oxirgisi — eski
# arzon model, ya'ni eng yomon holatda xizmat avvalgidek ishlaydi.
AI_MODEL_FALLBACKS = [
    "openai/gpt-4.1",
    "google/gemini-2.5-pro",
    "google/gemini-2.5-flash",
    "meta-llama/llama-3.3-70b-instruct",
]


# ── Rasm modellari (Together AI)
#
# Xizmatlar uchun alohida tanlanadi: hujjatlar (mustaqil ish, referat,
# kurs ishi va h.k.), oddiy taqdimot, zamonaviy taqdimot va 3D Anatomiya. Narx — bitta
# ~1 megapikselli rasm uchun taxminiy qiymat (Together narxlari o'zgarib
# turadi). Admin modelni tanlaganda u Together hisobidagi ro'yxatdan
# tekshiriladi; ishlab chiqarishda tanlangani ishlamasa
# IMAGE_MODEL_FALLBACKS bo'yicha keyingisiga o'tiladi.
#
# `steps` faqat uni qabul qiladigan modellarga yoziladi: FLUX.2-pro va
# boshqa "pro" modellar uni noma'lum parametr deb rad etadi, Schnell esa
# 4 dan ortig'ini rad etadi. Yozilmagan modelda sukut qiymati ishlaydi.
# `sizes` — model qabul qiladigan o'lchamlar (kenglik, balandlik) rasm nisbati bo'yicha: Gemini faqat o'z ro'yxatidagi
# o'lchamlarni oladi (1344x768 rad etildi, 1376x768 ishladi), Qwen 16:9 uchun o'z presetini (1664x928). Yozilmagan
# modelga o'lcham yuborilmaydi (sukut 1024x1024 — ilgarigidek). `negative` — `negative_prompt` ni qabul qiladi.
IMAGE_MODELS = {
    "flux2_pro": {
        "id": "black-forest-labs/FLUX.2-pro",
        "name": "FLUX.2 Pro",
        "price": "~$0.03",
        "description": "Eng aniq va realistik FLUX, hozirgi sukut",
    },
    "flux2_flex": {
        "id": "black-forest-labs/FLUX.2-flex",
        "name": "FLUX.2 Flex",
        "price": "~$0.03",
        "description": "FLUX.2 — mayda detallar va matnsiz kompozitsiyada yaxshi",
    },
    "flux2_dev": {
        "id": "black-forest-labs/FLUX.2-dev",
        "name": "FLUX.2 Dev",
        "price": "~$0.013",
        "description": "FLUX.2 ning arzonroq ochiq versiyasi",
    },
    "flux11_pro": {
        "id": "black-forest-labs/FLUX.1.1-pro",
        "name": "FLUX 1.1 Pro",
        "price": "~$0.04",
        "description": "Barqaror, yuqori sifatli fotosurat",
    },
    "flux1_kontext_max": {
        "id": "black-forest-labs/FLUX.1-kontext-max",
        "name": "FLUX Kontext Max",
        "price": "~$0.08",
        "description": "FLUX 1 oilasining eng kuchlisi, qimmat",
    },
    "flux1_kontext_pro": {
        "id": "black-forest-labs/FLUX.1-kontext-pro",
        "name": "FLUX Kontext Pro",
        "price": "~$0.04",
        "description": "Kuchli, kompozitsiyani yaxshi ushlaydi",
    },
    "flux1_krea_dev": {
        "id": "black-forest-labs/FLUX.1-krea-dev",
        "name": "FLUX Krea Dev",
        "price": "~$0.025",
        "description": "Tabiiy, \"AI ko'rinishisiz\" fotosurat uslubi",
    },
    "flux1_dev": {
        "id": "black-forest-labs/FLUX.1-dev",
        "name": "FLUX.1 Dev",
        "price": "~$0.025",
        "description": "O'rtacha sifat va narx",
    },
    "flux1_schnell": {
        "id": "black-forest-labs/FLUX.1-schnell",
        "name": "FLUX.1 Schnell",
        "price": "~$0.003",
        "description": "Juda arzon va tez, sifati oddiyroq",
        "steps": 4,
    },
    "imagen4_ultra": {
        "id": "google/imagen-4.0-ultra",
        "name": "Google Imagen 4 Ultra",
        "price": "~$0.06",
        "description": "Google'ning eng sifatli rasm modeli",
    },
    "imagen4": {
        "id": "google/imagen-4.0-preview",
        "name": "Google Imagen 4",
        "price": "~$0.04",
        "description": "Realistik, ranglari tabiiy",
    },
    "imagen4_fast": {
        "id": "google/imagen-4.0-fast",
        "name": "Google Imagen 4 Fast",
        "price": "~$0.02",
        "description": "Imagen 4 ning tez va arzon varianti",
    },
    "nano_banana2": {
        "id": "google/flash-image-3.1",
        "name": "Gemini 3.1 Flash Image (Nano Banana 2)",
        # $0.047 — 512×512 narxi; bot 1K (1376×768) so'raydi: Together hisobida ~$0.092 chiqdi.
        "price": "~$0.09",
        "description": "Ilmiy bilimga ega: ichki organlar, anatomiya, biologiya aniq chiziladi",
        "sizes": {"16:9": (1376, 768), "4:3": (1264, 848), "1:1": (1024, 1024)},
    },
    "nano_banana": {
        "id": "google/flash-image-2.5",
        "name": "Gemini 2.5 Flash Image (Nano Banana)",
        "price": "~$0.04",
        "description": "Mavzuni yaxshi tushunadi, infografikaga ham mos",
    },
    "seedream4": {
        "id": "ByteDance-Seed/Seedream-4.0",
        "name": "ByteDance Seedream 4.0",
        "price": "~$0.03",
        "description": "Kuchli, yuqori aniqlikdagi rasm",
    },
    "seedream3": {
        "id": "ByteDance-Seed/Seedream-3.0",
        "name": "ByteDance Seedream 3.0",
        "price": "~$0.018",
        "description": "Yaxshi sifat, arzonroq",
    },
    "ideogram3": {
        "id": "ideogram/ideogram-3.0",
        "name": "Ideogram 3.0",
        "price": "~$0.06",
        "description": "Dizaynli, plakat uslubidagi rasmlar",
    },
    "qwen_image": {
        "id": "Qwen/Qwen-Image",
        "name": "Qwen Image",
        "price": "~$0.011",
        "description": "Odam tanasi, harakat va anatomiyani to'g'ri chizadi; narxi o'lchamga (pikselga) qarab",
        # Together Qwen'ni PIKSEL bo'yicha oladi: ilgari 1664×928 / 1472×1104 so'ralib, bitta rasm ~$0.029 turardi
        # (hisobda $0.006 deb yozilgan edi). Kichik o'lchamda (sinovda) odam va anatomiya sifati deyarli tushmaydi.
        "sizes": {"16:9": (1024, 576), "4:3": (960, 720), "1:1": (768, 768)},
        # 10-dekabr Together hisobi: ~$0.029 rasm ÷ ~1.58 MP ≈ $0.0185 / megapiksel; eng kichik narx $0.0058.
        "usd_per_mp": 0.0185,
        "usd_min": 0.0058,
        "negative": True,
    },
    "hidream_full": {
        "id": "HiDream-ai/HiDream-I1-Full",
        "name": "HiDream I1 Full",
        "price": "~$0.009",
        "description": "Arzon va sifatli ochiq model",
    },
    "hidream_dev": {
        "id": "HiDream-ai/HiDream-I1-Dev",
        "name": "HiDream I1 Dev",
        "price": "~$0.005",
        "description": "Juda arzon, sifati o'rtacha",
    },
    "juggernaut_pro": {
        "id": "RunDiffusion/Juggernaut-pro-flux",
        "name": "Juggernaut Pro Flux",
        "price": "~$0.005",
        "description": "Arzon fotorealistik FLUX varianti",
    },
}

DEFAULT_IMAGE_MODEL = "juggernaut_pro"

# OpenRouter Images API narxlari: 2026-12-18 holatiga, provayder va o'lchamga qarab o'zgarishi mumkin.
OPENROUTER_IMAGE_MODELS = {
    "or_recraft_flash": {
        "id": "recraft/recraft-v4.1-flash-v2",
        "name": "Recraft V4.1 Flash V2",
        "price": "~$0.007/rasm",
        "description": "Arzon va tez rasm generatsiyasi",
    },
    "or_flux3_klein": {
        "id": "black-forest-labs/flux-3-image-klein",
        "name": "FLUX 3 Image Klein",
        "price": "~$0.009/rasm (1K)",
        "description": "Arzon 1K tasvirlar",
        "request_params": {"resolution": "1K"},
    },
    "or_gpt_image2": {
        "id": "openai/gpt-image-2",
        "name": "GPT Image 2",
        "price": "low: $5/$30 mln token",
        "description": "Arzon low sifati: kirish $5/M, rasm tokenlari $30/M; umumiy narx o'zgaradi",
        "request_params": {"quality": "low"},
    },
    "or_seedream_flash": {
        "id": "bytedance-seed/seedream-5-0-flash",
        "name": "Seedream 5.0 Flash",
        "price": "~$0.018/rasm",
        "description": "Tez va arzon Seedream tasvirlari",
    },
    "or_klein": {
        "id": "black-forest-labs/flux.2-klein-4b",
        "name": "FLUX.2 Klein 4B",
        "price": "dan $0.014/MP",
        "description": "Tez va arzon, narxi rasm maydoniga bog'liq",
    },
    "or_krea_turbo": {
        "id": "krea/krea-2-medium-turbo",
        "name": "Krea 2 Medium Turbo",
        "price": "~$0.015/rasm",
        "description": "Tez va arzon tasvirlar",
    },
    "or_qwen_turbo": {
        "id": "qwen/qwen-image-2.1-turbo",
        "name": "Qwen Image 2.1 Turbo",
        "price": "~$0.0184/rasm",
        "description": "Odamlar va murakkab sahnalar uchun",
    },
    "or_riverflow_fast": {
        "id": "sourceful/riverflow-v2.5-fast",
        "name": "Riverflow 2.5 Fast",
        "price": "~$0.019/rasm (1K)",
        "description": "Tez, matn va kompozitsiyani yaxshi ushlaydi",
    },
    "or_flux_pro": {
        "id": "black-forest-labs/flux.2-pro",
        "name": "FLUX.2 Pro",
        "price": "dan $0.03/MP",
        "description": "Sifatli realistik rasmlar; narx rasm maydoniga bog'liq",
    },
    "or_seedream_lite": {
        "id": "bytedance-seed/seedream-5-0-lite",
        "name": "Seedream 5.0 Lite",
        "price": "~$0.035/rasm",
        "description": "Yuqori aniqlikdagi tasvirlar",
    },
}
DEFAULT_OPENROUTER_IMAGE_MODEL = "or_klein"
OPENROUTER_IMAGE_FALLBACKS = ["or_klein", "or_krea_turbo"]

# ── Aqlli model tanlash (rasm mavzusiga qarab)
# Hujjat va taqdimot rasmlari 3 toifaga bo'linadi (toifani matn yozuvchi AI beradi, bermasa kalit so'zlardan):
#   general          — tarix, iqtisod, biznes, tabiat, binolar, buyumlar: xizmatning o'z modeli (sukut — Juggernaut,
#                      ~$0.0054);
#   human_action     — odamli va harakatli sahnalar (shifokor va bemor, sport, og'riq nuqtasi): Qwen Image kichik
#                      o'lchamda (16:9 — 1024×576, ~$0.011) — oyoq-qo'llarni birlashtirmaydi;
#   medical_anatomy  — yurak, miya, mushak, hujayra, DNK, to'qima: shu Qwen Image kichik o'lchamda. Gemini 3.1 Flash
#                      Image ($0.09 — 1K) avtomatik tanlanmaydi, admin xohlasa paneldan qo'lda tanlaydi.
# Admin paneldan har toifa modelini almashtirish va aqlli tanlashni o'chirish mumkin (bazada saqlanadi).
IMAGE_ROUTE_DEFAULTS = {
    "human_action": os.getenv("IMAGE_ROUTE_HUMAN_MODEL") or "Qwen/Qwen-Image",
    "medical_anatomy": os.getenv("IMAGE_ROUTE_ANATOMY_MODEL") or "Qwen/Qwen-Image",
}
# Odam/anatomiya modeli chiza olmasa — faqat shu zaxira (Juggernaut odam tanasini chalkashtiradi, qimmat FLUX.2 Pro
# ishlatilmaydi).
IMAGE_ROUTE_FALLBACKS = ["black-forest-labs/FLUX.2-dev"]

# Tibbiy mavzu (shifokor, bemor, anatomiya...) da arzon modellar tana tuzilishini buzadi (masalan, bemorning oyog'i
# shifokorning qo'liga ulanib qoladi). Shunda admin tanlagan model arzon bo'lsa, rasm undan BIR POG'ONA yuqori, o'rta
# darajadagi model bilan chiziladi (`MEDICAL_IMAGE_LADDER` — arzondan qimmatga): Juggernaut ($0.005) → FLUX.2 Dev
# ($0.015). FLUX.2 Pro ($0.03) va undan qimmatiga o'z-o'zidan o'tilmaydi — ilgari hamma tibbiy rasm FLUX.2 Pro'da
# chizilib, kuniga $15 dan ortiq ketardi. Qolgan mavzularda va 3D taqdimotlarda (o'z modellari) hech narsa o'zgarmaydi.
# `MEDICAL_IMAGE_MODEL` — zinapoya o'rniga aniq bitta model (bo'sh — zinapoyadan).
MEDICAL_IMAGE_MODEL = os.getenv("MEDICAL_IMAGE_MODEL") or ""
MEDICAL_IMAGE_LADDER = [
    "black-forest-labs/FLUX.2-dev",
    "ByteDance-Seed/Seedream-3.0",
    "google/imagen-4.0-fast",
    "black-forest-labs/FLUX.1-krea-dev",
]
MEDICAL_PRICE_CAP = float(os.getenv("MEDICAL_PRICE_CAP") or 0.03)   # $/rasm: shundan arzon modellargagina o'tiladi
MEDICAL_WEAK_IMAGE_MODELS = {
    "RunDiffusion/Juggernaut-pro-flux",
    "black-forest-labs/FLUX.1-schnell",
    "HiDream-ai/HiDream-I1-Dev",
    "HiDream-ai/HiDream-I1-Full",
    "Qwen/Qwen-Image",
}

# Tanlangan model ishlamasa shu tartibda keyingisi sinaladi.
# FLUX.1-schnell olib tashlandi: Together uni serverless'dan olib qo'ygan («Unable to access non-serverless model»,
# HTTP 400) — har rasmda behuda so'rov edi.
IMAGE_MODEL_FALLBACKS = [
    "black-forest-labs/FLUX.2-pro",
    "black-forest-labs/FLUX.1.1-pro",
]

# Taqdimot va hujjat rasmlari (klassik, zamonaviy, infografik; mustaqil ish va h.k.) uchun zaxira: arzonlari.
# Ilgari bu yerda ham FLUX.2 Pro ($0.03) va FLUX 1.1 Pro (~$0.04) turardi — asosiy model ishlamay qolsa hamma rasm
# 6-8 barobar qimmatga chizilardi. Yuqoridagi `IMAGE_MODEL_FALLBACKS` faqat 3D xizmatlar (3D Anatomiya) uchun qoladi.
PRESENTATION_IMAGE_FALLBACKS = [
    "black-forest-labs/FLUX.2-dev",
    "Qwen/Qwen-Image",
]

# File paths
DOCUMENTS_DIR = "generated_documents"
TEMP_DIR = "temp"

# Yopiq Telegram ombori (guruh yoki kanal): saytdagi tayyor fayllar va 3D ko'rish paketlari shu yerda turadi,
# bazada faqat file_id saqlanadi (services/web_archive.py). Bot o'sha chatda administrator bo'lishi shart.
# Nomi tarixiy (avval do'kon uchun ochilgan edi) — serverdagi .env o'zgarmasin deb shunday qoldirildi.
STORE_VAULT_CHAT_ID = os.getenv("STORE_VAULT_CHAT_ID", "")

# Ensure directories exist
os.makedirs(DOCUMENTS_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)
