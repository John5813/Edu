# slides3d.cloud — qidiruv tizimlari (SEO)

Kod: `webapp/g3d_seo.py` (sahifalar, robots, sitemap), `webapp/g3d_seo_text.py` (10 tildagi matnlar),
`webapp/g3d_examples.py` + `tools/g3d_examples.py` (namuna taqdimotlar). Test: `test_g3d_seo.py`.

## Sahifalar

| Turi | Manzillar |
|---|---|
| Bosh sahifa (ilova + server matni) | `/` (en, x-default), `/ru/`, `/uz/`, `/kk/`, `/es/`, `/de/`, `/pl/`, `/tr/`, `/fr/`, `/it/` |
| Kalit so'z sahifalari (bir guruh, hreflang) | `/3d-presentation-maker`, `/ru/3d-prezentaciya`, `/uz/3d-taqdimot`, `/kk/3d-prezentaciya`, `/es/presentacion-3d`, `/de/3d-praesentation`, `/pl/prezentacja-3d`, `/tr/3d-sunum` |
| Yakka sahifalar | `/powerpoint-3d-models`, `/uz/3d-slayd` |
| Namunalar | `/examples/`, `/examples/solar-system-3d-presentation`, `/examples/animal-cell-3d-presentation`, `/examples/dna-3d-presentation`, `/examples/volcano-3d-presentation`, `/examples/molecules-3d-presentation`, `/examples/geometric-shapes-3d-presentation` |
| Xizmat fayllari | `/robots.txt`, `/sitemap.xml` (index), `/sitemap-3d.xml`, `/llms.txt`, `/site.webmanifest`, `/favicon.ico` |

Faqat slides3d.cloud (va `3d.` subdomen) da ishlaydi; edufayl.org da bu manzillar 404, u yerdagi robots/sitemap
o'zgarmagan. Portal domenida: `/3d` → `/` (301), `/shop…` va o'zbek landinglari → `https://edufayl.org/…` (301,
manzilni `MAIN_SITE_URL` bilan o'zgartirish mumkin).

Til tugmalari (EN/RU/KK/UZ) shu manzillarga o'tadi. Brauzer tili hech qachon majburan yo'naltirmaydi — faqat
«Открыть на русском →» kabi taklif chiqadi. Mijoz ilgari o'zi til tanlagan bo'lsa, `/` ga kirganda o'sha til
sahifasiga o'tadi (bu brauzer xotirasidan, Google'ga ta'sir qilmaydi).

## hreflang namunasi (`/ru/`)

```html
<link rel="canonical" href="https://slides3d.cloud/ru/">
<link rel="alternate" hreflang="en" href="https://slides3d.cloud/">
<link rel="alternate" hreflang="ru" href="https://slides3d.cloud/ru/">
<link rel="alternate" hreflang="uz" href="https://slides3d.cloud/uz/">
… kk, es, de, pl, tr, fr, it …
<link rel="alternate" hreflang="x-default" href="https://slides3d.cloud/">
```

Sitemap'da ham xuddi shu juftliklar `<xhtml:link rel="alternate" …>` bilan.

## Egasi bajaradigan ishlar

1. **Deploy** qiling va tekshiring: `https://slides3d.cloud/robots.txt`, `https://slides3d.cloud/sitemap.xml`,
   `https://slides3d.cloud/ru/` ochilishi kerak.
2. **Google Search Console** (search.google.com/search-console): «Add property» → **Domain** → `slides3d.cloud` →
   berilgan TXT yozuvni Cloudflare DNS ga qo'shing → Verify. So'ng «Sitemaps» → `sitemap.xml` yuboring.
   «URL inspection» da `/`, `/ru/`, `/3d-presentation-maker` ni tekshirib «Request indexing» bosing.
3. **Bing Webmaster Tools** (bing.com/webmasters): «Import from Google Search Console» (eng oson) yoki DNS orqali
   tasdiqlang → Sitemaps → `https://slides3d.cloud/sitemap.xml`. Bing ma'lumoti ChatGPT/Copilot qidiruviga ham ketadi.
4. **Yandex Webmaster** (webmaster.yandex.com): sayt qo'shing → DNS TXT (yoki meta-teg) bilan tasdiqlang →
   «Indexing → Sitemap files» → `https://slides3d.cloud/sitemap.xml`. «Regional settings» da hudud kerak emas
   (sayt xalqaro).
5. **Cloudflare**: `/static/*` — «Cache Everything» (fayllar versiyali, bir yil); `/api/*` — Bypass cache;
   kalit so'z va namuna sahifalari serverdan `Cache-Control: public, max-age=600` bilan keladi. «Always Use HTTPS»
   yoqilgan bo'lsin. Bot Fight Mode Googlebot/Bingbot'ni to'smasligini tekshiring.
6. Google Search Console'da 1–2 haftadan keyin «Pages» va «International targeting/hreflang» xatolarini ko'ring.
