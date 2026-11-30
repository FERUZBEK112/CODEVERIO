# CODEVERIO · 1.2.1

**Learn. Build. Grow.** — Fera Coder uchun uch tildagi IT akademiya.

Direktor: **Feruzbek Mirazizovich** · Administrator: **@mrjvxrv**

## Ishlaydigan imkoniyatlar

- Asosiy Telegram bot va alohida AI Support bot; birinchi `/start` — til tanlash.
- O‘zbekcha, ruscha va inglizcha interfeys va dars materiallari.
- Telegram tekshirilgan kirishi yoki email/parol; majburiy profil, darslar faqat ro‘yxatdan so‘ng.
- 20 boshlang‘ich yo‘nalish, 80 o‘quv birligi: 60 bepul, 20 Plus. Har bir yo‘nalishda asosiy tushuncha, laboratoriya, mustaqil loyiha va qo‘shimcha modul bor.
- Matn, kod namunasi, SVG tushuntirish, test, qaydlar, saqlangan darslar va qoralamalar.
- HTML/CSS ko‘rinishi va JavaScript uchun tarmoqdan ajratilgan, 2 soniya limitli brauzer laboratoriyasi. Python va boshqa tillar o‘quvchining kompyuterida bajariladi.
- Loyihalar portfoliosi, loyiha topshirish va administrator tekshiruvi. Tekshirilmagan loyiha XP bermaydi.
- Tarifga qarab DeepSeek yoki OpenAI orqali Ustoz AI, AI Mentor va AI Support. Ustoz ismlari ochiq belgilangan virtual personajlar.
- Telegram Stars orqali bir martalik tariflar. Xarid faqat tekshirilgan `successful_payment` bilan tasdiqlanadi; takroriy update bir xil xaridni ikki marta yozmaydi.
- Platforma egasi va administratorlariga barcha tarif imkoniyatlari bepul. Sayt va ikkala bot bir xil admin huquqidan foydalanadi; `/plan` joriy tarifni ko‘rsatadi.
- Kengaytirilgan admin panel: egasi, administrator, muharrir, mentor va support rollari; raqamli Telegram ID orqali xodim qo‘shish va vakolatni olib tashlash.
- O‘quvchi qidiruvi/filtr/sahifalash, shaxsiy natijalar, hisobni bloklash, murojaatni yopish/qayta ochish, uch tilda dars tahriri, loyihani tekshirish, to‘lovlar/refund, audit va JSON hisobot.
- Uch tildagi e’lonlar: qoralama va nashr, o‘quvchi bosh sahifasida yangiliklar.
- Asosiy va support uchun alohida avatarlar, rasmli `/start`, bot profili va tizim diagnostikasi.
- O‘quv markazi uchun 1 guruh / 20 o‘quvchi, taklif kodi, topshiriq va natijalar.
- Sayt hisobini bir martalik, 10 daqiqalik havola orqali Telegramga ulash.

Bu boshlang‘ich nashr: 20 yo‘nalish to‘liq kasbiy diplom dasturi degani emas. Materiallar kirish tushunchalari va amaliy vazifalarni beradi. Sertifikat yoki ishga joylashtirish va’dasi yo‘q.

## Tariflar

| Tarif | Bir martalik to‘lov | AI so‘rov / kun | Imkoniyat |
|---|---:|---:|---|
| Free | 0 | 5 | 60 bepul o‘quv birligi, test, portfolio, Ustoz AI |
| Plus | 50 Stars | 15 | Barcha 80 birlik |
| AI Mentor | 150 Stars | 35 | Plus va individual AI mentor |
| O‘quv markazi | 300 Stars | 50 | Mentor va 1 guruh / 20 a’zo |

Avtomatik obuna yoki takroriy yechish yo‘q. Doimiy kirish platforma faoliyati davomida amal qiladi. AI limitlari barcha rollar bo‘yicha birgalikda, UTC kuniga hisoblanadi. Guruh egasining tarifi a’zolarning shaxsiy pullik tarifini ochmaydi. Yuqori tarifni sotib olish to‘liq ko‘rsatilgan narxda; avtomatik chegirma yoki oldingi xarid summasini ayirish yo‘q.

AI ishlashi uchun API kaliti va xizmat balansi kerak; Telegram Stars AI xizmatining hisobini avtomatik to‘ldirmaydi. Kalit bo‘lmasa, interfeys AI ulanmaganini aniq ko‘rsatadi.

### Admin uchun bepul kirish

`ADMIN_TELEGRAM_IDS` orqali belgilangan egalar va admin panelda `Administrator` roli berilgan hisoblar avtomatik Center imkoniyatlarini oladi: barcha darslar, AI Mentor, 1 guruh / 20 a’zo va `AI_LIMIT_CENTER` kunlik umumiy kvotasi. Provider — `OPENAI_MENTOR_MODEL`. Stars invoysi yaratilmaydi, xaridlar va daromad hisobotiga sun’iy to‘lov qo‘shilmaydi. Admin bo‘lishdan oldingi invoys ham checkout paytida qayta tekshiriladi.

Bu imtiyoz platformadagi `owner` va `admin` rollari uchun; alohida guruh administratori yoki support/muharrir/mentor roli to‘liq tarif bermaydi. Admin vakolati olib tashlansa, shu sessiyaning keyingi so‘rovida hisob haqiqiy, qaytarilmagan xarid tarifiga yoki Free’ga qaytadi. Profil va natijalar saqlanadi. Saytdagi email hisobida ham imtiyoz ishlashi uchun u tegishli Telegram hisobiga ulangan bo‘lishi kerak.

## Ishga tushirish

Python 3.12:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
COOKIE_SECURE=false RUN_BOTS=false uvicorn app.main:app --reload --port 8000
```

`.env.example` faqat namuna; dastur `.env` faylini avtomatik o‘qimaydi. O‘zgaruvchilarni shell yoki Railway orqali bering. `npm run dev` mahalliy oldindan ko‘rish uchun yordamchi buyruq.

```bash
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/admin.js
```

Production: Dockerfile va railway.json tayyor. **Bitta replica / bitta worker** va `/data` persistent volume shart. Botlar polling orqali ishlaydi. `GET /health` ilova va bazani tekshiradi; bu Telegram yoki AI xizmatiga ulanish tekshiruvi emas.

[Railway va botlarni ulash](docs/RAILWAY.md) · [Tekshiruvlar va chiqarish holati](docs/VERIFICATION.md)

## Tuzilishi

- `app/main.py`: API, auth, ruxsatlar, AI, Stars, support, guruhlar va admin.
- `app/bots.py`: ikki bot, til tanlash, polling va to‘lovlarni tasdiqlash.
- `app/content.py`, `app/advanced.py`: uch tildagi o‘quv materiallari.
- `app/db.py`: SQLite schema va migratsiya.
- `web/`: moslashuvchan, qorong‘i/yorug‘ Mini App.
- `tests/`: sintetik foydalanuvchilar bilan API tekshiruvlari; real token yoki real xarid ishlatilmaydi.

## Ma’lumotlar va operatsiyalar

Parollar scrypt orqali, sessiyalar esa xesh ko‘rinishida saqlanadi. Admin huquqi username orqali emas, `ADMIN_TELEGRAM_IDS` orqali tekshiriladi. O‘quvchining shaxsiy qaydlari va murojaatlari boshqa o‘quvchilarga ochilmaydi. Modelga profil F.I.SH./yili yuborilmaydi; savolning o‘zida yozilgan ma’lumot esa savol tarkibida yuboriladi.

SQLite bir xizmat uchun mo‘ljallangan. Ko‘p replica yoki katta parallel yuklama uchun PostgreSQL va navbat tizimiga ko‘chirish kerak. Yuklama testi o‘tkazilmagan. Railway volume backup’ini yoqing; admin JSON hisoboti to‘liq baza backup’i emas.

Administrator foydalanuvchi ma’lumotini tuzatish/o‘chirish va parol tiklash murojaatlarini shaxsini tekshirib ko‘rib chiqadi. Avtomatik email tasdiqlash/reset xizmati bu nashrda yo‘q. Sirlarni GitHubga yozmang; Railway Variables’dan foydalaning.


## 1.2 — yangi o‘quv makoni

- Telefon va kompyuter uchun yangilangan och/ to‘q dizayn, katta kurs kartalari va qulay navigatsiya.
- Shaxsiy yo‘nalish, 7 kunlik maqsad, haqiqiy dars natijalaridan faoliyat/streak va bajariladigan vazifalar.
- Kurs va dars bo‘yicha tezkor qidiruv (`Ctrl/Cmd+K`), to‘rtta tartibli o‘quv yo‘li.
- AI’da DeepSeek / OpenAI ko‘rsatkichi, kunlik qoldiq, dars va foydalanuvchi bo‘yicha ajratilgan suhbatlar, tarixni o‘chirish, xavfsiz kod formatlash.
- Guruh egasi, admini, mentori va o‘quvchisi uchun alohida huquqlar. A’zolarni qidirish, rol berish va guruhdan chiqarish.
- Guruh jadvali, tavsifi, e’lonlari, topshiriqlari va a’zolarning natijalari; taklif havolasi, kodni almashtirish/yopish, arxivlash va tiklash.
- Uchta AI yo‘nalishining alohida diagnostikasi va sozlanadigan model/so‘rov chegaralari.

Narxlar va 20 yo‘nalishdagi 80 o‘quv birligi o‘zgarmagan; bu chiqarishda asosiy e’tibor interfeys, guruh boshqaruvi va AI ulanishiga qaratilgan. Shaxsiy reja va suhbatlar foydalanuvchining o‘ziga tegishli.

Yangi modullar: `app/ai_providers.py`, `app/groups.py`, `app/workspace.py`, `web/workspace.js`, `web/workspace.css`. SQLite o‘zgarishlari qayta bajariladigan `ALTER TABLE` migratsiyalari bilan qo‘shiladi, mavjud hisoblar saqlanadi.
