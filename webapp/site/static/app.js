/* Edufayl kabineti: Yaratish, Hujjatlarim, Hamyon */
(function () {
  'use strict';
  const E = window.Edu;
  const view = document.getElementById('view');
  let me = null, catalog = null, pollTimer = null, reopenAt = 0;


  function setTab(name) {
    document.querySelectorAll('[data-tab]').forEach((a) => a.classList.toggle('on', a.dataset.tab === name));
  }
  let teardown = null;
  function stopPoll() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (teardown) { try { teardown(); } catch (e) { /* tozalash xatosi muhim emas */ } teardown = null; }
  }
  function route() {
    stopPoll();
    const name = (location.hash.replace(/^#\/?/, '').split('?')[0]) || 'create';
    setTab(name.startsWith('job/') ? 'docs' : name);
    if (name.startsWith('job/')) return jobPage(name.slice(4));
    if (name.startsWith('buy/')) return buyPage(name.slice(4));
    if (name === 'docs') return docs();
    if (name === 'wallet') return wallet();
    if (name === 'profile') return profile();
    if (name === 'welcome') return welcome();
    return create();
  }

  async function refreshBalance() {
    me = await E.me(true);
    E.header('app');
  }
  // Balans fonda o'zgardi (admin tasdiqladi, Click/Payme/Uzum tushdi): hamyon sahifasi yangi summani ko'rsatsin.
  document.addEventListener('edu:balance', (e) => {
    if (me) me.balance = e.detail.balance;
    const bal = document.querySelector('#view .bal');
    if (bal) bal.textContent = E.fmt(e.detail.balance) + ' so‘m';
    const pend = document.getElementById('pend');
    if (pend && location.hash.startsWith('#/wallet')) pendingBanner(pend, null);
  });

  // ───────────────────────────────────────────────────────────── Yaratish
  // Yaratish bosh sahifaning o'zida (studio.js): eski havolalar (#/create?kind=...) o'sha yerga olib boradi.
  function create() {
    const kind = (location.hash.split('kind=')[1] || '').split('&')[0];
    location.replace('/#yaratish' + (kind ? '?kind=' + encodeURIComponent(kind) : ''));
  }

  // ─────────────────────────────────────────── «AI ishlayapti» animatsiyasi
  // Boshi va oxiri bilinmaydi: hamma harakat davriy va o'rtadan boshlanadi (manfiy kechikish), matn va
  // kursor tinimsiz yuradi. Bu bezak: haqiqiy sayt nomlari ko'rsatilmaydi.
  const AIW_LINES = [['🔎', 'Mavzu bo‘yicha manbalar qidirilmoqda'], ['📖', 'Ilmiy maqolalar o‘qilmoqda'],
    ['📊', 'Statistik ma’lumotlar solishtirilmoqda'], ['🧮', 'Raqamlar tekshirilmoqda'], ['🗂', 'Fikrlar tartibga solinmoqda'],
    ['✍️', 'Matn yozilmoqda'], ['🖼', 'Mos rasm tanlanmoqda'], ['🎨', 'Ranglar uyg‘unlashtirilmoqda'],
    ['📐', 'Joylashuv sozlanmoqda'], ['🔗', 'Boshqa sahifalar bilan bog‘lanmoqda'], ['🧪', 'Natija tekshirilmoqda']];
  const AIW_TABS = ['Ensiklopediya', 'Statistika', 'Ilmiy maqolalar'];

  function aiwSkeleton(kind) {
    const line = (w, hi) => `<i class="ln${hi ? ' hi' : ''}" style="width:${w}%"></i>`;
    const head = `<i class="ln h" style="width:46%"></i>${line(30)}`;
    const paras = [92, 88, 95, 70, 90, 84, 60].map((w, i) => line(w, i % 3 === 1)).join('');
    let block = '';
    if (kind === 1) block = `<div class="bars">${[40, 72, 55, 90, 63, 80].map((h) => `<b style="height:${h}%"></b>`).join('')}</div>`;
    else if (kind === 2) block = `<div class="pic"></div><div class="rowg">${line(28)}${line(36)}${line(22)}</div>`;
    else block = `<div class="tbl">${[0, 1, 2, 3].map(() => `<span></span><span></span><span></span>`).join('')}</div>`;
    const page = `${head}${paras}${block}${paras}${block}`;
    return `<div class="aiw-var v${kind}"><div class="aiw-scroll"><div>${page}</div><div>${page}</div></div></div>`;
  }

  function aiwHtml(label) {
    const feed = AIW_LINES.map((l) => `<div class="fl"><span>${l[0]}</span>${l[1]}<em></em></div>`).join('');
    return `<div class="aiw">
      <div class="aiw-win">
        <div class="aiw-bar"><span class="dots"><i></i><i></i><i></i></span>
          <div class="aiw-tabs">${AIW_TABS.map((t, k) => `<span class="aiw-tab t${k}">${t}</span>`).join('')}</div></div>
        <div class="aiw-url"><span class="mag">⌕</span><span class="typed"></span><span class="caret"></span></div>
        <div class="aiw-page">${[0, 1, 2].map(aiwSkeleton).join('')}<div class="aiw-scan"></div><div class="aiw-cursor"><i></i></div></div>
      </div>
      <div class="aiw-feed"><div class="aiw-feedin"><div>${feed}</div><div>${feed}</div></div></div>
      <div class="aiw-msg"><span class="aiw-dots"><i></i><i></i><i></i></span> ${label || 'AI ishlamoqda'}</div>
    </div>`;
  }

  // Animatsiyani ishga tushiradi; to'xtatuvchi funksiyani qaytaradi.
  function aiwStart(root, topic) {
    const typed = root.querySelector('.typed'), page = root.querySelector('.aiw-page'), cur = root.querySelector('.aiw-cursor');
    if (!typed || !page || !cur) return () => {};
    const base = (topic || 'mavzu').trim().slice(0, 34);
    const queries = ['statistika', 'tadqiqotlar', 'rivojlanishi', 'misollar', 'rasmlar'].map((w) => base + ' ' + E.tr(w));
    let alive = true, qi = 0, ci = 0, dir = 1, timer = null;
    function tick() {
      if (!alive) return;
      const q = queries[qi % queries.length];
      let wait = 55 + Math.random() * 50;
      if (dir === 1) {
        ci++; typed.textContent = q.slice(0, ci);
        if (ci >= q.length) { dir = -1; wait = 1500; }
      } else {
        ci--; typed.textContent = q.slice(0, Math.max(ci, 0)); wait = 22;
        if (ci <= 0) { dir = 1; qi++; wait = 350; }
      }
      timer = setTimeout(tick, wait);
    }
    qi = Math.floor(Math.random() * queries.length); ci = Math.floor(queries[qi % queries.length].length * Math.random());
    tick();
    let raf = 0;
    const phase = Math.random() * 100;
    function move(ts) {
      if (!alive) return;
      const t = ts / 1000 + phase, w = page.clientWidth, h = page.clientHeight;
      const x = w * (0.5 + 0.32 * Math.sin(t * 0.8) + 0.12 * Math.sin(t * 2.1));
      const y = h * (0.5 + 0.34 * Math.sin(t * 0.55 + 1.3) + 0.1 * Math.cos(t * 1.7));
      cur.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
      raf = requestAnimationFrame(move);
    }
    raf = requestAnimationFrame(move);
    return () => { alive = false; clearTimeout(timer); cancelAnimationFrame(raf); };
  }

  // ───────────────────────────────────────────── Taqdimot sahifasi: kutish → varaqlash → o'zgartirish
  async function jobPage(id) {
    view.innerHTML = '<span class="spin"></span>';
    let data;
    try { data = await E.api('/jobs/' + encodeURIComponent(id)); } catch (e) {
      view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div><p><a class="link" href="#/docs">← Hujjatlarim</a></p>`; return;
    }
    const job = data.job;
    if (job.status === 'queued' || job.status === 'running') return jobWaiting(job);
    if (job.status === 'failed') {
      const modern = '/#yaratish?kind=premium_presentation&type=modern&topic=' + encodeURIComponent(job.title || '');
      const acts = job.kind === 'presentation_3d'
        ? `<div class="forge-act" style="justify-content:flex-start"><a class="btn" href="${E.esc(modern)}">📝 Zamonaviy bilan yaratish</a>
            <a class="btn out" href="/#yaratish?kind=presentation_3d">Boshqa mavzu yozish</a></div>`
        : '<a class="btn out" href="/#yaratish">Qayta urinish</a>';
      view.innerHTML = `<div class="card panel" style="max-width:640px;margin:10px auto"><span class="pill bad">Bajarilmadi</span>
        <h2 style="margin:12px 0 6px">${E.esc(job.title)}</h2><p style="color:#4A5272">${E.esc(job.error)}</p>
        ${acts}</div>`;
      return;
    }
    let info = {available: false};
    if (E.hasView(job.kind)) {
      try { info = await E.api('/jobs/' + encodeURIComponent(id) + '/deck'); } catch (e) { info = {available: false}; }
    }
    if (!info.available) {
      view.innerHTML = `<div class="card panel" style="max-width:640px;margin:10px auto;text-align:center"><span class="pill ok">Tayyor</span>
        <h2 style="margin:12px 0 6px">${E.esc(job.title)}</h2>
        ${E.isDeck(job.kind) ? '<p style="color:#4A5272">Bu taqdimot ko‘rib chiqish uchun saqlanmagan.</p>' : ''}
        ${job.kind === 'presentation_3d' ? `<div style="text-align:left">${E.warn3d()}</div>` : ''}
        <p style="color:#4A5272" id="j-tg"></p>
        <a class="btn" href="/api/v1/jobs/${E.esc(job.id)}/file">Yuklab olish</a>
        <p><a class="link" href="#/docs">← Hujjatlarim</a></p></div>`;
      const meNow = await E.me();
      if (meNow && meNow.telegram) E.watchTg(job, document.getElementById('j-tg'), catalog.bot); else document.getElementById('j-tg').remove();
      return;
    }
    return deckViewer(job, info);
  }

  function jobWaiting(job) {
    const isDeck = E.isDeck(job.kind) || job.kind === 'presentation_3d';
    const three = job.kind === 'presentation_3d';
    view.innerHTML = `<div style="max-width:980px;margin:6px auto">
      <div id="forge-anim"></div>
      <p class="hint" style="text-align:center;margin-top:12px">Bu sahifani yopib ketishingiz mumkin: tayyor bo‘lgach «Hujjatlarim» da ko‘rinadi va Telegramga ham keladi.</p></div>`;
    const f = E.forge(document.getElementById('forge-anim'), {topic: job.title, mode: isDeck ? 'slides' : 'pages',
      kind: job.kind, label: kindLabel(job.kind), exact: three,
      count: three ? ((job.live && job.live.slides) || 8) : (job.live && job.live.plan && job.live.plan.length - 2) || 10,
      startedAt: job.created_at});
    f.update(job);
    teardown = () => f.stop();
    const poll = async () => {
      try {
        const d = await E.api('/jobs/' + encodeURIComponent(job.id));
        f.update(d.job);
        if (d.job.status === 'queued' || d.job.status === 'running') { pollTimer = setTimeout(poll, 2500); return; }
        await refreshBalance();
        if (d.job.status === 'done') await f.finish(isDeck ? 'PPTX' : 'DOCX');
        f.stop(); teardown = null;
        if (location.hash === '#/job/' + job.id) jobPage(job.id);
      } catch (e) { pollTimer = setTimeout(poll, 4000); }
    };
    pollTimer = setTimeout(poll, 2500);
  }

  async function deckViewer(job, info) {
    const id = job.id, deck = info.deck, price = info.price;
    // Tayyor ko'rsatmalar sayt tilida ko'rinadi; bosilganda AI ga taqdimot (fayl) tilidagi varianti ketadi.
    const rw = catalog.rewrite || {};
    const prompts = rw.prompts || [];
    const promptsForAi = (rw.by_language || {})[deck.language] || prompts;
    const st = {n: 1, version: deck.version, slides: deck.slides, busy: info.busy, panel: false, history: deck.history || []};
    view.innerHTML = `${deck.three_d ? E.warn3d() : ''}
      <div class="vtop"><a class="link" href="#/docs">← Hujjatlarim</a>
        <div class="vname"><b>${E.esc(job.title)}</b> <span class="hint" id="v-count"></span></div>
        ${deck.three_d ? `<a class="btn sm out" id="v-3d" target="_blank" rel="noopener" hidden title="Telefonda ham, kirishsiz ochiladi — ustozingizga yuborsangiz bo‘ladi">▶️ 3D ko‘rish</a>` : ''}
        <a class="btn sm" href="/api/v1/jobs/${E.esc(id)}/file">Yuklab olish</a></div>
      <div class="vgrid" id="vgrid">
        <div class="vmain">
          <div class="stage" id="stage"><img id="simg" alt="" draggable="false">
            <button type="button" class="nav prev" id="prev" aria-label="Oldingi">‹</button>
            <button type="button" class="nav next" id="next" aria-label="Keyingi">›</button>
            <span class="num" id="snum"></span><button type="button" class="full" id="sfull" aria-label="To‘liq ekran">⛶</button>
            <div class="stage-ai" id="sai" hidden></div></div>
          <div class="thumbs" id="thumbs"></div>
          ${deck.editable ? `<div class="vtools" id="vtools">
              <button type="button" class="btn out sm" id="t-text">✍️ Matnni tahrirlash <small>bepul</small></button>
              <button type="button" class="btn out sm" id="t-chart">📊 Diagramma raqamlari <small>bepul</small></button>
              <button type="button" class="btn out sm" id="t-order">⇅ Slaydlar tartibi <small>bepul</small></button>
              <button type="button" class="btn sm" id="edit">✨ AI bilan o‘zgartirish <small>· ${E.fmt(price)} so‘m</small></button></div>
            <div class="vtools edbar" id="edbar" hidden></div>
            <div class="card panel ed-panel" id="edpanel" hidden></div>`
            : deck.text_edit ? `<div class="vtools" id="vtools"><button type="button" class="btn out sm" id="t-ptext">✍️ Matnni tahrirlash <small>bepul</small></button></div>
            <div class="card panel ed-panel" id="edpanel" hidden></div>
            <p class="hint" style="margin:10px 0 0">${deck.three_d ? 'Bu yerda 3D modellar o‘rnida ularning rasmi. Matnni o‘zgartirsangiz, 3D modellar va harakat (Morph) faylda o‘zgarishsiz qoladi.' : 'Ko‘rinish taxminiy.'}</p>`
            : (deck.three_d ? '<p class="hint" style="margin:14px 0 0">Bu yerda 3D modellar o‘rnida ularning rasmi. Matn va joylashuv — fayldagidek.</p>'
              : '<p class="hint" style="margin:14px 0 0">Ko‘rinish taxminiy: PowerPoint da biroz farq qilishi mumkin.</p>')}
          <p class="hint" style="margin:10px 0 0">${E.leftText(info.expires_at)}</p>
        </div>
        ${deck.editable ? `<aside class="vside card" id="vside" hidden>
          <div class="chathead"><b>AI bilan sahifani o‘zgartirish</b><button type="button" class="link" id="vclose" aria-label="Yopish">✕</button></div>
          <div class="chat" id="chat"></div>
          <div class="chips-row" id="vprompts">${prompts.map((p, i) => `<button type="button" class="chip sm" data-i="${i}" data-t="${E.esc(p.text)}">${p.icon} ${E.esc(p.text)}</button>`).join('')}</div>
          <form id="vform" class="chatform"><textarea class="fld" id="vtext" rows="2" maxlength="500" placeholder="Sahifa qanday bo‘lishini yozing…"></textarea>
            <button class="btn" id="vsend" type="submit">Yuborish</button></form>
          <div class="hint" id="vnote" style="margin:8px 0 0">Har bir o‘zgartirish ${E.fmt(price)} so‘m. Natija chiqmasa, pul qaytariladi.</div>
        </aside>` : ''}
      </div>`;
    const $ = (x) => document.getElementById(x);
    if (deck.three_d) {        // Morph bilan ko'rish havolasi (telefonda ham; kirish shart emas)
      E.api('/jobs/' + encodeURIComponent(id) + '/view-link').then((d) => {
        const a = $('v-3d'); if (a && d && d.url) { a.href = d.url; a.hidden = false; }
      }).catch(() => {});
    }
    const img = (n) => `/api/v1/jobs/${encodeURIComponent(id)}/slide/${n}?v=${st.version}`;
    const total = st.slides.length;
    let stopAnim = null, rewritingN = 0, ctxFor = 0;

    $('thumbs').innerHTML = st.slides.map((sl) => `<button type="button" class="th" data-n="${sl.n}" title="${E.esc(sl.title)}"><img loading="lazy" alt="" src="${img(sl.n)}"><span>${sl.n}</span></button>`).join('');
    function show(n) {
      st.n = Math.max(1, Math.min(total, n));
      $('simg').src = img(st.n); $('snum').textContent = st.n + ' / ' + total; $('v-count').textContent = total + ' sahifa';
      document.querySelectorAll('#thumbs .th').forEach((t) => t.classList.toggle('on', parseInt(t.dataset.n, 10) === st.n));
      const cur = document.querySelector('#thumbs .th.on'); if (cur && cur.scrollIntoView) cur.scrollIntoView({block: 'nearest', inline: 'center'});
      $('prev').disabled = st.n === 1; $('next').disabled = st.n === total;
      const plan = st.n === 2 && total > 3;
      if ($('edit')) {
        $('edit').disabled = plan || !!st.busy;
        $('edit').title = plan ? 'Reja sahifasi boshqa sahifalar sarlavhalaridan o‘zi yig‘iladi' : '';
        $('t-text').disabled = plan || !!st.busy;
        $('t-chart').disabled = !!st.busy || !((st.slides[st.n - 1] || {}).charts > 0);
        $('t-chart').title = $('t-chart').disabled && !st.busy ? 'Bu sahifada diagramma yo‘q' : '';
        $('t-order').disabled = !!st.busy || total < 3;
      }
      overlay();
      if (st.panel && !st.busy && ctxFor !== st.n) context();
    }
    function overlay() {
      const box = $('sai'), on = st.busy && rewritingN === st.n;
      if (on && box.hidden) { box.hidden = false; box.innerHTML = aiwHtml('AI ' + st.n + '-sahifani qayta yozmoqda'); stopAnim = aiwStart(box, (st.slides[st.n - 1] || {}).title || job.title); }
      if (!on && !box.hidden) { box.hidden = true; box.innerHTML = ''; if (stopAnim) { stopAnim(); stopAnim = null; } }
      document.querySelectorAll('#thumbs .th').forEach((t) => t.classList.toggle('busy', !!st.busy && parseInt(t.dataset.n, 10) === rewritingN));
    }
    $('thumbs').onclick = (e) => { const b = e.target.closest('.th'); if (b) show(parseInt(b.dataset.n, 10)); };
    // 3D / Klassik: matn PPTX ning o'zida tahrirlanadi (sahifa rasmlari qayta chiziladi).
    const KIND_LABEL = {title: 'Sarlavha', text: 'Matn', label: 'Yozuv'};
    async function ptextOpen() {
      const panel = $('edpanel'), n = st.n;
      panel.hidden = false; panel.innerHTML = '<span class="spin"></span>';
      let d;
      try { d = await E.api('/jobs/' + encodeURIComponent(id) + '/texts/' + n); }
      catch (e) { panel.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return; }
      if (!d.items.length) { panel.innerHTML = '<div class="note">Bu sahifada tahrirlanadigan matn yo‘q.</div>'; return; }
      panel.innerHTML = `<div class="row" style="justify-content:space-between"><b>${n}-sahifa matni</b><button type="button" class="link" id="pt-x">✕</button></div>` +
        d.items.map((it) => `<label class="lab" style="margin-top:12px">${KIND_LABEL[it.kind] || 'Matn'}</label>
          <textarea class="fld" data-id="${it.id}" rows="${Math.min(8, Math.max(1, Math.ceil(it.text.length / 60) + (it.text.split('\n').length - 1)))}" maxlength="2000">${E.esc(it.text)}</textarea>`).join('') +
        `<div class="row" style="margin-top:14px;gap:8px"><button type="button" class="btn" id="pt-save">Saqlash</button>
          <span class="hint" style="margin:0">Shrift, rang va joylashuv o‘zgarmaydi. Saqlangach sahifa qayta chiziladi.</span></div><div id="pt-note"></div>`;
      $('pt-x').onclick = () => { panel.hidden = true; panel.innerHTML = ''; };
      $('pt-save').onclick = async () => {
        const items = [...panel.querySelectorAll('textarea[data-id]')].map((t) => ({id: parseInt(t.dataset.id, 10), text: t.value}));
        $('pt-save').disabled = true; $('pt-note').innerHTML = '<p class="hint"><span class="spin" style="width:16px;height:16px;border-width:2px"></span> &nbsp;Saqlanmoqda, sahifa qayta chizilmoqda…</p>';
        try {
          const r = await E.api('/jobs/' + encodeURIComponent(id) + '/texts/' + n, {json: {version: st.version, items}});
          st.version = r.deck.version; st.slides = r.deck.slides;
          document.querySelectorAll('#thumbs .th').forEach((t) => { const k = parseInt(t.dataset.n, 10); t.querySelector('img').src = img(k); t.title = (st.slides[k - 1] || {}).title || ''; });
          show(n); panel.hidden = true; panel.innerHTML = ''; E.toast('Saqlandi');
        } catch (e) { $('pt-save').disabled = false; $('pt-note').innerHTML = `<div class="note bad" style="margin-top:10px">${E.esc(e.message)}</div>`; }
      };
    }
    if ($('t-ptext')) $('t-ptext').onclick = ptextOpen;
    $('prev').onclick = () => show(st.n - 1); $('next').onclick = () => show(st.n + 1);
    $('sfull').onclick = () => { const el = $('stage'); (el.requestFullscreen || el.webkitRequestFullscreen || (() => {})).call(el); };
    const onKey = (e) => {
      if (/^(TEXTAREA|INPUT)$/.test((e.target || {}).tagName || '')) return;
      if (e.key === 'ArrowLeft') show(st.n - 1); else if (e.key === 'ArrowRight') show(st.n + 1);
    };
    document.addEventListener('keydown', onKey);
    let x0 = null;
    $('stage').addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; }, {passive: true});
    $('stage').addEventListener('touchend', (e) => { if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 50) show(st.n + (dx < 0 ? 1 : -1)); }, {passive: true});

    if (!deck.editable) {      // oddiy taqdimot: faqat ko'rish
      teardown = () => document.removeEventListener('keydown', onKey);
      show(1);
      return;
    }

    // ----- chat
    const bubble = (who, html) => { const d = document.createElement('div'); d.className = 'msg ' + who; d.innerHTML = html; $('chat').appendChild(d); $('chat').scrollTop = 1e6; return d; };
    function context() {
      ctxFor = st.n;
      const sl = st.slides[st.n - 1] || {};
      const old = document.getElementById('ctx'); if (old) old.remove();
      if (st.n === 2 && total > 3) {
        const d = bubble('ai', '📋 Reja sahifasi boshqa sahifalar sarlavhalaridan o‘zi yig‘iladi. Kerakli sahifani o‘zgartirsangiz, reja ham yangilanadi.'); d.id = 'ctx'; return;
      }
      const d = bubble('ai', `<b>${st.n}-sahifa</b>${sl.title ? ' · «' + E.esc(sl.title) + '»' : ''}<br>Bu sahifa qanday bo‘lishini yozing yoki pastdagi tayyor iltimoslardan birini tanlang. Qolgan sahifalar hisobga olinadi.`);
      d.id = 'ctx';
    }
    function history() {
      st.history.forEach((h) => { bubble('me', `<small>${h.index}-sahifa</small><br>${E.esc(h.instruction)}`); bubble('ai', `✅ ${h.index}-sahifa yangilandi${h.title ? ' · «' + E.esc(h.title) + '»' : ''}`); });
    }
    function open(flag) {
      st.panel = flag; $('vside').hidden = !flag; $('vgrid').classList.toggle('chat-on', flag);
      if (flag) { if (!$('chat').children.length) history(); if (ctxFor !== st.n) context(); setTimeout(() => $('vtext').focus({preventScroll: false}), 50); }
    }
    $('edit').onclick = () => open(!st.panel);
    // ----- qo'lda tahrirlash (bepul): matn, diagramma, tartib — deckedit.js
    function manual(kind) {
      if (st.busy) return;
      if (st.panel) open(false);
      $('vtools').hidden = true; $('edbar').hidden = false; $('vgrid').classList.add('editing');
      E.deckEdit[kind]({id, n: st.n, version: st.version, slides: st.slides, hasPlan: deck.has_plan,
        stage: $('stage'), panel: $('edpanel'), bar: $('edbar'),
        done: (n) => { reopenAt = n; jobPage(id); },
        cancel: () => { $('vtools').hidden = false; $('edbar').hidden = true; $('edbar').innerHTML = ''; $('vgrid').classList.remove('editing'); }});
    }
    $('t-text').onclick = () => manual('text');
    $('t-chart').onclick = () => manual('chart');
    $('t-order').onclick = () => manual('order');
    $('vclose').onclick = () => open(false);
    $('vprompts').onclick = (e) => {
      const b = e.target.closest('[data-t]'); if (!b) return;
      const ai = promptsForAi[+b.dataset.i];
      send({show: E.tr(b.dataset.t), instruction: ai ? ai.text : b.dataset.t});
    };
    $('vform').onsubmit = (e) => { e.preventDefault(); send(); };
    $('vtext').onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } };

    function lock(on) {
      $('vsend').disabled = on; $('vtext').disabled = on; document.querySelectorAll('#vprompts .chip').forEach((c) => (c.disabled = on));
      $('edit').disabled = on || (st.n === 2 && total > 3);
      ['t-text', 't-chart', 't-order'].forEach((b) => { if (on) $(b).disabled = true; });
      if (!on) show(st.n);
    }

    async function send(chip) {
      const text = chip ? chip.show : $('vtext').value.trim();
      const instruction = chip ? chip.instruction : text;
      if (st.busy) return;
      if (text.length < 3) { $('vnote').innerHTML = '<span style="color:var(--bad)">Sahifa qanday bo‘lishini yozing.</span>'; return; }
      if (st.n === 2 && total > 3) return;
      if (me.balance < price) {
        $('vnote').innerHTML = `<span style="color:var(--bad)">Balans yetmaydi: ${E.fmt(price)} so‘m kerak.</span> <a class="link" href="#/wallet">Hamyonni to‘ldirish</a>`; return;
      }
      const n = st.n;
      $('vtext').value = ''; lock(true);
      bubble('me', `<small>${n}-sahifa</small><br>${E.esc(text)}`);
      const wait = bubble('ai', '<span class="aiw-dots"><i></i><i></i><i></i></span> AI ishlamoqda…');
      let res;
      try { res = await E.api('/jobs/' + encodeURIComponent(id) + '/rewrite', {json: {index: n, instruction}}); }
      catch (err) {
        wait.innerHTML = '⚠️ ' + E.esc(err.message) + (err.code === 'no_balance' ? ' <a class="link" href="#/wallet">Hamyonni to‘ldirish</a>' : '');
        lock(false); if (err.code === 'auth') E.login(); return;
      }
      me.balance = res.balance; E.header('app');
      st.busy = res.job.id; rewritingN = n; overlay(); show(st.n);
      const rid = res.job.id;
      const poll = async () => {
        let d;
        try { d = await E.api('/jobs/' + encodeURIComponent(rid)); } catch (err) { pollTimer = setTimeout(poll, 3500); return; }
        const status = d.job.status;
        if (status === 'queued' || status === 'running') { pollTimer = setTimeout(poll, 2200); return; }
        st.busy = null; rewritingN = 0;
        await refreshBalance();
        if (status === 'done') {
          try {
            const fresh = await E.api('/jobs/' + encodeURIComponent(id) + '/deck');
            st.version = fresh.deck.version; st.slides = fresh.deck.slides;
            document.querySelectorAll('#thumbs .th').forEach((t) => { t.querySelector('img').src = img(parseInt(t.dataset.n, 10)); t.title = (st.slides[parseInt(t.dataset.n, 10) - 1] || {}).title || ''; });
          } catch (err) { st.version += 1; }
          wait.innerHTML = `✅ ${n}-sahifa tayyor. Yuklab olish tugmasi yangilangan faylni beradi.`;
          E.toast(n + '-sahifa yangilandi');
        } else {
          wait.innerHTML = '⚠️ ' + E.esc(d.job.error || 'Bajarilmadi');
        }
        ctxFor = 0; lock(false); show(st.n);
      };
      pollTimer = setTimeout(poll, 2200);
    }

    teardown = () => { document.removeEventListener('keydown', onKey); if (stopAnim) stopAnim(); };
    show(Math.min(total, reopenAt || 1)); reopenAt = 0;
    if (st.busy) {   // sahifa qayta ochilganda davom etayotgan o'zgartirish bo'lsa
      lock(true);
      const rid = st.busy; rewritingN = 0; bubble('ai', '<span class="aiw-dots"><i></i><i></i><i></i></span> Avvalgi o‘zgartirish davom etmoqda…');
      open(true);
      const poll = async () => {
        let d; try { d = await E.api('/jobs/' + encodeURIComponent(rid)); } catch (err) { pollTimer = setTimeout(poll, 3500); return; }
        if (d.job.status === 'queued' || d.job.status === 'running') { pollTimer = setTimeout(poll, 2500); return; }
        if (location.hash === '#/job/' + id) jobPage(id);
      };
      pollTimer = setTimeout(poll, 2500);
    }
  }


  // ───────────────────────────────────────────── Xush kelibsiz (birinchi kirish) va Profil
  const AUTH_ERRORS = {
    cancelled: 'Kirish bekor qilindi.', state: 'Kirish seansi eskirgan. Qaytadan urinib ko‘ring.',
    google_failed: 'Google bilan kirib bo‘lmadi. Birozdan keyin qayta urining.', email: 'Google akkauntingizdagi email tasdiqlanmagan.',
    google_off: 'Google bilan kirish hozircha yoqilmagan.', rate: 'Juda ko‘p urinish. Bir daqiqadan keyin qayta urining.',
    google_taken: 'Bu Google akkaunt boshqa akkauntga ulangan.', has_google: 'Sizga allaqachon Google akkaunt ulangan.', auth: 'Avval saytga kiring.'};

  function authErrorToast() {
    const q = new URLSearchParams(location.search), h = (location.hash.split('?')[1] || '');
    const code = q.get('auth_error') || new URLSearchParams(h).get('auth_error');
    if (!code) return;
    E.toast(AUTH_ERRORS[code] || 'Kirishda xatolik yuz berdi.');
    const clean = location.pathname + location.hash.split('?')[0];
    try { history.replaceState(null, '', clean); } catch (e) { /* muhim emas */ }
  }

  function langBlock(current, id) {
    return `<div class="bigl" id="${id}">${E.langs().map((l) => `<button type="button" class="chip ${l.key === current ? 'on' : ''}" data-lang="${l.key}">${l.name}</button>`).join('')}</div>`;
  }

  async function welcome() {
    const cfgMe = await E.me(true);
    if (!cfgMe) { view.innerHTML = ''; return loginCard(); }
    view.innerHTML = `<div class="card panel welcome">
      <h2>Xush kelibsiz!</h2>
      <p style="color:#4A5272;margin:0 0 6px">Hisobingiz ochildi. Qulay tilni tanlang va ismingizni tekshiring: ism taqdimot muqovasiga yoziladi.</p>
      ${langBlock(E.lang(), 'w-langs')}
      <div style="text-align:left"><label class="lab" for="w-name">Ismingiz</label>
        <input class="fld" id="w-name" maxlength="80" value="${E.esc(cfgMe.name)}"></div>
      <button class="btn block" id="w-go" style="margin-top:18px">Davom etish</button>
      <p class="hint" style="margin-top:12px">Telegramni keyinroq profilingizdan ulashingiz mumkin: balans va hujjatlaringiz birlashadi.</p></div>`;
    document.getElementById('w-langs').onclick = (e) => {
      const b = e.target.closest('[data-lang]'); if (!b) return;
      E.setLang(b.dataset.lang);
      document.querySelectorAll('#w-langs [data-lang]').forEach((x) => x.classList.toggle('on', x === b));
    };
    document.getElementById('w-go').onclick = async () => {
      const btn = document.getElementById('w-go'); btn.disabled = true;
      try {
        await E.api('/profile', {json: {name: document.getElementById('w-name').value, language: E.lang()}});
        await refreshBalance();
        location.href = '/#yaratish';
      } catch (e) { btn.disabled = false; E.toast(e.message); }
    };
  }

  async function profile() {
    view.innerHTML = '<span class="spin"></span>';
    let data;
    try { data = (await E.api('/profile')).profile; } catch (e) {
      if (e.code === 'auth' || e.status === 401) { view.innerHTML = ''; return loginCard(); }
      view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return;
    }
    const tgRow = data.telegram
      ? `<div class="prow"><div class="who"><span class="ic">${E.TG.replace('currentColor', '#229ED9')}</span><div><b>Telegram</b><small>${data.username ? '@' + E.esc(data.username) : 'Ulangan'}</small></div></div><span class="pill ok">Ulangan</span></div>`
      : `<div class="prow"><div class="who"><span class="ic">${E.TG.replace('currentColor', '#229ED9')}</span><div><b>Telegram</b><small>Ulanmagan: fayl Telegramga ham keladi, bot bilan umumiy balans</small></div></div><button type="button" class="btn sm out" id="p-tg">Telegramni ulash</button></div>`;
    const gRow = data.google
      ? `<div class="prow"><div class="who"><span class="ic">${E.GOOGLE_G}</span><div><b>Google</b><small>${E.esc(data.email)}</small></div></div><span class="pill ok">Ulangan</span></div>`
      : `<div class="prow"><div class="who"><span class="ic">${E.GOOGLE_G}</span><div><b>Google</b><small>Ulanmagan</small></div></div>${data.google_enabled ? '<a class="btn sm out" id="p-g" href="#">Google ni ulash</a>' : '<span class="pill soon">Tez orada</span>'}</div>`;
    view.innerHTML = `<div class="profile">
      <div class="card panel"><b style="font-size:18px">Profil</b>
        <div style="margin-top:16px"><label class="lab" for="p-name">Ism</label>
          <div class="row"><input class="fld" id="p-name" maxlength="80" value="${E.esc(data.name)}" style="flex:1;min-width:180px"><button class="btn sm" id="p-save" type="button">Saqlash</button></div></div>
        <div style="margin-top:20px"><div class="lab">Til</div>${langBlock(data.language, 'p-langs')}
          <div class="hint" style="margin-top:-4px">Sayt va bot shu tilda ochiladi.</div></div>
        <div style="margin-top:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
          <span><span class="hint" style="margin:0">Balans</span> <b>${E.fmt(data.balance)} so‘m</b></span>
          <a class="btn sm out" href="#/wallet">Hamyonni to‘ldirish</a></div>
      </div>
      <div class="card panel"><b style="font-size:18px">Ulangan akkauntlar</b>
        <div style="margin-top:6px">${gRow}${tgRow}</div>
        <div id="p-note" style="margin-top:10px"></div>
        <button class="btn out-bad block" id="p-out" type="button" style="margin-top:16px">Chiqish</button>
        <div class="hint" style="margin-top:8px">Telefon boshqalar bilan umumiy bo‘lsa, ishni tugatgach chiqib qo‘ying.</div>
      </div></div>`;
    const $ = (x) => document.getElementById(x);
    $('p-save').onclick = async () => {
      try { await E.api('/profile', {json: {name: $('p-name').value}}); await refreshBalance(); E.toast('Saqlandi'); }
      catch (e) { E.toast(e.message); }
    };
    $('p-langs').onclick = async (e) => {
      const b = e.target.closest('[data-lang]'); if (!b) return;
      document.querySelectorAll('#p-langs [data-lang]').forEach((x) => x.classList.toggle('on', x === b));
      await E.chooseLang(b.dataset.lang);
      E.toast('Til saqlandi');
    };
    $('p-out').onclick = () => E.logout();
    if ($('p-g')) $('p-g').onclick = (e) => { e.preventDefault(); location.href = '/api/v1/auth/google/start?intent=attach&lang=' + E.lang(); };
    if ($('p-tg')) $('p-tg').onclick = async () => {
      const note = $('p-note'); note.innerHTML = '<span class="spin"></span>';
      let link;
      try { link = await E.api('/profile/telegram-link', {method: 'POST'}); } catch (e) { note.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return; }
      note.innerHTML = `<div class="note wait">Telegramda botni oching va <b>Start</b> hamda «Ha, ulash» tugmasini bosing. Bu sahifa o‘zi yangilanadi. <a class="link" target="_blank" rel="noopener" href="${E.esc(link.url)}">Botni ochish</a></div>`;
      window.open(link.url, '_blank', 'noopener');
      const until = Date.now() + link.expires_in * 1000;
      const check = async () => {
        if (location.hash !== '#/profile') return;
        try {
          const d = (await E.api('/profile')).profile;
          if (d.telegram) { await refreshBalance(); E.toast('Telegram ulandi'); return profile(); }
        } catch (e) { /* tarmoq: keyingi urinishda */ }
        if (Date.now() < until) pollTimer = setTimeout(check, 3000);
      };
      pollTimer = setTimeout(check, 3000);
    };
  }

  function loginCard() {
    view.innerHTML = `<div class="card panel" style="max-width:520px;margin:20px auto;text-align:center">
      <h2 style="margin:0 0 8px">Kirish yoki ro‘yxatdan o‘tish</h2>
      <p style="color:#4A5272;margin:0 0 18px">Google yoki Telegram bilan kiring. Hisobingiz bo‘lmasa, birinchi kirishda o‘zi ochiladi.</p>
      <button class="btn" id="lg">Davom etish</button></div>`;
    document.getElementById('lg').onclick = () => E.login();
    E.header('app');
  }

  // ─────────────────────────────────────────────────────────── Hujjatlarim
  async function docs() {
    view.innerHTML = '<span class="spin"></span>';
    async function load() {
      let data;
      try { data = await E.api('/jobs'); } catch (e) { view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return; }
      const jobs = data.jobs;
      const active = jobs.some((j) => j.status === 'queued' || j.status === 'running');
      view.innerHTML = `<div id="pend"></div>
        <div class="card" style="overflow:hidden">
          <div style="padding:18px 20px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
            <b style="font-size:18px">Hujjatlarim</b>
            <span class="hint" style="margin:0">Fayllar ${data.ttl_days || 3} kun saqlanadi, keyin o‘chiriladi.</span>
          </div>
          ${jobs.length ? jobs.map(jobRow).join('') : `<div style="padding:34px 20px;text-align:center;color:var(--mute)">Hali buyurtma yo‘q. <a class="link" href="/#yaratish">Birinchi taqdimotni yarating</a></div>`}
        </div>`;
      view.querySelectorAll('[data-tg]').forEach((el) => {
        const j = jobs.find((x) => x.id === el.dataset.tg); if (j) E.tgBox(j, el, catalog.bot);
      });
      if (active) pollTimer = setTimeout(async () => { await refreshBalance(); load(); }, 3000);
      else pendingBanner(document.getElementById('pend'), null);
    }
    load();
  }

  function jobRow(j) {
    let status = '', action = '';
    if (j.status === 'done') {
      status = `<span class="pill ok">Tayyor</span> <span class="hint">${E.leftText(j.expires_at)}</span>` +
        (j.ready && me && me.telegram ? `<div class="hint" style="margin-top:6px" data-tg="${E.esc(j.id)}"></div>` : '');
      action = j.ready ? `<a class="btn sm" href="/api/v1/jobs/${E.esc(j.id)}/file">Yuklab olish</a>` : '';
    } else if (j.status === 'failed') {
      status = `<span class="pill bad">Bajarilmadi</span><div class="hint" style="margin-top:6px">${E.esc(j.error)}</div>`;
    } else {
      status = `<span class="pill wait">${E.esc(j.stage_text || 'Tayyorlanmoqda')}</span><div class="bar"><i style="width:${Math.max(4, j.progress)}%"></i></div>`;
    }
    const open = (E.hasView(j.kind) && j.status !== 'failed') ? `<a class="btn sm out" href="#/job/${E.esc(j.id)}">${j.status === 'done' ? 'Ko‘rish' : 'Ochish'}</a> ` : '';
    return `<div class="job"><div><div class="t">${E.esc(j.title)}</div><div class="hint" style="margin:2px 0 0">${E.esc(kindLabel(j.kind))} · ${E.fmt(j.price)} so‘m</div></div><div>${status}</div><div>${open}${action}</div></div>`;
  }
  // Oddiy taqdimot endi katalogda yo'q, lekin eski buyurtmalar ro'yxatda nom bilan ko'rinsin.
  function kindLabel(k) { const f = (catalog.kinds || []).find((x) => x.key === k); return f ? f.label : k === 'simple_presentation' ? 'Taqdimot (chiroyli orqa fonlar)' : k === 'store_item' ? 'Tayyor ish' : k; }

  // ───────────────────────────────────────────────────────────────── Hamyon
  // To'lovni kutayotgan buyurtma: hamyon va «Hujjatlarim» tepasida eslatma; to'lov tushib, buyurtma o'zi
  // boshlanganda — o'sha buyurtmaga o'tadi.
  const jobHref = (j) => E.hasView(j.kind) ? '#/job/' + j.id : '#/docs';
  async function pendingBanner(box, onMissing) {
    let d;
    try { d = await E.api('/pending'); } catch (e) { return null; }
    if (d.started) {
      box.innerHTML = `<div class="note ok" style="margin-bottom:14px"><span>✅ To‘lov tushdi — «${E.esc(d.started.title)}» tayyorlanmoqda.</span> <a class="link" href="${jobHref(d.started)}">Ko‘rish</a></div>`;
      return d;
    }
    if (!d.pending) { box.innerHTML = ''; return d; }
    const p = d.pending;
    box.innerHTML = `<div class="note wait" style="margin-bottom:14px">🧾 <b>«${E.esc(p.title)}»</b> buyurtmangiz saqlandi (${E.fmt(p.price)} so‘m). ` +
      (p.missing ? `<span>Yana <b>${E.fmt(p.missing)} so‘m</b> to‘lang — to‘lov tushishi bilan buyurtma o‘zi boshlanadi.</span>` : '<span>Buyurtma boshlanmoqda…</span>') +
      ` <button type="button" class="link" id="pend-x">Bekor qilish</button></div>`;
    document.getElementById('pend-x').onclick = async () => {
      try { await E.api('/pending', {method: 'DELETE'}); } catch (e) { /* baribir yashiramiz */ }
      box.innerHTML = '';
    };
    if (p.missing && onMissing) onMissing(p.missing);
    // To'lov boshqa joyda (Click ilovasi, chek) tushsa ham sahifa o'zi yangilansin.
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async function check() {
      if (!document.body.contains(box)) return;
      let n;
      try { n = await E.api('/pending'); } catch (e) { pollTimer = setTimeout(check, 5000); return; }
      if (n.started) { await refreshBalance(); location.hash = jobHref(n.started); return; }
      if (n.pending) pollTimer = setTimeout(check, 4000);
    }, 4000);
    return d;
  }

  // Do'kondagi tayyor ishni balansdan sotib olish (sayt rejimi): fayl «Hujjatlarim» ga va botga keladi.
  async function buyPage(code) {
    setTab('docs');
    view.innerHTML = '<span class="spin"></span>';
    let d;
    try { d = await E.api('/store/' + encodeURIComponent(code)); }
    catch (e) {
      if (e.code === 'auth' || e.status === 401) { view.innerHTML = ''; return loginCard(); }
      view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div><p><a class="link" href="/shop">← Tayyor mavzular</a></p>`; return;
    }
    const it = d.item, enough = d.owned || d.balance >= it.price;
    view.innerHTML = `<div class="card panel" style="max-width:560px;margin:10px auto">
        <div class="hint" style="margin:0 0 6px">🛒 Tayyor ish${it.kind ? ' · ' + E.esc(it.kind) : ''}</div>
        <h2 style="margin:0 0 10px">${E.esc(it.title)}</h2>
        ${it.pages ? `<p class="hint" style="margin:0 0 8px">${it.pages} ${it.file_type === 'docx' ? 'varaq' : 'slayd'}</p>` : ''}
        <div class="row" style="justify-content:space-between;margin:14px 0"><span>Narxi</span><b>${d.owned ? 'Sotib olingan' : E.fmt(it.price) + ' so‘m'}</b></div>
        ${d.owned ? '' : `<div class="row" style="justify-content:space-between;margin:0 0 14px"><span>Balansingiz</span><b>${E.fmt(d.balance)} so‘m</b></div>`}
        <div id="b-out"></div>
        ${enough ? `<button type="button" class="btn block" id="b-go">${d.owned ? 'Qayta yuklab olish' : 'Balansdan sotib olish'}</button>`
          : `<div class="note wait">Yetmaydi: yana <b>${E.fmt(it.price - d.balance)} so‘m</b> kerak.</div>
             <a class="btn block" href="#/wallet" style="margin-top:10px">💳 Balansni to‘ldirish</a>`}
        <p class="hint" style="margin-top:12px">Fayl «Hujjatlarim» da 72 soat turadi va Telegramga ham yuboriladi.</p>
        <p><a class="link" href="/shop">← Tayyor mavzular</a></p></div>`;
    const go = document.getElementById('b-go');
    if (go) go.onclick = async () => {
      go.disabled = true; document.getElementById('b-out').innerHTML = '<span class="spin"></span>';
      try {
        await E.api('/store/' + encodeURIComponent(code) + '/buy', {method: 'POST'});
        await refreshBalance(); E.toast('Tayyor: fayl «Hujjatlarim» da'); location.hash = '#/docs';
      } catch (e) {
        go.disabled = false;
        document.getElementById('b-out').innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`;
        if (e.code === 'no_balance') { location.hash = '#/wallet'; }
      }
    };
  }

  async function wallet() {
    view.innerHTML = '<span class="spin"></span>';
    let w;
    try { w = await E.api('/wallet'); } catch (e) { view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return; }
    const receipt = w.methods.find((m) => m.key === 'receipt');
    const click = w.methods.find((m) => m.key === 'click' && m.enabled);
    const payme = w.methods.find((m) => m.key === 'payme' && m.enabled);
    const uzum = w.methods.find((m) => m.key === 'uzum' && m.enabled);
    const online = click || payme || uzum;
    // Admin kartaga to'lovni vaqtincha o'chirgan bo'lsa (masalan, kechasi) — faqat Click/Payme/Uzum qoladi.
    const cardOn = !!(receipt && receipt.enabled);
    let amount = 0, started = '';
    const stamp = () => new Date().toLocaleString('sv-SE', {timeZone: 'Asia/Tashkent'}).replace(' ', 'T');

    view.innerHTML = `<div id="pend"></div>
      <div class="cols">
        <div class="card panel wallet">
          <div class="row" style="justify-content:space-between"><b class="wt">Balansni to‘ldirish</b><span class="bal">${E.fmt(w.balance)} so‘m</span></div>

          <div class="ws"><div class="lab">1. Summani tanlang</div>
            <div class="amts" id="presets">${w.presets.map((p) => `<button type="button" class="chip" data-v="${p}">${E.fmt(p)}</button>`).join('')}
              <input class="fld" id="amount" inputmode="numeric" placeholder="Boshqa summa"></div></div>

          ${online && cardOn ? `<div class="ws"><div class="lab">2. To‘lov usulini tanlang</div>
            <div class="paychoice">
              <button type="button" class="payopt" data-way="online"><b class="pl-row">${[click && 'click.svg', payme && 'payme.png', uzum && 'uzum.png'].filter(Boolean).map((f) => `<img class="pl" src="/static/pay/${f}" alt="" width="22" height="22">`).join('')} ${[click && 'Click', payme && 'Payme', uzum && 'Uzum'].filter(Boolean).join(' / ')}</b>
                <span class="hint">Avtomatik · chek kerak emas</span></button>
              <button type="button" class="payopt" data-way="card"><b>🏦 Kartaga o‘tkazma</b>
                <span class="hint">Chek yuklanadi</span></button>
            </div></div>

          ` : ''}
          ${online ? `<div id="way-online"${cardOn ? ' hidden' : ''}>
            <div class="ws"><div class="lab">${cardOn ? '3' : '2'}. To‘lov tizimini tanlang</div>
              <div class="paybtns">${click ? '<button type="button" class="paybtn" id="click-pay"><img src="/static/pay/click.svg" alt="" width="26" height="26">Click</button>' : ''}${payme ? '<button type="button" class="paybtn" id="payme-pay"><img src="/static/pay/payme.png" alt="" width="26" height="26">Payme</button>' : ''}${uzum ? '<button type="button" class="paybtn" id="uzum-pay"><img src="/static/pay/uzum.png" alt="" width="26" height="26">Uzum</button>' : ''}</div>
              <div id="c-out"></div>
              <div class="hint wn">✅ Chek yuborish shart emas: to‘lov tugagach summa hisobingizga o‘zi tushadi.</div></div>
          </div>` : ''}

          ${cardOn ? '' : `<div class="note wait">🏦 ${E.esc(receipt ? receipt.note : '')}</div>`}
          <div id="way-card"${online || !cardOn ? ' hidden' : ''}>
            <div class="ws"><div class="lab">${online ? '3' : '2'}. Pulni shu kartalardan biriga o‘tkazing</div>
              ${receipt.cards.map((c) => `<div class="cardno"><span>${E.esc(c)}</span><button type="button" class="link" data-copy="${E.esc(c.replace(/ /g, ''))}">Nusxalash</button></div>`).join('')}
              <div class="hint">Qabul qiluvchi: ${E.esc(receipt.owner)}</div></div>

            <div class="ws"><div class="lab">${online ? '4' : '3'}. To‘lov chekini yuklang</div>
              <label class="drop" id="drop"><span class="btn">📎 Chekni yuklash</span>
                <span class="hint">Chek yuklanmasa pul hisobga tushmaydi</span>
                <input type="file" id="file" accept="image/jpeg,image/png,image/webp,.pdf" hidden></label>
              ${online ? '<div class="hint wn">Kartaga Click yoki Payme ilovasidan o‘tkazsangiz ham, chekni yuklang.</div>' : ''}
              <div id="r-out"></div></div>
          </div>
        </div>

        <div class="card panel">
          <b style="font-size:17px">So‘nggi to‘lovlar</b>
          ${w.history.length ? `<table class="hist" style="margin-top:8px"><tr><th>Sana</th><th>Summa</th><th>Holat</th></tr>${w.history.map((h) => `<tr><td>${E.esc(h.created_at)}</td><td>${E.fmt(h.amount)}</td><td>${statusPill(h.status)}</td></tr>`).join('')}</table>`
            : '<p class="hint" style="margin-top:10px">Hali to‘lov yo‘q.</p>'}
          <div class="note wait" style="margin-top:18px">Chek tekshirilgach summa hisobga qo‘shiladi. Admin tasdig‘i kerak bo‘lsa, natija Telegramga ham keladi.</div>
          <p class="hint" style="margin-top:14px"><a href="/tolov-va-qaytarish" target="_blank">To‘lov va qaytarish tartibi</a> · <a href="/oferta" target="_blank">Ommaviy oferta</a> · <a href="/xavfsizlik" target="_blank">To‘lov xavfsizligi</a></p>
        </div>
      </div>`;

    const $ = (id) => document.getElementById(id);
    function setAmount(v, fromPreset) {
      amount = v; started = v ? stamp() : '';
      $('amount').value = fromPreset ? '' : $('amount').value;
      document.querySelectorAll('#presets .chip').forEach((c) => c.classList.toggle('on', parseInt(c.dataset.v, 10) === v));
    }
    $('presets').onclick = (e) => { const b = e.target.closest('.chip'); if (b) setAmount(parseInt(b.dataset.v, 10), true); };
    pendingBanner($('pend'), (missing) => { setAmount(missing, false); $('amount').value = String(missing); });
    $('amount').oninput = (e) => setAmount(parseInt(e.target.value.replace(/\D/g, ''), 10) || 0, false);
    view.querySelectorAll('[data-copy]').forEach((b) => (b.onclick = () => E.copy(b.dataset.copy)));
    // To'lov usuli: avtomatik (Click/Payme/Uzum — chek kerak emas) yoki kartaga o'tkazma (chek bilan). Tanlanmagan
    // usulning qadamlari ko'rinmaydi — mijoz Click bilan to'lab chek yuklamaydi, kartaga o'tkazib Click'ni kutmaydi.
    const way = (w) => {
      view.querySelectorAll('.payopt').forEach((b) => b.classList.toggle('on', b.dataset.way === w));
      $('way-online').hidden = w !== 'online'; $('way-card').hidden = w !== 'card' || !cardOn;
      $('way-' + w).scrollIntoView({behavior: 'smooth', block: 'nearest'});
    };
    view.querySelectorAll('.payopt').forEach((b) => (b.onclick = () => way(b.dataset.way)));
    const payOnline = (path) => async () => {
      if (!amount) { $('c-out').innerHTML = '<div class="note bad">Avval summani tanlang yoki kiriting.</div>'; return; }
      $('c-out').innerHTML = '<span class="spin"></span>';
      try { location.href = (await E.api(path, {json: {amount}})).url; }
      catch (e) { $('c-out').innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; }
    };
    if (click) $('click-pay').onclick = payOnline('/wallet/click');
    if (payme) $('payme-pay').onclick = payOnline('/wallet/payme');
    if (uzum) $('uzum-pay').onclick = payOnline('/wallet/uzum');

    async function send(file) {
      if (!amount) { $('r-out').innerHTML = '<div class="note bad">Avval summani tanlang yoki kiriting.</div>'; return; }
      // Faqat rasm yoki PDF, 5 MB gacha — og'ir yoki boshqa turdagi fayl serverga yuklanmaydi. Kamerada olingan katta
      // rasm (25 MB gacha) yuborishdan oldin telefonning o'zida kichraytiriladi.
      const shrinkable = /^image\/(jpeg|png|webp)$/.test(file.type || '');
      if (file.size > (shrinkable ? 25 : 5) * 1024 * 1024) { $('r-out').innerHTML = '<div class="note bad">Fayl 5 MB dan katta.</div>'; $('file').value = ''; return; }
      if (!/\.(jpe?g|png|webp|heic|heif|pdf)$/i.test(file.name || '') && !/^image\/(jpeg|png|webp|heic|heif)$|^application\/pdf$/.test(file.type || '')) {
        $('r-out').innerHTML = '<div class="note bad">Chek sifatida faqat rasm (JPG, PNG) yoki PDF qabul qilinadi.</div>'; $('file').value = ''; return;
      }
      $('r-out').innerHTML = '<span class="spin"></span> &nbsp;Chek tekshirilmoqda…';
      // Fayl avval xotiraga o'qiladi: Android'da galereya/bulutdan tanlangan rasm yuborish paytida o'qilmay qolsa,
      // brauzer buni «aloqa yo'q» deb ko'rsatardi. Endi o'qib bo'lmasa — aniq sabab aytiladi.
      let blob, fname = file.name || 'chek.jpg';
      try { blob = new Blob([await file.arrayBuffer()], {type: file.type || ''}); }
      catch (e) {
        $('r-out').innerHTML = '<div class="note bad">Faylni o‘qib bo‘lmadi. Chekni qayta tanlang: skrinshot yoki telefon xotirasidagi rasm bo‘lsin.</div>';
        $('file').value = ''; return;
      }
      // 2 MB dan katta rasm — eng uzun tomoni 2400 px gacha JPEG (yozuvlar o'qiladi, yuklash sekin internetda ham tez).
      if (shrinkable && blob.size > 2 * 1024 * 1024) {
        try {
          const bmp = await createImageBitmap(blob);
          const k = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
          const cv = document.createElement('canvas');
          cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k);
          cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);
          const small = await new Promise((ok) => cv.toBlob(ok, 'image/jpeg', 0.9));
          if (small && small.size < blob.size) { blob = small; fname = fname.replace(/\.\w+$/, '') + '.jpg'; }
        } catch (e) { /* kichraytirib bo'lmadi — asl fayl yuboriladi */ }
      }
      if (blob.size > 5 * 1024 * 1024) { $('r-out').innerHTML = '<div class="note bad">Fayl 5 MB dan katta.</div>'; $('file').value = ''; return; }
      const nonce = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      const post = () => {
        const form = new FormData();
        form.append('amount', String(amount)); form.append('started', started); form.append('nonce', nonce);
        form.append('file', blob, fname);
        return E.api('/wallet/receipt', {form});
      };
      // Ulanish uzilsa (mijoz boshqa ilovaga o'tdi, tarmoq almashdi) — sahifa o'zi qayta yuboradi. O'sha `nonce`
      // bilan server yangi tekshiruv boshlamaydi, chek adminga ikki marta bormaydi.
      const again = async (fn) => {
        for (let i = 0; ; i++) {
          try { return await fn(); }
          catch (e) {
            if (!['network', 'bad_reply'].includes(e.code) || i >= 4) throw e;
            await new Promise((ok) => setTimeout(ok, [2000, 4000, 8000, 12000][i]));
          }
        }
      };
      try {
        let r = await again(post);
        // Tekshiruv uzoq davom etsa — natija alohida so'raladi (Cloudflare 100 soniyada ulanishni uzadi).
        for (let n = 0; r.checking && n < 20; n++) r = await again(() => E.api('/wallet/receipt/' + encodeURIComponent(r.check)));
        if (r.checking) throw new Error('Chek hali tekshirilmoqda. Bir necha daqiqadan keyin balansingizni tekshiring.');
        const cls = (r.credited || r.verdict === 'auto_paid') ? 'ok' : (r.pending ? 'wait' : 'bad');
        $('r-out').innerHTML = `<div class="note ${cls}" style="white-space:pre-line">${E.esc(r.message || 'Qabul qilindi')}</div>`;
        if (r.credited) { await refreshBalance(); wallet(); }
        else me.balance = r.balance;
      } catch (e) { $('r-out').innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; }
      $('file').value = '';
    }
    $('file').onchange = (e) => { if (e.target.files[0]) send(e.target.files[0]); };
    const drop = $('drop');
    ['dragenter', 'dragover'].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.add('over'); }));
    ['dragleave', 'drop'].forEach((n) => drop.addEventListener(n, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
    drop.addEventListener('drop', (e) => {
      const fs = e.dataTransfer.files;
      if (fs.length > 1) { $('r-out').innerHTML = '<div class="note bad">Faqat bitta chek faylini yuboring.</div>'; return; }
      if (fs[0]) send(fs[0]);
    });
  }
  function statusPill(s) {
    return s === 'approved' ? '<span class="pill ok">Tasdiqlandi</span>' : s === 'rejected' ? '<span class="pill bad">Rad etildi</span>' : '<span class="pill wait">Kutilmoqda</span>';
  }

  // ───────────────────────────────────────────────────────────────── boshlash
  (async function init() {
    me = await E.me();
    authErrorToast();
    if (!me) { loginCard(); return; }
    try { catalog = await E.api('/catalog'); } catch (e) { view.innerHTML = `<div class="note bad">${E.esc(e.message)}</div>`; return; }
    E.header('app');
    window.addEventListener('hashchange', route);
    route();
  })();
})();
