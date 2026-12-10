"""3D Slides — qidiruv tizimlari uchun sahifa matnlari (10 til): bosh sahifa va kalit so'z sahifalari.

`{price}` — bitta taqdimot narxi ($), sahifa chizilganda qo'yiladi."""

# Til: URL prefiksi, <html lang>, og:locale, o'z nomi. Birinchisi — x-default.
LANGS = {
    "en": {"prefix": "", "locale": "en_US", "name": "English"},
    "ru": {"prefix": "/ru", "locale": "ru_RU", "name": "Русский"},
    "uz": {"prefix": "/uz", "locale": "uz_UZ", "name": "O'zbekcha"},
    "kk": {"prefix": "/kk", "locale": "kk_KZ", "name": "Қазақша"},
    "es": {"prefix": "/es", "locale": "es_ES", "name": "Español"},
    "de": {"prefix": "/de", "locale": "de_DE", "name": "Deutsch"},
    "pl": {"prefix": "/pl", "locale": "pl_PL", "name": "Polski"},
    "tr": {"prefix": "/tr", "locale": "tr_TR", "name": "Türkçe"},
    "fr": {"prefix": "/fr", "locale": "fr_FR", "name": "Français"},
    "it": {"prefix": "/it", "locale": "it_IT", "name": "Italiano"},
}

HOME = {
    "en": {
        "title": "3D Slides — AI 3D Presentation Maker with Real 3D Models for PowerPoint",
        "description": "Make a 3D presentation in minutes: write a topic and get a PowerPoint with real rotating "
                       "3D models, labels and Morph transitions. 3D slides for school, university and work.",
        "h1": "AI 3D presentation maker — PowerPoint slides with real 3D models",
        "lead": "Write a topic in any language. 3D Slides writes the slides, picks matching 3D models and gives you "
                "a ready PowerPoint (.pptx) where every model really rotates — no 3D skills needed.",
        "cta": "Create a 3D presentation",
        "examples_cta": "See examples",
        "how_h": "How it works",
        "steps": [("Write your topic", "For example “Human heart”, “Solar system” or “How a car engine works”. "
                   "Choose 5 to 15 slides, a design theme and how much text you need."),
                  ("AI builds the 3D slides", "Our AI writes clear slide text and chooses 3D models from a library "
                   "of thousands of open museum, Sketchfab and educational models."),
                  ("Download and present", "Get a .pptx file. In PowerPoint the 3D models rotate and glide between "
                   "slides with Morph. You can still edit text and models on the site.")],
        "why_h": "Why a presentation with 3D models",
        "why": [("Real 3D, not pictures", "Each model is a native PowerPoint 3D object: turn it with the mouse "
                 "during your talk and show it from any side."),
                ("Smooth Morph motion", "Models move, grow and turn between slides with PowerPoint Morph "
                 "transitions — the deck looks like an animation."),
                ("Edit on the site", "Change any text and its size, move, resize or rotate a model, or replace it "
                 "with another one before you download."),
                ("Any language, any subject", "Biology, anatomy, physics, chemistry, geography, history, "
                 "engineering — in English, Russian, Uzbek, Spanish, German and many more.")],
        "price_h": "Price",
        "price": "One 3D presentation costs ${price}. No subscription — top up your balance and pay only for the "
                 "presentations you make.",
        "examples_h": "Example 3D presentations",
        "faq_h": "Questions and answers",
        "faq": [("What is a 3D presentation?", "It is a slide deck where 3D models are part of the slides. In "
                 "PowerPoint you can rotate them, and with Morph transitions they move smoothly from slide to slide."),
                ("Which programs show the 3D models?", "PowerPoint for Microsoft 365 and PowerPoint 2019 or newer "
                 "on Windows and Mac. Other apps (Google Slides, Keynote, LibreOffice, phones) show a still picture "
                 "of the model instead, so the file still looks good everywhere."),
                ("Can I edit the presentation?", "Yes. On the site you can change every text and its size, move, "
                 "resize and rotate the 3D models or replace a model. The downloaded .pptx is a normal PowerPoint "
                 "file you can edit further."),
                ("Where do the 3D models come from?", "From open collections of museums and Sketchfab (CC0 and "
                 "CC BY) and from our own educational models. Authors are credited on the last slide, as the "
                 "licenses require."),
                ("In which languages can I make slides?", "In almost any language: write the topic and choose the "
                 "language of the slides. The site itself is in English, Russian, Kazakh and Uzbek.")],
        "more_h": "Learn more",
        "langs_h": "Other languages",
        "hero_alt": "3D presentation slide with a rotating 3D model made by 3D Slides",
    },
    "ru": {
        "title": "3D Slides — 3D презентация онлайн с настоящими 3D-моделями для PowerPoint",
        "description": "3D презентация за несколько минут: напишите тему и получите PowerPoint с настоящими 3D-моделями, "
                       "подписями и переходами Morph. Нейросеть для 3D презентаций для школы и вуза.",
        "h1": "3D презентация онлайн — нейросеть делает слайды с настоящими 3D-моделями",
        "lead": "Напишите тему на любом языке. 3D Slides напишет текст слайдов, подберёт подходящие 3D-модели и "
                "даст готовый файл PowerPoint (.pptx), где каждая модель по-настоящему вращается.",
        "cta": "Создать 3D презентацию",
        "examples_cta": "Смотреть примеры",
        "how_h": "Как это работает",
        "steps": [("Напишите тему", "Например, «Сердце человека», «Солнечная система» или «Как работает двигатель». "
                   "Выберите от 5 до 15 слайдов, оформление и объём текста."),
                  ("Нейросеть собирает 3D-слайды", "ИИ пишет понятный текст и подбирает 3D-модели из библиотеки "
                   "тысяч открытых музейных, Sketchfab и учебных моделей."),
                  ("Скачайте и выступайте", "Вы получаете файл .pptx. В PowerPoint 3D-модели вращаются и плавно "
                   "перемещаются между слайдами с помощью Morph.")],
        "why_h": "Почему презентация с 3D-моделями",
        "why": [("Настоящее 3D, а не картинки", "Каждая модель — объект 3D PowerPoint: поверните её мышью прямо во "
                 "время выступления."),
                ("Плавные переходы Morph", "Модели двигаются, увеличиваются и поворачиваются между слайдами — "
                 "презентация выглядит как анимация."),
                ("Редактирование на сайте", "Меняйте текст и его размер, двигайте, увеличивайте и вращайте модель или "
                 "замените её другой."),
                ("Любой язык и предмет", "Биология, анатомия, физика, химия, география, история, техника — на русском, "
                 "английском, казахском, узбекском и других языках.")],
        "price_h": "Цена",
        "price": "Одна 3D презентация стоит ${price}. Без подписки — пополните баланс и платите только за готовые "
                 "презентации.",
        "examples_h": "Примеры 3D презентаций",
        "faq_h": "Вопросы и ответы",
        "faq": [("Что такое 3D презентация?", "Это слайды, в которых 3D-модели — часть презентации. В PowerPoint их "
                 "можно вращать, а с переходом Morph они плавно перемещаются между слайдами."),
                ("В каких программах видны 3D-модели?", "В PowerPoint для Microsoft 365 и PowerPoint 2019 и новее на "
                 "Windows и Mac. В других программах (Google Slides, Keynote, LibreOffice, телефоны) вместо модели "
                 "показывается её изображение."),
                ("Можно ли редактировать презентацию?", "Да. На сайте можно менять любой текст и его размер, двигать, "
                 "вращать и заменять 3D-модели. Скачанный .pptx — обычный файл PowerPoint."),
                ("Откуда берутся 3D-модели?", "Из открытых коллекций музеев и Sketchfab (CC0 и CC BY) и наших учебных "
                 "моделей. Авторы указаны на последнем слайде, как требуют лицензии."),
                ("На каких языках можно сделать слайды?", "Почти на любом: напишите тему и выберите язык слайдов.")],
        "more_h": "Подробнее",
        "langs_h": "Другие языки",
        "hero_alt": "Слайд 3D презентации с вращающейся 3D-моделью, сделанный в 3D Slides",
    },
    "uz": {
        "title": "3D Slides — 3D taqdimot va 3D slayd yasash: PowerPoint uchun haqiqiy 3D modellar",
        "description": "3D taqdimot yasash bir necha daqiqada: mavzuni yozing — aylanadigan haqiqiy 3D modellar, "
                       "yozuvlar va Morph o'tishlari bor tayyor PowerPoint oling. Maktab va OTM uchun 3D slaydlar.",
        "h1": "3D taqdimot yasash — haqiqiy 3D modelli PowerPoint slaydlar",
        "lead": "Mavzuni istalgan tilda yozing. 3D Slides slayd matnini yozadi, mos 3D modellarni tanlaydi va har bir "
                "model haqiqatan aylanadigan tayyor PowerPoint (.pptx) faylini beradi.",
        "cta": "3D taqdimot yaratish",
        "examples_cta": "Namunalarni ko'rish",
        "how_h": "Qanday ishlaydi",
        "steps": [("Mavzuni yozing", "Masalan, «Inson yuragi», «Quyosh tizimi» yoki «Dvigatel qanday ishlaydi». "
                   "5 tadan 15 tagacha slayd, dizayn va matn hajmini tanlang."),
                  ("AI 3D slaydlarni yig'adi", "Sun'iy intellekt tushunarli matn yozadi va minglab ochiq muzey, "
                   "Sketchfab va o'quv modellari orasidan mos 3D modellarni tanlaydi."),
                  ("Yuklab oling va taqdim eting", ".pptx fayl olasiz. PowerPoint'da 3D modellar aylanadi va Morph "
                   "bilan slayddan slaydga silliq o'tadi.")],
        "why_h": "Nega 3D modelli taqdimot",
        "why": [("Rasm emas, haqiqiy 3D", "Har bir model PowerPoint'ning 3D ob'ekti: chiqish paytida sichqoncha bilan "
                 "aylantirib, istalgan tomondan ko'rsating."),
                ("Silliq Morph o'tishlari", "Modellar slaydlar orasida suriladi, kattalashadi va buriladi — taqdimot "
                 "animatsiyadek ko'rinadi."),
                ("Saytda tahrirlash", "Istalgan matnni va uning o'lchamini o'zgartiring, modelni suring, "
                 "kattalashtiring, aylantiring yoki boshqasiga almashtiring."),
                ("Istalgan til va fan", "Biologiya, anatomiya, fizika, kimyo, geografiya, tarix, texnika — o'zbek, "
                 "rus, ingliz va boshqa tillarda.")],
        "price_h": "Narxi",
        "price": "Bitta 3D taqdimot — ${price}. Obuna yo'q: balansni to'ldirasiz va faqat tayyor taqdimot uchun "
                 "to'laysiz.",
        "examples_h": "3D taqdimot namunalari",
        "faq_h": "Savol va javoblar",
        "faq": [("3D taqdimot nima?", "Bu 3D modellar slayd ichida turadigan taqdimot. PowerPoint'da ularni aylantirish "
                 "mumkin, Morph o'tishi bilan esa ular slayddan slaydga silliq o'tadi."),
                ("3D modellar qaysi dasturda ko'rinadi?", "Microsoft 365 PowerPoint va Windows yoki Mac'dagi "
                 "PowerPoint 2019 va undan yangilarida. Boshqa dasturlarda (Google Slides, Keynote, LibreOffice, "
                 "telefon) model o'rnida uning rasmi ko'rinadi."),
                ("Taqdimotni tahrirlasa bo'ladimi?", "Ha. Saytda har bir matnni va uning o'lchamini o'zgartirish, 3D "
                 "modellarni surish, aylantirish va almashtirish mumkin. Yuklab olingan .pptx — oddiy PowerPoint "
                 "fayli."),
                ("3D modellar qayerdan olinadi?", "Muzeylar va Sketchfab'ning ochiq to'plamlaridan (CC0 va CC BY) va "
                 "o'zimizning o'quv modellarimizdan. Mualliflar oxirgi slaydda ko'rsatiladi."),
                ("Qaysi tillarda slayd yasash mumkin?", "Deyarli istalgan tilda: mavzuni yozing va slaydlar tilini "
                 "tanlang.")],
        "more_h": "Batafsil",
        "langs_h": "Boshqa tillar",
        "hero_alt": "3D Slides'da yasalgan, aylanadigan 3D modelli taqdimot slaydi",
    },
    "kk": {
        "title": "3D Slides — 3D презентация жасау: PowerPoint үшін нағыз 3D модельдер",
        "description": "3D презентация жасау бірнеше минутта: тақырыпты жазыңыз — айналатын 3D модельдері, "
                       "жазулары және Morph ауысулары бар дайын PowerPoint алыңыз. Мектеп пен ЖОО үшін 3D слайд.",
        "h1": "3D презентация жасау — нағыз 3D модельдері бар PowerPoint слайдтары",
        "lead": "Тақырыпты кез келген тілде жазыңыз. 3D Slides слайд мәтінін жазады, сәйкес 3D модельдерді таңдайды "
                "және әр модель шынымен айналатын дайын PowerPoint (.pptx) файлын береді.",
        "cta": "3D презентация жасау",
        "examples_cta": "Үлгілерді көру",
        "how_h": "Қалай жұмыс істейді",
        "steps": [("Тақырыпты жазыңыз", "Мысалы, «Адам жүрегі», «Күн жүйесі» немесе «Қозғалтқыш қалай жұмыс істейді». "
                   "5-тен 15-ке дейін слайд, дизайн мен мәтін көлемін таңдаңыз."),
                  ("ЖИ 3D слайдтарды құрастырады", "Жасанды интеллект түсінікті мәтін жазып, мыңдаған ашық мұражай, "
                   "Sketchfab және оқу модельдерінен 3D модельдерді таңдайды."),
                  ("Жүктеп алып, көрсетіңіз", ".pptx файлын аласыз. PowerPoint-та 3D модельдер айналады және Morph "
                   "арқылы слайдтан слайдқа біркелкі ауысады.")],
        "why_h": "Неге 3D модельді презентация",
        "why": [("Сурет емес, нағыз 3D", "Әр модель — PowerPoint-тың 3D нысаны: баяндама кезінде тінтуірмен "
                 "айналдырып, кез келген жағынан көрсетіңіз."),
                ("Morph ауысулары", "Модельдер слайдтар арасында жылжып, үлкейіп, бұрылады — презентация анимация "
                 "сияқты көрінеді."),
                ("Сайтта өңдеу", "Кез келген мәтінді және оның өлшемін өзгертіңіз, модельді жылжытыңыз, "
                 "айналдырыңыз немесе басқасына ауыстырыңыз."),
                ("Кез келген тіл мен пән", "Биология, анатомия, физика, химия, география, тарих, техника — қазақ, "
                 "орыс, ағылшын және басқа тілдерде.")],
        "price_h": "Бағасы",
        "price": "Бір 3D презентация — ${price}. Жазылым жоқ: балансты толтырып, тек дайын презентация үшін төлейсіз.",
        "examples_h": "3D презентация үлгілері",
        "faq_h": "Сұрақтар мен жауаптар",
        "faq": [("3D презентация деген не?", "Бұл 3D модельдер слайдтың бір бөлігі болатын презентация. PowerPoint-та "
                 "оларды айналдыруға болады, ал Morph ауысуы оларды слайдтан слайдқа жылжытады."),
                ("3D модельдер қай бағдарламада көрінеді?", "Microsoft 365 PowerPoint және Windows не Mac-тағы "
                 "PowerPoint 2019 және жаңасында. Басқа бағдарламаларда модельдің суреті көрінеді."),
                ("Презентацияны өңдеуге бола ма?", "Иә. Сайтта әр мәтінді және оның өлшемін өзгертуге, 3D "
                 "модельдерді жылжытуға, айналдыруға және ауыстыруға болады."),
                ("3D модельдер қайдан алынады?", "Мұражайлар мен Sketchfab-тың ашық жинақтарынан (CC0 және CC BY) "
                 "және өзіміздің оқу модельдерімізден. Авторлар соңғы слайдта көрсетіледі."),
                ("Қай тілдерде слайд жасауға болады?", "Кез келген дерлік тілде: тақырыпты жазып, слайд тілін "
                 "таңдаңыз.")],
        "more_h": "Толығырақ",
        "langs_h": "Басқа тілдер",
        "hero_alt": "3D Slides жасаған, айналатын 3D моделі бар презентация слайды",
    },
    "es": {
        "title": "3D Slides — Presentación 3D con IA y modelos 3D reales para PowerPoint",
        "description": "Crea una presentación 3D en minutos: escribe un tema y recibe un PowerPoint con modelos 3D "
                       "reales que giran, etiquetas y transiciones Morph. Presentaciones con modelos 3D para clase.",
        "h1": "Presentación 3D con IA — diapositivas de PowerPoint con modelos 3D reales",
        "lead": "Escribe un tema en cualquier idioma. 3D Slides redacta las diapositivas, elige modelos 3D adecuados "
                "y te entrega un PowerPoint (.pptx) listo en el que cada modelo gira de verdad.",
        "cta": "Crear una presentación 3D",
        "examples_cta": "Ver ejemplos",
        "how_h": "Cómo funciona",
        "steps": [("Escribe tu tema", "Por ejemplo «El corazón humano», «El sistema solar» o «Cómo funciona un "
                   "motor». Elige de 5 a 15 diapositivas, un diseño y la cantidad de texto."),
                  ("La IA crea las diapositivas 3D", "La IA escribe un texto claro y elige modelos 3D de una "
                   "biblioteca con miles de modelos abiertos de museos, Sketchfab y educativos."),
                  ("Descarga y presenta", "Recibes un archivo .pptx. En PowerPoint los modelos 3D giran y se mueven "
                   "entre diapositivas con Morph.")],
        "why_h": "Por qué una presentación con modelos 3D",
        "why": [("3D real, no imágenes", "Cada modelo es un objeto 3D nativo de PowerPoint: gíralo con el ratón "
                 "durante tu exposición."),
                ("Transiciones Morph", "Los modelos se mueven, crecen y giran entre diapositivas: la presentación "
                 "parece una animación."),
                ("Edición en la web", "Cambia cualquier texto y su tamaño, mueve, gira o sustituye un modelo antes "
                 "de descargar."),
                ("Cualquier idioma y materia", "Biología, anatomía, física, química, geografía, historia, "
                 "ingeniería — en español, inglés y muchos otros idiomas.")],
        "price_h": "Precio",
        "price": "Una presentación 3D cuesta ${price}. Sin suscripción: recarga tu saldo y paga solo por las "
                 "presentaciones que creas.",
        "examples_h": "Ejemplos de presentaciones 3D",
        "faq_h": "Preguntas frecuentes",
        "faq": [("¿Qué es una presentación 3D?", "Es una presentación en la que los modelos 3D forman parte de las "
                 "diapositivas. En PowerPoint puedes girarlos y, con Morph, se desplazan suavemente."),
                ("¿Qué programas muestran los modelos 3D?", "PowerPoint de Microsoft 365 y PowerPoint 2019 o "
                 "posterior en Windows y Mac. Otras aplicaciones muestran una imagen fija del modelo."),
                ("¿Puedo editar la presentación?", "Sí. En la web puedes cambiar textos y tamaños, mover, girar y "
                 "sustituir modelos. El .pptx descargado es un archivo de PowerPoint normal."),
                ("¿De dónde salen los modelos 3D?", "De colecciones abiertas de museos y Sketchfab (CC0 y CC BY) y de "
                 "nuestros modelos educativos. Los autores aparecen en la última diapositiva."),
                ("¿En qué idiomas puedo crear diapositivas?", "En casi cualquier idioma: escribe el tema y elige el "
                 "idioma de las diapositivas.")],
        "more_h": "Más información",
        "langs_h": "Otros idiomas",
        "hero_alt": "Diapositiva de una presentación 3D con un modelo 3D giratorio creada con 3D Slides",
    },
    "de": {
        "title": "3D Slides — 3D Präsentation erstellen mit KI und echten 3D-Modellen für PowerPoint",
        "description": "3D Präsentation erstellen in Minuten: Thema eingeben und ein PowerPoint mit echten, drehbaren "
                       "3D-Modellen, Beschriftungen und Morph-Übergängen erhalten. Für Schule, Uni und Beruf.",
        "h1": "3D Präsentation erstellen — PowerPoint-Folien mit echten 3D-Modellen",
        "lead": "Schreibe ein Thema in beliebiger Sprache. 3D Slides schreibt die Folien, wählt passende 3D-Modelle "
                "und liefert eine fertige PowerPoint-Datei (.pptx), in der sich jedes Modell wirklich dreht.",
        "cta": "3D Präsentation erstellen",
        "examples_cta": "Beispiele ansehen",
        "how_h": "So funktioniert es",
        "steps": [("Thema eingeben", "Zum Beispiel „Das menschliche Herz“, „Das Sonnensystem“ oder „Wie ein Motor "
                   "funktioniert“. Wähle 5 bis 15 Folien, ein Design und die Textmenge."),
                  ("Die KI baut die 3D-Folien", "Die KI schreibt verständlichen Text und wählt 3D-Modelle aus "
                   "tausenden offenen Museums-, Sketchfab- und Lernmodellen."),
                  ("Herunterladen und präsentieren", "Du erhältst eine .pptx-Datei. In PowerPoint drehen sich die "
                   "3D-Modelle und gleiten mit Morph von Folie zu Folie.")],
        "why_h": "Warum eine Präsentation mit 3D-Modellen",
        "why": [("Echtes 3D statt Bilder", "Jedes Modell ist ein natives PowerPoint-3D-Objekt: drehe es während des "
                 "Vortrags mit der Maus."),
                ("Morph-Übergänge", "Modelle bewegen, vergrößern und drehen sich zwischen den Folien — die "
                 "Präsentation wirkt wie eine Animation."),
                ("Bearbeiten im Browser", "Ändere Texte und Schriftgröße, verschiebe, drehe oder ersetze ein Modell "
                 "vor dem Download."),
                ("Jede Sprache, jedes Fach", "Biologie, Anatomie, Physik, Chemie, Geografie, Geschichte, Technik — "
                 "auf Deutsch, Englisch und vielen weiteren Sprachen.")],
        "price_h": "Preis",
        "price": "Eine 3D-Präsentation kostet ${price}. Kein Abo — Guthaben aufladen und nur für erstellte "
                 "Präsentationen bezahlen.",
        "examples_h": "Beispiele für 3D-Präsentationen",
        "faq_h": "Fragen und Antworten",
        "faq": [("Was ist eine 3D-Präsentation?", "Eine Präsentation, in der 3D-Modelle Teil der Folien sind. In "
                 "PowerPoint lassen sie sich drehen, mit Morph gleiten sie von Folie zu Folie."),
                ("Welche Programme zeigen die 3D-Modelle?", "PowerPoint für Microsoft 365 und PowerPoint 2019 oder "
                 "neuer unter Windows und Mac. Andere Programme zeigen ein Standbild des Modells."),
                ("Kann ich die Präsentation bearbeiten?", "Ja. Auf der Website kannst du Texte und Größen ändern sowie "
                 "Modelle verschieben, drehen und ersetzen. Die .pptx ist eine normale PowerPoint-Datei."),
                ("Woher kommen die 3D-Modelle?", "Aus offenen Sammlungen von Museen und Sketchfab (CC0 und CC BY) und "
                 "aus eigenen Lernmodellen. Die Urheber stehen auf der letzten Folie."),
                ("In welchen Sprachen kann ich Folien erstellen?", "In fast jeder Sprache: Thema eingeben und die "
                 "Sprache der Folien wählen.")],
        "more_h": "Mehr erfahren",
        "langs_h": "Andere Sprachen",
        "hero_alt": "Folie einer 3D-Präsentation mit drehbarem 3D-Modell, erstellt mit 3D Slides",
    },
    "pl": {
        "title": "3D Slides — Prezentacja 3D z AI i prawdziwymi modelami 3D do PowerPointa",
        "description": "Prezentacja 3D w kilka minut: wpisz temat i pobierz PowerPoint z prawdziwymi, obracanymi "
                       "modelami 3D, podpisami i przejściami Morph. Dla szkoły, studiów i pracy.",
        "h1": "Prezentacja 3D z AI — slajdy PowerPoint z prawdziwymi modelami 3D",
        "lead": "Wpisz temat w dowolnym języku. 3D Slides napisze slajdy, dobierze modele 3D i przygotuje gotowy plik "
                "PowerPoint (.pptx), w którym każdy model naprawdę się obraca.",
        "cta": "Utwórz prezentację 3D",
        "examples_cta": "Zobacz przykłady",
        "how_h": "Jak to działa",
        "steps": [("Wpisz temat", "Na przykład „Serce człowieka”, „Układ Słoneczny” albo „Jak działa silnik”. Wybierz "
                   "od 5 do 15 slajdów, motyw i ilość tekstu."),
                  ("AI tworzy slajdy 3D", "Sztuczna inteligencja pisze czytelny tekst i wybiera modele 3D z "
                   "biblioteki tysięcy otwartych modeli muzealnych, Sketchfab i edukacyjnych."),
                  ("Pobierz i prezentuj", "Otrzymujesz plik .pptx. W PowerPoincie modele 3D obracają się i płynnie "
                   "przechodzą między slajdami dzięki Morph.")],
        "why_h": "Dlaczego prezentacja z modelami 3D",
        "why": [("Prawdziwe 3D, nie obrazki", "Każdy model to obiekt 3D PowerPointa: obróć go myszą w trakcie "
                 "wystąpienia."),
                ("Przejścia Morph", "Modele przesuwają się, rosną i obracają między slajdami — prezentacja wygląda "
                 "jak animacja."),
                ("Edycja na stronie", "Zmień tekst i jego rozmiar, przesuń, obróć lub zamień model przed pobraniem."),
                ("Każdy język i przedmiot", "Biologia, anatomia, fizyka, chemia, geografia, historia, technika — po "
                 "polsku, angielsku i w wielu innych językach.")],
        "price_h": "Cena",
        "price": "Jedna prezentacja 3D kosztuje ${price}. Bez abonamentu — doładuj saldo i płać tylko za gotowe "
                 "prezentacje.",
        "examples_h": "Przykładowe prezentacje 3D",
        "faq_h": "Pytania i odpowiedzi",
        "faq": [("Czym jest prezentacja 3D?", "To prezentacja, w której modele 3D są częścią slajdów. W PowerPoincie "
                 "można je obracać, a przejście Morph płynnie przenosi je między slajdami."),
                ("Które programy pokazują modele 3D?", "PowerPoint w Microsoft 365 oraz PowerPoint 2019 i nowszy na "
                 "Windows i Mac. Inne programy pokazują nieruchomy obraz modelu."),
                ("Czy mogę edytować prezentację?", "Tak. Na stronie zmienisz tekst i jego rozmiar, przesuniesz, "
                 "obrócisz i zamienisz modele. Pobrany .pptx to zwykły plik PowerPoint."),
                ("Skąd pochodzą modele 3D?", "Z otwartych kolekcji muzeów i Sketchfab (CC0 i CC BY) oraz z naszych "
                 "modeli edukacyjnych. Autorzy są wymienieni na ostatnim slajdzie."),
                ("W jakich językach mogę tworzyć slajdy?", "W prawie każdym: wpisz temat i wybierz język slajdów.")],
        "more_h": "Dowiedz się więcej",
        "langs_h": "Inne języki",
        "hero_alt": "Slajd prezentacji 3D z obracanym modelem 3D wykonany w 3D Slides",
    },
    "tr": {
        "title": "3D Slides — Yapay zekâ ile 3D sunum hazırlama: PowerPoint için gerçek 3D modeller",
        "description": "Birkaç dakikada 3D sunum hazırlama: konuyu yazın, dönen gerçek 3D modeller, etiketler ve Morph "
                       "geçişleri olan hazır bir PowerPoint alın. Okul, üniversite ve iş için.",
        "h1": "3D sunum hazırlama — gerçek 3D modelli PowerPoint slaytları",
        "lead": "Konuyu herhangi bir dilde yazın. 3D Slides slaytları yazar, uygun 3D modelleri seçer ve her modelin "
                "gerçekten döndüğü hazır bir PowerPoint (.pptx) dosyası verir.",
        "cta": "3D sunum oluştur",
        "examples_cta": "Örnekleri gör",
        "how_h": "Nasıl çalışır",
        "steps": [("Konuyu yazın", "Örneğin “İnsan kalbi”, “Güneş sistemi” veya “Motor nasıl çalışır”. 5 ile 15 "
                   "arasında slayt, bir tasarım ve metin miktarı seçin."),
                  ("Yapay zekâ 3D slaytları hazırlar", "Yapay zekâ anlaşılır metin yazar ve binlerce açık müze, "
                   "Sketchfab ve eğitim modeli arasından 3D modeller seçer."),
                  ("İndirin ve sunun", ".pptx dosyası alırsınız. PowerPoint'te 3D modeller döner ve Morph ile "
                   "slayttan slayda akıcı biçimde geçer.")],
        "why_h": "Neden 3D modelli sunum",
        "why": [("Resim değil, gerçek 3D", "Her model PowerPoint'in yerleşik 3D nesnesidir: sunum sırasında fareyle "
                 "döndürün."),
                ("Morph geçişleri", "Modeller slaytlar arasında hareket eder, büyür ve döner — sunum bir animasyon "
                 "gibi görünür."),
                ("Sitede düzenleme", "Metni ve boyutunu değiştirin, modeli taşıyın, döndürün veya başka bir modelle "
                 "değiştirin."),
                ("Her dil, her ders", "Biyoloji, anatomi, fizik, kimya, coğrafya, tarih, mühendislik — Türkçe, "
                 "İngilizce ve birçok dilde.")],
        "price_h": "Fiyat",
        "price": "Bir 3D sunum ${price}. Abonelik yok — bakiyenizi yükleyin, yalnızca hazırladığınız sunumlar için "
                 "ödeyin.",
        "examples_h": "3D sunum örnekleri",
        "faq_h": "Sorular ve cevaplar",
        "faq": [("3D sunum nedir?", "3D modellerin slaytların bir parçası olduğu bir sunumdur. PowerPoint'te "
                 "döndürülebilir, Morph geçişiyle slayttan slayda akıcı biçimde taşınır."),
                ("3D modeller hangi programlarda görünür?", "Microsoft 365 PowerPoint ile Windows ve Mac'te "
                 "PowerPoint 2019 ve sonrası. Diğer uygulamalar modelin sabit bir resmini gösterir."),
                ("Sunumu düzenleyebilir miyim?", "Evet. Sitede metinleri ve boyutlarını değiştirebilir, modelleri "
                 "taşıyabilir, döndürebilir ve değiştirebilirsiniz."),
                ("3D modeller nereden geliyor?", "Müzelerin ve Sketchfab'ın açık koleksiyonlarından (CC0 ve CC BY) "
                 "ve kendi eğitim modellerimizden. Yazarlar son slaytta belirtilir."),
                ("Hangi dillerde slayt hazırlayabilirim?", "Neredeyse her dilde: konuyu yazın ve slayt dilini "
                 "seçin.")],
        "more_h": "Daha fazla bilgi",
        "langs_h": "Diğer diller",
        "hero_alt": "3D Slides ile hazırlanmış, dönen 3D modelli sunum slaytı",
    },
    "fr": {
        "title": "3D Slides — Présentation 3D par IA avec de vrais modèles 3D pour PowerPoint",
        "description": "Créez une présentation 3D en quelques minutes : écrivez un sujet et obtenez un PowerPoint avec "
                       "de vrais modèles 3D qui tournent, des légendes et des transitions Morph.",
        "h1": "Présentation 3D par IA — des diapositives PowerPoint avec de vrais modèles 3D",
        "lead": "Écrivez un sujet dans n'importe quelle langue. 3D Slides rédige les diapositives, choisit des modèles "
                "3D adaptés et vous donne un PowerPoint (.pptx) prêt où chaque modèle tourne vraiment.",
        "cta": "Créer une présentation 3D",
        "examples_cta": "Voir les exemples",
        "how_h": "Comment ça marche",
        "steps": [("Écrivez votre sujet", "Par exemple « Le cœur humain », « Le système solaire » ou « Comment "
                   "fonctionne un moteur ». Choisissez de 5 à 15 diapositives, un thème et la quantité de texte."),
                  ("L'IA crée les diapositives 3D", "L'IA rédige un texte clair et choisit des modèles 3D parmi des "
                   "milliers de modèles ouverts de musées, de Sketchfab et pédagogiques."),
                  ("Téléchargez et présentez", "Vous obtenez un fichier .pptx. Dans PowerPoint, les modèles 3D "
                   "tournent et glissent d'une diapositive à l'autre avec Morph.")],
        "why_h": "Pourquoi une présentation avec des modèles 3D",
        "why": [("De la vraie 3D, pas des images", "Chaque modèle est un objet 3D natif de PowerPoint : faites-le "
                 "tourner à la souris pendant votre exposé."),
                ("Transitions Morph", "Les modèles se déplacent, grandissent et pivotent entre les diapositives."),
                ("Modification en ligne", "Modifiez les textes et leur taille, déplacez, faites pivoter ou remplacez "
                 "un modèle avant de télécharger."),
                ("Toutes les langues et matières", "Biologie, anatomie, physique, chimie, géographie, histoire, "
                 "technique — en français, anglais et bien d'autres langues.")],
        "price_h": "Prix",
        "price": "Une présentation 3D coûte ${price}. Sans abonnement : rechargez votre solde et payez seulement les "
                 "présentations créées.",
        "examples_h": "Exemples de présentations 3D",
        "faq_h": "Questions fréquentes",
        "faq": [("Qu'est-ce qu'une présentation 3D ?", "Une présentation dans laquelle les modèles 3D font partie des "
                 "diapositives. Dans PowerPoint, on peut les faire tourner ; avec Morph, ils glissent d'une "
                 "diapositive à l'autre."),
                ("Quels logiciels affichent les modèles 3D ?", "PowerPoint pour Microsoft 365 et PowerPoint 2019 ou "
                 "plus récent sous Windows et Mac. Les autres logiciels affichent une image fixe du modèle."),
                ("Puis-je modifier la présentation ?", "Oui. Sur le site, vous pouvez modifier les textes et leur "
                 "taille, déplacer, faire pivoter et remplacer les modèles."),
                ("D'où viennent les modèles 3D ?", "De collections ouvertes de musées et de Sketchfab (CC0 et CC BY) "
                 "et de nos modèles pédagogiques. Les auteurs sont cités sur la dernière diapositive."),
                ("Dans quelles langues puis-je créer des diapositives ?", "Dans presque toutes : écrivez le sujet et "
                 "choisissez la langue des diapositives.")],
        "more_h": "En savoir plus",
        "langs_h": "Autres langues",
        "hero_alt": "Diapositive d'une présentation 3D avec un modèle 3D rotatif créée avec 3D Slides",
    },
    "it": {
        "title": "3D Slides — Presentazione 3D con IA e veri modelli 3D per PowerPoint",
        "description": "Crea una presentazione 3D in pochi minuti: scrivi un argomento e ricevi un PowerPoint con veri "
                       "modelli 3D che ruotano, etichette e transizioni Morph. Per scuola, università e lavoro.",
        "h1": "Presentazione 3D con IA — slide PowerPoint con veri modelli 3D",
        "lead": "Scrivi un argomento in qualsiasi lingua. 3D Slides scrive le slide, sceglie i modelli 3D adatti e ti "
                "consegna un PowerPoint (.pptx) pronto in cui ogni modello ruota davvero.",
        "cta": "Crea una presentazione 3D",
        "examples_cta": "Guarda gli esempi",
        "how_h": "Come funziona",
        "steps": [("Scrivi l'argomento", "Per esempio «Il cuore umano», «Il sistema solare» o «Come funziona un "
                   "motore». Scegli da 5 a 15 slide, un tema e la quantità di testo."),
                  ("L'IA crea le slide 3D", "L'IA scrive un testo chiaro e sceglie modelli 3D tra migliaia di modelli "
                   "aperti di musei, Sketchfab e didattici."),
                  ("Scarica e presenta", "Ricevi un file .pptx. In PowerPoint i modelli 3D ruotano e scorrono tra le "
                   "slide con Morph.")],
        "why_h": "Perché una presentazione con modelli 3D",
        "why": [("Vero 3D, non immagini", "Ogni modello è un oggetto 3D nativo di PowerPoint: ruotalo con il mouse "
                 "mentre presenti."),
                ("Transizioni Morph", "I modelli si spostano, crescono e ruotano tra le slide."),
                ("Modifica sul sito", "Cambia testi e dimensioni, sposta, ruota o sostituisci un modello prima di "
                 "scaricare."),
                ("Ogni lingua e materia", "Biologia, anatomia, fisica, chimica, geografia, storia, ingegneria — in "
                 "italiano, inglese e molte altre lingue.")],
        "price_h": "Prezzo",
        "price": "Una presentazione 3D costa ${price}. Nessun abbonamento: ricarica il saldo e paga solo le "
                 "presentazioni che crei.",
        "examples_h": "Esempi di presentazioni 3D",
        "faq_h": "Domande e risposte",
        "faq": [("Che cos'è una presentazione 3D?", "Una presentazione in cui i modelli 3D fanno parte delle slide. In "
                 "PowerPoint si possono ruotare e con Morph scorrono da una slide all'altra."),
                ("Quali programmi mostrano i modelli 3D?", "PowerPoint per Microsoft 365 e PowerPoint 2019 o successivo "
                 "su Windows e Mac. Gli altri programmi mostrano un'immagine fissa del modello."),
                ("Posso modificare la presentazione?", "Sì. Sul sito puoi cambiare testi e dimensioni, spostare, "
                 "ruotare e sostituire i modelli."),
                ("Da dove vengono i modelli 3D?", "Da collezioni aperte di musei e Sketchfab (CC0 e CC BY) e dai nostri "
                 "modelli didattici. Gli autori sono citati nell'ultima slide."),
                ("In quali lingue posso creare le slide?", "In quasi tutte: scrivi l'argomento e scegli la lingua "
                 "delle slide.")],
        "more_h": "Scopri di più",
        "langs_h": "Altre lingue",
        "hero_alt": "Slide di una presentazione 3D con un modello 3D rotante creata con 3D Slides",
    },
}


# Kalit so'z sahifalari. `group` — bir mavzuning boshqa tillardagi sahifalari (hreflang); guruhsizlari yakka.
# `examples` — sahifada ko'rsatiladigan namunalar (webapp/g3d_examples.py dagi slug).
PAGES = {
    "/3d-presentation-maker": {
        "lang": "en", "group": "maker",
        "title": "3D Presentation Maker — AI that makes PowerPoint slides with 3D models | 3D Slides",
        "description": "Online 3D presentation maker: type a topic and AI builds a PowerPoint with real rotating 3D "
                       "models, labels and Morph transitions. Free first presentation, then $2.",
        "h1": "3D presentation maker with AI",
        "intro": [
            "A good 3D presentation used to mean hours in Blender or a paid design studio. 3D Slides makes it a "
            "two-minute job: you write what the talk is about, choose how many slides you need, and the AI builds a "
            "complete PowerPoint deck in which real 3D models sit next to your text.",
            "The models are not screenshots. Each one is a native PowerPoint 3D object, so during the talk you can "
            "drag it to turn a heart, a planet or an engine and show it from any side. Morph transitions move the "
            "model smoothly from slide to slide, which makes even a short school report look like an animation.",
        ],
        "sections": [
            ("What the AI does for you",
             "It plans the structure of the talk, writes short and clear slide text in the language you choose, finds "
             "fitting models in a library of thousands of open 3D models (museum scans, Sketchfab CC0 and CC BY "
             "models, and our own educational models), places them so they never cover the text and adds labels to "
             "the important parts. The last slide credits every model author, as the licenses require."),
            ("Who uses a 3D presentation maker",
             "Students make biology, anatomy, chemistry and geography reports that teachers remember. Teachers "
             "prepare lessons about cells, molecules, volcanoes or the solar system in minutes. Engineers and sales "
             "teams show products and machines in 3D without a 3D artist. The deck works for any subject, from history "
             "to physics."),
            ("Edit before you download",
             "Open the finished deck on the site to change any text and its size, move, resize or rotate a model, or "
             "swap it for another model on the same topic. The changes go straight into the .pptx file, so what you "
             "see on the site is what PowerPoint shows."),
        ],
        "faq": [
            ("Is the 3D presentation maker free?", "Your first presentation is free. After that one deck costs $2, "
             "with no subscription."),
            ("Do I need PowerPoint?", "The 3D models rotate in PowerPoint for Microsoft 365 and PowerPoint 2019 or "
             "newer. Google Slides, Keynote and phones show a still image of each model, so the file opens everywhere."),
            ("How long does it take?", "Usually two to four minutes for 10 slides. You get a notification when the "
             "deck is ready."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "volcano-3d-presentation"],
    },
    "/powerpoint-3d-models": {
        "lang": "en", "group": "",
        "title": "PowerPoint 3D Models — ready slides with rotating 3D objects | 3D Slides",
        "description": "Add 3D models to PowerPoint without searching and importing files: 3D Slides builds slides "
                       "with ready, labelled 3D models and Morph animation for any topic.",
        "h1": "3D models in PowerPoint — without importing anything",
        "intro": [
            "PowerPoint can show real 3D models: you can rotate them with the mouse, and the Morph transition can "
            "fly them across slides. The hard part is finding a model that fits your topic, converting it to the right "
            "format, sizing it and making it look good next to the text.",
            "3D Slides does that part for you. Write a topic and you get a finished deck in which every slide already "
            "has a matching 3D model, placed, lit and labelled, together with clear slide text.",
        ],
        "sections": [
            ("How 3D models work in PowerPoint",
             "PowerPoint stores a 3D model as a GLB file inside the .pptx together with a still picture of it. "
             "PowerPoint for Microsoft 365 and PowerPoint 2019 or newer render the model live, so you can turn it "
             "during the talk; other programs show the picture. With the Morph transition the same model moves, "
             "grows or turns between two slides, which looks like a smooth animation."),
            ("Where the models come from",
             "Our library holds thousands of open models: museum scans, Sketchfab models under CC0 and CC BY licenses, "
             "and educational models we build ourselves, such as cells, molecules, geometric shapes and planets. The "
             "AI picks models by the meaning of each slide, not only by keywords, and credits the authors on the last "
             "slide."),
            ("Change the model if you want another",
             "In the online editor you can move, resize and rotate any model, or replace it with another one from "
             "the same topic. Text stays editable too, including its size."),
        ],
        "faq": [
            ("Can I use the models in my own PowerPoint file?", "Yes. Download the deck and copy any slide or model "
             "into your own presentation; keep the author credit for CC BY models."),
            ("Why does my model look like a picture?", "Your program does not support 3D models (for example "
             "Google Slides or an old PowerPoint). Open the file in PowerPoint for Microsoft 365 to rotate it."),
            ("How much does it cost?", "The first presentation is free, then $2 per presentation."),
        ],
        "examples": ["dna-3d-presentation", "molecules-3d-presentation", "geometric-shapes-3d-presentation"],
    },
    "/ru/3d-prezentaciya": {
        "lang": "ru", "group": "maker",
        "title": "3D презентация онлайн — нейросеть делает слайды с 3D-моделями | 3D Slides",
        "description": "Сделать 3D презентацию онлайн: напишите тему, и нейросеть соберёт PowerPoint с вращающимися "
                       "3D-моделями, подписями и переходами Morph. Первая презентация бесплатно.",
        "h1": "3D презентация онлайн с помощью нейросети",
        "intro": [
            "Раньше 3D презентация означала часы работы в Blender или заказ у дизайнера. В 3D Slides это занимает "
            "пару минут: напишите тему, выберите количество слайдов, и нейросеть соберёт готовую презентацию "
            "PowerPoint, в которой рядом с текстом стоят настоящие 3D-модели.",
            "Модели — не картинки. Каждая из них — объект 3D PowerPoint: во время выступления её можно повернуть "
            "мышью и показать сердце, планету или двигатель с любой стороны. Переходы Morph плавно перемещают модель "
            "между слайдами, и даже короткий доклад выглядит как анимация.",
        ],
        "sections": [
            ("Что делает нейросеть",
             "Она продумывает структуру доклада, пишет короткий и понятный текст на выбранном языке, подбирает "
             "подходящие модели из библиотеки тысяч открытых 3D-моделей (музейные сканы, модели Sketchfab с "
             "лицензиями CC0 и CC BY, наши учебные модели), располагает их так, чтобы они не закрывали текст, и "
             "подписывает важные части. На последнем слайде указаны авторы моделей."),
            ("Для кого 3D презентации",
             "Школьники и студенты делают доклады по биологии, анатомии, химии и географии, которые запоминаются. "
             "Учителя готовят уроки о клетке, молекулах, вулканах или Солнечной системе за несколько минут. "
             "Инженеры показывают оборудование и изделия в 3D без 3D-дизайнера."),
            ("Редактирование перед скачиванием",
             "Откройте готовую презентацию на сайте: измените любой текст и его размер, передвиньте, увеличьте или "
             "поверните модель либо замените её другой моделью по той же теме. Изменения сразу сохраняются в файл "
             ".pptx."),
        ],
        "faq": [
            ("Сколько стоит 3D презентация?", "Первая презентация бесплатна, дальше — $2 за презентацию, без "
             "подписки."),
            ("Нужен ли PowerPoint?", "3D-модели вращаются в PowerPoint для Microsoft 365 и PowerPoint 2019 и новее. "
             "В Google Slides, Keynote и на телефоне вместо модели видно её изображение."),
            ("Сколько ждать?", "Обычно 2–4 минуты на 10 слайдов. Когда презентация готова, придёт уведомление."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "dna-3d-presentation"],
    },
    "/uz/3d-taqdimot": {
        "lang": "uz", "group": "maker",
        "title": "3D taqdimot yasash onlayn — AI 3D modelli PowerPoint tayyorlaydi | 3D Slides",
        "description": "3D taqdimot yasash: mavzuni yozing, sun'iy intellekt aylanadigan 3D modellar, yozuvlar va "
                       "Morph o'tishlari bor PowerPoint tayyorlaydi. Birinchi taqdimot bepul.",
        "h1": "3D taqdimot yasash — sun'iy intellekt yordamida",
        "intro": [
            "Ilgari 3D taqdimot uchun Blender'da soatlab ishlash yoki dizaynerga buyurtma berish kerak edi. "
            "3D Slides'da bu bir-ikki daqiqa: mavzuni yozasiz, slaydlar sonini tanlaysiz va sun'iy intellekt matn "
            "yonida haqiqiy 3D modellar turgan tayyor PowerPoint taqdimotini yig'ib beradi.",
            "Modellar rasm emas. Har biri PowerPoint'ning 3D ob'ekti: chiqish paytida sichqoncha bilan aylantirib, "
            "yurak, sayyora yoki dvigatelni istalgan tomondan ko'rsatasiz. Morph o'tishlari modelni slayddan slaydga "
            "silliq olib o'tadi — qisqa referat taqdimoti ham animatsiyadek ko'rinadi.",
        ],
        "sections": [
            ("Sun'iy intellekt nima qiladi",
             "Taqdimot tuzilishini o'ylaydi, tanlangan tilda qisqa va tushunarli matn yozadi, minglab ochiq 3D "
             "modellar (muzey skanlari, CC0 va CC BY litsenziyali Sketchfab modellari, o'zimizning o'quv modellarimiz) "
             "orasidan mosini tanlaydi, matnni to'smaydigan joyga qo'yadi va muhim qismlarini yozib chiqadi. "
             "Oxirgi slaydda model mualliflari ko'rsatiladi."),
            ("3D taqdimot kimlarga kerak",
             "Maktab o'quvchilari va talabalar biologiya, anatomiya, kimyo, geografiya bo'yicha esda qoladigan "
             "taqdimot qiladi. O'qituvchilar hujayra, molekula, vulqon yoki Quyosh tizimi haqida darsni bir necha "
             "daqiqada tayyorlaydi. Muhandislar uskuna va mahsulotlarni 3D dizaynersiz ko'rsatadi."),
            ("Yuklab olishdan oldin tahrirlang",
             "Tayyor taqdimotni saytda oching: istalgan matnni va uning o'lchamini o'zgartiring, modelni suring, "
             "kattalashtiring, aylantiring yoki shu mavzudagi boshqa modelga almashtiring. O'zgarishlar darhol .pptx "
             "fayliga yoziladi."),
        ],
        "faq": [
            ("3D taqdimot narxi qancha?", "Birinchi taqdimot bepul, keyingilari — bittasi $2, obunasiz."),
            ("PowerPoint kerakmi?", "3D modellar Microsoft 365 PowerPoint va PowerPoint 2019 hamda undan yangilarida "
             "aylanadi. Google Slides, Keynote va telefonda model o'rnida uning rasmi ko'rinadi."),
            ("Qancha kutish kerak?", "Odatda 10 slayd uchun 2–4 daqiqa. Taqdimot tayyor bo'lganda xabar keladi."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "volcano-3d-presentation"],
    },
    "/uz/3d-slayd": {
        "lang": "uz", "group": "",
        "title": "3D slayd — PowerPoint'da aylanadigan 3D modelli slaydlar | 3D Slides",
        "description": "3D slayd yasash: har bir slaydda mavzuga mos, yozuvli va aylanadigan 3D model. Slaydlarni "
                       "saytda tahrirlang va .pptx qilib yuklab oling.",
        "h1": "3D slayd — har bir slaydda haqiqiy 3D model",
        "intro": [
            "3D slayd — bu oddiy rasm o'rniga haqiqiy 3D model turgan PowerPoint slaydi. Modelni sichqoncha bilan "
            "aylantirish, kattalashtirish va Morph o'tishi bilan keyingi slaydga silliq olib o'tish mumkin.",
            "3D Slides har bir slayd uchun modelni o'zi tanlaydi: «Hujayra» slaydida hujayra, «Vulqon» slaydida "
            "vulqon, «DNK» slaydida qo'sh spiral. Siz faqat mavzu va slaydlar sonini yozasiz.",
        ],
        "sections": [
            ("Slayd turlari",
             "Muqova slaydida katta model va sarlavha, keyingi slaydlarda model chapda yoki o'ngda, matn yonida "
             "turadi. Raqamlar slaydi, uch qismli taqqoslash slaydi va xulosa slaydi ham bor. Model matnni hech "
             "qachon to'smaydi, muhim qismlari esa yozuv bilan ko'rsatiladi."),
            ("Dizayn va matn hajmi",
             "O'ndan ortiq yorug' va rangli dizayn mavzusidan birini tanlang yoki avtomatik tanlovga qo'ying. Matn "
             "hajmini ham tanlaysiz: qisqa, o'rtacha yoki batafsil. Matn istalgan tilda yoziladi — o'zbek, rus, "
             "ingliz va boshqalar."),
            ("Slaydni saytda o'zgartirish",
             "Har bir slaydda matnni bosib o'zgartirasiz, A− va A+ bilan o'lchamini tanlaysiz, modelni surib, "
             "burchagidan tortib kattalashtirasiz yoki boshqa modelga almashtirasiz. Saytda ko'rgan narsangiz "
             "PowerPoint'da ham xuddi shunday chiqadi."),
        ],
        "faq": [
            ("3D slaydni Google Slides'da ochsa bo'ladimi?", "Ha, fayl ochiladi, lekin u yerda model aylanmaydi — uning "
             "rasmi ko'rinadi. Aylantirish uchun PowerPoint'dan foydalaning."),
            ("Nechta slayd qilish mumkin?", "5, 8, 10, 12 yoki 15 ta slayd."),
            ("Narxi qancha?", "Birinchi taqdimot bepul, keyin bittasi $2."),
        ],
        "examples": ["dna-3d-presentation", "geometric-shapes-3d-presentation", "molecules-3d-presentation"],
    },
    "/kk/3d-prezentaciya": {
        "lang": "kk", "group": "maker",
        "title": "3D презентация жасау онлайн — ЖИ 3D модельді PowerPoint жасайды | 3D Slides",
        "description": "3D презентация жасау: тақырыпты жазыңыз, жасанды интеллект айналатын 3D модельдері, "
                       "жазулары және Morph ауысулары бар PowerPoint дайындайды. Алғашқы презентация тегін.",
        "h1": "3D презентация жасау — жасанды интеллект көмегімен",
        "intro": [
            "Бұрын 3D презентация үшін Blender-де сағаттап отыру немесе дизайнерге тапсырыс беру керек еді. "
            "3D Slides-та бұл бір-екі минут: тақырыпты жазып, слайд санын таңдайсыз, ал жасанды интеллект мәтін "
            "жанында нағыз 3D модельдер тұрған дайын PowerPoint презентациясын жасайды.",
            "Модельдер сурет емес. Әрқайсысы — PowerPoint-тың 3D нысаны: баяндама кезінде тінтуірмен айналдырып, "
            "жүректі, ғаламшарды немесе қозғалтқышты кез келген жағынан көрсетесіз. Morph ауысулары модельді "
            "слайдтан слайдқа біркелкі жылжытады.",
        ],
        "sections": [
            ("Жасанды интеллект не істейді",
             "Баяндаманың құрылымын ойластырады, таңдалған тілде қысқа әрі түсінікті мәтін жазады, мыңдаған ашық 3D "
             "модельдер (мұражай сканерлері, CC0 және CC BY лицензиялы Sketchfab модельдері, біздің оқу "
             "модельдеріміз) ішінен сәйкесін таңдайды және маңызды бөліктерін жазып көрсетеді. Соңғы слайдта "
             "модель авторлары көрсетіледі."),
            ("3D презентация кімге керек",
             "Оқушылар мен студенттер биология, анатомия, химия және география бойынша есте қалатын баяндама "
             "жасайды. Мұғалімдер жасуша, молекула, жанартау немесе Күн жүйесі туралы сабақты бірнеше минутта "
             "дайындайды. Инженерлер құрал-жабдықты 3D дизайнерсіз көрсетеді."),
            ("Жүктеп алмас бұрын өңдеңіз",
             "Дайын презентацияны сайтта ашыңыз: кез келген мәтінді және оның өлшемін өзгертіңіз, модельді "
             "жылжытыңыз, үлкейтіңіз, айналдырыңыз немесе сол тақырыптағы басқа модельге ауыстырыңыз."),
        ],
        "faq": [
            ("3D презентация қанша тұрады?", "Алғашқы презентация тегін, кейін біреуі $2, жазылымсыз."),
            ("PowerPoint керек пе?", "3D модельдер Microsoft 365 PowerPoint және PowerPoint 2019 пен жаңасында "
             "айналады. Google Slides пен телефонда модельдің суреті көрінеді."),
            ("Қанша күту керек?", "Әдетте 10 слайдқа 2–4 минут. Презентация дайын болғанда хабарлама келеді."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "volcano-3d-presentation"],
    },
    "/es/presentacion-3d": {
        "lang": "es", "group": "maker",
        "title": "Presentación 3D con IA — diapositivas de PowerPoint con modelos 3D | 3D Slides",
        "description": "Haz una presentación 3D online: escribe un tema y la IA crea un PowerPoint con modelos 3D "
                       "que giran, etiquetas y transiciones Morph. La primera presentación es gratis.",
        "h1": "Presentación 3D online con inteligencia artificial",
        "intro": [
            "Antes, una presentación 3D significaba horas en Blender o pagar a un diseñador. Con 3D Slides es cuestión "
            "de un par de minutos: escribes el tema, eliges cuántas diapositivas necesitas y la IA crea un "
            "PowerPoint completo con modelos 3D reales junto al texto.",
            "Los modelos no son imágenes. Cada uno es un objeto 3D nativo de PowerPoint: durante la exposición puedes "
            "girar con el ratón un corazón, un planeta o un motor y mostrarlo desde cualquier lado. Las transiciones "
            "Morph mueven el modelo con suavidad de una diapositiva a otra.",
        ],
        "sections": [
            ("Qué hace la IA por ti",
             "Planifica la estructura, escribe textos breves y claros en el idioma que elijas, busca modelos adecuados "
             "en una biblioteca de miles de modelos 3D abiertos (escaneos de museos, modelos de Sketchfab con licencia "
             "CC0 y CC BY y nuestros modelos educativos), los coloca sin tapar el texto y etiqueta las partes "
             "importantes. La última diapositiva cita a los autores."),
            ("Para quién es",
             "Estudiantes que preparan trabajos de biología, anatomía, química o geografía; profesores que crean una "
             "clase sobre la célula, las moléculas, los volcanes o el sistema solar en minutos; equipos técnicos que "
             "muestran productos y máquinas en 3D sin un artista 3D."),
            ("Edita antes de descargar",
             "Abre la presentación en la web: cambia cualquier texto y su tamaño, mueve, amplía o gira un modelo, o "
             "sustitúyelo por otro del mismo tema. Los cambios se guardan directamente en el archivo .pptx."),
        ],
        "faq": [
            ("¿Cuánto cuesta una presentación 3D?", "La primera es gratis; después, $2 por presentación, sin "
             "suscripción."),
            ("¿Necesito PowerPoint?", "Los modelos giran en PowerPoint de Microsoft 365 y PowerPoint 2019 o "
             "posterior. Google Slides, Keynote y los móviles muestran una imagen fija del modelo."),
            ("¿Cuánto tarda?", "Normalmente de 2 a 4 minutos para 10 diapositivas. Te avisamos cuando está lista."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "volcano-3d-presentation"],
    },
    "/de/3d-praesentation": {
        "lang": "de", "group": "maker",
        "title": "3D Präsentation erstellen mit KI — PowerPoint-Folien mit 3D-Modellen | 3D Slides",
        "description": "3D Präsentation online erstellen: Thema eingeben, die KI baut ein PowerPoint mit drehbaren "
                       "3D-Modellen, Beschriftungen und Morph-Übergängen. Die erste Präsentation ist kostenlos.",
        "h1": "3D Präsentation erstellen — mit künstlicher Intelligenz",
        "intro": [
            "Früher bedeutete eine 3D-Präsentation Stunden in Blender oder einen teuren Designer. Mit 3D Slides "
            "dauert es zwei Minuten: Du gibst das Thema ein, wählst die Anzahl der Folien, und die KI erstellt eine "
            "fertige PowerPoint-Präsentation mit echten 3D-Modellen neben dem Text.",
            "Die Modelle sind keine Bilder. Jedes ist ein natives 3D-Objekt in PowerPoint: Während des Vortrags drehst "
            "du ein Herz, einen Planeten oder einen Motor mit der Maus und zeigst ihn von allen Seiten. "
            "Morph-Übergänge bewegen das Modell fließend von Folie zu Folie.",
        ],
        "sections": [
            ("Was die KI für dich erledigt",
             "Sie plant den Aufbau, schreibt kurze, verständliche Folientexte in der gewählten Sprache, sucht passende "
             "Modelle aus tausenden offenen 3D-Modellen (Museumsscans, Sketchfab-Modelle unter CC0 und CC BY, eigene "
             "Lernmodelle), platziert sie so, dass sie keinen Text verdecken, und beschriftet wichtige Teile. Die "
             "letzte Folie nennt alle Urheber."),
            ("Für wen sich das lohnt",
             "Schüler und Studierende erstellen Referate in Biologie, Anatomie, Chemie oder Erdkunde, die im "
             "Gedächtnis bleiben. Lehrkräfte bereiten eine Stunde über Zellen, Moleküle, Vulkane oder das "
             "Sonnensystem in Minuten vor. Technikteams zeigen Produkte und Maschinen in 3D."),
            ("Vor dem Download bearbeiten",
             "Öffne die Präsentation auf der Website: Texte und Schriftgröße ändern, Modelle verschieben, vergrößern, "
             "drehen oder durch ein anderes Modell zum selben Thema ersetzen. Alles wird direkt in der .pptx "
             "gespeichert."),
        ],
        "faq": [
            ("Was kostet eine 3D-Präsentation?", "Die erste ist kostenlos, danach $2 pro Präsentation, ohne Abo."),
            ("Brauche ich PowerPoint?", "Die Modelle drehen sich in PowerPoint für Microsoft 365 und PowerPoint 2019 "
             "oder neuer. Google Slides, Keynote und Smartphones zeigen ein Standbild."),
            ("Wie lange dauert es?", "Meist 2 bis 4 Minuten für 10 Folien. Du wirst benachrichtigt, wenn sie fertig "
             "ist."),
        ],
        "examples": ["solar-system-3d-presentation", "dna-3d-presentation", "volcano-3d-presentation"],
    },
    "/pl/prezentacja-3d": {
        "lang": "pl", "group": "maker",
        "title": "Prezentacja 3D z AI — slajdy PowerPoint z modelami 3D | 3D Slides",
        "description": "Zrób prezentację 3D online: wpisz temat, a AI przygotuje PowerPoint z obracanymi modelami 3D, "
                       "podpisami i przejściami Morph. Pierwsza prezentacja za darmo.",
        "h1": "Prezentacja 3D online ze sztuczną inteligencją",
        "intro": [
            "Kiedyś prezentacja 3D oznaczała godziny w Blenderze albo płatnego grafika. W 3D Slides to kwestia dwóch "
            "minut: wpisujesz temat, wybierasz liczbę slajdów, a AI tworzy gotowy plik PowerPoint, w którym obok "
            "tekstu stoją prawdziwe modele 3D.",
            "Modele nie są obrazkami. Każdy to obiekt 3D PowerPointa: podczas wystąpienia obrócisz myszą serce, "
            "planetę albo silnik i pokażesz je z każdej strony. Przejścia Morph płynnie przenoszą model między "
            "slajdami.",
        ],
        "sections": [
            ("Co robi za ciebie AI",
             "Planuje strukturę, pisze krótkie i zrozumiałe teksty w wybranym języku, dobiera modele z biblioteki "
             "tysięcy otwartych modeli 3D (skany muzealne, modele Sketchfab na licencjach CC0 i CC BY, nasze modele "
             "edukacyjne), ustawia je tak, by nie zasłaniały tekstu, i podpisuje ważne części. Na ostatnim slajdzie "
             "są autorzy modeli."),
            ("Dla kogo",
             "Uczniowie i studenci robią zapadające w pamięć prezentacje z biologii, anatomii, chemii i geografii. "
             "Nauczyciele w kilka minut przygotują lekcję o komórce, cząsteczkach, wulkanach czy Układzie "
             "Słonecznym. Zespoły techniczne pokazują produkty i maszyny w 3D."),
            ("Edytuj przed pobraniem",
             "Otwórz prezentację na stronie: zmień dowolny tekst i jego rozmiar, przesuń, powiększ lub obróć model "
             "albo zamień go na inny z tego samego tematu. Zmiany od razu trafiają do pliku .pptx."),
        ],
        "faq": [
            ("Ile kosztuje prezentacja 3D?", "Pierwsza jest darmowa, kolejne po $2, bez abonamentu."),
            ("Czy potrzebuję PowerPointa?", "Modele obracają się w PowerPoincie Microsoft 365 i PowerPoincie 2019 lub "
             "nowszym. Google Slides, Keynote i telefony pokazują nieruchomy obraz modelu."),
            ("Ile to trwa?", "Zwykle 2–4 minuty dla 10 slajdów. Dostaniesz powiadomienie, gdy będzie gotowa."),
        ],
        "examples": ["solar-system-3d-presentation", "animal-cell-3d-presentation", "geometric-shapes-3d-presentation"],
    },
    "/tr/3d-sunum": {
        "lang": "tr", "group": "maker",
        "title": "3D Sunum Hazırlama — yapay zekâ ile 3D modelli PowerPoint | 3D Slides",
        "description": "Online 3D sunum hazırlama: konuyu yazın, yapay zekâ dönen 3D modeller, etiketler ve Morph "
                       "geçişleri olan bir PowerPoint hazırlasın. İlk sunum ücretsiz.",
        "h1": "Yapay zekâ ile 3D sunum hazırlama",
        "intro": [
            "Eskiden 3D sunum, Blender'da saatler ya da ücretli bir tasarımcı demekti. 3D Slides ile iki dakika "
            "yeterli: konuyu yazarsınız, slayt sayısını seçersiniz ve yapay zekâ metnin yanında gerçek 3D modellerin "
            "durduğu hazır bir PowerPoint sunumu oluşturur.",
            "Modeller resim değildir. Her biri PowerPoint'in yerleşik 3D nesnesidir: sunum sırasında bir kalbi, "
            "gezegeni veya motoru fareyle döndürüp her yönden gösterirsiniz. Morph geçişleri modeli slayttan slayda "
            "akıcı biçimde taşır.",
        ],
        "sections": [
            ("Yapay zekâ sizin için ne yapar",
             "Sunumun yapısını planlar, seçtiğiniz dilde kısa ve anlaşılır metinler yazar, binlerce açık 3D model "
             "(müze taramaları, CC0 ve CC BY lisanslı Sketchfab modelleri, kendi eğitim modellerimiz) arasından "
             "uygun olanları seçer, metni kapatmayacak şekilde yerleştirir ve önemli kısımları etiketler. Son slaytta "
             "model yazarları yer alır."),
            ("Kimler için",
             "Öğrenciler biyoloji, anatomi, kimya ve coğrafya ödevlerini akılda kalıcı hâle getirir. Öğretmenler "
             "hücre, moleküller, volkanlar veya Güneş sistemi dersini dakikalar içinde hazırlar. Teknik ekipler ürün "
             "ve makineleri 3D tasarımcı olmadan gösterir."),
            ("İndirmeden önce düzenleyin",
             "Sunumu sitede açın: metni ve boyutunu değiştirin, modeli taşıyın, büyütün, döndürün veya aynı konudaki "
             "başka bir modelle değiştirin. Değişiklikler doğrudan .pptx dosyasına kaydedilir."),
        ],
        "faq": [
            ("3D sunum ne kadar?", "İlk sunum ücretsiz, sonrası sunum başına $2, abonelik yok."),
            ("PowerPoint gerekli mi?", "Modeller Microsoft 365 PowerPoint ve PowerPoint 2019 ve sonrasında döner. "
             "Google Slides, Keynote ve telefonlar modelin sabit resmini gösterir."),
            ("Ne kadar sürer?", "10 slayt için genellikle 2–4 dakika. Hazır olduğunda bildirim gelir."),
        ],
        "examples": ["solar-system-3d-presentation", "dna-3d-presentation", "volcano-3d-presentation"],
    },
}

# Kichik yozuvlar (kalit so'z va namuna sahifalari uchun).
UI = {
    "en": {"home": "Home", "examples": "Examples", "download": "Download .pptx", "slides": "Slides",
           "models": "3D models in this deck", "make_own": "Make your own 3D presentation",
           "all_examples": "All examples", "open": "Open example", "hint": "Open in English"},
    "ru": {"home": "Главная", "examples": "Примеры", "hint": "Открыть на русском"},
    "uz": {"home": "Bosh sahifa", "examples": "Namunalar", "hint": "O'zbekcha ochish"},
    "kk": {"home": "Басты бет", "examples": "Үлгілер", "hint": "Қазақша ашу"},
    "es": {"home": "Inicio", "examples": "Ejemplos", "hint": "Ver en español"},
    "de": {"home": "Startseite", "examples": "Beispiele", "hint": "Auf Deutsch öffnen"},
    "pl": {"home": "Strona główna", "examples": "Przykłady", "hint": "Otwórz po polsku"},
    "tr": {"home": "Ana sayfa", "examples": "Örnekler", "hint": "Türkçe aç"},
    "fr": {"home": "Accueil", "examples": "Exemples", "hint": "Voir en français"},
    "it": {"home": "Home", "examples": "Esempi", "hint": "Apri in italiano"},
}
