from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from typing import List, Optional
from translations import get_text
from config import EXTRAS_PRICES

def _back_text(lang: str) -> str:
    if lang == "ru": return "🔙 Назад"
    if lang == "en": return "🔙 Back"
    return "🔙 Orqaga"

def get_back_inline_keyboard(lang: str, callback_data: str) -> InlineKeyboardMarkup:
    """Single back button inline keyboard for text-input prompts"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=_back_text(lang), callback_data=callback_data))
    return keyboard.as_markup()

def get_language_keyboard() -> InlineKeyboardMarkup:
    """Language selection keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🇺🇿 O'zbek", callback_data="lang_uz"))
    keyboard.add(InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru"))
    keyboard.add(InlineKeyboardButton(text="🇬🇧 English", callback_data="lang_en"))
    keyboard.add(InlineKeyboardButton(text="🇰🇿 Қазақша", callback_data="lang_kk"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_source_selection_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("📝 Mavzu asosida", "🌐 Kitob yoki sayt asosida"),
        "ru": ("📝 По теме", "🌐 На основе книги или сайта"),
        "en": ("📝 By topic", "🌐 Based on book or website"),
    }
    topic_label, book_label = labels.get(lang, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=topic_label, callback_data="doc_source_topic"))
    keyboard.add(InlineKeyboardButton(text=book_label, callback_data="doc_source_book"))
    keyboard.add(InlineKeyboardButton(text=_back_text(lang), callback_data="back_to_main"))
    keyboard.adjust(1)
    return keyboard.as_markup()

# O'zbekcha, yangi lotin alifbosida (services/uz_script.py: LATIN_NEW).
NEW_ALPHABET_BUTTON = "🇺🇿 Özbek (yangi alifbo)"


def get_doc_language_keyboard(lang: str = "uz", back_callback: str = "back_to_main",
                              new_alphabet: bool = True) -> InlineKeyboardMarkup:
    """Document language selection keyboard.

    `new_alphabet` — o'zbekcha yangi lotin alifbosi (ö, ğ, ş, ç) tugmasi: "doc_lang_uzn".
    """
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🇺🇿 O'zbek", callback_data="doc_lang_uz"))
    if new_alphabet:
        keyboard.add(InlineKeyboardButton(text=NEW_ALPHABET_BUTTON, callback_data="doc_lang_uzn"))
    keyboard.add(InlineKeyboardButton(text="🇷🇺 Русский", callback_data="doc_lang_ru"))
    keyboard.add(InlineKeyboardButton(text="🇬🇧 English", callback_data="doc_lang_en"))
    keyboard.add(InlineKeyboardButton(text="🇰🇿 Қазақша", callback_data="doc_lang_kk"))
    keyboard.add(InlineKeyboardButton(text=_back_text(lang), callback_data=back_callback))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_plan_slide_keyboard(language: str) -> InlineKeyboardMarkup:
    """Plan slide choice keyboard"""
    keyboard = InlineKeyboardBuilder()
    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✅ Ha", callback_data="plan_slide_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Yo'q", callback_data="plan_slide_no"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✅ Да", callback_data="plan_slide_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Нет", callback_data="plan_slide_no"))
    else:
        keyboard.add(InlineKeyboardButton(text="✅ Yes", callback_data="plan_slide_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ No", callback_data="plan_slide_no"))
    keyboard.adjust(2)
    return keyboard.as_markup()

def get_icon_choice_keyboard(language: str) -> InlineKeyboardMarkup:
    """Icon choice keyboard"""
    keyboard = InlineKeyboardBuilder()
    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✅ Ha, ikonka qo'shish", callback_data="icon_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Yo'q, ikonkasiz", callback_data="icon_no"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✅ Да, добавить иконки", callback_data="icon_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Нет, без иконок", callback_data="icon_no"))
    else:
        keyboard.add(InlineKeyboardButton(text="✅ Yes, add icons", callback_data="icon_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ No, without icons", callback_data="icon_no"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_settings_keyboard(language: str) -> InlineKeyboardMarkup:
    """Settings menu keyboard"""
    keyboard = InlineKeyboardBuilder()

    # Language change
    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="🌍 Tilni o'zgartirish", callback_data="change_language"))
        keyboard.add(InlineKeyboardButton(text="🎟 Promokod kiritish", callback_data="enter_promocode"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="🌍 Изменить язык", callback_data="change_language"))
        keyboard.add(InlineKeyboardButton(text="🎟 Ввести промокод", callback_data="enter_promocode"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="🌍 Change language", callback_data="change_language"))
        keyboard.add(InlineKeyboardButton(text="🎟 Enter promocode", callback_data="enter_promocode"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_article_page_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Article page count selection keyboard (narxlar config.ARTICLE_PRICES dan)"""
    from config import ARTICLE_PRICES

    keyboard = InlineKeyboardBuilder()
    word, currency = {"uz": ("varoq", "so'm"), "ru": ("страниц", "сум")}.get(language, ("pages", "som"))
    for key in ("4_5", "5_7", "7_10"):
        low, high = key.split("_")
        keyboard.add(InlineKeyboardButton(
            text=f"{low}-{high} {word} - {ARTICLE_PRICES[key]} {currency}",
            callback_data=f"art_pages_{key}"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_main_keyboard(language: str, presentation_enabled: bool = True, independent_work_enabled: bool = True, referat_enabled: bool = True, course_work_enabled: bool = True, tezis_enabled: bool = True, media_enabled: bool = True, diploma_work_enabled: bool = True, maqola_enabled: bool = True, pdf_convert_enabled: bool = True, book_translate_enabled: bool = True, mahsus_ishlanma_enabled: bool = True, project_work_enabled: bool = True) -> ReplyKeyboardMarkup:
    """Main reply keyboard with feature toggles"""
    from services import sub_bots
    ok = sub_bots.allowed          # cheklangan qo'shimcha botda faqat tanlangan imkoniyatlar ko'rinadi
    keyboard = ReplyKeyboardBuilder()

    if any(ok(key) for key in sub_bots.OTHER_KEYS + ["add_thanks"]):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.other_services")))

    if presentation_enabled and ok("presentation"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.presentation")))
    if presentation_enabled and ok("presentation_3d"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.presentation_3d")))
    if independent_work_enabled and ok("independent_work"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.independent_work")))
    if referat_enabled and ok("referat"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.referat")))
    if course_work_enabled and ok("course_work"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.course_work")))
    if project_work_enabled and ok("project_work"):
        keyboard.add(KeyboardButton(text=get_text(language, "main_menu.project_work")))
    # mahsus_ishlanma button temporarily hidden
    # if mahsus_ishlanma_enabled:
    #     keyboard.add(KeyboardButton(text=get_text(language, "main_menu.mahsus_ishlanma")))

    keyboard.adjust(1, 2)

    # Pastki qatorlar doim juft: xizmatlardan biri o'chirilsa ham «Namunalar» va «Narxlar» yonma-yon turadi.
    def button(key: str) -> KeyboardButton:
        return KeyboardButton(text=get_text(language, "main_menu." + key))

    def row(*keys):
        buttons = [button(key) for key in keys if ok(key)]
        if buttons:
            keyboard.row(*buttons)

    from services import site_mode
    if site_mode.active():
        # Sayt rejimi: botda to'lov yo'q — «Mening hisobim»/«To'lov qilish» o'rnida saytdagi kabinet.
        keyboard.row(KeyboardButton(text=get_text(language, "site_mode_cabinet_btn")),
                     *([button("samples")] if ok("samples") else []))
    else:
        row("my_account", "payment")
        row("samples", "prices")
    keyboard.row(button("help"), button("settings"))

    return keyboard.as_markup(resize_keyboard=True)


def get_other_services_keyboard(language: str, media_enabled: bool = True, pdf_convert_enabled: bool = True, book_translate_enabled: bool = True, diploma_work_enabled: bool = True, tezis_enabled: bool = True, maqola_enabled: bool = True, bitiruv_ishi_enabled: bool = True, dissertatsiya_enabled: bool = True, thanks_url: str = "") -> InlineKeyboardMarkup:
    """Other services submenu inline keyboard"""
    from services import sub_bots
    ok = sub_bots.allowed          # cheklangan qo'shimcha botda faqat tanlangan xizmatlar
    dissertatsiya_enabled = dissertatsiya_enabled and ok("dissertatsiya")
    bitiruv_ishi_enabled = bitiruv_ishi_enabled and ok("bitiruv_ishi")
    diploma_work_enabled = diploma_work_enabled and ok("diploma_work")
    tezis_enabled = tezis_enabled and ok("tezis")
    maqola_enabled = maqola_enabled and ok("maqola")
    pdf_convert_enabled = pdf_convert_enabled and ok("pdf_convert")
    thanks_url = thanks_url if ok("add_thanks") else ""
    keyboard = InlineKeyboardBuilder()

    if dissertatsiya_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.dissertatsiya"), callback_data="os:dissertatsiya"))
    if bitiruv_ishi_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.bitiruv_ishi"), callback_data="os:bitiruv_ishi"))
    if diploma_work_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.diploma_work"), callback_data="os:diploma_work"))
    if tezis_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.tezis"), callback_data="os:tezis"))
    if maqola_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.maqola"), callback_data="os:maqola"))
    if pdf_convert_enabled:
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.pdf_convert"), callback_data="os:pdf_convert"))
    for key in ("pptx_to_pdf", "edit_file", "test"):
        if ok(key):
            keyboard.add(InlineKeyboardButton(text=get_text(language, f"main_menu.{key}"), callback_data=f"os:{key}"))
    if thanks_url:      # «🎬 Personaj qo'shish» — bepul: mini ilova darhol ochiladi
        keyboard.add(InlineKeyboardButton(text=get_text(language, "main_menu.add_thanks"), web_app=WebAppInfo(url=thanks_url)))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="os:back"))

    keyboard.adjust(2)

    return keyboard.as_markup()


def get_project_source_keyboard(language: str, prefix: str = "pw",
                                back: str = "pw_cancel") -> InlineKeyboardMarkup:
    """Material qayerdan olinishi — AI o'zi, matn, fayl yoki sayt.

    `prefix` bilan boshqa xizmatlar ham shu tugmalardan foydalanadi:
    savol ham, javob shakllari ham bir xil, faqat callback nomi boshqa.
    """
    keyboard = InlineKeyboardBuilder()
    for key in ("ai", "text", "file", "url"):
        keyboard.add(InlineKeyboardButton(
            text=get_text(language, f"pw_source_{key}"),
            callback_data=f"{prefix}_source:{key}",
        ))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data=back))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_project_field_keyboard(language: str) -> InlineKeyboardMarkup:
    """Field of study — the client picks, so every institute is covered."""
    from services.project_work.specs import FIELDS, GENERIC_FIELD_KEY, GENERIC_LABEL

    keyboard = InlineKeyboardBuilder()
    for key, spec in FIELDS.items():
        keyboard.add(InlineKeyboardButton(text=spec.name(language), callback_data=f"pw_field:{key}"))
    keyboard.add(InlineKeyboardButton(
        text=GENERIC_LABEL.get(language, GENERIC_LABEL["uz"]),
        callback_data=f"pw_field:{GENERIC_FIELD_KEY}",
    ))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="pw_cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_project_blocks_keyboard(language: str, selected,
                                field_key: str = "") -> InlineKeyboardMarkup:
    """Which content blocks the work should contain — a real multi-select.

    The old question offered "tables" or "tables plus a scheme" while its own
    text admitted both variants carried the same tables, so the client was
    choosing nothing they could perceive.

    Sohaning o'z bo'limida hisob-kitob bo'lsa, umumiy hisob bloki ro'yxatga
    chiqmaydi: u baribir hujjatga qo'shilmaydi.
    """
    from services.project_work.specs import BLOCK_AUTO, available_blocks, block_label

    selected = set(selected or [])
    keyboard = InlineKeyboardBuilder()
    auto = BLOCK_AUTO in selected

    for key in available_blocks(field_key):
        mark = "☑️" if (key in selected and not auto) else "⬜️"
        keyboard.add(InlineKeyboardButton(
            text=f"{mark} {block_label(key, language)}",
            callback_data=f"pw_block:{key}",
        ))
    keyboard.add(InlineKeyboardButton(
        text=f"{'☑️' if auto else '⬜️'} 🤖 {block_label(BLOCK_AUTO, language)}",
        callback_data=f"pw_block:{BLOCK_AUTO}",
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "pw_blocks_done"), callback_data="pw_blocks_done"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="pw_cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_project_field_confirm_keyboard(language: str, field_key: str) -> InlineKeyboardMarkup:
    """Confirm the field the bot inferred from the topic, or pick another."""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "pw_field_confirm"), callback_data=f"pw_field:{field_key}"))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "pw_field_change"), callback_data="pw_field_change"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="pw_cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


# Hajm tugmasining yozuvi: "15-20 varoq · 15,000 so'm".
_PW_SIZE_LABEL = {
    "uz": "📄 {lo}-{hi} varoq · {price:,} so'm",
    "ru": "📄 {lo}-{hi} стр. · {price:,} сум",
    "en": "📄 {lo}-{hi} pages · {price:,} so'm",
}


def project_size_label(key: str, language: str) -> str:
    """Xulosa va tasdiq matnlarida ishlatiladigan qisqa nom."""
    from config import project_work_size

    lo, hi = project_work_size(key)["pages"]
    word = {"uz": "varoq", "ru": "стр.", "en": "pages"}.get(language, "varoq")
    return f"{lo}-{hi} {word}"


def get_project_size_keyboard(language: str) -> InlineKeyboardMarkup:
    """Loyiha ishining varoq soni — narx ham shunga bog'liq."""
    from config import PROJECT_WORK_SIZES

    template = _PW_SIZE_LABEL.get(language, _PW_SIZE_LABEL["uz"])
    keyboard = InlineKeyboardBuilder()
    for key, size in PROJECT_WORK_SIZES.items():
        lo, hi = size["pages"]
        keyboard.add(InlineKeyboardButton(
            text=template.format(lo=lo, hi=hi, price=size["price"]),
            callback_data=f"pw_size:{key}",
        ))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="pw_cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_project_skip_keyboard(language: str, callback: str) -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=get_text(language, "pw_skip"), callback_data=callback))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="pw_cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_ai_edit_confirm_keyboard(language: str) -> InlineKeyboardMarkup:
    """Accept the quote, restate the request, or drop the whole edit."""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=get_text(language, "ai_edit_confirm"), callback_data="ai_edit:confirm"))
    keyboard.add(InlineKeyboardButton(text=get_text(language, "ai_edit_retry"), callback_data="ai_edit:retry"))
    keyboard.add(InlineKeyboardButton(text=get_text(language, "ai_edit_cancel"), callback_data="ai_edit:cancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_test_question_count_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Keyboard for selecting test question count"""
    keyboard = InlineKeyboardBuilder()
    counts = [5, 10, 15, 20, 25, 30]
    for c in counts:
        keyboard.add(InlineKeyboardButton(text=str(c), callback_data=f"test_count_{c}"))
    keyboard.adjust(3)
    back_text = {"uz": "⬅️ Orqaga", "ru": "⬅️ Назад", "en": "⬅️ Back"}.get(language, "⬅️ Orqaga")
    keyboard.row(InlineKeyboardButton(text=back_text, callback_data="os:test_back"))
    return keyboard.as_markup()


def get_test_source_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Choose whether tests are generated from a topic or an uploaded file."""
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("🤖 AI orqali", "📎 Fayl orqali"),
        "ru": ("🤖 Через AI", "📎 Из файла"),
        "en": ("🤖 With AI", "📎 From a file"),
    }
    ai_label, file_label = labels.get(language, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=ai_label, callback_data="test_source_ai"))
    keyboard.add(InlineKeyboardButton(text=file_label, callback_data="test_source_file"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="os:back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_test_file_source_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Choose the supported uploaded-test mode or the future book mode."""
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("📝 Ichida faqat testlar bor fayl", "📚 Kitob asosida (tez orada)"),
        "ru": ("📝 Файл только с тестами", "📚 На основе книги (скоро)"),
        "en": ("📝 File containing only tests", "📚 Based on a book (soon)"),
    }
    tests_label, book_label = labels.get(language, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=tests_label, callback_data="test_file_tests"))
    keyboard.add(InlineKeyboardButton(text=book_label, callback_data="test_file_book"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="test_source_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_test_format_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Keyboard for selecting test output format"""
    keyboard = InlineKeyboardBuilder()
    if language == "ru":
        keyboard.add(InlineKeyboardButton(text="📄 Файл (DOCX)", callback_data="test_format_file"))
        keyboard.add(InlineKeyboardButton(text="📊 Опрос (Poll)", callback_data="test_format_poll"))
        keyboard.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="test_format_back"))
    elif language == "en":
        keyboard.add(InlineKeyboardButton(text="📄 File (DOCX)", callback_data="test_format_file"))
        keyboard.add(InlineKeyboardButton(text="📊 Poll", callback_data="test_format_poll"))
        keyboard.row(InlineKeyboardButton(text="⬅️ Back", callback_data="test_format_back"))
    else:
        keyboard.add(InlineKeyboardButton(text="📄 Fayl (DOCX)", callback_data="test_format_file"))
        keyboard.add(InlineKeyboardButton(text="📊 So'rovnoma", callback_data="test_format_poll"))
        keyboard.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="test_format_back"))
    keyboard.adjust(2)
    return keyboard.as_markup()


def get_test_confirm_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Confirm/cancel keyboard for test payment"""
    keyboard = InlineKeyboardBuilder()
    if language == "ru":
        keyboard.add(InlineKeyboardButton(text="✅ Подтвердить", callback_data="test_confirm"))
        keyboard.add(InlineKeyboardButton(text="❌ Отмена", callback_data="test_cancel"))
    elif language == "en":
        keyboard.add(InlineKeyboardButton(text="✅ Confirm", callback_data="test_confirm"))
        keyboard.add(InlineKeyboardButton(text="❌ Cancel", callback_data="test_cancel"))
    else:
        keyboard.add(InlineKeyboardButton(text="✅ Tasdiqlash", callback_data="test_confirm"))
        keyboard.add(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="test_cancel"))
    keyboard.adjust(2)
    return keyboard.as_markup()


def get_dissertation_page_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Master's dissertation page count selection keyboard (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="60-70 varoq (3 bob) - 90 000 so'm", callback_data="ds_pages_60_70_3"))
        keyboard.add(InlineKeyboardButton(text="70-80 varoq (3 bob) - 110 000 so'm", callback_data="ds_pages_70_80_3"))
        keyboard.add(InlineKeyboardButton(text="80-90 varoq (4 bob) - 140 000 so'm", callback_data="ds_pages_80_90_4"))
        keyboard.add(InlineKeyboardButton(text="90-100 varoq (4 bob) - 170 000 so'm", callback_data="ds_pages_90_100_4"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="60-70 стр (3 главы) - 90 000 сум", callback_data="ds_pages_60_70_3"))
        keyboard.add(InlineKeyboardButton(text="70-80 стр (3 главы) - 110 000 сум", callback_data="ds_pages_70_80_3"))
        keyboard.add(InlineKeyboardButton(text="80-90 стр (4 главы) - 140 000 сум", callback_data="ds_pages_80_90_4"))
        keyboard.add(InlineKeyboardButton(text="90-100 стр (4 главы) - 170 000 сум", callback_data="ds_pages_90_100_4"))
    else:
        keyboard.add(InlineKeyboardButton(text="60-70 pages (3 chapters) - 90 000 som", callback_data="ds_pages_60_70_3"))
        keyboard.add(InlineKeyboardButton(text="70-80 pages (3 chapters) - 110 000 som", callback_data="ds_pages_70_80_3"))
        keyboard.add(InlineKeyboardButton(text="80-90 pages (4 chapters) - 140 000 som", callback_data="ds_pages_80_90_4"))
        keyboard.add(InlineKeyboardButton(text="90-100 pages (4 chapters) - 170 000 som", callback_data="ds_pages_90_100_4"))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_plan_style_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Kurs ishi rejasining ikki usuli."""
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("📄 Oddiy reja — savollar (Kirish, 1-4 savol, Xulosa)",
               "📚 Murakkab reja — boblar (I, II, III bob va mavzular)"),
        "ru": ("📄 Простой план — вопросы (Введение, 1-4 вопрос, Заключение)",
               "📚 Сложный план — главы (I, II, III глава и подразделы)"),
        "en": ("📄 Simple plan — questions (Intro, 1-4 questions, Conclusion)",
               "📚 Detailed plan — chapters (I, II, III and subsections)"),
    }
    simple, complex_ = labels.get(lang, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=simple, callback_data="cw_style:oddiy"))
    keyboard.add(InlineKeyboardButton(text=complex_, callback_data="cw_style:murakkab"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_gw_outline_choice_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Auto vs manual outline choice keyboard for BMI (bitiruv malakaviy ishi)"""
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("🤖 Avtomatik (AI tuzsin)", "✏️ Qo'lda kirish"),
        "ru": ("🤖 Автоматически (AI составит)", "✏️ Ввести вручную"),
        "en": ("🤖 Automatic (AI will create)", "✏️ Enter manually"),
    }
    auto_lbl, manual_lbl = labels.get(lang, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=auto_lbl, callback_data="gw_outline_auto"))
    keyboard.add(InlineKeyboardButton(text=manual_lbl, callback_data="gw_outline_manual"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_plan_confirm_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Tahrirlangan rejani tasdiqlash yoki qaytadan yozish."""
    keyboard = InlineKeyboardBuilder()
    labels = {
        "uz": ("✅ Tasdiqlayman", "✏️ Qaytadan yozaman"),
        "ru": ("✅ Подтверждаю", "✏️ Напишу заново"),
        "en": ("✅ Confirm", "✏️ Rewrite"),
    }
    confirm_lbl, redo_lbl = labels.get(lang, labels["uz"])
    keyboard.add(InlineKeyboardButton(text=confirm_lbl, callback_data="plan_confirm"))
    keyboard.add(InlineKeyboardButton(text=redo_lbl, callback_data="plan_redo"))
    keyboard.adjust(1)
    return keyboard.as_markup()


_IW_PLAN_LABELS = {
    "uz": {"ai": "🤖 Rejani AI tuzib bersin", "confirm": "✅ Tasdiqlayman",
           "edit": "✏️ Tahrirlayman", "again": "🤖 AI yangi reja tuzsin"},
    "ru": {"ai": "🤖 Пусть план составит ИИ", "confirm": "✅ Подтверждаю",
           "edit": "✏️ Отредактирую", "again": "🤖 ИИ составит новый план"},
    "en": {"ai": "🤖 Let AI write the plan", "confirm": "✅ Confirm",
           "edit": "✏️ Edit", "again": "🤖 AI writes a new plan"},
}


def get_iw_plan_prompt_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Mustaqil ish rejasini yozish oynasi: AI tuzsin yoki orqaga."""
    labels = _IW_PLAN_LABELS.get(lang, _IW_PLAN_LABELS["uz"])
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=labels["ai"], callback_data="iw_plan_ai"))
    keyboard.add(InlineKeyboardButton(text=_back_text(lang), callback_data="iw_plan_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_iw_plan_confirm_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Tekshirilgan rejani tasdiqlash, tahrirlash yoki AI dan yangisini olish."""
    labels = _IW_PLAN_LABELS.get(lang, _IW_PLAN_LABELS["uz"])
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=labels["confirm"], callback_data="iw_plan_confirm"))
    keyboard.add(InlineKeyboardButton(text=labels["edit"], callback_data="iw_plan_edit"))
    keyboard.add(InlineKeyboardButton(text=labels["again"], callback_data="iw_plan_ai"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_graduation_work_page_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Graduation qualifying work page count selection keyboard (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="30-40 varoq (3 bob) - 35 000 so'm", callback_data="gw_pages_30_40_3"))
        keyboard.add(InlineKeyboardButton(text="40-50 varoq (3 bob) - 50 000 so'm", callback_data="gw_pages_40_50_3"))
        keyboard.add(InlineKeyboardButton(text="50-60 varoq (3 bob) - 65 000 so'm", callback_data="gw_pages_50_60_3"))
        keyboard.add(InlineKeyboardButton(text="60-70 varoq (3 bob) - 80 000 so'm", callback_data="gw_pages_60_70_3"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="30-40 стр (3 главы) - 35 000 сум", callback_data="gw_pages_30_40_3"))
        keyboard.add(InlineKeyboardButton(text="40-50 стр (3 главы) - 50 000 сум", callback_data="gw_pages_40_50_3"))
        keyboard.add(InlineKeyboardButton(text="50-60 стр (3 главы) - 65 000 сум", callback_data="gw_pages_50_60_3"))
        keyboard.add(InlineKeyboardButton(text="60-70 стр (3 главы) - 80 000 сум", callback_data="gw_pages_60_70_3"))
    else:
        keyboard.add(InlineKeyboardButton(text="30-40 pages (3 chapters) - 35 000 som", callback_data="gw_pages_30_40_3"))
        keyboard.add(InlineKeyboardButton(text="40-50 pages (3 chapters) - 50 000 som", callback_data="gw_pages_40_50_3"))
        keyboard.add(InlineKeyboardButton(text="50-60 pages (3 chapters) - 65 000 som", callback_data="gw_pages_50_60_3"))
        keyboard.add(InlineKeyboardButton(text="60-70 pages (3 chapters) - 80 000 som", callback_data="gw_pages_60_70_3"))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()



def get_post_translation_keyboard(language: str) -> InlineKeyboardMarkup:
    """Post-translation upsell keyboard for related book services"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_post_presentation"),
        callback_data="bt_post_presentation"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_post_referat"),
        callback_data="bt_post_referat"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_post_course_work"),
        callback_data="bt_post_course_work"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_post_article"),
        callback_data="bt_post_article"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_post_no_thanks"),
        callback_data="bt_post_no_thanks"
    ))
    keyboard.adjust(2, 2, 1)
    return keyboard.as_markup()


def get_book_translate_payment_keyboard(language: str, price_som: int, user_balance: int, back_callback: str = "bt_back_from_payment") -> InlineKeyboardMarkup:
    """Payment keyboard for book translation — balance or top-up, no invoice Stars path."""
    keyboard = InlineKeyboardBuilder()
    has_enough = user_balance >= price_som
    if language == "ru":
        if has_enough:
            balance_text = f"💰 С баланса · {user_balance:,} сум ✅"
        else:
            balance_text = f"💰 Баланс: {user_balance:,} сум ❌ недостаточно"
        topup_text = "💳 Пополнить баланс"
    elif language == "en":
        if has_enough:
            balance_text = f"💰 From balance · {user_balance:,} som ✅"
        else:
            balance_text = f"💰 Balance: {user_balance:,} som ❌ insufficient"
        topup_text = "💳 Top Up Balance"
    else:
        if has_enough:
            balance_text = f"💰 Balansingizdan · {user_balance:,} so'm ✅"
        else:
            balance_text = f"💰 Balansingiz: {user_balance:,} so'm ❌ yetarli emas"
        topup_text = "💳 Hisobni to'ldirish"
    keyboard.add(InlineKeyboardButton(text=balance_text, callback_data="pay_balance_book_translate"))
    if not has_enough:
        keyboard.add(InlineKeyboardButton(text=topup_text, callback_data="pay_card_start"))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data=back_callback))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_book_translate_lang_keyboard(language: str) -> InlineKeyboardMarkup:
    """Target language selection keyboard for book translation"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_lang_uz"),
        callback_data="bt_lang_uz"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_lang_ru"),
        callback_data="bt_lang_ru"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_lang_en"),
        callback_data="bt_lang_en"
    ))
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "book_translate_lang_kk"),
        callback_data="bt_lang_kk"
    ))
    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="bt_back_to_menu"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_slide_count_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Slide count selection keyboard with prices (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="10 slayd - 5000 so'm", callback_data="slides_10"))
        keyboard.add(InlineKeyboardButton(text="15 slayd - 7000 so'm", callback_data="slides_15"))
        keyboard.add(InlineKeyboardButton(text="20 slayd - 10000 so'm", callback_data="slides_20"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="10 слайдов - 5000 сум", callback_data="slides_10"))
        keyboard.add(InlineKeyboardButton(text="15 слайдов - 7000 сум", callback_data="slides_15"))
        keyboard.add(InlineKeyboardButton(text="20 слайдов - 10000 сум", callback_data="slides_20"))
    else:
        keyboard.add(InlineKeyboardButton(text="10 slides - 5000 som", callback_data="slides_10"))
        keyboard.add(InlineKeyboardButton(text="15 slides - 7000 som", callback_data="slides_15"))
        keyboard.add(InlineKeyboardButton(text="20 slides - 10000 som", callback_data="slides_20"))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_all_templates_keyboard(lang: str = "uz") -> InlineKeyboardMarkup:
    """Create compact keyboard with all 20 template numbers (4 columns, 5 rows) + back button"""
    keyboard = InlineKeyboardBuilder()

    for i in range(1, 21):
        keyboard.add(InlineKeyboardButton(text=str(i), callback_data=f"template_{i}"))
    keyboard.adjust(4)

    keyboard.row(InlineKeyboardButton(text=_back_text(lang), callback_data="back_from_template"))
    return keyboard.as_markup()

def get_template_keyboard(group: int, total_groups: int, lang: str = "uz") -> InlineKeyboardMarkup:
    """Legacy template keyboard - now uses single overview approach"""
    return get_all_templates_keyboard(lang)

def get_page_count_keyboard(document_type: str, language: str = "uz") -> InlineKeyboardMarkup:
    """Page count selection keyboard with prices (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="10-15 varoq - 5000 so'm", callback_data="pages_10_15"))
        keyboard.add(InlineKeyboardButton(text="15-20 varoq - 7000 so'm", callback_data="pages_15_20"))
        keyboard.add(InlineKeyboardButton(text="20-25 varoq - 10000 so'm", callback_data="pages_20_25"))
        keyboard.add(InlineKeyboardButton(text="25-30 varoq - 12000 so'm", callback_data="pages_25_30"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="10-15 страниц - 5000 сум", callback_data="pages_10_15"))
        keyboard.add(InlineKeyboardButton(text="15-20 страниц - 7000 сум", callback_data="pages_15_20"))
        keyboard.add(InlineKeyboardButton(text="20-25 страниц - 10000 сум", callback_data="pages_20_25"))
        keyboard.add(InlineKeyboardButton(text="25-30 страниц - 12000 сум", callback_data="pages_25_30"))
    else:
        keyboard.add(InlineKeyboardButton(text="10-15 pages - 5000 som", callback_data="pages_10_15"))
        keyboard.add(InlineKeyboardButton(text="15-20 pages - 7000 som", callback_data="pages_15_20"))
        keyboard.add(InlineKeyboardButton(text="20-25 pages - 10000 som", callback_data="pages_20_25"))
        keyboard.add(InlineKeyboardButton(text="25-30 pages - 12000 som", callback_data="pages_25_30"))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_course_work_page_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Course work page count selection keyboard with chapters (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    # Kurs ishi qaysi mavzuda bo'lmasin uch bobdan iborat — varaq soni
    # ortganda bob qo'shilmaydi, har bobning hajmi kengayadi.
    options = (("15-20", 10000), ("20-25", 15000), ("25-30", 20000),
               ("30-35", 25000), ("40-50", 30000), ("50-60", 35000))
    if language == "ru":
        pattern = "{pages} стр (3 главы) - {price} сум"
    elif language == "en":
        pattern = "{pages} pages (3 chapters) - {price} som"
    else:
        pattern = "{pages} varoq (3 bob) - {price} so'm"

    for pages, price in options:
        low, high = pages.split("-")
        keyboard.add(InlineKeyboardButton(
            text=pattern.format(pages=pages, price=price),
            callback_data=f"cw_pages_{low}_{high}_3",
        ))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_diploma_work_page_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Diploma work page count selection keyboard with chapters (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="15-20 varoq (2 bo'lim) - 10000 so'm", callback_data="dw_pages_15_20_2"))
        keyboard.add(InlineKeyboardButton(text="20-25 varoq (2 bo'lim) - 15000 so'm", callback_data="dw_pages_20_25_2"))
        keyboard.add(InlineKeyboardButton(text="25-30 varoq (3 bo'lim) - 20000 so'm", callback_data="dw_pages_25_30_3"))
        keyboard.add(InlineKeyboardButton(text="30-35 varoq (3 bo'lim) - 25000 so'm", callback_data="dw_pages_30_35_3"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="15-20 стр (2 главы) - 10000 сум", callback_data="dw_pages_15_20_2"))
        keyboard.add(InlineKeyboardButton(text="20-25 стр (2 главы) - 15000 сум", callback_data="dw_pages_20_25_2"))
        keyboard.add(InlineKeyboardButton(text="25-30 стр (3 главы) - 20000 сум", callback_data="dw_pages_25_30_3"))
        keyboard.add(InlineKeyboardButton(text="30-35 стр (3 главы) - 25000 сум", callback_data="dw_pages_30_35_3"))
    else:
        keyboard.add(InlineKeyboardButton(text="15-20 pages (2 chapters) - 10000 som", callback_data="dw_pages_15_20_2"))
        keyboard.add(InlineKeyboardButton(text="20-25 pages (2 chapters) - 15000 som", callback_data="dw_pages_20_25_2"))
        keyboard.add(InlineKeyboardButton(text="25-30 pages (3 chapters) - 20000 som", callback_data="dw_pages_25_30_3"))
        keyboard.add(InlineKeyboardButton(text="30-35 pages (3 chapters) - 25000 som", callback_data="dw_pages_30_35_3"))

    keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_to_author_name"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_payment_amount_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Payment amount selection keyboard with explanations (multilingual)"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        payment_options = [
            (10000, "10,000 so'm"),
            (15000, "15,000 so'm"),
            (20000, "20,000 so'm"),
            (25000, "25,000 so'm"),
            (30000, "30,000 so'm"),
            (50000, "50,000 so'm"),
        ]
    elif language == "ru":
        payment_options = [
            (10000, "10,000 сум"),
            (15000, "15,000 сум"),
            (20000, "20,000 сум"),
            (25000, "25,000 сум"),
            (30000, "30,000 сум"),
            (50000, "50,000 сум"),
        ]
    else:  # en
        payment_options = [
            (10000, "10,000 som"),
            (15000, "15,000 som"),
            (20000, "20,000 som"),
            (25000, "25,000 som"),
            (30000, "30,000 som"),
            (50000, "50,000 som"),
        ]

    for amount, description in payment_options:
        keyboard.add(InlineKeyboardButton(
            text=description, 
            callback_data=f"pay_{amount}"
        ))

    # Custom amount button
    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✏️ Boshqa summa", callback_data="pay_custom"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✏️ Другая сумма", callback_data="pay_custom"))
    else:
        keyboard.add(InlineKeyboardButton(text="✏️ Other amount", callback_data="pay_custom"))

    # Add referral button (qo'shimcha botda — faqat «Pul ishlab topish» tanlangan bo'lsa)
    from services import sub_bots as _sub_bots
    if not _sub_bots.allowed("referral"):
        pass
    elif language == "uz":
        keyboard.add(InlineKeyboardButton(text="💰 Pul ishlab topish", callback_data="show_referral"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="👥 Реферальная программа", callback_data="show_referral"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="👥 Referral Program", callback_data="show_referral"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_subscription_check_keyboard(language: str, channels=None) -> InlineKeyboardMarkup:
    """Subscription check keyboard with channel links"""
    keyboard = InlineKeyboardBuilder()

    # Add buttons for each channel
    if channels:
        for channel in channels:
            # Create channel button text
            if language == "uz":
                button_text = f"📢 {channel.title}"
            elif language == "ru":
                button_text = f"📢 {channel.title}"
            else:  # en
                button_text = f"📢 {channel.title}"

            # Create channel link
            if channel.channel_username:
                channel_url = f"https://t.me/{channel.channel_username}"
            else:
                # If no username, try to create a link from channel_id (won't work for private channels)
                channel_url = f"https://t.me/c/{str(channel.channel_id)[4:]}"

            keyboard.add(InlineKeyboardButton(
                text=button_text,
                url=channel_url
            ))

    # Add check subscription button
    keyboard.add(InlineKeyboardButton(
        text=get_text(language, "check_subscription"), 
        callback_data="check_subscription"
    ))

    keyboard.adjust(1)  # One button per row
    return keyboard.as_markup()

def get_admin_keyboard() -> ReplyKeyboardMarkup:
    """Admin panel keyboard - with channel management"""
    keyboard = ReplyKeyboardBuilder()

    # Statistika va reklama
    keyboard.add(KeyboardButton(text="📊 Statistika"))
    keyboard.add(KeyboardButton(text="📤 Reklama yuborish"))

    # Kunlik statistika va to'lovlar
    keyboard.add(KeyboardButton(text="📈 Kunlik statistika"))
    keyboard.add(KeyboardButton(text="💳 To'lovlar"))

    # Rasm manbalari (sayt / AI) va AI modellar ulushi — kunlik
    keyboard.add(KeyboardButton(text="🧠 AI nazorati"))

    # Kanallar va promokod boshqaruvi
    keyboard.add(KeyboardButton(text="📢 Kanallar"))
    keyboard.add(KeyboardButton(text="🎟 Promokod boshqaruvi"))

    # Feature management and sample management
    keyboard.add(KeyboardButton(text="🎛 Funksiyalar boshqaruvi"))
    keyboard.add(KeyboardButton(text="📁 Namunalar boshqaruvi"))

    # Faol bo'lmagan mijozlarni qaytarish xabarlari: natijalar
    keyboard.add(KeyboardButton(text="🔁 Qayta jalb"))

    # Block user management
    keyboard.add(KeyboardButton(text="🚫 Foydalanuvchilarni bloklash"))
    
    # AI model selection
    keyboard.add(KeyboardButton(text="🤖 AI modelni almashtirish"))
    # Brave rasm qidiruvi kalitlari (bir nechta kalit navbat bilan)
    keyboard.add(KeyboardButton(text="🔑 Brave kalitlari"))

    # Client management
    keyboard.add(KeyboardButton(text="👥 Mijoz bilan ishlash"))
    keyboard.add(KeyboardButton(text="➕ Yangi mijoz qo'shish"))

    # Bot liniyasi: markaziy botga ulangan botlar (services/sub_bots.py) — faqat markaziy botda
    keyboard.add(KeyboardButton(text="🤖 Botlar"))
    # Chet elliklar oynasi (3D Slides, /3d) — alohida panel, /admin2 bilan ham ochiladi
    keyboard.add(KeyboardButton(text="🌍 3D Slides paneli"))

    # Kodni GitHub'dan yangilash — serverga kirmasdan
    keyboard.add(KeyboardButton(text="🔄 Botni yangilash"))
    # Serverda nima qancha joy egallayotgani (faqat o'qiydi) — services/disk_report.py
    keyboard.add(KeyboardButton(text="💾 Xotira hisoboti"))

    # Orqaga qaytish
    keyboard.add(KeyboardButton(text="👤 Foydalanuvchi rejimi"))

    from services import sub_bots
    if sub_bots.current() is not None:
        # Qo'shimcha botda markaziy sozlamalar (botlar, AI modeli, kalitlar, funksiyalar...) ko'rinmaydi.
        kept = ReplyKeyboardBuilder()
        for button in keyboard.buttons:
            if button.text not in sub_bots.CENTRAL_ADMIN_BUTTONS:
                kept.add(button)
        keyboard = kept

    keyboard.adjust(2)
    return keyboard.as_markup(resize_keyboard=True)


def get_admin_statistics_keyboard() -> InlineKeyboardMarkup:
    """Admin-only entry point; the Mini App API verifies Telegram initData again."""
    import webapp

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="📈 Statistikani ochish",
        web_app=WebAppInfo(url=webapp.public_url("/admin/statistics")),
    ))
    return keyboard.as_markup()

def get_self_update_keyboard(token: str, has_updates: bool) -> InlineKeyboardMarkup:
    """Yangilash oynasidagi tugmalar.

    Tasdiqlash tugmasida bir martalik token bor: qayta ishga tushgandan
    keyin token xotirada qolmaydi, shuning uchun Telegram o'sha bosishni
    qayta yuborsa ham bot ikkinchi marta yangilanmaydi.
    """
    keyboard = InlineKeyboardBuilder()
    if has_updates:
        keyboard.add(InlineKeyboardButton(
            text="⬇️ Yangilash va qayta ishga tushirish",
            callback_data=f"selfupd:go:{token}"))
    keyboard.add(InlineKeyboardButton(text="🔁 Qayta tekshirish",
                                      callback_data="selfupd:check"))
    keyboard.add(InlineKeyboardButton(text="✖️ Yopish", callback_data="selfupd:close"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_self_update_force_keyboard(token: str) -> InlineKeyboardMarkup:
    """Hujjat yaratilayotgan paytda qo'shimcha tasdiq."""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="⚠️ Baribir yangilash", callback_data=f"selfupd:force:{token}"))
    keyboard.add(InlineKeyboardButton(text="✖️ Bekor qilish",
                                      callback_data="selfupd:close"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_client_action_keyboard(telegram_id: int, show_dismiss: bool = False) -> InlineKeyboardMarkup:
    """Admin client management action keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="📨 Xabar / fayl yuborish", callback_data=f"client_msg_{telegram_id}"))
    keyboard.add(InlineKeyboardButton(text="➕ Balans qo'shish", callback_data=f"client_add_{telegram_id}"))
    keyboard.add(InlineKeyboardButton(text="➖ Balansdan yechish", callback_data=f"client_deduct_{telegram_id}"))
    keyboard.add(InlineKeyboardButton(text="🔍 Boshqa mijoz", callback_data="client_search_again"))
    if show_dismiss:
        keyboard.add(InlineKeyboardButton(text="✅ Kerak emas, yopish", callback_data="client_dismiss"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_payment_review_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Payment review keyboard for admin"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="✅ Tasdiqlash", 
        callback_data=f"approve_payment_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text="❌ Rad etish", 
        callback_data=f"reject_payment_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text="💰 Summani o'zgartirish",
        callback_data=f"adjust_amount_{payment_id}"
    ))
    keyboard.adjust(2, 1)
    return keyboard.as_markup()

def get_amount_adjustment_keyboard(payment_id: int, current_amount: int) -> InlineKeyboardMarkup:
    """Amount adjustment keyboard for admin"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="➖ -1000", 
        callback_data=f"decrease_amount_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text=f"💵 {current_amount:,} so'm", 
        callback_data=f"amount_display_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text="➕ +1000", 
        callback_data=f"increase_amount_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text="✅ Tasdiqlash (yangi summa bilan)", 
        callback_data=f"confirm_adjusted_{payment_id}"
    ))
    keyboard.add(InlineKeyboardButton(
        text="🔙 Bekor qilish", 
        callback_data=f"cancel_adjustment_{payment_id}"
    ))
    keyboard.adjust(3, 1, 1)
    return keyboard.as_markup()

def get_channel_management_keyboard() -> InlineKeyboardMarkup:
    """Channel management keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="➕ Kanal qo'shish", callback_data="add_channel"))
    keyboard.add(InlineKeyboardButton(text="🗑 Kanal o'chirish", callback_data="remove_channel"))
    keyboard.add(InlineKeyboardButton(text="📋 Kanallar ro'yxati", callback_data="list_channels"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_channels_list_keyboard(channels: List) -> InlineKeyboardMarkup:
    """Channels list keyboard for removal"""
    keyboard = InlineKeyboardBuilder()

    for channel in channels:
        keyboard.add(InlineKeyboardButton(
            text=f"🗑 {channel.title}",
            callback_data=f"delete_channel_{channel.channel_id}"
        ))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_promocode_keyboard() -> InlineKeyboardMarkup:
    """Promocode management keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="📤 Promokod yaratish", callback_data="create_promocode"))
    keyboard.add(InlineKeyboardButton(text="📋 Barcha promokodlar", callback_data="list_promocodes"))
    keyboard.add(InlineKeyboardButton(text="📊 Statistika", callback_data="promocode_stats"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_broadcast_buttons_keyboard(count: int = 0) -> InlineKeyboardMarkup:
    """Reklama tugmalari: qo'shish / o'tkazib yuborish / tayyor"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="➕ Yana tugma" if count else "➕ Tugma qo'shish", callback_data="adbtn_add"))
    if count:
        keyboard.add(InlineKeyboardButton(text="🗑 Oxirgisini o'chirish", callback_data="adbtn_undo"))
        keyboard.add(InlineKeyboardButton(text="✅ Tayyor — ko'rinishini ko'rish", callback_data="adbtn_done"))
    else:
        keyboard.add(InlineKeyboardButton(text="⏭ Tugmasiz davom etish", callback_data="adbtn_skip"))
    keyboard.add(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcancel"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_broadcast_button_type_keyboard() -> InlineKeyboardMarkup:
    """Tugma turi: havola yoki botning ichki bo'limi"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔗 Havola (sayt, kanal, bot)", callback_data="adbtn_type_url"))
    keyboard.add(InlineKeyboardButton(text="📲 Botning ichki bo'limi", callback_data="adbtn_type_menu"))
    keyboard.add(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adbtn_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_broadcast_sections_keyboard() -> InlineKeyboardMarkup:
    """Botning ichki bo'limlari ro'yxati (admin bittasini tanlaydi)"""
    from bot import ad_buttons

    keyboard = InlineKeyboardBuilder()
    for key in ad_buttons.TARGETS:
        keyboard.add(InlineKeyboardButton(text=ad_buttons.target_name(key), callback_data=f"adbtn_pick:{key}"))
    keyboard.adjust(2)
    keyboard.row(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="adbtn_add"))
    return keyboard.as_markup()


def get_broadcast_target_keyboard() -> InlineKeyboardMarkup:
    """Broadcast target selection keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="👥 Hamma", callback_data="broadcast_all"))
    keyboard.add(InlineKeyboardButton(text="🟢 Faqat faollar", callback_data="broadcast_active"))
    keyboard.add(InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adcancel"))
    keyboard.adjust(2, 1)
    return keyboard.as_markup()

def get_promocode_option_keyboard(language: str) -> InlineKeyboardMarkup:
    """Promocode option keyboard"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="🎟 Ha, promokod kiritaman", callback_data="use_promocode"))
        keyboard.add(InlineKeyboardButton(text="❌ Yo'q, davom etaman", callback_data="skip_promocode"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="🎟 Да, введу промокод", callback_data="use_promocode"))
        keyboard.add(InlineKeyboardButton(text="❌ Нет, продолжить", callback_data="skip_promocode"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="🎟 Yes, enter promocode", callback_data="use_promocode"))
        keyboard.add(InlineKeyboardButton(text="❌ No, continue", callback_data="skip_promocode"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_promocode_error_keyboard(language: str) -> InlineKeyboardMarkup:
    """Promocode error keyboard with retry and back options"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="🔄 Qayta kiritish", callback_data="retry_promocode"))
        keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_main"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="🔄 Повторить", callback_data="retry_promocode"))
        keyboard.add(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="🔄 Try again", callback_data="retry_promocode"))
        keyboard.add(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_main"))

    keyboard.adjust(2)
    return keyboard.as_markup()

def get_back_to_channels_keyboard() -> InlineKeyboardMarkup:
    """Back to channels keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_channels"))
    return keyboard.as_markup()

def get_outline_choice_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Outline choice keyboard - manual or automatic"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✍️ Rejani qo'lda kiritish", callback_data="outline_manual"))
        keyboard.add(InlineKeyboardButton(text="🤖 Reja avtomatik yaratilsin", callback_data="outline_auto"))
        keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_from_outline"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✍️ Ввести план вручную", callback_data="outline_manual"))
        keyboard.add(InlineKeyboardButton(text="🤖 Создать план автоматически", callback_data="outline_auto"))
        keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_from_outline"))
    else:
        keyboard.add(InlineKeyboardButton(text="✍️ Enter outline manually", callback_data="outline_manual"))
        keyboard.add(InlineKeyboardButton(text="🤖 Create outline automatically", callback_data="outline_auto"))
        keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data="back_from_outline"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_manual_input_keyboard(language: str = "uz") -> ReplyKeyboardMarkup:
    """Keyboard with back button for manual outline input"""
    keyboard = ReplyKeyboardBuilder()

    if language == "uz":
        keyboard.add(KeyboardButton(text="🔙 Ortga qaytish"))
    elif language == "ru":
        keyboard.add(KeyboardButton(text="🔙 Назад"))
    else:  # en
        keyboard.add(KeyboardButton(text="🔙 Back"))

    keyboard.adjust(1)
    return keyboard.as_markup(resize_keyboard=True)

def get_outline_review_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Keyboard for outline review - confirm or edit"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✅ Tasdiqlash", callback_data="confirm_outline"))
        keyboard.add(InlineKeyboardButton(text="✏️ Tahrirlash", callback_data="edit_outline"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_outline"))
        keyboard.add(InlineKeyboardButton(text="✏️ Редактировать", callback_data="edit_outline"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="✅ Confirm", callback_data="confirm_outline"))
        keyboard.add(InlineKeyboardButton(text="✏️ Edit", callback_data="edit_outline"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_references_choice_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Keyboard for choosing whether to add references to presentation"""
    keyboard = InlineKeyboardBuilder()

    if language == "uz":
        keyboard.add(InlineKeyboardButton(text="✅ Ha", callback_data="add_references_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Yo'q", callback_data="add_references_no"))
    elif language == "ru":
        keyboard.add(InlineKeyboardButton(text="✅ Да", callback_data="add_references_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ Нет", callback_data="add_references_no"))
    else:  # en
        keyboard.add(InlineKeyboardButton(text="✅ Yes", callback_data="add_references_yes"))
        keyboard.add(InlineKeyboardButton(text="❌ No", callback_data="add_references_no"))

    keyboard.adjust(2)
    return keyboard.as_markup()

def get_channel_error_keyboard() -> InlineKeyboardMarkup:
    """Channel error keyboard with retry and back options"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔄 Qayta kiritish", callback_data="retry_channel_id"))
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_channels"))
    keyboard.adjust(2)
    return keyboard.as_markup()

def get_back_to_features_keyboard() -> InlineKeyboardMarkup:
    """Back to feature management keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_features"))
    return keyboard.as_markup()

def get_feature_management_keyboard(
    startup_bonus_enabled: bool,
    mahsus_ishlanma_enabled: bool = True,
    receipt_ai_enabled: bool = True,
    reengage_enabled: bool = True,
    reengage_old_enabled: bool = True,
    thanks_anim_enabled: bool = True,
    text_anim_enabled: bool = False,
    reengage_weekly_enabled: bool = True,
    receipt_full_auto_enabled: bool = True,
    click_enabled: bool = True,
    payme_enabled: bool = True,
    uzum_enabled: bool = True,
    reasoning_enabled: bool = True,
    site_mode_enabled: bool = False,
    site_card_enabled: bool = True,
) -> InlineKeyboardMarkup:
    """Feature management keyboard for admin"""
    keyboard = InlineKeyboardBuilder()

    # Sayt rejimi (services/site_mode.py): o'chiq — hammasi botda (to'lov bilan); yoqiq — xizmatlar saytda ochiladi
    keyboard.add(InlineKeyboardButton(
        text=f"🌐 Sayt rejimi: {'🟢 Yoqilgan (xizmatlar saytda)' if site_mode_enabled else '🔴 Ochirilgan (hammasi botda)'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_site_mode_{'off' if site_mode_enabled else 'on'}"
    ))

    # Startup bonus toggle (5000 for new users)
    bonus_status = "🟢 Yoqilgan" if startup_bonus_enabled else "🔴 O'chirilgan"
    bonus_action = "off" if startup_bonus_enabled else "on"
    keyboard.add(InlineKeyboardButton(
        text=f"🎁 Start bonus (5000): {bonus_status}",
        callback_data=f"toggle_startup_bonus_{bonus_action}"
    ))

    # Mahsus ishlanma toggle
    mi_status = "🟢 Yoqilgan" if mahsus_ishlanma_enabled else "🔴 O'chirilgan"
    mi_action = "off" if mahsus_ishlanma_enabled else "on"
    keyboard.add(InlineKeyboardButton(
        text=f"🔬 Mahsus ishlanma: {mi_status}",
        callback_data=f"toggle_mahsus_ishlanma_{mi_action}"
    ))

    # To'lovda AI chek tekshiruvi: o'chiq bo'lsa barcha cheklar to'g'ridan-to'g'ri adminga boradi
    ai_status = "🟢 Yoqilgan" if receipt_ai_enabled else "🔴 O'chirilgan"
    ai_action = "off" if receipt_ai_enabled else "on"
    keyboard.add(InlineKeyboardButton(
        text=f"🧾 To'lovda AI tekshiruv: {ai_status}",
        callback_data=f"toggle_receipt_ai_{ai_action}"
    ))

    # To'liq avtomatik to'lov: AI o'zi tasdiqlaydi yoki kamchiliklarini aytib rad etadi (o'chiq — admin tasdiqlaydi)
    full_status = "🟢 Yoqilgan" if receipt_full_auto_enabled else "🔴 O'chirilgan"
    keyboard.add(InlineKeyboardButton(
        text=f"🤖 To'liq avto to'lov: {full_status}",
        callback_data=f"toggle_receipt_full_{'off' if receipt_full_auto_enabled else 'on'}"
    ))

    # Saytda (edufayl.org) kartaga o'tkazma: kechasi o'chirib, ertalab yoqiladi (Click/Payme/Uzum ishlayveradi)
    keyboard.add(InlineKeyboardButton(
        text=f"🏦 Saytda kartaga to'lov: {'🟢 Yoqilgan' if site_card_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_site_card_{'off' if site_card_enabled else 'on'}"
    ))

    # Click orqali to'lov tugmasi (bot va sayt): o'chiq bo'lsa faqat karta orqali to'lov qoladi
    keyboard.add(InlineKeyboardButton(
        text=f"⚡ Click orqali to'lov: {'🟢 Yoqilgan' if click_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_click_pay_{'off' if click_enabled else 'on'}"
    ))
    keyboard.add(InlineKeyboardButton(
        text=f"💠 Payme orqali to'lov: {'🟢 Yoqilgan' if payme_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_payme_pay_{'off' if payme_enabled else 'on'}"
    ))
    keyboard.add(InlineKeyboardButton(
        text=f"🟣 Uzum orqali to'lov: {'🟢 Yoqilgan' if uzum_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_uzum_pay_{'off' if uzum_enabled else 'on'}"
    ))

    # Taqdimot va hujjatlardagi "o'ylaydigan" AI: yoqiq — 18% o'ylash, o'chiq — o'ylamaydi
    reasoning_label = "🟢 18%" if reasoning_enabled else "🔴 O'ylamaydi"
    keyboard.add(InlineKeyboardButton(
        text=f"🧠 AI o'ylashi: {reasoning_label}",
        callback_data=f"toggle_ai_reasoning_{'off' if reasoning_enabled else 'on'}"
    ))

    # Faol bo'lmagan mijozlarga qayta jalb xabarlari (services/reengage.py)
    for label, enabled, name in (("🔁 Qayta jalb xabarlari", reengage_enabled, "reengage"),
                                 ("🗂 Eski bazaga xabarlar", reengage_old_enabled, "reengage_old"),
                                 ("💎 Juma bonusi (hammaga)", reengage_weekly_enabled, "reengage_weekly")):
        keyboard.add(InlineKeyboardButton(
            text=f"{label}: {'🟢 Yoqilgan' if enabled else '🔴 Ochirilgan'}".replace("Ochirilgan", "O'chirilgan"),
            callback_data=f"toggle_{name}_{'off' if enabled else 'on'}"
        ))

    # Taqdimot sozlamalarida «🎬 Rahmat» personajini tanlash qadami (services/thanks_anim)
    keyboard.add(InlineKeyboardButton(
        text=f"🎬 Rahmat animatsiyasi: {'🟢 Yoqilgan' if thanks_anim_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_thanks_anim_{'off' if thanks_anim_enabled else 'on'}"
    ))

    # Buyurtma xulosasida mijozga "✨ Yozuv animatsiyasi" tanlovi (services/premium_presentation/slide_anim.py)
    keyboard.add(InlineKeyboardButton(
        text=f"✨ Yozuv animatsiyasi: {'🟢 Yoqilgan' if text_anim_enabled else '🔴 Ochirilgan'}".replace(
            "Ochirilgan", "O'chirilgan"),
        callback_data=f"toggle_text_anim_{'off' if text_anim_enabled else 'on'}"
    ))

    # Tekin taqdimot havolalari (Instagram avtojavobi uchun): database/gift_links.py
    keyboard.add(InlineKeyboardButton(
        text="🔗 Tekin taqdimot havolalari",
        callback_data="giftlinks"
    ))

    # Reklama havolalari: Instagram reklamasi natijasini kuzatish (database/ad_links.py)
    keyboard.add(InlineKeyboardButton(
        text="📈 Reklama havolalari (kuzatuv)",
        callback_data="adlinks"
    ))

    # Mass gift button
    keyboard.add(InlineKeyboardButton(
        text="🎁 Barchaga sovg'a yuborish",
        callback_data="mass_gift_start"
    ))

    # Mass take back button
    keyboard.add(InlineKeyboardButton(
        text="💸 Barchadan pulni qaytib olish",
        callback_data="mass_take_back_start"
    ))

    # Minusga tushgan balanslarni 0 ga tenglash (database.fix_negative_balances)
    keyboard.add(InlineKeyboardButton(
        text="🔄 Minus balanslarni yangilash",
        callback_data="fix_negative_balances"
    ))

    # Panelni yopish: tugmalar chatda ochiq qolib ketmasin
    keyboard.add(InlineKeyboardButton(text="❌ Yopish", callback_data="features_close"))

    keyboard.adjust(1)
    return keyboard.as_markup()

def get_sub_bot_feature_keyboard(startup_bonus_enabled: bool, reasoning_enabled: bool,
                                 reengage_enabled: bool, reengage_weekly_enabled: bool) -> InlineKeyboardMarkup:
    """Qo'shimcha botning «🎛 Funksiyalar boshqaruvi»: 4 ta tugma (services/sub_bots.BOT_TOGGLES) va «Yopish»."""
    def state(on: bool) -> str:
        return "🟢 Yoqilgan" if on else "🔴 O'chirilgan"

    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text=f"🎁 Start bonus (5000): {state(startup_bonus_enabled)}",
                                      callback_data=f"toggle_startup_bonus_{'off' if startup_bonus_enabled else 'on'}"))
    keyboard.add(InlineKeyboardButton(text=f"🧠 AI o'ylashi: {'🟢 18%' if reasoning_enabled else '🔴 Oylamaydi'}"
                                      .replace("Oylamaydi", "O'ylamaydi"),
                                      callback_data=f"toggle_ai_reasoning_{'off' if reasoning_enabled else 'on'}"))
    keyboard.add(InlineKeyboardButton(text=f"🔁 Qayta jalb xabarlari: {state(reengage_enabled)}",
                                      callback_data=f"toggle_reengage_{'off' if reengage_enabled else 'on'}"))
    keyboard.add(InlineKeyboardButton(text=f"💎 Juma bonusi (hammaga): {state(reengage_weekly_enabled)}",
                                      callback_data=f"toggle_reengage_weekly_{'off' if reengage_weekly_enabled else 'on'}"))
    keyboard.add(InlineKeyboardButton(text="❌ Yopish", callback_data="features_close"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_help_keyboard(language: str = "uz") -> InlineKeyboardMarkup:
    """Help section keyboard with view samples button"""
    keyboard = InlineKeyboardBuilder()
    
    # View samples button with proper translation
    samples_text = get_text(language, "view_samples")
    keyboard.add(InlineKeyboardButton(
        text=samples_text,
        callback_data="view_samples"
    ))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_sample_management_keyboard() -> InlineKeyboardMarkup:
    """Sample files management keyboard for admin"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="➕ Namuna qo'shish", callback_data="add_sample"))
    keyboard.add(InlineKeyboardButton(text="🗑 Namuna o'chirish", callback_data="delete_sample"))
    keyboard.add(InlineKeyboardButton(text="📋 Barcha namunalar", callback_data="list_samples"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_samples_list_keyboard(samples: list) -> InlineKeyboardMarkup:
    """Samples list keyboard for deletion"""
    keyboard = InlineKeyboardBuilder()

    for sample in samples:
        keyboard.add(InlineKeyboardButton(
            text=f"🗑 {sample['title']}",
            callback_data=f"delete_sample_{sample['id']}"
        ))

    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_sample_menu"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_block_user_keyboard() -> InlineKeyboardMarkup:
    """Block user management keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🚫 Foydalanuvchini bloklash", callback_data="block_user"))
    keyboard.add(InlineKeyboardButton(text="✅ Blokdan chiqarish", callback_data="unblock_user"))
    keyboard.add(InlineKeyboardButton(text="📋 Bloklangan foydalanuvchilar", callback_data="list_blocked"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_blocked_users_keyboard(blocked_users: list) -> InlineKeyboardMarkup:
    """Keyboard showing blocked users for unblocking"""
    keyboard = InlineKeyboardBuilder()
    
    for user in blocked_users:
        username_display = f"@{user['username']}" if user['username'] else f"ID: {user['telegram_id']}"
        keyboard.add(InlineKeyboardButton(
            text=f"✅ {username_display}",
            callback_data=f"unblock_{user['telegram_id']}"
        ))
    
    keyboard.add(InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_to_block_menu"))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_payment_choice_keyboard(language: str, price_som: int, price_stars: int, user_balance: int = 0, balance_callback: str = "pay_balance_doc", back_callback: Optional[str] = None) -> InlineKeyboardMarkup:
    """Payment choice: pay from balance or via Telegram Stars"""
    keyboard = InlineKeyboardBuilder()
    has_enough = user_balance >= price_som
    if language == "uz":
        if has_enough:
            balance_text = f"💰 Balansingizdan · {user_balance:,} so'm ✅"
        else:
            balance_text = f"💰 Balansingiz: {user_balance:,} so'm ❌ yetarli emas"
        stars_text = f"⭐ {price_stars} Stars to'lash"
        topup_text = "💳 Hisobni to'ldirish"
    elif language == "ru":
        if has_enough:
            balance_text = f"💰 С баланса · {user_balance:,} сум ✅"
        else:
            balance_text = f"💰 Баланс: {user_balance:,} сум ❌ недостаточно"
        stars_text = f"⭐ Оплатить {price_stars} Stars"
        topup_text = "💳 Пополнить баланс"
    else:
        if has_enough:
            balance_text = f"💰 From balance · {user_balance:,} som ✅"
        else:
            balance_text = f"💰 Balance: {user_balance:,} som ❌ insufficient"
        stars_text = f"⭐ Pay {price_stars} Stars"
        topup_text = "💳 Top Up Balance"
    keyboard.add(InlineKeyboardButton(text=balance_text, callback_data=balance_callback))
    keyboard.add(InlineKeyboardButton(text=stars_text, callback_data=f"pay_stars_{price_stars}_{price_som}"))
    if not has_enough:
        keyboard.add(InlineKeyboardButton(text=topup_text, callback_data="pay_card_start"))
    if back_callback:
        keyboard.add(InlineKeyboardButton(text=_back_text(language), callback_data=back_callback))
    keyboard.adjust(1)
    return keyboard.as_markup()

def get_insufficient_balance_keyboard(language: str) -> InlineKeyboardMarkup:
    """Single top-up button shown when balance is insufficient"""
    keyboard = InlineKeyboardBuilder()
    if language == "uz":
        text = "💳 Hisobni to'ldirish"
    elif language == "ru":
        text = "💳 Пополнить баланс"
    else:
        text = "💳 Top Up Balance"
    keyboard.add(InlineKeyboardButton(text=text, callback_data="pay_card_start"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_image_model_keyboard(language: str) -> InlineKeyboardMarkup:
    """Image generation model selection (3 choices)"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🍌 Nano Banana", callback_data="imgmodel_nano"))
    keyboard.add(InlineKeyboardButton(text="🎨 DALL-E 3", callback_data="imgmodel_dalle"))
    keyboard.add(InlineKeyboardButton(text="⚡ Grok Aurora", callback_data="imgmodel_grok"))
    keyboard.adjust(1)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_imgmodel"))
    return keyboard.as_markup()

def get_edit_model_keyboard(language: str) -> InlineKeyboardMarkup:
    """Image editing model selection (3 choices)"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="🍌 Nano Banana Pro", callback_data="editmodel_nano"))
    keyboard.add(InlineKeyboardButton(text="🎨 DALL-E 2", callback_data="editmodel_dalle"))
    keyboard.add(InlineKeyboardButton(text="⚡ FLUX Dev", callback_data="editmodel_grok"))
    keyboard.adjust(1)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_editmodel"))
    return keyboard.as_markup()

def get_video_model_keyboard(language: str) -> InlineKeyboardMarkup:
    """Video model selection with flat prices (max duration)."""
    from config import VIDEO_MODEL_PRICES
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text=f"🌊 Veo 3.1 (ovozli, ~5-8s) — {VIDEO_MODEL_PRICES['veo']:,} so'm",
        callback_data="vidmodel_veo"
    ))
    keyboard.add(InlineKeyboardButton(
        text=f"🎬 Kling v3 Pro (ovozli, 10s) — {VIDEO_MODEL_PRICES['kling']:,} so'm",
        callback_data="vidmodel_kling"
    ))
    keyboard.adjust(1)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_vidmodel"))
    return keyboard.as_markup()

def get_img2video_model_keyboard(language: str) -> InlineKeyboardMarkup:
    """Image-to-video model selection with prices shown."""
    from config import IMG2VIDEO_PRICE
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text=f"🌊 Veo 3.1 (ovozli) — {IMG2VIDEO_PRICE:,} so'm",
        callback_data="i2vmodel_veo"
    ))
    keyboard.add(InlineKeyboardButton(
        text=f"🎬 Kling v3 Pro (ovozli) — {IMG2VIDEO_PRICE:,} so'm",
        callback_data="i2vmodel_kling"
    ))
    keyboard.adjust(1)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_i2vmodel"))
    return keyboard.as_markup()

def get_image_size_keyboard(language: str) -> InlineKeyboardMarkup:
    """Legacy image size keyboard (kept for compat)"""
    return get_image_aspect_keyboard(language)

def get_image_aspect_keyboard(language: str) -> InlineKeyboardMarkup:
    """Image aspect ratio keyboard (single step)"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="1:1", callback_data="imgaspect_1_1"))
    keyboard.add(InlineKeyboardButton(text="16:9", callback_data="imgaspect_16_9"))
    keyboard.add(InlineKeyboardButton(text="9:16", callback_data="imgaspect_9_16"))
    keyboard.adjust(3)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_imgaspect"))
    return keyboard.as_markup()

def get_video_duration_keyboard(language: str) -> InlineKeyboardMarkup:
    """Video duration selection keyboard"""
    if language == "uz":
        labels = ["5 sekund", "10 sekund"]
    elif language == "ru":
        labels = ["5 секунд", "10 секунд"]
    else:
        labels = ["5 seconds", "10 seconds"]
    keyboard = InlineKeyboardBuilder()
    for label, val in zip(labels, ["5", "10"]):
        keyboard.add(InlineKeyboardButton(text=label, callback_data=f"viddur_{val}"))
    keyboard.adjust(2)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_viddur"))
    return keyboard.as_markup()

def get_video_aspect_keyboard(language: str) -> InlineKeyboardMarkup:
    """Video aspect ratio keyboard"""
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(text="16:9", callback_data="vidaspect_16_9"))
    keyboard.add(InlineKeyboardButton(text="9:16", callback_data="vidaspect_9_16"))
    keyboard.add(InlineKeyboardButton(text="1:1", callback_data="vidaspect_1_1"))
    keyboard.adjust(3)
    keyboard.row(InlineKeyboardButton(text=_back_text(language), callback_data="back_vidaspect"))
    return keyboard.as_markup()

def get_media_back_keyboard(language: str) -> ReplyKeyboardMarkup:
    """Single back button keyboard"""
    keyboard = ReplyKeyboardBuilder()
    keyboard.add(KeyboardButton(text=get_text(language, "media_menu.back")))
    keyboard.adjust(1)
    return keyboard.as_markup(resize_keyboard=True)

def get_veo_image_keyboard(language: str) -> ReplyKeyboardMarkup:
    """Skip + back keyboard for optional Veo image step."""
    skip_labels = {"uz": "⏭ O'tkazib yuborish", "ru": "⏭ Пропустить", "en": "⏭ Skip"}
    keyboard = ReplyKeyboardBuilder()
    keyboard.add(KeyboardButton(text=skip_labels.get(language, skip_labels["uz"])))
    keyboard.add(KeyboardButton(text=get_text(language, "media_menu.back")))
    keyboard.adjust(1)
    return keyboard.as_markup(resize_keyboard=True)

def get_ai_target_keyboard(routing: Optional[bool] = None) -> InlineKeyboardMarkup:
    """Qaysi xizmat uchun model tanlanishini so'raydigan tugmalar.

    Premium taqdimot alohida: u eng qimmat xizmat va undagi matn sifati
    mijozga eng ko'p ko'rinadi, shuning uchun unga qimmatroq model qo'yib,
    qolgan hujjatlarni arzonroq modelda qoldirish mumkin.
    """
    keyboard = InlineKeyboardBuilder()
    keyboard.add(InlineKeyboardButton(
        text="📄 Hujjatlar va oddiy taqdimot",
        callback_data="ai_model_target_main"))
    keyboard.add(InlineKeyboardButton(
        text="💎 Zamonaviy taqdimot",
        callback_data="ai_model_target_premium"))
    keyboard.add(InlineKeyboardButton(
        text="🔌 Rasm API: Together / OpenRouter",
        callback_data="img_provider_menu"))
    # Rasm modeli ham har xizmat uchun alohida: rasm eng qimmat qism,
    # shuning uchun arzon xizmatga arzon model qo'yish mumkin.
    for target, title in IMAGE_TARGET_TITLES.items():
        keyboard.add(InlineKeyboardButton(
            text=f"🖼 Rasm: {title}",
            callback_data=f"img_model_target_{target}"))
    if routing is not None:
        # Aqlli tanlash: rasm mavzusiga qarab model (odam/bemor va anatomiya — Qwen kichik o'lchamda).
        keyboard.add(InlineKeyboardButton(
            text=("🧭 Aqlli rasm tanlash: ✅ yoqilgan (o'chirish)" if routing
                  else "🧭 Aqlli rasm tanlash: ⏸ o'chiq (yoqish)"),
            callback_data="img_routing_toggle"))
        # Har 10 slaydga nechta AI rasm (oddiy va zamonaviy taqdimot).
        keyboard.add(InlineKeyboardButton(
            text="🔢 Har 10 slaydga rasm soni",
            callback_data="img_quota"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_image_quota_keyboard(values: dict) -> InlineKeyboardMarkup:
    """Har 10 slaydga AI rasm soni: oddiy va zamonaviy taqdimot uchun −/+ va sukutga qaytarish."""
    titles = {"classic": "📄 Oddiy", "premium": "💎 Zamonaviy"}
    rows = []
    for kind, title in titles.items():
        rows.append([
            InlineKeyboardButton(text="➖", callback_data=f"img_quota_dec_{kind}"),
            InlineKeyboardButton(text=f"{title}: {values[kind]}", callback_data="img_quota"),
            InlineKeyboardButton(text="➕", callback_data=f"img_quota_inc_{kind}"),
        ])
    rows.append([InlineKeyboardButton(text="↩️ Sukut (5 va 4)", callback_data="img_quota_reset")])
    rows.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="ai_model_back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


IMAGE_TARGET_TITLES = {
    "docs": "Hujjatlar",
    "presentation": "Oddiy taqdimot",
    "premium": "Zamonaviy taqdimot",
    "med3d": "3D taqdimot",
    # Aqlli tanlash toifalari (hujjat, oddiy va zamonaviy taqdimot rasmlari uchun).
    "human_action": "🧍 odam/bemor sahnalari (aqlli)",
    "medical_anatomy": "🫀 anatomiya/biologiya (aqlli)",
}


def get_image_model_selection_keyboard(current_model: str,
                                       target: str, provider: str = "together") -> InlineKeyboardMarkup:
    """Tanlangan provayderning rasm modellari."""
    from config import IMAGE_MODELS, OPENROUTER_IMAGE_MODELS

    keyboard = InlineKeyboardBuilder()
    models = OPENROUTER_IMAGE_MODELS if provider == "openrouter" else IMAGE_MODELS
    for model_key, model_info in models.items():
        mark = "✅ " if model_key == current_model else ""
        keyboard.add(InlineKeyboardButton(
            text=f"{mark}{model_info['name']} - {model_info['price']}",
            callback_data=f"select_img_model_{target}_{model_key}"))
    keyboard.add(InlineKeyboardButton(text="⬅️ Orqaga",
                                      callback_data="ai_model_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_image_provider_keyboard(provider: str) -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardBuilder()
    for key, name in (("together", "Together AI"), ("openrouter", "OpenRouter")):
        keyboard.add(InlineKeyboardButton(
            text=f"{'✅ ' if key == provider else ''}{name}",
            callback_data=f"img_provider_set_{key}"))
    keyboard.add(InlineKeyboardButton(text="⬅️ Orqaga", callback_data="ai_model_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


def get_ai_model_selection_keyboard(current_model: str,
                                    target: str = "main") -> InlineKeyboardMarkup:
    """AI model selection keyboard for admin"""
    from config import AI_MODELS

    keyboard = InlineKeyboardBuilder()

    for model_key, model_info in AI_MODELS.items():
        is_current = "✅ " if model_key == current_model else ""
        button_text = f"{is_current}{model_info['name']} - {model_info['price']}"
        keyboard.add(InlineKeyboardButton(
            text=button_text,
            callback_data=f"select_ai_model_{target}_{model_key}"
        ))

    keyboard.add(InlineKeyboardButton(text="⬅️ Orqaga",
                                      callback_data="ai_model_back"))
    keyboard.adjust(1)
    return keyboard.as_markup()


_EXTRAS_META = {
    "formulas":   {"uz": "🔢 Formulalar",          "ru": "🔢 Формулы",              "en": "🔢 Formulas"},
    "images":     {"uz": "🖼 Realistik rasmlar",    "ru": "🖼 Реалистичные фото",     "en": "🖼 Realistic photos"},
    "scheme":     {"uz": "🗺 Struktura sxemasi",    "ru": "🗺 Схема структуры",       "en": "🗺 Structure scheme"},
    "tables":     {"uz": "📊 Taqqoslash jadvallari","ru": "📊 Сравн. таблицы",        "en": "📊 Comparison tables"},
    "glossary":   {"uz": "📖 Lug'at",               "ru": "📖 Глоссарий",             "en": "📖 Glossary"},
    "statistics": {"uz": "📈 Statistika va faktlar","ru": "📈 Статистика и факты",    "en": "📈 Statistics & facts"},
}


def get_extras_keyboard(lang: str, selected: list, base_price: int, free: bool = False) -> InlineKeyboardMarkup:
    """Multi-select keyboard for document extras (shown after page count selection).

    `free=True` — qo'shimchalar narxga qo'shilmaydi (mustaqil ishda shunday).
    """
    keyboard = InlineKeyboardBuilder()
    free_word = {"uz": "bepul", "ru": "бесплатно", "en": "free"}.get(lang, "bepul")
    for key, labels in _EXTRAS_META.items():
        add_price = EXTRAS_PRICES[key]
        icon = "✅" if key in selected else "⬜"
        label = labels.get(lang, labels["uz"])
        suffix = f"🆓 {free_word}" if free else f"+{add_price:,} so'm"
        btn_text = f"{icon} {label}  {suffix}"
        keyboard.add(InlineKeyboardButton(
            text=btn_text,
            callback_data=f"extras_toggle_{key}"
        ))
    extras_total = 0 if free else sum(EXTRAS_PRICES[k] for k in selected)
    total = base_price + extras_total
    if lang == "ru":
        confirm_text = f"Итого: {total:,} сум | Продолжить ➡️"
    elif lang == "en":
        confirm_text = f"Total: {total:,} sum | Continue ➡️"
    else:
        confirm_text = f"Jami: {total:,} so'm | Davom etish ➡️"
    keyboard.add(InlineKeyboardButton(text=confirm_text, callback_data="extras_confirm"))
    keyboard.adjust(1)
    return keyboard.as_markup()

# ── Qozoq tili ("kk") ───────────────────────────────────────────────────────
# Klaviaturalar ichida til "ru"/"en" bilan solishtiriladi. Hujjat tili qozoqcha
# bo'lganda (`get_slide_count_keyboard("kk")` va h.k.) ular ruscha yo'l bilan,
# lekin `get_text` orqali keladigan yozuvlar qozoqchada chiqadi (translations.py).
def _kazakh_aware_keyboards() -> None:
    import functools
    import inspect

    from translations import kazakh_scope

    def wrap(func, name, position):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            value = kwargs.get(name) if name in kwargs else (args[position] if len(args) > position else None)
            if value != "kk":
                return func(*args, **kwargs)
            if name in kwargs:
                kwargs[name] = "ru"
            else:
                args = args[:position] + ("ru",) + args[position + 1:]
            with kazakh_scope(True):
                return func(*args, **kwargs)
        return wrapper

    for key, func in list(globals().items()):
        if not key.startswith("get_") or not inspect.isfunction(func) or func.__module__ != __name__:
            continue
        params = list(inspect.signature(func).parameters)
        for index, param in enumerate(params):
            if param in ("language", "lang"):
                globals()[key] = wrap(func, param, index)
                break


_kazakh_aware_keyboards()
