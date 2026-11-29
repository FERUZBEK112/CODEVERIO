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
| `ADMIN_TELEGRAM_IDS` | Feruzbekning raqamli Telegram ID’si; ko‘p admin bo‘lsa vergul bilan |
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

Variables saqlangach deploy tugashini kuting. Bot menu tugmasini dastur avtomatik o‘rnatadi. BotFather → Bot Settings → Menu Button orqali ham ilovaning HTTPS manzilini belgilash mumkin. Bir tokenni boshqa serverda bir vaqtning o‘zida polling uchun ishlatmang. Oldin webhook o‘rnatilgan bo‘lsa, uni olib tashlab pollingga o‘ting.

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
