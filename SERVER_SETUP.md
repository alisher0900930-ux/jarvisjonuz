# 🤖 JARVIS Telegram — Serverga O'rnatish va 24/7 Ishga Tushirish Qo'llanmasi

Ushbu qo'llanma orqali JARVIS Telegram Userbotini ixtiyoriy **Linux VPS (Ubuntu/Debian)** yoki **Cloud platformalarda (Render, Railway, Koyeb)** 24/7 uzluksiz rejimda ishga tushirishingiz mumkin.

---

## ⚡ 1-QADAM (ENG MUHIM): TELEGRAM SESSIYASINI OLISH

Serverga yuklashdan oldin, Telegram sessiyasini olish kerak. Serverda fayl ko'chirish bilan bog'liq xatolar bo'lmasligi uchun **`TELEGRAM_SESSION_STRING`** tizimi qo'llaniladi.

Kompyuteringizda terminalda quyidagini ishga tushiring:
```bash
python generate_session_string.py
```
- Ekranga QR kod chiqadi (yoki telefon raqam orqali kod keladi).
- Telefoningizdagi Telegram orqali skanerlang (**Sozlamalar -> Qurilmalar -> Qurilmani ulash**).
- Skript avtomatik ravishda `.env` faylingizga `TELEGRAM_SESSION_STRING` qiymatini yozadi va ekranga ham chiqaradi.

> ⚠️ **MUHIM QOIDA (AuthKeyDuplicatedError dan saqlanish):**
> Telegram xavfsizlik qoidasiga ko'ra, **bitta sessiya bir vaqtda 2 xil IP manzilda ulansa, Telegram uni butunlay bloklaydi**. 
> Shu sababli, serverda botni yoqqaningizdan keyin o'zingizning kompyuteringizda `telegram_service.py` ni o'chirib qo'ying!

---

## 🚀 2-QADAM: SERVERDA ISHGA TUSHIRISH USULLARI

### 🟢 1-USUL: Linux VPS da Docker orqali (Tavsiya etiladi)

Serveringizda Docker o'rnatilgan bo'lsa, bu eng qulay va toza usul:

```bash
# 1. Loyihani serverga nusxalang va papkaga kiring
cd jarvis

# 2. .env fayliga API kalitlaringizni kiriting
cp .env.example .env
nano .env

# 3. Avtomatik deploy skriptini ishga tushiring
chmod +x deploy_docker.sh
./deploy_docker.sh
```

**Foydali buyruqlar:**
```bash
# Jonli loglarni kuzatish:
docker compose logs -f

# Botni to'xtatish:
docker compose down

# Qayta ishga tushirish (restart):
docker compose restart
```

---

### 🔵 2-USUL: Linux VPS da Systemd Xizmati orqali (Docker bo'lmasa)

Ubuntu / Debian serveringizda 1 ta buyruq bilan avtomatik o'rnatish:

```bash
# 1. Papkaga kiring
cd jarvis

# 2. .env faylini to'ldiring
cp .env.example .env
nano .env

# 3. Avtomatik o'rnatish skriptini ishga tushiring
chmod +x install_server.sh
./install_server.sh
```

Ushbu skript avtomatik ravishda:
- Barcha tizim paketlarini (`python3`, `ffmpeg`, `tzdata`) o'rnatadi;
- Virtual muhit (`venv`) yaratadi va kutubxonalarni o'rnatadi;
- `/etc/systemd/system/jarvis.service` xizmatini yaratadi;
- Xizmatni avtomatik yoqadi (server o'chib yonsa ham o'zi avtomatik qayta yonadi).

**Boshqaruv buyruqlari:**
```bash
# Holatni tekshirish:
sudo systemctl status jarvis

# Jonli loglarni o'qish:
journalctl -u jarvis -f

# Xizmatni qayta ishga tushirish:
sudo systemctl restart jarvis

# Xizmatni to'xtatish:
sudo systemctl stop jarvis
```

---

### 🟣 3-USUL: Bepul Cloud Platformalarda (Render.com / Railway.app)

Agar shaxsiy VPS serveringiz bo'lmasa, **Render.com** yoki **Railway.app** orqali bepul ishlatishingiz mumkin:

1. Loyihani GitHub'dagi **shaxsiy (Private)** repository'ingizga yuklang (Diqqat: `.gitignore` sababli `.env` va `.session` chiqib ketmaydi).
2. **Render.com** da ro'yxatdan o'tib, **New -> Web Service** ni tanlang.
3. GitHub repository'ingizni ulang.
4. Sozlamalar:
   - **Environment:** `Python 3`
   - **Build Command:** `pip install -r requirements-server.txt`
   - **Start Command:** `python telegram_service.py`
5. **Environment Variables** bo'limida quyidagilarni qo'shing:
   - `GEMINI_API_KEY` — Sizning Gemini API kalitingiz
   - `TELEGRAM_API_ID` — 34966695
   - `TELEGRAM_API_HASH` — e3f9fec1fc95991d807608a3a1bca711
   - `TELEGRAM_SESSION_STRING` — `generate_session_string.py` orqali olingan uzun satr
   - `ALISHER_TELEGRAM_ID` — 7561580911
   - `PORT` — 8080 (Render avtomatik ulaydi)

> 💡 **Render Free Tier eslatmasi:**
> Render bepul tarifda 15 daqiqa HTTP so'rov kelmasa uxlab qolishi mumkin. 
> Buni oldini olish uchun [cron-job.org](https://cron-job.org) yoki [uptimerobot.com](https://uptimerobot.com) saytida bepul ro'yxatdan o'tib, Render sizga bergan URL manzilni (masalan: `https://jarvis-xyz.onrender.com/health`) har 10 daqiqada bir marta chaqirib turishga qo'yib qo'ying. Shunda u 24/7 mutlaqo o'chmasdan ishlaydi!

---

## 📁 SERVERGA O'TGANDA SAQLANISHI KERAK BO'LGAN MA'LUMOTLAR:

| Fayl | Vazifasi |
|---|---|
| `.env` | Barcha maxfiy API kalitlar, `TELEGRAM_SESSION_STRING` va Instagram sozlamalari |
| `jarvis_memory.json` | Do'stlar bilan bo'lgan suhbatlar va xotira bazasi |
| `jarvis_tasks.json` | Rejalashtirilgan vazifalar (masalan, har kuni 07:50 /checkin va 19:00 Instagram video) |
| `instagram_history.json` | Qayta takrorlanmasligi uchun yaratilgan dasturlash videolari tarixi |

---

## 📸 3-QADAM: INSTAGRAM AKKAUNTINI ULASH (KUNLIK DASTURLASH REELS + DM/KOMMENT)

JARVIS har kuni soat **19:00** da (Toshkent vaqti) avtomatik ravishda o'zbek tilida dasturlashga oid Reels video (kod maslahati va viktorina aralash) yaratadi, Instagramga joylaydi va nusxasini Telegramingizga yuboradi. Shuningdek, **Instagram Direct (DM)** va **kommentlarga** AI bilan javob beradi.

### Variant A: Brauzer sessiyasi (`IG_SESSIONID`) yoki Login / Parol (`instagrapi`)
Instagram parol bilan skript kirishini (`USDID` / `checkpoint`) cheklasa ham, brauzer sessiyasi bilan barqaror ishlaydi.
1. Kompyuteringizdagi brauzerda `instagram.com` ga kiring, `F12` -> **Application** -> **Cookies** -> `sessionid` qiymatini nusxalang (yoki `python instagram_login.py` ni ishga tushiring).
2. Render -> **Environment Variables** ga `IG_USERNAME`, `IG_SESSIONID` va `IG_SESSION_JSON` ni qo'shing.

### Variant B: Rasmiy Instagram Graph API (Business/Creator akkauntlar uchun)
Meta Developer'dan olingan quyidagi o'zgaruvchilarni Render -> **Environment Variables** ga qo'shing:
- `IG_ACCESS_TOKEN` — Instagram Graph API tokeni
- `IG_USER_ID` — Instagram Business/Creator User ID
- `PUBLIC_BASE_URL` — Render sayt manzilingiz (masalan `https://jarvis-xyz.onrender.com`, Render avtomatik `RENDER_EXTERNAL_URL` ham beradi)

### Qo'shimcha Instagram sozlamalari:
- `IG_POST_TIME=19:00` — Kunlik video joylash vaqti (Toshkent vaqti)
- `IG_AUTO_REPLY_DM=true` — DM xabarlarga avto-javob
- `IG_AUTO_REPLY_COMMENTS=true` — Kommentlarga avto-javob

> 💡 Agar Instagram kalitlari hali qo'shilmagan bo'lsa ham, JARVIS har kuni tayyor videoni Telegramingizga yuborib turadi!

---

## 🛡️ AYAM FILTRI VA XAVFSIZLIK:
- Ayam (+998 97 955 12 78) yozganda yoki qo'ng'iroq qilganda bot **UMUMAN aralashmaydi**.
- Xo'jayin (Alisher) yozganda — to'liq kompyuter / server buyruqlarini bajaradi.
- Boshqalar yozganda — Gemini AI orqali aqlli va xushmuomala yordamchi sifatida javob qaytaradi.
- Qo'ng'iroq bo'lganda — qo'ng'iroqni tugatib, o'zbekcha ovozli xabar bilan Alisher bandligini yetkazadi.

