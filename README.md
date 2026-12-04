---
title: Mafia Uzs Bot
emoji: 🎭
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# Mafia Uzs Bot (@Mafia_uzsBot)

> **Yaratuvchi:** [Abdurazokov](https://t.me/incsuz)

Telegram guruhlar uchun 27 rolli Mafia o'yini boti — Firebase Realtime Database, Flask keep-alive (UptimeRobot) va kengaytirilgan admin panel bilan.

## Asosiy imkoniyatlar

- **Firebase Realtime Database:** Barcha foydalanuvchilar, balans, inventar, PRO, guruh sozlamalari, promokodlar, adminlar va majburiy obuna kanallari Firebase RTDB da saqlanadi (server qayta ishga tushganda ham ma'lumotlar yo'qolmaydi).
- **Hugging Face Spaces / Render + UptimeRobot tayyor:** Ichki Flask server (`/`, `/health`, `/ping`) `PORT` muhit o'zgaruvchisida (`7860` Docker / `10000` Render) ishlaydi.
- **Kengaytirilgan Admin Panel (`/admin`):**
  - Batafsil statistika va faol o'yinlar nazorati
  - Majburiy obuna kanallarini qo'shish / o'chirish / yoqish-o'chirish
  - Foydalanuvchi va guruhlarga universal reklama/rassilka (matn, rasm, video, GIF, tugmalar)
  - Admin qo'shish / olib tashlash
  - Foydalanuvchi balans / PRO / Ban boshqaruvi
  - Promokodlar boshqaruvi, 2X Event va Texnik rejim

## Hugging Face Spaces (bepul, kartasiz) ga joylash

1. [huggingface.co/new-space](https://huggingface.co/new-space) sahifasiga kiring.
2. **Space name:** masalan `mafia-uzs-bot`
3. **Space SDK:** **Docker** → **Blank** ni tanlang, **Visibility:** **Public** qiling (UptimeRobot ping qila olishi uchun) va **Create Space** bosing.
4. Space ichida **Settings → Variables and secrets → New secret** orqali qo'shing:
   - `BOT_TOKEN` = Telegram bot tokeni
   - `OWNER_IDS` = `8426582765`
   - `BOT_USERNAME` = `Mafia_uzsBot`
   - `FIREBASE_DB_URL` = `https://mafia-14bbe-default-rtdb.asia-southeast1.firebasedatabase.app`
5. GitHub'dagi fayllarni Space'ga yuklang (`git push` yoki **Files → Add file → Upload files**).
6. Space `Running` bo'lgach, Space URL manzilini (`https://<username>-<space>.hf.space/health`) **UptimeRobot** ga qo'shing.

---
*© [Abdurazokov](https://t.me/incsuz)*
