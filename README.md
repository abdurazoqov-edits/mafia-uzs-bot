# Mafia Uzs Bot (@Mafia_uzsBot)

> **Yaratuvchi:** [Abdurazokov](https://t.me/incsuz)

Telegram guruhlar uchun 27 rolli Mafia o'yini boti — Firebase Realtime Database, Flask keep-alive (UptimeRobot) va kengaytirilgan admin panel bilan.

## Asosiy imkoniyatlar

- **Firebase Realtime Database:** Barcha foydalanuvchilar, balans, inventar, PRO, guruh sozlamalari, promokodlar, adminlar va majburiy obuna kanallari Firebase RTDB da saqlanadi (Render restart/redeploy bo'lganda ham ma'lumotlar yo'qolmaydi).
- **Render + UptimeRobot tayyor:** Ichki Flask server (`/`, `/health`, `/ping`) `PORT` muhit o'zgaruvchisida ishlaydi.
- **Kengaytirilgan Admin Panel (`/admin`):**
  - Batafsil statistika va faol o'yinlar nazorati
  - Majburiy obuna kanallarini qo'shish / o'chirish / yoqish-o'chirish
  - Foydalanuvchi va guruhlarga universal reklama/rassilka (matn, rasm, video, GIF, tugmalar)
  - Admin qo'shish / olib tashlash
  - Foydalanuvchi balans / PRO / Ban boshqaruvi
  - Promokodlar boshqaruvi, 2X Event va Texnik rejim

## Render.com ga joylash

1. Render dashboard'da **New + -> Web Service** (yoki **Blueprint** orqali `render.yaml`) tanlang va ushbu repozitoriyni ulang.
2. **Build Command:** `pip install -r requirements.txt`
3. **Start Command:** `python main.py`
4. **Environment Variables** bo'limiga quyidagilarni kiriting:
   - `BOT_TOKEN` — Telegram bot tokeni
   - `BOT_USERNAME` — `Mafia_uzsBot`
   - `OWNER_IDS` — `8426582765`
   - `FIREBASE_DB_URL` — `https://mafia-14bbe-default-rtdb.asia-southeast1.firebasedatabase.app`
5. Deploy bo'lgach, Render bergan URL manzilini (`https://....onrender.com/health`) **UptimeRobot** ga HTTP(s) monitor qilib qo'shing (har 5 daqiqada ping qilib turadi).

---
*© [Abdurazokov](https://t.me/incsuz)*
