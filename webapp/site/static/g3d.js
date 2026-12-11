/* 3D Slides — chet elliklar oynasi (/3d): yuklash → tahlil → tanlash → to'lov (chek) → tayyor fayl. */
(function () {
  'use strict';
  var T = {
    en: {
      nav_my: 'My presentations', sign_in: 'Sign in', sign_out: 'Sign out', terms: 'Terms', refunds: 'Payments & refunds',
      foot: 'Your text is never rewritten. 3D models come from open museum and Sketchfab collections (CC0 / CC BY) — authors are credited on the last slide.',
      kicker: 'For Canva, PowerPoint & Google Slides decks',
      h1: 'Your slides, <em>now in 3D</em>',
      lead: 'Add real rotating 3D models to the presentation you already made — or let AI create a new 3D presentation on any topic, in any language.',
      p1: 'Your own deck: the text stays exactly as you wrote it',
      p2: 'Real 3D models matched to every slide’s topic',
      p3: 'New decks in any language — English, Español, Türkçe, Polski…',
      drop_b: 'Upload your presentation', drop_s: 'PowerPoint, PDF, Keynote, slide images · up to {mb} MB',
      export_hint: 'Made in Canva? Share → Download → PowerPoint. Google Slides? File → Download → .pptx',
      before: 'Before', after: 'After', ba_cap: 'Drag to compare: the same slide, with a 3D model and labels added.',
      how: 'How it works',
      s1b: 'Upload your deck', s1p: 'Export it from Canva, Google Slides or PowerPoint as .pptx and drop it here.',
      s2b: 'We pick the 3D models', s2p: 'AI reads each slide and chooses a fitting 3D model. Change or remove any of them.',
      s3b: 'Download & present', s3p: 'Pay once, get your .pptx with rotating 3D models, labels and Morph transitions.',
      prices: 'Simple pricing', per: 'one-time, per presentation', slides_range: '{a}–{b} slides', any_size: 'any presentation — up to {b} slides',
      faq: 'Questions',
      q1: 'Will you change my text?', a1: 'No. Not a single word. We only move or slightly scale your content when a slide needs room for the model. Fonts, colours and wording stay yours.',
      q2: 'Where will the 3D work?', a2: 'In PowerPoint 365 / 2019 or newer (Windows and Mac): models rotate and move between slides. In Google Slides, Keynote or Canva they appear as high-quality pictures.',
      q3: 'How do I pay?', a3: 'By a card transfer (Visa, or Humo/Uzcard from Russia and other CIS countries) and a screenshot of the receipt. We confirm it, usually within 30 minutes, and your presentation is built right away.',
      q4: 'What if no model fits my topic?', a4: 'You see the result before paying. If we can’t find good 3D models for your topic, you don’t pay anything.',
      signin_t: 'Sign in to continue', signin_p: 'We keep your presentations and receipts in your account.',
      google: 'Continue with Google', telegram: 'Continue with Telegram', tg_wait: 'Open Telegram and press Start — this page will continue automatically.',
      uploading: 'Uploading… {p}%', analysing: 'Analysing your presentation', st_queued: 'In the queue', st_reading: 'Reading your slides',
      st_thinking: 'Understanding your topic', st_matching: 'Choosing 3D models', st_sample: 'Building a sample slide',
      takes: 'This usually takes 1–2 minutes. You can keep this page open.',
      failed: 'Something went wrong', try_other: 'Upload another file',
      sample_t: 'Real result — slide {n}', sample_p: 'This is your own slide, built for real with a 3D model. In PowerPoint the model rotates and moves smoothly to the next slide.',
      your_slides: 'Your slides', choose_note: 'Tap a model to change it or choose “No 3D”. The cards are a quick preview — the sample above is the real result.',
      no3d: 'No 3D on this slide', no_room: 'No free space here — left unchanged', shift: 'Text moves aside to make room',
      labels_on: 'Add pointer labels', get: 'Get my 3D presentation', total: 'Total', credit: 'Your credit: ${c}',
      pay_t: 'Pay by card transfer', pay_p: 'Send exactly this amount to one of the cards below, then upload the receipt.',
      visa_h: 'Any country. In your bank app use “transfer to a card abroad” (Visa Direct), or a service like Paysend.',
      humo_h: 'Russia, Kazakhstan & CIS: transfer to an Uzbek card (T-Bank, Sber / Zolotaya Korona, Kaspi…).',
      owner: 'Card holder: {o}', copy: 'Copy', copied: 'Copied',
      ps1: 'Transfer ${u} (or the equivalent in your currency).', ps2: 'Take a screenshot of the receipt or download the PDF.', ps3: 'Upload it here — we’ll start right after we confirm.',
      up_receipt: 'Upload the receipt (photo or PDF)', sending: 'Sending…',
      checking: 'We are checking your payment. This usually takes up to 30 minutes — your presentation will be built automatically. You can close this page.',
      rejected: 'We could not confirm this payment. If you paid, please upload a clearer receipt or contact us.',
      building: 'Building your 3D presentation… {p}%', ready: 'Your 3D presentation is ready!',
      download: 'Download .pptx', open_hint: 'Open it in PowerPoint 365 / 2019+ to see the 3D models move. Start the slideshow to see Morph transitions.',
      job_failed: 'The build failed. Your payment stays on your account as credit — press “Get my 3D presentation” to try again.',
      my_t: 'My presentations', empty: 'No presentations yet.', upload_new: 'Upload a presentation',
      s_ready: 'Ready to order', s_wait: 'Checking payment', s_build: 'Building', s_done: 'Done', s_fail: 'Failed', s_an: 'Analysing',
      err_net: 'Connection problem. Please try again.', err_pptx: 'Please choose a presentation: .pptx, .ppt, .odp, .key, PDF, images or HTML.', slides_n: '{n} slides',
      dup: 'This receipt was already sent. We are checking it.'
    },
    ru: {
      nav_my: 'Мои презентации', sign_in: 'Войти', sign_out: 'Выйти', terms: 'Оферта', refunds: 'Оплата и возврат',
      foot: 'Ваш текст никогда не переписывается. 3D-модели — из открытых коллекций музеев и Sketchfab (CC0 / CC BY), авторы указаны на последнем слайде.',
      kicker: 'Для презентаций из Canva, PowerPoint и Google Slides',
      h1: 'Ваши слайды — <em>теперь в 3D</em>',
      lead: 'Добавим настоящие вращающиеся 3D-модели в вашу готовую презентацию — или ИИ создаст новую 3D-презентацию на любую тему и на любом языке.',
      p1: 'Ваша презентация: текст остаётся точно таким, как вы написали',
      p2: 'Настоящие 3D-модели под тему каждого слайда',
      p3: 'Новые презентации на любом языке — русский, English, Español, Türkçe…',
      drop_b: 'Загрузите презентацию', drop_s: 'PowerPoint, PDF, Keynote, картинки слайдов · до {mb} МБ',
      export_hint: 'Canva: Поделиться → Скачать → PowerPoint. Google Slides: Файл → Скачать → .pptx',
      before: 'До', after: 'После', ba_cap: 'Потяните, чтобы сравнить: тот же слайд с 3D-моделью и подписями.',
      how: 'Как это работает',
      s1b: 'Загрузите презентацию', s1p: 'Скачайте её из Canva, Google Slides или PowerPoint в формате .pptx и загрузите сюда.',
      s2b: 'Мы подберём 3D-модели', s2p: 'ИИ читает каждый слайд и выбирает подходящую модель. Любую можно заменить или убрать.',
      s3b: 'Скачайте и выступайте', s3p: 'Оплатите один раз и получите .pptx с вращающимися 3D-моделями, подписями и переходами.',
      prices: 'Простые цены', per: 'разово, за презентацию', slides_range: '{a}–{b} слайдов', any_size: 'любая презентация — до {b} слайдов',
      faq: 'Вопросы',
      q1: 'Вы измените мой текст?', a1: 'Нет, ни одного слова. Мы только сдвигаем или немного уменьшаем содержимое, если слайду нужно место для модели. Шрифты, цвета и формулировки остаются вашими.',
      q2: 'Где будет работать 3D?', a2: 'В PowerPoint 365 / 2019 и новее (Windows и Mac): модели вращаются и переходят между слайдами. В Google Slides, Keynote и Canva они видны как качественные картинки.',
      q3: 'Как оплатить?', a3: 'Переводом на карту (Visa или Humo/Uzcard — из России и стран СНГ) и скриншотом чека. Мы подтверждаем оплату обычно в течение 30 минут, и презентация сразу собирается.',
      q4: 'А если модели под мою тему нет?', a4: 'Вы видите результат до оплаты. Если подходящих 3D-моделей нет, вы ничего не платите.',
      signin_t: 'Войдите, чтобы продолжить', signin_p: 'Ваши презентации и чеки хранятся в вашем аккаунте.',
      google: 'Войти через Google', telegram: 'Войти через Telegram', tg_wait: 'Откройте Telegram и нажмите «Старт» — страница продолжит сама.',
      uploading: 'Загрузка… {p}%', analysing: 'Анализируем презентацию', st_queued: 'В очереди', st_reading: 'Читаем слайды',
      st_thinking: 'Определяем тему', st_matching: 'Подбираем 3D-модели', st_sample: 'Собираем пример слайда',
      takes: 'Обычно это занимает 1–2 минуты. Можно не закрывать страницу.',
      failed: 'Что-то пошло не так', try_other: 'Загрузить другой файл',
      sample_t: 'Настоящий результат — слайд {n}', sample_p: 'Это ваш собственный слайд, собранный по-настоящему с 3D-моделью. В PowerPoint модель вращается и плавно переходит на следующий слайд.',
      your_slides: 'Ваши слайды', choose_note: 'Замените модель на любом слайде или выберите «Без 3D». Наложение — быстрый предпросмотр, пример выше — настоящий результат.',
      no3d: 'Без 3D на этом слайде', no_room: 'Нет свободного места — слайд не меняется', shift: 'Текст сдвинется, чтобы освободить место',
      labels_on: 'Добавить подписи-указатели', get: 'Получить 3D-презентацию', total: 'Итого', credit: 'Ваш баланс: ${c}',
      pay_t: 'Оплата переводом на карту', pay_p: 'Переведите точно эту сумму на одну из карт ниже и загрузите чек.',
      visa_h: 'Из любой страны. В приложении банка — «перевод на карту за рубеж» (Visa Direct) или сервис вроде Paysend.',
      humo_h: 'Россия, Казахстан и СНГ: перевод на узбекскую карту (Т-Банк, Сбер / Золотая Корона, Kaspi…).',
      owner: 'Владелец карты: {o}', copy: 'Копировать', copied: 'Скопировано',
      ps1: 'Переведите ${u} (или эквивалент в вашей валюте).', ps2: 'Сделайте скриншот чека или скачайте PDF.', ps3: 'Загрузите его сюда — мы начнём сразу после подтверждения.',
      up_receipt: 'Загрузить чек (фото или PDF)', sending: 'Отправляем…',
      checking: 'Проверяем оплату. Обычно это занимает до 30 минут — презентация соберётся автоматически. Страницу можно закрыть.',
      rejected: 'Не удалось подтвердить оплату. Если вы оплатили, загрузите более чёткий чек или напишите нам.',
      building: 'Собираем 3D-презентацию… {p}%', ready: 'Ваша 3D-презентация готова!',
      download: 'Скачать .pptx', open_hint: 'Откройте в PowerPoint 365 / 2019+, чтобы увидеть движение 3D-моделей. Запустите показ слайдов, чтобы увидеть переходы.',
      job_failed: 'Сборка не удалась. Оплата сохранена на вашем балансе — нажмите «Получить 3D-презентацию», чтобы повторить.',
      my_t: 'Мои презентации', empty: 'Пока нет презентаций.', upload_new: 'Загрузить презентацию',
      s_ready: 'Можно заказать', s_wait: 'Проверка оплаты', s_build: 'Собирается', s_done: 'Готово', s_fail: 'Ошибка', s_an: 'Анализ',
      err_net: 'Проблема со связью. Попробуйте ещё раз.', err_pptx: 'Выберите презентацию: .pptx, .ppt, .odp, .key, PDF, картинки или HTML.', slides_n: '{n} слайдов',
      dup: 'Этот чек уже отправлен. Мы его проверяем.'
    },
    kk: {
      nav_my: 'Менің презентацияларым', sign_in: 'Кіру', sign_out: 'Шығу', terms: 'Оферта', refunds: 'Төлем және қайтару',
      foot: 'Сіздің мәтініңіз ешқашан қайта жазылмайды. 3D модельдер — мұражайлар мен Sketchfab ашық жинақтарынан (CC0 / CC BY), авторлары соңғы слайдта көрсетіледі.',
      kicker: 'Canva, PowerPoint және Google Slides презентациялары үшін',
      h1: 'Слайдтарыңыз — <em>енді 3D-да</em>',
      lead: 'Дайын презентацияңызға айналатын нағыз 3D модельдер қосамыз — немесе AI кез келген тақырыпта, кез келген тілде жаңа 3D презентация жасайды.',
      p1: 'Өз презентацияңыз: мәтін дәл өзіңіз жазғандай қалады',
      p2: 'Әр слайдтың тақырыбына сай нағыз 3D модельдер',
      p3: 'Жаңа презентациялар кез келген тілде — қазақша, русский, English, Türkçe…',
      drop_b: 'Презентацияны жүктеңіз', drop_s: 'PowerPoint, PDF, Keynote, слайд суреттері · {mb} МБ дейін',
      export_hint: 'Canva: Бөлісу → Жүктеу → PowerPoint. Google Slides: Файл → Жүктеу → .pptx',
      before: 'Бұрын', after: 'Кейін', ba_cap: 'Салыстыру үшін сүйреңіз: сол слайд, 3D модель мен жазулар қосылған.',
      how: 'Қалай жұмыс істейді',
      s1b: 'Презентацияны жүктеңіз', s1p: 'Canva, Google Slides немесе PowerPoint-тан .pptx етіп жүктеп, осында салыңыз.',
      s2b: 'Біз 3D модельдерді таңдаймыз', s2p: 'AI әр слайдты оқып, лайықты модельді таңдайды. Кез келгенін ауыстыруға немесе алып тастауға болады.',
      s3b: 'Жүктеп алып, көрсетіңіз', s3p: 'Бір рет төлеп, айналатын 3D модельдері, жазулары мен ауысулары бар .pptx алыңыз.',
      prices: 'Қарапайым бағалар', per: 'бір реттік, бір презентация үшін', slides_range: '{a}–{b} слайд', any_size: 'кез келген презентация — {b} слайдқа дейін',
      faq: 'Сұрақтар',
      q1: 'Мәтінімді өзгертесіз бе?', a1: 'Жоқ, бір сөзін де. Слайдқа модель үшін орын керек болса ғана мазмұнды жылжытамыз немесе сәл кішірейтеміз. Қаріптер, түстер мен сөздер сіздікі болып қалады.',
      q2: '3D қайда жұмыс істейді?', a2: 'PowerPoint 365 / 2019 және жаңасында (Windows және Mac): модельдер айналып, слайдтар арасында қозғалады. Google Slides, Keynote және Canva-да олар сапалы сурет болып көрінеді.',
      q3: 'Қалай төлеймін?', a3: 'Картаға аударым (Visa немесе Ресей мен ТМД-дан Humo/Uzcard) және чектің скриншоты арқылы. Біз әдетте 30 минут ішінде растаймыз, презентация бірден жиналады.',
      q4: 'Тақырыбыма модель болмаса ше?', a4: 'Нәтижені төлемге дейін көресіз. Лайықты 3D модельдер табылмаса, ештеңе төлемейсіз.',
      signin_t: 'Жалғастыру үшін кіріңіз', signin_p: 'Презентациялар мен чектер аккаунтыңызда сақталады.',
      google: 'Google арқылы кіру', telegram: 'Telegram арқылы кіру', tg_wait: 'Telegram-ды ашып, «Старт» басыңыз — бет өзі жалғасады.',
      uploading: 'Жүктелуде… {p}%', analysing: 'Презентацияны талдап жатырмыз', st_queued: 'Кезекте', st_reading: 'Слайдтарды оқып жатырмыз',
      st_thinking: 'Тақырыпты анықтап жатырмыз', st_matching: '3D модельдерді таңдап жатырмыз', st_sample: 'Үлгі слайдты жинап жатырмыз',
      takes: 'Әдетте 1–2 минут алады. Бетті жаппай-ақ қойыңыз.',
      failed: 'Бірдеңе дұрыс болмады', try_other: 'Басқа файл жүктеу',
      sample_t: 'Нағыз нәтиже — {n}-слайд', sample_p: 'Бұл — 3D модельмен шын жиналған өз слайдыңыз. PowerPoint-та модель айналып, келесі слайдқа бірқалыпты өтеді.',
      your_slides: 'Сіздің слайдтарыңыз', choose_note: 'Кез келген слайдта модельді ауыстырыңыз немесе «3D-сыз» таңдаңыз. Қабат — жылдам алдын ала көрініс, жоғарыдағы үлгі — нағыз нәтиже.',
      no3d: 'Бұл слайдта 3D жоқ', no_room: 'Бос орын жоқ — слайд өзгермейді', shift: 'Орын босату үшін мәтін жылжиды',
      labels_on: 'Көрсеткіш жазуларды қосу', get: '3D презентацияны алу', total: 'Барлығы', credit: 'Сіздің балансыңыз: ${c}',
      pay_t: 'Картаға аударыммен төлеу', pay_p: 'Төмендегі карталардың біріне дәл осы соманы аударып, чекті жүктеңіз.',
      visa_h: 'Кез келген елден. Банк қолданбасында «шетелдік картаға аударым» (Visa Direct) немесе Paysend сияқты қызмет.',
      humo_h: 'Ресей, Қазақстан және ТМД: өзбек картасына аударым (Т-Банк, Сбер / Золотая Корона, Kaspi…).',
      owner: 'Карта иесі: {o}', copy: 'Көшіру', copied: 'Көшірілді',
      ps1: '${u} аударыңыз (немесе өз валютаңыздағы баламасын).', ps2: 'Чектің скриншотын түсіріңіз немесе PDF жүктеңіз.', ps3: 'Осында жүктеңіз — растағаннан кейін бірден бастаймыз.',
      up_receipt: 'Чекті жүктеу (сурет немесе PDF)', sending: 'Жіберілуде…',
      checking: 'Төлемді тексеріп жатырмыз. Әдетте 30 минутқа дейін — презентация өзі жиналады. Бетті жабуға болады.',
      rejected: 'Төлемді растай алмадық. Төлеген болсаңыз, анығырақ чек жүктеңіз немесе бізге жазыңыз.',
      building: '3D презентация жиналуда… {p}%', ready: '3D презентацияңыз дайын!',
      download: '.pptx жүктеу', open_hint: '3D модельдердің қозғалысын көру үшін PowerPoint 365 / 2019+ ішінде ашыңыз. Ауысуларды көру үшін слайдшоуды іске қосыңыз.',
      job_failed: 'Жинау сәтсіз болды. Төлем балансыңызда сақталды — қайталау үшін «3D презентацияны алу» басыңыз.',
      my_t: 'Менің презентацияларым', empty: 'Әзірге презентация жоқ.', upload_new: 'Презентация жүктеу',
      s_ready: 'Тапсырыс беруге болады', s_wait: 'Төлем тексерілуде', s_build: 'Жиналуда', s_done: 'Дайын', s_fail: 'Қате', s_an: 'Талдау',
      err_net: 'Байланыс мәселесі. Қайталап көріңіз.', err_pptx: 'Презентация таңдаңыз: .pptx, .ppt, .odp, .key, PDF, суреттер немесе HTML.', slides_n: '{n} слайд',
      dup: 'Бұл чек бұрын жіберілген. Біз оны тексеріп жатырмыз.'
    }
  };

  var X = {
    en: {
      kick_free: 'Your first presentation is FREE', choose_t: 'What do you want to do?',
      m_up_t: 'Add 3D to my presentation', m_up_p: 'Upload your Canva, PowerPoint or Google Slides deck.',
      m_new_t: 'Create a new 3D presentation', m_new_p: 'Write a topic — AI writes the slides in any language.',
      free_badge: 'FREE first time', then_price: 'then ${p}', new_price: '${p} · any language',
      f_topic: 'Topic', f_topic_ph: 'e.g. The human heart, Ancient Rome, Volcanoes', f_lang: 'Language of the slides',
      f_other: 'Other language…', f_other_ph: 'Type any language: Polski, Türkçe, Español…', f_slides: 'Slides',
      f_wish: 'Wishes (optional)', f_wish_ph: 'What should the presentation focus on?', f_author: 'Your name on the cover (optional)', f_cover: 'Title slide (optional)', f_name: 'Your name', f_group: 'Group', f_univ: 'University', f_cover_note: 'Shown on the first slide. Only the topic is required.',
      check_btn: 'Check topic — free', checking_topic: 'Looking for 3D models for your topic…',
      fits: '3D models we found for this topic:', fits_anat: 'Great — it will be shown with a detailed 3D anatomy atlas.',
      no_fit: 'We could not find 3D models for this topic. Try something more concrete: an object, a living thing, a building or a place.',
      create_btn: 'Create my 3D presentation — ${p}', topic_short: 'Please write a topic.',
      new_sub: '{lang} · {n} slides · new 3D presentation', new_writing: 'AI is writing your slides and adding 3D models… {p}%',
      new_takes: 'This usually takes 5–10 minutes. You can close this page — the result will wait for you in “My presentations”.',
      new_ready_p: 'Here are your slides (3D models are shown as pictures here — in PowerPoint they rotate).',
      new_order: 'Create — ${p}', new_failed: 'The build failed. Your payment stays on your account as credit — press “Create” to try again.',
      pay_extra: 'This presentation costs ${p}. Card transfers start from ${m}: the remaining ${r} stays on your account for the next ones.',
      approx: '≈ {rub} ₽ · ≈ {kzt} ₸', free_get: 'Get it free', free_note: 'Your first presentation is free',
      p_up_t: 'Add 3D to your deck', p_up_s: 'any size, up to 60 slides', p_new_t: 'New 3D presentation', p_new_s: '5–15 slides · any language',
      p_free: 'first one free', topup_note: 'Card transfers start from ${m} — whatever is left stays as credit for your next presentations.',
      q5: 'Which languages can I use?', a5: 'Any. Your own deck stays in its language. For a new presentation choose from the list or type any language — AI writes the slides in it. Right-to-left languages (Arabic, Persian, Hebrew) are not supported yet.',
      t_new: 'New', t_up: 'My deck', new_more: 'Create another', change: 'Change', pick_t: 'Slide {n}: choose a 3D model', ai_pick: 'AI’s choice'
    },
    ru: {
      kick_free: 'Первая презентация — БЕСПЛАТНО', choose_t: 'Что вы хотите сделать?',
      m_up_t: 'Добавить 3D в мою презентацию', m_up_p: 'Загрузите презентацию из Canva, PowerPoint или Google Slides.',
      m_new_t: 'Создать новую 3D-презентацию', m_new_p: 'Напишите тему — ИИ напишет слайды на любом языке.',
      free_badge: 'Первая — бесплатно', then_price: 'далее ${p}', new_price: '${p} · любой язык',
      f_topic: 'Тема', f_topic_ph: 'например: Сердце человека, Древний Рим, Вулканы', f_lang: 'Язык слайдов',
      f_other: 'Другой язык…', f_other_ph: 'Напишите любой язык: Polski, Türkçe, Español…', f_slides: 'Слайдов',
      f_wish: 'Пожелания (необязательно)', f_wish_ph: 'На чём сделать акцент?', f_author: 'Ваше имя на обложке (необязательно)', f_cover: 'Титульный слайд (необязательно)', f_name: 'Ваше имя', f_group: 'Группа', f_univ: 'Университет', f_cover_note: 'Показывается на первом слайде. Обязательна только тема.',
      check_btn: 'Проверить тему — бесплатно', checking_topic: 'Ищем 3D-модели для вашей темы…',
      fits: 'Найденные 3D-модели для этой темы:', fits_anat: 'Отлично — тема будет показана с подробным 3D-атласом анатомии.',
      no_fit: 'Не нашли 3D-моделей для этой темы. Попробуйте что-то конкретнее: предмет, живое существо, здание или место.',
      create_btn: 'Создать 3D-презентацию — ${p}', topic_short: 'Напишите тему.',
      new_sub: '{lang} · {n} слайдов · новая 3D-презентация', new_writing: 'ИИ пишет слайды и добавляет 3D-модели… {p}%',
      new_takes: 'Обычно это 5–10 минут. Страницу можно закрыть — результат будет ждать в «Мои презентации».',
      new_ready_p: 'Ваши слайды (здесь 3D-модели показаны картинками — в PowerPoint они вращаются).',
      new_order: 'Создать — ${p}', new_failed: 'Сборка не удалась. Оплата сохранена на балансе — нажмите «Создать», чтобы повторить.',
      pay_extra: 'Презентация стоит ${p}. Перевод на карту — от ${m}: остаток ${r} останется на вашем балансе для следующих.',
      approx: '≈ {rub} ₽ · ≈ {kzt} ₸', free_get: 'Получить бесплатно', free_note: 'Первая презентация — бесплатно',
      p_up_t: '3D в вашу презентацию', p_up_s: 'любой объём, до 60 слайдов', p_new_t: 'Новая 3D-презентация', p_new_s: '5–15 слайдов · любой язык',
      p_free: 'первая бесплатно', topup_note: 'Перевод на карту — от ${m}; остаток останется на балансе для следующих презентаций.',
      q5: 'На каких языках можно?', a5: 'На любых. Ваша презентация остаётся на своём языке. Для новой выберите язык из списка или напишите любой — ИИ напишет слайды на нём. Языки с письмом справа налево (арабский, персидский, иврит) пока не поддерживаются.',
      t_new: 'Новая', t_up: 'Моя', new_more: 'Создать ещё', change: 'Изменить', pick_t: 'Слайд {n}: выберите 3D-модель', ai_pick: 'Выбор ИИ'
    },
    kk: {
      kick_free: 'Алғашқы презентация — ТЕГІН', choose_t: 'Не істегіңіз келеді?',
      m_up_t: 'Презентацияма 3D қосу', m_up_p: 'Canva, PowerPoint немесе Google Slides презентацияңызды жүктеңіз.',
      m_new_t: 'Жаңа 3D презентация жасау', m_new_p: 'Тақырып жазыңыз — AI слайдтарды кез келген тілде жазады.',
      free_badge: 'Алғашқысы тегін', then_price: 'кейін ${p}', new_price: '${p} · кез келген тіл',
      f_topic: 'Тақырып', f_topic_ph: 'мысалы: Адам жүрегі, Ежелгі Рим, Жанартаулар', f_lang: 'Слайдтар тілі',
      f_other: 'Басқа тіл…', f_other_ph: 'Кез келген тілді жазыңыз: Polski, Türkçe, Español…', f_slides: 'Слайд',
      f_wish: 'Тілектер (міндетті емес)', f_wish_ph: 'Неге көбірек көңіл бөлу керек?', f_author: 'Мұқабадағы атыңыз (міндетті емес)', f_cover: 'Титулдық слайд (міндетті емес)', f_name: 'Атыңыз', f_group: 'Топ', f_univ: 'Университет', f_cover_note: 'Бірінші слайдта көрсетіледі. Тек тақырып міндетті.',
      check_btn: 'Тақырыпты тексеру — тегін', checking_topic: 'Тақырыпқа 3D модельдер іздеп жатырмыз…',
      fits: 'Осы тақырыпқа табылған 3D модельдер:', fits_anat: 'Тамаша — тақырып толық 3D анатомия атласымен көрсетіледі.',
      no_fit: 'Бұл тақырыпқа 3D модельдер табылмады. Нақтырақ тақырып жазыңыз: зат, тірі ағза, ғимарат немесе орын.',
      create_btn: '3D презентация жасау — ${p}', topic_short: 'Тақырып жазыңыз.',
      new_sub: '{lang} · {n} слайд · жаңа 3D презентация', new_writing: 'AI слайдтарды жазып, 3D модельдер қосып жатыр… {p}%',
      new_takes: 'Әдетте 5–10 минут. Бетті жабуға болады — нәтиже «Менің презентацияларым» бөлімінде күтеді.',
      new_ready_p: 'Слайдтарыңыз (мұнда 3D модельдер сурет болып көрінеді — PowerPoint-та олар айналады).',
      new_order: 'Жасау — ${p}', new_failed: 'Жинау сәтсіз болды. Төлем балансыңызда — қайталау үшін «Жасау» басыңыз.',
      pay_extra: 'Презентация бағасы ${p}. Картаға аударым ${m} бастап: қалған ${r} келесілері үшін балансыңызда қалады.',
      approx: '≈ {rub} ₽ · ≈ {kzt} ₸', free_get: 'Тегін алу', free_note: 'Алғашқы презентация тегін',
      p_up_t: 'Презентацияңызға 3D', p_up_s: 'кез келген көлем, 60 слайдқа дейін', p_new_t: 'Жаңа 3D презентация', p_new_s: '5–15 слайд · кез келген тіл',
      p_free: 'алғашқысы тегін', topup_note: 'Картаға аударым ${m} бастап — қалғаны келесі презентациялар үшін балансыңызда қалады.',
      q5: 'Қандай тілдерде болады?', a5: 'Кез келген тілде. Өз презентацияңыз өз тілінде қалады. Жаңасы үшін тізімнен таңдаңыз немесе кез келген тілді жазыңыз — AI слайдтарды сол тілде жазады. Оңнан солға жазылатын тілдер (араб, парсы, иврит) әзірге қолдау таппайды.',
      t_new: 'Жаңа', t_up: 'Менікі', new_more: 'Тағы жасау', change: 'Өзгерту', pick_t: '{n}-слайд: 3D модель таңдаңыз', ai_pick: 'AI таңдауы'
    }
  };

  var Y = {
    en: {
      nav_new: 'New presentation', nav_create: 'Create', nav_files: 'My files', nav_billing: 'Billing', nav_account: 'Settings', nav_help: 'Help',
      f_title: 'My files', f_sub: 'Every presentation you made is kept safe for a year — download it again any time.',
      f_start: 'Create your first presentation', f_download: 'Download', f_open: 'Open', f_drafts: 'Not finished yet', f_continue: 'Continue',
      st_build: 'Making… {p}%', st_draft: 'Not ordered',
      b_title: 'Billing', b_balance: 'Balance', b_free: 'Your first presentation is free', b_prices: 'Prices', b_add: 'Add 3D to my deck', b_newp: 'New 3D presentation',
      b_min: 'Card transfer from', b_how: 'Order a presentation and pay by card transfer (from ${m}). Send a photo of the receipt — we check it in a few minutes. What is left stays here as credit.',
      b_payments: 'Card payments', b_charges: 'Spent', b_none: 'Nothing here yet.', b_ok: 'Approved', b_rej: 'Rejected', b_wait: 'Checking', b_refund: 'Refunded', b_free_tag: 'Free',
      a_title: 'Settings', a_via_g: 'Google account', a_via_tg: 'Telegram account', a_lang: 'Language', a_out: 'Sign out', a_signin_p: 'Sign in to keep your presentations, balance and payments in one place.',
      h_title: 'Help', h_export: 'How to get a .pptx file', h_canva: '<b>Canva</b>: Share → Download → File type: PowerPoint → Download.',
      h_gs: '<b>Google Slides</b>: File → Download → Microsoft PowerPoint (.pptx).', h_ppt: '<b>PowerPoint / Keynote</b>: save or export as .pptx.',
      err_proxy_big: 'The server refused this file size. Please try a smaller file or write to us — we will fix it quickly.',
      err_read: 'Could not read this file. If you dragged it from Telegram or a chat, save it to your computer first (Save as / Download), then choose it here.',
      mode_image: 'Your file was a PDF or images, so each slide is kept as a picture: 3D models rotate and Morph works, but the slide text cannot be edited in PowerPoint.', mode_conv: 'We converted your file to PowerPoint. Please check the slides — fonts may look slightly different.',
      h_contact: 'Still have a question?', h_tg: 'Write to us on Telegram', help_link: 'Questions and answers', ws_back: 'My files'
    },
    ru: {
      nav_new: 'Новая презентация', nav_create: 'Создать', nav_files: 'Мои файлы', nav_billing: 'Оплата', nav_account: 'Настройки', nav_help: 'Помощь',
      f_title: 'Мои файлы', f_sub: 'Все ваши презентации хранятся год — скачать заново можно в любое время.',
      f_start: 'Создать первую презентацию', f_download: 'Скачать', f_open: 'Открыть', f_drafts: 'Не завершены', f_continue: 'Продолжить',
      st_build: 'Создаётся… {p}%', st_draft: 'Не заказана',
      b_title: 'Оплата', b_balance: 'Баланс', b_free: 'Первая презентация — бесплатно', b_prices: 'Цены', b_add: '3D в мою презентацию', b_newp: 'Новая 3D-презентация',
      b_min: 'Перевод на карту от', b_how: 'Закажите презентацию и оплатите переводом на карту (от ${m}). Отправьте фото чека — проверим за несколько минут. Остаток останется здесь на балансе.',
      b_payments: 'Оплаты картой', b_charges: 'Списания', b_none: 'Пока ничего нет.', b_ok: 'Принята', b_rej: 'Отклонена', b_wait: 'Проверка', b_refund: 'Возвращено', b_free_tag: 'Бесплатно',
      a_title: 'Настройки', a_via_g: 'Аккаунт Google', a_via_tg: 'Аккаунт Telegram', a_lang: 'Язык', a_out: 'Выйти', a_signin_p: 'Войдите, чтобы презентации, баланс и оплаты были в одном месте.',
      h_title: 'Помощь', h_export: 'Как получить файл .pptx', h_canva: '<b>Canva</b>: Поделиться → Скачать → Тип файла: PowerPoint → Скачать.',
      h_gs: '<b>Google Slides</b>: Файл → Скачать → Microsoft PowerPoint (.pptx).', h_ppt: '<b>PowerPoint / Keynote</b>: сохраните или экспортируйте как .pptx.',
      err_proxy_big: 'Сервер не принял файл такого размера. Попробуйте файл поменьше или напишите нам — быстро исправим.',
      err_read: 'Не удалось прочитать файл. Если вы перетащили его из Telegram или чата, сначала сохраните его на компьютер («Сохранить как»), затем выберите здесь.',
      mode_image: 'Файл был PDF или картинками, поэтому каждый слайд сохранён как изображение: 3D-модели вращаются и Morph работает, но текст слайда нельзя редактировать в PowerPoint.', mode_conv: 'Мы перевели ваш файл в PowerPoint. Проверьте слайды — шрифты могут немного отличаться.',
      h_contact: 'Остались вопросы?', h_tg: 'Напишите нам в Telegram', help_link: 'Вопросы и ответы', ws_back: 'Мои файлы'
    },
    kk: {
      nav_new: 'Жаңа презентация', nav_create: 'Жасау', nav_files: 'Файлдарым', nav_billing: 'Төлем', nav_account: 'Баптаулар', nav_help: 'Көмек',
      f_title: 'Файлдарым', f_sub: 'Барлық презентацияларыңыз бір жыл сақталады — кез келген уақытта қайта жүктей аласыз.',
      f_start: 'Алғашқы презентацияны жасау', f_download: 'Жүктеу', f_open: 'Ашу', f_drafts: 'Аяқталмаған', f_continue: 'Жалғастыру',
      st_build: 'Жасалуда… {p}%', st_draft: 'Тапсырыс берілмеген',
      b_title: 'Төлем', b_balance: 'Баланс', b_free: 'Алғашқы презентация тегін', b_prices: 'Бағалар', b_add: 'Презентацияма 3D', b_newp: 'Жаңа 3D презентация',
      b_min: 'Картаға аударым', b_how: 'Презентацияға тапсырыс беріп, картаға аударыммен төлеңіз (${m} бастап). Чектің суретін жіберіңіз — бірнеше минутта тексереміз. Қалғаны осында балансыңызда қалады.',
      b_payments: 'Карта төлемдері', b_charges: 'Шығындар', b_none: 'Әзірге ештеңе жоқ.', b_ok: 'Қабылданды', b_rej: 'Қабылданбады', b_wait: 'Тексерілуде', b_refund: 'Қайтарылды', b_free_tag: 'Тегін',
      a_title: 'Баптаулар', a_via_g: 'Google аккаунты', a_via_tg: 'Telegram аккаунты', a_lang: 'Тіл', a_out: 'Шығу', a_signin_p: 'Презентациялар, баланс пен төлемдер бір жерде болуы үшін кіріңіз.',
      h_title: 'Көмек', h_export: '.pptx файлын қалай алуға болады', h_canva: '<b>Canva</b>: Бөлісу → Жүктеу → Файл түрі: PowerPoint → Жүктеу.',
      h_gs: '<b>Google Slides</b>: Файл → Жүктеу → Microsoft PowerPoint (.pptx).', h_ppt: '<b>PowerPoint / Keynote</b>: .pptx ретінде сақтаңыз.',
      err_proxy_big: 'Сервер бұл көлемдегі файлды қабылдамады. Кішірек файл жіберіңіз немесе бізге жазыңыз — тез түзетеміз.',
      err_read: 'Файлды оқу мүмкін болмады. Telegram немесе чаттан сүйреп әкелсеңіз, алдымен компьютерге сақтап («Басқаша сақтау»), содан кейін осы жерден таңдаңыз.',
      mode_image: 'Файл PDF немесе сурет болды, сондықтан әр слайд сурет ретінде сақталды: 3D модельдер айналады, Morph жұмыс істейді, бірақ слайд мәтінін PowerPoint-та өзгерту мүмкін емес.', mode_conv: 'Файлыңызды PowerPoint-қа айналдырдық. Слайдтарды тексеріңіз — қаріптер сәл басқаша болуы мүмкін.',
      h_contact: 'Сұрағыңыз қалды ма?', h_tg: 'Бізге Telegram-да жазыңыз', help_link: 'Сұрақтар мен жауаптар', ws_back: 'Файлдарым'
    }
  };
  [X, Y].forEach(function (D) { Object.keys(D).forEach(function (k) { Object.keys(D[k]).forEach(function (n) { T[k][n] = D[k][n]; }); }); });

  var UZ = {
      nav_my: 'Taqdimotlarim', sign_in: 'Kirish', sign_out: 'Chiqish', terms: 'Oferta', refunds: "To'lov va qaytarish",
      foot: "Matningiz hech qachon o'zgartirilmaydi. 3D modellar muzeylar va Sketchfab'ning ochiq to'plamlaridan (CC0 / CC BY) — mualliflar oxirgi slaydda ko'rsatiladi.",
      kicker: 'Canva, PowerPoint va Google Slides taqdimotlari uchun',
      h1: 'Slaydlaringiz <em>endi 3D da</em>',
      lead: "Tayyor taqdimotingizga haqiqiy aylanadigan 3D modellar qo'shamiz — yoki AI istalgan mavzuda, istalgan tilda yangi 3D taqdimot yaratadi.",
      p1: "O'z taqdimotingiz: matn siz yozgandek qoladi", p2: 'Har slayd mavzusiga mos haqiqiy 3D modellar',
      p3: 'Yangi taqdimot istalgan tilda — English, Español, Türkçe, Polski…',
      drop_b: 'Taqdimotingizni yuklang', drop_s: 'PowerPoint, PDF, Keynote, slayd rasmlari · {mb} MB gacha',
      export_hint: 'Canva? Share → Download → PowerPoint. Google Slides? File → Download → .pptx',
      before: 'Oldin', after: 'Keyin', ba_cap: "Suring va solishtiring: o'sha slayd, 3D model va yozuvlar bilan.",
      how: 'Qanday ishlaydi',
      s1b: 'Taqdimotni yuklang', s1p: 'Canva, Google Slides yoki PowerPoint’dan .pptx qilib yuklab oling va shu yerga tashlang.',
      s2b: 'Biz 3D model tanlaymiz', s2p: "AI har slaydni o'qib, mos 3D model tanlaydi. Istaganini almashtirishingiz yoki olib tashlashingiz mumkin.",
      s3b: 'Yuklab oling va ko‘rsating', s3p: "Bir marta to'laysiz — aylanadigan 3D modellar, yozuvlar va Morph o'tishlari bor .pptx olasiz.",
      prices: 'Oddiy narxlar', per: "bir martalik, har taqdimot uchun", slides_range: '{a}–{b} slayd', any_size: 'istalgan taqdimot — {b} slaydgacha',
      faq: 'Savollar',
      q1: "Matnimni o'zgartirasizmi?", a1: "Yo'q, bitta so'zini ham. Model uchun joy kerak bo'lsagina mazmunni suramiz yoki biroz kichraytiramiz. Shrift, rang va so'zlar sizniki bo'lib qoladi.",
      q2: '3D qayerda ishlaydi?', a2: "PowerPoint 365 / 2019 va yangilarida (Windows va Mac): modellar aylanadi va slayddan slaydga o'tadi. Google Slides, Keynote yoki Canva'da sifatli rasm bo'lib ko'rinadi.",
      q3: "Qanday to'layman?", a3: "Karta orqali o'tkazma (Visa yoki Humo/Uzcard) va chek skrinshoti bilan. Odatda 30 daqiqa ichida tasdiqlaymiz va taqdimot darhol tayyorlanadi.",
      q4: 'Mavzuimga model topilmasa-chi?', a4: "Natijani to'lovdan oldin ko'rasiz. Mavzuingizga yaxshi 3D model topilmasa, hech narsa to'lamaysiz.",
      signin_t: 'Davom etish uchun kiring', signin_p: 'Taqdimotlaringiz va cheklaringiz akkauntingizda saqlanadi.',
      google: 'Google bilan kirish', telegram: 'Telegram bilan kirish', tg_wait: 'Telegram’ni ochib, Start bosing — sahifa o‘zi davom etadi.',
      uploading: 'Yuklanmoqda… {p}%', analysing: "Taqdimotingiz tahlil qilinmoqda", st_queued: 'Navbatda', st_reading: "Slaydlar o'qilmoqda",
      st_thinking: 'Mavzu tushunilmoqda', st_matching: '3D modellar tanlanmoqda', st_sample: 'Namuna slayd tayyorlanmoqda',
      takes: "Odatda 1–2 daqiqa. Sahifani ochiq qoldiring.",
      failed: 'Nimadir xato ketdi', try_other: 'Boshqa fayl yuklash',
      sample_t: 'Haqiqiy natija — {n}-slayd', sample_p: "Bu sizning slaydingiz, 3D model bilan haqiqatan tayyorlangan. PowerPoint'da model aylanadi va keyingi slaydga silliq o'tadi.",
      your_slides: 'Slaydlaringiz', choose_note: "Modelni almashtirish yoki «3D yo'q» tanlash uchun bosing. Kartalar — tezkor ko'rinish, yuqoridagi namuna esa haqiqiy natija.",
      no3d: "Bu slaydda 3D yo'q", no_room: "Bu yerda bo'sh joy yo'q — o'zgarishsiz qoladi", shift: 'Matn joy berish uchun suriladi',
      labels_on: "Ko'rsatkich yozuvlari", get: '3D taqdimotni olish', total: 'Jami', credit: 'Balansingiz: ${c}',
      pay_t: "Karta orqali to'lov", pay_p: "Shu summani quyidagi kartalardan biriga o'tkazing, so'ng chekni yuklang.",
      visa_h: "Istalgan davlatdan. Bank ilovasida «chet eldagi kartaga o'tkazma» (Visa Direct) yoki Paysend kabi xizmat.",
      humo_h: "Rossiya, Qozog'iston va MDH: o'zbek kartasiga o'tkazma (T-Bank, Sber / Zolotaya Korona, Kaspi…).",
      owner: 'Karta egasi: {o}', copy: 'Nusxalash', copied: 'Nusxalandi',
      ps1: "${u} o'tkazing (yoki o'z valyutangizdagi ekvivalentini).", ps2: 'Chek skrinshotini oling yoki PDF yuklab oling.', ps3: "Shu yerga yuklang — tasdiqlashimiz bilan boshlaymiz.",
      up_receipt: 'Chekni yuklash (rasm yoki PDF)', sending: 'Yuborilmoqda…',
      checking: "To'lovingizni tekshiryapmiz. Odatda 30 daqiqagacha — taqdimot o'zi tayyorlanadi. Sahifani yopsangiz ham bo'ladi.",
      rejected: "Bu to'lovni tasdiqlay olmadik. To'lagan bo'lsangiz, aniqroq chek yuklang yoki bizga yozing.",
      building: '3D taqdimotingiz tayyorlanmoqda… {p}%', ready: '3D taqdimotingiz tayyor!',
      download: '.pptx yuklab olish', open_hint: "3D modellar harakatini ko'rish uchun PowerPoint 365 / 2019+ da oching. Morph o'tishlarini ko'rish uchun namoyishni boshlang.",
      job_failed: "Tayyorlashda xato bo'ldi. To'lovingiz balansda qoladi — qayta urinish uchun «3D taqdimotni olish» ni bosing.",
      my_t: 'Taqdimotlarim', empty: "Hali taqdimot yo'q.", upload_new: 'Taqdimot yuklash',
      s_ready: 'Buyurtmaga tayyor', s_wait: "To'lov tekshirilmoqda", s_build: 'Tayyorlanmoqda', s_done: 'Tayyor', s_fail: 'Xato', s_an: 'Tahlil',
      err_net: "Ulanishda muammo. Qayta urinib ko'ring.", err_pptx: 'Taqdimot tanlang: .pptx, .ppt, .odp, .key, PDF, rasmlar yoki HTML.', slides_n: '{n} slayd',
      dup: 'Bu chek allaqachon yuborilgan. Tekshiryapmiz.',
      kick_free: 'Birinchi taqdimot TEKIN', choose_t: 'Nima qilmoqchisiz?',
      m_up_t: "Taqdimotimga 3D qo'shish", m_up_p: 'Canva, PowerPoint yoki Google Slides taqdimotingizni yuklang.',
      m_new_t: 'Yangi 3D taqdimot yaratish', m_new_p: 'Mavzu yozing — AI slaydlarni istalgan tilda yozadi.',
      free_badge: 'Birinchisi TEKIN', then_price: 'keyin ${p}', new_price: '${p} · istalgan til',
      f_topic: 'Mavzu', f_topic_ph: "masalan: Inson yuragi, Qadimgi Rim, Vulqonlar", f_lang: 'Slaydlar tili',
      f_other: 'Boshqa til…', f_other_ph: 'Istalgan tilni yozing: Polski, Türkçe, Español…', f_slides: 'Slayd',
      f_wish: 'Istaklar (ixtiyoriy)', f_wish_ph: "Taqdimot nimaga e'tibor qaratsin?", f_author: "Muqovadagi ismingiz (ixtiyoriy)", f_cover: 'Muqova (ixtiyoriy)', f_name: 'Ismingiz', f_group: 'Guruh', f_univ: 'Universitet', f_cover_note: "Birinchi slaydda chiqadi. Faqat mavzu majburiy.",
      check_btn: 'Mavzuni tekshirish — tekin', checking_topic: '3D modellar qidirilmoqda…',
      fits: 'Bu mavzu uchun topilgan 3D modellar:', fits_anat: "Ajoyib — mavzu batafsil 3D anatomiya atlasi bilan ko'rsatiladi.",
      no_fit: "Bu mavzuga 3D model topilmadi. Aniqroq mavzu yozing: buyum, tirik mavjudot, bino yoki joy.",
      create_btn: '3D taqdimot yaratish — ${p}', topic_short: 'Mavzu yozing.',
      new_sub: '{lang} · {n} slayd · yangi 3D taqdimot', new_writing: "AI slaydlarni yozib, 3D modellar qo'shmoqda… {p}%",
      new_takes: "Odatda 5–10 daqiqa. Sahifani yopsangiz bo'ladi — natija «Fayllarim»da kutadi.",
      new_ready_p: "Slaydlaringiz (bu yerda 3D modellar rasm bo'lib ko'rinadi — PowerPoint'da ular aylanadi).",
      new_order: 'Yaratish — ${p}', new_failed: "Tayyorlashda xato bo'ldi. To'lov balansda — qayta urinish uchun «Yaratish» ni bosing.",
      pay_extra: "Taqdimot narxi ${p}. Kartaga o'tkazma ${m} dan: qolgan ${r} keyingilari uchun balansingizda qoladi.",
      approx: '≈ {rub} ₽ · ≈ {kzt} ₸', free_get: 'Tekin olish', free_note: 'Birinchi taqdimot tekin',
      p_up_t: "Taqdimotingizga 3D", p_up_s: 'istalgan hajm, 60 slaydgacha', p_new_t: 'Yangi 3D taqdimot', p_new_s: '5–15 slayd · istalgan til',
      p_free: 'birinchisi tekin', topup_note: "Kartaga o'tkazma ${m} dan — qolgani keyingi taqdimotlar uchun balansda qoladi.",
      q5: 'Qaysi tillarda bo‘ladi?', a5: "Istalganida. O'z taqdimotingiz o'z tilida qoladi. Yangisi uchun ro'yxatdan tanlang yoki istalgan tilni yozing — AI slaydlarni shu tilda yozadi. O'ngdan chapga yoziladigan tillar (arab, fors, ivrit) hozircha yo'q.",
      t_new: 'Yangi', t_up: 'Meniki', new_more: 'Yana yaratish', change: "O'zgartirish", pick_t: '{n}-slayd: 3D model tanlang', ai_pick: 'AI tanlovi',
      nav_new: 'Yangi taqdimot', nav_create: 'Yaratish', nav_files: 'Fayllarim', nav_billing: "To'lov", nav_account: 'Sozlamalar', nav_help: 'Yordam',
      f_title: 'Fayllarim', f_sub: "Har bir taqdimotingiz bir yil saqlanadi — istagan paytda qayta yuklab olasiz.",
      f_start: 'Birinchi taqdimotni yaratish', f_download: 'Yuklab olish', f_open: 'Ochish', f_drafts: 'Tugallanmagan', f_continue: 'Davom etish',
      st_build: 'Tayyorlanmoqda… {p}%', st_draft: 'Buyurtma qilinmagan',
      b_title: "To'lov", b_balance: 'Balans', b_free: 'Birinchi taqdimot tekin', b_prices: 'Narxlar', b_add: "Taqdimotimga 3D", b_newp: 'Yangi 3D taqdimot',
      b_min: "Kartaga o'tkazma", b_how: "Taqdimotga buyurtma bering va kartaga o'tkazma bilan to'lang (${m} dan). Chek rasmini yuboring — bir necha daqiqada tekshiramiz. Qolgani shu yerda balansda turadi.",
      b_payments: "Karta to'lovlari", b_charges: 'Sarflangan', b_none: "Hali hech narsa yo'q.", b_ok: 'Tasdiqlandi', b_rej: 'Rad etildi', b_wait: 'Tekshirilmoqda', b_refund: 'Qaytarildi', b_free_tag: 'Tekin',
      a_title: 'Sozlamalar', a_via_g: 'Google akkaunt', a_via_tg: 'Telegram akkaunt', a_lang: 'Til', a_out: 'Chiqish', a_signin_p: "Taqdimotlar, balans va to'lovlar bir joyda tursin uchun kiring.",
      h_title: 'Yordam', h_export: '.pptx faylni qanday olish mumkin', h_canva: '<b>Canva</b>: Share → Download → File type: PowerPoint → Download.',
      h_gs: '<b>Google Slides</b>: File → Download → Microsoft PowerPoint (.pptx).', h_ppt: "<b>PowerPoint / Keynote</b>: .pptx qilib saqlang.",
      err_proxy_big: "Server bu hajmdagi faylni qabul qilmadi. Kichikroq fayl yuboring yoki bizga yozing — tezda tuzatamiz.",
      err_read: "Faylni o'qib bo'lmadi. Telegram yoki chatdan sudrab tashlagan bo'lsangiz, avval kompyuterga saqlang («Save as»), so'ng shu yerdan tanlang.",
      mode_image: 'Fayl PDF yoki rasmlar edi, shuning uchun har slayd rasm bo\'lib saqlandi: 3D modellar aylanadi va Morph ishlaydi, lekin slayd matnini PowerPoint\'da tahrirlab bo\'lmaydi.', mode_conv: 'Faylingizni PowerPoint\'ga o\'girdik. Slaydlarni tekshiring — shriftlar biroz farq qilishi mumkin.',
      h_contact: 'Savolingiz qoldimi?', h_tg: 'Bizga Telegram’da yozing', help_link: 'Savol va javoblar', ws_back: 'Fayllarim'
  };
  T.uz = UZ;

  // Faqat «yangi 3D taqdimot yaratish» rejimi (tayyor taqdimotga 3D qo'shish yashirin), tahrirlash va eslatmalar.
  var Z = {
    en: {
      ed_tab_text: 'Text', ed_tab_3d: '3D model', m3_loading: 'Preparing the 3D view…', m3_none: 'There is no 3D model on this slide. Choose another slide below.',
      m3_nogl: 'Your browser can’t show 3D here. Try another browser, or change the model in PowerPoint.',
      m3_rotate: 'Rotate', m3_move: 'Move', m3_size: 'Size', m3_rx: 'Tilt (X)', m3_ry: 'Turn (Y)', m3_rz: 'Roll (Z)',
      m3_hint_rot: 'Drag the model to rotate it. Drag the corner to resize.', m3_hint_move: 'Drag the model to move it. Drag the corner to resize.',
      m3_labels: 'Remove the pointer labels on this slide (they point at the old position)', m3_reset: 'Reset', m3_saved: '✓ Saved. In PowerPoint the model stands exactly like this.',
      m3_note: 'The model looks here exactly as it will in PowerPoint. Morph transitions stay — the model will glide between the positions you set.',
      c_kicker: 'AI presentations with real 3D models', c_h1: 'Create a presentation <em>in 3D</em>',
      c_lead: 'Write a topic — AI writes the slides in any language and adds real rotating 3D models that match each slide.',
      c_p1: 'Ready in 5–10 minutes — edit the text right here', c_p2: 'Real 3D models matched to every slide’s topic', c_p3: 'Any language — English, Español, Türkçe, Polski…',
      c_cap: 'A slide from a 3D presentation. In PowerPoint the model rotates and moves on to the next slide.',
      c_s1b: 'Write your topic', c_s1p: 'Choose the language and the number of slides. Check the topic for free — you will see which 3D models we found.',
      c_s2b: 'AI builds the deck', c_s2p: 'AI writes the slides and adds fitting 3D models, labels and Morph transitions. It takes 5–10 minutes.',
      c_s3b: 'Edit & download', c_s3p: 'Fix any text right here on the site, then download the .pptx to your phone or computer.',
      c_q1: 'Can I change the text?', c_a1: 'Yes. Open the presentation and press “Edit text”: change any title or line, save, then download the file again. 3D models and transitions stay in place. You can also edit everything in PowerPoint.',
      c_q4: 'What if no model fits my topic?', c_a4: 'Press “Check topic — free” before paying: you will see the 3D models we found. If there are none, you pay nothing.',
      c_q6: 'How do I get the file?', c_a6: 'Only by downloading it here: press “Download .pptx” and save it to your phone or computer. We cannot send it by Telegram or email. Every presentation stays in “My files” for a year — you can download it again any time.',
      foot_c: 'AI writes the slides; 3D models come from open museum and Sketchfab collections (CC0 / CC BY) — authors are credited on the last slide.',
      dl_note: '📥 <b>Download the file to your phone or computer.</b> We can’t send it by Telegram or email — it is only here. It stays in “My files” for a year, so you can download it again any time.',
      sh_btn: 'Share link', sh_t: 'Share link', sh_p: 'Anyone with this link can watch the presentation in the browser — with 3D models and smooth Morph — without signing in. Your later edits appear in the link too.', sh_on: 'Link is on', sh_off: 'Link is off — it shows “not available”.', sh_open: 'Open', sh_make: 'Creating the link…', sh_err: 'Could not create the link. Please try again later.', sh_close: 'Close', 
      ed_btn: 'Edit text', ed_t: 'Edit text', ed_sub: 'Change any text on the slides. 3D models, pictures and transitions stay as they are.',
      ed_open: 'Opening the editor…', ed_slide: 'Slide {n}', ed_save: 'Save changes', ed_saving: 'Saving…',
      ed_saved: '✓ Saved. Press “Download” to get the updated file.', ed_none: 'There is no text to edit on this slide.',
      ed_k_title: 'Title', ed_k_text: 'Text', ed_k_label: 'Label', ed_dl: 'Download updated .pptx', ed_back: 'Back',
      ed_unsaved: 'You have unsaved changes on this slide. Leave without saving?',
      ed_err: 'Could not save. Reload the page and try again.', ed_rate: 'Too many saves. Please wait a minute.',
      ed_big: 'This file is too large to edit on the site. You can still download it and edit it in PowerPoint.',
      ed_fs: 'Text size', ed_fs_dn: 'Smaller text', ed_fs_up: 'Bigger text', ed_gone: 'This file is no longer available.', ed_helper: 'Transition', ed_helper_h: 'Transition slide (automatic)', ed_helper_p: 'This slide has no text: in the slide show it passes by itself and smoothly moves the 3D model to its next place (Morph). It is not counted in the slide numbers.', ed_credits: 'Credits', ed_credits_h: '3D model credits', ed_3d: '3D models are shown as pictures here — in PowerPoint they rotate.',
      nt_t: 'Your 3D presentation is ready', nt_b: '“{t}” — open the site to download it.', nt_banner: '🎉 “{t}” is ready!',
      nt_ask: '🔔 Notify me when it’s ready', nt_on: '🔔 We will notify you in this browser when it’s ready.',
      nt_close: 'You can close this page — when it’s ready the file will be waiting in “My files”.'
    },
    ru: {
      ed_tab_text: 'Текст', ed_tab_3d: '3D-модель', m3_loading: 'Готовим 3D-просмотр…', m3_none: 'На этом слайде нет 3D-модели. Выберите другой слайд ниже.',
      m3_nogl: 'Ваш браузер не может показать 3D. Попробуйте другой браузер или измените модель в PowerPoint.',
      m3_rotate: 'Вращать', m3_move: 'Двигать', m3_size: 'Размер', m3_rx: 'Наклон (X)', m3_ry: 'Поворот (Y)', m3_rz: 'Крен (Z)',
      m3_hint_rot: 'Тяните модель, чтобы повернуть. Тяните уголок, чтобы изменить размер.', m3_hint_move: 'Тяните модель, чтобы передвинуть. Тяните уголок, чтобы изменить размер.',
      m3_labels: 'Убрать подписи-указатели на этом слайде (они указывают на старое положение)', m3_reset: 'Сбросить', m3_saved: '✓ Сохранено. В PowerPoint модель будет стоять именно так.',
      m3_note: 'Здесь модель выглядит так же, как в PowerPoint. Переходы Morph сохраняются — модель плавно перейдёт между заданными положениями.',
      c_kicker: 'ИИ-презентации с настоящими 3D-моделями', c_h1: 'Создайте презентацию <em>в 3D</em>',
      c_lead: 'Напишите тему — ИИ напишет слайды на любом языке и добавит настоящие вращающиеся 3D-модели под каждый слайд.',
      c_p1: 'Готово за 5–10 минут — текст можно править прямо здесь', c_p2: 'Настоящие 3D-модели под тему каждого слайда', c_p3: 'Любой язык — русский, English, Español, Türkçe…',
      c_cap: 'Слайд 3D-презентации. В PowerPoint модель вращается и переходит на следующий слайд.',
      c_s1b: 'Напишите тему', c_s1p: 'Выберите язык и число слайдов. Проверьте тему бесплатно — увидите, какие 3D-модели мы нашли.',
      c_s2b: 'ИИ собирает презентацию', c_s2p: 'ИИ пишет слайды и добавляет подходящие 3D-модели, подписи и переходы Morph. Это 5–10 минут.',
      c_s3b: 'Правьте и скачивайте', c_s3p: 'Исправьте любой текст прямо на сайте и скачайте .pptx на телефон или компьютер.',
      c_q1: 'Можно изменить текст?', c_a1: 'Да. Откройте презентацию и нажмите «Изменить текст»: исправьте любой заголовок или строку, сохраните и скачайте файл заново. 3D-модели и переходы останутся на месте. Можно править и в PowerPoint.',
      c_q4: 'А если модели под мою тему нет?', c_a4: 'Нажмите «Проверить тему — бесплатно» до оплаты: вы увидите найденные 3D-модели. Если их нет, вы ничего не платите.',
      c_q6: 'Как получить файл?', c_a6: 'Только скачав его здесь: нажмите «Скачать .pptx» и сохраните на телефон или компьютер. Отправить его в Telegram или на почту мы не можем. Каждая презентация хранится в «Мои файлы» год — скачать заново можно в любое время.',
      foot_c: 'Слайды пишет ИИ; 3D-модели — из открытых коллекций музеев и Sketchfab (CC0 / CC BY), авторы указаны на последнем слайде.',
      dl_note: '📥 <b>Скачайте файл на телефон или компьютер.</b> Отправить его в Telegram или на почту мы не можем — он есть только здесь. Файл хранится в «Мои файлы» год, скачать заново можно в любое время.',
      sh_btn: 'Поделиться ссылкой', sh_t: 'Ссылка на просмотр', sh_p: 'Любой, у кого есть ссылка, может посмотреть презентацию в браузере — с 3D-моделями и плавным Morph — без входа. Ваши правки тоже появятся по ссылке.', sh_on: 'Ссылка включена', sh_off: 'Ссылка выключена — откроется «недоступно».', sh_open: 'Открыть', sh_make: 'Создаём ссылку…', sh_err: 'Не удалось создать ссылку. Попробуйте позже.', sh_close: 'Закрыть', 
      ed_btn: 'Изменить текст', ed_t: 'Изменить текст', ed_sub: 'Измените любой текст на слайдах. 3D-модели, картинки и переходы останутся как есть.',
      ed_open: 'Открываем редактор…', ed_slide: 'Слайд {n}', ed_save: 'Сохранить', ed_saving: 'Сохраняем…',
      ed_saved: '✓ Сохранено. Нажмите «Скачать», чтобы получить обновлённый файл.', ed_none: 'На этом слайде нет текста для правки.',
      ed_k_title: 'Заголовок', ed_k_text: 'Текст', ed_k_label: 'Подпись', ed_dl: 'Скачать обновлённый .pptx', ed_back: 'Назад',
      ed_unsaved: 'На этом слайде есть несохранённые изменения. Уйти без сохранения?',
      ed_err: 'Не удалось сохранить. Обновите страницу и попробуйте снова.', ed_rate: 'Слишком часто. Подождите минуту.',
      ed_big: 'Файл слишком большой для правки на сайте. Его можно скачать и изменить в PowerPoint.',
      ed_fs: 'Размер текста', ed_fs_dn: 'Меньше', ed_fs_up: 'Больше', ed_gone: 'Этот файл больше недоступен.', ed_helper: 'Переход', ed_helper_h: 'Слайд-переход (автоматический)', ed_helper_p: 'На этом слайде нет текста: при показе он проходит сам и плавно переносит 3D-модель на новое место (Morph). В нумерацию слайдов не входит.', ed_credits: 'Авторы', ed_credits_h: 'Авторы 3D-моделей', ed_3d: 'Здесь 3D-модели показаны картинками — в PowerPoint они вращаются.',
      nt_t: 'Ваша 3D-презентация готова', nt_b: '«{t}» — откройте сайт, чтобы скачать.', nt_banner: '🎉 «{t}» готова!',
      nt_ask: '🔔 Уведомить, когда будет готово', nt_on: '🔔 Мы уведомим вас в этом браузере, когда будет готово.',
      nt_close: 'Страницу можно закрыть — готовый файл будет ждать в «Мои файлы».'
    },
    kk: {
      ed_tab_text: 'Мәтін', ed_tab_3d: '3D модель', m3_loading: '3D көрініс дайындалуда…', m3_none: 'Бұл слайдта 3D модель жоқ. Төменнен басқа слайд таңдаңыз.',
      m3_nogl: 'Браузеріңіз 3D көрсете алмайды. Басқа браузерді қолданыңыз немесе модельді PowerPoint-та өзгертіңіз.',
      m3_rotate: 'Айналдыру', m3_move: 'Жылжыту', m3_size: 'Өлшем', m3_rx: 'Еңкею (X)', m3_ry: 'Бұрылу (Y)', m3_rz: 'Аунау (Z)',
      m3_hint_rot: 'Айналдыру үшін модельді сүйреңіз. Өлшемін өзгерту үшін бұрышын сүйреңіз.', m3_hint_move: 'Жылжыту үшін модельді сүйреңіз. Өлшемін өзгерту үшін бұрышын сүйреңіз.',
      m3_labels: 'Осы слайдтағы көрсеткіш жазуларды алып тастау (олар ескі орынды көрсетеді)', m3_reset: 'Қалпына келтіру', m3_saved: '✓ Сақталды. PowerPoint-та модель дәл осылай тұрады.',
      m3_note: 'Мұнда модель PowerPoint-тағыдай көрінеді. Morph ауысулары сақталады — модель сіз қойған орындар арасында жылжиды.',
      c_kicker: 'Нағыз 3D модельдері бар AI презентациялар', c_h1: 'Презентацияны <em>3D-да</em> жасаңыз',
      c_lead: 'Тақырып жазыңыз — AI слайдтарды кез келген тілде жазып, әр слайдқа сай айналатын нағыз 3D модельдер қосады.',
      c_p1: '5–10 минутта дайын — мәтінді осы жерде түзетуге болады', c_p2: 'Әр слайдтың тақырыбына сай нағыз 3D модельдер', c_p3: 'Кез келген тіл — қазақша, русский, English, Türkçe…',
      c_cap: '3D презентацияның слайды. PowerPoint-та модель айналып, келесі слайдқа өтеді.',
      c_s1b: 'Тақырып жазыңыз', c_s1p: 'Тіл мен слайд санын таңдаңыз. Тақырыпты тегін тексеріңіз — қандай 3D модельдер табылғанын көресіз.',
      c_s2b: 'AI презентацияны жинайды', c_s2p: 'AI слайдтарды жазып, лайықты 3D модельдер, жазулар мен Morph ауысуларын қосады. 5–10 минут.',
      c_s3b: 'Түзетіп, жүктеп алыңыз', c_s3p: 'Кез келген мәтінді сайтта түзетіп, .pptx файлын телефонға немесе компьютерге жүктеңіз.',
      c_q1: 'Мәтінді өзгертуге бола ма?', c_a1: 'Иә. Презентацияны ашып, «Мәтінді өзгерту» басыңыз: кез келген тақырыпты не жолды түзетіп, сақтаңыз да файлды қайта жүктеңіз. 3D модельдер мен ауысулар орнында қалады. PowerPoint-та да түзетуге болады.',
      c_q4: 'Тақырыбыма модель болмаса ше?', c_a4: 'Төлемге дейін «Тақырыпты тексеру — тегін» басыңыз: табылған 3D модельдерді көресіз. Жоқ болса, ештеңе төлемейсіз.',
      c_q6: 'Файлды қалай аламын?', c_a6: 'Тек осы жерден жүктеп алу арқылы: «.pptx жүктеу» басып, телефонға немесе компьютерге сақтаңыз. Оны Telegram-ға немесе поштаға жібере алмаймыз. Әр презентация «Файлдарым» бөлімінде бір жыл сақталады — кез келген уақытта қайта жүктей аласыз.',
      foot_c: 'Слайдтарды AI жазады; 3D модельдер — мұражайлар мен Sketchfab ашық жинақтарынан (CC0 / CC BY), авторлары соңғы слайдта.',
      dl_note: '📥 <b>Файлды телефонға немесе компьютерге жүктеп алыңыз.</b> Оны Telegram-ға немесе поштаға жібере алмаймыз — ол тек осында. Файл «Файлдарым» бөлімінде бір жыл сақталады, қайта жүктей аласыз.',
      sh_btn: 'Сілтемемен бөлісу', sh_t: 'Көру сілтемесі', sh_p: 'Сілтемесі бар кез келген адам презентацияны браузерде — 3D модельдермен және біркелкі Morph-пен — кірмей-ақ көре алады. Кейінгі өзгерістеріңіз де сілтемеде көрінеді.', sh_on: 'Сілтеме қосулы', sh_off: 'Сілтеме өшірулі — «қолжетімсіз» деп көрсетеді.', sh_open: 'Ашу', sh_make: 'Сілтеме жасалуда…', sh_err: 'Сілтеме жасалмады. Кейінірек қайталаңыз.', sh_close: 'Жабу', 
      ed_btn: 'Мәтінді өзгерту', ed_t: 'Мәтінді өзгерту', ed_sub: 'Слайдтардағы кез келген мәтінді өзгертіңіз. 3D модельдер, суреттер мен ауысулар өзгермейді.',
      ed_open: 'Редактор ашылуда…', ed_slide: '{n}-слайд', ed_save: 'Сақтау', ed_saving: 'Сақталуда…',
      ed_saved: '✓ Сақталды. Жаңартылған файлды алу үшін «Жүктеу» басыңыз.', ed_none: 'Бұл слайдта түзететін мәтін жоқ.',
      ed_k_title: 'Тақырып', ed_k_text: 'Мәтін', ed_k_label: 'Жазу', ed_dl: 'Жаңартылған .pptx жүктеу', ed_back: 'Артқа',
      ed_unsaved: 'Бұл слайдта сақталмаған өзгерістер бар. Сақтамай шығасыз ба?',
      ed_err: 'Сақтау мүмкін болмады. Бетті жаңартып, қайталап көріңіз.', ed_rate: 'Тым жиі. Бір минут күтіңіз.',
      ed_big: 'Файл сайтта түзету үшін тым үлкен. Оны жүктеп алып, PowerPoint-та өзгертуге болады.',
      ed_fs: 'Мәтін өлшемі', ed_fs_dn: 'Кішірек', ed_fs_up: 'Үлкенірек', ed_gone: 'Бұл файл енді қолжетімсіз.', ed_helper: 'Ауысу', ed_helper_h: 'Ауысу слайды (автоматты)', ed_helper_p: 'Бұл слайдта мәтін жоқ: көрсету кезінде ол өзі өтеді және 3D модельді жаңа орнына жайлап апарады (Morph). Слайд нөміріне кірмейді.', ed_credits: 'Авторлар', ed_credits_h: '3D модельдер авторлары', ed_3d: 'Мұнда 3D модельдер сурет болып көрінеді — PowerPoint-та олар айналады.',
      nt_t: '3D презентацияңыз дайын', nt_b: '«{t}» — жүктеу үшін сайтты ашыңыз.', nt_banner: '🎉 «{t}» дайын!',
      nt_ask: '🔔 Дайын болғанда хабарлау', nt_on: '🔔 Дайын болғанда осы браузерде хабарлаймыз.',
      nt_close: 'Бетті жабуға болады — дайын файл «Файлдарым» бөлімінде күтеді.'
    },
    uz: {
      ed_tab_text: 'Matn', ed_tab_3d: '3D model', m3_loading: '3D ko‘rinish tayyorlanmoqda…', m3_none: "Bu slaydda 3D model yo'q. Pastdan boshqa slaydni tanlang.",
      m3_nogl: "Brauzeringiz 3D ni ko'rsata olmaydi. Boshqa brauzerda oching yoki modelni PowerPoint'da o'zgartiring.",
      m3_rotate: 'Aylantirish', m3_move: 'Surish', m3_size: "O'lcham", m3_rx: 'Egish (X)', m3_ry: 'Burish (Y)', m3_rz: "Ag'darish (Z)",
      m3_hint_rot: "Aylantirish uchun modelni torting. O'lchamini o'zgartirish uchun burchagini torting.", m3_hint_move: "Surish uchun modelni torting. O'lchamini o'zgartirish uchun burchagini torting.",
      m3_labels: "Bu slayddagi ko'rsatkich yozuvlarini olib tashlash (ular eski joyni ko'rsatib qoladi)", m3_reset: 'Qaytarish', m3_saved: "✓ Saqlandi. PowerPoint'da model aynan shunday turadi.",
      m3_note: "Bu yerda model PowerPoint'dagidek ko'rinadi. Morph o'tishlari saqlanadi — model siz qo'ygan holatlar orasida silliq harakatlanadi.",
      c_kicker: 'Haqiqiy 3D modelli AI taqdimotlar', c_h1: 'Taqdimotni <em>3D da</em> yarating',
      c_lead: "Mavzu yozing — AI slaydlarni istalgan tilda yozadi va har slaydga mos aylanadigan haqiqiy 3D modellar qo'shadi.",
      c_p1: "5–10 daqiqada tayyor — matnni shu yerda tahrirlaysiz", c_p2: 'Har slayd mavzusiga mos haqiqiy 3D modellar', c_p3: 'Istalgan til — English, Español, Türkçe, Polski…',
      c_cap: "3D taqdimotdan slayd. PowerPoint'da model aylanadi va keyingi slaydga o'tadi.",
      c_s1b: 'Mavzu yozing', c_s1p: "Til va slaydlar sonini tanlang. Mavzuni tekin tekshiring — qaysi 3D modellar topilganini ko'rasiz.",
      c_s2b: 'AI taqdimotni yig‘adi', c_s2p: "AI slaydlarni yozadi, mos 3D modellar, yozuvlar va Morph o'tishlarini qo'shadi. 5–10 daqiqa.",
      c_s3b: 'Tahrirlang va yuklab oling', c_s3p: "Istalgan matnni shu saytda tuzating, so'ng .pptx ni telefon yoki kompyuteringizga yuklab oling.",
      c_q1: "Matnni o'zgartirsa bo'ladimi?", c_a1: "Ha. Taqdimotni ochib «Matnni tahrirlash» ni bosing: istalgan sarlavha yoki qatorni o'zgartiring, saqlang va faylni qayta yuklab oling. 3D modellar va o'tishlar joyida qoladi. PowerPoint'da ham tahrirlash mumkin.",
      c_q4: 'Mavzuimga model topilmasa-chi?', c_a4: "To'lovdan oldin «Mavzuni tekshirish — tekin» ni bosing: topilgan 3D modellarni ko'rasiz. Topilmasa, hech narsa to'lamaysiz.",
      c_q6: 'Faylni qanday olaman?', c_a6: "Faqat shu yerdan yuklab olib: «.pptx yuklab olish» ni bosing va telefon yoki kompyuteringizga saqlang. Uni Telegram yoki pochta orqali yubora olmaymiz. Har taqdimot «Fayllarim»da bir yil turadi — istagan paytda qayta yuklab olasiz.",
      foot_c: "Slaydlarni AI yozadi; 3D modellar muzeylar va Sketchfab'ning ochiq to'plamlaridan (CC0 / CC BY) — mualliflar oxirgi slaydda.",
      dl_note: "📥 <b>Faylni telefon yoki kompyuteringizga yuklab oling.</b> Uni Telegram yoki pochta orqali yubora olmaymiz — u faqat shu yerda. Fayl «Fayllarim»da bir yil turadi, istagan paytda qayta yuklab olasiz.",
      sh_btn: 'Havola bilan ulashish', sh_t: 'Ko‘rish havolasi', sh_p: 'Havolasi bor har kim taqdimotni brauzerda — 3D modellar va silliq Morph bilan — kirmasdan ko‘ra oladi. Keyingi tahrirlaringiz ham havolada ko‘rinadi.', sh_on: 'Havola yoqilgan', sh_off: 'Havola o‘chirilgan — «mavjud emas» deb ko‘rsatadi.', sh_open: 'Ochish', sh_make: 'Havola yaratilmoqda…', sh_err: 'Havola yaratilmadi. Keyinroq urinib ko‘ring.', sh_close: 'Yopish', 
      ed_btn: 'Matnni tahrirlash', ed_t: 'Matnni tahrirlash', ed_sub: "Slaydlardagi istalgan matnni o'zgartiring. 3D modellar, rasmlar va o'tishlar o'z holicha qoladi.",
      ed_open: 'Tahrirlash oynasi ochilmoqda…', ed_slide: '{n}-slayd', ed_save: 'Saqlash', ed_saving: 'Saqlanmoqda…',
      ed_saved: "✓ Saqlandi. Yangilangan faylni olish uchun «Yuklab olish» ni bosing.", ed_none: "Bu slaydda tahrirlanadigan matn yo'q.",
      ed_k_title: 'Sarlavha', ed_k_text: 'Matn', ed_k_label: 'Yorliq', ed_dl: 'Yangilangan .pptx ni yuklab olish', ed_back: 'Orqaga',
      ed_unsaved: "Bu slaydda saqlanmagan o'zgarishlar bor. Saqlamasdan chiqasizmi?",
      ed_err: "Saqlab bo'lmadi. Sahifani yangilab, qayta urinib ko'ring.", ed_rate: 'Juda tez-tez. Bir daqiqa kuting.',
      ed_big: "Fayl saytda tahrirlash uchun juda katta. Uni yuklab olib, PowerPoint'da o'zgartirishingiz mumkin.",
      ed_fs: "Matn o'lchami", ed_fs_dn: 'Kichikroq', ed_fs_up: 'Kattaroq', ed_gone: 'Bu fayl endi mavjud emas.', ed_helper: "O'tish", ed_helper_h: "O'tish slaydi (avtomatik)", ed_helper_p: "Bu slaydda matn yo'q: namoyishda u o'zi o'tadi va 3D modelni yangi joyiga silliq olib boradi (Morph). Slayd raqamiga kirmaydi.", ed_credits: 'Mualliflar', ed_credits_h: '3D modellar mualliflari', ed_3d: "Bu yerda 3D modellar rasm bo'lib ko'rinadi — PowerPoint'da ular aylanadi.",
      nt_t: '3D taqdimotingiz tayyor', nt_b: '«{t}» — yuklab olish uchun saytni oching.', nt_banner: '🎉 «{t}» tayyor!',
      nt_ask: '🔔 Tayyor bo‘lganda xabar berish', nt_on: '🔔 Tayyor bo‘lganda shu brauzerda xabar beramiz.',
      nt_close: "Sahifani yopsangiz bo'ladi — tayyor fayl «Fayllarim»da kutadi."
    }
  };
  Object.keys(Z).forEach(function (k) { Object.keys(Z[k]).forEach(function (n) { T[k][n] = Z[k][n]; }); });
  // Pul yechishdan oldin tasdiqlash, balansni to'ldirish (buyurtmasiz), fayl kartasini ochish.
  var Q = {
    en: {
      f_theme: 'Design', theme_auto: 'Automatic', f_volume: 'Amount of text', vol_kam: 'Brief', vol_kam_s: 'A few short points', vol_orta: 'Medium', vol_orta_s: 'Balanced', vol_kop: 'Detailed', vol_kop_s: 'Rich, full slides', cf_t: 'Create this presentation?', cf_p: '«{topic}» — {n} slides, {lang}.', cf_pay: '${p} will be taken from your balance (you have ${b}).',
      cf_free: 'This one is free — your first presentation.', cf_need: 'Your balance is ${b}. Next you will pay the missing amount by card transfer.',
      cf_go: 'Yes, create — ${p}', cf_go_free: 'Yes, create', cf_no: 'Cancel',
      tu_btn: 'Top up balance', tu_t: 'Top up your balance', tu_p: 'Transfer any amount from ${m} to one of the cards below, then enter the amount and upload the receipt. We check it and add it to your balance.',
      tu_amount: 'Amount you transferred (USD)', tu_send: 'Send receipt', tu_sent: 'Receipt sent. Your balance will be updated after we check it (usually within an hour).',
      tu_min: 'The amount must be at least ${m}.', tu_file: 'Choose the receipt file first.', f_view: 'Open',
      ed_hint: 'Click any text on the slide to edit it. Drag a 3D model to move it, drag its corner to resize, drag ⟳ to rotate.', ed_discard: 'Discard', ed_changes: 'Unsaved changes: {n}',
      ed_pick: 'Click a text or a 3D model right on the slide — or edit the texts here.', ed_texts: 'Texts on this slide', ed_model: '3D model',
      m3_hint: 'Drag the model to move it, the corner to resize, ⟳ to rotate. Fine-tune here:', m3_done: 'Done', m3_swap: '⇄ Replace model', m3_swap_t: 'Choose another 3D model', m3_swap_q: 'Search models (e.g. piston, engine)', m3_swap_go: 'Search', m3_swap_none: 'No models found. Try another word.', m3_swapping: 'Replacing the model…', m3_swapped: '✓ Model replaced on every slide where it appeared.', m3_swap_no: 'This model cannot be replaced.'},
    ru: {
      f_theme: 'Дизайн', theme_auto: 'Автоматически', f_volume: 'Объём текста', vol_kam: 'Мало', vol_kam_s: 'Несколько коротких пунктов', vol_orta: 'Средне', vol_orta_s: 'Сбалансированно', vol_kop: 'Много', vol_kop_s: 'Подробные слайды', cf_t: 'Создать эту презентацию?', cf_p: '«{topic}» — {n} слайдов, {lang}.', cf_pay: 'С баланса будет списано ${p} (у вас ${b}).',
      cf_free: 'Эта — бесплатно: ваша первая презентация.', cf_need: 'На балансе ${b}. Дальше вы оплатите недостающую сумму переводом на карту.',
      cf_go: 'Да, создать — ${p}', cf_go_free: 'Да, создать', cf_no: 'Отмена',
      tu_btn: 'Пополнить баланс', tu_t: 'Пополнение баланса', tu_p: 'Переведите любую сумму от ${m} на одну из карт ниже, затем укажите сумму и загрузите чек. Мы проверим его и зачислим на баланс.',
      tu_amount: 'Сколько вы перевели (USD)', tu_send: 'Отправить чек', tu_sent: 'Чек отправлен. Баланс обновится после проверки (обычно в течение часа).',
      tu_min: 'Сумма должна быть не меньше ${m}.', tu_file: 'Сначала выберите файл чека.', f_view: 'Открыть',
      ed_hint: 'Нажмите на любой текст на слайде, чтобы изменить его. Тяните 3D-модель, чтобы передвинуть, уголок — чтобы изменить размер, ⟳ — чтобы повернуть.', ed_discard: 'Отменить', ed_changes: 'Несохранённых изменений: {n}',
      ed_pick: 'Нажмите на текст или 3D-модель прямо на слайде — или правьте тексты здесь.', ed_texts: 'Тексты на слайде', ed_model: '3D-модель',
      m3_hint: 'Тяните модель, чтобы передвинуть, уголок — размер, ⟳ — поворот. Точная настройка:', m3_done: 'Готово', m3_swap: '⇄ Заменить модель', m3_swap_t: 'Выберите другую 3D-модель', m3_swap_q: 'Поиск моделей (например, поршень, двигатель)', m3_swap_go: 'Найти', m3_swap_none: 'Модели не найдены. Попробуйте другое слово.', m3_swapping: 'Заменяем модель…', m3_swapped: '✓ Модель заменена на всех слайдах, где она была.', m3_swap_no: 'Эту модель нельзя заменить.'},
    kk: {
      f_theme: 'Дизайн', theme_auto: 'Автоматты', f_volume: 'Мәтін көлемі', vol_kam: 'Аз', vol_kam_s: 'Бірнеше қысқа тармақ', vol_orta: 'Орташа', vol_orta_s: 'Теңгерімді', vol_kop: 'Көп', vol_kop_s: 'Толық слайдтар', cf_t: 'Бұл презентацияны жасаймыз ба?', cf_p: '«{topic}» — {n} слайд, {lang}.', cf_pay: 'Баланстан ${p} алынады (сізде ${b}).',
      cf_free: 'Бұл тегін — алғашқы презентацияңыз.', cf_need: 'Балансыңыз ${b}. Әрі қарай жетпейтін соманы картаға аударып төлейсіз.',
      cf_go: 'Иә, жасау — ${p}', cf_go_free: 'Иә, жасау', cf_no: 'Болдырмау',
      tu_btn: 'Балансты толтыру', tu_t: 'Балансты толтыру', tu_p: '${m} бастап кез келген соманы төмендегі карталардың біріне аударыңыз, содан кейін соманы жазып, чекті жүктеңіз. Тексергеннен кейін балансқа түседі.',
      tu_amount: 'Аударған сомаңыз (USD)', tu_send: 'Чекті жіберу', tu_sent: 'Чек жіберілді. Тексерілгеннен кейін баланс жаңарады (әдетте бір сағат ішінде).',
      tu_min: 'Сома кемінде ${m} болуы керек.', tu_file: 'Алдымен чек файлын таңдаңыз.', f_view: 'Ашу',
      ed_hint: 'Өзгерту үшін слайдтағы кез келген мәтінді басыңыз. Жылжыту үшін 3D модельді, өлшем үшін бұрышын, бұру үшін ⟳ сүйреңіз.', ed_discard: 'Болдырмау', ed_changes: 'Сақталмаған өзгерістер: {n}',
      ed_pick: 'Слайдтағы мәтінді немесе 3D модельді басыңыз — не мәтіндерді осында өзгертіңіз.', ed_texts: 'Слайдтағы мәтіндер', ed_model: '3D модель',
      m3_hint: 'Жылжыту үшін модельді, өлшем үшін бұрышын, бұру үшін ⟳ сүйреңіз. Дәл баптау:', m3_done: 'Дайын', m3_swap: '⇄ Модельді ауыстыру', m3_swap_t: 'Басқа 3D модельді таңдаңыз', m3_swap_q: 'Модель іздеу (мысалы, поршень, қозғалтқыш)', m3_swap_go: 'Іздеу', m3_swap_none: 'Модель табылмады. Басқа сөзді жазыңыз.', m3_swapping: 'Модель ауыстырылуда…', m3_swapped: '✓ Модель ол болған барлық слайдта ауыстырылды.', m3_swap_no: 'Бұл модельді ауыстыруға болмайды.'},
    uz: {
      f_theme: 'Dizayn', theme_auto: 'Avtomatik', f_volume: 'Matn hajmi', vol_kam: 'Kam', vol_kam_s: 'Bir nechta qisqa band', vol_orta: "O'rtacha", vol_orta_s: 'Muvozanatli', vol_kop: "Ko'p", vol_kop_s: "To'liq, batafsil slaydlar", cf_t: 'Shu taqdimot yaratilsinmi?', cf_p: '«{topic}» — {n} slayd, {lang}.', cf_pay: "Balansingizdan ${p} yechiladi (sizda ${b}).",
      cf_free: 'Bu bepul — birinchi taqdimotingiz.', cf_need: "Balansingiz ${b}. Keyingi qadamda yetmagan summani kartaga o'tkazib to'laysiz.",
      cf_go: 'Ha, yaratish — ${p}', cf_go_free: 'Ha, yaratish', cf_no: 'Bekor qilish',
      tu_btn: "Balansni to'ldirish", tu_t: "Balansni to'ldirish", tu_p: "${m} dan boshlab istalgan summani quyidagi kartalardan biriga o'tkazing, so'ng summani yozib chekni yuklang. Tekshirib, balansingizga qo'shamiz.",
      tu_amount: "O'tkazgan summangiz (USD)", tu_send: 'Chekni yuborish', tu_sent: "Chek yuborildi. Tekshirilgach balans yangilanadi (odatda bir soat ichida).",
      tu_min: "Summa kamida ${m} bo'lishi kerak.", tu_file: 'Avval chek faylini tanlang.', f_view: 'Ochish',
      ed_hint: "Slayddagi istalgan matnni bosib o'zgartiring. 3D modelni surish uchun torting, o'lchami uchun burchagini, aylantirish uchun ⟳ ni torting.", ed_discard: 'Bekor qilish', ed_changes: "Saqlanmagan o'zgarishlar: {n}",
      ed_pick: "Slayddagi matn yoki 3D modelni bosing — yoki matnlarni shu yerda o'zgartiring.", ed_texts: 'Slayddagi matnlar', ed_model: '3D model',
      m3_hint: "Surish uchun modelni, o'lcham uchun burchagini, aylantirish uchun ⟳ ni torting. Aniq sozlash:", m3_done: 'Tayyor', m3_swap: '⇄ Modelni almashtirish', m3_swap_t: 'Boshqa 3D modelni tanlang', m3_swap_q: "Model qidirish (masalan, porshen, dvigatel)", m3_swap_go: 'Qidirish', m3_swap_none: "Model topilmadi. Boshqa so'z yozib ko'ring.", m3_swapping: 'Model almashtirilmoqda…', m3_swapped: "✓ Model u turgan hamma slaydlarda almashtirildi.", m3_swap_no: "Bu modelni almashtirib bo'lmaydi."}
  };
  Object.keys(Q).forEach(function (k) { Object.keys(Q[k]).forEach(function (n) { T[k][n] = Q[k][n]; }); });
  // Til sahifalari (/ru/, /uz/, /es/ ...): server matni o'sha tilda, interfeys ham URL tilida (yo'q bo'lsa — inglizcha).
  // `/` ga qaytgan mijoz ilgari o'zi tanlagan tilga o'tkaziladi; brauzer tili esa faqat taklif (pastda).
  var SEO = window.G3D_SEO || null;
  if (SEO && SEO.lang === 'en' && location.pathname === '/') {
    var chosen = localStorage.getItem('g3d_lang');
    if (chosen && chosen !== 'en' && SEO.urls[chosen]) location.replace(SEO.urls[chosen] + location.search + location.hash);
  }
  var lang = SEO ? SEO.lang : (localStorage.getItem('g3d_lang') || ((navigator.language || 'en').slice(0, 2)));
  if (!T[lang]) lang = ({ky: 'ru', tg: 'ru', be: 'ru', uk: 'ru', az: 'ru'})[lang] || 'en';
  function t(k, v) {
    var s = (T[lang] && T[lang][k]) || T.en[k] || k;
    if (v) Object.keys(v).forEach(function (n) { s = s.split('{' + n + '}').join(v[n]); });
    return s;
  }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  var view = $('#view');
  var state = {cfg: null, user: null, timer: 0, upload: null, picks: {}, labels: true, file: null, mode: 'up', check: null, form: {}};

  var src = (location.search.match(/[?&]src=([\w.-]{1,40})/) || [])[1];
  if (src) localStorage.setItem('g3d_src', src);

  function api(path, opts) {
    opts = opts || {};
    var init = {method: opts.method || 'GET', credentials: 'same-origin', headers: {}};
    if (opts.json) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.json); }
    if (opts.form) init.body = opts.form;
    return fetch('/api/v1' + path, init).then(function (r) {
      return r.json().catch(function () { return {ok: false, error: t('err_net')}; }).then(function (d) { d.status_code = r.status; return d; });
    }, function () { return {ok: false, error: t('err_net')}; });
  }

  function applyStatic() {
    document.documentElement.lang = lang;
    $$('[data-t]').forEach(function (el) {
      var k = el.getAttribute('data-t');
      el.textContent = t(k === 'foot' && !upOn() ? 'foot_c' : k);
    });
    $$('[data-l]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-l') === lang); });
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-l]');
    if (!b) return;
    var l = b.getAttribute('data-l');
    localStorage.setItem('g3d_lang', l);
    if (SEO && SEO.urls[l]) { if (l !== SEO.lang) location.href = SEO.urls[l] + location.hash; return; }
    lang = l; applyStatic(); route();
  });
  (function langHint() {     // brauzer tili boshqa bo'lsa — o'sha tildagi sahifani taklif qiladi (majburan emas)
    if (!SEO || localStorage.getItem('g3d_hint_off')) return;
    var pref = localStorage.getItem('g3d_lang') || (navigator.language || '').slice(0, 2).toLowerCase();
    if (!pref || pref === SEO.lang || !SEO.urls[pref] || !SEO.hints[pref]) return;
    var bar = document.createElement('div');
    bar.className = 'g-langhint'; bar.lang = pref;
    bar.innerHTML = '<a href="' + SEO.urls[pref] + '">' + esc(SEO.hints[pref]) + ' →</a><button type="button" aria-label="Close">×</button>';
    view.parentNode.insertBefore(bar, view);
    $('a', bar).addEventListener('click', function () { localStorage.setItem('g3d_lang', pref); this.href = SEO.urls[pref] + location.hash; });
    $('button', bar).addEventListener('click', function () { localStorage.setItem('g3d_hint_off', '1'); bar.remove(); });
  })();

  // Tayyor taqdimotga 3D qo'shish saytda ko'rinadimi (admin: /admin2 → «Tayyor taqdimotga 3D»). Standart — yashirin.
  function upOn() { return !!(state.cfg && state.cfg.upgrade); }
  function ct(k, v) { return t(upOn() ? k : 'c_' + k, v); }
  function money(v) { v = +v || 0; return v % 1 ? v.toFixed(2) : String(v); }
  function initials(u) { var n = (u.name || u.email || '?').trim(); return n.charAt(0).toUpperCase(); }
  function day(ts) {
    try { return new Date(ts * 1000).toLocaleDateString(({kk: 'kk-KZ', uz: 'uz-Latn-UZ'})[lang] || lang, {day: 'numeric', month: 'short', year: 'numeric'}); } catch (e) { return ''; }
  }

  function header() {
    var u = state.user;
    $('#signin').hidden = !!u; $('#signin-m').hidden = !!u;
    $('#me').hidden = !u; $('#top-ava').hidden = !u; $('#top-bal').hidden = !u; $('#side-bal').hidden = !u;
    if (!u) { $('#files-n').hidden = true; return; }
    $('#me-ava').textContent = $('#top-ava').textContent = initials(u);
    $('#me-name').textContent = u.name || '';
    $('#me-mail').textContent = u.email || (u.telegram ? 'Telegram' : '');
    $('#top-bal').textContent = $('#side-bal').textContent = '$' + money(u.credit_usd);
    if (typeof u.files === 'number') { $('#files-n').textContent = u.files; $('#files-n').hidden = !u.files; }
  }
  $('#signin').addEventListener('click', function () { signIn(); });
  $('#signin-m').addEventListener('click', function () { signIn(); });

  function markNav(name) {
    $$('[data-nav]').forEach(function (a) { a.classList.toggle('on', a.getAttribute('data-nav') === name); });
  }

  // ───────────────────────────────────────────── sheet
  function sheet(html) {
    $('#sheet-body').innerHTML = html;
    $('#sheet').hidden = false;
    return $('#sheet-body');
  }
  function closeSheet() { $('#sheet').hidden = true; clearInterval(state.tgPoll); }
  $('#sheet-x').addEventListener('click', closeSheet);
  $('#sheet').addEventListener('click', function (e) { if (e.target.id === 'sheet') closeSheet(); });

  function signIn(after) {
    state.afterLogin = after || null;
    var cfg = state.cfg || {};
    var body = sheet('<h2>' + t('signin_t') + '</h2><p>' + t('signin_p') + '</p><div class="g-auth">' +
      (cfg.google ? '<a class="g-btn g-google" href="/api/v1/auth/google/start?next=3d&lang=' + lang + '"><svg width="20" height="20" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>' + t('google') + '</a>' : '') +
      (cfg.bot ? '<button class="g-btn g-tg" id="tg-login">✈️ ' + t('telegram') + '</button>' : '') +
      '</div><p class="g-note" id="tg-note" hidden style="margin-top:12px">' + t('tg_wait') + '</p>');
    var tg = $('#tg-login', body);
    if (tg) tg.addEventListener('click', function () {
      api('/auth/start', {method: 'POST', json: {}}).then(function (d) {
        if (!d.ok) return alert(d.error || t('err_net'));
        window.open(d.url, '_blank');
        $('#tg-note').hidden = false;
        clearInterval(state.tgPoll);
        var tries = 0;
        state.tgPoll = setInterval(function () {
          if (++tries > 150) return clearInterval(state.tgPoll);
          api('/auth/poll?token=' + encodeURIComponent(d.token)).then(function (p) {
            if (p.ok && p.status === 'ok') { clearInterval(state.tgPoll); closeSheet(); hello().then(function () { if (state.afterLogin) state.afterLogin(); }); }
          });
        }, 2000);
      });
    });
  }

  function hello() {
    return api('/g3d/hello', {method: 'POST', json: {src: localStorage.getItem('g3d_src') || ''}}).then(function (d) {
      if (d.ok) { state.user = d.user; header(); }
      return d;
    });
  }

  // ───────────────────────────────────────────── home
  function freeNow() {
    var cfg = state.cfg || {}, pr = cfg.prices || {};
    return !!pr.free_first && (!state.user || state.user.free);
  }

  function modeCard(key) {
    var pr = (state.cfg || {}).prices || {};
    var price = key === 'up' ? (freeNow() ? '<span class="g-free">' + t('free_badge') + '</span> <small>' + t('then_price', {p: pr.upgrade}) + '</small>'
      : '<b>$' + pr.upgrade + '</b>') : '<b>' + t('new_price', {p: pr['new']}) + '</b>';
    return '<button type="button" class="g-mode' + (state.mode === key ? ' on' : '') + '" data-mode="' + key + '">' +
      '<span class="g-mode-ico">' + (key === 'up' ? '⬆' : '✨') + '</span><span class="g-mode-txt"><b>' + t(key === 'up' ? 'm_up_t' : 'm_new_t') + '</b>' +
      '<small>' + t(key === 'up' ? 'm_up_p' : 'm_new_p') + '</small><span class="g-mode-price">' + price + '</span></span></button>';
  }

  function upPanel(cfg) {
    return '<label class="g-drop" id="drop"><span class="g-ico">⬆</span><b>' + t('drop_b') + '</b><small>' + t('drop_s', {mb: cfg.max_mb}) + '</small>' +
      '<input type="file" id="file" accept=".pptx,.pptm,.ppsx,.potx,.ppt,.odp,.key,.pdf,.zip,.html,.htm,.png,.jpg,.jpeg,.webp"></label>' +
      '<div class="g-how-export">' + t('export_hint') + '</div>';
  }

  // Taqdimot tili o'zi tanlanadi: mavzu yozilgan alifbodan (xitoy, yapon, koreys, hind, gruzin...), bo'lmasa brauzer
  // tilidan. Mijoz tilni o'zi o'zgartirsa — boshqa tegilmaydi. Aks holda xitoycha mavzu inglizcha taqdimot bo'lardi.
  var BROWSER_LANG = {en: 'English', ru: 'Russian', kk: 'Kazakh', uz: 'Uzbek', es: 'Spanish', fr: 'French', de: 'German',
    it: 'Italian', pt: 'Portuguese', pl: 'Polish', uk: 'Ukrainian', tr: 'Turkish', az: 'Azerbaijani', ky: 'Kyrgyz',
    tg: 'Tajik', tk: 'Turkmen', ka: 'Georgian', hy: 'Armenian', ro: 'Romanian', cs: 'Czech', nl: 'Dutch', sv: 'Swedish',
    el: 'Greek', hu: 'Hungarian', id: 'Indonesian', ms: 'Malay', vi: 'Vietnamese', hi: 'Hindi', zh: 'Chinese (Simplified)',
    ja: 'Japanese', ko: 'Korean', yo: '=Yoruba', ha: '=Hausa', ig: '=Igbo', sw: '=Swahili', am: '=Amharic',
    bn: '=Bengali', th: '=Thai', fil: '=Filipino', tl: '=Tagalog', ne: '=Nepali', mn: '=Mongolian', fi: '=Finnish',
    da: '=Danish', no: '=Norwegian', nb: '=Norwegian', bg: '=Bulgarian', sr: '=Serbian', hr: '=Croatian', sk: '=Slovak',
    lt: '=Lithuanian', lv: '=Latvian', et: '=Estonian', ta: '=Tamil', te: '=Telugu', mr: '=Marathi', so: '=Somali'};
  var SCRIPT_LANG = [[/[぀-ヿ]/, 'Japanese'], [/[가-힯]/, 'Korean'], [/[一-鿿]/, 'Chinese (Simplified)'],
    [/[ऀ-ॿ]/, 'Hindi'], [/[Ⴀ-ჿ]/, 'Georgian'], [/[԰-֏]/, 'Armenian'], [/[Ͱ-Ͽ]/, 'Greek'],
    [/[ሀ-፿]/, '=Amharic'], [/[฀-๿]/, '=Thai'], [/[ঀ-৿]/, '=Bengali'], [/[஀-௿]/, '=Tamil'],
    [/[ఀ-౿]/, '=Telugu'], [/[က-႟]/, '=Burmese'], [/[ក-៿]/, '=Khmer'], [/[຀-໿]/, '=Lao'],
    [/[ẹọṣẸỌṢ]/, '=Yoruba'], [/[ɓɗƙƁƊƘ]/, '=Hausa'], [/[ụịṅỤỊṄ]/, '=Igbo']];
  function guessLang(topic) {
    for (var i = 0; i < SCRIPT_LANG.length; i++) if (SCRIPT_LANG[i][0].test(topic || '')) return SCRIPT_LANG[i][1];
    return '';
  }
  function browserLang() {
    var code = (navigator.language || 'en').toLowerCase();
    return BROWSER_LANG[code.split('-')[0]] || 'English';
  }
  function applyLang(name) {             // 'French' — ro'yxatdagi til; '=Yoruba' — «Boshqa til» maydoniga
    var sel = $('#n-lang');
    if (!sel || !name) return;
    var other = name.charAt(0) === '=';
    var val = other ? '__other' : name;
    if (!other && !$$('#n-lang option').some(function (o) { return o.value === name; })) return;
    sel.value = val;
    $('#n-other-box').hidden = !other;
    if (other) $('#n-other').value = name.slice(1);
    state.form.language = val; state.form.other = other ? name.slice(1) : '';
  }

  function newPanel(cfg) {
    var f = state.form, pr = cfg.prices || {};
    var langs = (cfg.languages || []).map(function (l) {
      return '<option value="' + esc(l.key) + '"' + (f.language === l.key ? ' selected' : '') + '>' + esc(l.label) + (l.label !== l.key ? ' — ' + esc(l.key) : '') + '</option>';
    }).join('');
    var sizes = (cfg.sizes || [5, 8, 10, 12, 15]).map(function (n) { return '<option' + ((+f.slides || 8) === n ? ' selected' : '') + '>' + n + '</option>'; }).join('');
    return '<form class="g-new" id="newform" autocomplete="off">' +
      '<label class="g-field"><span>' + t('f_topic') + '</span><input id="n-topic" maxlength="300" placeholder="' + esc(t('f_topic_ph')) + '" value="' + esc(f.topic || '') + '"></label>' +
      '<div class="g-row2"><label class="g-field"><span>' + t('f_lang') + '</span><select id="n-lang">' + langs + '<option value="__other"' + (f.language === '__other' ? ' selected' : '') + '>' + t('f_other') + '</option></select></label>' +
      '<label class="g-field g-small"><span>' + t('f_slides') + '</span><select id="n-slides">' + sizes + '</select></label></div>' +
      '<label class="g-field" id="n-other-box"' + (f.language === '__other' ? '' : ' hidden') + '><input id="n-other" maxlength="40" placeholder="' + esc(t('f_other_ph')) + '" value="' + esc(f.other || '') + '"></label>' +
      // Muqova uchun ixtiyoriy maydonlar (ism, guruh, universitet) — ko'rinib turadi, «Istaklar» ichida yashirinmaydi.
      '<fieldset class="g-cover"><legend>' + t('f_cover') + '</legend><div class="g-row3">' +
      '<label class="g-field"><span>' + t('f_name') + '</span><input id="n-author" maxlength="80" autocomplete="name" value="' + esc(f.author || '') + '"></label>' +
      '<label class="g-field"><span>' + t('f_group') + '</span><input id="n-group" maxlength="60" value="' + esc(f.group || '') + '"></label>' +
      '<label class="g-field"><span>' + t('f_univ') + '</span><input id="n-univ" maxlength="120" autocomplete="organization" value="' + esc(f.university || '') + '"></label>' +
      '</div><div class="g-note">' + t('f_cover_note') + '</div></fieldset>' +
      // Matn hajmi (Gamma'dagidek) va dizayn uslubi — mijoz o'zi tanlaydi.
      '<div class="g-field"><span>' + t('f_volume') + '</span><div class="g-seg" id="n-volume" role="radiogroup">' +
      ['kam', 'orta', 'kop'].map(function (v) {
        var on = (f.volume || 'orta') === v;
        return '<button type="button" role="radio" aria-checked="' + on + '" class="' + (on ? 'on' : '') + '" data-v="' + v + '"><b>' + t('vol_' + v) + '</b><small>' + t('vol_' + v + '_s') + '</small></button>';
      }).join('') + '</div></div>' +
      '<div class="g-field"><span>' + t('f_theme') + ' <small class="g-muted" id="n-theme-name">' + esc(themeName(f.style)) + '</small></span>' +
      '<div class="g-themes" id="n-themes" role="radiogroup">' +
      '<button type="button" role="radio" aria-checked="' + !f.style + '" class="g-theme g-theme-auto' + (!f.style ? ' on' : '') + '" data-k=""><span class="g-theme-auto-ico">✨</span><b>' + t('theme_auto') + '</b></button>' +
      (cfg.themes || []).map(function (th) {
        var on = f.style === th.key;
        return '<button type="button" role="radio" aria-checked="' + on + '" class="g-theme' + (on ? ' on' : '') + '" data-k="' + esc(th.key) + '" title="' + esc(themeName(th.key)) + '">' +
          '<img loading="lazy" src="' + esc(th.img) + '" alt="" width="160" height="90" style="background:linear-gradient(135deg,#' + esc(th.bg) + ',#' + esc(th.bg2) + ')"><b>' + esc(themeName(th.key)) + '</b></button>';
      }).join('') + '</div></div>' +
      '<details class="g-more"' + (f.preferences ? ' open' : '') + '><summary>' + t('f_wish') + '</summary>' +
      '<label class="g-field"><textarea id="n-wish" rows="2" maxlength="1000" placeholder="' + esc(t('f_wish_ph')) + '">' + esc(f.preferences || '') + '</textarea></label></details>' +
      '<div id="n-check"></div>' +
      '<div class="g-new-go"><button type="button" class="g-btn g-ghost" id="n-check-btn">' + t('check_btn') + '</button>' +
      '<button type="submit" class="g-btn" id="n-create">' + t('create_btn', {p: pr['new']}) + '</button></div></form>';
  }

  function themeName(key) {
    if (!key) return t('theme_auto');
    var th = ((state.cfg || {}).themes || []).filter(function (x) { return x.key === key; })[0];
    return th ? (th.name[lang] || th.name.en) : key;
  }

  function readForm() {
    var f = state.form;
    f.topic = ($('#n-topic') || {}).value || '';
    f.language = ($('#n-lang') || {}).value || 'English';
    f.other = ($('#n-other') || {}).value || '';
    f.slides = +(($('#n-slides') || {}).value || 8);
    f.preferences = ($('#n-wish') || {}).value || '';
    f.author = ($('#n-author') || {}).value || '';
    f.group = ($('#n-group') || {}).value || '';
    f.university = ($('#n-univ') || {}).value || '';
    return {topic: f.topic.trim(), language: f.language === '__other' ? f.other.trim() : f.language, slides: f.slides,
            preferences: f.preferences, author: f.author.trim(), group: f.group.trim(), university: f.university.trim(),
            style: f.style || '', volume: f.volume || 'orta'};
  }

  function showCheck(c) {
    var box = $('#n-check');
    if (!box) return;
    if (!c) { box.innerHTML = ''; return; }
    if (c.loading) { box.innerHTML = '<div class="g-alert info">' + t('checking_topic') + '</div>'; return; }
    if (c.error) { box.innerHTML = '<div class="g-alert bad">' + esc(c.error) + '</div>'; return; }
    if (!c.fits) { box.innerHTML = '<div class="g-alert bad">' + t('no_fit') + '</div>'; return; }
    box.innerHTML = '<div class="g-alert ok">' + (c.models.length ? t('fits') : t('fits_anat')) +
      (c.models.length ? '<div class="g-found">' + c.models.map(function (m) { return '<figure><img loading="lazy" src="' + esc(m.cut || m.thumb) + '" alt=""><figcaption>' + esc(m.name) + '</figcaption></figure>'; }).join('') + '</div>' : '') + '</div>';
  }

  function checkTopic() {
    var data = readForm();
    if (data.topic.length < 3) { showCheck({error: t('topic_short')}); return Promise.resolve(null); }
    var key = data.topic + '|' + data.language;
    if (state.check && state.check.key === key && !state.check.loading) { showCheck(state.check); return Promise.resolve(state.check); }
    state.check = {key: key, loading: true}; showCheck(state.check);
    return api('/g3d/new/check', {method: 'POST', json: {topic: data.topic, language: data.language}}).then(function (d) {
      state.check = d.ok ? {key: key, fits: d.fits, models: d.models || []} : {key: key, error: d.error || t('err_net')};
      showCheck(state.check);
      return state.check;
    });
  }

  function createNew(btn) {
    var data = readForm();
    if (data.topic.length < 3) return showCheck({error: t('topic_short')});
    if (!state.user) {
      try { sessionStorage.setItem('g3d_form', JSON.stringify(state.form)); } catch (e) {}
      return signIn(function () { route(); });
    }
    btn.disabled = true;
    askNotify();
    checkTopic().then(function (c) {
      if (!c || c.error || !c.fits) { btn.disabled = false; return; }
      confirmCreate(data).then(function (yes) {
        if (!yes) { btn.disabled = false; return; }
        api('/g3d/new', {method: 'POST', json: data}).then(function (d) {
          btn.disabled = false;
          if (d.status_code === 401) return signIn(function () { route(); });
          if (!d.ok) return showCheck({error: d.error || t('err_net')});
          state.form = {}; state.check = null;
          hello();                                   // yon paneldagi balans darhol yangilansin
          location.hash = '#/u/' + d.upload;
          if (d.need_payment) setTimeout(function () { payment({id: d.upload, type: 'new'}, d); }, 300);
        });
      });
    });
  }
  // Pul yechishdan oldin: nima, qancha va balansda qancha bor — mijoz bir marta tasdiqlaydi.
  function confirmCreate(data) {
    var pr = (state.cfg || {}).prices || {}, price = parseFloat(pr['new']) || 0, bal = parseFloat((state.user || {}).credit_usd) || 0;
    var free = freeNow(), enough = free || bal >= price;
    var langName = (($('#n-lang') || {}).selectedOptions || [])[0] ? $('#n-lang').selectedOptions[0].textContent.split(' — ')[0] : data.language;
    if (data.language && $('#n-lang') && $('#n-lang').value === '__other') langName = data.language;
    return new Promise(function (ok) {
      var done = false;
      var finish = function (v) { if (done) return; done = true; closeSheet(); ok(v); };
      var body = sheet('<h2>' + t('cf_t') + '</h2><p>' + esc(t('cf_p', {topic: data.topic, n: data.slides, lang: langName})) + '</p>' +
        '<p class="g-muted">' + esc(t('f_theme')) + ': <b>' + esc(themeName(data.style)) + '</b> · ' + esc(t('f_volume')) + ': <b>' + esc(t('vol_' + (data.volume || 'orta'))) + '</b></p>' +
        '<div class="g-alert ' + (enough ? 'info' : 'warn') + '">' + (free ? t('cf_free') : enough ? t('cf_pay', {p: money(price), b: money(bal)}) : t('cf_need', {b: money(bal)})) + '</div>' +
        '<div class="g-new-go"><button type="button" class="g-btn g-ghost" id="cf-no">' + t('cf_no') + '</button>' +
        '<button type="button" class="g-btn" id="cf-go">' + (free ? t('cf_go_free') : t('cf_go', {p: money(price)})) + '</button></div>');
      $('#cf-go', body).addEventListener('click', function () { finish(true); });
      $('#cf-no', body).addEventListener('click', function () { finish(false); });
      var watch = setInterval(function () { if ($('#sheet').hidden) { clearInterval(watch); finish(false); } }, 300);
    });
  }

  function home() {
    var cfg = state.cfg || {prices: {}, max_mb: 60};
    var pr = cfg.prices || {};
    var up = upOn();
    if (!up) state.mode = 'new';
    var prices = (up ? '<div class="g-card g-price">' + (pr.free_first ? '<span class="g-free">' + t('p_free') + '</span>' : '') + '<div class="v">$' + pr.upgrade + '</div><b>' + t('p_up_t') + '</b><div class="s">' + t('p_up_s') + '</div></div>' : '') +
      '<div class="g-card g-price"><div class="v">$' + pr['new'] + '</div><b>' + t('p_new_t') + '</b><div class="s">' + t('p_new_s') + '</div></div>';
    var demo = up ? '<div class="g-ba" id="ba"><img src="/static/g3d/before.jpg" alt="" width="1280" height="720"><img class="g-after" src="/static/g3d/after.jpg" alt="" width="1280" height="720">' +
      '<span class="g-tag l">' + t('before') + '</span><span class="g-tag r">' + t('after') + '</span><span class="g-handle"></span>' +
      '<input type="range" min="0" max="100" value="42" aria-label="compare"></div><div class="g-cap">' + t('ba_cap') + '</div>'
      : '<div class="g-ba g-demo"><img src="/static/g3d/after.jpg" alt="" width="1280" height="720"><span class="g-tag r">3D</span></div><div class="g-cap">' + t('c_cap') + '</div>';
    // Til sahifasida sarlavha va kirish matni server yozgan (o'sha tilda) — ikki marta chiqmasin; «qanday ishlaydi» va
    // narx ham sahifaning pastki qismida (server matni) bor.
    var sh = SEO && $('#seo-hero');
    if (sh) sh.hidden = true;
    var h1 = sh ? esc($('h1', sh).textContent) : ct('h1'), lead = sh ? esc($('.g-lead', sh).textContent) : ct('lead');
    view.innerHTML =
      '<section class="g-hero"><div class="g-wrap g-hero-grid"><div>' +
      '<span class="g-kicker">' + (freeNow() ? '🎁 ' + t('kick_free') : '✦ ' + ct('kicker')) + '</span><h1 class="g-h1">' + h1 + '</h1><p class="g-lead">' + lead + '</p>' +
      (up ? '<div class="g-modes">' + modeCard('up') + modeCard('new') + '</div>' : '') +
      '<div class="g-panel">' + (state.mode === 'new' ? newPanel(cfg) : upPanel(cfg)) + '</div><div id="up-state"></div></div>' +
      '<div>' + demo +
      '<ul class="g-points" style="margin-top:16px"><li>' + ct('p1') + '</li><li>' + ct('p2') + '</li><li>' + ct('p3') + '</li></ul>' +
      (sh ? '<a class="g-helplink" href="#examples">' + esc($('a.g-ghost', sh).textContent) + ' →</a>' : '') + '</div></div></section>' +
      (sh ? '' : '<section class="g-sec g-sec-how"><div class="g-wrap"><h2 class="g-h2">' + t('how') + '</h2><div class="g-steps">' +
      [1, 2, 3].map(function (n) { return '<div class="g-card g-step"><span class="g-num">' + n + '</span><b>' + ct('s' + n + 'b') + '</b><p>' + ct('s' + n + 'p') + '</p></div>'; }).join('') +
      '</div></div></section>' +
      '<section class="g-sec g-sec-price"><div class="g-wrap"><h2 class="g-h2">' + t('prices') + '</h2><div class="g-prices' + (up ? ' two' : ' one') + '">' + prices + '</div>' +
      '<p class="g-note" style="margin-top:8px">' + t('topup_note', {m: pr.min_topup}) + '</p></div></section>') +
      '<div class="g-wrap"><a class="g-helplink" href="#/help">❔ ' + t('help_link') + ' →</a></div>';
    var ba = $('#ba');
    if (ba) {
      var range = $('input', ba);
      var cut = function () { ba.style.setProperty('--cut', range.value + '%'); };
      range.addEventListener('input', cut); cut();
    }
    $$('.g-mode').forEach(function (b) {
      b.addEventListener('click', function () {
        if (state.mode === 'new') readForm();
        state.mode = b.getAttribute('data-mode');
        var y = window.scrollY; home(); window.scrollTo(0, y);
      });
    });
    if (state.mode === 'new') {
      $('#n-lang').addEventListener('change', function () { state.form.langTouched = true; $('#n-other-box').hidden = this.value !== '__other'; if (this.value === '__other') $('#n-other').focus(); });
      if (!state.form.langTouched) {
        if (!state.form.language) applyLang(browserLang());
        $('#n-topic').addEventListener('input', function () {
          var g = !state.form.langTouched && guessLang(this.value);
          if (g) applyLang(g);
        });
      }
      $('#n-other').addEventListener('input', function () { state.form.langTouched = true; });
      $('#n-check-btn').addEventListener('click', function () { checkTopic(); });
      $$('#n-volume button').forEach(function (b) {
        b.addEventListener('click', function () {
          state.form.volume = b.getAttribute('data-v');
          $$('#n-volume button').forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-checked', on); });
        });
      });
      $$('#n-themes .g-theme').forEach(function (b) {
        b.addEventListener('click', function () {
          state.form.style = b.getAttribute('data-k');
          $$('#n-themes .g-theme').forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-checked', on); });
          $('#n-theme-name').textContent = themeName(state.form.style);
        });
      });
      $('#newform').addEventListener('submit', function (e) { e.preventDefault(); createNew($('#n-create')); });
      if (state.check && !state.check.loading) showCheck(state.check);
      return;
    }
    var drop = $('#drop'), input = $('#file');
    ['dragenter', 'dragover'].forEach(function (e) { drop.addEventListener(e, function (ev) { ev.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (e) { drop.addEventListener(e, function () { drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (ev) { ev.preventDefault(); ev.stopPropagation(); var f = droppedFile(ev); if (f) pick(f); });
    input.addEventListener('click', function (ev) { if (!state.user) { ev.preventDefault(); signIn(function () { input.click(); }); } });
    input.addEventListener('change', function () { if (input.files[0]) pick(input.files[0]); });
    if (state.file && state.user) { var f = state.file; state.file = null; pick(f); }
  }

  function droppedFile(ev) {
    var dt = ev.dataTransfer || {};
    if (dt.files && dt.files[0]) return dt.files[0];
    var items = dt.items ? Array.prototype.slice.call(dt.items) : [];
    for (var i = 0; i < items.length; i++) if (items[i].kind === 'file') return items[i].getAsFile();
    return null;
  }
  // Fayl yuklash maydonidan tashqariga tashlansa ham: brauzer faylni ochib yubormaydi, bosh sahifada — yuklanadi.
  window.addEventListener('dragover', function (ev) { ev.preventDefault(); });
  window.addEventListener('drop', function (ev) {
    ev.preventDefault();
    var f = droppedFile(ev);
    if (f && $('#drop')) pick(f);
  });

  function pick(file) {
    if (!/\.(pptx|pptm|ppsx|potx|ppt|odp|key|pdf|zip|html?|png|jpe?g|webp)$/i.test(file.name)) return upState('<div class="g-alert bad">' + t('err_pptx') + '</div>');
    state.picking = file.name;
    if (!state.user) { state.file = file; return signIn(function () { var f = state.file; state.file = null; pick(f); }); }
    upState('<div class="g-alert info">' + t('uploading', {p: 0}) + '</div>');
    // Telegram (va ba'zi ilovalar) dan sudrab tashlangan fayl hali diskka to'liq yozilmagan bo'ladi: avval o'qib olinadi,
    // o'qilmasa — biroz kutib yana urinadi; baribir bo'lmasa — aniq ko'rsatma.
    readFile(file, 4).then(function (copy) { send(copy); }, function () {
      upState('<div class="g-alert bad">' + t('err_read') + '</div>');
    });
  }
  function readFile(file, tries) {
    var read = file.arrayBuffer ? file.arrayBuffer() : new Promise(function (ok, bad) {
      var r = new FileReader(); r.onload = function () { ok(r.result); }; r.onerror = bad; r.readAsArrayBuffer(file);
    });
    return read.then(function (buf) {
      if (!buf.byteLength) throw new Error('empty');
      return new Blob([buf], {type: file.type || 'application/octet-stream'});
    }).catch(function (e) {
      if (tries <= 1) throw e;
      return new Promise(function (ok) { setTimeout(ok, 900); }).then(function () { return readFile(file, tries - 1); });
    });
  }
  function send(blob) {
    var file = {name: state.picking || 'presentation.pptx'};
    var form = new FormData();
    form.append('file', blob, file.name);
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/v1/g3d/upload');
    xhr.upload.onprogress = function (e) { if (e.lengthComputable) upState('<div class="g-alert info">' + t('uploading', {p: Math.round(e.loaded / e.total * 100)}) + '</div>'); };
    xhr.onload = function () {
      var d = {};
      try { d = JSON.parse(xhr.responseText); } catch (e) {
        // JSON emas — javobni server dasturi emas, oldidagi proksi (nginx/Cloudflare) bergan: kod bilan ko'rsatiladi
        d = {ok: false, error: xhr.status === 413 ? t('err_proxy_big') : t('err_net') + ' (' + (xhr.status || 0) + ')'};
      }
      if (xhr.status === 401) return signIn(function () { send(blob); });
      if (!d.ok) return upState('<div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div>');
      location.hash = '#/u/' + d.upload;
    };
    xhr.onerror = function () { upState('<div class="g-alert bad">' + t('err_net') + ' (0)</div>'); };
    xhr.send(form);
  }
  function upState(html) { var el = $('#up-state'); if (el) { el.style.marginTop = '12px'; el.innerHTML = html; } }

  // ───────────────────────────────────────────── workspace
  function workspace(id) {
    clearTimeout(state.timer);
    if (!state.user) { view.innerHTML = ''; return signIn(function () { workspace(id); }); }
    api('/g3d/upload/' + id).then(function (d) {
      if (!d.ok) { view.innerHTML = '<div class="g-wrap g-ws"><div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div><a class="g-btn" href="#/">' + t('try_other') + '</a></div>'; return; }
      var u = d.upload;
      var again = function (ms) { state.timer = setTimeout(function () { if (location.hash === '#/u/' + id) workspace(id); }, ms); };
      if (u.type === 'new') return newWorkspace(u, again);
      if (u.status === 'queued' || u.status === 'running') {
        view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><div><h1>' + esc(u.name) + '</h1><div class="g-sub">' + t('slides_n', {n: u.slides}) + '</div></div></div>' +
          '<div class="g-progress"><div class="g-spinner"></div><h2 style="margin:16px 0 0">' + t('analysing') + '</h2>' +
          '<div class="g-bar-out"><div class="g-bar-in" style="width:' + Math.max(4, u.progress) + '%"></div></div>' +
          '<div class="g-sub" style="font-weight:700">' + t('st_' + (u.stage || 'queued')) + '</div><p class="g-note">' + t('takes') + '</p></div></div>';
        return again(2500);
      }
      if (u.status === 'failed') {
        view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><h1>' + esc(u.name) + '</h1></div><div class="g-alert bad"><b>' + t('failed') + '.</b> ' + esc(u.error) + '</div><a class="g-btn" href="#/">' + t('try_other') + '</a></div>';
        return;
      }
      if (!state.upload || state.upload.id !== u.id) {
        state.picks = {}; state.changed = false;
        u.rows.forEach(function (r) { state.picks[r.n] = r.model || ''; });
      }
      state.upload = u;
      render(u);
      var st = orderState(u);
      if (st.waiting || st.busy) again(st.waiting ? 8000 : 3000);
    });
  }


  // Buyurtma holati: kutayotgan to'lov eng yangi ish bo'lsa — u ko'rsatiladi (oldingi tayyor natija ustidan).
  function orderState(u) {
    var order = u.order || {}, job = (u.jobs && u.jobs[0]) || order.job;
    var newer = !job || (order.created || 0) > (job.created_at || 0);
    var waiting = ((order.status === 'waiting' && order.payment !== 'rejected') || order.status === 'starting') && newer;
    var rejected = order.status === 'waiting' && order.payment === 'rejected' && newer;
    return {order: order, job: job, waiting: waiting, rejected: rejected,
            busy: !!(job && (job.status === 'queued' || job.status === 'running')), done: !!(job && job.status === 'done')};
  }

  // ───────────────────────────────────────────── yangi taqdimot
  function newWorkspace(u, again) {
    var st = orderState(u), job = st.job, busy = st.busy, waiting = st.waiting;
    var top = '';
    if (waiting) {
      top = '<div class="g-alert warn">⏳ ' + t('checking') + '</div>' + notifyBox();
    } else if (st.rejected) {
      top = '<div class="g-alert bad">' + t('rejected') + '</div>';
    } else if (job && job.status === 'done') {
      top = '<div class="g-alert ok g-ready"><span>🎉 ' + t('ready') + '</span><span class="g-ready-go"><a class="g-btn g-ghost" href="#/e/' + job.id + '">✏️ ' + t('ed_btn') + '</a>' +
        '<a class="g-btn" href="/api/v1/jobs/' + job.id + '/file">⬇ ' + t('download') + '</a></span></div>' +
        '<div class="g-dlnote">' + t('dl_note') + '</div>' +
        '<p class="g-note" style="margin:0 0 12px">' + t('open_hint') + '</p><p style="margin:0 0 10px;color:var(--soft)">' + t('new_ready_p') + '</p><div class="g-pages" id="n-pages"></div>';
    } else if (busy) {
      top = '<div class="g-progress"><div class="g-spinner"></div><h2 style="margin:14px 0 0">' + t('new_writing', {p: job.progress}) + '</h2>' +
        '<div class="g-bar-out"><div class="g-bar-in" style="width:' + Math.max(5, job.progress) + '%"></div></div><p class="g-note">' + t('new_takes') + '</p>' + notifyBox() + '</div>';
    } else if (job && job.status === 'failed') {
      top = '<div class="g-alert bad">' + t('new_failed') + '</div>';
    }
    if (busy || waiting) pend(u.id, u.topic);
    else if (job && job.status === 'done') becameReady(u.id, job.id, u.topic);
    else unpend(u.id);
    var showPay = !busy && !waiting && !(job && job.status === 'done' && !st.rejected);
    view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><div><h1>' + esc(u.topic) + '</h1><div class="g-sub">' +
      t('new_sub', {lang: esc(u.language), n: u.slides}) + '</div></div>' + (job && job.status === 'done' ? '<a class="g-btn g-btn-sm g-ghost" href="#/new">✨ ' + t('new_more') + '</a>' : '') + '</div>' + top +
      (showPay ? '<div class="g-pay"><div class="p">$' + u.price.usd + '<small>' + t('new_sub', {lang: esc(u.language), n: u.slides}) + '</small></div><button class="g-btn" id="get">' + t('new_order', {p: u.price.usd}) + ' →</button></div>' : '') + '</div>';
    var get = $('#get');
    if (get) get.addEventListener('click', function () { askNotify(); order_(u, get); });
    bindNotify();
    if (job && job.status === 'done' && !waiting && !st.rejected) {
      // Sahifa rasmlari serverda 1 soat turadi: keyin fayl ombordan qaytariladi va qayta chiziladi.
      api('/g3d/deck/' + job.id + '/open', {method: 'POST', json: {}}).then(function (dk) {
        var n = dk.ok && dk.deck ? dk.deck.count : 0, v = dk.ok ? dk.deck.version : 1, html = '';
        for (var i = 1; i <= n; i++) html += '<a href="#/e/' + job.id + '/' + i + '"><img loading="lazy" src="/api/v1/jobs/' + job.id + '/slide/' + i + '?v=' + v + '" alt=""></a>';
        var box = $('#n-pages'); if (box) box.innerHTML = html;
      });
    }
    if (waiting || busy) again(waiting ? 8000 : 3000);
  }

  function modelBox(r, ratio) {
    var f = r.frac || {};
    var sizeH = Math.min(f.h, f.w * ratio);
    var sizeW = sizeH / ratio;
    var left = f.x + (f.w - sizeW) / 2, top = f.y + (f.h - sizeH) / 2;
    return 'left:' + (left * 100) + '%;top:' + (top * 100) + '%;width:' + (sizeW * 100) + '%;height:' + (sizeH * 100) + '%';
  }

  function slideCard(u, r) {
    var mid = state.picks[r.n];
    var card = mid && (r.alts.concat(u.pool).filter(function (m) { return m.id === mid; })[0]);
    var skip = r.mode === 'skip';
    var shown = card && !skip;
    var labels = (shown && state.labels && r.labels.length && mid === (r.alts[0] || {}).id) ? '<div class="g-labels">' + r.labels.map(function (l) { return '<span>' + esc(l) + '</span>'; }).join('') + '</div>' : '';
    return '<div class="g-slide' + (shown ? '' : ' off') + '" data-n="' + r.n + '"><div class="g-thumb' + (r.dark ? ' dark' : '') + '">' +
      '<img loading="lazy" src="/api/v1/g3d/upload/' + u.id + '/img/before-' + r.n + '.jpg" alt="">' +
      (shown ? '<span class="g-model' + (card.cut ? ' cut' : '') + '" style="' + modelBox(r, u.ratio) + '"><img src="' + esc(card.cut || card.thumb) + '" alt=""></span>' : '') +
      '<span class="g-badge">' + r.n + '</span>' + (shown && r.mode === 'side' ? '<span class="g-shift">↔ ' + t('shift') + '</span>' : '') + '</div>' +
      '<div class="g-slide-body"><div class="t">' + esc(r.title || '—') + '</div>' +
      (skip ? '<div class="g-note">' + t('no_room') + '</div>' : '<button type="button" class="g-picked" data-n="' + r.n + '">' +
        (card ? '<img src="' + esc(card.cut || card.thumb) + '" alt="">' : '<span class="g-none">∅</span>') +
        '<span>' + esc(card ? card.name : t('no3d')) + '</span><em>' + t('change') + '</em></button>' + labels) + '</div></div>';
  }

  function picker(u, n) {
    var r = u.rows.filter(function (x) { return String(x.n) === String(n); })[0];
    var seen = {}, items = [];
    r.alts.concat(u.pool).forEach(function (m) { if (!seen[m.id]) { seen[m.id] = 1; items.push(m); } });
    var cur = state.picks[n] || '';
    var body = sheet('<h2>' + t('pick_t', {n: n}) + '</h2><p>' + esc(r.title || '') + '</p><div class="g-pick">' +
      '<button type="button" data-id=""' + (cur ? '' : ' class="on"') + '><span class="g-none">∅</span><b>' + t('no3d') + '</b></button>' +
      items.map(function (m, i) {
        return '<button type="button" data-id="' + esc(m.id) + '"' + (m.id === cur ? ' class="on"' : '') + '><img loading="lazy" src="' + esc(m.cut || m.thumb) + '" alt="">' +
          '<b>' + esc(m.name) + '</b>' + (i === 0 && r.alts.length ? '<small>' + t('ai_pick') + '</small>' : '') + '</button>';
      }).join('') + '</div>');
    $$('.g-pick button', body).forEach(function (b) {
      b.addEventListener('click', function () {
        state.picks[n] = b.getAttribute('data-id');
        state.changed = true;
        closeSheet();
        var y = window.scrollY; render(state.upload); window.scrollTo(0, y);
      });
    });
  }

  function render(u) {
    var st = orderState(u), job = st.job;
    var top = '';
    if (st.waiting) {
      top = '<div class="g-alert warn">⏳ ' + t('checking') + '</div>';
    } else if (st.rejected) {
      top = '<div class="g-alert bad">' + t('rejected') + '</div>';
    } else if (job && job.status === 'done') {
      var pages = (u.after || {})[job.id] || 0;
      var imgs = '';
      for (var i = 1; i <= pages; i++) imgs += '<img loading="lazy" src="/api/v1/g3d/upload/' + u.id + '/img/after-' + job.id + '-' + i + '.jpg" alt="">';
      top = '<div class="g-alert ok" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><span>🎉 ' + t('ready') + '</span>' +
        '<a class="g-btn" href="/api/v1/jobs/' + job.id + '/file">⬇ ' + t('download') + '</a></div><p class="g-note" style="margin:-4px 0 12px">' + t('open_hint') + '</p>' +
        (imgs ? '<div class="g-pages" style="margin-bottom:22px">' + imgs + '</div>' : '');
    } else if (job && (job.status === 'queued' || job.status === 'running')) {
      top = '<div class="g-progress" style="margin-bottom:16px"><div class="g-spinner"></div><h2 style="margin:14px 0 0">' + t('building', {p: job.progress}) + '</h2>' +
        '<div class="g-bar-out"><div class="g-bar-in" style="width:' + Math.max(5, job.progress) + '%"></div></div></div>';
    } else if (job && job.status === 'failed') {
      top = '<div class="g-alert bad">' + t('job_failed') + '</div>';
    }
    var sample = u.sample ? '<div class="g-sample"><img src="/api/v1/g3d/upload/' + u.id + '/img/sample.jpg" alt=""><div><h3>✨ ' + t('sample_t', {n: u.sample}) + '</h3><p>' + t('sample_p') + '</p></div></div>' : '';
    var busy = st.busy, waiting = st.waiting;
    // Tayyor bo'lgach to'lov paneli yashirinadi; mijoz model/yorliqni o'zgartirsa — qayta yig'ish uchun qaytadi.
    var done = job && job.status === 'done';
    var showPay = !(busy || waiting) && (!done || state.changed);
    var credit = state.user && state.user.credit_usd > 0 ? '<small>' + t('credit', {c: state.user.credit_usd.toFixed(2)}) + '</small>' : '<small>' + t('slides_n', {n: u.slides}) + '</small>';
    view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><div><h1>' + esc(u.name) + '</h1><div class="g-sub">' + esc(u.topic || '') + ' · ' + t('slides_n', {n: u.slides}) + '</div></div></div>' +
      top + (u.mode === 'image' ? '<div class="g-alert info">🖼 ' + t('mode_image') + '</div>' : u.mode === 'converted' || u.mode === 'repaired' ? '<div class="g-alert info">🔧 ' + t('mode_conv') + '</div>' : '') +
      sample + '<h2 class="g-h2" style="font-size:22px;margin-bottom:6px">' + t('your_slides') + '</h2><p class="g-note" style="margin:0 0 12px">' + t('choose_note') + '</p>' +
      '<div class="g-slides">' + u.rows.map(function (r) { return slideCard(u, r); }).join('') + '</div>' +
      (!showPay ? '' : '<div class="g-pay"><div class="p">' + (u.price.free ? '<span class="g-free big">' + t('free_get') + '</span><small>' + t('free_note') + '</small>' : '$' + u.price.usd + credit) + '</div><label class="g-switch"><input type="checkbox" id="labels"' + (state.labels ? ' checked' : '') + '>' + t('labels_on') + '</label>' +
        '<button class="g-btn" id="get">' + (u.price.free ? t('free_get') : t('get')) + ' →</button></div>') + '</div>';
    $$('.g-picked').forEach(function (b) {
      b.addEventListener('click', function () { picker(u, b.getAttribute('data-n')); });
    });
    var lab = $('#labels');
    if (lab) lab.addEventListener('change', function () { state.labels = lab.checked; state.changed = true; var y = window.scrollY; render(state.upload); window.scrollTo(0, y); });
    var get = $('#get');
    if (get) get.addEventListener('click', function () { order_(u, get); });
  }

  function payload(u) {
    if (u.type === 'new') return {upload: u.id, picks: {}, labels: true};
    var picks = {};
    u.rows.forEach(function (r) { picks[r.n] = state.picks[r.n] || null; });
    return {upload: u.id, picks: picks, labels: state.labels};
  }

  function order_(u, btn) {
    btn.disabled = true;
    api('/g3d/order', {method: 'POST', json: payload(u)}).then(function (d) {
      btn.disabled = false;
      if (d.status_code === 401) return signIn(function () { order_(u, btn); });
      if (!d.ok) return alert(d.error || t('err_net'));
      if (d.job) { if (d.free && state.user) state.user.free = false; return workspace(u.id); }
      if (d.need_payment) payment(u, d);
    });
  }

  function payment(u, d) {
    var cfg = state.cfg || {};
    var cards = (cfg.cards || []).map(function (c) {
      return '<div class="g-cardbox"><div class="k">' + (c.kind === 'visa' ? 'Visa' : 'Humo / Uzcard') + '</div>' +
        '<div class="n"><span>' + esc(c.number) + '</span><button class="g-copy" data-copy="' + esc(c.number.replace(/\s/g, '')) + '">' + t('copy') + '</button></div>' +
        '<div class="h">' + t(c.kind === 'visa' ? 'visa_h' : 'humo_h') + '</div></div>';
    }).join('');
    var pay = d.pay_usd || d.usd, rates = cfg.rates || {};
    var rest = Math.round((parseFloat(pay) - parseFloat(d.usd)) * 100) / 100;
    var local = rates.rub ? t('approx', {rub: Math.ceil(parseFloat(pay) * rates.rub), kzt: Math.ceil(parseFloat(pay) * rates.kzt / 10) * 10}) : '';
    var body = sheet('<h2>' + t('pay_t') + '</h2><p>' + t('pay_p') + '</p><div class="g-amount"><b>$' + pay + '</b><span>' + local + '</span></div>' +
      (rest > 0 ? '<p class="g-note g-extra">' + t('pay_extra', {p: d.usd, m: pay, r: rest % 1 ? rest.toFixed(2) : rest}) + '</p>' : '') + cards +
      '<p class="g-note">' + t('owner', {o: esc(cfg.owner || '')}) + '</p>' +
      '<ol class="g-steps-pay"><li>' + t('ps1', {u: pay}) + '</li><li>' + t('ps2') + '</li><li>' + t('ps3') + '</li></ol>' +
      '<label class="g-file" id="rfile">📎 <span>' + t('up_receipt') + '</span><input type="file" accept="image/*,.pdf"></label><div id="rstate" style="margin-top:10px"></div>');
    $$('.g-copy', body).forEach(function (b) {
      b.addEventListener('click', function () {
        (navigator.clipboard ? navigator.clipboard.writeText(b.getAttribute('data-copy')) : Promise.reject()).then(function () { b.textContent = t('copied'); }, function () {});
      });
    });
    var input = $('#rfile input', body);
    input.addEventListener('change', function () {
      var f = input.files[0];
      if (!f) return;
      var p = payload(u);
      var form = new FormData();
      form.append('upload', p.upload); form.append('picks', JSON.stringify(p.picks)); form.append('labels', p.labels ? '1' : '0');
      form.append('file', f, f.name);
      $('#rstate').innerHTML = '<div class="g-alert info">' + t('sending') + '</div>';
      input.disabled = true;
      api('/g3d/receipt', {method: 'POST', form: form}).then(function (r) {
        input.disabled = false;
        if (!r.ok) { $('#rstate').innerHTML = '<div class="g-alert bad">' + esc(r.error || t('err_net')) + '</div>'; return; }
        if (r.status === 'duplicate') { $('#rstate').innerHTML = '<div class="g-alert warn">' + t('dup') + '</div>'; return; }
        closeSheet();
        state.changed = false;
        hello();
        workspace(u.id);
      });
    });
  }

  // ───────────────────────────────────────────── «tayyor» eslatmasi
  // Mijozlar asosan sayt orqali kiradi: faylni Telegram yoki pochtaga yubora olmaymiz. Shuning uchun tayyor bo'lganda
  // brauzerning o'zida xabar beriladi (bildirishnoma, ovoz, sarlavha) va fayl yuklab olinmaguncha har sahifada
  // yuqorida «tayyor — yuklab oling» qatori turadi.
  function store_(key, v) {
    if (v === undefined) { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } }
    try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) {}
  }
  function pend(upload, title) {
    var p = store_('g3d_pend') || {};
    if (!p[upload]) { p[upload] = {t: title || '', at: Date.now()}; store_('g3d_pend', p); }
  }
  function unpend(upload) {
    var p = store_('g3d_pend') || {};
    if (p[upload]) { delete p[upload]; store_('g3d_pend', p); }
  }
  function becameReady(upload, job, title) {
    var p = store_('g3d_pend') || {};
    if (!p[upload]) return false;
    title = title || p[upload].t;
    delete p[upload]; store_('g3d_pend', p);
    var r = (store_('g3d_ready') || []).filter(function (x) { return x.j !== job; });
    r.unshift({u: upload, j: job, t: title || ''});
    store_('g3d_ready', r.slice(0, 5));
    ring(upload, title);
    showBanner();
    return true;
  }
  function markSeen(job) {
    store_('g3d_ready', (store_('g3d_ready') || []).filter(function (x) { return x.j !== job; }));
    showBanner();
  }
  var audio = null;
  document.addEventListener('click', function () {     // brauzer ovozni faqat foydalanuvchi bosgandan keyin ruxsat beradi
    try { if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)(); if (audio.state === 'suspended') audio.resume(); } catch (e) {}
  }, true);
  function chime() {
    try {
      if (!audio) return;
      [0, 0.18].forEach(function (d, i) {
        var o = audio.createOscillator(), g = audio.createGain(), at = audio.currentTime + d;
        o.frequency.value = i ? 1318.5 : 987.8; o.type = 'sine';
        g.gain.setValueAtTime(0.0001, at); g.gain.exponentialRampToValueAtTime(0.25, at + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, at + 0.5);
        o.connect(g); g.connect(audio.destination); o.start(at); o.stop(at + 0.55);
      });
    } catch (e) {}
  }
  var baseTitle = document.title;
  document.addEventListener('visibilitychange', function () { if (!document.hidden) document.title = baseTitle; });
  function ring(upload, title) {
    chime();
    if (document.hidden) document.title = '✅ ' + t('nt_t');
    try {
      if (window.Notification && Notification.permission === 'granted') {
        var n = new Notification(t('nt_t'), {body: t('nt_b', {t: title || ''}), icon: '/static/g3d/icon.png', tag: 'g3d-' + upload});
        n.onclick = function () { window.focus(); location.hash = '#/u/' + upload; n.close(); };
      }
    } catch (e) {}
  }
  function askNotify() {
    try { if (window.Notification && Notification.permission === 'default') Notification.requestPermission(); } catch (e) {}
  }
  function notifyBox() {
    var p = window.Notification ? Notification.permission : 'denied';
    return '<div class="g-notify">' + (p === 'granted' ? '<p class="g-note">' + t('nt_on') + '</p>'
      : (p === 'default' ? '<button type="button" class="g-btn g-btn-sm g-ghost" id="nt-ask">' + t('nt_ask') + '</button>' : '')) +
      '<p class="g-note">' + t('nt_close') + '</p></div>';
  }
  function bindNotify() {
    var b = $('#nt-ask');
    if (b) b.addEventListener('click', function () {
      try {
        Notification.requestPermission().then(function () { var box = b.closest('.g-notify'); if (box) box.outerHTML = notifyBox(); });
      } catch (e) {}
    });
  }
  function showBanner() {
    var bar = $('#g3d-ready');
    if (!bar) { bar = document.createElement('div'); bar.id = 'g3d-ready'; view.parentNode.insertBefore(bar, view); }
    var h = location.hash || '';
    var list = (store_('g3d_ready') || []).filter(function (x) { return h.indexOf(x.u) < 0 && h.indexOf(x.j) < 0; });
    bar.innerHTML = list.map(function (x) {
      return '<div class="g-rbar"><span>' + t('nt_banner', {t: esc(x.t)}) + '</span><span class="g-rbar-go">' +
        '<a class="g-btn g-btn-sm" href="/api/v1/jobs/' + x.j + '/file">⬇ ' + t('f_download') + '</a>' +
        '<a class="g-btn g-btn-sm g-ghost" href="#/u/' + x.u + '">' + t('f_open') + '</a>' +
        '<button type="button" class="g-rbar-x" data-seen="' + x.j + '" aria-label="close">×</button></span></div>';
    }).join('');
  }
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="/api/v1/jobs/"], [data-seen]');
    if (!a) return;
    var m = (a.getAttribute('href') || '').match(/\/jobs\/([0-9a-f]{32})\/file/);
    var job = a.getAttribute('data-seen') || (m && m[1]);
    if (job) markSeen(job);
  });
  // Tayyorlanayotgan taqdimot bo'lsa — saytning istalgan sahifasida ham kuzatib turiladi.
  function watch() {
    setInterval(function () {
      var p = store_('g3d_pend') || {}, keys = Object.keys(p);
      keys.forEach(function (k) { if (Date.now() - (p[k].at || 0) > 3 * 86400000) unpend(k); });
      if (!state.user || !keys.length || /^#\/(u\/|my$)/.test(location.hash)) return;   // u sahifalar o'zi tekshiradi
      api('/g3d/files').then(function (d) {
        if (!d.ok) return;
        if (d.user) { state.user = d.user; header(); }      // pul qaytarilgan bo'lsa — balans ham yangilanadi
        d.files.forEach(function (f) {
          if (!f.open || !p[f.open]) return;
          if (f.ready) becameReady(f.open, f.id, f.title); else if (f.status === 'failed') unpend(f.open);
        });
      });
    }, 20000);
    showBanner();
  }

  // ───────────────────────────────────────────── yaratilgan taqdimot matnini tahrirlash
  function editor(id, n) {
    clearTimeout(state.timer);
    if (!state.user) { view.innerHTML = ''; return signIn(function () { editor(id, n); }); }
    var ed = state.ed;
    if (ed && ed.id === id && ed.deck) return slideTo(Math.min(Math.max(1, n), ed.deck.count), true);
    state.ed = {id: id, n: n, deck: null, items: [], dirty: false, back: state.back && !/^#\/e\//.test(state.back) ? state.back : '#/my'};
    view.innerHTML = page(t('ed_t'), '', '<div class="g-alert info">' + t('ed_open') + '</div><div class="g-skel"></div>');
    api('/g3d/deck/' + id + '/open', {method: 'POST', json: {}}).then(function (d) {
      if (!state.ed || state.ed.id !== id) return;
      if (d.status_code === 401) return signIn(function () { state.ed = null; editor(id, n); });
      if (!d.ok) {
        var msg = d.code === 'too_big' ? t('ed_big') : d.code === 'gone' ? t('ed_gone') : esc(d.error || t('err_net'));
        state.ed = null;
        view.innerHTML = page(t('ed_t'), '', '<div class="g-alert bad">' + msg + '</div>' +
          (d.code !== 'gone' && d.code !== 'not_found' ? '<a class="g-btn" href="/api/v1/jobs/' + id + '/file">⬇ ' + t('download') + '</a> ' : '') +
          '<a class="g-btn g-ghost" href="#/my">' + t('ws_back') + '</a>');
        return;
      }
      state.ed.deck = d.deck; state.ed.title = d.title;
      drawEditor();
      slideTo(Math.min(Math.max(1, n), d.deck.count), true);
    });
  }
  function shot(n) { var ed = state.ed; return '/api/v1/jobs/' + ed.id + '/slide/' + n + '?v=' + ed.deck.version; }
  // ───────────────────────────────────────────── tahrirlash oynasi (PowerPoint'dagidek, slaydning o'zida)
  // Rejim tugmalari yo'q: slayddagi matn bosilsa — o'sha joyda tahrirlanadi; 3D model sudralsa — suriladi, burchagi
  // tortilsa — kattalashadi, ⟳ tutqich tortilsa — aylanadi. O'ng panel — tanlangan narsaning sozlamalari (aniq
  // o'lcham va burilish), hech narsa tanlanmasa — slayddagi barcha matnlar ro'yxati. Bitta «Saqlash» hammasini saqlaydi.
  function drawEditor() {
    var ed = state.ed, dk = ed.deck, thumbs = '';
    // O'tish slaydlari (matnsiz, o'zi o'tadi) va mualliflar slaydi raqamlanmaydi: taqdimotdagi «03 / 08» bilan
    // bir xil raqam ko'rinsin.
    ed.labels = {};
    for (var i = 1, num = 0; i <= dk.count; i++) {
      var kind = slideKind(i), tag = kind === 'helper' ? '↔ ' + t('ed_helper') : kind === 'credits' ? t('ed_credits') : String(++num);
      ed.labels[i] = kind ? '' : num;
      thumbs += '<button type="button" class="g-ed-th' + (kind ? ' g-ed-' + kind : '') + '" data-n="' + i + '" title="' + esc(kind === 'helper' ? t('ed_helper_h') : '') + '"><img loading="lazy" src="' + shot(i) + '" alt=""><span>' + esc(tag) + '</span></button>';
    }
    view.innerHTML = '<div class="g-wrap g-ws g-ed"><div class="g-head"><div><a class="g-ed-back" href="' + ed.back + '" id="ed-back">← ' + t('ed_back') + '</a>' +
      '<h1>' + esc(ed.title || t('ed_t')) + '</h1><div class="g-sub">' + t('ed_hint') + '</div></div>' +
      '<span class="g-ed-acts"><button type="button" class="g-btn g-ghost" id="ed-share">🔗 ' + t('sh_btn') + '</button>' +
      '<a class="g-btn" href="/api/v1/jobs/' + ed.id + '/file" id="ed-dl">⬇ ' + t('download') + '</a></span></div>' +
      '<div class="g-ed-grid"><div class="g-ed-main"><div class="g-ed-img" id="ed-box"><img id="ed-img" src="' + shot(ed.n || 1) + '" alt="">' +
      '<div class="g-ed-stage" id="ed-stage"></div><div class="g-ed-tx" id="ed-tx"></div></div>' +
      '<div class="g-ed-bar" id="ed-bar" hidden><span id="ed-count"></span><button type="button" class="g-btn g-ghost g-btn-sm" id="ed-discard">↺ ' + t('ed_discard') + '</button>' +
      '<button type="button" class="g-btn g-btn-sm" id="ed-save">' + t('ed_save') + '</button></div><div id="ed-msg"></div></div>' +
      '<div class="g-ed-side"><h3 id="ed-h"></h3><div id="ed-panel"><div class="g-skel"></div></div></div></div>' +
      '<div class="g-ed-thumbs" id="ed-thumbs">' + thumbs + '</div><div class="g-dlnote">' + t('dl_note') + '</div></div>';
    $$('.g-ed-th').forEach(function (b) { b.addEventListener('click', function () { slideTo(+b.getAttribute('data-n')); }); });
    $('#ed-save').addEventListener('click', saveAll);
    $('#ed-share').addEventListener('click', function () { share(state.ed.id); });
    $('#ed-discard').addEventListener('click', function () { if (state.ed.dirty) loadSlide(state.ed.n); });
    $('#ed-box').addEventListener('pointerdown', function (e) {        // bo'sh joy bosilsa — tanlov olinadi
      if (e.target.id === 'ed-tx' || e.target.id === 'ed-stage' || e.target.id === 'ed-img') choose(null);
    });
    $('#ed-back').addEventListener('click', function (e) { if (state.ed.dirty && !confirm(t('ed_unsaved'))) e.preventDefault(); else state.ed.dirty = false; });
    window.addEventListener('resize', fitTexts);
    // 3D ko'rsatkichni oldindan yuklaymiz — birinchi model ushlanganda kutish bo'lmasin.
    if (dk.three_d) setTimeout(function () { m3Module().catch(function () {}); }, 300);
  }
  function slideKind(n) { var sl = ((state.ed.deck || {}).slides || [])[n - 1]; return (sl && sl.kind) || ''; }
  function slideTo(n, force) {
    var ed = state.ed;
    if (!force && n === ed.n) return;
    if (ed.dirty && !confirm(t('ed_unsaved'))) { history.replaceState(null, '', '#/e/' + ed.id + '/' + ed.n); return; }
    ed.n = n; ed.dirty = false;
    if (location.hash !== '#/e/' + ed.id + '/' + n) history.replaceState(null, '', '#/e/' + ed.id + '/' + n);
    if (!$('#ed-img')) drawEditor();
    $$('.g-ed-th').forEach(function (b) { b.classList.toggle('on', +b.getAttribute('data-n') === n); });
    var on = $('.g-ed-th.on'); if (on && on.scrollIntoView) on.scrollIntoView({block: 'nearest', inline: 'center'});
    loadSlide(n);
  }
  function slideName(n) {
    var kind = slideKind(n), ed = state.ed;
    return kind === 'helper' ? t('ed_helper_h') : kind === 'credits' ? t('ed_credits_h') : t('ed_slide', {n: (ed.labels || {})[n] || n});
  }

  // Slayd: matnlar (joyi bilan) va 3D modellar bir vaqtda so'raladi. Sahifa surati darhol ko'rinadi; modellar
  // tayyor bo'lgach surat modelsiz fonga almashadi va ustida jonli 3D chiziladi.
  function loadSlide(n, msg) {
    var ed = state.ed;
    m3Teardown();
    ed.dirty = false; ed.items = []; ed.sel = null; ed.m3 = null;
    $('#ed-img').src = shot(n);
    $('#ed-tx').innerHTML = '';
    $('#ed-h').textContent = slideName(n);
    $('#ed-msg').innerHTML = msg || '';
    $('#ed-panel').innerHTML = '<div class="g-skel"></div>';
    barUpdate();
    var helper = slideKind(n) === 'helper';
    var texts = helper ? Promise.resolve({ok: true, items: [], version: ed.deck.version}) : api('/jobs/' + ed.id + '/texts/' + n);
    texts.then(function (d) {
      if (!state.ed || state.ed.id !== ed.id || ed.n !== n || !$('#ed-tx')) return;
      if (!d.ok) { $('#ed-panel').innerHTML = '<div class="g-alert bad">' + t('ed_err') + '</div>'; return; }
      ed.items = (d.items || []).map(function (it) { it.cur = it.text; it.sz = it.size; return it; });
      ed.deck.version = d.version || ed.deck.version;
      drawTexts(); panel();
    });
    if (ed.deck.three_d) load3d(n);
  }

  // ───────────────────────────────────────────── matn: slaydning o'zida
  function drawTexts() {
    var ed = state.ed, layer = $('#ed-tx');
    layer.innerHTML = ed.items.map(function (it, i) {
      if (!it.box) return '';
      return '<div class="g-tx g-tx-' + esc(it.kind || 'text') + (txChanged(it) ? ' changed' : '') + '" data-i="' + i + '" title="' + esc(t('ed_k_' + (it.kind || 'text'))) + '"></div>';
    }).join('');
    $$('.g-tx', layer).forEach(function (box) {
      var i = +box.getAttribute('data-i'), grabbed = false;
      box.addEventListener('pointerdown', function (e) {
        e.stopPropagation();
        grabbed = false;
        if (box.classList.contains('edit')) return;
        // Matn qutisi ostida modelning o'zi (chizilgan piksel) bo'lsa — model ushlanadi (PowerPoint'dagidek).
        var hit = modelAt(e.clientX, e.clientY);
        if (hit >= 0) { grabbed = true; m3Start(e, hit); }
      });
      box.addEventListener('click', function () { if (!grabbed) choose({type: 'text', i: i}); grabbed = false; });
    });
    fitTexts();
  }
  // Matn qutilari slayd o'lchamiga moslanadi (shrift o'lchami ham — tahrirlash maydoni asl matn o'rnida turadi).
  function fitTexts() {
    var ed = state.ed, layer = $('#ed-tx');
    if (!ed || !layer) return;
    var scale = layer.clientWidth / 13.333 / 72;          // pt → px (slayd eni 13.333 dyuym)
    $$('.g-tx', layer).forEach(function (box) {
      var it = ed.items[+box.getAttribute('data-i')], b = it.box;
      box.style.left = (b[0] * 100) + '%'; box.style.top = (b[1] * 100) + '%';
      box.style.width = (b[2] * 100) + '%'; box.style.height = (b[3] * 100) + '%';
      var ta = $('textarea', box);
      if (ta) {
        ta.style.fontSize = Math.max(6, (it.sz || it.size) * scale) + 'px';
        ta.style.textAlign = it.align || 'left';
        ta.style.fontWeight = it.bold ? '700' : '400';
      }
    });
  }
  function textEditor(i) {
    var ed = state.ed, it = ed.items[i], box = $('.g-tx[data-i="' + i + '"]');
    if (!box || $('textarea', box)) return;
    box.classList.add('edit');
    box.innerHTML = '<textarea spellcheck="true" maxlength="2000"></textarea>';
    var ta = $('textarea', box);
    ta.value = it.cur;
    fitTexts();
    // Matn uzaysa — maydon pastga o'sadi (PowerPoint'dagi kabi), qisqarmaydi asl qutidan kichik.
    var grow = function () { ta.style.height = 'auto'; ta.style.height = Math.max(box.clientHeight + 6, ta.scrollHeight) + 'px'; };
    ta.addEventListener('input', function () { setText(i, ta.value, ta); grow(); });
    ta.addEventListener('keydown', function (e) { if (e.key === 'Escape') { e.preventDefault(); choose(null); } });
    grow();
    ta.focus();
    try { ta.setSelectionRange(ta.value.length, ta.value.length); } catch (e) {}
  }
  function setText(i, value, from) {
    var ed = state.ed, it = ed.items[i];
    it.cur = value;
    var box = $('.g-tx[data-i="' + i + '"]');
    if (box) box.classList.toggle('changed', txChanged(it));
    $$('textarea[data-i="' + i + '"], .g-tx[data-i="' + i + '"] textarea').forEach(function (ta) { if (ta !== from) ta.value = value; });
    barUpdate();
  }
  function closeTextEditor() {
    var ed = state.ed;
    $$('.g-tx.edit').forEach(function (box) {
      var it = ed.items[+box.getAttribute('data-i')];
      box.classList.remove('edit');
      // O'zgargan matn saqlanguncha slaydda ko'rinib tursin (eski surat ustida).
      box.innerHTML = txChanged(it) ? '<textarea readonly tabindex="-1"></textarea>' : '';
      var ta = $('textarea', box); if (ta) ta.value = it.cur;
    });
    fitTexts();
  }

  // ───────────────────────────────────────────── tanlov va o'ng panel
  function choose(sel) {
    var ed = state.ed;
    if (sel && ed.sel && sel.type === 'text' && ed.sel.type === 'text' && sel.i === ed.sel.i && $('.g-tx.edit')) return;
    closeTextEditor();
    ed.sel = sel;
    $$('.g-tx').forEach(function (b) { b.classList.toggle('on', !!sel && sel.type === 'text' && +b.getAttribute('data-i') === sel.i); });
    $$('.g-m3d').forEach(function (b) { b.classList.toggle('on', !!sel && sel.type === 'model' && +b.getAttribute('data-i') === sel.i); });
    if (sel && sel.type === 'text') textEditor(sel.i);
    panel();
  }
  function panel() {
    var ed = state.ed, box = $('#ed-panel'), sel = ed.sel;
    if (!box) return;
    if (sel && sel.type === 'model' && ed.m3) return modelPanel(sel.i);
    if (slideKind(ed.n) === 'helper') { box.innerHTML = '<p class="g-note">' + t('ed_helper_p') + '</p>'; return; }
    var m3 = ed.m3, models = m3 && m3.models.length ? '<div class="g-m3-pick">' + m3.models.map(function (it, i) {
      return '<button type="button" data-i="' + i + '">🧊 ' + t('ed_model') + (m3.models.length > 1 ? ' ' + (i + 1) : '') + '</button>'; }).join('') + '</div>' : '';
    var list = ed.items.length ? '<div class="g-ed-list">' + ed.items.map(function (it, i) {
      var rows = Math.min(8, Math.max(it.kind === 'text' ? 3 : 1, Math.ceil((it.cur || '').length / 38) + (it.cur.split('\n').length - 1)));
      return '<div class="g-field g-ed-f"><div class="g-ed-fh"><span>' + t('ed_k_' + (it.kind || 'text')) + '</span>' +
        '<span class="g-fs" data-i="' + i + '" title="' + esc(t('ed_fs')) + '"><button type="button" data-d="-1" aria-label="' + esc(t('ed_fs_dn')) + '">A−</button>' +
        '<b>' + (it.sz || it.size) + '</b><button type="button" data-d="1" aria-label="' + esc(t('ed_fs_up')) + '">A+</button></span></div>' +
        '<textarea rows="' + rows + '" data-i="' + i + '" maxlength="2000" aria-label="' + esc(t('ed_k_' + (it.kind || 'text'))) + '">' + esc(it.cur) + '</textarea></div>';
    }).join('') + '</div>' : '<p class="g-note">' + t('ed_none') + '</p>';
    box.innerHTML = '<p class="g-note">' + t('ed_pick') + '</p>' + models + (ed.items.length ? '<h4 class="g-ed-sub">' + t('ed_texts') + '</h4>' : '') + list;
    $$('.g-m3-pick button', box).forEach(function (b) { b.addEventListener('click', function () { choose({type: 'model', i: +b.getAttribute('data-i')}); }); });
    $$('.g-fs button', box).forEach(function (b) {
      b.addEventListener('mousedown', function (e) { e.preventDefault(); });   // slayddagi tahrirlash maydoni yopilmasin
      b.addEventListener('click', function () { fontStep(+b.parentNode.getAttribute('data-i'), +b.getAttribute('data-d')); });
    });
    $$('textarea', box).forEach(function (ta) {
      var i = +ta.getAttribute('data-i');
      ta.addEventListener('input', function () { setText(i, ta.value, ta); });
      ta.addEventListener('focus', function () {
        $$('.g-tx').forEach(function (b) { b.classList.toggle('on', +b.getAttribute('data-i') === i); });
      });
    });
  }
  function textChanges() {
    return (state.ed.items || []).filter(txChanged).map(function (it) {
      var o = {id: it.id, text: it.cur}; if (it.sz !== it.size) o.size = it.sz; return o;
    });
  }
  function txChanged(it) { return it.cur !== it.text || it.sz !== it.size; }
  // Shrift o'lchami: A− / A+ (kichik matnda 1 pt, kattada 2 pt qadam). Slaydda darhol ko'rinadi, «Saqlash» bilan yoziladi.
  function fontStep(i, d) {
    var ed = state.ed, it = ed.items[i], s = it.sz || it.size || 14;
    var step = s < 20 || (d < 0 && s <= 20) ? 1 : 2;
    it.sz = Math.max(6, Math.min(120, Math.round((s + d * step) * 2) / 2));
    var box = $('.g-tx[data-i="' + i + '"]');
    if (box) {
      box.classList.toggle('changed', txChanged(it));
      if (!$('textarea', box)) { box.innerHTML = '<textarea readonly tabindex="-1"></textarea>'; $('textarea', box).value = it.cur; }
    }
    $$('.g-fs[data-i="' + i + '"] b').forEach(function (b) { b.textContent = it.sz; });
    fitTexts();
    barUpdate();
  }
  function barUpdate() {
    var ed = state.ed, n = textChanges().length + (ed.m3 ? m3Changed().length : 0);
    ed.dirty = n > 0;
    var bar = $('#ed-bar'); if (!bar) return;
    bar.hidden = !n;
    $('#ed-count').textContent = t('ed_changes', {n: n});
    if (n) $('#ed-msg').innerHTML = '';
  }

  // Bitta «Saqlash»: avval matnlar, keyin 3D modellar (versiya ketma-ket oshadi).
  function saveAll() {
    var ed = state.ed, n = ed.n, items = textChanges(), btn = $('#ed-save');
    var m3 = ed.m3, models = m3 ? m3Changed() : [];
    if (!items.length && !models.length) return;
    btn.disabled = true; btn.textContent = t('ed_saving');
    var fail = function (d) {
      btn.disabled = false; btn.textContent = t('ed_save');
      $('#ed-msg').innerHTML = '<div class="g-alert bad">' + (d && d.code === 'rate' ? t('ed_rate') : t('ed_err')) + '</div>';
    };
    var step = items.length ? api('/g3d/deck/' + ed.id + '/texts/' + n, {method: 'POST', json: {version: ed.deck.version, items: items}}) : Promise.resolve({ok: true, deck: ed.deck});
    step.then(function (d) {
      if (!state.ed || state.ed.id !== ed.id) return null;
      if (!d.ok) { fail(d); return null; }
      ed.deck = d.deck;
      if (!models.length) return d;
      return m3Save(models, ed.deck.version).then(function (r) { if (r && r.ok) ed.deck = r.deck; return r; });
    }).then(function (d) {
      if (!d || !state.ed || state.ed.id !== ed.id) return;
      btn.disabled = false; btn.textContent = t('ed_save');
      if (!d.ok) return fail(d);
      ed.dirty = false;
      $$('.g-ed-th img').forEach(function (img, i) { img.src = shot(i + 1); });
      if (ed.n === n) loadSlide(n, '<div class="g-alert ok">' + (models.length ? t('m3_saved') : t('ed_saved')) + '</div>');
    }, function () { fail(null); });
  }

  // ───────────────────────────────────────────── 3D model: sudrash, burchak, ⟳ tutqich
  // Model brauzerda PowerPoint kamerasining o'zi bilan chiziladi (static/g3d/m3d.js, qiymatlar PPTX dan):
  // saytda qanday tursa, PowerPoint'da ham shunday turadi. Morph o'tishlari (model nomi) o'zgarmaydi.
  var M3D_URL = '/static/g3d/m3d.js?v=' + (((document.currentScript || {}).src || '').split('v=')[1] || '1') + '.1';
  var m3mod = null;
  function m3Module() { return m3mod || (m3mod = import(M3D_URL).catch(function (e) { m3mod = null; throw e; })); }
  function m3Teardown() {
    var ed = state.ed, m3 = ed && ed.m3;
    if (m3) (m3.views || []).forEach(function (v) { try { v && v.dispose(); } catch (e) {} });
    if (ed) ed.m3 = null;
    var stage = $('#ed-stage'); if (stage) stage.innerHTML = '';
  }
  function norm(a) { a = ((+a % 360) + 540) % 360 - 180; return Math.round(a * 10) / 10; }
  function load3d(n) {
    var ed = state.ed;
    Promise.all([api('/g3d/deck/' + ed.id + '/models/' + n), m3Module().then(function (m) { return m; }, function () { return null; })]).then(function (r) {
      var d = r[0], mod = r[1];
      if (!state.ed || state.ed.id !== ed.id || ed.n !== n || !$('#ed-stage')) return;
      if (!d.ok || !d.models.length) return;
      if (!mod) { $('#ed-msg').innerHTML = '<p class="g-note">' + t('m3_nogl') + '</p>'; return; }
      var m3 = ed.m3 = {n: n, slide: d.slide, labels: d.labels, version: d.version, views: [], hide: false, ready: 0,
        models: d.models.map(function (m) { return {m: m, cur: {x: m.x, y: m.y, w: m.w, h: m.h, rot: m.rot.slice()}}; })};
      var stage = $('#ed-stage');
      stage.innerHTML = m3.models.map(function (it, i) {
        return '<div class="g-m3d" data-i="' + i + '"><span class="g-m3d-rot" data-rot="1" title="' + esc(t('m3_rotate')) + '">⟳</span>' +
          '<span class="g-m3d-rs" data-rs="1" aria-hidden="true"></span></div>';
      }).join('');
      // Modelsiz fon yuklanguncha sahifa surati turadi; ikkalasi tayyor bo'lgach birdan almashadi (miltillamaydi).
      var bare = new Image(), shown = function () { if (ed.m3 === m3 && m3.ready === m3.models.length + 1) { $('#ed-img').src = d.bare; stage.classList.add('live'); } };
      bare.onload = function () { m3.ready++; shown(); };
      bare.src = d.bare;
      m3.models.forEach(function (it, i) {
        var box = $('.g-m3d[data-i="' + i + '"]', stage);
        m3Place(i);
        mod.view(box, it.m).then(function (v) {
          if (ed.m3 !== m3) return v.dispose();
          m3.views[i] = v; v.setRot(it.cur.rot); m3.ready++; shown();
        }, function () { box.classList.add('bad'); });
        m3Drag(box, i);
      });
      panel();
    });
  }
  function m3Place(i) {
    var m3 = state.ed.m3, c = m3.models[i].cur, box = $('.g-m3d[data-i="' + i + '"]');
    if (!box) return;
    box.style.left = (c.x * 100) + '%'; box.style.top = (c.y * 100) + '%';
    box.style.width = (c.w * 100) + '%'; box.style.height = (c.h * 100) + '%';
    var v = m3.views[i]; if (v) v.setRot(c.rot);
  }
  // Model slayd ichida qoladi (2% dan ortiq chiqmaydi): ilgari 80% da o'ng chetdan chiqib ketar va ogohlantirish yo'q edi.
  var M3_EDGE = 0.02;
  function m3MaxW(c) { return Math.max(0.08, Math.min(1, 1 / Math.max(c.h / c.w, 1e-3))); }
  function m3Keep(c) {
    var w = Math.min(c.w, m3MaxW(c)), r = c.h / c.w;
    if (w !== c.w) { c.x += (c.w - w) / 2; c.y += (c.h - w * r) / 2; c.w = w; c.h = w * r; }
    c.x = Math.max(-M3_EDGE, Math.min(1 - c.w + M3_EDGE, c.x));
    c.y = Math.max(-M3_EDGE, Math.min(1 - c.h + M3_EDGE, c.y));
  }
  function m3Changed() {
    var m3 = state.ed.m3;
    if (!m3) return [];
    return m3.models.filter(function (it) {
      var a = it.m, c = it.cur;
      return Math.abs(a.x - c.x) > 1e-4 || Math.abs(a.y - c.y) > 1e-4 || Math.abs(a.w - c.w) > 1e-4 ||
        a.rot.some(function (r, k) { return Math.abs(norm(r) - norm(c.rot[k])) > 0.05; });
    });
  }
  function m3Sync() {
    var ed = state.ed, m3 = ed.m3, sel = ed.sel;
    if (!m3 || !sel || sel.type !== 'model') return;
    var c = m3.models[sel.i].cur;
    var size = $('#m3-size'); if (size) size.value = Math.round(c.w * 100);
    ['x', 'y', 'z'].forEach(function (k, j) { var el = $('#m3-r' + k); if (el) { el.value = norm(c.rot[j]); $('#m3-v' + k).textContent = Math.round(norm(c.rot[j])) + '°'; } });
    var sv = $('#m3-vs'); if (sv) sv.textContent = Math.round(c.w * 100) + '%';
    var lbl = $('#m3-lbl'); if (lbl) lbl.hidden = !m3Changed().length;
  }
  // O'ng panel (PowerPoint'dagi «3D model formati»): aniq o'lcham va burilish, joyiga qaytarish.
  function modelPanel(i) {
    var m3 = state.ed.m3, box = $('#ed-panel');
    var rng = function (k) { return '<label class="g-m3-sl"><span>' + t('m3_r' + k) + ' <b id="m3-v' + k + '"></b></span><input type="range" id="m3-r' + k + '" min="-180" max="180" step="1"></label>'; };
    box.innerHTML = '<p class="g-note">' + t('m3_hint') + '</p>' +
      '<label class="g-m3-sl"><span>' + t('m3_size') + ' <b id="m3-vs"></b></span><input type="range" id="m3-size" min="8" max="110" step="1"></label>' +
      rng('x') + rng('y') + rng('z') +
      (m3.labels ? '<label class="g-m3-lbl" id="m3-lbl" hidden><input type="checkbox" id="m3-hide"' + (m3.hide ? ' checked' : '') + '> <span>' + t('m3_labels') + '</span></label>' : '') +
      (m3.models[i].m.swap ? '<button type="button" class="g-btn g-ghost g-m3-swapbtn" id="m3-swap">' + t('m3_swap') + '</button><div id="m3-swapbox" hidden></div>' : '') +
      '<div class="g-m3-act"><button type="button" class="g-btn g-ghost" id="m3-reset">↺ ' + t('m3_reset') + '</button>' +
      '<button type="button" class="g-btn g-ghost" id="m3-done">' + t('m3_done') + '</button></div>' +
      '<p class="g-note">' + t('m3_note') + '</p>';
    $('#m3-size').addEventListener('input', function () {
      var c = m3.models[i].cur, w = Math.max(0.08, Math.min(m3MaxW(c), this.value / 100)), r = c.h / c.w;
      c.x += (c.w - w) / 2; c.y += (c.h - w * r) / 2; c.w = w; c.h = w * r;
      m3Keep(c); m3Place(i); m3Sync(); barUpdate();
    });
    ['x', 'y', 'z'].forEach(function (k, j) {
      $('#m3-r' + k).addEventListener('input', function () { m3.models[i].cur.rot[j] = +this.value; m3Place(i); m3Sync(); barUpdate(); });
    });
    $('#m3-reset').addEventListener('click', function () {
      var it = m3.models[i], a = it.m;
      it.cur = {x: a.x, y: a.y, w: a.w, h: a.h, rot: a.rot.slice()};
      m3Place(i); m3Sync(); barUpdate();
    });
    $('#m3-done').addEventListener('click', function () { choose(null); });
    var sw = $('#m3-swap'); if (sw) sw.addEventListener('click', function () { m3SwapOpen(i); });
    var hide = $('#m3-hide'); if (hide) hide.addEventListener('change', function () { m3.hide = hide.checked; });
    m3Sync();
  }
  // Modelni almashtirish: mavzu bo'yicha topilgan modellar (yoki qidiruv) — bosilsa, model shu model turgan hamma
  // slaydlarda almashadi (Morph saqlanadi), joyi, o'lchami va burilishi qoladi.
  function m3SwapOpen(i) {
    var ed = state.ed, m3 = ed.m3, box = $('#m3-swapbox');
    if (!box) return;
    box.hidden = false;
    box.innerHTML = '<p class="g-note"><b>' + t('m3_swap_t') + '</b></p>' +
      '<form class="g-m3-sq" id="m3-sq"><input type="search" id="m3-q" maxlength="80" placeholder="' + esc(t('m3_swap_q')) + '">' +
      '<button class="g-btn g-ghost" type="submit">' + t('m3_swap_go') + '</button></form><div class="g-m3-grid" id="m3-grid"><div class="g-skel"></div></div>';
    var cur = m3.models[i].m;
    function show(q) {
      var grid = $('#m3-grid'); grid.innerHTML = '<div class="g-skel"></div>';
      api('/g3d/deck/' + ed.id + '/candidates?skip=' + encodeURIComponent(cur.name.slice(4)) + (q ? '&q=' + encodeURIComponent(q) : '')).then(function (d) {
        if (!$('#m3-grid')) return;
        var list = (d && d.ok && d.models) || [];
        grid.innerHTML = list.length ? list.map(function (m) {
          return '<button type="button" class="g-m3-card" data-m="' + esc(m.id) + '" title="' + esc(m.name) + '"><img loading="lazy" alt="' + esc(m.name) + '" src="' + esc(m.cut || m.thumb) + '"' + (m.cut ? ' data-t="' + esc(m.thumb) + '"' : '') +
            ' onerror="var t=this.getAttribute(\'data-t\');this.removeAttribute(\'data-t\');if(t){this.src=t}else{this.parentNode.remove()}"><span>' + esc(m.name) + '</span></button>';
        }).join('') : '<p class="g-note">' + t('m3_swap_none') + '</p>';
        $$('.g-m3-card', grid).forEach(function (b) { b.addEventListener('click', function () { m3Swap(i, b.getAttribute('data-m')); }); });
      });
    }
    $('#m3-sq').addEventListener('submit', function (e) { e.preventDefault(); show($('#m3-q').value.trim()); });
    show('');
  }
  function m3Swap(i, key) {
    var ed = state.ed, m3 = ed.m3, n = m3.n, cur = m3.models[i].m;
    if (ed.dirty && !confirm(t('ed_unsaved'))) return;
    $('#m3-swapbox').innerHTML = '<p class="g-note">' + t('m3_swapping') + '</p><div class="g-skel"></div>';
    api('/g3d/deck/' + ed.id + '/models/' + n + '/swap', {method: 'POST', json: {version: ed.deck.version, id: cur.id, model: key}}).then(function (d) {
      if (!state.ed || state.ed.id !== ed.id) return;
      if (!d || !d.ok) { $('#m3-swapbox').innerHTML = '<div class="g-alert">' + esc((d && d.error) || t('m3_swap_no')) + '</div>'; return; }
      ed.deck = d.deck; ed.dirty = false;
      $$('.g-ed-th img').forEach(function (img, k) { img.src = shot(k + 1); });
      if (ed.n === n) loadSlide(n, '<div class="g-alert ok">' + t('m3_swapped') + '</div>');
    }, function () { $('#m3-swapbox').innerHTML = '<div class="g-alert">' + t('m3_swap_no') + '</div>'; });
  }
  // Model ustida sudrash — surish; burchakdagi nuqta — o'lcham; ⟳ tutqich — aylantirish (PowerPoint'dagidek).
  // Nuqta ostidagi model (shaffof bo'lmagan piksel): yuqoridagisi birinchi. Yo'q bo'lsa — -1.
  function modelAt(x, y) {
    var m3 = state.ed && state.ed.m3;
    if (!m3 || !$('#ed-stage.live')) return -1;
    for (var i = m3.models.length - 1; i >= 0; i--) {
      var box = $('.g-m3d[data-i="' + i + '"]'), canvas = box && $('canvas', box);
      if (!canvas) continue;
      var r = box.getBoundingClientRect();
      if (x < r.left || x > r.right || y < r.top || y > r.bottom) continue;
      var gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
      if (!gl) continue;
      var px = Math.floor((x - r.left) / r.width * canvas.width), py = Math.floor((1 - (y - r.top) / r.height) * canvas.height);
      var buf = new Uint8Array(4 * 9);
      gl.readPixels(Math.max(0, px - 1), Math.max(0, py - 1), 3, 3, gl.RGBA, gl.UNSIGNED_BYTE, buf);
      for (var k = 3; k < buf.length; k += 4) if (buf[k] > 10) return i;
    }
    return -1;
  }
  function m3Drag(box, i) { box.addEventListener('pointerdown', function (e) { m3Start(e, i); }); }
  function m3Start(e, i) {
    var box = $('.g-m3d[data-i="' + i + '"]');
    (function () {
      var ed = state.ed, m3 = ed.m3; if (!m3 || !box) return;
      e.preventDefault(); e.stopPropagation();
      if (!ed.sel || ed.sel.type !== 'model' || ed.sel.i !== i) choose({type: 'model', i: i});
      var c = m3.models[i].cur, stage = $('#ed-stage').getBoundingClientRect();
      var start = {px: e.clientX, py: e.clientY, x: c.x, y: c.y, w: c.w, h: c.h, rot: c.rot.slice()};
      var what = e.target && e.target.getAttribute('data-rs') ? 'resize' : e.target && e.target.getAttribute('data-rot') ? 'rotate' : 'move';
      box.classList.add('drag');
      box.setPointerCapture(e.pointerId);
      function move(ev) {
        var dx = ev.clientX - start.px, dy = ev.clientY - start.py;
        if (what === 'resize') {
          var w = Math.max(0.08, Math.min(m3MaxW(start), start.w + Math.max(dx / stage.width, dy / stage.height * start.w / start.h)));
          c.w = w; c.h = w * start.h / start.w;
          m3Keep(c);
        } else if (what === 'move') {
          c.x = start.x + dx / stage.width;
          c.y = start.y + dy / stage.height;
          m3Keep(c);
        } else {
          c.rot[1] = norm(start.rot[1] + dx * 0.5);
          c.rot[0] = norm(start.rot[0] + dy * 0.5);
        }
        m3Place(i); m3Sync(); barUpdate();
      }
      function up() {
        box.classList.remove('drag');
        box.removeEventListener('pointermove', move); box.removeEventListener('pointerup', up); box.removeEventListener('pointercancel', up);
      }
      box.addEventListener('pointermove', move); box.addEventListener('pointerup', up); box.addEventListener('pointercancel', up);
    })();
  }
  // Modellarni saqlash: har o'zgargan modelning shu holatdagi rasmi ham yuboriladi (3D ko'rsatmaydigan dasturlar va
  // sahifa suratlari uchun). Qaytaradi: server javobi.
  function m3Save(changed, version) {
    var ed = state.ed, m3 = ed.m3, n = m3.n;
    var slideW = m3.slide.w / 914400;
    var form = new FormData();
    form.append('data', JSON.stringify({version: version, hide_labels: !!m3.hide, changes: changed.map(function (it) {
      return {id: it.m.id, x: it.cur.x, y: it.cur.y, w: it.cur.w, h: it.cur.h, rot: it.cur.rot};
    })}));
    var shots = changed.map(function (it) {
      var v = m3.views[m3.models.indexOf(it)];
      var px = Math.round(Math.min(1100, Math.max(256, it.cur.w * slideW * 110)));
      return v ? v.snapshot(px).then(function (b) { if (b) form.append('png_' + it.m.id, b, 'model.png'); }) : Promise.resolve();
    });
    return Promise.all(shots).then(function () {
      return api('/g3d/deck/' + ed.id + '/models/' + n, {method: 'POST', form: form});
    });
  }
  window.addEventListener('beforeunload', function (e) { if (state.ed && state.ed.dirty && /^#\/e\//.test(location.hash)) { e.preventDefault(); e.returnValue = ''; } });

  // ───────────────────────────────────────────── yon panel sahifalari
  function page(title, sub, body) {
    return '<div class="g-wrap g-page"><div class="g-ph"><h1>' + title + '</h1>' + (sub ? '<p>' + sub + '</p>' : '') + '</div>' + body + '</div>';
  }
  function needSign(title) {
    view.innerHTML = page(title, '', '<div class="g-card g-empty"><p>' + t('a_signin_p') + '</p><button class="g-btn" id="page-in">' + t('sign_in') + '</button></div>');
    $('#page-in').addEventListener('click', function () { signIn(route); });
  }
  function loading(title) { view.innerHTML = page(title, '', '<div class="g-skel"></div><div class="g-skel"></div>'); }

  // ───────────────────────────────────────────── ko'rish havolasi (slides3d.cloud/p/...): yoqish / o'chirish / nusxalash
  function share(id) {
    var old = $('#g-share'); if (old) old.parentNode.removeChild(old);
    var box = document.createElement('div');
    box.id = 'g-share'; box.className = 'g-share-bg';
    box.innerHTML = '<div class="g-share" role="dialog" aria-modal="true" aria-labelledby="sh-h"><button type="button" class="g-share-x" aria-label="' + esc(t('sh_close')) + '">✕</button>' +
      '<h3 id="sh-h">🔗 ' + t('sh_t') + '</h3><p class="g-note">' + t('sh_p') + '</p><div id="sh-body"><div class="g-alert info">' + t('sh_make') + '</div></div></div>';
    document.body.appendChild(box);
    function close() { if (box.parentNode) box.parentNode.removeChild(box); document.removeEventListener('keydown', key); }
    function key(e) { if (e.key === 'Escape') close(); }
    document.addEventListener('keydown', key);
    box.addEventListener('click', function (e) { if (e.target === box || e.target.closest('.g-share-x')) close(); });
    function draw(d) {
      var body = $('#sh-body', box); if (!body) return;
      if (!d.ok) { body.innerHTML = '<div class="g-alert bad">' + esc(d.code === 'gone' ? t('ed_gone') : d.code === 'too_big' ? t('ed_big') : (d.error || t('sh_err'))) + '</div>'; return; }
      body.innerHTML = '<label class="g-share-sw"><input type="checkbox" id="sh-on"' + (d.on ? ' checked' : '') + '><span></span><b>' + (d.on ? t('sh_on') : t('sh_off')) + '</b></label>' +
        (d.on ? '<div class="g-share-row"><input readonly id="sh-url" value="' + esc(d.url) + '"><button type="button" class="g-btn g-btn-sm" id="sh-copy">' + t('copy') + '</button>' +
          '<a class="g-btn g-btn-sm g-ghost" href="' + esc(d.url) + '" target="_blank" rel="noopener">' + t('sh_open') + ' ↗</a></div>' : '');
      $('#sh-on', box).addEventListener('change', function (e) { set(e.target.checked); });
      var c = $('#sh-copy', box), u = $('#sh-url', box);
      if (u) u.addEventListener('focus', function () { u.select(); });
      if (c) c.addEventListener('click', function () {
        var done = function () { c.textContent = t('copied'); };
        if (navigator.clipboard) navigator.clipboard.writeText(d.url).then(done, function () { u.select(); });
        else { u.select(); try { document.execCommand('copy'); done(); } catch (e) {} }
      });
    }
    function set(on) {
      var body = $('#sh-body', box); if (on && body) body.innerHTML = '<div class="g-alert info">' + t('sh_make') + '</div>';
      api('/g3d/deck/' + id + '/share', {method: 'POST', json: {on: on}}).then(draw);
    }
    // Birinchi bosilishda havola darhol yaratiladi; avval o'chirilgan bo'lsa — holati ko'rsatiladi.
    api('/g3d/deck/' + id + '/share').then(function (d) { if (d.ok && !d.url) set(true); else draw(d); });
  }

  function files() {
    if (!state.user) return needSign(t('f_title'));
    if (!view.querySelector('.g-files')) loading(t('f_title'));
    api('/g3d/files').then(function (d) {
      if (location.hash !== '#/my') return;
      if (!d.ok) { view.innerHTML = page(t('f_title'), '', '<div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div>'); return; }
      state.user = d.user; header();
      var busy = false;
      var cards = d.files.map(function (f) {
        var pill = f.status === 'done' ? '<span class="g-pill ok">' + t('s_done') + '</span>' : f.status === 'failed' ? '<span class="g-pill bad">' + t('s_fail') + '</span>'
          : '<span class="g-pill wait">' + t('st_build', {p: f.progress}) + '</span>';
        if (f.status === 'queued' || f.status === 'running') busy = true;
        var pic = f.thumb ? '<img loading="lazy" src="' + esc(f.thumb) + '" alt="">' : '<span class="g-ph-ico">' + (f.type === 'new' ? '✨' : '⬆') + '</span>';
        var go = (f.ready ? '<a class="g-btn g-btn-sm" href="/api/v1/jobs/' + f.id + '/file">⬇ <span>' + t('f_download') + '</span></a>' : '') +
          (f.ready && f.type === 'new' ? '<a class="g-btn g-btn-sm g-ghost" href="#/e/' + f.id + '">✏️ <span>' + t('ed_btn') + '</span></a>' : '') +
          (f.ready && f.type === 'new' ? '<button type="button" class="g-btn g-btn-sm g-ghost" data-share="' + f.id + '">🔗 <span>' + t('sh_btn') + '</span></button>' : '') +
          (f.open ? '<a class="g-btn g-btn-sm g-ghost" href="#/u/' + f.open + '">' + t('f_open') + '</a>' : '');
        // Karta rasmi bosilsa: tayyor taqdimot — ko'rish/tahrirlash oynasi, aks holda — ish sahifasi.
        var href = f.ready && f.type === 'new' ? '#/e/' + f.id : f.open ? '#/u/' + f.open : '';
        return '<article class="g-fcard' + (href ? ' g-click' : '') + '">' + (href ? '<a class="g-fthumb" href="' + href + '" title="' + esc(t('f_view')) + '">' : '<div class="g-fthumb">') + pic + (href ? '</a>' : '</div>') +
          '<div class="g-fbody">' + (href ? '<a class="g-ftitle" href="' + href + '"><b>' + esc(f.title) + '</b></a>' : '<b class="g-ftitle">' + esc(f.title) + '</b>') +
          '<small>' + (f.type === 'new' ? '✨ ' + t('t_new') : '⬆ ' + t('t_up')) + ' · ' + day(f.created) +
          (f.free ? ' · ' + t('b_free_tag') : '') + '</small><div class="g-fact">' + pill + go + '</div></div></article>';
      }).join('');
      var drafts = d.drafts.map(function (u) {
        var pill = u.waiting ? ['wait', t('s_wait')] : u.status === 'failed' ? ['bad', t('s_fail')] : u.status !== 'ready' ? ['wait', t('s_an')] : ['', t('st_draft')];
        return '<a class="g-row" href="#/u/' + u.id + '"><span><b>' + esc(u.title) + '</b><small>' + (u.type === 'new' ? '✨ ' + t('t_new') : '⬆ ' + t('t_up')) + ' · ' + day(u.created) + '</small></span>' +
          '<span class="g-pill ' + pill[0] + '">' + pill[1] + '</span></a>';
      }).join('');
      d.files.forEach(function (f) { if (f.open && f.ready) becameReady(f.open, f.id, f.title); else if (f.open && f.status === 'failed') unpend(f.open); });
      var empty = !cards && !drafts ? '<div class="g-card g-empty"><p>' + t('empty') + '</p><a class="g-btn" href="#/">＋ ' + t('f_start') + '</a></div>' : '';
      view.innerHTML = page(t('f_title'), t('f_sub'), (cards ? '<div class="g-dlnote">' + t('dl_note') + '</div>' : '') + empty + (cards ? '<div class="g-files">' + cards + '</div>' : '') +
        (drafts ? '<h2 class="g-h3">' + t('f_drafts') + '</h2><div class="g-list">' + drafts + '</div>' : ''));
      $$('[data-share]').forEach(function (b) { b.addEventListener('click', function () { share(b.getAttribute('data-share')); }); });
      if (busy) state.timer = setTimeout(function () { if (location.hash === '#/my') files(); }, 8000);
    });
  }

  function billing() {
    if (!state.user) return needSign(t('b_title'));
    loading(t('b_title'));
    api('/g3d/billing').then(function (d) {
      if (location.hash !== '#/billing') return;
      if (!d.ok) { view.innerHTML = page(t('b_title'), '', '<div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div>'); return; }
      state.user = d.user; header();
      var pr = (state.cfg || {}).prices || {}, u = d.user;
      var bal = '<div class="g-balcard"><small>' + t('b_balance') + '</small><b>$' + money(u.credit_usd) + '</b>' +
        (u.free && pr.free_first ? '<span class="g-free">🎁 ' + t('b_free') + '</span>' : '') +
        '<button type="button" class="g-btn g-topup" id="topup">＋ ' + t('tu_btn') + '</button></div>';
      var prices = '<div class="g-card g-plist"><h3>' + t('b_prices') + '</h3>' +
        (upOn() ? '<div><span>⬆ ' + t('b_add') + '</span><b>$' + pr.upgrade + '</b></div>' : '') + '<div><span>✨ ' + t('b_newp') + '</span><b>$' + pr['new'] + '</b></div>' +
        '<div><span>💳 ' + t('b_min') + '</span><b>$' + pr.min_topup + '</b></div><p class="g-note">' + t('b_how', {m: pr.min_topup}) + '</p></div>';
      var pays = d.payments.map(function (x) {
        var st = x.status === 'approved' ? ['ok', t('b_ok')] : x.status === 'rejected' ? ['bad', t('b_rej')] : ['wait', t('b_wait')];
        return '<div class="g-hrow"><span><b>+$' + money(x.usd) + '</b><small>' + day(x.created) + '</small></span><span class="g-pill ' + st[0] + '">' + st[1] + '</span></div>';
      }).join('') || '<p class="g-note">' + t('b_none') + '</p>';
      var spent = d.charges.map(function (x) {
        var v = x.free ? '<span class="g-pill ok">' + t('b_free_tag') + '</span>' : x.refunded ? '<span class="g-pill">' + t('b_refund') + '</span>' : '<b>−$' + money(x.usd) + '</b>';
        return '<div class="g-hrow"><span><b class="g-ell">' + esc(x.title) + '</b><small>' + (x.type === 'new' ? '✨ ' : '⬆ ') + day(x.created) + '</small></span>' + v + '</div>';
      }).join('') || '<p class="g-note">' + t('b_none') + '</p>';
      view.innerHTML = page(t('b_title'), '', '<div class="g-bill"><div class="g-bill-l">' + bal + prices + '</div><div class="g-bill-r">' +
        '<div class="g-card"><h3>' + t('b_payments') + '</h3>' + pays + '</div><div class="g-card"><h3>' + t('b_charges') + '</h3>' + spent + '</div></div></div>');
      $('#topup').addEventListener('click', topUp);
    });
  }
  // Buyurtmasiz balans to'ldirish: karta raqamlari, summa va chek (admin tekshiradi).
  function topUp() {
    var cfg = state.cfg || {}, pr = cfg.prices || {}, min = parseFloat(pr.min_topup) || 3;
    var cards = (cfg.cards || []).map(function (c) {
      return '<div class="g-cardbox"><div class="k">' + (c.kind === 'visa' ? 'Visa' : 'Humo / Uzcard') + '</div>' +
        '<div class="n"><span>' + esc(c.number) + '</span><button class="g-copy" data-copy="' + esc(c.number.replace(/\s/g, '')) + '">' + t('copy') + '</button></div>' +
        '<div class="h">' + t(c.kind === 'visa' ? 'visa_h' : 'humo_h') + '</div></div>';
    }).join('');
    var body = sheet('<h2>' + t('tu_t') + '</h2><p>' + t('tu_p', {m: money(min)}) + '</p>' + cards +
      '<p class="g-note">' + t('owner', {o: esc(cfg.owner || '')}) + '</p>' +
      '<label class="g-field"><span>' + t('tu_amount') + '</span><input id="tu-usd" type="number" min="' + min + '" step="0.01" inputmode="decimal" value="' + money(min) + '"></label>' +
      '<label class="g-file" id="tu-file">📎 <span>' + t('up_receipt') + '</span><input type="file" accept="image/*,.pdf"></label>' +
      '<div class="g-new-go"><button type="button" class="g-btn" id="tu-send">' + t('tu_send') + '</button></div><div id="tu-state" style="margin-top:10px"></div>');
    $$('.g-copy', body).forEach(function (b) {
      b.addEventListener('click', function () {
        (navigator.clipboard ? navigator.clipboard.writeText(b.getAttribute('data-copy')) : Promise.reject()).then(function () { b.textContent = t('copied'); }, function () {});
      });
    });
    var input = $('#tu-file input', body), sendBtn = $('#tu-send', body), out = $('#tu-state', body);
    input.addEventListener('change', function () { var f = input.files[0]; $('#tu-file span', body).textContent = f ? f.name : t('up_receipt'); });
    sendBtn.addEventListener('click', function () {
      var usd = parseFloat($('#tu-usd', body).value), f = input.files[0];
      if (!(usd >= min)) { out.innerHTML = '<div class="g-alert bad">' + t('tu_min', {m: money(min)}) + '</div>'; return; }
      if (!f) { out.innerHTML = '<div class="g-alert bad">' + t('tu_file') + '</div>'; return; }
      var form = new FormData();
      form.append('usd', String(usd)); form.append('file', f, f.name);
      out.innerHTML = '<div class="g-alert info">' + t('sending') + '</div>';
      sendBtn.disabled = true;
      api('/g3d/topup', {method: 'POST', form: form}).then(function (r) {
        sendBtn.disabled = false;
        if (!r.ok) { out.innerHTML = '<div class="g-alert bad">' + esc(r.error || t('err_net')) + '</div>'; return; }
        if (r.status === 'duplicate') { out.innerHTML = '<div class="g-alert warn">' + t('dup') + '</div>'; return; }
        out.innerHTML = '<div class="g-alert ok">' + t('tu_sent') + '</div>';
        sendBtn.hidden = true;
        if (location.hash === '#/billing') billing();
      });
    });
  }

  function langPicker() {
    return '<div class="g-langs big">' + [['en', 'English'], ['ru', 'Русский'], ['kk', 'Қазақша'], ['uz', 'O‘zbekcha']].map(function (l) {
      return '<button data-l="' + l[0] + '" class="' + (l[0] === lang ? 'on' : '') + '">' + l[1] + '</button>'; }).join('') + '</div>';
  }

  function account() {
    var u = state.user;
    var prof = u ? '<div class="g-card g-prof"><span class="g-ava big">' + esc(initials(u)) + '</span><span><b>' + esc(u.name || '') + '</b><small>' + esc(u.email || '') +
      '</small><small>' + (u.email ? t('a_via_g') : t('a_via_tg')) + '</small></span></div>'
      : '<div class="g-card g-empty"><p>' + t('a_signin_p') + '</p><button class="g-btn" id="page-in">' + t('sign_in') + '</button></div>';
    view.innerHTML = page(t('a_title'), '', prof + '<div class="g-card"><h3>' + t('a_lang') + '</h3>' + langPicker() + '</div>' +
      '<div class="g-card g-links"><a href="#/help">❔ ' + t('nav_help') + '<i>›</i></a><a href="#/billing">◈ ' + t('nav_billing') + '<i>›</i></a>' +
      '<a href="/ru/oferta">📄 ' + t('terms') + '<i>›</i></a><a href="/ru/tolov-va-qaytarish">💳 ' + t('refunds') + '<i>›</i></a></div>' +
      (u ? '<button class="g-btn g-ghost g-wide g-out" id="out">' + t('a_out') + '</button>' : ''));
    var pin = $('#page-in');
    if (pin) pin.addEventListener('click', function () { signIn(route); });
    var out = $('#out');
    if (out) out.addEventListener('click', function () {
      out.disabled = true;
      api('/auth/logout', {method: 'POST', json: {}}).then(function () { state.user = null; header(); location.hash = '#/'; });
    });
  }

  function help() {
    var cfg = state.cfg || {};
    var up = upOn();
    var steps = [1, 2, 3].map(function (n) { return '<div class="g-hstep"><span class="g-num">' + n + '</span><span><b>' + ct('s' + n + 'b') + '</b><small>' + ct('s' + n + 'p') + '</small></span></div>'; }).join('');
    var faq = up ? [[1], [5], [2], [3], [4]] : [[6, 'c_'], [1, 'c_'], [5], [2], [3], [4, 'c_']];
    view.innerHTML = page(t('h_title'), '', '<div class="g-card"><h3>' + t('how') + '</h3>' + steps + '</div>' +
      (up ? '<div class="g-card"><h3>' + t('h_export') + '</h3><p class="g-hp">' + t('h_canva') + '</p><p class="g-hp">' + t('h_gs') + '</p><p class="g-hp">' + t('h_ppt') + '</p></div>' : '') +
      '<div class="g-faq">' + faq.map(function (q) { var p = q[1] || ''; return '<details><summary>' + t(p + 'q' + q[0]) + '</summary><p>' + t(p + 'a' + q[0]) + '</p></details>'; }).join('') + '</div>' +
      (cfg.bot ? '<div class="g-card g-contact"><b>' + t('h_contact') + '</b><a class="g-btn g-tg g-btn-sm" href="https://t.me/' + esc(cfg.bot) + '" target="_blank" rel="noopener">✈️ ' + t('h_tg') + '</a></div>' : ''));
  }

  function route() {
    clearTimeout(state.timer);
    var h = location.hash || '#/';
    var seoEl = $('#seo');
    var anchor = /^#[\w-]+$/.test(h) && document.getElementById(h.slice(1));
    if (anchor) {             // sahifa ichidagi havola (#examples, #faq) — bosh sahifa qayta chizilmaydi
      if (!$('.g-hero', view)) { markNav('home'); home(); }
      if (seoEl) seoEl.hidden = false;
      anchor.scrollIntoView();
      return;
    }
    if (seoEl) seoEl.hidden = /^#\/(u|e|my|billing|account|help)(\/|$)/.test(h);
    state.back = state.cur; state.cur = h;
    var m = h.match(/^#\/u\/([0-9a-f]{32})/);
    var e = h.match(/^#\/e\/([0-9a-f]{32})(?:\/(\d+))?/);
    if (e && state.ed && state.ed.id === e[1]) { markNav('my'); return editor(e[1], +e[2] || 1); }
    if (!e && state.ed) { m3Teardown(); state.ed = null; }
    window.scrollTo(0, 0);
    showBanner();
    if (e) { markNav('my'); return editor(e[1], +e[2] || 1); }
    if (m) { markNav('my'); return workspace(m[1]); }
    var pages = {'#/my': ['my', files], '#/billing': ['billing', billing], '#/account': ['account', account], '#/help': ['help', help]};
    if (pages[h]) { markNav(pages[h][0]); return pages[h][1](); }
    markNav('home');
    if (h === '#/new') state.mode = 'new';
    if (h === '#/up') state.mode = upOn() ? 'up' : 'new';
    home();
  }
  window.addEventListener('hashchange', route);

  try {     // Google orqali kirishdan qaytganda — yozilgan mavzu va tanlangan til saqlanib qoladi
    var saved = JSON.parse(sessionStorage.getItem('g3d_form') || 'null');
    if (saved) { state.form = saved; state.mode = 'new'; sessionStorage.removeItem('g3d_form'); }
  } catch (e) {}
  applyStatic();
  api('/g3d/config').then(function (cfg) {
    state.cfg = cfg.ok ? cfg : {prices: {}, cards: []};
    state.user = cfg.user || null;
    header();
    var after = location.hash === '#start';
    if (after) history.replaceState(null, '', location.pathname + location.search + '#/');
    applyStatic();
    if (state.user) hello();
    route();
    watch();
  });
})();
