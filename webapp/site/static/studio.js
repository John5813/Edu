/* Edufayl bosh sahifasi: yaratish oynasi («studiya»).
 *
 * Mavzu yozilgach oyna kattalashadi va tanlangan xizmatga kerakli hamma narsa shu yerning o'zida so'raladi
 * (ilgari bu alohida /app#/create sahifasida edi). Buyurtma berilgach oyna o'rnida «Slaydlar ustaxonasi»
 * animatsiyasi (forge.js) ochiladi va tayyor bo'lgach natija shu yerda ko'rsatiladi.
 * Kirmagan mehmon ham hamma narsani tanlay oladi: «Yaratish» da kirish so'raladi, tanlovlar saqlanib qoladi.
 */
(function () {
  'use strict';
  const E = window.Edu;
  const $ = (id) => document.getElementById(id);
  const DRAFT = 'edu_draft', LIVE = 'edu_live_job', LAST = 'edu_last_type';

  // Bosh sahifadagi qisqa nomlar (katalogdagi to'liq nom o'rniga)
  const SHORT = {premium_presentation: 'Taqdimot', simple_presentation: 'Taqdimot', presentation_3d: 'Taqdimot', independent_work: 'Mustaqil ish', referat: 'Referat', article: 'Maqola',
    thesis: 'Tezis', course_work: 'Kurs ishi', diploma_work: 'Diplom ishi', bitiruv_ishi: 'Bitiruv ishi', dissertatsiya: 'Dissertatsiya'};
  const TOPIC_HINT = {
    premium_presentation: "Masalan: Kiberxavfsizlik va shaxsiy ma'lumotlar himoyasi",
    independent_work: 'Masalan: Iqtisodiyotda raqamlashtirish', referat: 'Masalan: Globallashuv va iqtisodiyot',
    article: "Masalan: Sun'iy intellektning ta'limdagi o'rni", thesis: "Masalan: Yoshlar tadbirkorligini qo'llab-quvvatlash",
    course_work: 'Masalan: Korxonada xarajatlarni boshqarish', diploma_work: 'Masalan: Bank xizmatlarini raqamlashtirish',
    bitiruv_ishi: "Masalan: Kichik biznesni rivojlantirish yo'llari", dissertatsiya: 'Masalan: Innovatsion iqtisodiyotning nazariy asoslari',
  };
  const DOC_LANG = {uz: "O'zbek (lotin)", 'uz-yangi': 'Özbek (yangi alifbo)', ru: 'Русский', en: 'English'};
  const SOURCES = [
    {key: 'ai', label: '✨ AI o‘zi yozadi', note: 'Faqat mavzu bo‘yicha'},
    {key: 'text', label: '📝 Matn yozaman', note: 'O‘z fikr yoki konspektingiz'},
    {key: 'file', label: '📎 Fayl yuklayman', note: 'PDF, DOCX yoki PPTX'},
    {key: 'url', label: '🔗 Sayt havolasi', note: 'Maqola yoki sahifa'},
  ];
  // Taqdimot turi (ichki kalit — matn hajmi): infografik ("kam") yoki zamonaviy ("kop"). Infografikda uslub so'ralmaydi.
  const VOLUMES = [
    {key: 'kam', label: '🎨 Infografik — yangi', short: 'Infografik', note: 'Rasm, diagramma va infografikaga boy, har slayd o‘z dizaynida'},
    {key: 'kop', label: '📝 Zamonaviy', short: 'Zamonaviy', note: 'Fikr batafsil ochiladi, 5 xil uslubdan tanlaysiz'},
  ];
  // Taqdimot turi (botdagi bilan bir xil): Infografik va Zamonaviy — zamonaviy taqdimot (matn hajmi bilan),
  // Klassik — tayyor shablonlar (simple_presentation), 3D — hali saytda yo'q.
  const PTYPES = [
    {key: 'info', label: '🎨 Infografik', note: 'Rasm, diagramma va infografikaga boy, har slayd o‘z dizaynida', img: '/static/type-info.webp'},
    {key: 'modern', label: '📝 Zamonaviy', note: 'Fikr batafsil ochiladi, 5 xil uslubdan tanlaysiz', img: '/static/type-modern.webp'},
    {key: 'classic', label: '📄 Klassik', note: 'Tayyor chiroyli shablonlar, ikonka va reja slaydi', img: '/static/type-classic.webp'},
    {key: '3d', label: '🧊 3D taqdimot', note: 'Haqiqiy 3D modellar va harakat', img: '/static/type-3d.webp'},
  ];
  const PHOTO_SRC = [
    {key: 'mix', label: '✨ Aralash', note: 'Avval internetdan, topilmaganini AI chizadi (tavsiya)'},
    {key: 'web', label: '🌐 Internetdan', note: 'Haqiqiy fotosuratlar'},
    {key: 'ai', label: '🎨 AI chizadi', note: 'Har slaydga mos rasm'},
  ];
  const PREF_EXAMPLES = ['Investorlar uchun ishonchli', 'Ko‘proq vizual', 'Qisqa va ta’sirli', 'Talabalar uchun sodda tilda', 'Raqam va faktlar ko‘proq'];
  // Namunalar sayt tilida ko'rinadi; AI ga esa fayl (taqdimot) tilidagi varianti ketadi — arzon modellar ham
  // taqdimotni to'g'ri tilda yozsin. Mijozning o'z yozgani o'zgarmaydi, faqat namuna iboralari almashtiriladi.
  const deckLang = () => S.lang || S.suggest.language || 'uz';
  function prefsForAi(text) {
    const target = ((catalog && catalog.pref_examples) || {})[deckLang()];
    if (!target) return text;
    PREF_EXAMPLES.forEach((uz, i) => {
      if (!target[i]) return;
      [E.tr(uz), uz].forEach((shown) => { if (shown && shown !== target[i]) text = text.split(shown).join(target[i]); });
    });
    return text;
  }

  let catalog = null, me = null, timer = null, seq = 0, pollTimer = null, forge = null;
  const S = {kind: 'premium_presentation', topic: '', lang: '', src: {kind: 'ai', text: '', label: '', words: 0},
    style: 'toza', volume: 'kam', count: 10, author: '', prefs: '', size: '', extras: [], pstyle: 'murakkab', trial: false,
    univ: '', fac: '', grp: '', theme: '', photos: 'mix', template: '', plan: false, icons: true, anim: false, thanks: '',
    models: [],                       // 3D: mijoz o'zi tanlagan modellar [{id, name}] — reja shular atrofida tuziladi
    style3d: '', vol3d: 'orta',       // 3D: dizayn uslubi ('' — avtomatik) va matn hajmi (kam / orta / kop)
    suggest: {language: '', theme: null}};

  const kindOf = (k) => catalog && catalog.kinds.find((x) => x.key === k);
  const opt = () => (kindOf(S.kind) || {}).options || {};
  const premium = () => opt().form === 'presentation';
  const classic = () => S.kind === 'simple_presentation';
  const threeD = () => S.kind === 'presentation_3d';
  const deckKind = () => premium() || classic() || threeD();
  const ptype = () => (classic() ? 'classic' : threeD() ? '3d' : S.volume === 'kam' ? 'info' : 'modern');
  // Bepul sinov taqdimoti: har akkauntga bir marta (kirmagan mehmonga ham taklif qilinadi — kirgach tekshiriladi).
  const canTrial = () => premium() && !!(catalog && catalog.free_trial) && (!me || me.free_trial);
  const trialOn = () => S.trial && canTrial();
  const trialSlides = () => ((catalog && catalog.free_trial) || {}).slides || 5;
  const trunc = (t, n) => (t.length > n ? t.slice(0, n - 1) + '…' : t);
  const spin = '<span class="spin" style="width:16px;height:16px;border-width:2px;border-top-color:#fff;border-color:rgba(255,255,255,.4)"></span>';

  // ───────────────────────────────────────────── ish turlari
  function chips() {
    const bot = (catalog && catalog.bot) || 'Edufayl_bot';
    $('kind-chips').innerHTML = catalog.kinds.filter((k) => k.key !== 'simple_presentation' && k.key !== 'presentation_3d').map((k) =>
      `<button type="button" class="chip${chipOn(k.key) ? ' on' : ''}" data-kind="${E.esc(k.key)}">${E.esc(SHORT[k.key] || k.label)}</button>`).join('') +
      ['Loyiha ishi', 'Kitob tarjimasi'].map((t) => `<a class="chip soon" data-bot target="_blank" rel="noopener" href="https://t.me/${E.esc(bot)}">${t} <small>botda</small></a>`).join('');
  }
  // Klassik ham «Taqdimot» chipi ostida turadi.
  const chipOn = (k) => k === S.kind || (k === 'premium_presentation' && (S.kind === 'simple_presentation' || S.kind === 'presentation_3d'));
  function types() {
    const box = $('ptypes'); if (!box) return;
    if (!deckKind()) { box.innerHTML = ''; return; }
    const on = ptype();
    box.innerHTML = `<div class="pt-lab">Taqdimot turini tanlang</div><div class="pt-grid">${PTYPES.map((t) =>
      `<button type="button" class="ptype${t.key === on ? ' on' : ''}${t.soon ? ' soon' : ''}" data-t="${t.key}"${t.soon ? ' aria-disabled="true"' : ''}>
        <img src="${t.img}" alt="" loading="lazy" width="640" height="363"><b>${E.esc(t.label)}</b><small>${E.esc(t.note)}</small>${t.soon ? '<span class="pt-soon">Tez orada</span>' : ''}</button>`).join('')}</div>`;
  }
  function pickType(t) {
    if (t === '3d') { if (!kindOf('presentation_3d')) return; pickKind('presentation_3d'); }
    else if (t === 'classic') pickKind('simple_presentation');
    else {
      if (classic() || threeD()) pickKind('premium_presentation');
      S.volume = t === 'info' ? 'kam' : 'kop';
      if (t === 'info') S.trial = false;
    }
    types();
    if (isOpen()) render();
    save();
  }
  function pickKind(key, keep) {
    if (!kindOf(key)) return;
    const changed = S.kind !== key;
    S.kind = key;
    const o = opt();
    if (changed || !keep || !(o.sizes || []).some((z) => z.key === S.size)) {
      // Oldindan tanlangan hajm: tur o'zi belgilagan («default_size», masalan 3D — 8 slayd), aks holda birinchisi.
      const def = (o.sizes || []).find((z) => z.key === o.default_size);
      S.size = (def && def.key) || (o.sizes && o.sizes[0] && o.sizes[0].key) || '';
      if (changed || !keep) S.extras = [];
    }
    if (o.languages && !premium() && S.lang && !o.languages.some((l) => (l.key || l) === S.lang)) S.lang = '';
    document.querySelectorAll('#kind-chips [data-kind]').forEach((b) => b.classList.toggle('on', chipOn(b.dataset.kind)));
    $('topic').placeholder = TOPIC_HINT[key] || TOPIC_HINT.premium_presentation;   // tarjimani i18n.js o'zi qo'yadi
    types();
    if (isOpen()) render();
  }

  // ───────────────────────────────────────────── oynani kattalashtirish
  const hero = () => document.querySelector('.hero');
  const isOpen = () => hero().classList.contains('studio-on');
  function open() {
    if (!catalog) return;
    if (!isOpen()) { hero().classList.add('studio-on'); render(); }
  }

  function section(title, hint, body, id) {
    return `<section class="st-sec"${id ? ` id="${id}"` : ''}><div class="st-lab">${title}${hint ? ` <span class="hint-i">${hint}</span>` : ''}</div>${body}</section>`;
  }
  const chipRow = (id, items, on) => `<div class="st-chips" id="${id}">${items.map((x) =>
    `<button type="button" class="chip${x.key === on ? ' on' : ''}" data-v="${E.esc(x.key)}">${E.esc(x.label)}${x.small ? ` <small>${E.esc(x.small)}</small>` : ''}</button>`).join('')}</div>`;

  function render() {
    const o = opt();
    let html = '';
    if (premium()) {
      const range = catalog.premium_range || {min: 5, max: 30, popular: [10, 15, 20]};
      if (canTrial()) {
        html += trialOn()
          ? `<div class="trial on" id="trial"><div class="tx"><b>🎁 Imtiyoz yoqildi</b><span>${trialSlides()} slaydli taqdimot bepul. Rasmlar qo‘yilmaydi, slaydlar sonini o‘zgartirib bo‘lmaydi. Keyin slaydni AI ga qayta yozdirish alohida pullik.</span></div><button type="button" class="link" id="trial-off">Bekor qilish</button></div>`
          : `<div class="trial" id="trial"><div class="tx"><b>🎁 Bepul sinov taqdimoti</b><span>Har bir foydalanuvchiga bir marta: ${trialSlides()} slaydli taqdimot bepul (rasmsiz).</span></div><button type="button" class="btn sm" id="trial-on">Imtiyozdan foydalanish</button></div>`;
      }
      html += section('Taqdimot tili', '', chipRow('st-lang', [{key: '', label: 'Avto'}].concat(catalog.languages), S.lang) + '<div class="hint" id="auto-note"></div>');
      html += section('Manba', 'AI nimaga tayanadi', `<div class="srcs" id="srcs">${SOURCES.map((x) =>
        `<button type="button" class="src${x.key === S.src.kind ? ' on' : ''}" data-k="${x.key}"><b>${x.label}</b><small>${x.note}</small></button>`).join('')}</div><div id="src-panel"></div>`);
      if (!infoOn()) html += section('Ko‘rinish uslubi', '', `<div class="st-styles" id="styles">${catalog.styles.map((st) =>
        `<button type="button" class="st-sty${st.key === S.style ? ' on' : ''}" data-k="${E.esc(st.key)}"><img src="/static/home-style-${E.esc(st.key)}.webp" alt="" loading="lazy" width="960" height="540"><b>${E.esc(st.label)}</b></button>`).join('')}</div>`);
      if (!trialOn()) {
        html += section('Rang', '(tanlanmasa — mavzuga qarab)', `<div class="st-sw" id="colors"><button type="button" class="chip${S.theme ? '' : ' on'}" data-c="">✨ Avto</button>${(catalog.colors || []).map((c) =>
          `<button type="button" class="sw-b${c.key === S.theme ? ' on' : ''}" data-c="${E.esc(c.key)}" title="${E.esc(c.label)}" aria-label="${E.esc(c.label)}"><i style="background:${E.esc(c.accent)}"></i></button>`).join('')}<span class="sw-name" id="c-name">${E.esc(S.theme ? ((catalog.colors || []).find((c) => c.key === S.theme) || {}).label || '' : '')}</span></div>`);
        html += section('Rasmlar qayerdan olinsin', '', `<div class="srcs" id="photos">${PHOTO_SRC.map((x) =>
          `<button type="button" class="src${x.key === S.photos ? ' on' : ''}" data-k="${x.key}"><b>${x.label}</b><small>${x.note}</small></button>`).join('')}</div>`);
        if (catalog.text_anim) html += section('Yozuvlar animatsiyasi', '', chipRow('st-anim', [{key: '1', label: '✅ Bor'}, {key: '0', label: '❌ Yo‘q'}], S.anim ? '1' : '0') +
          '<div class="hint">ℹ️ Animatsiya PowerPoint’da «Slayd-shou» rejimida ko‘rinadi. Telefon ilovalari va PDF’da sahifalar animatsiyasiz, to‘liq holida chiqadi.</div>');
        if (catalog.thanks) html += section('🎬 «Rahmat» sahifasi', '(oxirgi slayd, tekin)', '<div class="st-thx" id="thx"><span class="spin"></span></div>' +
          '<div class="hint">Taqdimot oxiriga harakatlanadigan va ovoz chiqaradigan personajli «Rahmat» sahifasi qo‘shiladi. U PowerPoint’da «Slayd-shou» rejimida harakatlanadi.</div>');
      }
      html += trialOn() ? section('Slaydlar soni', '', `<div class="st-count locked"><div class="cval"><b id="c-num">${trialSlides()}</b><span>slayd</span></div></div>
        <div class="hint">Bepul sinovda slaydlar soni o‘zgarmaydi. Boshqa son kerak bo‘lsa, imtiyozni bekor qiling.</div>`) : section('Slaydlar soni', '', `<div class="st-count"><button type="button" class="cbtn" id="c-minus" aria-label="Kamaytirish">−</button>
          <div class="cval"><b id="c-num">${S.count}</b><span>slayd</span></div><button type="button" class="cbtn" id="c-plus" aria-label="Ko‘paytirish">+</button>
          <input type="range" id="c-range" min="${range.min}" max="${range.max}" value="${S.count}"></div>
        <div class="st-chips" id="c-pop">${(range.popular || []).map((n) => `<button type="button" class="chip sm${n === S.count ? ' on' : ''}" data-n="${n}">${n}</button>`).join('')}</div>
        <div class="hint">${range.min} dan ${range.max} gacha istalgan son. Muqova va reja slaydi bu songa kirmaydi (kirish va xulosa kiradi).</div>`);
      html += section('Ism-familiya', '(taqdimotning muqovasiga yoziladi)', `<input class="fld" id="author" maxlength="80" placeholder="Ism Familiya" value="${E.esc(S.author)}">`);
      html += section('AI ga taqdimot qanday bo‘lishini tushuntiring', '(ixtiyoriy)', `<textarea class="fld" id="prefs" rows="2" maxlength="1000" placeholder="Auditoriya, maqsad, ohang, misollar yoki alohida talablarni erkin yozing.">${E.esc(S.prefs)}</textarea>
        <div class="st-chips" id="pref-ex">${PREF_EXAMPLES.map((t) => `<button type="button" class="chip sm" data-t="${E.esc(t)}">+ ${E.esc(t)}</button>`).join('')}</div>`);
    } else if (threeD()) {
      const langs = (o.languages || ['uz', 'ru', 'en', 'kk']).map((l) => ({key: l, label: ({uz: "O'zbek", ru: 'Русский', en: 'English', kk: 'Қазақша'})[l] || l}));
      if (!S.lang || !langs.some((l) => l.key === S.lang)) S.lang = langs[0].key;
      html += `<div class="note" style="margin:4px 0 6px">🧊 Har slaydda haqiqiy 3D model: aylanadi va harakatlanadi. Mavzu tana tuzilishiga oid bo‘lsa — 3D Anatomiya, boshqa mavzularda — katalogdagi 3D modellar. Mavzu yozilishi bilan 3D ga mosligi bepul tekshiriladi — pul faqat mos mavzuda yechiladi.</div>`;
      html += '<div class="c3d" id="c3d" aria-live="polite"></div>';
      if ((o.examples || []).length) html += section('3D bilan yaxshi chiqadigan mavzular', '(bosing — mavzu maydoniga tushadi)',
        `<div class="st-chips ex3d" id="ex3d">${o.examples.map((t) => `<button type="button" class="chip sm" data-t="${E.esc(t)}">${E.esc(t)}</button>`).join('')}</div>`);
      html += section('Slaydlar soni', '', chipRow('st-size', o.sizes.map((z) => ({key: z.key, label: z.label, small: E.fmt(z.price)})), S.size));
      html += section('Til', '', chipRow('st-lang', langs, S.lang));
      html += section('Matn hajmi', '', chipRow('st-3dvol', (o.volumes || []).map((v) => ({key: v.key, label: v.label, small: v.note})), S.vol3d));
      const th3 = o.themes || [];
      if (S.style3d && !th3.some((t) => t.key === S.style3d)) S.style3d = '';
      html += section('Dizayn', `<span id="t3-name">${E.esc(S.style3d ? (th3.find((t) => t.key === S.style3d) || {}).label || '' : 'Avtomatik')}</span>`,
        `<div class="st-tpls st-3dth" id="t3d"><button type="button" class="st-tpl st-3dauto${S.style3d ? '' : ' on'}" data-k="" title="Avtomatik"><span>✨<b>Avtomatik</b></span></button>${th3.map((t) =>
          `<button type="button" class="st-tpl${t.key === S.style3d ? ' on' : ''}" data-k="${E.esc(t.key)}" title="${E.esc(t.label)}"><img src="${E.esc(t.img)}" alt="" loading="lazy"><small>${E.esc(t.label)}</small></button>`).join('')}</div>`);
      html += section('Ism-familiya', '(taqdimotning muqovasiga yoziladi)', `<input class="fld" id="author" maxlength="80" placeholder="Ism Familiya" value="${E.esc(S.author)}">`);
      html += section('AI ga taqdimot qanday bo‘lishini tushuntiring', '(ixtiyoriy)', `<textarea class="fld" id="prefs" rows="2" maxlength="1000" placeholder="Auditoriya, maqsad, ohang, misollar yoki alohida talablarni erkin yozing.">${E.esc(S.prefs)}</textarea>`);
    } else if (classic()) {
      const langs = (o.languages || ['uz', 'ru', 'en']).map((l) => ({key: l.key || l, label: l.label || DOC_LANG[l] || l}));
      if (!S.lang || !langs.some((l) => l.key === S.lang)) S.lang = langs[0].key;
      const tpls = catalog.templates || [];
      if (!tpls.some((t) => t.id === S.template)) S.template = (tpls[0] || {}).id || '';
      html += section('Shablon', '(orqa fon va bezak)', `<div class="st-tpls" id="tpls">${tpls.map((t) =>
        `<button type="button" class="st-tpl${t.id === S.template ? ' on' : ''}" data-k="${E.esc(t.id)}" title="${E.esc(t.name)}"><img src="${E.esc(t.url)}" alt="" loading="lazy"></button>`).join('')}</div>`);
      html += section('Slaydlar soni', '', chipRow('st-size', o.sizes.map((z) => ({key: z.key, label: z.label, small: E.fmt(z.price)})), S.size));
      html += section('Til', '', chipRow('st-lang', langs, S.lang));
      html += `<div class="st-two">${section('Reja slaydi', '(2-slaydda reja)', chipRow('st-plan', [{key: '1', label: 'Ha'}, {key: '0', label: 'Yo‘q'}], S.plan ? '1' : '0'))}${
        section('Ikonkalar', '(slaydlarga mos belgi)', chipRow('st-icons', [{key: '1', label: 'Ha'}, {key: '0', label: 'Yo‘q'}], S.icons ? '1' : '0'))}</div>`;
      html += section('Ism-familiya', '(taqdimotning muqovasiga yoziladi)', `<input class="fld" id="author" maxlength="80" placeholder="Ism Familiya" value="${E.esc(S.author)}">`);
      html += section('AI ga taqdimot qanday bo‘lishini tushuntiring', '(ixtiyoriy)', `<textarea class="fld" id="prefs" rows="2" maxlength="1000" placeholder="Auditoriya, maqsad, ohang, misollar yoki alohida talablarni erkin yozing.">${E.esc(S.prefs)}</textarea>`);
    } else {
      const langs = (o.languages || ['uz', 'ru', 'en']).map((l) => ({key: l.key || l, label: l.label || DOC_LANG[l] || l}));
      if (!S.lang || !langs.some((l) => l.key === S.lang)) S.lang = langs[0].key;
      html += section('Til', '', chipRow('st-lang', langs, S.lang));
      if (o.form === 'thesis') {
        html += section('Muallif ismi', '', `<input class="fld" id="author" maxlength="80" placeholder="Ism Familiya" value="${E.esc(S.author)}">`);
        html += section('Universitet', '', `<input class="fld" id="univ" maxlength="120" value="${E.esc(S.univ)}">`);
        html += `<div class="st-two">${section('Fakultet', '(ixtiyoriy)', `<input class="fld" id="fac" maxlength="120" value="${E.esc(S.fac)}">`)}${section('Guruh', '(ixtiyoriy)', `<input class="fld" id="grp" maxlength="40" value="${E.esc(S.grp)}">`)}</div>`;
      } else {
        html += section('Hajmi', '', chipRow('st-size', o.sizes.map((z) => ({key: z.key, label: z.label, small: E.fmt(z.price)})), S.size));
        if (o.plan_styles) html += section('Reja usuli', '', chipRow('st-pstyle', o.plan_styles, S.pstyle));
        if (o.extras && o.extras.length) {
          html += section("Qo'shimchalar", '', `<div class="st-chips" id="extras">${o.extras.map((x) =>
            `<button type="button" class="chip${S.extras.includes(x.key) ? ' on' : ''}" data-x="${E.esc(x.key)}">${E.esc(x.label)}${x.price ? ` <small>+${E.fmt(x.price)}</small>` : ''}</button>`).join('')}</div>`);
        }
        html += section('Muallif ismi', '(muqovaga yoziladi)', `<input class="fld" id="author" maxlength="80" placeholder="Ism Familiya" value="${E.esc(S.author)}">`);
      }
    }
    const k = kindOf(S.kind);
    $('studio').innerHTML = `<div class="st-main">${html}</div>
      <aside class="st-side">
        ${premium() ? '<div class="pv" id="pv"></div><div class="hint" id="pv-note"></div>' : ''}
        ${classic() ? '<div class="pv tplv" id="tplv"></div><div class="hint">Klassik · tayyor shablon</div>' : ''}
        ${threeD() ? '<div class="pv tplv"><img src="/static/type-3d.webp" alt=""></div>' : ''}
        <div class="st-sum" id="sum"></div>
        ${threeD() ? E.warn3d() : ''}
        <div class="st-go"><div class="st-total"><span>Narx</span><b id="s-price"></b></div>
          <button class="btn block" id="go" type="submit">${trialOn() ? 'Bepul yaratish' : 'Yaratish'}</button></div>
        <div id="s-note"></div>
        <p class="hint st-eta">${`Taxminan ${o.eta_minutes || 3} daqiqa. Tayyor fayl Telegramga ham yuboriladi.`}</p>
      </aside>`;
    bind();
    if (premium()) { srcPanel(); autoNotes(); preview(); }
    if (classic()) tplPreview();
    if ($('thx')) loadThanks();
    summary();
    if (threeD()) check3d();
  }

  // ───────────────────────────────────────────── 3D: mavzu mosligi — to'lovdan OLDIN, bepul
  // Mavzu yozilganda (biroz kutib) server tekshiradi; natija serverda bir soat turadi va buyurtma aynan shu qaror
  // bilan bajariladi. Mos bo'lmasa — mijoz pul to'lamasdan biladi va bir bosishda boshqa turga o'tadi.
  const C3 = {key: '', state: '', res: null, seq: 0, promise: null, err: ''};
  let c3timer = null;
  const c3key = () => S.topic.trim().toLowerCase().replace(/\s+/g, ' ') + '|' + (S.lang || '');
  function check3d(now) {
    clearTimeout(c3timer);
    if (!threeD()) return Promise.resolve(null);
    const topic = S.topic.trim();
    if (topic.length < 3) { C3.key = ''; C3.state = ''; paint3d(); return Promise.resolve(null); }
    const key = c3key();
    if (C3.key === key && C3.state && C3.state !== 'err') {
      paint3d();
      return C3.state === 'busy' ? C3.promise : Promise.resolve(C3.res);
    }
    const run = () => {
      const my = ++C3.seq;
      C3.key = key; C3.state = 'busy'; paint3d();
      C3.promise = E.api('/3d/check', {json: {topic, language: S.lang}}).then((r) => {
        if (my !== C3.seq) return null;
        C3.res = r.result; C3.state = !r.result.ok ? 'no' : r.result.sure ? 'ok' : 'unsure';
        paint3d(); return C3.res;
      }).catch((e) => {
        if (my !== C3.seq) return null;
        C3.state = 'err'; C3.err = e.message || ''; paint3d(); return null;
      });
      return C3.promise;
    };
    if (now) return run();
    if (C3.key !== key) { C3.key = ''; C3.state = ''; paint3d(); }     // eski natija yangi mavzuga tegishli emas
    c3timer = setTimeout(run, 900);
    return Promise.resolve(null);
  }
  function paint3d() {
    const box = $('c3d'); if (!box) return;
    const r = C3.res || {};
    if (C3.state === 'busy') box.innerHTML = '<div class="c3d-st busy"><span class="spin"></span><span>Mavzu 3D ga mosligi tekshirilmoqda… (bepul, pul yechilmaydi)</span></div>';
    else if (C3.state === 'ok') {
      const what = r.mode === 'anatomy' ? 'Mavzu 3D Anatomiya bilan yaratiladi' : 'Bu mavzu uchun 3D modellar bor';
      box.innerHTML = `<div class="c3d-st ok"><b>✅ ${what}</b>${(r.names || []).length ? `<span>Masalan: ${E.esc(r.names.join(', '))}</span>` : ''}
        ${(r.previews || []).length ? `<div class="c3d-pv">${r.previews.map((id) => `<img src="/api/v1/3d/model/${encodeURIComponent(id)}.jpg" alt="" loading="lazy">`).join('')}</div>` : ''}</div>`;
    } else if (C3.state === 'no') {
      box.innerHTML = `<div class="c3d-st no"><b>⚠️ Bu mavzu uchun mos 3D topilmadi</b><span>Pul yechilmaydi. Shu mavzuni boshqa turda yarating yoki 3D ga mos mavzu yozing.</span>
        <div class="c3d-act"><button type="button" class="btn sm" data-a="modern">📝 Zamonaviy bilan yaratish</button><button type="button" class="btn sm out" data-a="info">🎨 Infografik bilan</button><button type="button" class="btn sm ghost" data-a="topic">Boshqa mavzu yozish</button></div></div>`;
    } else if (C3.state === 'unsure') box.innerHTML = `<div class="c3d-st"><span>ℹ️ ${E.esc(r.message || '')}</span></div>`;
    else box.innerHTML = '';
    if (C3.state && C3.state !== 'busy' && r.mode !== 'anatomy') box.insertAdjacentHTML('beforeend', pickBlock());
    box.onclick = (e) => {
      const b = e.target.closest('[data-a]'); if (!b) return;
      if (b.dataset.a === 'pick') return openPicker(b.dataset.fan || '');
      if (b.dataset.a === 'auto') { S.models = []; paint3d(); summary(); save(); return; }
      switch3d(b.dataset.a);
    };
  }
  // «🧩 Modellarni o'zim tanlayman»: tanlangan bo'lsa — kichik rasmlar qatori, bo'lmasa — fan bo'yicha tugma.
  function pickBlock() {
    const r = C3.res || {}, fan = (r.fans || [])[0];
    if (S.models.length) {
      return `<div class="c3d-pick on"><b>🧩 Siz tanlagan ${S.models.length} ta model</b>
        <span>Reja aynan shu modellar atrofida tuziladi: har varaq o‘z modeli haqida.</span>
        <div class="c3d-pv">${S.models.map((m) => `<img src="/api/v1/3d/model/${encodeURIComponent(m.id)}.jpg" alt="${E.esc(m.name)}" title="${E.esc(m.name)}" loading="lazy">`).join('')}</div>
        <div class="c3d-act"><button type="button" class="btn sm" data-a="pick">✏️ O‘zgartirish</button><button type="button" class="btn sm ghost" data-a="auto">↺ Avtomatik tanlovga qaytish</button></div></div>`;
    }
    const label = fan ? `${E.esc(fan.label)} modellarini o‘zim tanlayman` : '3D modellarni o‘zim tanlayman';
    const hint = C3.state === 'no' ? 'Katalogdan mavzuga mos modellarni o‘zingiz topsangiz, taqdimot shular bilan yaratiladi.'
      : 'Mos modellarni hammasini ko‘rib, o‘zingiz tanlang — reja tanlovingizga qarab tuziladi.';
    return `<div class="c3d-pick"><button type="button" class="btn sm out" data-a="pick" data-fan="${E.esc(fan ? fan.key : '')}">🧩 ${label}</button><span>${hint}</span></div>`;
  }

  // ───────────────────────────────────────────── 3D modellarni qo'lda tanlash oynasi
  function openPicker(fan) {
    const r = C3.res || {};
    const P = {fan, kat: '', q: '', items: [], next: 0, busy: false, seq: 0, fans: [], topicFans: [], max: 12, min: 2,
      all: false, sel: new Map(S.models.map((m) => [m.id, m]))};
    const modal = document.createElement('div');
    modal.className = 'modal mp';
    modal.innerHTML = `<div class="mp-box" role="dialog" aria-modal="true" aria-label="3D modellarni tanlash">
      <div class="mp-head"><div><b>3D modellarni tanlang</b><span>${E.esc(S.topic.trim())}</span></div><button type="button" class="mp-x" data-m="x" aria-label="Yopish">✕</button></div>
      <input class="fld mp-q" type="search" placeholder="Model qidirish: masalan, yurak, molekula, piramida" maxlength="80">
      <div class="mp-fans"></div><div class="mp-kats"></div>
      <div class="mp-scroll"><div class="mp-grid"></div><div class="mp-more"></div></div>
      <div class="mp-foot"><div class="mp-cnt"></div><div class="mp-btns"><button type="button" class="btn sm ghost" data-m="clear">Tozalash</button><button type="button" class="btn sm" data-m="done">Tayyor</button></div></div>
    </div>`;
    document.body.appendChild(modal);
    document.body.classList.add('noscroll');
    const q = (sel) => modal.querySelector(sel);
    const grid = q('.mp-grid'), more = q('.mp-more'), scroller = q('.mp-scroll');
    const close = () => { obs.disconnect(); modal.remove(); document.body.classList.remove('noscroll'); document.removeEventListener('keydown', onKey); };
    const onKey = (e) => { if (e.key === 'Escape') { if (q('.mp-lb')) q('.mp-lb').remove(); else close(); } };
    document.addEventListener('keydown', onKey);
    const count = () => {
      q('.mp-cnt').innerHTML = `<b>Tanlandi: ${P.sel.size}</b> / ${P.max}${P.sel.size && P.sel.size < P.min ? ` <span>· kamida ${P.min} ta</span>` : ''}`;
    };
    const fanChips = () => {
      const top = P.topicFans.map((k) => P.fans.find((f) => f.key === k)).filter(Boolean);
      const shown = P.all || !top.length ? P.fans : top;
      q('.mp-fans').innerHTML = (P.all || !top.length ? `<button type="button" class="chip sm${P.fan ? '' : ' on'}" data-fan="">Hammasi</button>` : '') +
        shown.map((f) => `<button type="button" class="chip sm${f.key === P.fan ? ' on' : ''}" data-fan="${E.esc(f.key)}">${E.esc(f.label)} <small>${f.count}</small></button>`).join('') +
        (top.length && !P.all ? '<button type="button" class="chip sm mp-other" data-m="all">🔎 Boshqa fanlar modellarini ko‘rish</button>' : '');
    };
    const katChips = (kats) => {
      q('.mp-kats').innerHTML = kats.length > 1 ? `<button type="button" class="chip sm${P.kat ? '' : ' on'}" data-kat="">Barcha bo‘limlar</button>` +
        kats.map((k) => `<button type="button" class="chip sm${k.key === P.kat ? ' on' : ''}" data-kat="${E.esc(k.key)}">${E.esc(k.key)} <small>${k.count}</small></button>`).join('') : '';
    };
    const cardHtml = (m) => `<button type="button" class="mp-card${P.sel.has(m.id) ? ' on' : ''}" data-id="${E.esc(m.id)}" data-name="${E.esc(m.name)}">
        <img src="/api/v1/3d/model/${encodeURIComponent(m.id)}.jpg" alt="" loading="lazy"><i class="mp-ck">✓</i>${m.mos ? '<i class="mp-mos">Mavzuga mos</i>' : ''}
        <span class="mp-zoom" data-z="1" title="Kattalashtirish">🔍</span><b>${E.esc(m.name)}</b></button>`;
    async function load(reset) {
      if (P.busy && !reset) return;
      if (!reset && P.next === null) return;
      const my = ++P.seq;
      if (reset) { P.next = 0; grid.innerHTML = ''; scroller.scrollTop = 0; }
      P.busy = true; more.innerHTML = '<span class="spin"></span>';
      const qs = new URLSearchParams({topic: S.topic.trim(), language: S.lang || '', fan: P.fan, kat: P.kat, q: P.q, offset: String(P.next || 0)});
      if (P.first === undefined) qs.set('ids', (S.models.length ? S.models.map((m) => m.id) : (r.pick || [])).join(','));
      let d;
      try { d = await E.api('/3d/models?' + qs.toString()); } catch (e) {
        if (my === P.seq) { P.busy = false; more.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; }
        return;
      }
      if (my !== P.seq) return;
      P.busy = false;
      if (P.first === undefined) {
        P.first = true; P.fans = d.fans || []; P.topicFans = d.topic_fans || []; P.max = d.max || 12; P.min = d.min || 2;
        if (!S.models.length) (d.chosen || []).forEach((m) => P.sel.set(m.id, {id: m.id, name: m.name}));
        if (P.fan && !P.fans.some((f) => f.key === P.fan)) P.fan = '';
        if (!P.fan && P.topicFans.length) { P.fan = P.topicFans[0]; fanChips(); count(); return load(true); }
        fanChips(); count();
      }
      if (reset || !P.next) katChips(d.kats || []);
      grid.insertAdjacentHTML('beforeend', (d.items || []).map(cardHtml).join(''));
      P.next = d.next;
      more.innerHTML = !d.total ? `<div class="mp-empty">Hech narsa topilmadi.${P.fan || P.kat ? ' <button type="button" class="btn sm out" data-m="everywhere">Barcha fanlardan qidirish</button>' : ''}</div>`
        : d.next === null ? `<div class="mp-end">Hammasi ko‘rsatildi: ${d.total} ta model</div>` : '';
    }
    const obs = new IntersectionObserver((en) => { if (en.some((x) => x.isIntersecting)) load(false); }, {root: scroller, rootMargin: '600px'});
    obs.observe(more);
    let qt = null;
    q('.mp-q').oninput = (e) => { clearTimeout(qt); qt = setTimeout(() => { P.q = e.target.value.trim(); P.kat = ''; load(true); }, 350); };
    modal.addEventListener('click', (e) => {
      if (e.target === modal) return close();
      const lb = e.target.closest('.mp-lb'); if (lb) { lb.remove(); return; }
      const f = e.target.closest('[data-fan]');
      if (f) { P.fan = f.dataset.fan; P.kat = ''; fanChips(); return load(true); }
      const k = e.target.closest('[data-kat]');
      if (k) { P.kat = k.dataset.kat; q('.mp-kats').querySelectorAll('[data-kat]').forEach((x) => x.classList.toggle('on', x === k)); return load(true); }
      const c = e.target.closest('.mp-card');
      if (c && e.target.closest('[data-z]')) {
        modal.querySelector('.mp-box').insertAdjacentHTML('beforeend', `<div class="mp-lb"><img src="/api/v1/3d/model/${encodeURIComponent(c.dataset.id)}.jpg" alt=""><b>${E.esc(c.dataset.name)}</b><span>Bosing — yopiladi</span></div>`);
        return;
      }
      if (c) {
        const id = c.dataset.id;
        if (P.sel.has(id)) P.sel.delete(id);
        else if (P.sel.size >= P.max) { E.toast(`Ko‘pi bilan ${P.max} ta model tanlash mumkin`); return; }
        else P.sel.set(id, {id, name: c.dataset.name});
        c.classList.toggle('on', P.sel.has(id)); count(); return;
      }
      const m = e.target.closest('[data-m]'); if (!m) return;
      if (m.dataset.m === 'x') close();
      else if (m.dataset.m === 'all') { P.all = true; fanChips(); }
      else if (m.dataset.m === 'everywhere') { P.all = true; P.fan = ''; P.kat = ''; fanChips(); load(true); }
      else if (m.dataset.m === 'clear') { P.sel.clear(); grid.querySelectorAll('.mp-card.on').forEach((x) => x.classList.remove('on')); count(); }
      else if (m.dataset.m === 'done') {
        if (P.sel.size === 1) { E.toast(`Kamida ${P.min} ta model tanlang (yoki «Tozalash» — avtomatik tanlov)`); return; }
        S.models = [...P.sel.values()];
        close(); paint3d(); summary(); save();
      }
    });
    load(true);
  }
  // 3D mos kelmadi: bir bosishda shu mavzu bilan boshqa tur yoki yangi mavzu.
  function switch3d(a) {
    if (a === 'topic') {
      S.topic = ''; $('topic').value = ''; C3.key = ''; C3.state = '';
      if (isOpen()) render();
      save(); $('topic').focus(); return;
    }
    pickType(a === 'info' ? 'info' : 'modern');
    document.getElementById('yaratish').scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  let thanksList = null;
  async function loadThanks() {
    const box = $('thx'); if (!box) return;
    if (!thanksList) {
      try { thanksList = (await (await fetch('/api/anim/list?lang=' + (E.lang() === 'kk' ? 'ru' : E.lang()))).json()).items || []; }
      catch (e) { thanksList = []; }
    }
    if (!$('thx')) return;
    if (S.thanks && !thanksList.some((a) => a.key === S.thanks)) S.thanks = '';
    $('thx').innerHTML = `<button type="button" class="thx none${S.thanks ? '' : ' on'}" data-k=""><b>❌ Kerak emas</b></button>` +
      thanksList.map((a) => `<button type="button" class="thx${a.key === S.thanks ? ' on' : ''}" data-k="${E.esc(a.key)}">${a.key === S.thanks
        ? `<video src="${E.esc(a.preview)}" poster="${E.esc(a.poster)}" autoplay muted loop playsinline></video>` : `<img src="${E.esc(a.poster)}" alt="" loading="lazy">`}<b>${E.esc(a.name)}</b></button>`).join('');
    $('thx').onclick = (e) => {
      const b = e.target.closest('.thx'); if (!b) return;
      S.thanks = b.dataset.k; loadThanks(); summary(); save();
    };
  }
  function tplPreview() {
    const box = $('tplv'), t = (catalog.templates || []).find((x) => x.id === S.template);
    if (box) box.innerHTML = t ? `<img src="${E.esc(t.url)}" alt="">` : '';
  }

  // ───────────────────────────────────────────── hodisalar
  function oneOf(id, set) {
    const box = $(id); if (!box) return;
    box.onclick = (e) => {
      const b = e.target.closest('[data-v]'); if (!b) return;
      box.querySelectorAll('[data-v]').forEach((x) => x.classList.toggle('on', x === b));
      set(b.dataset.v); summary();
    };
  }
  function bind() {
    const inp = (id, key, after) => { if ($(id)) $(id).oninput = (e) => { S[key] = e.target.value; if (after) after(); save(); }; };
    inp('author', 'author', () => { if (premium()) preview(); summary(); });
    inp('prefs', 'prefs'); inp('univ', 'univ'); inp('fac', 'fac'); inp('grp', 'grp');
    if ($('trial-on')) $('trial-on').onclick = () => { S.trial = true; S.volume = 'kop'; types(); render(); save(); };
    if ($('trial-off')) $('trial-off').onclick = () => { S.trial = false; render(); save(); };
    oneOf('st-lang', (v) => { S.lang = v; autoNotes(); save(); if (threeD()) check3d(); });
    if ($('ex3d')) $('ex3d').onclick = (e) => {
      const b = e.target.closest('[data-t]'); if (!b) return;
      S.topic = b.textContent.trim() || b.dataset.t; $('topic').value = S.topic; save(); check3d(true);   // sayt tilida
      document.getElementById('yaratish').scrollIntoView({behavior: 'smooth', block: 'start'});
    };
    oneOf('st-size', (v) => { S.size = v; save(); });
    oneOf('st-pstyle', (v) => { S.pstyle = v; save(); });
    if ($('extras')) $('extras').onclick = (e) => {
      const b = e.target.closest('[data-x]'); if (!b) return;
      const k = b.dataset.x;
      S.extras = S.extras.includes(k) ? S.extras.filter((x) => x !== k) : S.extras.concat(k);
      b.classList.toggle('on', S.extras.includes(k)); summary(); save();
    };
    if ($('srcs')) $('srcs').onclick = (e) => {
      const b = e.target.closest('.src'); if (!b || b.dataset.k === S.src.kind) return;
      S.src = {kind: b.dataset.k, text: '', label: '', words: 0};
      document.querySelectorAll('#srcs .src').forEach((x) => x.classList.toggle('on', x === b));
      srcPanel(); summary();
    };
    if ($('styles')) $('styles').onclick = (e) => {
      const b = e.target.closest('.st-sty'); if (!b) return; S.style = b.dataset.k;
      document.querySelectorAll('#styles .st-sty').forEach((x) => x.classList.toggle('on', x === b)); preview(); summary(); save();
    };
    if ($('colors')) $('colors').onclick = (e) => {
      const b = e.target.closest('[data-c]'); if (!b) return; S.theme = b.dataset.c;
      document.querySelectorAll('#colors [data-c]').forEach((x) => x.classList.toggle('on', x === b));
      const c = (catalog.colors || []).find((x) => x.key === S.theme);
      $('c-name').textContent = c ? E.tr(c.label) : '';
      preview(); summary(); save();
    };
    if ($('photos')) $('photos').onclick = (e) => {
      const b = e.target.closest('.src'); if (!b) return; S.photos = b.dataset.k;
      document.querySelectorAll('#photos .src').forEach((x) => x.classList.toggle('on', x === b)); summary(); save();
    };
    if ($('tpls')) $('tpls').onclick = (e) => {
      const b = e.target.closest('.st-tpl'); if (!b) return; S.template = b.dataset.k;
      document.querySelectorAll('#tpls .st-tpl').forEach((x) => x.classList.toggle('on', x === b)); tplPreview(); summary(); save();
    };
    oneOf('st-plan', (v) => { S.plan = v === '1'; save(); });
    oneOf('st-3dvol', (v) => { S.vol3d = v; save(); });
    if ($('t3d')) $('t3d').onclick = (e) => {
      const b = e.target.closest('.st-tpl'); if (!b) return; S.style3d = b.dataset.k;
      document.querySelectorAll('#t3d .st-tpl').forEach((x) => x.classList.toggle('on', x === b));
      $('t3-name').textContent = S.style3d ? b.title : 'Avtomatik'; save();
    };
    oneOf('st-anim', (v) => { S.anim = v === '1'; save(); });
    oneOf('st-icons', (v) => { S.icons = v === '1'; save(); });
    if ($('c-minus')) {
      $('c-minus').onclick = () => setCount(S.count - 1);
      $('c-plus').onclick = () => setCount(S.count + 1);
      $('c-range').oninput = (e) => setCount(parseInt(e.target.value, 10));
      $('c-pop').onclick = (e) => { const b = e.target.closest('[data-n]'); if (b) setCount(parseInt(b.dataset.n, 10)); };
    }
    if ($('pref-ex')) $('pref-ex').onclick = (e) => {
      const b = e.target.closest('[data-t]'); if (!b) return;
      const area = $('prefs');
      area.value = (area.value.trim() ? area.value.trim().replace(/[.;,]?$/, '; ') : '') + E.tr(b.dataset.t);
      S.prefs = area.value; save();
    };
  }
  function setCount(n) {
    const range = catalog.premium_range || {min: 5, max: 30};
    S.count = Math.max(range.min, Math.min(range.max, n || range.min));
    $('c-num').textContent = S.count; $('c-range').value = S.count;
    document.querySelectorAll('#c-pop .chip').forEach((c) => c.classList.toggle('on', parseInt(c.dataset.n, 10) === S.count));
    summary(); save();
  }

  // ───────────────────────────────────────────── taqdimot: tavsiya, ko'rinish, manba
  const langLabel = (k) => ((catalog.languages.find((l) => l.key === k)) || {}).label || k;
  const themeOf = (k) => catalog.themes.find((t) => t.key === k);
  const activeTheme = () => themeOf(S.theme) || themeOf((S.suggest.theme || {}).key) || catalog.themes[0];
  const volumeOf = (k) => VOLUMES.find((x) => x.key === k) || VOLUMES[1];
  // Infografik tur: uslub so'ralmaydi (dizayner o'zi tanlaydi), so'rovga "toza" yuboriladi.
  const infoOn = () => !trialOn() && S.volume === 'kam';

  function suggest() {
    clearTimeout(timer);
    const topic = S.topic.trim();
    if (topic.length < 3) { S.suggest = {language: '', theme: null}; autoNotes(); return; }
    timer = setTimeout(async () => {
      const my = ++seq;
      try {
        const r = await E.api('/suggest', {json: {topic}});
        if (my !== seq) return;
        S.suggest = {language: r.language, theme: r.theme};
      } catch (e) { return; }
      autoNotes(); preview(); summary();
    }, 450);
  }
  function autoNotes() {
    const n = $('auto-note'); if (!n) return;
    n.textContent = !S.lang && S.suggest.language ? `Mavzuga qarab aniqlandi: ${langLabel(S.suggest.language)}. Kerak bo‘lsa, yuqoridan o‘zgartiring.` : '';
  }
  function preview() {
    const pv = $('pv'); if (!pv) return;
    const title = trunc(S.topic.trim() || 'Taqdimot mavzusi shu yerda', 70), by = S.author.trim();
    const th = activeTheme() || {background: '#fff', accent: '#2457FF', heading: '#0C1226', label: ''};
    let bg = th.background, ink = th.heading, extra = '', font = '';
    if (S.style === 'qorongu') { bg = '#111827'; ink = '#fff'; }
    if (S.style === 'jurnal') font = "font-family:Georgia,'Times New Roman',serif;";
    if (S.style === 'blok') extra = `<div class="pvblock" style="background:${th.accent}"></div>`;
    if (S.style === 'kontur') extra = `<div class="pvframe" style="border-color:${th.heading}"></div>`;
    pv.style.cssText = `background:${bg};${font}`;
    const white = S.style === 'blok';
    pv.innerHTML = `${extra}<div class="pvbar" style="background:${th.accent}"></div>
      <div class="pvt" style="color:${white ? '#fff' : ink}">${E.esc(title)}${by ? `<small style="color:${white ? '#fff' : th.accent}">${E.esc(by)}</small>` : ''}</div>`;
    const st = catalog.styles.find((x) => x.key === S.style);
    $('pv-note').textContent = infoOn() ? 'Infografik · dizaynni tizim tanlaydi' : `${st ? st.label : ''} uslubi · ${volumeOf(S.volume).short}`;
    autoNotes();
  }

  function srcPanel() {
    const box = $('src-panel'), k = S.src.kind;
    if (!box) return;
    if (k === 'ai') { box.innerHTML = '<div class="hint">Manba bersangiz, taqdimot aynan shu matnga tayanadi. Bermasangiz, AI mavzu bo‘yicha o‘zi yozadi.</div>'; return; }
    if (k === 'text') {
      box.innerHTML = `<textarea class="fld" id="src-text" rows="5" maxlength="60000" placeholder="O‘z matningizni yoki fikrlaringizni shu yerga yozing yoki joylang…">${E.esc(S.src.text)}</textarea><div class="hint" id="src-count"></div>`;
      const area = $('src-text'), count = () => { S.src.words = area.value.trim() ? area.value.trim().split(/\s+/).length : 0; $('src-count').textContent = S.src.words + ' so‘z'; };
      count();
      area.oninput = () => { S.src.text = area.value; S.src.label = ''; count(); summary(); };
      return;
    }
    if (S.src.text) {
      box.innerHTML = `<div class="note ok">✓ ${E.esc(S.src.label)} · ${E.fmt(S.src.words)} so‘z <button type="button" class="link" id="src-clear" style="margin-left:8px">Olib tashlash</button></div>`;
      $('src-clear').onclick = () => { S.src = {kind: k, text: '', label: '', words: 0}; srcPanel(); summary(); };
      return;
    }
    if (k === 'file') {
      box.innerHTML = `<label class="drop" id="src-drop"><b>Faylni shu yerga tashlang yoki tanlang</b>
        <span class="hint">PDF, DOCX yoki PPTX · 10 MB gacha</span><input type="file" id="src-file" accept=".pdf,.docx,.pptx"></label><div id="src-out"></div>`;
      const send = (f) => upload(() => { const form = new FormData(); form.append('file', f, f.name); return {form}; });
      $('src-file').onchange = (e) => { if (e.target.files[0]) send(e.target.files[0]); };
      const drop = $('src-drop');
      ['dragenter', 'dragover'].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.add('over'); }));
      ['dragleave', 'drop'].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
      drop.addEventListener('drop', (e) => { const f = e.dataTransfer.files[0]; if (f) send(f); });
      return;
    }
    box.innerHTML = `<div class="st-url"><input class="fld" id="src-url" placeholder="https://..."><button type="button" class="btn out sm" id="src-get">Matnni olish</button></div>
      <div class="hint">Bir nechta havolani bo‘sh joy bilan ajratib yozish mumkin (5 tagacha).</div><div id="src-out"></div>`;
    $('src-get').onclick = () => upload(() => ({json: {urls: $('src-url').value}}));
  }
  async function upload(make) {
    const out = $('src-out'), kindNow = S.src.kind;
    if (!me) { save(); E.login(); return; }        // fayl o'qish kirgan foydalanuvchiga ochiq
    out.innerHTML = '<span class="spin"></span> &nbsp;Matn o‘qilmoqda…';
    try {
      const r = await E.api('/source', make());
      if (S.src.kind !== kindNow) return;
      S.src = {kind: kindNow, text: r.text, label: r.label || (kindNow === 'url' ? 'Sayt' : 'Fayl'), words: r.words};
      srcPanel(); summary();
    } catch (e) {
      out.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`;
      if (e.code === 'auth') { save(); E.login(); }
    }
  }

  // ───────────────────────────────────────────── narx va xulosa
  function price() {
    const o = opt();
    if (trialOn()) return 0;
    if (premium()) return (catalog.premium_prices.find((p) => p.slides === S.count) || {}).price || 0;
    if (o.form === 'thesis') return o.price || 0;
    const z = (o.sizes || []).find((x) => x.key === S.size) || (o.sizes || [])[0] || {price: 0};
    return z.price + (o.extras || []).filter((x) => S.extras.includes(x.key)).reduce((a, x) => a + x.price, 0);
  }
  function summary() {
    if (!$('s-price')) return;
    const p = price(), o = opt();
    let rows = [];
    if (premium()) {
      rows = [['Til', S.lang ? langLabel(S.lang) : (S.suggest.language ? langLabel(S.suggest.language) + ' (avto)' : 'Avto')],
        ['Manba', S.src.kind === 'ai' ? 'AI o‘zi yozadi' : (S.src.label || (S.src.text ? 'Sizning matningiz' : '—'))],
        ['Turi', trialOn() ? volumeOf('kop').short : volumeOf(S.volume).short]]
        .concat(infoOn() ? [] : [['Uslub', ((catalog.styles.find((x) => x.key === S.style) || {}).label) || '']]).concat([
        ['Slaydlar', (trialOn() ? trialSlides() : S.count) + ' ta']]);
      if (trialOn()) rows.push(['Rasmlar', 'Yo‘q (bepul sinov)']);
      else {
        const c = (catalog.colors || []).find((x) => x.key === S.theme);
        rows.push(['Rang', c ? c.label.split(' — ')[0] : 'Avto'], ['Rasmlar', ((PHOTO_SRC.find((x) => x.key === S.photos) || PHOTO_SRC[0]).label).replace(/^\S+\s/, '')]);
        if (catalog.text_anim) rows.push(['Animatsiya', S.anim ? 'Bor' : 'Yo‘q']);
        if (catalog.thanks) rows.push(['Rahmat sahifasi', S.thanks ? (((thanksList || []).find((a) => a.key === S.thanks) || {}).name || '✓') : 'Yo‘q']);
      }
    } else if (threeD()) {
      rows = [['Turi', '3D taqdimot'], ['Slaydlar', ((o.sizes || []).find((x) => x.key === S.size) || {}).label || ''],
        ['3D modellar', S.models.length ? `Siz tanlagan: ${S.models.length} ta` : 'Avtomatik']];
    } else if (classic()) {
      const t = (catalog.templates || []).find((x) => x.id === S.template);
      rows = [['Turi', 'Klassik'], ['Shablon', t ? t.name : '—'], ['Slaydlar', ((o.sizes || []).find((x) => x.key === S.size) || {}).label || ''],
        ['Reja slaydi', S.plan ? 'Ha' : 'Yo‘q'], ['Ikonkalar', S.icons ? 'Ha' : 'Yo‘q']];
    } else if (o.form !== 'thesis') {
      rows = [['Hajmi', ((o.sizes || []).find((x) => x.key === S.size) || {}).label || '']];
    }
    $('sum').innerHTML = rows.map((r) => `<div class="sum"><span>${r[0]}</span><b>${E.esc(r[1])}</b></div>`).join('') +
      (me ? `<div class="sum"><span>Balansingiz</span><b>${E.fmt(me.balance)} so‘m</b></div>` : '');
    $('s-price').textContent = trialOn() ? 'Bepul' : E.fmt(p) + ' so‘m';
    $('s-note').innerHTML = !me ? '<div class="note">Yaratish uchun kiring: hisob birinchi kirishda o‘zi ochiladi. Tanlovlaringiz saqlanib qoladi.</div>'
      : me.balance >= p ? '' : `<div class="note wait">Yetmaydi: yana <b>${E.fmt(p - me.balance)} so‘m</b> kerak. «Yaratish» ni bosing — buyurtma saqlanadi, to‘lov tushishi bilan o‘zi boshlanadi.</div>`;
  }

  // ───────────────────────────────────────────── qoralama (kirishdan keyin tanlovlar qaytadi)
  let draftTimer = null;
  function save(toServer) {
    const data = {...S, src: {...S.src}, suggest: undefined, t: Date.now()};
    try { sessionStorage.setItem(DRAFT, JSON.stringify(data)); } catch (e) { /* maxfiy rejim */ }
    // Kirgan mijozning qoralamasi serverda ham saqlanadi: botdan qayta kelganda (yangi oyna) tanlovlar qaytadi.
    // Buyurtma yuborilayotganda yozilmaydi: server qoralamani o'zi o'chiradi (aks holda kechikkan yozuv qaytarardi).
    clearTimeout(draftTimer);
    if (!me || toServer === false) return;
    clearTimeout(draftTimer);
    draftTimer = setTimeout(() => { E.api('/draft', {method: 'PUT', json: {draft: data}}).catch(() => {}); }, 1500);
  }
  async function restoreServer(want) {
    let d = null;
    try { d = ((await E.api('/draft')).draft || {}).data; } catch (e) { d = null; }
    if (!d || !d.topic || (want && d.kind !== want)) return false;
    Object.keys(S).forEach((k) => { if (k !== 'suggest' && d[k] !== undefined) S[k] = d[k]; });
    if (!VOLUMES.some((x) => x.key === S.volume)) S.volume = 'kop';
    return true;
  }
  function restore() {
    let d = null;
    try { d = JSON.parse(sessionStorage.getItem(DRAFT) || 'null'); } catch (e) { d = null; }
    if (!d || Date.now() - (d.t || 0) > 6 * 3600 * 1000) return false;
    Object.keys(S).forEach((k) => { if (k !== 'suggest' && d[k] !== undefined) S[k] = d[k]; });
    if (!VOLUMES.some((x) => x.key === S.volume)) S.volume = 'kop';
    return !!S.topic;
  }

  // ───────────────────────────────────────────── buyurtma
  function params() {
    const o = opt();
    const p = {topic: S.topic.trim(), language: S.lang, author: S.author.trim()};
    if (premium()) {
      Object.assign(p, {preferences: prefsForAi(S.prefs.trim()), slide_count: trialOn() ? trialSlides() : S.count, style: infoOn() ? 'toza' : S.style, volume: trialOn() ? 'kop' : S.volume,
        source_text: S.src.kind === 'ai' ? '' : S.src.text, source_label: S.src.kind === 'ai' ? '' : S.src.label});
      if (trialOn()) p.trial = true;
      else Object.assign(p, {theme: S.theme, photos: S.photos, text_anim: !!(catalog.text_anim && S.anim),
        thanks: catalog.thanks ? S.thanks : ''});
    } else if (threeD()) {
      Object.assign(p, {slide_count: parseInt(S.size, 10) || 8, preferences: prefsForAi(S.prefs.trim()), style: S.style3d,
        volume: S.vol3d});
      if (S.models.length >= 2) p.models = S.models.map((m) => m.id);
    } else if (classic()) {
      Object.assign(p, {slide_count: parseInt(S.size, 10) || 10, template: S.template, plan_slide: !!S.plan,
        icons: !!S.icons, preferences: prefsForAi(S.prefs.trim())});
    } else if (o.form === 'thesis') {
      Object.assign(p, {university: S.univ.trim(), faculty: S.fac.trim(), group: S.grp.trim()});
    } else {
      Object.assign(p, {size: S.size, extras: S.extras, plan_style: o.plan_styles ? S.pstyle : ''});
    }
    return p;
  }

  async function submit(ev) {
    ev.preventDefault();
    if (!catalog) return;
    S.topic = $('topic').value;
    if (S.topic.trim().length < 3) { E.toast('Mavzu kamida 3 ta belgidan iborat bo‘lsin'); $('topic').focus(); return; }
    if (!isOpen()) { open(); return; }
    let note = $('s-note'), btn = $('go');
    const fail = (msg) => { note.innerHTML = `<div class="note bad">${E.esc(msg)}</div>`; };
    if (premium()) {
      if (S.src.kind === 'text' && S.src.text.trim().length < 20) return fail('Matn juda qisqa. Ko‘proq yozing yoki «AI o‘zi yozadi» ni tanlang.');
      if ((S.src.kind === 'file' || S.src.kind === 'url') && !S.src.text) return fail(S.src.kind === 'file' ? 'Avval faylni yuklang yoki «AI o‘zi yozadi» ni tanlang.' : 'Avval havoladan matnni oling yoki «AI o‘zi yozadi» ni tanlang.');
    }
    if (opt().form === 'thesis' && !S.univ.trim()) return fail('Universitet nomini kiriting.');
    if (threeD()) {
      btn.disabled = true; btn.innerHTML = spin + '&nbsp; Tekshirilmoqda…';
      await check3d(true);
      btn.disabled = false; btn.textContent = 'Yaratish';
      if (C3.state === 'no' && S.models.length < 2) {
        const box = $('c3d');
        if (box) box.scrollIntoView({behavior: 'smooth', block: 'center'});
        return;
      }
    }
    save(false);
    if (!me) { E.login(); return; }
    btn.disabled = true; btn.innerHTML = spin + '&nbsp; Yuborilmoqda…';
    if (!trialOn() && me.balance < price()) {
      // Balans yetmaydi: buyurtma serverda saqlanadi, hamyonda faqat yetishmagan summa to'lanadi —
      // to'lov tushishi bilan buyurtma o'zi boshlanadi (mijoz saytga qaytmasa ham).
      try {
        const res = await E.api('/pending', {json: {kind: S.kind, params: params()}});
        if (!res.enough) {
          // Qoralama darhol serverga: hamyondan (yoki botdan) qaytganda tanlovlar shu yerda tursin.
          await E.api('/draft', {method: 'PUT', json: {draft: {...S, src: {...S.src}, suggest: undefined, t: Date.now()}}}).catch(() => {});
          location.href = '/app#/wallet'; return;
        }
        me.balance = res.balance;
      } catch (e) {
        btn.disabled = false; btn.textContent = 'Yaratish';
        $('s-note').innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`;
        if (e.code === 'auth') E.login();
        return;
      }
    }
    try {
      const sent = params();
      const res = await E.api('/jobs', {json: {kind: S.kind, params: sent}});
      me.balance = res.balance;
      if (sent.trial) { me.free_trial = false; S.trial = false; }
      try { localStorage.setItem(LAST, JSON.stringify({kind: S.kind, volume: S.volume})); } catch (e) { /* ixtiyoriy */ }
      const count = sent.slide_count || S.count;
      E.header('home');
      try { sessionStorage.removeItem(DRAFT); sessionStorage.setItem(LIVE, JSON.stringify({id: res.job.id, kind: S.kind, count})); } catch (e) { /* ixtiyoriy */ }
      watch(res.job, S.kind, count);
    } catch (e) {
      btn.disabled = false; btn.textContent = trialOn() ? 'Bepul yaratish' : 'Yaratish';
      if (e.code === 'trial_used' || e.code === 'trial_off') { me.free_trial = false; S.trial = false; render(); }
      note = $('s-note');
      note.innerHTML = `<div class="note bad">${E.esc(e.message)}${e.code === 'no_balance' ? ' <a class="link" href="/app#/wallet">Hamyonni to‘ldirish</a>' : ''}</div>`;
      if (e.code === 'auth') E.login();
    }
  }

  // ───────────────────────────────────────────── tayyorlanish: animatsiya va natija
  function watch(job, kind, count) {
    const isDeck = E.isDeck(kind);
    const slidesOut = isDeck || kind === 'presentation_3d';      // 3D ham PPTX, lekin saytda varaqlanmaydi
    hero().classList.add('studio-on', 'forging');
    const box = $('forge-box');
    box.hidden = false;
    $('prompt-form').hidden = true;
    box.innerHTML = '<div id="forge-anim"></div><div id="forge-out" class="forge-out"></div>';
    box.scrollIntoView({behavior: 'smooth', block: 'start'});
    forge = E.forge($('forge-anim'), {topic: job.title, mode: slidesOut ? 'slides' : 'pages', count, kind, exact: kind === 'presentation_3d',
      label: (kindOf(kind) || {}).label || '', startedAt: job.created_at});
    forge.update(job);
    $('forge-out').innerHTML = '<p class="hint" style="text-align:center">Bu sahifani yopib ketishingiz mumkin: tayyor bo‘lgach «Hujjatlarim» da ko‘rinadi va Telegramga ham keladi. Qaytib kirsangiz, shu yerning o‘zi ochiladi.</p>' +
      '<div class="forge-act"><button type="button" class="btn ghost" id="f-other">+ Boshqa buyurtma berish</button></div>';
    $('f-other').onclick = () => {      // bu buyurtma fonda davom etadi; shu oynada yangisini boshlash
      try { sessionStorage.setItem('edu_skip_live', job.id); sessionStorage.removeItem(LIVE); } catch (e) { /* ixtiyoriy */ }
      S.topic = ''; $('topic').value = ''; reset();
    };
    const poll = async () => {
      let d;
      try { d = await E.api('/jobs/' + encodeURIComponent(job.id)); } catch (e) { pollTimer = setTimeout(poll, 4000); return; }
      const j = d.job;
      forge.update(j);
      if (j.status === 'queued' || j.status === 'running') { pollTimer = setTimeout(poll, 2500); return; }
      try { sessionStorage.removeItem(LIVE); } catch (e) { /* ixtiyoriy */ }
      E.me(true).then(() => E.header('home'));
      if (j.status === 'failed') {
        forge.fail();
        // 3D: «Qayta urinish» o'sha mavzu va o'sha tur bilan yana xato berardi — o'rniga shu mavzuni boshqa turda
        // yaratish yoki boshqa mavzu yozish (mos 3D topilmagan bo'lsa «Qayta urinish» umuman ko'rsatilmaydi).
        const no3d = kind === 'presentation_3d' && /3D model topilmadi/.test(j.error || '');
        $('forge-out').innerHTML = `<div class="note bad">${E.esc(j.error || 'Xatolik yuz berdi')}</div>
          <div class="forge-act">${kind === 'presentation_3d'
            ? `<button type="button" class="btn" id="f-modern">📝 Zamonaviy bilan yaratish</button><button type="button" class="btn out" id="f-topic">Boshqa mavzu yozish</button>${no3d ? '' : '<button type="button" class="btn ghost" id="f-again">Qayta urinish</button>'}`
            : '<button type="button" class="btn" id="f-again">Qayta urinish</button>'}</div>`;
        if ($('f-again')) $('f-again').onclick = reset;
        if ($('f-modern')) $('f-modern').onclick = () => {
          S.topic = job.title; $('topic').value = job.title; reset(); pickType('modern'); save();
          document.getElementById('yaratish').scrollIntoView({behavior: 'smooth', block: 'start'});
        };
        if ($('f-topic')) $('f-topic').onclick = () => { S.topic = ''; $('topic').value = ''; reset(); save(); };
        return;
      }
      await forge.finish(slidesOut ? 'PPTX' : 'DOCX');
      const view = E.hasView(kind);
      $('forge-out').innerHTML = `${kind === 'presentation_3d' ? E.warn3d() : ''}<div class="forge-act">
          ${view ? `<a class="btn" href="/app#/job/${E.esc(j.id)}">${isDeck ? 'Ko‘rish va tahrirlash' : 'Ko‘rish'}</a>` : ''}
          <a class="btn ${view ? 'out' : ''}" href="/api/v1/jobs/${E.esc(j.id)}/file">Yuklab olish</a>
          <button type="button" class="btn ghost" id="f-new">Yangi mavzu</button></div>
        <p class="hint" style="text-align:center" id="f-tg"></p>`;
      if (me && me.telegram) E.watchTg(j, $('f-tg'), catalog && catalog.bot); else $('f-tg').remove();
      $('f-new').onclick = () => { S.topic = ''; $('topic').value = ''; reset(); };
    };
    pollTimer = setTimeout(poll, 1500);
  }
  function reset() {
    clearTimeout(pollTimer);
    if (forge) { forge.stop(); forge = null; }
    $('forge-box').hidden = true; $('forge-box').innerHTML = '';
    $('prompt-form').hidden = false;
    hero().classList.remove('forging');
    if (S.topic.trim()) render(); else hero().classList.remove('studio-on');
    $('topic').focus();
  }

  // ───────────────────────────────────────────── ishga tushirish
  async function init() {
    const form = $('prompt-form'), topic = $('topic');
    form.addEventListener('submit', submit);
    topic.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : submit(e); } });
    topic.addEventListener('input', () => {
      S.topic = topic.value;
      if (S.topic.trim().length >= 3) open();
      if (isOpen()) { if (premium()) { preview(); suggest(); } summary(); if (threeD()) check3d(); }
      save();
    });
    $('kind-chips').addEventListener('click', (e) => { const b = e.target.closest('[data-kind]'); if (b) { pickKind(b.dataset.kind); save(); } });
    $('ptypes').addEventListener('click', (e) => { const b = e.target.closest('[data-t]'); if (b) pickType(b.dataset.t); });
    try { catalog = await E.api('/catalog'); } catch (e) { return; }
    me = await E.me();
    if (!S.author && me && me.name) S.author = me.name;
    // Eski havolalar: /#yaratish?kind=course_work yoki /app#/create?kind=...
    const want = (location.hash.split('kind=')[1] || '').split('&')[0];
    let restored = restore();
    if (!restored && me) restored = await restoreServer(kindOf(want) ? want : '');
    if (!restored && !want) {          // «+ Boshqa buyurtma» / qayta kirish: oxirgi tanlangan tur (masalan 3D) ochiladi
      try {
        const last = JSON.parse(localStorage.getItem(LAST) || 'null');
        if (last && kindOf(last.kind)) { S.kind = last.kind; if (VOLUMES.some((x) => x.key === last.volume)) S.volume = last.volume; }
      } catch (e) { /* ixtiyoriy */ }
    }
    if (want && kindOf(want)) S.kind = want;
    const fromLink = linkParams();
    if (fromLink.topic) { S.topic = fromLink.topic; restored = true; }
    if (!kindOf(S.kind)) S.kind = 'premium_presentation';
    chips();
    pickKind(S.kind, true);
    if (fromLink.type) pickType(fromLink.type);
    if (restored) { topic.value = S.topic; open(); if (premium()) suggest(); if (me) E.toast('Tanlovlaringiz saqlangan. «Yaratish» ni bosing.'); }
    let live = null;
    try { live = JSON.parse(sessionStorage.getItem(LIVE) || 'null'); } catch (e) { live = null; }
    if (!live && me) {
      // Mijoz saytdan chiqib, qayta kirdi (yangi oyna, botdan havola): hali tayyorlanayotgan buyurtmasi bo'lsa —
      // sahifa yangidan boshlanmaydi, o'sha jarayonning o'ziga qaytadi.
      let skip = '';
      try { skip = sessionStorage.getItem('edu_skip_live') || ''; } catch (e) { skip = ''; }
      try {
        const d = await E.api('/jobs');
        const j = (d.jobs || []).find((x) => (x.status === 'queued' || x.status === 'running') && x.kind !== 'slide_rewrite' && x.id !== skip);
        if (j) live = {id: j.id, kind: j.kind, count: (j.live && (j.live.slides || j.live.total)) || 10};
      } catch (e) { live = null; }
    }
    if (live && me) {
      try {
        const d = await E.api('/jobs/' + encodeURIComponent(live.id));
        if (d.job.status === 'queued' || d.job.status === 'running') watch(d.job, live.kind, live.count);
        else sessionStorage.removeItem(LIVE);
      } catch (e) { try { sessionStorage.removeItem(LIVE); } catch (x) { /* ixtiyoriy */ } }
    }
    if (want || restored) document.getElementById('yaratish').scrollIntoView({block: 'start'});
    window.__studioReady = true;        // ishga tushish tugadi (qoralama va davom etayotgan buyurtma tiklandi)
    // Sahifadagi xizmat kartochkalari (#yaratish?kind=...): sahifa qayta yuklanmaydi, oyna o'sha xizmat bilan ochiladi.
    window.addEventListener('hashchange', () => {
      const k = (location.hash.split('kind=')[1] || '').split('&')[0];
      if (!k || !kindOf(k) || !$('forge-box').hidden) return;
      pickKind(k); save();
      try { history.replaceState(null, '', '#yaratish'); } catch (e) { /* ixtiyoriy */ }   // keyingi bosishda ham ishlasin
      document.getElementById('yaratish').scrollIntoView({behavior: 'smooth', block: 'start'});
      setTimeout(() => topic.focus({preventScroll: true}), 350);
    });
  }
  // Havoladan tur va mavzu: /#yaratish?kind=premium_presentation&type=modern&topic=... (masalan 3D xato sahifasidan
  // «Zamonaviy bilan yaratish» — shu mavzu bilan forma ochiladi).
  function linkParams() {
    const q = new URLSearchParams((location.hash.split('?')[1] || ''));
    const type = q.get('type') || '';
    return {topic: (q.get('topic') || '').slice(0, 300), type: PTYPES.some((t) => t.key === type) ? type : ''};
  }
  E.studio = {init};
})();
