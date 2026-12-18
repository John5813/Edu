"""Tibbiy rasm kutubxonasi: rasm tavsifini katalogdagi rasmga moslash (sof funksiyalar, tarmoq/baza yo'q).

Rasm bloklarining tavsifi inglizcha («detailed illustration of the human heart showing four chambers»),
taqdimot mavzusi va slayd sarlavhasi esa o'zbekcha yoki ruscha bo'lishi mumkin («Yurak anatomiyasi»).
Shuning uchun:

- inglizcha so'zlar oddiy o'zakka keltiriladi (`arteries` → `artery`) va sinonimlar bitta so'zga
  (`cardiac` → `heart`);
- o'zbekcha/ruscha a'zo va kasallik nomlari kichik lug'at bilan inglizchaga o'giriladi;
- rasm nomidagi «muhim» so'zlar (kam uchraydigan — IDF yuqori) tavsifda bo'lishi kerak: «Brain – hippocampus»
  faqat «brain» deyilgan joyga emas, «hippocampus» ham bo'lsa tanlanadi.

Ball past bo'lsa rasm tanlanmaydi — blok odatdagi yo'l bilan (internet → AI) to'ldiriladi.
"""
import math
import re
from typing import Dict, Iterable, List, Optional, Sequence, Set

# Tavsifda ko'p uchraydigan, lekin rasmni ajratmaydigan so'zlar.
STOP = set("""
a an the of and or with in on at to for from by into as is are be its it this that these those their
showing shows show shown depicting depicts illustrating illustration illustrated image picture photo photograph
realistic detailed detail high quality clean simple style view views close closeup up side front back top
medical anatomy anatomical human body part parts system systems diagram schematic structure structures
normal healthy organ organs labeled labelled modern scientific educational textbook render rendering
background soft light lighting color colour colorful vivid bright highlighted highlight inside outside
different various several two three four main major key typical person people patient doctor
""".split())

# Rasm nomida bo'lsa ham «langar» hisoblanmaydigan umumiy so'zlar.
WEAK = set("cell cells tissue type stage section cross other general adult child".split())

SYNONYMS: Dict[str, str] = {
    "cardiac": "heart", "cardio": "heart", "myocardium": "heart", "myocardial": "heart",
    "myocardial": "heart", "coronary": "coronary",
    "pulmonary": "lung", "lungs": "lung", "alveolus": "alveoli", "alveolar": "alveoli",
    "renal": "kidney", "nephron": "nephron", "kidneys": "kidney",
    "hepatic": "liver", "hepatocyte": "hepatocyte",
    "gastric": "stomach", "gastro": "stomach",
    "cerebral": "brain", "cerebrum": "brain", "encephalon": "brain",
    "neural": "neuron", "neurone": "neuron", "neurons": "neuron", "nervous": "nerve",
    "osseous": "bone", "bony": "bone", "skeletal": "skeleton",
    "ocular": "eye", "optic": "eye", "ophthalmic": "eye", "eyeball": "eye",
    "auditory": "ear", "cochlear": "cochlea",
    "dermal": "skin", "cutaneous": "skin", "epidermis": "skin", "dermis": "skin",
    "vascular": "vessel", "vasculature": "vessel", "arterial": "artery", "venous": "vein",
    "intestinal": "intestine", "bowel": "intestine", "gut": "intestine",
    "colonic": "colon", "muscular": "muscle", "thyroidal": "thyroid",
    "pancreatic": "pancreas", "splenic": "spleen", "lymphatic": "lymph",
    "uterine": "uterus", "womb": "uterus", "ovarian": "ovary", "testicular": "testis", "testicle": "testis",
    "fetal": "fetus", "foetus": "fetus", "embryonic": "embryo",
    "erythrocyte": "erythrocyte", "rbc": "erythrocyte", "leukocyte": "leukocyte", "leucocyte": "leukocyte",
    "thrombocyte": "platelet", "dental": "tooth", "teeth": "tooth",
    "spinal": "spine", "vertebral": "vertebra", "vertebrae": "vertebra",
    "articular": "joint", "femoral": "femur", "cranial": "skull", "cranium": "skull",
    "atherosclerotic": "atherosclerosis", "atheromatous": "atheroma",
    "thrombus": "thrombosis", "clot": "thrombosis", "tumour": "tumor", "cancerous": "cancer",
    "neoplasm": "tumor", "carcinoma": "cancer", "diabetic": "diabetes",
    "synaptic": "synapse", "mitochondrion": "mitochondria", "mitochondrial": "mitochondria",
    "nuclear": "nucleus", "hormonal": "hormone", "endocrine": "gland", "glandular": "gland",
    "bronchial": "bronchus", "bronchi": "bronchus", "tracheal": "trachea",
    "esophageal": "oesophagus", "esophagus": "oesophagus",
    "fractured": "fracture", "broken": "fracture", "neurotransmitter": "neuromediator",
    "lymphocytes": "lymphocyte", "infarct": "infarction", "visual": "eye", "vision": "eye",
    "bronchiole": "bronchus", "hippocampal": "hippocampus",
}

# Qism → butun: «alveolalar» slaydiga «o'pka» bo'limidagi rasm ham mos; «limfotsit» — leykotsit turi.
PARENT: Dict[str, str] = {
    "alveoli": "lung", "bronchus": "lung", "trachea": "lung", "pleura": "lung",
    "nephron": "kidney", "glomerulus": "kidney",
    "retina": "eye", "cornea": "eye", "lens": "eye", "macula": "eye", "iris": "eye",
    "cochlea": "ear", "hippocampus": "brain", "cerebellum": "brain", "cortex": "brain", "thalamus": "brain",
    "hypothalamus": "brain", "myocardium": "heart", "valve": "heart", "ventricle": "heart", "atrium": "heart",
    "pericardium": "heart", "endocardium": "heart", "coronary": "heart",
    "lymphocyte": "leukocyte", "monocyte": "leukocyte", "neutrophil": "leukocyte", "eosinophil": "leukocyte",
    "basophil": "leukocyte", "macrophage": "leukocyte",
    "femur": "bone", "tibia": "bone", "humerus": "bone", "radius": "bone", "vertebra": "bone", "skull": "bone",
    "rib": "bone", "clavicle": "bone", "pelvis": "bone", "scapula": "bone", "fibula": "bone",
    "hepatocyte": "liver", "neuron": "nerve", "synapse": "nerve", "axon": "nerve", "dendrite": "nerve",
}


def with_parents(ws: Iterable[str]) -> Set[str]:
    out = set(ws)
    out |= {PARENT[w] for w in out if w in PARENT}
    return out

# Ko'p so'zli atamalar bitta so'zga (tavsif ham, rasm nomi/kategoriyasi ham shu bilan o'tadi).
PHRASES = [
    (re.compile(r"\bwhite\s+blood\s+cells?\b"), "leukocyte"),
    (re.compile(r"\bred\s+blood\s+cells?\b"), "erythrocyte"),
    (re.compile(r"\bheart\s+attacks?\b"), "infarction"),
    (re.compile(r"\bblood\s+vessels?\b"), "vessel"),
    (re.compile(r"\bspinal\s+cord\b"), "spinalcord"),
    (re.compile(r"\bsmall\s+intestines?\b"), "intestine"),
    (re.compile(r"\blarge\s+intestines?\b"), "colon"),
]

# O'zbekcha va ruscha nomlar → inglizcha (so'z boshi bo'yicha; uzunroq kalit avval tekshiriladi).
FOREIGN: Dict[str, str] = {
    # o'zbekcha
    "yurak": "heart", "o'pka": "lung", "opka": "lung", "buyrak": "kidney", "jigar": "liver",
    "oshqozon osti": "pancreas", "oshqozon": "stomach", "me'da": "stomach", "meda": "stomach",
    "miya": "brain", "suyak": "bone", "skelet": "skeleton", "ko'z": "eye", "quloq": "ear",
    "teri": "skin", "qon aylanish": "vessel", "nafas": "lung", "qon tomir": "vessel", "qon": "blood", "tomir": "vessel", "arteriya": "artery",
    "vena": "vein", "ichak": "intestine", "mushak": "muscle", "nerv": "nerve", "asab": "nerve",
    "hujayra": "cell", "tish": "tooth", "umurtqa": "vertebra", "bo'g'im": "joint", "bogim": "joint",
    "qalqonsimon": "thyroid", "bez": "gland", "homila": "fetus", "embrion": "embryo",
    "bachadon": "uterus", "tuxumdon": "ovary", "siydik": "bladder", "taloq": "spleen", "limfa": "lymph",
    "neyron": "neuron", "eritrotsit": "erythrocyte", "leykotsit": "leukocyte", "trombotsit": "platelet",
    "ateroskleroz": "atherosclerosis", "infarkt": "infarction", "insult": "stroke", "saraton": "cancer",
    "o'sma": "tumor", "sinish": "fracture", "diabet": "diabetes", "astma": "asthma", "sil": "tuberculosis",
    "gipertoniya": "hypertension", "tromb": "thrombosis", "sinaps": "synapse", "gormon": "hormone",
    "ko'krak": "breast", "tizza": "knee", "son suyagi": "femur", "bosh suyagi": "skull", "bosh miya": "brain",
    "orqa miya": "spine", "umurtqa pog'onasi": "spine", "qizilo'ngach": "oesophagus", "traxeya": "trachea",
    "bronx": "bronchus", "alveola": "alveoli", "mitoxondriya": "mitochondria", "yadro": "nucleus",
    # ruscha
    "сердц": "heart", "сердеч": "heart", "лёгк": "lung", "легк": "lung", "легоч": "lung", "почк": "kidney",
    "почеч": "kidney", "печен": "liver", "поджелуд": "pancreas", "желуд": "stomach", "мозг": "brain",
    "кост": "bone", "скелет": "skeleton", "глаз": "eye", "кож": "skin", "кров": "blood", "сосуд": "vessel", "кровообращ": "vessel", "дыхат": "lung",
    "артери": "artery", "вен": "vein", "кишеч": "intestine", "кишк": "intestine", "мышц": "muscle",
    "нерв": "nerve", "клетк": "cell", "зуб": "tooth", "позвон": "vertebra", "сустав": "joint",
    "щитовид": "thyroid", "желез": "gland", "плод": "fetus", "эмбрион": "embryo", "матк": "uterus",
    "яичник": "ovary", "мочев": "bladder", "селезен": "spleen", "лимф": "lymph", "нейрон": "neuron",
    "эритроцит": "erythrocyte", "лейкоцит": "leukocyte", "тромбоцит": "platelet",
    "атероскл": "atherosclerosis", "инфаркт": "infarction", "инсульт": "stroke", "рак": "cancer",
    "опухол": "tumor", "перелом": "fracture", "диабет": "diabetes", "астм": "asthma",
    "туберкул": "tuberculosis", "гипертон": "hypertension", "тромб": "thrombosis", "синапс": "synapse",
    "гормон": "hormone", "пищевод": "oesophagus", "трахе": "trachea", "бронх": "bronchus",
    "альвеол": "alveoli", "митохондр": "mitochondria",
}
_FOREIGN_KEYS = sorted(FOREIGN, key=len, reverse=True)
_WORD = re.compile(r"[a-z]+")
_APOS = re.compile(r"[‘’ʻʼ`´]")


# «s» bilan tugaydigan, lekin ko'plik bo'lmagan so'zlar.
NO_STEM = set("lens pancreas diabetes series species testis pelvis iris herpes measles rabies caries feces faeces "
              "alveoli mitochondria bronchus fetus uterus thrombosis atherosclerosis tuberculosis".split())


def stem(word: str) -> str:
    word = SYNONYMS.get(word, word)
    if word in NO_STEM:
        return word
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and word.endswith(("ses", "xes", "ches", "shes")):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return SYNONYMS.get(word, word)


def words(text: str) -> List[str]:
    """Inglizcha matndan ma'noli so'zlar (o'zakka keltirilgan, takrorsiz, tartib saqlangan)."""
    out: List[str] = []
    low = (text or "").lower()
    for pattern, repl in PHRASES:
        low = pattern.sub(repl, low)
    for raw in _WORD.findall(low):
        if len(raw) < 3 or raw in STOP:
            continue
        w = stem(raw)
        if w not in STOP and w not in out:
            out.append(w)
    return out


def foreign_words(text: str) -> List[str]:
    """O'zbekcha/ruscha matndagi a'zo va kasallik nomlari — inglizcha so'zlar."""
    low = _APOS.sub("'", (text or "").lower())
    tokens = re.findall(r"[a-z'а-яё]+", low)
    found: List[str] = []
    joined = " " + " ".join(tokens) + " "
    for key in _FOREIGN_KEYS:
        # So'z boshidan mos kelsin: «vena» → «venalar», lekin «sil» → «silliq» emas (qisqa kalit — butun so'z).
        pattern = r"(?<=\s)" + re.escape(key) + (r"(?=\s)" if len(key) <= 3 else r"")
        if re.search(pattern, joined):
            eng = FOREIGN[key]
            if eng not in found:
                found.append(eng)
            joined = re.sub(pattern + r"\S*", " ", joined)
    return found


ORGANS = set(FOREIGN.values()) - {"cell", "blood", "gland", "hormone", "cancer", "tumor", "vessel"}


def subject_of(prompt: str, heading: str = "", topic: str = "") -> Set[str]:
    """Slayd qaysi a'zo/kasallik haqida: avval tavsif va sarlavhadan, bo'lmasa mavzudan."""
    def organs(ws):
        return [w for w in ws if w in ORGANS or w in PARENT]
    head = organs(words(heading) + foreign_words(heading))
    if head:
        return set(head)
    own = organs(words(prompt))
    if own:
        return {own[0]}
    return set(organs(words(topic) + foreign_words(topic)))


def query_terms(prompt: str, heading: str = "", topic: str = "") -> Dict[str, float]:
    """Bitta rasm bloki uchun so'rov: so'z → og'irlik. Tavsif asosiy, sarlavha va mavzu yordamchi."""
    terms: Dict[str, float] = {}
    for w in words(prompt):
        terms[w] = max(terms.get(w, 0), 1.0)
    for w in words(heading) + foreign_words(heading):
        terms[w] = max(terms.get(w, 0), 0.8)
    for w in words(topic) + foreign_words(topic):
        terms[w] = max(terms.get(w, 0), 0.5)
    return terms


class Index:
    """Katalog bo'yicha qidiruv: har rasm — nom so'zlari va kategoriya/teg so'zlari."""

    def __init__(self, items: Sequence[Dict], corpus: Optional[Sequence[Dict]] = None):
        """`corpus` — so'z noyobligi shu to'plamdan (butun manifest) hisoblanadi: import yarmida turganda ham
        ballar barqaror bo'lsin (5 ta rasmli katalogda har so'z «keng tarqalgan» bo'lib qolmasin)."""
        self.items = list(items)
        self.title_words: List[List[str]] = []
        self.sub_words: List[List[str]] = []
        self.extra_words: List[Set[str]] = []
        self.sick: List[bool] = []
        df: Dict[str, int] = {}
        extra_vocab: Set[str] = set()
        for it in self.items:
            cats = it.get("cats") or []
            tw = words(it.get("title", ""))
            sw = words(cats[-1]) if cats else []
            ew = set(words(" ".join(cats) + " " + " ".join(it.get("tags") or [])))
            ew = (ew | {PARENT[w] for w in tw if w in PARENT}) - set(tw)
            self.title_words.append(tw)
            self.sub_words.append(sw)
            self.extra_words.append(ew)
            self.sick.append(bool({"Diseases", "Injuries"} & set(it.get("tags") or [])))
            # Noyoblik faqat rasm nomlari bo'yicha: kategoriya so'zlari («Cardiovascular system») yuzlab rasmda
            # takrorlanib, «heart» kabi asosiy so'zning qiymatini tushirib yubormasin.
            for w in set(tw):
                df[w] = df.get(w, 0) + 1
            extra_vocab.update(ew)
        n = max(1, len(self.items))
        if corpus:
            df, n = {}, max(1, len(corpus))
            for it in corpus:
                for w in set(words(it.get("title", ""))):
                    df[w] = df.get(w, 0) + 1
        self.idf = {w: math.log(1 + n / c) for w, c in df.items()}
        self.default_idf = math.log(1 + n / 10)        # nomlarda uchramaydigan so'z (masalan «leukocyte»)
        self.vocab = {w for tw in self.title_words for w in tw} | extra_vocab | \
            {w for sw in self.sub_words for w in sw}

    def score(self, i: int, terms: Dict[str, float], subject: Set[str] = frozenset()) -> float:
        # Slayd biror a'zo haqida bo'lsa («heart»), rasm ham shu a'zoga oid bo'lsin: «yurak mushagi» so'roviga
        # tayanch-harakat bo'limidagi «Muscle» rasmi chiqmasin.
        if subject and not with_parents(subject) & with_parents(set(self.title_words[i]) | self.extra_words[i]):
            return 0.0
        best = self._title_score(self.title_words[i], terms)
        # Nomi so'rovga mos kelmagan, lekin bo'limi («Heart») yoki umumiy turi («Monocyte» → leukocyte) mos rasm.
        # Kasallik/jarohat rasmi bo'lsa — kamroq ball («jigar bo'laklari» slaydiga «gepatomegaliya» emas).
        weight = 0.4 if self.sick[i] else 0.8
        parents = list(dict.fromkeys(PARENT[w] for w in self.title_words[i] if w in PARENT))
        for alt in (self.sub_words[i], parents):
            if alt:
                best = max(best, weight * self._title_score(alt, terms))
        if best <= 0:
            return 0.0
        extra = sum(min(2.0, self.idf.get(w, 2.0)) * terms[w] for w in self.extra_words[i] if w in terms)
        return best + 0.25 * extra

    def _title_score(self, tw: List[str], terms: Dict[str, float]) -> float:
        if not tw:
            return 0.0
        total = sum(self.idf.get(w, self.default_idf) for w in tw)
        hit = sum(self.idf.get(w, self.default_idf) * terms[w] for w in tw if w in terms)
        # Langar so'z slaydning o'zidan (tavsif yoki sarlavha) bo'lsin: faqat mavzu nomiga qarab («Yurak
        # anatomiyasi») «shifokor bilan suhbat» slaydiga yurak rasmi qo'yilmasin.
        anchors = [w for w in tw if terms.get(w, 0) >= 0.8 and w not in WEAK]
        if not anchors or hit <= 0:
            return 0.0
        # Nomdagi so'zlarning kamida yarmi tavsifda bo'lsin («Closed fracture» — «fracture» yetadi).
        if sum(1 for w in tw if w in terms) * 2 < len(tw):
            return 0.0
        score = hit * (hit / total) ** 0.5
        # Nom to'liq mos («Heart» ↔ «human heart anatomy») — eng ishonchli holat.
        if all(w in terms for w in tw):
            score += 1.5
        return score

    def search(self, terms: Dict[str, float], limit: int = 8, min_score: float = 2.0,
               subject: Set[str] = frozenset()) -> List[int]:
        if not terms or not (set(terms) & self.vocab):
            return []
        scored = []
        for i in range(len(self.items)):
            s = self.score(i, terms, subject)
            if s >= min_score:
                it = self.items[i]
                scored.append((s, (it.get("w") or 0) * (it.get("h") or 0), i))
        scored.sort(reverse=True)
        return [i for _, _, i in scored[:limit]]


def pick(index: Index, slots: Iterable[Dict[str, str]], topic: str = "",
         min_score: float = 2.0) -> List[Optional[int]]:
    """Har slot (prompt, heading) uchun rasm raqami yoki None. Bir taqdimotda bitta rasm (va bir xil nomli
    rasm) ikki marta qo'yilmaydi."""
    used_keys: Set[str] = set()
    used_titles: Set[str] = set()
    out: List[Optional[int]] = []
    for slot in slots:
        terms = query_terms(slot.get("prompt", ""), slot.get("heading", ""), topic)
        subject = subject_of(slot.get("prompt", ""), slot.get("heading", ""), topic)
        chosen = None
        best = index.search(terms, limit=12, min_score=min_score, subject=subject)
        for strict in (True, False):
            for i in best:
                it = index.items[i]
                title = (it.get("title") or "").lower()
                if it["key"] in used_keys or (strict and title in used_titles):
                    continue
                chosen = i
                break
            if chosen is not None:
                break
        if chosen is not None:
            used_keys.add(index.items[chosen]["key"])
            used_titles.add((index.items[chosen].get("title") or "").lower())
        out.append(chosen)
    return out


# ───────────────────────────────────────── mavzu bo'yicha rasmlar ro'yxati (reja uchun)

_SICK_TOPIC = re.compile(r"kasallik|xastalik|patolog|disease|disorder|illness|болезн|заболев|патолог|ауру",
                         re.IGNORECASE)
# Keng a'zo nomi — uning qismlari ham mavzuga kiradi («qon tomirlari» → arteriya, vena, aorta, kapillyar).
WIDE: Dict[str, Set[str]] = {
    "vessel": {"artery", "vein", "aorta", "capillary"},
    "blood": {"erythrocyte", "leukocyte", "platelet"},
    "lung": {"bronchus", "alveoli", "trachea"},
}
# Bo'limdosh rasm (nomi mavzuda yo'q) bunday teglar bilan reja ro'yxatiga kirmaydi: asbob, ekran, sxema.
_SIDE_TAGS = {"Equipments", "Others", "Graphics", "Shapes", "Treatments", "Diagnostics"}


def topic_pictures(index: "Index", topic: str, limit: int = 20) -> List[int]:
    """Mavzuga oid turli rasmlar (raqamlari): reja ular orasidan slaydlarga rasm tanlaydi.

    Avval nomi mavzudagi a'zo yoki uning qismi bo'lgan rasmlar, keyin shu a'zolar tizimidagi (Servier
    bo'limi, masalan «Cardiovascular system») boshqa rasmlar. Mavzu kasallik haqida bo'lsa kasallik
    rasmlari oldinda, aks holda orqada. Bir xil nomli rasm bir marta; bir bo'lim rasmlari ketma-ket
    to'planib qolmaydi (yurak, arteriya, vena navbat bilan)."""
    ws = set(words(topic) + foreign_words(topic))
    organs = {w for w in ws if w in ORGANS or w in PARENT or w in FOREIGN.values()}
    for w in list(organs):
        organs |= WIDE.get(w, set())
    if not organs:
        return []
    group = with_parents(organs)
    sick_topic = bool(_SICK_TOPIC.search(topic or ""))
    terms = {w: 1.0 for w in ws | organs}
    base: Dict[int, float] = {}
    systems: Dict[str, int] = {}
    for i, it in enumerate(index.items):
        own = bool(with_parents(index.title_words[i]) & group)
        s = index.score(i, terms)
        if not own and set(it.get("tags") or []) & _SIDE_TAGS:
            continue
        if own:
            s = max(s, 2.0)
        if s <= 0:
            continue
        base[i] = min(s, 5.0)
        cats = it.get("cats") or []
        if len(cats) >= 2 and cats[0].startswith("Anatomy"):
            systems[cats[1]] = systems.get(cats[1], 0) + 1
    # Tizimdosh rasmlar (nomi mavzuda yo'q) — kasallik mavzusida yoki o'z rasmlari kam bo'lganda.
    main = {name for name, n in systems.items() if n >= 3} if sick_topic or len(base) < 10 else set()
    scored: List[List] = []
    for i, it in enumerate(index.items):
        s = base.get(i, 0.0)
        cats = it.get("cats") or []
        if not s and len(cats) >= 2 and cats[1] in main and not set(it.get("tags") or []) & _SIDE_TAGS:
            s = 1.0
        if not s:
            continue
        if index.sick[i]:
            s += 4.0 if sick_topic else -1.0
        scored.append([s, i])
    chosen: List[int] = []
    seen: Set[str] = set()
    groups: Dict[str, int] = {}

    def part(i: int) -> str:
        cats = index.items[i].get("cats") or []
        return (cats[-1] if cats else "") or (index.title_words[i] or [""])[0]

    pool = list(scored)
    while pool and len(chosen) < limit:
        best = max(pool, key=lambda p: (p[0] - 0.8 * groups.get(part(p[1]), 0), -p[1]))
        pool.remove(best)
        i = best[1]
        title = (index.items[i].get("title") or "").lower().split(" – ")[0].strip()
        if title in seen:
            continue
        seen.add(title)
        groups[part(i)] = groups.get(part(i), 0) + 1
        chosen.append(i)
    return chosen
