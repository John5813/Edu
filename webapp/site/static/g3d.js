/* 3D Slides — chet elliklar oynasi (/3d): yuklash → tahlil → tanlash → to'lov (chek) → tayyor fayl. */
(function () {
  'use strict';
  var T = {
    en: {
      nav_my: 'My presentations', sign_in: 'Sign in', sign_out: 'Sign out', terms: 'Terms', refunds: 'Payments & refunds',
      foot: 'Your text is never rewritten. 3D models come from open museum and Sketchfab collections (CC0 / CC BY) — authors are credited on the last slide.',
      kicker: 'For Canva, PowerPoint & Google Slides decks',
      h1: 'Your slides, <em>now in 3D</em>',
      lead: 'Upload the presentation you already made. We add real 3D models that rotate in PowerPoint — with pointer labels and smooth Morph motion.',
      p1: 'Your text stays exactly as you wrote it — nothing for AI detectors to flag',
      p2: 'Real 3D models matched to every slide’s topic',
      p3: 'See a free preview of your own slide before you pay',
      drop_b: 'Upload your presentation (.pptx)', drop_s: 'Drag & drop or tap to choose · up to {mb} MB',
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
      your_slides: 'Your slides', choose_note: 'Change the model on any slide or choose “No 3D”. The overlay is a quick preview — the sample above is the real result.',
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
      err_net: 'Connection problem. Please try again.', err_pptx: 'Please choose a .pptx file.', slides_n: '{n} slides',
      dup: 'This receipt was already sent. We are checking it.'
    },
    ru: {
      nav_my: 'Мои презентации', sign_in: 'Войти', sign_out: 'Выйти', terms: 'Оферта', refunds: 'Оплата и возврат',
      foot: 'Ваш текст никогда не переписывается. 3D-модели — из открытых коллекций музеев и Sketchfab (CC0 / CC BY), авторы указаны на последнем слайде.',
      kicker: 'Для презентаций из Canva, PowerPoint и Google Slides',
      h1: 'Ваши слайды — <em>теперь в 3D</em>',
      lead: 'Загрузите уже готовую презентацию. Мы добавим настоящие 3D-модели, которые вращаются в PowerPoint, — с подписями-указателями и плавным переходом «Трансформация».',
      p1: 'Ваш текст остаётся точно таким, как вы написали, — AI-детекторам не к чему придраться',
      p2: 'Настоящие 3D-модели под тему каждого слайда',
      p3: 'Бесплатно посмотрите свой слайд до оплаты',
      drop_b: 'Загрузите презентацию (.pptx)', drop_s: 'Перетащите или нажмите, чтобы выбрать · до {mb} МБ',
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
      err_net: 'Проблема со связью. Попробуйте ещё раз.', err_pptx: 'Выберите файл .pptx.', slides_n: '{n} слайдов',
      dup: 'Этот чек уже отправлен. Мы его проверяем.'
    },
    kk: {
      nav_my: 'Менің презентацияларым', sign_in: 'Кіру', sign_out: 'Шығу', terms: 'Оферта', refunds: 'Төлем және қайтару',
      foot: 'Сіздің мәтініңіз ешқашан қайта жазылмайды. 3D модельдер — мұражайлар мен Sketchfab ашық жинақтарынан (CC0 / CC BY), авторлары соңғы слайдта көрсетіледі.',
      kicker: 'Canva, PowerPoint және Google Slides презентациялары үшін',
      h1: 'Слайдтарыңыз — <em>енді 3D-да</em>',
      lead: 'Дайын презентацияңызды жүктеңіз. Біз PowerPoint-та айналатын нағыз 3D модельдерді қосамыз — көрсеткіш жазулармен және бірқалыпты Morph ауысуымен.',
      p1: 'Мәтініңіз дәл өзіңіз жазғандай қалады — AI детекторларына ілінетін ештеңе жоқ',
      p2: 'Әр слайдтың тақырыбына сай нағыз 3D модельдер',
      p3: 'Төлемге дейін өз слайдыңызды тегін көріңіз',
      drop_b: 'Презентацияны жүктеңіз (.pptx)', drop_s: 'Сүйреп әкеліңіз немесе басып таңдаңыз · {mb} МБ дейін',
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
      err_net: 'Байланыс мәселесі. Қайталап көріңіз.', err_pptx: '.pptx файлын таңдаңыз.', slides_n: '{n} слайд',
      dup: 'Бұл чек бұрын жіберілген. Біз оны тексеріп жатырмыз.'
    }
  };
  var lang = localStorage.getItem('g3d_lang') || ((navigator.language || 'en').slice(0, 2));
  if (!T[lang]) lang = ({uz: 'ru', ky: 'ru', tg: 'ru', be: 'ru', uk: 'ru', az: 'ru'})[lang] || 'en';
  function t(k, v) {
    var s = (T[lang] && T[lang][k]) || T.en[k] || k;
    if (v) Object.keys(v).forEach(function (n) { s = s.split('{' + n + '}').join(v[n]); });
    return s;
  }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  var view = $('#view');
  var state = {cfg: null, user: null, timer: 0, upload: null, picks: {}, labels: true, file: null};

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
    $$('[data-t]').forEach(function (el) { el.textContent = t(el.getAttribute('data-t')); });
    $('#lang').value = lang;
  }
  $('#lang').addEventListener('change', function () {
    lang = this.value; localStorage.setItem('g3d_lang', lang); applyStatic(); route();
  });

  function header() {
    var u = state.user;
    $('#signin').hidden = !!u;
    $('#me').hidden = !u;
    $('#nav-my').hidden = !u;
    if (u) $('#me').textContent = u.email || u.name;
  }
  $('#signin').addEventListener('click', function () { signIn(); });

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
  function home() {
    var cfg = state.cfg || {prices: [], max_mb: 60};
    var prices = (cfg.prices || []).map(function (p) {
      return '<div class="g-card g-price"><div class="v">$' + p.usd + '</div><div class="s">' + t(cfg.prices.length === 1 ? 'any_size' : 'slides_range', {a: p.from, b: p.to}) + '</div></div>';
    }).join('');
    view.innerHTML =
      '<section class="g-hero"><div class="g-wrap g-hero-grid"><div>' +
      '<span class="g-kicker">✦ ' + t('kicker') + '</span><h1 class="g-h1">' + t('h1') + '</h1><p class="g-lead">' + t('lead') + '</p>' +
      '<ul class="g-points"><li>' + t('p1') + '</li><li>' + t('p2') + '</li><li>' + t('p3') + '</li></ul>' +
      '<label class="g-drop" id="drop"><span class="g-ico">⬆</span><b>' + t('drop_b') + '</b><small>' + t('drop_s', {mb: cfg.max_mb}) + '</small>' +
      '<input type="file" id="file" accept=".pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation"></label>' +
      '<div class="g-how-export">' + t('export_hint') + '</div><div id="up-state"></div></div>' +
      '<div><div class="g-ba" id="ba"><img src="/static/g3d/before.jpg" alt="" width="1280" height="720"><img class="g-after" src="/static/g3d/after.jpg" alt="" width="1280" height="720">' +
      '<span class="g-tag l">' + t('before') + '</span><span class="g-tag r">' + t('after') + '</span><span class="g-handle"></span>' +
      '<input type="range" min="0" max="100" value="42" aria-label="compare"></div><div class="g-cap">' + t('ba_cap') + '</div></div></div></section>' +
      '<section class="g-sec"><div class="g-wrap"><h2 class="g-h2">' + t('how') + '</h2><div class="g-steps">' +
      [1, 2, 3].map(function (n) { return '<div class="g-card g-step"><span class="g-num">' + n + '</span><b>' + t('s' + n + 'b') + '</b><p>' + t('s' + n + 'p') + '</p></div>'; }).join('') +
      '</div></div></section>' +
      '<section class="g-sec" style="padding-top:0"><div class="g-wrap"><h2 class="g-h2">' + t('prices') + '</h2><div class="g-prices">' + prices + '</div>' +
      '<p class="g-note" style="margin-top:8px">' + t('per') + '</p></div></section>' +
      '<section class="g-sec" style="padding-top:0"><div class="g-wrap g-faq"><h2 class="g-h2">' + t('faq') + '</h2>' +
      [1, 2, 3, 4].map(function (n) { return '<details' + (n === 1 ? ' open' : '') + '><summary>' + t('q' + n) + '</summary><p>' + t('a' + n) + '</p></details>'; }).join('') +
      '</div></section>';
    var ba = $('#ba');
    var range = $('input', ba);
    function cut() { ba.style.setProperty('--cut', range.value + '%'); }
    range.addEventListener('input', cut); cut();
    var drop = $('#drop'), input = $('#file');
    ['dragenter', 'dragover'].forEach(function (e) { drop.addEventListener(e, function (ev) { ev.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (e) { drop.addEventListener(e, function () { drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (ev) { ev.preventDefault(); if (ev.dataTransfer.files[0]) pick(ev.dataTransfer.files[0]); });
    input.addEventListener('click', function (ev) { if (!state.user) { ev.preventDefault(); signIn(function () { input.click(); }); } });
    input.addEventListener('change', function () { if (input.files[0]) pick(input.files[0]); });
    if (state.file && state.user) { var f = state.file; state.file = null; pick(f); }
  }

  function pick(file) {
    if (!/\.pptx$/i.test(file.name)) return upState('<div class="g-alert bad">' + t('err_pptx') + '</div>');
    if (!state.user) { state.file = file; return signIn(function () { var f = state.file; state.file = null; pick(f); }); }
    var form = new FormData();
    form.append('file', file, file.name);
    var xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/v1/g3d/upload');
    xhr.upload.onprogress = function (e) { if (e.lengthComputable) upState('<div class="g-alert info">' + t('uploading', {p: Math.round(e.loaded / e.total * 100)}) + '</div>'); };
    xhr.onload = function () {
      var d = {};
      try { d = JSON.parse(xhr.responseText); } catch (e) { d = {ok: false, error: t('err_net')}; }
      if (xhr.status === 401) return signIn(function () { pick(file); });
      if (!d.ok) return upState('<div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div>');
      location.hash = '#/u/' + d.upload;
    };
    xhr.onerror = function () { upState('<div class="g-alert bad">' + t('err_net') + '</div>'); };
    upState('<div class="g-alert info">' + t('uploading', {p: 0}) + '</div>');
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
      var order = u.order || {};
      var job = (u.jobs && u.jobs[0]) || order.job;
      if ((order.status === 'waiting' && order.payment !== 'rejected') || order.status === 'starting' || (job && (job.status === 'queued' || job.status === 'running'))) again(order.status === 'waiting' ? 8000 : 3000);
    });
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
    var options = '<option value="">' + t('no3d') + '</option>';
    var seen = {};
    r.alts.concat(u.pool).forEach(function (m) {
      if (seen[m.id]) return; seen[m.id] = 1;
      options += '<option value="' + esc(m.id) + '"' + (m.id === mid ? ' selected' : '') + '>' + esc(m.name) + '</option>';
    });
    var skip = r.mode === 'skip';
    var shown = card && !skip;
    var labels = (shown && state.labels && r.labels.length && mid === (r.alts[0] || {}).id) ? '<div class="g-labels">' + r.labels.map(function (l) { return '<span>' + esc(l) + '</span>'; }).join('') + '</div>' : '';
    return '<div class="g-slide' + (shown ? '' : ' off') + '" data-n="' + r.n + '"><div class="g-thumb' + (r.dark ? ' dark' : '') + '">' +
      '<img loading="lazy" src="/api/v1/g3d/upload/' + u.id + '/img/before-' + r.n + '.jpg" alt="">' +
      (shown ? '<span class="g-model" style="' + modelBox(r, u.ratio) + '"><img src="' + esc(card.thumb) + '" alt=""></span>' : '') +
      '<span class="g-badge">' + r.n + '</span>' + (shown && r.mode === 'side' ? '<span class="g-shift">↔ ' + t('shift') + '</span>' : '') + '</div>' +
      '<div class="g-slide-body"><div class="t">' + esc(r.title || '—') + '</div>' +
      (skip ? '<div class="g-note">' + t('no_room') + '</div>' : '<select data-n="' + r.n + '">' + options + '</select>' + labels) + '</div></div>';
  }

  function render(u) {
    var order = u.order || {};
    var job = (u.jobs && u.jobs[0]) || order.job;
    var top = '';
    if (job && job.status === 'done') {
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
    } else if (order.status === 'waiting' && order.payment === 'rejected') {
      top = '<div class="g-alert bad">' + t('rejected') + '</div>';
    } else if (order.status === 'waiting' || order.status === 'starting') {
      top = '<div class="g-alert warn">⏳ ' + t('checking') + '</div>';
    }
    var sample = u.sample ? '<div class="g-sample"><img src="/api/v1/g3d/upload/' + u.id + '/img/sample.jpg" alt=""><div><h3>✨ ' + t('sample_t', {n: u.sample}) + '</h3><p>' + t('sample_p') + '</p></div></div>' : '';
    var busy = job && (job.status === 'queued' || job.status === 'running');
    var waiting = (order.status === 'waiting' && order.payment !== 'rejected') || order.status === 'starting';
    // Tayyor bo'lgach to'lov paneli yashirinadi; mijoz model/yorliqni o'zgartirsa — qayta yig'ish uchun qaytadi.
    var done = job && job.status === 'done';
    var showPay = !(busy || waiting) && (!done || state.changed);
    var credit = state.user && state.user.credit_usd > 0 ? '<small>' + t('credit', {c: state.user.credit_usd.toFixed(2)}) + '</small>' : '<small>' + t('slides_n', {n: u.slides}) + '</small>';
    view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><div><h1>' + esc(u.name) + '</h1><div class="g-sub">' + esc(u.topic || '') + ' · ' + t('slides_n', {n: u.slides}) + '</div></div></div>' +
      top + sample + '<h2 class="g-h2" style="font-size:22px;margin-bottom:6px">' + t('your_slides') + '</h2><p class="g-note" style="margin:0 0 12px">' + t('choose_note') + '</p>' +
      '<div class="g-slides">' + u.rows.map(function (r) { return slideCard(u, r); }).join('') + '</div>' +
      (!showPay ? '' : '<div class="g-pay"><div class="p">$' + u.price.usd + credit + '</div><label class="g-switch"><input type="checkbox" id="labels"' + (state.labels ? ' checked' : '') + '>' + t('labels_on') + '</label>' +
        '<button class="g-btn" id="get">' + t('get') + ' →</button></div>') + '</div>';
    $$('.g-slides select').forEach(function (sel) {
      sel.addEventListener('change', function () {
        state.picks[sel.getAttribute('data-n')] = sel.value;
        state.changed = true;
        var y = window.scrollY;
        render(state.upload);
        window.scrollTo(0, y);
      });
    });
    var lab = $('#labels');
    if (lab) lab.addEventListener('change', function () { state.labels = lab.checked; state.changed = true; var y = window.scrollY; render(state.upload); window.scrollTo(0, y); });
    var get = $('#get');
    if (get) get.addEventListener('click', function () { order_(u, get); });
  }

  function payload(u) {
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
      if (d.job) return workspace(u.id);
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
    var body = sheet('<h2>' + t('pay_t') + '</h2><p>' + t('pay_p') + '</p><div class="g-amount"><b>$' + d.usd + '</b></div>' + cards +
      '<p class="g-note">' + t('owner', {o: esc(cfg.owner || '')}) + '</p>' +
      '<ol class="g-steps-pay"><li>' + t('ps1', {u: d.usd}) + '</li><li>' + t('ps2') + '</li><li>' + t('ps3') + '</li></ol>' +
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
        workspace(u.id);
      });
    });
  }

  // ───────────────────────────────────────────── my list
  function mine() {
    if (!state.user) { view.innerHTML = ''; return signIn(mine); }
    api('/g3d/uploads').then(function (d) {
      if (!d.ok) { view.innerHTML = '<div class="g-wrap g-ws"><div class="g-alert bad">' + esc(d.error || t('err_net')) + '</div></div>'; return; }
      var rows = d.uploads.map(function (u) {
        var o = u.order || {}, job = o.job;
        var s = u.status === 'failed' ? ['bad', t('s_fail')] : u.status !== 'ready' ? ['wait', t('s_an')] :
          job && job.status === 'done' ? ['ok', t('s_done')] : job && job.status === 'failed' ? ['bad', t('s_fail')] :
          job ? ['wait', t('s_build')] : o.status === 'waiting' ? ['wait', t('s_wait')] : ['', t('s_ready')];
        return '<a class="g-row" href="#/u/' + u.id + '"><span><b>' + esc(u.name) + '</b><br><small class="g-note">' + t('slides_n', {n: u.slides}) + '</small></span><span class="g-pill ' + s[0] + '">' + s[1] + '</span></a>';
      }).join('');
      view.innerHTML = '<div class="g-wrap g-ws"><div class="g-head"><h1>' + t('my_t') + '</h1><a class="g-btn g-btn-sm" href="#/">+ ' + t('upload_new') + '</a></div>' +
        (rows ? '<div class="g-list">' + rows + '</div>' : '<p class="g-note">' + t('empty') + '</p>') + '</div>';
    });
  }

  function route() {
    clearTimeout(state.timer);
    var h = location.hash || '#/';
    var m = h.match(/^#\/u\/([0-9a-f]{32})/);
    if (m) return workspace(m[1]);
    if (h === '#/my') return mine();
    home();
    window.scrollTo(0, 0);
  }
  window.addEventListener('hashchange', route);

  applyStatic();
  api('/g3d/config').then(function (cfg) {
    state.cfg = cfg.ok ? cfg : {prices: [], cards: []};
    state.user = cfg.user || null;
    header();
    var after = location.hash === '#start';
    if (after) history.replaceState(null, '', location.pathname + location.search + '#/');
    if (state.user) hello();
    route();
  });
})();
