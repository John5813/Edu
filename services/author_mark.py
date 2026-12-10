"""Mijoz ismi turgan shaklning belgisi.

Taqdimot quruvchilari muqovaga ismni ("Tayyorladi: Ism") O'ZLARI qo'yadi va
o'sha matn qutisiga shu nomni beradi. Do'kon nusxasi tayyorlanganda faqat shu
nomli shakl olib tashlanadi — slaydlardagi boshqa matnga tegilmaydi.

Ilgari tozalagich ismni butun taqdimot matnidan qidirardi: "Asim" ismi
"Ponasimon" so'zida topilib, mavzu nomi bor hamma sarlavha va gap bo'shab
qolardi.
"""

AUTHOR_SHAPE = "Mijoz ismi"


def mark(shape):
    """Shaklni mijoz ismi qutisi deb belgilaydi (shaklning o'zini qaytaradi)."""
    if shape is not None:
        shape.name = AUTHOR_SHAPE
    return shape


def is_author(shape) -> bool:
    return getattr(shape, "name", "") == AUTHOR_SHAPE


def compose(name: str = "", group: str = "", university: str = "") -> str:
    """Muqova uchun mijoz ma'lumoti bitta matnda: «Ism\\nGuruh · Universitet» (ikkinchi qator bo'lmasa — faqat ism).
    Hammasi ixtiyoriy; quruvchilar `split` bilan qayta ajratadi."""
    clean = lambda s: " ".join(str(s or "").split())          # noqa: E731
    name, extra = clean(name)[:80], " · ".join(x for x in (clean(group)[:60], clean(university)[:120]) if x)
    return f"{name}\n{extra}" if extra else name


def split(author: str) -> tuple:
    """`compose` natijasi → (ism, guruh · universitet)."""
    first, _, second = str(author or "").partition("\n")
    return first.strip(), " ".join(second.split())
