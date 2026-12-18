import functools
import logging
import os
import re
import aiohttp
import asyncio
import base64
import binascii
import email.utils
import httpx
import time
import uuid
import random
from types import SimpleNamespace
from typing import Optional, Dict
from together import Together
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


def _retry_delay(error, attempt: int) -> float:
    """Rate-limit kutish sarlavhasini hurmat qilib, jitterli backoff qaytaradi."""
    delay = 2.0 * (2 ** attempt)
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    headers = {str(key).lower(): str(value).strip() for key, value in headers.items()}

    retry_after = headers.get("retry-after")
    if retry_after:
        try:
            delay = max(delay, float(retry_after))
        except ValueError:
            try:
                reset_at = email.utils.parsedate_to_datetime(retry_after)
                delay = max(delay, reset_at.timestamp() - time.time())
            except (TypeError, ValueError, OverflowError):
                pass

    reset = headers.get("x-ratelimit-reset")
    if reset:
        try:
            reset_at = float(reset)
            if reset_at > 1_000_000_000_000:
                reset_at /= 1000
            reset_delay = reset_at - time.time() if reset_at > 1_000_000_000 else reset_at
            if reset_delay > 0:
                delay = max(delay, reset_delay)
        except ValueError:
            pass

    return delay + random.uniform(0.2, 0.8)


# Bitta rasm so'rovi shundan oshsa — model javob bermadi deb keyingisiga o'tiladi (qayta urinilmaydi).
IMAGE_TIMEOUT = float(os.getenv("TOGETHER_IMAGE_TIMEOUT") or 75)
# Javob bermagan / ketma-ket yiqilgan model shuncha vaqt boshqa rasmlarda sinalmaydi.
_SLOW_TTL = 300.0
# Bitta rasmga (hamma modellar bilan birga) ajratilgan vaqt: oshsa rasm chizilmaydi — slayd internet fotosi yoki
# rasmsiz davom etadi, taqdimot kutib qolmaydi.
IMAGE_BUDGET = float(os.getenv("TOGETHER_IMAGE_BUDGET") or 180)

# 429 (cheklov) da bitta rasm uchun urinishlar soni; kutish 2→4→8→16 s (+ Reset sarlavhasi).
_RATE_LIMIT_ATTEMPTS = int(os.getenv("TOGETHER_RATE_LIMIT_ATTEMPTS", "6"))


# Tibbiy mavzu belgisi: prompt inglizcha, mavzu esa uz/ru/en bo'lishi mumkin.
_MEDICAL_RE = re.compile(
    r"(doctor|physician|surgeon|surgery|surgical|nurse|patient|hospital|clinic|medical|medicine|anatom|"
    r"x-ray|stethoscope|diagnos|dentist|dental|ultrasound|\bmri\b|health ?care|pharmac|syringe|physiotherap|"
    r"rehabilitat|skeleton|cardiolog|orthop|"
    r"tibbiy|shifokor|bemor|kasallik|davolash|jarroh|hamshira|salomatlik|kasalxona|"
    r"медицин|врач|пациент|больн|болезн|хирург|лечени|анатоми|здоровь)",
    re.IGNORECASE,
)

# Tibbiy rasmlarda model tanani buzmasligi uchun promptga qo'shiladi.
_ANATOMY_GUARD = (
    ", anatomically correct human bodies, natural proportions, each person has exactly two arms, two legs "
    "and two hands with five fingers, every body clearly separate with no merged, fused, extra or "
    "disconnected limbs"
)


_MEDICAL_PROMPT_RULE = (
    "7. Medical topic: never show screens, monitors, tablets or documents — they come out with fake text. For a "
    "disease or organ topic prefer the affected organ itself as an anatomy illustration, or a concrete patient scene "
    "that shows a symptom of THIS slide. NEVER show a doctor touching, holding or examining a patient's limb. At most "
    "two people, each with a clearly separate body, hands visible and natural.\n"
)


# Rasm promptini yozuvchi AI uchun toifa qoidalari (oddiy taqdimot JSON'i va zamonaviy taqdimot bloklarida).
IMAGE_CATEGORY_RULES = (
    "8. Also choose \"image_category\" for the picture:\n"
    "   - \"general\": history, economics, literature, geography, business, nature, ordinary portraits;\n"
    "   - \"human_action\": doctor and patient, hospital scenes, a patient or a baby lying in bed, a person showing "
    "where it hurts, sport exercises;\n"
    "   - \"medical_anatomy\": brain, heart and blood vessels, bones and joints, tendons, muscles, internal organs, "
    "surgery, biology structures and cells.\n"
    "   For \"human_action\": never write a vague sentence. Give the camera angle (medium shot, side-back view or "
    "eye-level shot) and the exact pose of each person or baby. If someone is lying, write: natural realistic "
    "photography, normal clothed body, clear separate limbs. If pain is shown, write e.g. \"placing his right hand "
    "specifically on his lower back to indicate pain\". Do not write the words x-ray, skeleton, translucent or organs "
    "for such scenes (the picture system already excludes them).\n"
    "   For \"medical_anatomy\": describe the organ or structure and the view precisely, no artistic or "
    "semi-transparent x-ray effect, and end with: scientific medical illustration, Netter anatomy atlas style, "
    "accurate human anatomy and organ placement, clean cross-section, isolated on clean white background, high "
    "clarity. No labels or text in the picture.\n"
    "   Examples in these rules only show the format: never copy their objects, poses or body parts — describe what "
    "THIS slide is about.\n"
)

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def parse_image_answer(answer: str) -> tuple:
    """AI javobidan (image_prompt, image_category). JSON bo'lmasa — matnning o'zi prompt, toifa promptdan."""
    import json

    text = (answer or "").strip()
    found = _JSON_OBJECT.search(text)
    if found:
        try:
            data = json.loads(found.group(0))
            prompt = str(data.get("image_prompt") or data.get("prompt") or "").strip()
            if prompt:
                return prompt, image_category(prompt, hint=str(data.get("image_category") or ""))
        except (ValueError, AttributeError):
            pass
    prompt = text.strip('"').strip("'").strip()
    return prompt, image_category(prompt)


def is_medical(*texts: str) -> bool:
    """Berilgan matnlardan (prompt, mavzu, slayd sarlavhasi) birortasi tibbiyotga oidmi."""
    return any(t and _MEDICAL_RE.search(t) for t in texts)


def image_price(model_id: str, aspect: str = "") -> Optional[float]:
    """Bitta rasm narxi ($). Piksel bo'yicha olinadigan model (`usd_per_mp`, masalan Qwen) — shu nisbatda
    so'raladigan o'lchamga qarab; qolganlari — `config.IMAGE_MODELS` dagi «~$0.03» yozuvidan. Ro'yxatda yo'q — None."""
    if model_id.startswith("openrouter:"):
        return None  # OpenRouter xarajati javobdagi usage.cost dan olinadi.
    info = _catalog_entry(model_id)
    if not info:
        return None
    per_mp = info.get("usd_per_mp")
    if per_mp:
        sizes = info.get("sizes") or {}
        w, h = sizes.get(aspect or "") or sizes.get("16:9") or (1024, 1024)
        return round(max(float(info.get("usd_min") or 0.0), float(per_mp) * w * h / 1e6), 5)
    found = re.search(r"\d+(?:\.\d+)?", info.get("price", ""))
    return float(found.group(0)) if found else None


def medical_step(chosen: str) -> str:
    """Admin modelidan bir pog'ona yuqori o'rta model: zinapoyada undan qimmat, lekin chegaradan arzon birinchisi."""
    from config import MEDICAL_IMAGE_LADDER, MEDICAL_IMAGE_MODEL, MEDICAL_PRICE_CAP

    if MEDICAL_IMAGE_MODEL:
        return MEDICAL_IMAGE_MODEL
    base = image_price(chosen) or 0.0
    for model in MEDICAL_IMAGE_LADDER:
        price = image_price(model)
        if price is not None and base < price < MEDICAL_PRICE_CAP:
            return model
    return ""


def medical_chain(chain: list, chosen: str = "") -> list:
    """Tibbiy rasm uchun model zanjiri. Admin tanlagan model arzon (tanani buzadigan) bo'lsa: avval undan bir pog'ona
    yuqori o'rta model, u chiza olmasa — admin modelining o'zi, keyin faqat arzon zaxiralar. FLUX.2 Pro va undan
    qimmat zaxiralar tibbiy rasmda ishlatilmaydi. Admin kuchli modelni o'zi tanlagan bo'lsa — zanjir o'zgarmaydi.

    `chosen` — admin tanlovi (bo'sh — zanjir boshi; ishlamay qolgan model zanjir oxiriga surilgan bo'lishi mumkin)."""
    from config import MEDICAL_PRICE_CAP, MEDICAL_WEAK_IMAGE_MODELS

    chosen = chosen or (chain[0] if chain else "")
    if not chain or chosen not in MEDICAL_WEAK_IMAGE_MODELS:
        return chain
    step = medical_step(chosen)
    cheap = [m for m in chain if m not in (step, chosen) and (image_price(m) or MEDICAL_PRICE_CAP) < MEDICAL_PRICE_CAP]
    return list(dict.fromkeys(m for m in [step, chosen, *cheap] if m))


# ── Aqlli model tanlash: rasm toifasi
IMAGE_CATEGORIES = ("general", "human_action", "medical_anatomy")
# Admin har toifa uchun alohida model tanlaydi (`image_model_<toifa>` sozlamasi).
ROUTE_TARGETS = ("human_action", "medical_anatomy")
# Toifa bo'yicha model faqat shu xizmatlarda almashtiriladi (3D xizmatlar o'z modellarida qoladi).
ROUTED_SERVICES = ("docs", "presentation", "premium")
# Taqdimot rasmlari (klassik — "presentation", zamonaviy va infografik — "premium"): yagona prompt qoidalari
# (`services/image_prompt_rules.py`). Hujjatlar ("docs") va 3D xizmatlar eski yo'lida.
DECK_SERVICES = ("presentation", "premium")

# Har doim anatomiya: ichki tuzilish, organ tizimlari, hujayra, jarrohlik.
_ANATOMY_STRONG = re.compile(
    r"(anatom|cross[- ]?section|internal organs?|organ systems?|skeleton|skeletal system|hemispher|cerebr|cortex|"
    r"neurons?\b|nervous system|spinal cord|ventric|aorta|coronary|circulatory system|digestive system|"
    r"respiratory system|urinary system|endocrine|lymphatic|muscular system|ligament|tendon|cartilage|vertebra|"
    r"(?:human|animal|plant|blood|nerve|stem|red|white|living|immune|bacterial) cells?\b|cell (?:structure|membrane|"
    r"division|nucleus|wall)|mitochond|chromosom|\bdna\b|histolog|embryo|fetus|organelle|"
    r"(?:muscle|connective|epithelial|nerve|bone|living|body|plant|adipose) tissue|"
    r"surgery|surgical|surgeon|operating (?:room|theat)|scalpel|medical illustration|netter|"
    r"anatomiya|hujayra|to'qima|jarroh|анатом|клетк|ткан|хирург|операци)", re.IGNORECASE)
# Organ nomi: sahnada odam bo'lmasa — anatomiya (odam og'riyotgan joyini ko'rsatsa — inson harakati).
_ANATOMY_WEAK = re.compile(
    r"(\bbrain|\bheart\b|\blungs?\b|\bliver\b|kidneys?|stomach|intestin|pancrea|spleen|bladder|\bbones?\b|skull|"
    r"\bspine\b|\bjoints?\b|muscles?\b|arter(?:y|ies)|\bveins?\b|blood vessels?|\borgans?\b|thyroid|retina|"
    r"miya\b|yurak|qon tomir|o'pka|jigar|buyrak|oshqozon|ichak|suyak|skelet|mushak|bo'g'im|"
    r"мозг|сердц|сосуд|л[её]гк|печен|почк|желуд|кишеч|кост|скелет|мышц|сустав)", re.IGNORECASE)
# Inson harakati: shifokor-bemor, kasalxona, yotgan bemor/chaqaloq, og'riq, sport mashqi.
_HUMAN_ACTION = re.compile(
    r"(doctor|physician|nurse|patient|hospital|clinic|\bward\b|bedside|lying|\bbed\b|newborn|infant|bab(?:y|ies)|"
    r"toddler|\bpain\b|hurts?\b|ach(?:e|ing)\b|injur|physiotherap|rehabilit|massage|exercis|workout|stretch|"
    r"\bgym\b|fitness|athlet|sport|yoga|jogging|squat|push-?ups?|"
    r"shifokor|bemor|hamshira|kasalxona|chaqaloq|go'dak|og'riq|mashq|sportchi|"
    r"врач|пациент|больн|медсестр|младен|ребён|боль\b|упражнен|спортсмен)", re.IGNORECASE)
# Organ nomi yolg'iz kelsa («heart of the city») anatomiya emas: tana/tibbiyot so'zi ham bo'lishi kerak.
_BODY_CONTEXT = re.compile(
    r"(human|body|anatom|organ|medical|biolog|physiolog|blood|structure|chamber|valve|lobe|vessel|"
    r"\bbones?\b|muscle|cardio|neuro|inside|interior view|cutaway)", re.IGNORECASE)
_PERSON = re.compile(r"\b(man|woman|men|women|person|people|boy|girl|child|children|kid|student|elderly|he|she|his|her)\b",
                     re.IGNORECASE)


def image_category(prompt: str, topic: str = "", hint: str = "") -> str:
    """Rasm toifasi. `hint` — matn yozgan AI bergan toifa (to'g'ri bo'lsa shu olinadi); bo'lmasa promptdan."""
    hint = (hint or "").strip().lower()
    if hint in IMAGE_CATEGORIES:
        return hint
    text = prompt or ""
    if _ANATOMY_STRONG.search(text):
        return "medical_anatomy"
    people = _HUMAN_ACTION.search(text) or _PERSON.search(text)
    if _ANATOMY_WEAK.search(text) and not people and (_BODY_CONTEXT.search(text) or is_medical(topic)):
        return "medical_anatomy"
    if _HUMAN_ACTION.search(text) or (people and is_medical(topic)):
        return "human_action"
    return "general"


# Inson harakati: tana tabiiy, kiyimli, oyoq-qo'llar ajralgan. «no X-ray» promptning o'zida yozilsa, model aksincha
# rentgen chizadi (sinovda Qwen shifokor ustiga skelet chizdi) — bunday so'zlar faqat negative_prompt ga yoziladi.
_HUMAN_STYLE = (", natural realistic documentary photography, normal clothed bodies with opaque everyday clothing and "
                "skin, each person with clearly separate arms and legs, true-to-life proportions")
# Jihozdan to'g'ri foydalanish qoidasi — FAQAT shu jihoz promptda bo'lsa qo'shiladi. Umumiy qoidaga jihoz nomi
# yozilsa, model uni har rasmga (shifokor qabuliga ham) chizib qo'yadi: himoya qoidasi rasm mazmuniga aylanmasin.
_EQUIPMENT_RULES = (
    (re.compile(r"treadmill", re.IGNORECASE), "each person on a treadmill walks forward facing its console"),
    (re.compile(r"(?:exercise|stationary|indoor) (?:bike|bicycle)|cycling machine|ergometer", re.IGNORECASE),
     "each cyclist sits on the saddle facing the handlebars, feet on the pedals"),
    (re.compile(r"wheelchair", re.IGNORECASE), "the person sits fully in the wheelchair facing forward"),
    (re.compile(r"crutch", re.IGNORECASE), "crutches held under the arms, used to walk forward"),
    (re.compile(r"walker|walking frame", re.IGNORECASE), "the person stands inside the walking frame facing forward"),
    (re.compile(r"\b(?:hospital )?bed\b|stretcher|bassinet|incubator", re.IGNORECASE),
     "the lying person rests fully on the mattress with the whole body supported"),
    (re.compile(r"dumbbell|barbell|kettlebell", re.IGNORECASE), "weights gripped firmly by their handles"),
)
_HUMAN_NEGATIVE = ("x-ray, skeleton, bones visible, translucent body, see-through skin, anatomy overlay, hologram, "
                   "internal organs, extra limbs, extra fingers, fused legs, merged bodies, text, letters, watermark")
# Anatomiya: ilmiy atlas uslubi; Gemini yozuv-belgilarni (xatolari bilan) qo'shib chizadi — aniq taqiqlanadi.
_ANATOMY_STYLE = (", scientific medical illustration, Netter anatomy atlas style, accurate human anatomy and organ "
                  "placement, clean cross-section, isolated on clean white background, high clarity, subject centered "
                  "and filling the frame, completely unlabeled: no text, no labels, no annotation lines, no captions")
_UNLABELED = "Unlabeled illustration with no letters, numerals, Roman numerals or labels anywhere in the image. "
_ANATOMY_NEGATIVE = "text, labels, letters, annotation lines, watermark, photograph of people, blurry"
# Rentgen haqidagi inkor iboralar (promptdan olinadi — ular negative_prompt da).
_XRAY_PHRASE = re.compile(
    r",?\s*\b(?:no|without|avoid)\s+(?:x-?ray|translucent|see-?through|transparent)[^,.;]*", re.IGNORECASE)
# Fotosurat uslubi so'zlari anatomiya chizmasiga to'g'ri kelmaydi.
_PHOTO_WORDS = re.compile(
    r",?\s*(?:realistic natural photograph|high quality photograph|documentary photo(?:graph)?|"
    r"professional photography|wide cinematic composition|soft natural light|natural light)\b", re.IGNORECASE)


def shape_prompt(prompt: str, category: str) -> tuple:
    """Toifaga mos prompt va negative_prompt: (prompt, negative)."""
    text = prompt or ""
    if category == "human_action":
        text = _XRAY_PHRASE.sub("", text)
        if "clearly separate" not in text.lower():
            text += _HUMAN_STYLE
        for pattern, rule in _EQUIPMENT_RULES:
            if pattern.search(text) and rule not in text:
                text += ", " + rule
        return text, _HUMAN_NEGATIVE
    if category == "medical_anatomy":
        text = _PHOTO_WORDS.sub("", text)
        if "netter" not in text.lower():
            text += _ANATOMY_STYLE
        # Gemini promptdagi «nerves III, IV» kabi nomlarni rasmga yozib qo'yadi — taqiq boshida ham turadi.
        return _UNLABELED + text, _ANATOMY_NEGATIVE
    return text, ""


async def routing_on() -> bool:
    """Aqlli model tanlash yoqilganmi (admin panel; sukut — yoqilgan)."""
    cached = _choice_cache.get("__routing__")
    if cached and cached[1] > time.monotonic():
        return cached[0]
    value = os.getenv("IMAGE_ROUTING") or ""
    try:
        from database.database import Database

        value = (await Database.get_bot_setting("image_routing")) or value
    except Exception as e:
        logger.warning(f"Image routing setting unavailable: {e}")
    on = value.strip().lower() not in ("0", "off", "no", "false")
    _choice_cache["__routing__"] = (on, time.monotonic() + _CHOICE_TTL)
    return on


async def routed_chain(target: str, category: str) -> list:
    """Toifa uchun model zanjiri. Odam/anatomiya: toifa modeli (sukut — Qwen kichik o'lchamda), keyin faqat
    `IMAGE_ROUTE_FALLBACKS` (FLUX.2 Dev). Juggernaut (odam tanasini chalkashtiradi) va qimmat FLUX.2 Pro bu zanjirda
    yo'q. Oddiy toifa — xizmatning o'z zanjiri."""
    from config import IMAGE_ROUTE_FALLBACKS

    if category not in ROUTE_TARGETS:
        return await image_model_chain(target)
    if await image_provider() == "openrouter":
        return await image_model_chain(category)
    first = await chosen_image_model(category)
    extra = ["Qwen/Qwen-Image"] if first != "Qwen/Qwen-Image" else []
    out = list(dict.fromkeys(m for m in [first, *extra, *IMAGE_ROUTE_FALLBACKS] if m))
    now = time.monotonic()
    alive = [m for m in out if _unavailable.get(m, 0) <= now]
    return alive + [m for m in out if m not in alive]


def _route_failed(model: str, category: str) -> None:
    """Toifa modeli chiza olmadi (zaxira bilan chizildi) — adminga kamdan-kam xabar."""
    try:
        from services import admin_alerts

        advice = ("OpenRouter hisobida balans va model ruxsatini tekshiring" if model.startswith("openrouter:")
                  else "Together hisobida model ochiqligini (Privacy → Passthrough models) tekshiring")
        admin_alerts.alert(
            f"image_route_{category}",
            f"ℹ️ Rasm: «{category}» toifasi modeli {model} ishlamadi, rasmlar zaxira model bilan "
            f"chizilyapti. {advice} yoki admin paneldan boshqa model tanlang.", cooldown=6 * 3600.0)
    except Exception:
        pass


class TogetherImageService:
    """Service for generating images using Together AI FLUX models"""

    # 429 kelganda HAMMA rasm so'rovlari shu vaqtgacha kutadi (monotonic); 429 da yangilanadi.
    _cooldown_until = 0.0
    
    def __init__(self):
        self.api_key = os.getenv("TOGETHER_API_KEY")
        # _call_model owns retries, so SDK-level retries would multiply requests and
        # obscure the rate-limit headers needed to schedule the next attempt.
        self._client = Together(api_key=self.api_key, max_retries=0) if self.api_key else None
        self._own_clients = {}             # qo'shimcha botlarning o'z Together kalitlari bilan mijozlar
        self.image_semaphore = asyncio.Semaphore(
            max(1, int(os.getenv("TOGETHER_IMAGE_CONCURRENCY", "2"))))
        # Aks holda parallel so'rov darhol yana urilib, o'zi ham 429 olardi (Together cheklovi oyna bo'yicha).
        self._cooldown_until = 0.0
        # Rasm modeli har xizmat uchun alohida tanlanadi (admin panel) —
        # qarang: `chosen_image_model`.
        
        self._ai_client = AsyncOpenAI(
            api_key=(os.environ.get("AI_INTEGRATIONS_OPENROUTER_API_KEY")
                     or os.environ.get("OPENROUTER_API_KEY") or "dummy-key"),
            base_url=(os.environ.get("AI_INTEGRATIONS_OPENROUTER_BASE_URL")
                      or os.environ.get("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1")
        )
        # GPT-4o - rasm promptlari uchun (kuchliroq versiya)
        self.ai_model = "openai/gpt-4o"
    
    @property
    def client(self):
        """Together mijozi; qo'shimcha bot o'z kaliti bilan yaratilgan bo'lsa — o'sha kalit bilan."""
        from services import sub_bots
        own = sub_bots.key("together")
        if not own:
            return self._client
        if own not in self._own_clients:
            self._own_clients[own] = Together(api_key=own, max_retries=0)
        return self._own_clients[own]

    @client.setter
    def client(self, value):
        self._client = value

    @property
    def ai_client(self):
        from services import sub_bots
        own = sub_bots.key("openrouter")
        return self._ai_client.with_options(api_key=own) if own else self._ai_client

    @ai_client.setter
    def ai_client(self, value):
        self._ai_client = value

    async def _generate_image_prompt(self, topic: str, slide_title: str) -> str:
        """Generate a context-aware English image prompt using topic + slide title."""
        return (await self.image_prompt_and_category(topic, slide_title))[0]

    async def image_prompt_and_category(self, topic: str, slide_title: str, style: str = "") -> tuple:
        """Slayd uchun inglizcha rasm prompti va rasm toifasi: (image_prompt, image_category).

        AI JSON qaytaradi: {"image_category": "general|human_action|medical_anatomy", "image_prompt": "..."}.
        JSON buzilsa — butun javob prompt, toifa esa promptdan aniqlanadi. Qoidalar zamonaviy taqdimotdagi
        `data-prompt` bilan bir xil (`image_prompt_rules.WRITER_RULES`); `style` — taqdimotning yagona uslubi
        (bo'sh — mavzudan)."""
        from services import image_prompt_rules as rules

        style = style or rules.deck_style(topic)
        try:
            prompt_request = (
                f"Write the English description of ONE picture for a presentation slide.\n\n"
                f"Presentation topic: \"{topic}\"\n"
                f"Slide section: \"{slide_title}\"\n\n"
                f"The picture must show what this slide section is about, inside the main topic. Never quote the "
                f"topic or any title and never use non-English words.\n\n"
                f"{rules.WRITER_RULES}\n"
                f"{rules.style_hint(style)}\n\n"
                f"{rules.CATEGORY_RULES}\n\n"
                f'Output ONLY JSON: {{"image_category": "...", "image_prompt": "..."}}'
            )

            response = await self.ai_client.chat.completions.create(
                model=self.ai_model,
                messages=[{"role": "user", "content": prompt_request}],
                max_tokens=200,
                temperature=0.7
            )

            generated_prompt, category = parse_image_answer(response.choices[0].message.content or "")
            logger.info(f"Image prompt generated ({category}): {generated_prompt}")
            return generated_prompt, category

        except Exception as e:
            logger.error(f"Error generating image prompt: {e}")
            # Mavzu so'zlari promptga qo'yilmaydi — model ularni yozuv qilib chizadi.
            return ("one person thinking quietly by a bright window in a calm modern room, "
                    "natural light, shallow depth of field"), "general"
    
    async def _render(self, prompt: str, target: str, stem: str, topic: str = "", aspect: str = "",
                      category: str = "") -> Optional[str]:
        """Promptni rasmga aylantiradi va fayl yo'lini qaytaradi.

        Avval `target` xizmati uchun tanlangan model, u ishlamasa zaxira
        modellar sinaladi — mijoz to'lagan ishda rasmsiz qolmaslik muhimroq.

        Har prompt shu yerda tozalanadi (hamma yo'l uchun bitta joy): taqiqlangan
        mavzu rad etiladi, yozuv so'rovlari, qo'shtirnoqdagi iboralar va kirill
        so'zlari olib tashlanadi, oxiriga "yozuvsiz" taqiqi qo'shiladi. Arzon
        modellar (Qwen Image) aks holda mavzu nomini buzuq harflar bilan chizadi.
        """
        deck = target in DECK_SERVICES      # klassik, zamonaviy, infografik taqdimot — yangi prompt qoidalari
        try:
            from utils.security import sanitize_image_prompt, strip_text_requests

            cleaned = sanitize_image_prompt(prompt)
            if cleaned is None:
                logger.warning("Image prompt rejected by sanitizer; skipping generation")
                return None
            prompt = strip_text_requests(cleaned, suffix=not deck)
        except Exception as _ex:
            logger.warning(f"Image prompt sanitizer unavailable: {_ex}")
        negative = ""
        if deck:
            # Bir taqdimot — bitta uslub (mavzudan), inkorlarsiz pozitiv prompt; taqiqlar faqat negative_prompt da.
            from services import image_prompt_rules as rules

            style = rules.deck_style(topic)
            prompt = rules.clean(prompt, style, topic)
            if await routing_on():
                category = image_category(prompt, topic, category)
                chain = await routed_chain(target, category)
            else:
                category = "general"
                chain = await image_model_chain(target)
                if is_medical(prompt, topic):
                    # Aqlli tanlash o'chiq: ilgarigidek bir pog'ona yuqori model; tana qoidalari pozitiv qo'shimchada.
                    chain = medical_chain(chain, await chosen_image_model(target))
                    prompt, negative = rules.finish(prompt, style, "human_action")
                    category = "medical"
            if category != "medical":
                prompt, negative = rules.finish(prompt, style, category)
            logger.info(f"Rasm toifasi: {category} ({target}) → {chain[0] if chain else '-'}")
        elif target in ROUTED_SERVICES and await routing_on():
            # Aqlli tanlash: toifaga qarab model (oddiy — xizmat modeli, odam/bemor — Qwen, anatomiya — Gemini).
            category = image_category(prompt, topic, category)
            prompt, negative = shape_prompt(prompt, category)
            chain = await routed_chain(target, category)
            logger.info(f"Rasm toifasi: {category} ({target}) → {chain[0] if chain else '-'}")
        else:
            category = "general"
            chain = await image_model_chain(target)
            if is_medical(prompt, topic):
                # Arzon model tibbiy rasmda tanani buzadi (oyoq qo'lga ulanadi) — bir pog'ona yuqori model + anatomiya cheklovi.
                prompt += _ANATOMY_GUARD
                chain = medical_chain(chain, await chosen_image_model(target))
        no_credit = []
        deadline = time.monotonic() + IMAGE_BUDGET
        now = time.monotonic()
        chain = [m for m in chain if _unavailable.get(m, 0) <= now] or chain   # sekin/yopiq modellar oxirida emas — chetda
        for model in chain:
            if time.monotonic() > deadline:
                logger.warning(f"Rasm {IMAGE_BUDGET:.0f} s ichida chizilmadi ({target}) — rasmsiz davom etiladi")
                break
            try:
                response = await self._call_model(prompt, model, aspect=aspect, negative=negative)
            except _NoCredits as err:
                no_credit.append(err)
                continue
            if response is None:
                continue
            path = await self._save_response(response, stem)
            if path:
                logger.info(f"Image generated with {model} ({target}, {category}): {path}")
                if model.startswith("openrouter:"):
                    _count_image(model, target, aspect, _response_cost(response))
                else:
                    _count_image(model, target, aspect)
                _report_credit_errors(no_credit, drawn=True)
                if category in ROUTE_TARGETS and chain and model != chain[0] \
                        and chain[0] not in {e.model for e in no_credit}:
                    # 402 (balans) haqida alohida xabar boradi — «Passthrough'ni tekshiring» degan xabar chalg'itadi.
                    _route_failed(chain[0], category)
                return path
            logger.error(f"No image data from {model}")
        _report_credit_errors(no_credit, drawn=False)
        return None

    async def generate_with_models(self, prompt: str, models: list, stem: str = "together_image",
                                   clean: bool = True) -> Optional[str]:
        """Berilgan modellar ro'yxati bilan chizadi (admin tanlovidan mustaqil xizmatlar uchun, masalan 3D Pro).

        `clean` — `_render` dagidek prompt tozalanadi (taqiqlangan mavzu, yozuv so'rovlari).
        """
        if clean:
            try:
                from utils.security import sanitize_image_prompt, strip_text_requests

                cleaned = sanitize_image_prompt(prompt, max_length=1200)
                if cleaned is None:
                    logger.warning("Image prompt rejected by sanitizer; skipping generation")
                    return None
                prompt = strip_text_requests(cleaned)
            except Exception as _ex:
                logger.warning(f"Image prompt sanitizer unavailable: {_ex}")
        now = time.monotonic()
        chain = [m for m in models if m and _unavailable.get(m, 0) <= now] or [m for m in models if m]
        no_credit = []
        deadline = time.monotonic() + IMAGE_BUDGET
        for model in chain:
            if time.monotonic() > deadline:
                logger.warning(f"Rasm {IMAGE_BUDGET:.0f} s ichida chizilmadi ({stem}) — rasmsiz davom etiladi")
                break
            try:
                response = await self._call_model(prompt, model)
            except _NoCredits as err:
                no_credit.append(err)
                continue
            if response is None:
                continue
            path = await self._save_response(response, stem)
            if path:
                logger.info(f"Image generated with {model} ({stem}): {path}")
                if model.startswith("openrouter:"):
                    _count_image(model, stem, cost=_response_cost(response))
                else:
                    _count_image(model, stem)
                _report_credit_errors(no_credit, drawn=True)
                return path
            logger.error(f"No image data from {model}")
        _report_credit_errors(no_credit, drawn=False)
        return None

    async def _call_model(self, prompt: str, model: str, aspect: str = "", negative: str = ""):
        """Bitta modelga so'rov. Vaqtinchalik xatoda (429/5xx) qayta uradi,
        boshqa xatoda None qaytaradi — shunda keyingi modelga o'tiladi.

        Har modelga o'z parametrlari: `steps` (qabul qiladiganiga), o'lcham (`sizes` — rasm nisbatiga mos),
        `negative_prompt` (qabul qiladiganiga)."""
        if model.startswith("openrouter:"):
            return await self._call_openrouter(prompt, model, aspect)
        if not self.client:
            logger.error("Together image API key is not configured")
            return None
        extra = _model_params(model, aspect, negative)

        # Wrap the SDK call with a hard timeout (Together can hang on transient
        # backend issues) and a small retry loop for 429/5xx-style errors.
        async def _call():
            return await asyncio.to_thread(
                functools.partial(
                    self.client.images.generate,
                    prompt=prompt,
                    model=model,
                    n=1,
                    **extra,
                )
            )

        attempt = 0
        limited = 0
        while True:
            try:
                async with self.image_semaphore:
                    wait = self._cooldown_until - time.monotonic()
                    if wait > 0:
                        await asyncio.sleep(wait)
                    return await asyncio.wait_for(_call(), timeout=IMAGE_TIMEOUT)
            except (asyncio.TimeoutError, Exception) as ex:
                if isinstance(ex, asyncio.TimeoutError):
                    # Model javob bermadi. Ilgari xuddi shu modelga yana 2 marta (har biri 60 s) urinilardi va bu
                    # har rasmda takrorlanardi: bitta rasm 3-6 daqiqa, taqdimot «aylanib qolardi». Endi darhol
                    # keyingi modelga o'tiladi, sekin model bir necha daqiqa chetlab o'tiladi.
                    logger.warning(f"Together image model {model}: {IMAGE_TIMEOUT:.0f} s da javob bermadi — "
                                   f"keyingi modelga o'tildi ({_SLOW_TTL / 60:.0f} daqiqa chetlab o'tiladi)")
                    _unavailable[model] = time.monotonic() + _SLOW_TTL
                    return None
                # Bo'sh xabarli xato (ilgari jurnalda «transient error (...): ;» bo'lib, sababi ko'rinmasdi).
                msg = (str(ex) or type(ex).__name__).lower()
                # Moderatsiya rad etgani (FLUX: "content_policy_violation", "NSFW") — qayta urish foydasiz:
                # xuddi shu prompt yana rad etiladi. Ilgari "moderation" so'zidagi "rate" uni "vaqtinchalik"
                # deb ko'rsatib, har rasmda ~70 soniya behuda kutilardi.
                if any(s in msg for s in ("content_policy", "moderation", "nsfw", "flagged")):
                    logger.warning(f"Together image model {model} rejected the prompt (moderation): {ex}")
                    return None
                if _out_of_credits(msg):
                    logger.error(f"Together: {model} balans/limit xatosi berdi: {ex}")
                    _unavailable[model] = time.monotonic() + _CREDIT_TTL
                    raise _NoCredits(model, ex)
                transient = any(
                    s in msg for s in ("429", "rate limit", "rate_limit", "too many", "timeout", "503", "502",
                                       "504", "temporar")
                )
                if not transient and any(k in extra for k in ("width", "negative_prompt")) and any(
                        s in msg for s in ("width", "height", "dimension", "negative", "unsupported", "parameter")):
                    # Parametr rad etildi (pul olinmaydi) — bir marta sukut parametrlari bilan.
                    logger.warning(f"Together image model {model} rejected params {sorted(extra)}: {str(ex)[:160]}")
                    extra = {k: v for k, v in extra.items() if k == "steps"}
                    continue
                if not transient:
                    logger.error(f"Together image model {model} failed: {ex}")
                    _mark_unavailable(model, msg)
                    return None
                rate_limited = any(s in msg for s in ("429", "rate limit", "rate_limit", "too many"))
                limited += rate_limited
                # Cheklov (429) vaqtinchalik va oynasi qisqa: unga ko'proq urinish beriladi, boshqa xatolarga — 3 ta.
                if attempt >= (_RATE_LIMIT_ATTEMPTS if rate_limited else 2) - 1:
                    logger.error(f"Together image model {model} kept failing: {type(ex).__name__}: {ex}")
                    _unavailable[model] = time.monotonic() + _SLOW_TTL
                    return None
                backoff = _retry_delay(ex, min(limited - 1 if rate_limited else attempt, 3))
                logger.warning(f"Together image transient error ({model}, attempt {attempt+1}): "
                               f"{type(ex).__name__}: {str(ex)[:120]}; retrying in {backoff:.1f}s")
                attempt += 1
                if rate_limited:
                    # Kutish keyingi urinish boshida (umumiy cooldown) — parallel so'rovlar ham shuni kutadi.
                    self._cooldown_until = max(self._cooldown_until, time.monotonic() + backoff)
                else:
                    await asyncio.sleep(backoff)

    async def _call_openrouter(self, prompt: str, model: str, aspect: str = "",
                               attempts: int = 2, mark_unavailable: bool = True):
        key = openrouter_image_key()
        if not key:
            logger.error("OpenRouter image API key is not configured")
            return None
        payload = {"model": model.removeprefix("openrouter:"), "prompt": prompt,
                   "response_format": "b64_json", "n": 1}
        payload.update(_catalog_entry(model).get("request_params", {}))
        if aspect in ("1:1", "4:3", "16:9"):
            payload["aspect_ratio"] = aspect
        url = "https://openrouter.ai/api/v1/images"
        for attempt in range(attempts):
            try:
                async with self.image_semaphore:
                    async with httpx.AsyncClient(timeout=IMAGE_TIMEOUT) as client:
                        response = await asyncio.wait_for(
                            client.post(url, headers={"Authorization": f"Bearer {key}"}, json=payload),
                            timeout=IMAGE_TIMEOUT)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    logger.error("OpenRouter image model %s returned an invalid response", model)
                    return None
                images = data.get("data")
                if not isinstance(images, list) or not images or not isinstance(images[0], dict):
                    logger.error("OpenRouter image model %s returned no image data", model)
                    return None
                item = images[0]
                image_url = item.get("url")
                image_data = item.get("b64_json")
                if not ((isinstance(image_url, str) and image_url) or
                        (isinstance(image_data, str) and image_data)):
                    logger.error("OpenRouter image model %s returned an empty image", model)
                    return None
                usage = data.get("usage")
                return SimpleNamespace(
                    data=[SimpleNamespace(url=image_url if isinstance(image_url, str) else None,
                                          b64_json=image_data if isinstance(image_data, str) else None)],
                    usage=usage if isinstance(usage, dict) else {},
                    normalize_png=True,
                )
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                logger.warning("OpenRouter image model %s failed: HTTP %s: %s",
                               model, status, exc.response.text[:300])
                if status in (401, 402, 403):
                    from services import admin_alerts
                    admin_alerts.alert("openrouter_image_auth",
                                       f"⚠️ OpenRouter rasm API xatosi: HTTP {status}. "
                                       "API kaliti, balans va model ruxsatini tekshiring.")
                if status not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                    if mark_unavailable:
                        if status in (429, 500, 502, 503, 504):
                            _unavailable[model] = time.monotonic() + _SLOW_TTL
                        else:
                            _mark_unavailable(model, f"HTTP {status}")
                    return None
                await asyncio.sleep(min(_retry_delay(exc, attempt), 10))
            except (httpx.RequestError, asyncio.TimeoutError, ValueError) as exc:
                logger.warning("OpenRouter image model %s request failed: %s", model, exc)
                if attempt == attempts - 1:
                    if mark_unavailable:
                        _unavailable[model] = time.monotonic() + _SLOW_TTL
                    return None
                await asyncio.sleep(1)
        return None

    async def _save_response(self, response, stem: str) -> Optional[str]:
        if not response.data:
            return None
        filename = f"{stem}_{uuid.uuid4().hex[:12]}.png"
        item = response.data[0]
        if getattr(item, "url", None):
            path = await self._download_image(item.url, filename)
            if path:
                if not getattr(response, "normalize_png", False):
                    return path
                path = await asyncio.to_thread(_normalize_image_png, path)
                if path:
                    return path
        if getattr(item, "b64_json", None):
            filepath = os.path.join("temp", filename)
            os.makedirs("temp", exist_ok=True)
            try:
                content = base64.b64decode(item.b64_json, validate=True)
            except (binascii.Error, ValueError) as exc:
                logger.error("Image response contains invalid base64: %s", exc)
                return None
            with open(filepath, "wb") as f:
                f.write(content)
            if getattr(response, "normalize_png", False):
                return await asyncio.to_thread(_normalize_image_png, filepath)
            return filepath
        return None

    async def generate_image(self, prompt: str, aspect_ratio: str = "16:9", steps: int = 4,
                             target: str = "docs", topic: str = "", category: str = "") -> Optional[str]:
        """Generate image using the Together AI model chosen for `target`.

        Args:
            prompt: English description of the image (detailed, high quality)
            aspect_ratio: Image aspect ratio (16:9 for slides, 21:9 for panoramic)
            steps: kept for compatibility; each model's own step count is used
            target: "docs", "presentation", "premium" or "med3d" — whose model to use
            category: "general", "human_action" yoki "medical_anatomy" (matn yozgan AI bergan); bo'sh — promptdan

        Returns:
            Path to downloaded image or None if failed
        """
        try:
            logger.info(f"Generating image ({target}) with prompt: {prompt[:100]}...")
            return await self._render(prompt, target, "together_image", topic=topic, aspect=aspect_ratio,
                                      category=category)

        except Exception as e:
            logger.error(f"Error generating image: {e}")
            return None
    
    async def generate_slide_image(self, topic: str, slide_title: str, language: str, text_overlay: str = None) -> Optional[str]:
        """Oddiy taqdimot slaydi uchun rasm (rasmda matn bo'lmaydi)."""
        prompt, category = await self.image_prompt_and_category(topic, slide_title)
        return await self.generate_image(prompt, aspect_ratio="16:9", target="presentation", topic=topic,
                                         category=category)
    
    async def generate_cover_image(self, topic: str, language: str) -> Optional[str]:
        """Oddiy taqdimot muqovasi uchun mavzuga mos rasm (rasmda matn yo'q).

        Ilgari promptga mavzu qo'shtirnoqda yozilib, "presentation cover"
        deyilardi — model mavzu nomini kitob muqovasiga buzuq harflar bilan
        chizardi. Endi mavzu AI orqali inglizcha manzaraga aylantiriladi.
        """
        prompt, category = await self.image_prompt_and_category(topic, topic)
        prompt += ", wide composition"
        return await self.generate_image(prompt, aspect_ratio="16:9", target="presentation", topic=topic,
                                         category=category)
    
    async def generate_panoramic_image(self, topic: str, slide_title: str, language: str) -> Optional[str]:
        """Oddiy taqdimotning keng (panorama) slaydi uchun rasm."""
        prompt, category = await self.image_prompt_and_category(topic, slide_title)
        return await self.generate_image(prompt, aspect_ratio="16:9", target="presentation", topic=topic,
                                         category=category)
    
    async def _download_image(self, image_url: str, filename: str) -> Optional[str]:
        """Download image from URL with timeout + small retry loop."""
        os.makedirs("temp", exist_ok=True)
        filepath = os.path.join("temp", filename)
        timeout = aiohttp.ClientTimeout(total=45, connect=10)
        for attempt in range(3):
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(image_url) as response:
                        if response.status == 200:
                            content = await response.read()
                            with open(filepath, "wb") as f:
                                f.write(content)
                            return filepath
                        logger.error(f"Image download HTTP {response.status} (attempt {attempt+1})")
                        if response.status < 500:
                            return None
            except (asyncio.TimeoutError, aiohttp.ClientError) as e:
                logger.warning(f"Image download error attempt {attempt+1}: {e}")
            except Exception as e:
                logger.error(f"Image download fatal: {e}")
                return None
            if attempt < 2:
                await asyncio.sleep(1.5 * (2 ** attempt))
        return None
    
    async def generate_flux_pro_image(
        self,
        topic: str,
        subsection_title: str,
        language: str = 'uz',
        image_type: str = 'infographic',
    ) -> tuple:
        """Hujjat (kurs ishi, referat va h.k.) uchun rasm — hujjatlar modeli bilan.

        Args:
            topic: Main course work topic
            subsection_title: Title of subsection
            language: Language (uz, ru, en)
            image_type: 'infographic' (technical diagrams, formulas, mechanisms)
                        or 'scene' (people applying the concepts)

        Returns:
            Tuple of (image_path, image_prompt) or (None, None) if failed
        """
        try:
            image_prompt = await self._generate_course_work_image_prompt(
                topic, subsection_title, language, image_type=image_type
            )

            logger.info(f"Generating {image_type} image for a document...")
            image_path = await self._render(image_prompt, "docs", f"course_work_{image_type}", topic=topic)
            if image_path:
                return image_path, image_prompt

            logger.error("No image data in Together AI response")
            return None, None

        except Exception as e:
            logger.error(f"Error generating course work {image_type} image: {e}")
            return None, None
    
    async def generate_infographic_prompt(
        self,
        topic: str,
        subsection_title: str,
        language: str = 'uz',
        image_type: str = 'infographic',
    ) -> str:
        """Generate a focused English image prompt for FLUX.2-pro.

        Ikkala tur ham REALISTIK fotosurat: infografika, vektor chizma yoki
        diagramma so'ralmaydi — diagrammalar hujjatga matplotlib bilan alohida
        qo'yiladi, rasm esa jonli suratdek ko'rinishi kerak.

        image_type='infographic': mavzuga oid real muhit/jihoz/obyekt fotosurati
            (odamsiz) — dokumental kadr.
        image_type='scene': mavzu bilan ishlayotgan odamlar fotosurati.
        """
        if image_type == 'infographic':
            style_instruction = (
                f"TYPE: Realistic documentary photograph — objects and environment, no people.\n"
                f"- Photograph the real equipment, materials, workplace or objects used in "
                f"'{subsection_title}' within the field of '{topic}'\n"
                f"- Style: photorealistic DSLR photo, 50mm lens, natural light, shallow depth of field\n"
                f"- NOT an infographic, NOT a diagram, NOT a chart, NOT vector art, NOT a 3D render, "
                f"NOT an illustration — a real photograph only\n"
                f"- NO people, NO faces\n"
                f"- NO text, NO letters, NO numbers, NO labels, NO watermarks\n"
                f"- Authentic colours, real textures, professional composition"
            )
            fallback = (
                f"Realistic documentary photograph of the real equipment and workplace used in "
                f"'{subsection_title}' related to '{topic}', photorealistic DSLR photo, natural light, "
                f"no people, no text, no letters, no diagram, no infographic, high quality"
            )
        else:
            style_instruction = (
                f"TYPE: Realistic documentary photograph with people.\n"
                f"- Show professionals or students actively working with or applying the concepts of '{subsection_title}'\n"
                f"- Examples: scientists in a lab, economists at a market, engineers at a factory, "
                f"programmers at computers, doctors with patients — choose what fits the topic\n"
                f"- Style: photorealistic DSLR photo, natural light, candid and authentic\n"
                f"- NOT an illustration, NOT vector art, NOT a 3D render, NOT an infographic\n"
                f"- Scene must feel authentic and directly relevant to '{topic}'\n"
                f"- NO text, NO letters, NO watermarks, NO written formulas\n"
                f"- Bright, well-lit, professional environment"
            )
            fallback = (
                f"Realistic photograph of professionals working with '{subsection_title}' concepts related to '{topic}', "
                f"people in a professional environment, photorealistic DSLR photo, natural light, "
                f"no text, no watermarks, no illustration, high quality"
            )

        prompt_request = (
            f"You are an expert at writing image prompts for AI image generators.\n"
            f"Academic document topic: \"{topic}\"\n"
            f"Section title: \"{subsection_title}\"\n\n"
            f"Write a single English image prompt (50-70 words) for this specific image:\n\n"
            f"{style_instruction}\n\n"
            f"Output ONLY the English prompt. No explanations, no quotes."
        )

        try:
            response = await self.ai_client.chat.completions.create(
                model=self.ai_model,
                messages=[{"role": "user", "content": prompt_request}],
                max_tokens=150,
                temperature=0.7
            )
            generated_prompt = response.choices[0].message.content.strip()
            generated_prompt = generated_prompt.strip('"').strip("'")
            logger.info(f"{image_type} prompt for '{subsection_title}': {generated_prompt}")
            return generated_prompt
        except Exception as e:
            logger.error(f"Error generating {image_type} prompt: {e}")
            return fallback

    async def _generate_course_work_image_prompt(
        self,
        topic: str,
        subsection_title: str,
        language: str = 'uz',
        image_type: str = 'infographic',
    ) -> str:
        """Generate image prompt for course work (delegates to generate_infographic_prompt)."""
        return await self.generate_infographic_prompt(topic, subsection_title, language, image_type=image_type)
    
    async def generate_image_description(self, topic: str, subsection_title: str, language: str = 'uz', image_path: str = None) -> str:
        """Generate detailed description text by analyzing the actual generated image with vision AI"""
        try:
            # If we have an image path, use vision to analyze it
            if image_path and os.path.exists(image_path):
                return await self._analyze_image_with_vision(image_path, topic, subsection_title, language)
            
            # Fallback to text-based description
            if language == 'uz':
                prompt = f"""{topic} mavzusidagi {subsection_title} bo'limi uchun rasm tavsifini yozing.
6-8 ta gap yozing (120-150 so'z). Ilmiy uslubda, akademik til."""
            elif language == 'ru':
                prompt = f"""Напишите описание изображения для раздела "{subsection_title}" по теме "{topic}".
6-8 предложений (120-150 слов). Научный стиль."""
            else:
                prompt = f"""Write an image description for "{subsection_title}" on topic "{topic}".
6-8 sentences (120-150 words). Scientific style."""
            
            response = await self.ai_client.chat.completions.create(
                model=self.ai_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=300,
                temperature=0.7
            )
            
            description = response.choices[0].message.content.strip()
            
            # Remove last 2 sentences
            sentences = description.split('.')
            sentences = [s.strip() for s in sentences if s.strip()]
            if len(sentences) > 2:
                sentences = sentences[:-2]
            description = '. '.join(sentences) + '.'
            
            logger.info(f"Generated image description: {description[:50]}...")
            return description
            
        except Exception as e:
            logger.error(f"Error generating image description: {e}")
            if language == 'uz':
                return f"Ushbu rasmda {subsection_title} mavzusining asosiy elementlari ko'rsatilgan."
            elif language == 'ru':
                return f"На данном изображении представлены основные элементы темы {subsection_title}."
            else:
                return f"This image illustrates the main elements of {subsection_title}."
    
    async def _analyze_image_with_vision(self, image_path: str, topic: str, subsection_title: str, language: str) -> str:
        """Analyze actual image using vision AI and generate accurate description"""
        try:
            import base64
            
            # Read and encode the image
            with open(image_path, "rb") as img_file:
                image_data = base64.b64encode(img_file.read()).decode('utf-8')
            
            # Determine image type
            if image_path.endswith('.png'):
                mime_type = "image/png"
            else:
                mime_type = "image/jpeg"
            
            # Create vision prompt based on language
            if language == 'uz':
                vision_prompt = f"""Ushbu rasmni ko'rib chiqing va "{topic}" mavzusi bo'yicha tavsif yozing.

Qoidalar:
1. 6-8 ta gap yozing (120-150 so'z)
2. Rasmda ANIQ nima tasvirlanganini yozing
3. Ko'rgan narsalaringizni batafsil tavsiflang
4. Ilmiy uslubda, akademik til
5. Faqat tavsif matnini yozing

"Ushbu rasmda..." bilan boshlang."""
            elif language == 'ru':
                vision_prompt = f"""Проанализируйте это изображение и напишите описание по теме "{topic}".

Правила:
1. 6-8 предложений (120-150 слов)
2. Опишите ТОЧНО что изображено на картинке
3. Подробно опишите все что видите
4. Научный стиль, академический язык
5. Только текст описания

Начните с "На данном изображении..."."""
            else:
                vision_prompt = f"""Analyze this image and write a description for the topic "{topic}".

Rules:
1. 6-8 sentences (120-150 words)
2. Describe EXACTLY what is shown in the image
3. Describe everything you see in detail
4. Scientific style, academic language
5. Only description text

Start with "This image shows..."."""
            
            # Use vision-capable model (GPT-4o mini has vision)
            response = await self.ai_client.chat.completions.create(
                model="openai/gpt-4o-mini",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": vision_prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_data}"}}
                    ]
                }],
                max_tokens=400,
                temperature=0.7
            )
            
            description = response.choices[0].message.content.strip()
            
            # Remove last 2 sentences
            sentences = description.split('.')
            sentences = [s.strip() for s in sentences if s.strip()]
            if len(sentences) > 2:
                sentences = sentences[:-2]
            description = '. '.join(sentences) + '.'
            
            logger.info(f"Vision analysis completed for image: {image_path[:30]}...")
            return description
            
        except Exception as e:
            logger.error(f"Error in vision analysis: {e}")
            # Fallback to basic description
            if language == 'uz':
                return f"Ushbu rasmda {subsection_title} mavzusining asosiy elementlari ko'rsatilgan."
            elif language == 'ru':
                return f"На данном изображении представлены основные элементы темы {subsection_title}."
            else:
                return f"This image illustrates the main elements of {subsection_title}."


# ── Har xizmat uchun tanlangan rasm modeli
#
# Tanlov bazada saqlanadi (admin panel), bu yerda qisqa muddat eslab
# qolinadi: har rasm uchun bazaga borilmasin, lekin admin almashtirgach
# bir daqiqa ichida hamma jarayonga yetib borsin.
IMAGE_TARGETS = ("docs", "presentation", "premium")
_CHOICE_TTL = 60.0
_choice_cache: Dict[str, tuple] = {}
# Hisobda ochiq bo'lmagan / nomi o'zgargan model har rasmda qayta
# sinalmasin — bir muddat chetlab o'tiladi.
_UNAVAILABLE_TTL = 600.0
_unavailable: Dict[str, float] = {}


_IMAGE_SERVICE = {"docs": "Hujjatlar", "presentation": "Oddiy taqdimot", "premium": "Zamonaviy taqdimot",
                  "med3d": "3D Anatomiya", "pro3d": "3D Pro"}


def _response_cost(response) -> Optional[float]:
    cost = getattr(response, "usage", {}).get("cost")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
        return float(cost)
    logger.warning("OpenRouter image response did not include a valid usage.cost")
    return None


def _normalize_image_png(path: str) -> Optional[str]:
    """OpenRouter JPEG/WebP rasmlarini fayl kengaytmasiga mos PNG ga o'tkazadi."""
    import io
    from PIL import Image

    try:
        with Image.open(path) as image:
            image.load()
            if image.format != "PNG":
                converted = io.BytesIO()
                png_image = image if image.mode in ("1", "L", "LA", "P", "RGB", "RGBA", "I", "I;16") \
                    else image.convert("RGB")
                png_image.save(converted, format="PNG")
                with open(path, "wb") as output:
                    output.write(converted.getvalue())
        return path
    except (OSError, ValueError, SyntaxError) as exc:
        logger.error("OpenRouter image could not be converted to PNG: %s", exc)
        try:
            os.remove(path)
        except OSError as cleanup_error:
            logger.warning("Could not remove invalid image %s: %s", path, cleanup_error)
        return None


def _count_image(model: str, source: str = "", aspect: str = "", cost: Optional[float] = None) -> None:
    """AI nazorati: chizilgan rasm, uni chizgan model, xizmat (`source` — maqsad yoki fayl nomi boshi) va narxi
    (o'lchamga qarab, mikrodollarda — kunlik $ hisobi shundan)."""
    try:
        from services import ai_usage

        key = source.split("_")[0] if source else ""
        ai_usage.record("image", model, service=ai_usage.current() or _IMAGE_SERVICE.get(source)
                        or _IMAGE_SERVICE.get(key) or "Boshqa")
        ai_usage.record("photo", ai_usage.PHOTO_AI)
        price = cost if cost is not None else image_price(model, aspect)
        if price is not None and price > 0:
            ai_usage.record("cost", model, count=int(round(price * ai_usage.MICRO)))
    except Exception:
        pass


def _catalog_entry(model_id: str) -> dict:
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS

    is_openrouter = (model_id or "").startswith("openrouter:")
    catalog = OPENROUTER_IMAGE_MODELS if is_openrouter else IMAGE_MODELS
    raw_id = model_id.removeprefix("openrouter:") if is_openrouter else model_id
    for info in catalog.values():
        if info["id"].lower() == (raw_id or "").lower():
            return info
    return {}


def _model_steps(model_id: str) -> Optional[int]:
    """Faqat `steps` ni qabul qiladigan modellarga qiymat qaytaradi."""
    steps = _catalog_entry(model_id).get("steps")
    if steps:
        return int(steps)
    if "schnell" in (model_id or "").lower():
        return 4
    return None


def _model_params(model_id: str, aspect: str = "", negative: str = "") -> dict:
    """Modelga mos so'rov parametrlari: steps, o'lcham (rasm nisbatiga), negative_prompt."""
    params = {}
    steps = _model_steps(model_id)
    if steps:
        params["steps"] = steps
    info = _catalog_entry(model_id)
    size = (info.get("sizes") or {}).get(aspect or "") if aspect else None
    if size:
        params["width"], params["height"] = int(size[0]), int(size[1])
    if negative and info.get("negative"):
        params["negative_prompt"] = negative
    return params


_NO_CREDITS = ("402", "payment required", "insufficient", "credit", "balance", "quota",
               "billing", "spend limit", "out of funds")
# Bitta modelga 402 («shu model uchun ijobiy balans kerak») butun hisob tugaganini bildirmaydi: boshqa modellar
# ishlayveradi. Shu model bir muddat chetlab o'tiladi (har rasmda qayta sinalib vaqt va xabar ketmasin).
_CREDIT_TTL = 1800.0


class _NoCredits(Exception):
    """Model 402 qaytardi (balans/limit)."""

    def __init__(self, model: str, error):
        super().__init__(str(error))
        self.model, self.error = model, error


def _out_of_credits(message: str) -> bool:
    return any(s in message for s in _NO_CREDITS)


def _report_credit_errors(errors: list, drawn: bool) -> None:
    """Adminga xabar — faqat rost bo'lganda.

    Rasm zaxira model bilan chizilgan bo'lsa (`drawn`) — faqat shu model(lar) hisobda yopiq ekani haqida, kamdan-kam
    (6 soatda bir marta) va tinch matn bilan. Hech bir model chizolmagan bo'lsa — hisob/limit haqiqatan tugagan
    (30 daqiqada bir marta, shoshilinch).
    """
    if not errors:
        return
    try:
        from services import admin_alerts

        models = ", ".join(sorted({e.model for e in errors}))
        reason = str(errors[0].error)[:300]
        if drawn:
            admin_alerts.alert(
                "together_model_402",
                "ℹ️ Together AI: ba'zi rasm modellari 402 (balans/ruxsat) qaytarmoqda, rasmlar zaxira model bilan "
                f"chizilyapti — ish to'xtamagan.\nModellar: {models}\nSabab: {reason}\n"
                + ("Together balansi tugagan yoki to'lov hali yangilanmagan (to'lovdan keyin 5 daqiqagacha). Bu model "
                   f"{_CREDIT_TTL / 60:.0f} daqiqadan keyin o'zi qayta sinaladi (bot qayta ishga tushsa — darhol)."
                   if "credit limit" in reason.lower() or "add credits" in reason.lower() else
                   "Bu model hisobingizda ochiq emas (yoki shu model uchun ijobiy balans kerak). Admin paneldan "
                   "boshqa modelni tanlang yoki Together hisobini (kalit shu hisobnikimi) tekshiring."),
                cooldown=6 * 3600.0)
        else:
            admin_alerts.alert(
                "together_credits",
                "⚠️ Together AI: hech bir model rasm chiza olmadi — balans/limit tugagan ko'rinadi.\n"
                f"Modellar: {models}\nSabab: {reason}\n"
                "Together hisobini to'ldiring. Shu orada rasmlar internetdan (Brave) olinadi.")
    except Exception:
        pass


def _mark_unavailable(model_id: str, message: str) -> None:
    if any(s in message for s in ("model", "not found", "404", "not available",
                                  "unavailable", "access", "permission")):
        _unavailable[model_id] = time.monotonic() + _UNAVAILABLE_TTL


def _env_default(target: str) -> str:
    from config import IMAGE_MODELS, DEFAULT_IMAGE_MODEL

    if target == "med3d" and os.getenv("MED3D_TOGETHER_IMAGE_MODEL"):
        return os.environ["MED3D_TOGETHER_IMAGE_MODEL"]
    if target in ROUTE_TARGETS:
        from config import IMAGE_ROUTE_DEFAULTS
        return IMAGE_ROUTE_DEFAULTS[target]
    if target == "premium" and os.getenv("PREMIUM_TOGETHER_IMAGE_MODEL"):
        return os.environ["PREMIUM_TOGETHER_IMAGE_MODEL"]
    return os.getenv("TOGETHER_IMAGE_MODEL") or IMAGE_MODELS[DEFAULT_IMAGE_MODEL]["id"]


def openrouter_image_key() -> str:
    from services import sub_bots
    return (sub_bots.key("openrouter") or os.getenv("AI_INTEGRATIONS_OPENROUTER_API_KEY")
            or os.getenv("OPENROUTER_API_KEY") or "")


async def image_provider() -> str:
    cached = _choice_cache.get("__provider__")
    if cached and cached[1] > time.monotonic():
        return cached[0]
    from database.database import Database
    try:
        value = await Database.get_bot_setting("image_provider")
    except Exception as exc:
        logger.warning("Image provider setting unavailable: %s", exc)
        raise
    provider = value or "together"
    if provider not in ("together", "openrouter"):
        raise ValueError(f"Unknown image provider: {provider}")
    _choice_cache["__provider__"] = (provider, time.monotonic() + _CHOICE_TTL)
    return provider


async def probe_openrouter_image(model_id: str) -> bool:
    """Aynan shu model bilan bitta pullik rasm chizib, natijani tekshiradi."""
    import tempfile
    from PIL import Image

    model = "openrouter:" + model_id
    service = get_together_service()
    response = await service._call_openrouter(
        "A simple blue circle on a plain white background.", model, aspect="1:1",
        attempts=1, mark_unavailable=False)
    if response is None:
        return False
    _count_image(model, "admin_test", "1:1", _response_cost(response))
    try:
        with tempfile.TemporaryDirectory(prefix="image_probe_") as folder:
            path = await service._save_response(response, os.path.join(folder, "probe"))
            if not path:
                logger.warning("OpenRouter image probe returned no usable image: %s", model_id)
                return False
            with Image.open(path) as image:
                image.verify()
    except (OSError, ValueError, SyntaxError) as exc:
        logger.warning("OpenRouter image probe returned an invalid image (%s): %s", model_id, exc)
        return False
    return True


async def chosen_image_model(target: str) -> str:
    """`target` xizmati uchun tanlangan model ID'si (bazadan, keshlab)."""
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS, DEFAULT_OPENROUTER_IMAGE_MODEL

    provider = await image_provider()
    cache_key = f"openrouter:{target}" if provider == "openrouter" else target
    cached = _choice_cache.get(cache_key)
    if cached and cached[1] > time.monotonic():
        return cached[0]
    models = OPENROUTER_IMAGE_MODELS if provider == "openrouter" else IMAGE_MODELS
    model_id = ("openrouter:" + models[DEFAULT_OPENROUTER_IMAGE_MODEL]["id"]
                if provider == "openrouter" else _env_default(target))
    try:
        from database.database import Database

        key = await Database.get_image_model(f"openrouter_{target}" if provider == "openrouter" else target)
        if key in models:
            model_id = ("openrouter:" if provider == "openrouter" else "") + models[key]["id"]
    except Exception as e:
        logger.warning(f"Image model choice unavailable ({target}): {e}")
    _choice_cache[cache_key] = (model_id, time.monotonic() + _CHOICE_TTL)
    return model_id


def forget_image_model_choice(target: Optional[str] = None, model_id: Optional[str] = None) -> None:
    """Admin modelni almashtirgach keshni tozalaydi."""
    if target is None:
        _choice_cache.clear()
        _unavailable.clear()
    else:
        for key in (target, f"openrouter:{target}"):
            model = _choice_cache.pop(key, (None,))[0]
            _unavailable.pop(model, None)
        if model_id:
            _unavailable.pop(model_id, None)


async def image_model_chain(target: str) -> list:
    """Tanlangan model, keyin zaxiralar; yaqinda ishlamaganlar oxiriga."""
    from config import (IMAGE_MODEL_FALLBACKS, PRESENTATION_IMAGE_FALLBACKS,
                        OPENROUTER_IMAGE_FALLBACKS, OPENROUTER_IMAGE_MODELS)

    # Taqdimot va hujjatlar — arzon zaxiralar (FLUX.2 Dev, Qwen); 3D xizmatlar — o'z (eski) ro'yxati.
    if await image_provider() == "openrouter":
        fallbacks = ["openrouter:" + OPENROUTER_IMAGE_MODELS[k]["id"] for k in OPENROUTER_IMAGE_FALLBACKS]
    else:
        fallbacks = PRESENTATION_IMAGE_FALLBACKS if target in ROUTED_SERVICES else IMAGE_MODEL_FALLBACKS
    chain = []
    for model in [await chosen_image_model(target), *fallbacks]:
        if model and model not in chain:
            chain.append(model)
    now = time.monotonic()
    alive = [m for m in chain if _unavailable.get(m, 0) <= now]
    return alive + [m for m in chain if m not in alive]


def list_account_image_models() -> Optional[set]:
    """Together hisobida ochiq rasm modellari (ID'lar, kichik harfda).

    Ro'yxatni olib bo'lmasa None — shunda chaqiruvchi tekshiruvsiz davom
    etadi. Bu so'rov bepul: rasm chizilmaydi.
    """
    api_key = os.getenv("TOGETHER_API_KEY")
    if not api_key:
        return None
    try:
        models = Together(api_key=api_key).models.list()
    except Exception as e:
        logger.warning(f"Together model list unavailable: {e}")
        return None
    ids = set()
    for model in models:
        kind = str(getattr(model, "type", "") or "").lower()
        if not kind or "image" in kind:
            ids.add(str(getattr(model, "id", "")).lower())
    return ids


_together_service_instance: "TogetherImageService | None" = None


def get_together_service() -> "TogetherImageService":
    """Return the shared TogetherImageService singleton."""
    global _together_service_instance
    if _together_service_instance is None:
        _together_service_instance = TogetherImageService()
        logger.info("TogetherImageService singleton created")
    return _together_service_instance


async def close_together_service() -> None:
    """Close the singleton's HTTP clients on bot shutdown."""
    global _together_service_instance
    if _together_service_instance is not None:
        try:
            await _together_service_instance.ai_client.close()
        except Exception:
            pass
        _together_service_instance = None
        logger.info("TogetherImageService singleton closed")
