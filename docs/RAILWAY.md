# CODEVERIO: Railway va Telegram

## 1. Ikki bot

Rasmiy **@BotFather** orqali `/newbot`:

1. `CODEVERIO` — asosiy bot.
2. `CODEVERIO Support` — yordam boti.

Har biriga band bo‘lmagan, `bot` bilan tugaydigan username tanlang. Tokenlarni saqlang; repo yoki chatga joylamang.

## 2. Railway

GitHub `FERUZBEK112/CODEVERIO`, branch `main`. Dockerfile avtomatik ishlaydi.

- Service: CODEVERIO
- Healthcheck: `/health`
- Persistent volume: `/data`
- Replica: **1**, worker: **1**
- Sleep mode: off (polling botlar uchun)
- Domain: Railway bergan HTTPS manzil

## 3. Variables

| Nomi | Qiymati |
|---|---|
| `BOT_TOKEN` | Asosiy botning BotFather tokeni |
| `SUPPORT_BOT_TOKEN` | Support botning alohida tokeni |
| `BOT_USERNAME` | Asosiy bot username’i, `@`siz |
| `SUPPORT_BOT_USERNAME` | Support username’i, `@`siz |
| `ADMIN_TELEGRAM_IDS` | Asosiy egasining raqamli Telegram ID’si; oddiy xodimlar paneldan qo‘shiladi |
| `PUBLIC_APP_URL` | Service’ning to‘liq `https://...` domeni, oxirida `/`siz |
| `OPENAI_API_KEY` | OpenAI loyiha API kaliti |
| `OPENAI_MODEL` | Akkauntga ochiq Responses API modeli; default `gpt-4.1-mini` |
| `DATABASE_PATH` | `/data/codeverio.db` |
| `COOKIE_SECURE` | `true` |
| `RUN_BOTS` | `true` |
| `AI_LIMIT_FREE` | `5` |
| `AI_LIMIT_PLUS` | `15` |
| `AI_LIMIT_MENTOR` | `35` |
| `AI_LIMIT_CENTER` | `50` |

Bot tokeni kiritilgach, asosiy botga `/id` yuboring. Shu raqamni `ADMIN_TELEGRAM_IDS`ga kiriting. `@mrjvxrv` kontakt uchun; username admin huquqini bermaydi.

Variables saqlangach deploy tugashini kuting. Bot nomi, uch tildagi tavsifi, menu tugmasi va avatarini dastur avtomatik o‘rnatadi. BotFather → Bot Settings → Menu Button orqali ham ilovaning HTTPS manzilini belgilash mumkin. Bir tokenni boshqa serverda bir vaqtning o‘zida polling uchun ishlatmang. Dastur mavjud webhook’ni pending update’larni o‘chirmasdan olib tashlab, pollingga o‘tadi.

## 4. Ishlashini tekshirish

- Asosiy bot `/start` → til → Open academy → profil → bepul dars.
- Support bot `/start` → til → savol → AI javobi.
- API kaliti yo‘q bo‘lsa AI o‘rniga aniq xabar, bepul darslar esa ishlashi kerak.
- Administrator o‘z Telegram hisobidan kiradi, profilni to‘ldiradi, Admin panel ochiladi.
- Oddiy foydalanuvchida admin tugmasi va API ruxsati bo‘lmaydi.
- Stars to‘lovini Telegram test muhitida tekshiring; real pul sarflaydigan tekshiruv egasi tomonidan bajariladi.
- To‘lovdan keyin tarif, qayta kirishda tarif, takroriy update va refund holati tekshiriladi.
- Service redeploy’dan keyin test akkauntining natijalari qolishi kerak.

## 5. Narx va qo‘llab-quvvatlash

Stars valyutasi `XTR`. Narxlar 50 / 150 / 300; oylik obuna parametri yo‘q. Provider token kerak emas. To‘lov muammosi uchun `/paysupport` va `/ticket matn` bor.

Support ticket javobi Mini App yordam bo‘limida ko‘rinadi. Refund admin paneldan bajariladi va shu xarid huquqi bekor qilinadi. Refund real Stars operatsiyasi; bajarishdan oldin tegishli xaridni tekshiring.

Avtomatik AI hech qachon o‘zini haqiqiy administrator deb ko‘rsatmaydi va pul qaytarilganini da’vo qilmaydi. Real admin amallari panelda alohida bajariladi.


## 6. Adminlar va rollar (1.1)

1. Botga `/admin` yuboring, panelni o‘zingizning Telegram hisobingizda oching va profilni to‘ldiring.
2. **Adminlar va rollar → Admin qo‘shish**: xodimning `/id` orqali olingan raqami, ism-sharifi va roli.
3. Xodim botdan ilovani ochadi. Telegram hisobi tekshirilgach va ro‘yxatdan o‘tgach ruxsatli bo‘limlar ko‘rinadi.
4. Rol o‘zgarishi yoki olib tashlanishi keyingi so‘rovdan darhol kuchga kiradi.

| Rol | Ruxsat |
|---|---|
| Egasi | Hamma bo‘limlar va xodimlar vakolati; faqat `ADMIN_TELEGRAM_IDS` orqali belgilanadi |
| Administrator | O‘quvchilar, darslar, loyihalar, murojaatlar, e’lonlar, to‘lov/refund, audit, hisobot, tizim holati |
| Dars muharriri | Uch tildagi dars va testlarni tahrirlash |
| Mentor | Topshirilgan loyihalar va fikr-mulohaza |
| Support xodimi | Murojaatlarni o‘qish, javob berish, yopish va qayta ochish |

Egasi paneldan o‘chirilmaydi va bloklanmaydi. Xodimni bloklashdan oldin uning vakolatini egasi olib tashlashi kerak. Admin qo‘shish uchun username yetarli emas.

**Tizim holati** bo‘limida bot polling holati, avatar, AI test natijasi va kvotalar bor. Ishga tushganda OpenAI’ga 64 output token chegarali kichik diagnostika so‘rovi yuboriladi; bu API hisobidan foydalanadi. `/health` faqat ilova va bazaga tegishli. `ready` — haqiqiy AI javobi olingan; `quota_exhausted` — API kvotasi tugagan; `request_rate_limit` — so‘rovlar vaqtinchalik cheklangan; `quota_or_rate_limit` — provayder aniq kod bermagan. Paneldagi qayta tekshirish 5 daqiqada ikki marta cheklangan.

E’lonlar uchala tilda to‘ldiriladi, qoralama yoki nashr holatida saqlanadi. Nashr etilgan eng so‘nggi 5 ta e’lon o‘quvchi bosh sahifasida ko‘rinadi. Telegramga ommaviy xabar yuborilmaydi. Murojaat, to‘lov, audit va loyiha ro‘yxatlarida eng so‘nggi 200 yozuv ko‘rsatiladi; o‘quvchilar qidiruvi sahifalangan. JSON hisobot to‘liq baza zaxirasi emas; parol va sessiyalar kiritilmaydi.

Avatarlar: `web/brand/avatar-main.jpg` va `web/brand/avatar-support.jpg`. Bot API `setMyProfilePhoto` orqali o‘rnatiladi, muvaffaqiyatli o‘rnatish versiyasi bazada saqlanadi. Har deploy’da takroriy avatar yuklash yo‘q.
