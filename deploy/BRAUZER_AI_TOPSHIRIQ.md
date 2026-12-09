# Brauzerni boshqaradigan AI uchun topshiriq

Quyidagi matnni to'liq nusxalab, brauzerni boshqara oladigan sun'iy intellektga bering. Unda ikki ish bor:
**A** — serverga Telegram'ning mahalliy Bot API serverini o'rnatish, **B** — tayyor shablonlar bilan saytni sinash.
A ni oldin qildiring, B ni keyin (B bir necha soat oladi).

---

## TOPSHIRIQ

Sen Edufayl loyihasining yordamchisisan. Brauzer orqali ikkita ishni bajarasan. Har qadamdan keyin natijani
qisqa yozib bor. Biror qadam kutilgandek chiqmasa — to'xta, xatoni aynan ko'chirib yoz va egasidan so'ra.
**Hech qachon** parol, token, `api_hash` yoki karta raqamini hisobotga, chatga yoki boshqa saytga yozma.
Serverda faqat shu yerda yozilgan buyruqlarni bajar; boshqa narsani o'chirma, o'zgartirma.

### A. Serverga Telegram'ning mahalliy Bot API serverini o'rnatish

**Nima uchun:** hozir bot Telegram'dan 20 MB dan katta faylni qaytarib ololmaydi. 3D taqdimotlar 20–50 MB
bo'ladi va saytda saqlanmaydi, faqat yopiq Telegram guruhida turadi. Mahalliy Bot API server bu chegarani 2000 MB
ga ko'taradi. Loyiha kodi tayyor, faqat server sozlanadi.

**Egasidan oldindan so'raladigan narsalar:** DigitalOcean akkauntiga kirish (o'zi kiradi), my.telegram.org ga
kirish uchun telefon raqami va Telegram'ga keladigan kod.

1. **api_id va api_hash olish.** https://my.telegram.org → telefon raqam → Telegram'ga kelgan kod → *API
   development tools*. Ilova yo'q bo'lsa yarat: App title `Edufayl Files`, Short name `edufaylfiles`, Platform
   `Other`. `App api_id` (raqam) va `App api_hash` ni eslab qol — hech qayerga yozma, faqat 5-qadamda ishlatasan.

2. **Server konsolini ochish.** https://cloud.digitalocean.com → Droplets → bot turgan droplet → *Access* →
   *Launch Droplet Console*. Keyingi buyruqlar shu qora oynada yoziladi.

3. **Loyiha papkasi va bot foydalanuvchisini aniqlash:**
   ```bash
   systemctl cat edufayl-bot | grep -E "WorkingDirectory|User="
   ```
   `WorkingDirectory` — loyiha papkasi (masalan `/root/Edu`), keyingi qadamlarda `PROJECT` deb ataladi.
   `User` — bot qaysi foydalanuvchi nomidan ishlaydi.

4. **Docker borligini tekshirish va kerak bo'lsa o'rnatish:**
   ```bash
   docker --version || (curl -fsSL https://get.docker.com | sh)
   ```

5. **Mahalliy Bot API serverni ishga tushirish** (`API_ID` va `API_HASH` o'rniga 1-qadamdagi qiymatlar):
   ```bash
   sudo mkdir -p /var/lib/telegram-bot-api
   sudo docker run -d --name tg-bot-api --restart always \
     -p 127.0.0.1:8081:8081 \
     -v /var/lib/telegram-bot-api:/var/lib/telegram-bot-api \
     -e TELEGRAM_API_ID=API_ID -e TELEGRAM_API_HASH=API_HASH -e TELEGRAM_LOCAL=1 \
     aiogram/telegram-bot-api:latest
   sleep 5; sudo docker ps --filter name=tg-bot-api; curl -s http://127.0.0.1:8081 | head -c 200; echo
   ```
   Konteyner `Up` holatida bo'lishi kerak (curl javobi `404` yoki `{"ok":false...}` bo'lsa — joyida).

6. **Fayllarni bot o'qiy olsin.** 3-qadamdagi `User` `root` bo'lmasa:
   ```bash
   sudo apt-get install -y acl
   sudo setfacl -R -m u:BOT_USER:rX /var/lib/telegram-bot-api
   sudo setfacl -R -d -m u:BOT_USER:rX /var/lib/telegram-bot-api
   ```

7. **Yopiq guruh (ombor) sozlanganini tekshirish:**
   ```bash
   cd PROJECT && grep -E "^(WEB_ARCHIVE_CHAT_ID|STORE_VAULT_CHAT_ID)=" .env
   ```
   Ikkalasi ham bo'sh yoki yo'q bo'lsa — **to'xta va egasiga ayt**: yopiq Telegram guruh yaratilib, bot unga admin
   qilinishi va guruh ID si `.env` ga `WEB_ARCHIVE_CHAT_ID=-100...` qilib yozilishi kerak.

8. **Bot sozlamalariga qo'shish** (`.env` faylning oxiriga):
   ```bash
   cd PROJECT && cp .env .env.bak-$(date +%F) && cat >> .env <<'EOF'
   TELEGRAM_API_SERVER=http://127.0.0.1:8081
   TELEGRAM_API_FILES_SERVER_DIR=/var/lib/telegram-bot-api
   TELEGRAM_API_FILES_LOCAL_DIR=/var/lib/telegram-bot-api
   EOF
   ```

9. **Botlarni Telegram bulut serveridan chiqarish va qayta ishga tushirish.** Muhim: `logOut` dan keyin bot
   10 daqiqa bulut serveriga qayta ulana olmaydi, shuning uchun 8-qadamdan **keyin** darhol bajar:
   ```bash
   cd PROJECT && set -a && . ./.env && set +a
   curl -s "https://api.telegram.org/bot${BOT_TOKEN}/logOut"; echo
   [ -n "$ADMIN_BOT_TOKEN" ] && curl -s "https://api.telegram.org/bot${ADMIN_BOT_TOKEN}/logOut"; echo
   sudo systemctl restart edufayl-bot
   sleep 15; journalctl -u edufayl-bot -n 80 --no-pager | grep -iE "Mahalliy Telegram Bot API|error|xato" | tail -20
   ```
   Jurnalda `Mahalliy Telegram Bot API server: http://127.0.0.1:8081` chiqishi kerak. So'ng egasidan botga
   `/start` yozib ko'rishni so'ra — javob berishi kerak.

10. **Server diski to'lmasin** (mahalliy server yuklab olgan fayllarni 2 soatdan keyin o'chiradi):
    ```bash
    echo '17 * * * * root find /var/lib/telegram-bot-api -type f -mmin +120 -delete' | sudo tee /etc/cron.d/tg-bot-api-clean
    ```

11. **Saytga katta fayl yuklash chegarasi.** Sayt oldida nginx bo'lsa:
    ```bash
    grep -rn "client_max_body_size" /etc/nginx/ 2>/dev/null; ls /etc/nginx/sites-enabled/ 2>/dev/null
    ```
    `edufayl.org` ning `server { ... }` blokida `client_max_body_size 60m;` bo'lmasa — qo'sh, keyin
    `sudo nginx -t && sudo systemctl reload nginx`. nginx yo'q bo'lsa (Caddy yoki to'g'ridan-to'g'ri) — o'tkazib yubor.

12. **Orqaga qaytarish (faqat bot javob bermasa):**
    ```bash
    cd PROJECT && sed -i '/^TELEGRAM_API_/d' .env && sudo systemctl restart edufayl-bot
    ```
    (logOut tufayli bot bulut serveriga 10 daqiqadan keyin ulanadi.)

**A bo'yicha hisobot:** har qadam — bajarildi / bajarilmadi (sababi). Token va kalitlarni yozma.

### B. Tayyor shablonlar bilan saytni sinash

**Sayt:** https://edufayl.org/3d — chet ellik talabalar uchun. Talaba tayyor taqdimotini yuklaydi, sayt unga
aylanadigan 3D modellar qo'shadi. Sayt PPTX, PPT, ODP, Keynote, PDF, rasmlar va HTML ni qabul qilishi kerak.
Maqsad — har xil uslubdagi haqiqiy taqdimotlarda sayt qanday ishlashini tekshirish va xatolarni topish.

1. **30 ta taqdimot yig'** (har birini kompyuterga saqla, nomiga manbasini yoz, masalan `slidescarnival_biology.pptx`):
   - https://www.slidescarnival.com — 8 ta (biologiya, tarix, kimyo, geografiya, tibbiyot, san'at; och va to'q
     fonli; rasmi ko'p va matni ko'p). *Download as PowerPoint*.
   - https://create.microsoft.com → PowerPoint shablonlari — 5 ta.
   - https://slidesgo.com (bepul shablonlar) — 5 ta, PowerPoint formatida.
   - Google Slides shablonlari (docs.google.com/presentation → shablonlar galereyasi) — 3 ta, *File → Download →
     Microsoft PowerPoint* va bittasini *PDF* qilib ham.
   - Canva (egasi kirib beradi) — 4 ta ta'lim shabloni: 2 tasini *PowerPoint*, 2 tasini *PDF* qilib yuklab ol.
   - Gamma.app (bepul akkaunt) — 1 ta taqdimot yaratib, *PDF* va *PPTX* qilib eksport.
   - Qo'shimcha turlar: bitta taqdimotni Google Slides orqali `.odp` qilib yuklab ol; bitta taqdimotning 3 ta
     slaydini PNG rasm qilib saqlab, ZIP qil.
   Tillar aralash bo'lsin: ingliz, rus, qozoq, o'zbek. Saytlar qoidalariga rioya qil: faqat qo'lda, bepul
   shablonlarni yuklab ol, ko'p sonli avtomatik yuklab olish qilma.

2. **Saytda sinash.** https://edufayl.org/3d → *Sign in* → egasi bergan sinov Google akkaunti. Har fayl uchun:
   - yuklash maydoniga tashla (bir nechtasini sudrab, bir nechtasini bosib tanlab);
   - tahlil tugashini kut va vaqtini yoz;
   - natija sahifasining skrinshotini ol (namuna slayd, slaydlar ro'yxati);
   - baho ber: model mavzuga mosmi (1–5), model katta va ko'rinarlimi (1–5), matn yoki rasm ustiga chiqib
     ketmadimi, ogohlantirish (PDF/rasm rejimi) to'g'ri chiqdimi;
   - xato bo'lsa — xabarni aynan ko'chir va skrinshot ol.
   **To'lov qilma.** Birinchi taqdimot tekin — eng yaxshi chiqqan 1 tasini oxirigacha yig'dirib, `.pptx` ni yuklab
   ol va Google Slides'da ochib ko'r (3D modellar u yerda rasm bo'lib ko'rinadi). Ko'proq to'liq yig'ish kerak
   bo'lsa, egasidan sinov akkauntiga balans qo'shishni so'ra.

3. **Telefon ko'rinishi.** Brauzer oynasini telefon o'lchamiga (390×844) keltirib, bosh sahifa, *My files*,
   *Billing*, *Settings* skrinshotlarini ol. Gorizontal aylantirish, ustma-ust chiqqan yozuv yoki sig'magan
   tugma bo'lsa — yoz.

4. **Hisobot** (bitta jadval):

   | Fayl | Manba | Turi | Qabul qilindimi | Tahlil vaqti | Rejim | Model mosligi | Ko'rinish | Muammo |
   |---|---|---|---|---|---|---|---|---|

   Oxirida: eng ko'p uchragan 5 ta muammo va har biriga 1 ta skrinshot. Barcha 30 ta faylni bitta ZIP ga
   yig'ib, egasiga ber — ular avtomatik sinov to'plamiga qo'shiladi
   (`python test_g3d_fayl_turlari.py <papka>`).
