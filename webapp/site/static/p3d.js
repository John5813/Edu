// 3D Slides — havola orqali ko'rish (/p/<token>): slaydlar, slayd-shou (butun ekran) va 3D Morph.
//
// Har slayd: sahifa surati (modellar zaxira rasmi bilan) va 3D modelli slaydda — modelsiz fon + jonli modellar
// (static/g3d/m3d.js, PowerPoint kamerasi qiymatlari bilan). Morph: keyingi slaydda xuddi shu nomli (!!m_...) model
// bo'lsa — ramka, burilish, kamera va masshtab ~2 s da silliq o'tadi; yo'qolgan model so'nadi, yangisi paydo bo'ladi.
// Matn va fon morf bo'lmaydi — rasmlar ~0.7 s da almashadi. WebGL bo'lmasa — faqat rasmlar.
(function () {
  'use strict';
  var D = JSON.parse(document.getElementById('pv-data').textContent);
  var S = D.slides, T = D.t, BASE = D.base;
  var MORPH = 2000, FADE = 700;
  var pv = document.getElementById('pv'), stage = document.getElementById('pv-stage'), wrap = document.getElementById('pv-wrap');
  var bg = document.getElementById('pv-bg'), layer = document.getElementById('pv-m3');
  var cur = -1, views = [], trans = null, mod = null, gl = false, ready = {}, pre = {};

  function url(p) { return BASE + p; }
  function $$(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }

  // ───────────── o'lcham: slayd 16:9 (yoki taqdimot nisbati) — oynaga to'liq sig'adi
  function fit() {
    var r = +D.ratio || 16 / 9, w = wrap.clientWidth, h = wrap.clientHeight;
    var cs = getComputedStyle(wrap), pw = w - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight),
      ph = h - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    var sw = Math.max(80, Math.min(pw, ph * r));
    stage.style.width = Math.floor(sw) + 'px';
    stage.style.height = Math.floor(sw / r) + 'px';
    stage.style.aspectRatio = 'auto';
    views.forEach(function (v) { if (v.view) v.view.resize(pxOf(v.pose)); });
  }
  function pxOf(p) { return Math.max(16, p.w * stage.clientWidth); }

  // ───────────── 3D: WebGL bormi, m3d.js yuklanadi (bo'lmasa — rasmlar bilan ishlaydi)
  function hasGL() {
    try { var c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); }
    catch (e) { return false; }
  }
  var anyModels = S.some(function (s) { return s.models && s.models.length; });
  var modP = anyModels && hasGL() ? import(D.m3d).then(function (m) { mod = m; gl = true; return m; }, function () { return null; }) : Promise.resolve(null);

  function glbUrl(m) { return url(m.glb); }
  function loadGlb(m) {
    var u = glbUrl(m);
    return modP.then(function (md) {
      if (!md) throw new Error('no3d');
      return md.load(u).then(function () { ready[u] = true; });
    });
  }
  function slideReady(s) { return gl && s.models.length && s.bare && s.models.every(function (m) { return ready[glbUrl(m)]; }); }
  function img(src) {
    if (!pre[src]) { var im = new Image(); im.decoding = 'async'; im.src = src; pre[src] = im; }
    return pre[src];
  }
  function preload(i) {
    var s = S[i]; if (!s) return;
    img(url(s.shot));
    if (s.bare) img(url(s.bare));
    if (s.models.length) s.models.forEach(function (m) { loadGlb(m).catch(function () {}); });
  }

  // ───────────── Morph: oraliq holat
  function ease(t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function arr(a, b, t, n, def) {
    var out = []; a = a || []; b = b || [];
    for (var k = 0; k < n; k++) out.push(lerp(a[k] == null ? def : a[k], b[k] == null ? def : b[k], t));
    return out;
  }
  function angle(a, b, t) { var d = ((b - a) % 360 + 540) % 360 - 180; return a + d * t; }
  function mix(a, b, t) {
    var ca = a.camera || {}, cb = b.camera || {};
    return {
      x: lerp(a.x, b.x, t), y: lerp(a.y, b.y, t), w: lerp(a.w, b.w, t), h: lerp(a.h, b.h, t),
      rot: [0, 1, 2].map(function (k) { return angle((a.rot || [])[k] || 0, (b.rot || [])[k] || 0, t); }),
      camera: {x: lerp(ca.x || 0, cb.x || 0, t), y: lerp(ca.y || 0, cb.y || 0, t), z: lerp(ca.z || 2, cb.z || 2, t), fov: lerp(ca.fov || 45, cb.fov || 45, t)},
      mpu: lerp(a.mpu || 1, b.mpu || 1, t), pre: arr(a.pre, b.pre, t, 3, 0), post: arr(a.post, b.post, t, 3, 0), scale: arr(a.scale, b.scale, t, 3, 1)
    };
  }
  function place(v, p) {
    v.pose = p;
    var st = v.box.style;
    st.left = (p.x * 100) + '%'; st.top = (p.y * 100) + '%'; st.width = (p.w * 100) + '%'; st.height = (p.h * 100) + '%';
  }
  function makeView(m, hidden) {
    var box = document.createElement('div');
    box.className = 'pv-mdl' + (hidden ? ' hide' : '');
    layer.appendChild(box);
    var v = {name: m.name, glb: m.glb, box: box, view: null, pose: m};
    place(v, m);
    v.ready = mod.view(box, Object.assign({}, m, {url: glbUrl(m)}), {fill: true}).then(function (w) {
      if (v.dead) { w.dispose(); return v; }
      v.view = w; w.resize(pxOf(v.pose)); w.setPose(v.pose); return v;
    }).catch(function () { v.bad = true; return v; });
    return v;
  }
  function kill(v) {
    v.dead = true;
    if (v.view) { try { v.view.dispose(); } catch (e) {} v.view = null; }
    v.box.remove();
  }
  function clearViews() { views.forEach(kill); views = []; }

  // ───────────── fon: ikki rasm qatlami (yangisi ustida paydo bo'ladi)
  function setBg(src, instant) {
    var top = bg.lastElementChild;
    if (top && top.getAttribute('src') === src && top.classList.contains('on')) return Promise.resolve();
    var im = document.createElement('img');
    im.alt = '';
    if (instant) im.className = 'now';
    im.src = src;
    bg.appendChild(im);
    var shown = new Promise(function (ok) {
      var done = false, go = function () { if (done) return; done = true; ok(); };
      if (im.complete && im.naturalWidth) go(); else { im.onload = go; im.onerror = go; setTimeout(go, 2500); }
    });
    return shown.then(function () {
      if (!im.isConnected) return;
      void im.offsetWidth;
      im.classList.add('on');
      setTimeout(function () {
        // Shu orada yangi fon kelib, bu rasm allaqachon olib tashlangan bo'lsa — hech narsaga tegilmaydi
        // (aks holda tez almashtirishda hamma qatlam o'chib, fon qora qolardi).
        if (!im.isConnected) return;
        while (bg.firstElementChild && bg.firstElementChild !== im) bg.firstElementChild.remove();
      }, instant ? 30 : FADE + 60);
    });
  }

  // ───────────── slaydga o'tish
  function finish() { if (trans) trans.end(); }
  function go(i, instant) {
    i = Math.max(0, Math.min(S.length - 1, i));
    if (i === cur && !instant) return;
    finish();
    var from = cur, s = S[i];
    cur = i;
    counter();
    try { history.replaceState(null, '', '#' + (i + 1)); } catch (e) {}
    var live = slideReady(s);
    if (!live) {
      // Modellar hali yuklanmagan (yoki 3D yo'q): sahifa surati (modellar rasmi bilan); jonli modellar so'nadi.
      var old = views; views = [];
      old.forEach(function (v) { v.box.classList.add('hide'); setTimeout(function () { kill(v); }, FADE); });
      setBg(url(s.shot), instant || from < 0);
      if (s.models.length) upgrade(i);
      neighbours(i);
      return;
    }
    morph(s, instant || from < 0, S[from]);
    neighbours(i);
  }
  function neighbours(i) { preload(i + 1); preload(i - 1); setTimeout(function () { preload(i + 2); }, 1200); }

  // Rasm ko'rinib turibdi, modellar yuklangach — fon modelsiz fonga, ustida jonli modellar (bir paytda, miltillamaydi).
  function upgrade(i) {
    var s = S[i];
    Promise.all(s.models.map(loadGlb)).then(function () {
      if (cur !== i || trans) return;
      var bare = img(url(s.bare));
      var fresh = s.models.map(function (m) { return makeView(m, true); });
      var decoded = bare.decode ? bare.decode().catch(function () {}) : Promise.resolve();
      Promise.all(fresh.map(function (v) { return v.ready; }).concat([decoded])).then(function () {
        if (cur !== i || trans || fresh.some(function (v) { return v.bad; })) { fresh.forEach(kill); return; }
        clearViews(); views = fresh;
        setBg(url(s.bare), true);
        views.forEach(function (v) { v.box.style.transition = 'none'; v.box.classList.remove('hide'); void v.box.offsetWidth; v.box.style.transition = ''; });
      }, function () { fresh.forEach(kill); });
    }, function () {});
  }

  // Slayd tashqarisida kutib turgan nusxa (PowerPoint Morph shu joydan uchirib kiradi / shu joyga uchirib chiqaradi).
  function ghostOf(sl, m) {
    var g = (sl && sl.ghosts) || [];
    for (var k = 0; k < g.length; k++) if (g[k].name === m.name && g[k].glb === m.glb) return g[k];
    return null;
  }
  function morph(s, instant, prev) {
    var old = views, keep = [], fresh = [], pairs = [], outs = [];
    s.models.forEach(function (m) {
      var k = -1;
      for (var j = 0; j < old.length; j++) if (old[j] && old[j].name === m.name && old[j].glb === m.glb && old[j].view) { k = j; break; }
      if (k >= 0 && !instant) { pairs.push({v: old[k], a: old[k].pose, b: m}); keep.push(old[k]); old[k] = null; return; }
      var g = instant ? null : ghostOf(prev, m);
      // Oldingi slaydda tashqarida turgan bo'lsa — o'sha joyda (ko'rinmas) yaratiladi va ichkariga uchib kiradi.
      var v = makeView(g || m, !g);
      fresh.push(v); keep.push(v);
      if (g) pairs.push({v: v, a: g, b: m});
    });
    // Bu slaydda faqat tashqarida kutib turgan model — o'sha joyga uchib chiqadi (so'nmaydi).
    old.forEach(function (v, j) {
      var g = v && !instant && v.view ? ghostOf(s, v) : null;
      if (g) { pairs.push({v: v, a: v.pose, b: g}); outs.push(v); old[j] = null; }
    });
    var gone = old.filter(Boolean);
    views = keep;
    // Yangi modellarning WebGL oynasi (shader, muhit aksi) avval tayyorlanadi — aks holda shu ish birinchi kadrlarni
    // ushlab qolib, Morph sakrab o'tardi. Juda uzoq cho'zilsa (sekin qurilma) — kutmasdan boshlanadi.
    var all = Promise.race([
      Promise.all(fresh.map(function (v) { return v.ready; })),
      new Promise(function (ok) { setTimeout(ok, instant ? 8000 : 1500); })
    ]).then(function () {
      if (!fresh.some(function (v) { return v.bad; })) return true;
      // WebGL oynasi ochilmadi — shu slayd rasm bilan ko'rsatiladi.
      if (views === keep) { clearViews(); setBg(url(s.shot), true); }
      return false;
    });
    function reveal(v) { if (!v.dead && v.view) v.box.classList.remove('hide'); }
    if (instant) {
      gone.forEach(kill);
      all.then(function (ok) {
        if (!ok || views !== keep) return;
        setBg(url(s.bare), true);
        fresh.forEach(function (v) { v.box.style.transition = 'none'; reveal(v); void v.box.offsetWidth; v.box.style.transition = ''; });
        fresh.forEach(function (v) { if (!v.view) v.ready.then(reveal); });
      });
      return;
    }
    var raf = 0, done = false, started = false, last = 0, t = 0;
    var tr = trans = {
      end: function () {
        if (done) return; done = true;
        cancelAnimationFrame(raf);
        pairs.forEach(function (p) { place(p.v, p.b); if (p.v.view) { p.v.view.resize(pxOf(p.b)); p.v.view.setPose(p.b); } });
        gone.forEach(kill);
        outs.forEach(kill);
        if (views === keep) {
          if (!started) setBg(url(s.bare), true);
          fresh.forEach(function (v) { reveal(v); if (!v.view) v.ready.then(reveal); });
        }
        if (trans === tr) trans = null;
      }
    };
    function frame(now) {
      if (done) return;
      // Kadr orasidagi vaqt 100 ms dan oshsa (qurilma bir lahza band) — animatsiya sakramaydi, shu lahzaga to'xtaydi.
      if (last) t = Math.min(1, t + Math.min(now - last, 100) / MORPH);
      last = now;
      var e = ease(t);
      pairs.forEach(function (p) { var q = mix(p.a, p.b, e); place(p.v, q); if (p.v.view) p.v.view.setPose(q); });
      if (t >= 1) tr.end(); else raf = requestAnimationFrame(frame);
    }
    all.then(function (ok) {
      if (done || !ok) { if (!ok) tr.end(); return; }
      started = true;
      // Yo'qolgan modellar so'nadi, yangilari paydo bo'ladi, fon va matn almashadi, nomi bir xillari — yangi joyiga
      // silliq o'tadi (hammasi bir vaqtda boshlanadi).
      gone.forEach(function (v) { v.box.classList.add('hide'); });
      setBg(url(s.bare), false);
      fresh.forEach(function (v) { reveal(v); if (!v.view) v.ready.then(function () { if (!done || views === keep) reveal(v); }); });
      if (!pairs.length) { setTimeout(tr.end, FADE); return; }
      pairs.forEach(function (p) { if (p.v.view) p.v.view.resize(Math.max(pxOf(p.a), pxOf(p.b))); });
      raf = requestAnimationFrame(frame);
    });
  }

  function counter() {
    var label = (cur + 1) + ' / ' + S.length;
    $$('[data-n]').forEach(function (el) { el.textContent = label; });
    $$('[data-go="-1"]').forEach(function (b) { b.disabled = cur <= 0; });
    $$('[data-go="1"]').forEach(function (b) { b.disabled = cur >= S.length - 1; });
  }
  function step(d) { go(cur + d); }

  // ───────────── slayd-shou: Fullscreen API, iPhone'da (element uchun yo'q) — kengaytirilgan ko'rinish
  var showing = false, idleT = 0;
  function fsEl() { return document.fullscreenElement || document.webkitFullscreenElement; }
  function startShow() {
    if (showing) return;
    showing = true;
    pv.classList.add('show');
    var req = pv.requestFullscreen || pv.webkitRequestFullscreen;
    if (req) {
      try { var p = req.call(pv); if (p && p.catch) p.catch(function () {}); } catch (e) {}
    }
    wake();
    setTimeout(fit, 60);
  }
  function stopShow() {
    if (!showing) return;
    showing = false;
    pv.classList.remove('show', 'idle');
    clearTimeout(idleT);
    if (fsEl()) { var ex = document.exitFullscreen || document.webkitExitFullscreen; try { var p = ex.call(document); if (p && p.catch) p.catch(function () {}); } catch (e) {} }
    setTimeout(fit, 60);
  }
  function onFs() { if (!fsEl() && showing) stopShow(); setTimeout(fit, 60); }
  document.addEventListener('fullscreenchange', onFs);
  document.addEventListener('webkitfullscreenchange', onFs);
  function wake() {
    if (!showing) return;
    pv.classList.remove('idle');
    clearTimeout(idleT);
    idleT = setTimeout(function () { if (showing) pv.classList.add('idle'); }, 3000);
  }

  // ───────────── boshqaruv: klaviatura, bosish, surish
  document.getElementById('pv-play').addEventListener('click', startShow);
  document.getElementById('pv-exit').addEventListener('click', function (e) { e.stopPropagation(); stopShow(); });
  $$('[data-go]').forEach(function (b) {
    b.addEventListener('click', function (e) { e.stopPropagation(); step(+b.getAttribute('data-go')); wake(); });
  });
  document.addEventListener('keydown', function (e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    var k = e.key;
    if (k === 'ArrowRight' || k === 'ArrowDown' || k === 'PageDown' || k === ' ' || k === 'Spacebar' || k === 'Enter') { e.preventDefault(); step(1); }
    else if (k === 'ArrowLeft' || k === 'ArrowUp' || k === 'PageUp' || k === 'Backspace') { e.preventDefault(); step(-1); }
    else if (k === 'Home') { e.preventDefault(); go(0); }
    else if (k === 'End') { e.preventDefault(); go(S.length - 1); }
    else if (k === 'Escape' || k === 'Esc') stopShow();
    else if (k === 'f' || k === 'F') { if (showing) stopShow(); else startShow(); }
    else return;
    wake();
  });
  var touch = null, swiped = false;
  stage.addEventListener('touchstart', function (e) {
    var t = e.touches[0]; touch = t ? {x: t.clientX, y: t.clientY, at: Date.now()} : null; swiped = false;
  }, {passive: true});
  stage.addEventListener('touchend', function (e) {
    var t = e.changedTouches[0];
    if (!touch || !t) return;
    var dx = t.clientX - touch.x, dy = t.clientY - touch.y;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.3 && Date.now() - touch.at < 800) { swiped = true; step(dx < 0 ? 1 : -1); }
    touch = null;
  }, {passive: true});
  var downIdle = false, downType = 'mouse';
  stage.addEventListener('pointerdown', function (e) { downIdle = pv.classList.contains('idle'); downType = e.pointerType || 'mouse'; });
  stage.addEventListener('click', function (e) {
    if (swiped) { swiped = false; return; }
    if (e.target.closest && e.target.closest('button')) return;
    // Slayd-shouda telefon: yashirin boshqaruvga teginish avval uni ko'rsatadi; keyingi teginish — slayd almashadi.
    if (showing && downIdle && downType !== 'mouse') { downIdle = false; wake(); return; }
    var r = stage.getBoundingClientRect();
    step(e.clientX - r.left < r.width * 0.3 ? -1 : 1);
    wake();
  });
  pv.addEventListener('mousemove', wake);
  pv.addEventListener('touchstart', wake, {passive: true});
  window.addEventListener('resize', fit);
  window.addEventListener('orientationchange', function () { setTimeout(fit, 250); });
  window.addEventListener('hashchange', function () {
    var n = parseInt((location.hash || '').slice(1), 10);
    if (n >= 1 && n <= S.length && n - 1 !== cur) go(n - 1);
  });

  // Boshlanish: manzildagi #3 — o'sha slayd.
  fit();
  var start = parseInt((location.hash || '').slice(1), 10);
  go(start >= 1 && start <= S.length ? start - 1 : 0, true);
  modP.then(function (m) {
    if (!m && anyModels) { var h = document.getElementById('pv-hint'); if (h && !hasGL()) h.textContent = T.nogl; }
  });
  window.__pv = {go: go, cur: function () { return cur; }, views: function () { return views; }, trans: function () { return trans; }, showing: function () { return showing; }};
})();
